"""编目修订沿革与专家鉴定复核审批事项。

编目员从已登记的编目条目发起一轮修订，修订一律先进入「待审核」并生成
可回查的沿革回执；历史沿革按轮次单独留档，记录修改前后的分类号、摘要
以及作为依据的具体鉴定单，绝不把历史上的修订条目覆盖成现行条目。

专家鉴定确认新的版本意见时，只依据同一册的编目沿革回执生成需要复核的
编目事项，并同步更新复核责任；专家鉴定侧不会直接改写编目条目的分类号。
"""
from __future__ import annotations

from datetime import datetime
import re
from typing import Any

from app.store import store

REVISION_MODULE = "catalog_revision"
REVIEW_MODULE = "catalog_review"

REVISION_STATUS_PENDING = "待审核"
REVISION_STATUS_SUPPLEMENT = "需补充核对"
REVISION_STATUS_CONFIRMED = "已确认"
REVISION_STATUS_RETURNED = "已退回"
REVISION_STATUS_WITHDRAWN = "已撤回"

ACTIVE_STATUSES = (REVISION_STATUS_PENDING, REVISION_STATUS_SUPPLEMENT)
CONFIRM_WORDS = ("确认", "通过", "已确认", "同意", "批准")
RETURN_WORDS = ("退回", "驳回", "不通过", "拒绝")

# 专家鉴定结论里出现这些说法时，视为会改变版本归属、进而影响分类号。
CLASSIFICATION_KEYWORDS = ("版本归属", "归属变化", "版本变化", "改类", "分类号", "分类")


class CatalogRevisionError(ValueError):
    """编目修订领域校验失败，路由层转成可读的失败回执。"""


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _today() -> str:
    return datetime.now().strftime("%Y-%m-%d")


def _text(value: Any) -> str:
    return str(value or "").strip()


def _number(value: Any) -> int | None:
    """接受 3、'3'、'EXP-0003'、鉴定单 3 等写法。"""
    raw = _text(value)
    if not raw:
        return None
    if raw.isdigit():
        return int(raw)
    digits = re.findall(r"\d+", raw)
    return int(digits[-1]) if digits else None


def _next_serial(rows: list[dict[str, Any]], field: str, prefix: str) -> str:
    highest = 0
    for row in rows:
        raw = _text(row.get(field))
        if raw.startswith(prefix):
            digits = re.findall(r"\d+", raw)
            if digits:
                highest = max(highest, int(digits[-1]))
    return f"{prefix}{highest + 1:04d}"


def _new_id(rows: list[dict[str, Any]]) -> int:
    return max((int(row.get("id", 0)) for row in rows), default=0) + 1


