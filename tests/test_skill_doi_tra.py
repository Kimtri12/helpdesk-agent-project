"""Kiểm tra skill đổi trả: luật trong script phải khớp tài liệu, và request_return không ghi gì."""

import pytest

from helpdesk.config import Settings
from helpdesk.tools import Toolbox, ToolSession


def box_for(tmp_path, phone, skill=True):
    return Toolbox(Settings(state_dir=tmp_path), session=ToolSession({phone}, skills={"doi-tra"} if skill else set()))


@pytest.mark.parametrize("order_id, phone, reason, resolution, amount", [
    ("SM10250", "0900000101", "defect", "refund", 8_990_000),        # 4 ngày, lỗi: hoàn 100%
    ("SM10250", "0900000101", "change_mind", "refund", 8_091_000),   # đổi ý: trừ 10%
    ("SM10250", "0900000101", "change_mind", "exchange", 0),
    ("SM10247", "0900000103", "defect", "refund", 3_290_000),        # tai nghe lỗi vẫn được hoàn
    ("SM10231", "0909123456", "defect", "exchange", 0),              # 9 ngày, lỗi: chỉ được đổi máy
])
def test_eligible(tmp_path, order_id, phone, reason, resolution, amount):
    box = box_for(tmp_path, phone)
    r = box.request_return(order_id, phone, reason, resolution)
    assert r["status"] == "pending_approval" and r["proposal"]["amount_vnd"] == amount
    assert box.shop.returns() == []  # mới là đề xuất, chưa ghi


@pytest.mark.parametrize("order_id, phone, reason, resolution, expect", [
    ("SM10231", "0909123456", "defect", "refund", "9 ngày"),
    ("SM10201", "0900000102", "defect", "exchange", "60 ngày"),
    ("SM10228", "0900000110", "change_mind", "refund", "14 ngày"),
    ("SM10247", "0900000103", "change_mind", "refund", "Tai nghe"),
    ("SM10215", "0900000108", "change_mind", "refund", "xả kho"),
    ("SM10250", "0900000101", "user_damage", "refund", "người dùng"),
    ("SM10252", "0900000102", "defect", "refund", "đang trên đường"),
    ("SM10255", "0900000112", "change_mind", "refund", "chưa giao"),
    ("SM10250", "0900000102", "defect", "refund", "Không tìm thấy"),  # đơn của người khác
])
def test_not_eligible(tmp_path, order_id, phone, reason, resolution, expect):
    r = box_for(tmp_path, phone).request_return(order_id, phone, reason, resolution)
    assert not r["ok"] and expect in r["error"] and r["hint"]


def test_must_load_skill_first(tmp_path):
    r = box_for(tmp_path, "0900000101", skill=False).request_return("SM10250", "0900000101", "defect", "refund")
    assert not r["ok"] and "load_skill" in r["hint"]


def test_commit_return_once_per_order_and_never_above_proposal(tmp_path):
    box = box_for(tmp_path, "0900000101")
    proposal = box.request_return("SM10250", "0900000101", "defect", "refund")["proposal"]
    assert not box.shop.commit_return(proposal, "nv01", 99_000_000)["ok"]
    a, b = box.shop.commit_return(proposal, "nv01"), box.shop.commit_return(proposal, "nv01")
    assert a["created"] and not b["created"] and len(box.shop.returns()) == 1


def test_policy_numbers_match_script():
    from helpdesk.config import ROOT
    text = (ROOT / "data/policies/doi_tra.md").read_text(encoding="utf-8")
    assert all(t in text for t in ("trong 7 ngày", "đến ngày thứ 30", "phí 10%"))


def test_level_1_catalog_is_small_and_body_loaded_on_demand(tmp_path):
    box = Toolbox(Settings(state_dir=tmp_path))
    assert "doi-tra" in box.skills.catalog() and "Workflow" not in box.skills.catalog()
    assert "Workflow" in box.execute("load_skill", {"name": "doi-tra"})["instructions"]
