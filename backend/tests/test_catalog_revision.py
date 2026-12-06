"""编目修订沿革与专家鉴定复核事项测试。"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture()
def client(tmp_path, monkeypatch):
    """每个用例独立的库文件，避免修订沿革互相污染。"""
    from app import store as store_module

    monkeypatch.setenv("WORKBENCH_DB", str(tmp_path / "workbench.sqlite3"))
    fresh = store_module.Store()
    monkeypatch.setattr(store_module, "store", fresh)
    # 服务模块导入时已绑定 store 实例，逐一替换成隔离库。
    service_modules = [
        "app.services.base", "app.services.book", "app.services.expert",
        "app.services.catalog_revision", "app.services.publish",
        "app.services.transcript",
    ]
    for name in service_modules:
        module = __import__(name, fromlist=["store"])
        if hasattr(module, "store"):
            monkeypatch.setattr(module, "store", fresh)
    return TestClient(app)


def _receipt(client, reference="CAT-REV-0001"):
    resp = client.get(f"/api/catalog-revisions/{reference}")
    assert resp.status_code == 200
    return resp.json()


def test_receipt_returns_original_revision_by_number(client):
    receipt = _receipt(client)
    assert receipt["修订编号"] == "CAT-REV-0001"
    assert receipt["修订前分类号"] == "K87"
    assert receipt["修订后分类号"] == "K88"
    assert receipt["依据鉴定单"] == "2"
    assert receipt["回执"]["状态"] == "待审核"
    assert receipt["回执"]["原申请生效"] is False


def test_expert_confirmation_creates_specific_review_item(client):
    resp = client.post("/api/expert/2/confirm-opinion", json={
        "values": {"鉴定结论": "版本归属发生变化，应为元刻本，建议分类号 K89"}
    })
    assert resp.status_code == 200
    assert resp.json()["ok"] is True

    revision = client.get("/api/catalog-revisions/CAT-REV-0001").json()
    assert revision["状态"] == "需补充核对"
    assert revision["冲突"] is True
    assert revision["冲突鉴定单"] == "2"

    items = client.get("/api/catalog-review-items?book=BK-0001").json()["items"]
    checks = [item for item in items if item["事项类型"] == "分类号补充核对"]
    assert len(checks) == 1
    item = checks[0]
    assert "K87" in item["复核事项"] and "K88" in item["复核事项"]
    assert item["责任岗位"] == "编目审核"
    assert item["责任人"]


def test_confirmed_revision_is_not_overwritten_by_expert(client):
    client.post("/api/expert/2/confirm-opinion", json={
        "values": {"鉴定结论": "版本归属变化，应为元刻本，建议 K89"}
    })
    client.post("/api/catalog-revisions/CAT-REV-0001/supplement", json={
        "values": {"补充核对结论": "据元刻本特征核定 K89", "修订后分类号": "K89"}
    })
    resp = client.post("/api/catalog-revisions/CAT-REV-0001/confirm",
                       json={"action": "确认", "remark": "主任编目师"})
    assert resp.json()["ok"] is True
    entry = client.get("/api/catalog/1").json()
    assert entry["分类号"] == "K89"

    # 新的专家意见不能直接把已确认旧条目改掉
    client.post("/api/expert/2/confirm-opinion", json={
        "values": {"鉴定结论": "补充鉴定，版本归属仍为元刻本"}
    })
    entry = client.get("/api/catalog/1").json()
    assert entry["分类号"] == "K89"
    revision = client.get("/api/catalog-revisions/CAT-REV-0001").json()
    assert revision["状态"] == "已确认"
    assert revision["修订后分类号"] == "K89"

    items = client.get("/api/catalog-review-items?book=BK-0001").json()["items"]
    assert any(item["事项类型"] == "另行修订" for item in items)


def test_single_confirmation_per_round(client):
    first = client.post("/api/catalog-revisions/CAT-REV-0001/confirm",
                        json={"action": "退回"}).json()
    assert first["ok"] is True
    assert first["entry"]["确认结果"] == "退回"

    second = client.post("/api/catalog-revisions/CAT-REV-0001/confirm",
                         json={"action": "确认"}).json()
    assert second["ok"] is False
    assert "只允许一份确认结果" in second["message"]
    # 原申请重试沿用原回执
    retry = client.post("/api/catalog-revisions/CAT-REV-0001/confirm",
                        json={"action": "退回"}).json()
    assert retry["ok"] is True
    assert "沿用原编目审核回执" in retry["message"]


def test_retry_after_interruption_keeps_revision_number(client):
    payload = {
        "values": {
            "修订后分类号": "K88",
            "修订后摘要": "唐玄奘译大般若波罗蜜多经，南宋绍兴二年刻本，存卷一百三十四，一册。经折装。版本归属待专家复核。",
            "依据鉴定单": "2",
            "编目员": "编目员甲",
            "请求编号": "REQ-K87-K88-01",
        }
    }
    first = client.post("/api/catalog/1/revisions", json=payload).json()
    second = client.post("/api/catalog/1/revisions", json=payload).json()
    assert first["ok"] and second["ok"]
    assert first["entry"]["修订编号"] == second["entry"]["修订编号"]
    assert first["entry"]["轮次"] == second["entry"]["轮次"]
    assert "沿用原编目沿革回执" in second["message"]
    assert client.get("/api/catalog-revisions").json()["total"] == 1


def test_basis_from_another_book_is_rejected(client):
    resp = client.post("/api/catalog/2/revisions", json={
        "values": {
            "修订后分类号": "K99",
            "修订后摘要": "乙册摘要",
            "依据鉴定单": "2",
            "请求编号": "REQ-B",
        }
    }).json()
    assert resp["ok"] is False
    assert "BK-0001" in resp["message"]


def test_new_round_only_after_previous_settled(client):
    client.post("/api/catalog-revisions/CAT-REV-0001/confirm", json={"action": "确认"})
    resp = client.post("/api/catalog/1/revisions", json={
        "values": {
            "修订后分类号": "K90",
            "修订后摘要": "新一轮摘要",
            "依据鉴定单": "2",
            "请求编号": "REQ-NEXT",
        }
    }).json()
    assert resp["ok"] is True
    assert resp["entry"]["轮次"] == 2
    assert resp["entry"]["修订前分类号"] == "K88"


def test_receipt_states_effective_or_needs_supplement(client):
    client.post("/api/expert/2/confirm-opinion", json={
        "values": {"鉴定结论": "版本归属发生变化"}
    })
    receipt = _receipt(client)
    assert receipt["回执"]["需补充核对"] is True
    assert receipt["回执"]["原申请生效"] is False
    assert receipt["回执"]["复核事项编号"]


def test_expert_review_item_confirmation_updates_duty(client):
    items = client.get("/api/catalog-review-items?book=BK-0001").json()["items"]
    approval = next(item for item in items if item["事项类型"] == "鉴定意见确认")
    resp = client.post(
        f"/api/expert/2/review-items/{approval['复核编号']}/confirm",
        json={"values": {"鉴定结论": "版本归属确定为元刻本"}},
    ).json()
    assert resp["ok"] is True
    refreshed = client.get(
        "/api/catalog-review-items?revision_no=CAT-REV-0001"
    ).json()["items"]
    assert all(item["责任人"] for item in refreshed)
    receipt = client.get("/api/catalog-revisions/CAT-REV-0001").json()
    assert receipt["复核责任人"] == "编目审核岗"
    assert receipt["复核岗位"] == "编目审核"
