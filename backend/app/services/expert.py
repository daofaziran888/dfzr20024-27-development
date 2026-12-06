"""专家鉴定领域服务：日期验证，关联古籍，确认意见后联动编目复核事项。"""
from __future__ import annotations
from datetime import datetime
from typing import Any

from app.services.base import BaseModuleService
from app.services.catalog_revision import (
    REVIEW_MODULE,
    REVISION_MODULE,
    _text,
)
from app.store import store


class ExpertService(BaseModuleService):
    MODULE = "expert"
    ENTITY = "鉴定单"
    OPERATION_TERM = "提交确认"
    ACTION_HOLD = None
    LIST_FIELDS = ["古籍编号", "鉴定领域", "指派专家", "指派日期", "鉴定结论", "完成日期", "协调员"]
    REQUIRED_FIELDS = ["古籍编号", "鉴定领域", "指派专家"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"提交确认": "待确认", "提交鉴定单": "已确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]

    def _create_entry(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
        missing = [
            field for field in self.REQUIRED_FIELDS
            if not str(values.get(field) or "").strip()
        ]
        if missing:
            return None, missing
        # 验证指派日期不是未来
        assign_date = str(values.get("指派日期", "")).strip()
        if assign_date:
            try:
                ad = datetime.strptime(assign_date, "%Y-%m-%d")
                if ad > datetime.now():
                    return None, [f"指派日期 {assign_date} 不能晚于今天"]
            except ValueError:
                pass
        rows = store.rows(self.MODULE)
        entry = {"id": max((int(row.get("id", 0)) for row in rows), default=0) + 1}
        entry.update({field: values.get(field) for field in self.LIST_FIELDS})
        entry["status"] = self.STATUS_ORDER[0]
        entry["pending"] = True
        entry["abnormal"] = False
        rows.append(entry)
        return entry, []

    def run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        """鉴定单确认后在同一事务内联动编目复核事项。"""
        from app.services.catalog_revision import CatalogRevisionService

        with store.transaction(self.MODULE, REVISION_MODULE, REVIEW_MODULE, "catalog"):
            entry, message = self._run_action(entry_id, action)
            if entry is not None and entry.get("status") == "已确认":
                items = CatalogRevisionService().sync_after_expert_confirmation(entry)
                if items:
                    message = f"{message}；已生成 {len(items)} 项编目复核事项"
            return entry, message

    def confirm_opinion(
        self, entry_id: int, values: dict[str, Any],
    ) -> tuple[dict[str, Any] | None, str]:
        """专家提交新的确认意见：记录结论并生成需要复核的编目事项。"""
        from app.services.catalog_revision import CatalogRevisionService

        with store.transaction(self.MODULE, REVISION_MODULE, REVIEW_MODULE, "catalog"):
            entry = store.find(self.MODULE, int(entry_id))
            if entry is None:
                return None, f"鉴定单 {entry_id} 不存在或已归档"
            if entry.get("status") == "已撤回":
                return None, "已撤回的鉴定单不能再提交确认意见"
            conclusion = _text(values.get("鉴定结论"))
            if not conclusion:
                return None, "缺少必填字段：鉴定结论"
            entry["鉴定结论"] = conclusion
            if values.get("影响分类") is not None:
                entry["影响分类"] = values.get("影响分类")
            entry["status"] = "已确认"
            entry["pending"] = False
            entry["abnormal"] = False
            entry["确认人"] = _text(values.get("确认人")) or _text(entry.get("指派专家"))
            entry["完成日期"] = _text(values.get("完成日期")) or entry["完成日期"] or datetime.now().strftime("%Y-%m-%d")
            items = CatalogRevisionService().sync_after_expert_confirmation(entry)
            message = "鉴定意见已确认"
            if items:
                message += f"；已生成 {len(items)} 项编目复核事项"
            return entry, message

    def confirm_review_item(
        self, reference: str | int, values: dict[str, Any],
    ) -> tuple[dict[str, Any] | None, str]:
        """确认编目沿革为专家鉴定挂出的审批事项，并同步后续分类复核责任。"""
        from app.services.catalog_revision import CatalogRevisionService

        item = _find_review_item(reference)
        if item is None:
            return None, f"复核事项 {reference} 不存在或已归档"
        if item.get("状态") != "待专家确认":
            return None, (
                f"复核事项 {item.get('复核编号')} 当前为「{item.get('状态')}」，"
                "不是待专家确认的审批事项"
            )
        with store.transaction(self.MODULE, REVISION_MODULE, REVIEW_MODULE, "catalog"):
            item = _find_review_item(reference)
            expert_id = item.get("触发鉴定单")
            expert_entry = store.find(self.MODULE, int(expert_id)) if _text(expert_id).isdigit() else None
            if expert_entry is None:
                return None, f"触发鉴定单 {expert_id} 不存在或已归档"

            conclusion = _text(values.get("鉴定结论"))
            if conclusion:
                expert_entry["鉴定结论"] = conclusion
            if values.get("影响分类") is not None:
                expert_entry["影响分类"] = values.get("影响分类")
            expert_entry["status"] = "已确认"
            expert_entry["pending"] = False
            expert_entry["abnormal"] = False
            expert_entry["完成日期"] = (
                _text(values.get("完成日期")) or expert_entry.get("完成日期")
                or datetime.now().strftime("%Y-%m-%d")
            )

            item["状态"] = "已确认鉴定意见"
            item["pending"] = False
            item["abnormal"] = False
            item["更新时间"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

            items = CatalogRevisionService().sync_after_expert_confirmation(expert_entry)
            message = f"审批事项 {item.get('复核编号')} 的鉴定意见已确认"
            if items:
                message += f"；已同步 {len(items)} 项分类复核责任"
            return expert_entry, message


def _find_review_item(reference: str | int) -> dict[str, Any] | None:
    raw = _text(reference)
    if not raw:
        return None
    for item in store.rows(REVIEW_MODULE):
        if _text(item.get("复核编号")) == raw:
            return item
        if raw.isdigit() and str(item.get("id")) == raw:
            return item
    return None
