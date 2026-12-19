"""Kiểm tra Tool Contract và lớp thực thi Tool, không cần API key."""

import pytest

from helpdesk.audit import Tracer
from helpdesk.config import Settings
from helpdesk.shop import Shop
from helpdesk.store import read_jsonl
from helpdesk.tools import SPECS, Toolbox, ToolSession

lookup_order = Shop().lookup_order
check_inventory = Shop().check_inventory
execute_tool = Toolbox().execute


@pytest.fixture
def box(tmp_path):
    s = Settings(state_dir=tmp_path / "state", log_dir=tmp_path / "logs")
    return Toolbox(s, Tracer(s.log_dir), ToolSession(phones={"0900000101"}))


TICKET = {"phone": "0900000101", "category": "warranty", "order_id": "SM10250",
          "summary": "Galaxy A55 sạc không vào, khách muốn bảo hành"}


def test_lookup_order_by_id():
    r = lookup_order(order_id="SM10234")
    assert r["ok"] and r["order"]["status"] == "shipping"
    assert "0912345678" not in str(r)  # số điện thoại bị che


def test_lookup_order_by_phone_returns_newest_first():
    r = lookup_order(phone="0909123456")
    assert r["ok"] and r["count"] == 2
    assert r["orders"][0]["order_id"] == "SM10242"


def test_lookup_order_not_found_has_hint():
    r = lookup_order(order_id="SM99999")
    assert not r["ok"] and "hint" in r


def test_lookup_order_phone_mismatch_hides_order():
    r = lookup_order(order_id="SM10234", phone="0909123456")
    assert not r["ok"] and "order" not in r


def test_check_inventory_filters_color_and_storage():
    r = check_inventory("iPhone 15", color="đen", storage="128GB")
    assert r["ok"] and [i["sku"] for i in r["items"]] == ["IP15-128-BLK"]
    assert r["items"][0]["in_stock"]


def test_check_inventory_out_of_stock_has_restock_date():
    r = check_inventory("galaxy s24", color="den")
    assert r["items"][0]["in_stock"] is False
    assert r["items"][0]["restock_date"] == "2026-12-24"


def test_check_inventory_unknown_product():
    r = check_inventory("Nokia 3310")
    assert not r["ok"] and "iPhone 15" in r["hint"]


def test_execute_tool_rejects_unknown_tool_and_bad_args():
    assert not execute_tool("refund_order", "{}")["ok"]
    assert not execute_tool("lookup_order", "{}")["ok"]                         # thiếu cả 2 tham số
    assert not execute_tool("lookup_order", '{"order_id": "DH1"}')["ok"]        # sai định dạng
    assert execute_tool("lookup_order", '{"order_id": "sm10231"}')["ok"]       # chuẩn hoá chữ thường


def test_every_tool_contract_has_four_parts():
    """Tên, mô tả (có mức tác dụng phụ), tham số có mô tả, ví dụ."""
    for spec in SPECS.values():
        fn = spec.schema()["function"]
        assert fn["name"] == spec.name
        assert f"mức {spec.level}" in fn["description"] and "Ví dụ" in fn["description"]
        assert all("description" in p for p in fn["parameters"]["properties"].values())


def test_create_ticket_is_idempotent(box):
    a, b = box.execute("create_ticket", TICKET), box.execute("create_ticket", TICKET)
    assert a["ok"] and a["created"] and b["ticket_id"] == a["ticket_id"] and not b["created"]
    assert len(box.shop.tickets()) == 1


def test_write_needs_phone_typed_by_customer(box):
    r = box.execute("create_ticket", {**TICKET, "phone": "0909123456", "order_id": "SM10231"})
    assert set(r) == {"ok", "error", "hint"} and not box.shop.tickets()


def test_write_rejects_order_of_someone_else(box):
    assert not box.execute("create_ticket", {**TICKET, "order_id": "SM10231"})["ok"]
    assert not box.shop.tickets()


def test_write_calls_are_audited_with_masked_phone(box):
    box.execute("create_ticket", TICKET)
    box.execute("create_ticket", {**TICKET, "phone": "0909123456"})
    box.execute("lookup_order", {"order_id": "SM10250"})
    rows = read_jsonl(box.tracer.audit_path)
    assert [r["blocked"] for r in rows] == [False, True]  # tool đọc không vào audit log
    raw = box.tracer.audit_path.read_text(encoding="utf-8") + box.tracer.trace_path.read_text(encoding="utf-8")
    assert "0900000101" not in raw and "090****101" in raw


def test_dataset_meets_minimum():
    import json
    data = Settings().data_dir
    orders = json.loads((data / "orders.json").read_text(encoding="utf-8"))
    items = json.loads((data / "inventory.json").read_text(encoding="utf-8"))
    assert len(orders) >= 20 and len({i["name"] for i in items}) >= 10
    assert 5 <= len(list((data / "policies").glob("*.md"))) <= 10
    skus = {i["sku"] for i in items}
    for o in orders:
        assert o["total"] == sum(i["price"] * i["qty"] for i in o["items"])
        assert {i["sku"] for i in o["items"]} <= skus
