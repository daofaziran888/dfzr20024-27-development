"""编目修订沿革与复核事项接口：登记、回执回查、确认、补充核对。"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Query

from app.schemas import ActionResult, DecisionPayload, EntryPayload, PageResult
from app.services.catalog import CatalogService
from app.services.catalog_revision import CatalogRevisionService
from app.services.expert import ExpertService

router = APIRouter(prefix="/api", tags=["编目沿革"])

revision_svc = CatalogRevisionService()
catalog_svc = CatalogService()
expert_svc = ExpertService()


def _result(entry: dict[str, Any] | None, message: str) -> ActionResult:
    return ActionResult(ok=entry is not None, message=message, entry=entry)


@router.post("/catalog/{entry_id}/revisions", response_model=ActionResult)
def register_revision(entry_id: int, payload: EntryPayload) -> ActionResult:
    """编目员从现有编目条目登记一轮修订，返回可回查的沿革回执。"""
    entry, message = revision_svc.register_revision(entry_id, payload.values)
    return _result(entry, message)


@router.get("/catalog-revisions", response_model=PageResult[dict])
def list_revisions(
    book: str | None = Query(default=None),
    status: str | None = Query(default=None),
    revision_no: str | None = Query(default=None),
    keyword: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    size: int = Query(default=20, ge=1, le=200),
) -> PageResult[dict]:
    items, total = revision_svc.list_revisions(
        book=book, status=status, revision_no=revision_no,
        keyword=keyword, page=page, size=size,
    )
    return PageResult(items=items, total=total, page=page, size=size)


@router.get("/catalog-revisions/{reference}", response_model=dict)
def get_revision_receipt(reference: str) -> dict[str, Any]:
    """按实际修订编号找回原记录；重启后回执内容保持一致。"""
    revision = revision_svc.find_revision(reference)
    if revision is None:
        raise HTTPException(status_code=404, detail=f"编目修订 {reference} 不存在或已归档")
    return revision_svc.receipt(revision)


@router.post("/catalog-revisions/{reference}/confirm", response_model=ActionResult)
def confirm_revision(reference: str, payload: DecisionPayload) -> ActionResult:
    """编目审核确认；同一册同一轮只落一份确认结果。"""
    values = dict(payload.values)
    if payload.action:
        values["确认结果"] = payload.action
    if payload.remark:
        values.setdefault("补充核对结论", payload.remark)
    if payload.request_id:
        values["请求编号"] = payload.request_id
    entry, message = revision_svc.confirm_revision(reference, values)
    return _result(entry, message)


@router.post("/catalog-revisions/{reference}/supplement", response_model=ActionResult)
def supplement_revision(reference: str, payload: EntryPayload) -> ActionResult:
    """冲突发生后补充核对版本归属，可更正本轮拟修订内容。"""
    entry, message = revision_svc.supplement_revision(reference, payload.values)
    return _result(entry, message)


@router.get("/catalog-review-items", response_model=PageResult[dict])
def list_review_items(
    book: str | None = Query(default=None),
    revision_no: str | None = Query(default=None),
    duty: str | None = Query(default=None),
    status: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    size: int = Query(default=50, ge=1, le=200),
) -> PageResult[dict]:
    items, total = revision_svc.list_review_items(
        book=book, revision_no=revision_no, duty=duty,
        status=status, page=page, size=size,
    )
    return PageResult(items=items, total=total, page=page, size=size)


@router.post("/expert/{entry_id}/confirm-opinion", response_model=ActionResult)
def confirm_expert_opinion(entry_id: int, payload: EntryPayload) -> ActionResult:
    """专家鉴定页提交新的确认意见，依据编目沿革生成具体复核事项。"""
    entry, message = expert_svc.confirm_opinion(entry_id, payload.values)
    return _result(entry, message)


@router.post("/expert/{entry_id}/review-items/{reference}/confirm", response_model=ActionResult)
def confirm_expert_review_item(
    entry_id: int, reference: str, payload: EntryPayload,
) -> ActionResult:
    """专家确认编目沿革挂出的审批事项，并同步后续分类复核责任。"""
    entry, message = expert_svc.confirm_review_item(reference, payload.values)
    return _result(entry, message)