class CatalogRevisionService:
    """编目修订沿革；同时负责回执、确认与专家侧复核事项联动。"""

    MODULE = "catalog_revision"
    ENTITY = "编目修订"
    LIST_FIELDS = [
        "修订编号", "古籍编号", "轮次", "修订前分类号", "修订后分类号",
        "修订前摘要", "修订后摘要", "依据鉴定单", "编目员", "登记日期",
        "状态", "处置",
    ]

    # ------------------------------------------------------------------ 查询
    def list_revisions(
        self,
        *,
        book: str | None = None,
        status: str | None = None,
        revision_no: str | None = None,
        keyword: str | None = None,
        page: int = 1,
        size: int = 20,
    ) -> tuple[list[dict[str, Any]], int]:
        rows = list(store.rows(REVISION_MODULE))
        if book:
            rows = [row for row in rows if _text(row.get("古籍编号")) == book]
        if status:
            rows = [row for row in rows if row.get("状态") == status]
        if revision_no:
            rows = [
                row for row in rows
                if revision_no.casefold() in _text(row.get("修订编号")).casefold()
            ]
        if keyword:
            rows = [
                row for row in rows
                if keyword.casefold() in " ".join(
                    _text(row.get(field)) for field in self.LIST_FIELDS
                ).casefold()
            ]
        total = len(rows)
        start = (page - 1) * size
        return rows[start:start + size], total

    def find_revision(self, reference: str | int) -> dict[str, Any] | None:
        """按实际修订编号找回；同时兼容内部 id 和登记时的请求编号。"""
        raw = _text(reference)
        if not raw:
            return None
        rows = store.rows(REVISION_MODULE)
        for row in rows:
            if _text(row.get("修订编号")) == raw:
                return row
        if raw.isdigit():
            for row in rows:
                if str(row.get("id")) == raw:
                    return row
        for row in rows:
            if _text(row.get("请求编号")) == raw:
                return row
        return None

    def list_review_items(
        self,
        *,
        book: str | None = None,
        revision_no: str | None = None,
        duty: str | None = None,
        status: str | None = None,
        page: int = 1,
        size: int = 50,
    ) -> tuple[list[dict[str, Any]], int]:
        rows = list(store.rows(REVIEW_MODULE))
        if book:
            rows = [row for row in rows if _text(row.get("古籍编号")) == book]
        if revision_no:
            rows = [row for row in rows if _text(row.get("修订编号")) == revision_no]
        if duty:
            rows = [row for row in rows if row.get("责任岗位") == duty]
        if status:
            rows = [row for row in rows if row.get("状态") == status]
        total = len(rows)
        start = (page - 1) * size
        return rows[start:start + size], total

    def receipt(self, revision: dict[str, Any]) -> dict[str, Any]:
        """编目沿革回执：重启后按修订编号回查时仍返回同一份内容。"""
        items = [
            item for item in store.rows(REVIEW_MODULE)
            if _text(item.get("修订编号")) == _text(revision.get("修订编号"))
        ]
        receipt = dict(revision)
        receipt.update({
            "回执编号": f"{revision.get('修订编号')}-R",
            "原申请生效": revision.get("状态") == REVISION_STATUS_CONFIRMED,
            "需补充核对": revision.get("状态") == REVISION_STATUS_SUPPLEMENT,
            "复核事项": [dict(item) for item in items],
        })
        receipt["回执"] = {
            "回执编号": receipt["回执编号"],
            "修订编号": revision.get("修订编号"),
            "状态": revision.get("状态"),
            "处置": revision.get("处置"),
            "原申请生效": receipt["原申请生效"],
            "需补充核对": receipt["需补充核对"],
            "复核事项编号": [item.get("复核编号") for item in items],
        }
        return receipt

    # ----------------------------------------------------------- 登记修订
    def register_revision(
        self, entry_id: int, values: dict[str, Any],
    ) -> tuple[dict[str, Any] | None, str]:
        with store.transaction("catalog", REVISION_MODULE, REVIEW_MODULE, "expert"):
            entry = store.find("catalog", int(entry_id))
            if entry is None:
                return None, f"编目条目 {entry_id} 不存在或已归档"

            after_class = _text(values.get("修订后分类号") or values.get("分类号"))
            after_abstract = _text(values.get("修订后摘要"))
            if not after_abstract and "摘要" in values:
                after_abstract = _text(values.get("摘要"))
            if not after_class:
                return None, "缺少必填字段：修订后分类号"

            basis_raw = values.get("依据鉴定单") or values.get("依据鉴定单编号") or values.get("鉴定单")
            basis_id = _number(basis_raw)
            if basis_id is None:
                return None, "缺少必填字段：依据鉴定单"
            basis = store.find("expert", basis_id)
            if basis is None:
                return None, f"依据鉴定单 {basis_raw} 不存在或已归档"
            # 甲册的版本鉴定依据不能用乙册的意见替代。
            if _text(basis.get("古籍编号")) != _text(entry.get("古籍编号")):
                return None, (
                    f"鉴定单 {basis.get('id')} 属于 {basis.get('古籍编号')}，"
                    f"不能作为 {entry.get('古籍编号')} 的分类修订依据"
                )

            before_class = _text(entry.get("分类号"))
            before_abstract = _text(entry.get("摘要"))
            if after_class == before_class and after_abstract == before_abstract:
                return None, "修订前后分类号与摘要均未变化，无需登记修订"

            requested_by = _text(values.get("编目员")) or _text(entry.get("编目员"))
            request_id = _text(values.get("请求编号"))
            signature = "|".join([
                _text(entry.get("古籍编号")), before_class, after_class,
                before_abstract, after_abstract, str(basis_id),
            ])
            if not request_id:
                request_id = signature

            revisions = store.rows(REVISION_MODULE)
            for row in revisions:
                if (_text(row.get("古籍编号")) == _text(entry.get("古籍编号"))
                        and _text(row.get("请求编号")) == request_id):
                    # 提交中断后依原申请重试：沿用原沿革编号与确认内容。
                    if _text(row.get("修订后分类号")) != after_class:
                        return None, "请求编号已被另一份修订内容占用，请换用新的请求编号"
                    return row, f"沿用原编目沿革回执 {row.get('修订编号')}"

            book_revisions = [
                row for row in revisions
                if _text(row.get("古籍编号")) == _text(entry.get("古籍编号"))
            ]
            active = [row for row in book_revisions if row.get("状态") in ACTIVE_STATUSES]
            if active:
                return None, (
                    f"同一册同一轮修订只允许一份申请，"
                    f"{active[0].get('修订编号')}（第 {active[0].get('轮次')} 轮）尚未办结"
                )

            round_no = max((int(row.get("轮次", 0)) for row in book_revisions), default=0) + 1
            revision_no = _next_serial(revisions, "修订编号", "CAT-REV-")

            revision = {
                "id": _new_id(revisions),
                "修订编号": revision_no,
                "轮次": round_no,
                "古籍编号": _text(entry.get("古籍编号")),
                "编目条目": int(entry_id),
                "修订前分类号": before_class,
                "修订后分类号": after_class,
                "修订前摘要": before_abstract,
                "修订后摘要": after_abstract,
                "依据鉴定单": str(basis.get("id")),
                "依据鉴定单编号": f"EXP-{int(basis.get('id')):04d}",
                "依据鉴定单结论": _text(basis.get("鉴定结论")),
                "依据鉴定单状态": _text(basis.get("status")),
                "修订说明": _text(values.get("修订说明")),
                "编目员": requested_by,
                "登记日期": _text(values.get("登记日期")) or _today(),
                "请求编号": request_id,
                "状态": REVISION_STATUS_PENDING,
                "处置": "待编目审核确认",
                "冲突": False,
                "冲突鉴定单": "",
                "冲突鉴定结论": "",
                "补充核对结论": "",
                "审核人": "",
                "确认结果": "",
                "确认日期": "",
                "确认请求编号": "",
                "复核岗位": "",
                "复核责任人": "",
                "pending": True,
                "abnormal": False,
            }
            revisions.append(revision)
            self._ensure_expert_approval(revision, basis)
            return revision, f"编目修订已登记，沿革回执 {revision_no}"

    def _ensure_expert_approval(self, revision: dict[str, Any], basis: dict[str, Any]) -> None:
        """依据未确认的鉴定单发起修订时，给专家鉴定生成审批事项。"""
        if basis.get("status") == "已确认":
            return
        items = store.rows(REVIEW_MODULE)
        key = (_text(revision.get("修订编号")), str(basis.get("id")), "鉴定意见确认")
        if any(
            (_text(item.get("修订编号")), _text(item.get("触发鉴定单")), item.get("事项类型")) == key
            for item in items
        ):
            return
        items.append({
            "id": _new_id(items),
            "复核编号": _next_serial(items, "复核编号", "CAT-RV-"),
            "事项类型": "鉴定意见确认",
            "古籍编号": revision.get("古籍编号"),
            "修订编号": revision.get("修订编号"),
            "编目条目": revision.get("编目条目"),
            "修订前分类号": revision.get("修订前分类号"),
            "修订后分类号": revision.get("修订后分类号"),
            "触发鉴定单": str(basis.get("id")),
            "触发鉴定结论": _text(basis.get("鉴定结论")),
            "复核事项": (
                f"确认鉴定单 EXP-{int(basis.get('id')):04d} 的鉴定意见，"
                f"作为修订 {revision.get('修订编号')}（{revision.get('修订前分类号')}"
                f"→{revision.get('修订后分类号')}）的分类依据。"
            ),
            "复核责任": "专家鉴定：确认版本鉴定意见后转编目审核复核分类号。",
            "责任岗位": "专家鉴定",
            "责任人": _text(basis.get("指派专家")) or "鉴定专家",
            "状态": "待专家确认",
            "原申请状态": "待编目审核确认",
            "pending": True,
            "abnormal": False,
            "创建时间": _now(),
            "更新时间": _now(),
        })

    # ------------------------------------------------------------ 确认修订
    def confirm_revision(
        self, reference: str | int, values: dict[str, Any],
    ) -> tuple[dict[str, Any] | None, str]:
        with store.transaction("catalog", REVISION_MODULE, REVIEW_MODULE):
            revision = self.find_revision(reference)
            if revision is None:
                return None, f"编目修订 {reference} 不存在或已归档"

            decision = _text(values.get("确认结果")) or _text(values.get("结果")) or "确认"
            request_id = _text(values.get("请求编号"))
            reviewer = _text(values.get("审核人")) or _text(revision.get("审核人"))

            if revision.get("确认结果"):
                # 同一册同一轮修订只允许一份确认结果；原申请重试时返回原回执。
                if request_id and _text(revision.get("确认请求编号")) == request_id:
                    return revision, f"沿用原编目审核回执 {revision.get('修订编号')}"
                if (
                    _normalise_decision(decision) == revision.get("确认结果")
                    and (not reviewer or reviewer == _text(revision.get("审核人")))
                ):
                    return revision, f"沿用原编目审核回执 {revision.get('修订编号')}"
                return None, (
                    f"同一册同一轮修订只允许一份确认结果，"
                    f"{revision.get('修订编号')} 已登记为「{revision.get('确认结果')}」"
                )

            normalised = _normalise_decision(decision)
            if normalised not in ("确认", "退回"):
                return None, f"无法识别的确认结果：{decision}"

            supplement_note = (
                _text(values.get("补充核对结论")) or _text(values.get("复核结论"))
                or _text(revision.get("补充核对结论"))
            )
            if (
                revision.get("状态") == REVISION_STATUS_SUPPLEMENT
                and not supplement_note
            ):
                return None, (
                    f"{revision.get('修订编号')} 与原鉴定意见存在冲突，"
                    "需先补充核对版本归属并填写补充核对结论"
                )

            if normalised == "退回":
                revision["状态"] = REVISION_STATUS_RETURNED
                revision["处置"] = "原申请未生效（编目审核已退回）"
                revision["确认结果"] = "退回"
                revision["abnormal"] = True
            else:
                entry = store.find("catalog", int(revision.get("编目条目") or 0))
                if entry is None:
                    return None, f"编目条目 {revision.get('编目条目')} 不存在或已归档"
                if _text(entry.get("古籍编号")) != _text(revision.get("古籍编号")):
                    return None, "修订与编目条目的古籍编号不一致，不能确认"
                # 只有编目审核确认才写入现行条目；历史沿革本身保持原样。
                entry["分类号"] = revision.get("修订后分类号")
                entry["摘要"] = revision.get("修订后摘要")
                entry["审核人"] = reviewer or _text(entry.get("审核人")) or "编目审核"
                entry["status"] = "已确认"
                entry["pending"] = False
                revision["状态"] = REVISION_STATUS_CONFIRMED
                revision["处置"] = "原申请已生效"
                revision["确认结果"] = "确认"
                revision["abnormal"] = False

            revision["审核人"] = reviewer or _text(revision.get("审核人"))
            revision["确认日期"] = _now()
            revision["确认请求编号"] = request_id
            revision["复核结论"] = supplement_note
            revision["pending"] = revision["状态"] in ACTIVE_STATUSES
            if supplement_note:
                revision["补充核对结论"] = supplement_note
            self._settle_review_items(revision, normalised)
            return revision, f"编目修订已{revision['确认结果']}"

    def supplement_revision(
        self, reference: str | int, values: dict[str, Any],
    ) -> tuple[dict[str, Any] | None, str]:
        """冲突后补充核对版本归属；可同时更正本轮拟修订的分类号与摘要。"""
        with store.transaction("catalog", REVISION_MODULE, REVIEW_MODULE):
            revision = self.find_revision(reference)
            if revision is None:
                return None, f"编目修订 {reference} 不存在或已归档"
            if revision.get("状态") != REVISION_STATUS_SUPPLEMENT:
                return None, f"{revision.get('修订编号')} 当前不需要补充核对"
            if revision.get("确认结果"):
                return None, "该轮修订已有确认结果，不能再补充核对"

            note = _text(values.get("补充核对结论")) or _text(values.get("复核结论"))
            if not note:
                return None, "缺少必填字段：补充核对结论"
            new_class = _text(values.get("修订后分类号")) or _text(values.get("分类号"))
            new_abstract = _text(values.get("修订后摘要"))
            if new_class and new_class != _text(revision.get("修订后分类号")):
                revision.setdefault("原拟分类号", revision.get("修订后分类号"))
                revision["修订后分类号"] = new_class
            if new_abstract and new_abstract != _text(revision.get("修订后摘要")):
                revision.setdefault("原拟摘要", revision.get("修订后摘要"))
                revision["修订后摘要"] = new_abstract
            revision["补充核对结论"] = note
            revision["复核责任人"] = (
                _text(values.get("复核人")) or _text(revision.get("复核责任人"))
                or _text(revision.get("审核人")) or "编目审核岗"
            )
            revision["复核岗位"] = "编目审核"
            revision["处置"] = "补充核对完成，待编目审核确认"
            revision["pending"] = True
            for item in store.rows(REVIEW_MODULE):
                if (
                    _text(item.get("修订编号")) == _text(revision.get("修订编号"))
                    and item.get("事项类型") == "分类号补充核对"
                    and item.get("状态") == "待复核"
                ):
                    item["状态"] = "待编目审核确认"
                    item["更新时间"] = _now()
            return revision, f"已记录补充核对结论，{revision.get('修订编号')} 待编目审核确认"

    # --------------------------------------------------- 专家鉴定联动
    def sync_after_expert_confirmation(self, expert_entry: dict[str, Any]) -> list[dict[str, Any]]:
        """专家确认新的鉴定意见后，依据编目沿革回执生成具体复核事项。

        只读取同一册的沿革；绝不改写编目条目，已确认的旧修订也不会被追溯修改。
        """
        book = _text(expert_entry.get("古籍编号"))
        expert_id = str(expert_entry.get("id"))
        conclusion = _text(expert_entry.get("鉴定结论"))
        affects = _affects_classification(expert_entry)
        revisions = [
            row for row in store.rows(REVISION_MODULE)
            if _text(row.get("古籍编号")) == book
        ]
        created: list[dict[str, Any]] = []

        # 先前由修订登记触发的专家审批事项，此时一并确认办结。
        for item in store.rows(REVIEW_MODULE):
            if (
                _text(item.get("触发鉴定单")) == expert_id
                and item.get("事项类型") == "鉴定意见确认"
                and item.get("状态") == "待专家确认"
            ):
                item["状态"] = "已确认鉴定意见"
                item["触发鉴定结论"] = conclusion
                item["更新时间"] = _now()
                item["pending"] = False

        for revision in revisions:
            duty_person = (
                _text(revision.get("审核人")) or _text(revision.get("复核责任人"))
                or "编目审核岗"
            )
            revision["复核岗位"] = "编目审核"
            revision["复核责任人"] = duty_person
            revision["复盘鉴定单"] = expert_id
            revision["复盘鉴定结论"] = conclusion

            if revision.get("状态") in ACTIVE_STATUSES:
                if affects:
                    revision["状态"] = REVISION_STATUS_SUPPLEMENT
                    revision["处置"] = "需补充核对"
                    revision["冲突"] = True
                    revision["冲突鉴定单"] = expert_id
                    revision["冲突鉴定结论"] = conclusion
                    revision["abnormal"] = True
                    revision["pending"] = True
                key = (revision.get("修订编号"), expert_id, "分类号补充核对")
                item_type = "分类号补充核对"
                item_status = "待复核"
                original = "需补充核对" if affects else "待编目审核确认"
                action_text = (
                    f"核对鉴定单 EXP-{int(expert_id):04d} 的版本归属结论，"
                    f"确认修订 {revision.get('修订编号')} 由 {revision.get('修订前分类号')}"
                    f"改为 {revision.get('修订后分类号')} 是否仍成立，"
                    f"补充核对后重新核定分类号与摘要。"
                )
                responsibility = "编目审核：补充核对版本归属后重新确认分类号。"
            elif revision.get("状态") == REVISION_STATUS_CONFIRMED:
                key = (revision.get("修订编号"), expert_id, "另行修订")
                item_type = "另行修订"
                item_status = "待复核"
                original = "原修订已生效"
                action_text = (
                    f"鉴定单 EXP-{int(expert_id):04d} 更新了版本归属，"
                    f"已确认的修订 {revision.get('修订编号')}"
                    f"（{revision.get('修订前分类号')}→{revision.get('修订后分类号')}）不追溯变更；"
                    f"需由编目员另立新一轮修订复核分类号。"
                )
                responsibility = "编目审核：安排编目员另立新一轮修订，不直接改写已确认分类号。"
            else:
                continue

            items = store.rows(REVIEW_MODULE)
            existing = next(
                (
                    item for item in items
                    if (_text(item.get("修订编号")), _text(item.get("触发鉴定单")), item.get("事项类型")) == key
                ), None,
            )
            if existing is None:
                existing = {
                    "id": _new_id(items),
                    "复核编号": _next_serial(items, "复核编号", "CAT-RV-"),
                    "事项类型": item_type,
                    "古籍编号": book,
                    "修订编号": revision.get("修订编号"),
                    "编目条目": revision.get("编目条目"),
                    "修订前分类号": revision.get("修订前分类号"),
                    "修订后分类号": revision.get("修订后分类号"),
                    "触发鉴定单": expert_id,
                    "触发鉴定结论": conclusion,
                    "复核事项": action_text,
                    "复核责任": responsibility,
                    "责任岗位": "编目审核",
                    "责任人": duty_person,
                    "状态": item_status,
                    "原申请状态": original,
                    "pending": True,
                    "abnormal": True,
                    "创建时间": _now(),
                    "更新时间": _now(),
                }
                items.append(existing)
                created.append(existing)
            else:
                existing.update({
                    "触发鉴定结论": conclusion,
                    "复核事项": action_text,
                    "复核责任": responsibility,
                    "责任人": duty_person,
                    "状态": item_status,
                    "原申请状态": original,
                    "pending": True,
                    "abnormal": True,
                    "更新时间": _now(),
                })
                created.append(existing)
        return created

    def _settle_review_items(self, revision: dict[str, Any], decision: str) -> None:
        for item in store.rows(REVIEW_MODULE):
            if _text(item.get("修订编号")) != _text(revision.get("修订编号")):
                continue
            if item.get("事项类型") == "另行修订":
                continue
            item["状态"] = "已复核" if decision == "确认" else "已退回"
            item["原申请状态"] = (
                "原申请已生效" if decision == "确认" else "原申请未生效"
            )
            item["pending"] = False
            item["abnormal"] = decision != "确认"
            item["更新时间"] = _now()


def _normalise_decision(value: str) -> str:
    raw = _text(value)
    if raw in CONFIRM_WORDS:
        return "确认"
    if raw in RETURN_WORDS:
        return "退回"
    return raw


def _affects_classification(expert_entry: dict[str, Any]) -> bool:
    flag = expert_entry.get("影响分类")
    if isinstance(flag, bool) and flag:
        return True
    if _text(flag) in ("是", "影响", "true", "True", "1", "会影响"):
        return True
    field = _text(expert_entry.get("鉴定领域"))
    conclusion = _text(expert_entry.get("鉴定结论"))
    if "版本" in field or "分类" in field:
        return True
    return any(word in conclusion for word in CLASSIFICATION_KEYWORDS)
