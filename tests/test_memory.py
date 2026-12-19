"""Kiểm tra memory, không cần API key."""

import json
from datetime import date

from helpdesk.config import Settings
from helpdesk.memory import Memory, extract_facts

DAY1, DAY2 = date(2026, 12, 18), date(2026, 12, 19)


def test_fact_has_source_and_date_and_survives_new_instance(tmp_path):
    s = Settings(state_dir=tmp_path)
    Memory(s).remember("0900000101", {"preferred_color": "đen"}, "phiên A", DAY1)
    fact = Memory(s).recall("0900000101")[0]
    assert (fact["value"], fact["source"], fact["date"]) == ("đen", "phiên A", "2026-12-18")


def test_new_value_supersedes_old_one(tmp_path):
    m = Memory(Settings(state_dir=tmp_path))
    m.remember("0900000101", {"preferred_color": "đen"}, "phiên A", DAY1)
    m.remember("0900000101", {"preferred_color": "tím"}, "phiên B", DAY2)
    assert [f["value"] for f in m.recall("0900000101")] == ["tím"]
    old = m.all("0900000101")[0]
    assert old["status"] == "superseded" and old["replaced_on"] == "2026-12-19"


def test_recall_is_selective_and_per_customer(tmp_path):
    m = Memory(Settings(state_dir=tmp_path))
    m.remember("0900000101", {"customer_name": "Lan", "budget": "10 triệu", "last_order": "SM10250"}, "x", DAY1)
    assert {f["key"] for f in m.recall("0900000101", "order_status")} == {"customer_name", "last_order"}
    assert m.recall("0900000102") == []


def test_extracted_fact_must_appear_in_customer_words():
    fake = lambda m, s: json.dumps({"customer_name": "Lan", "preferred_color": "vàng"})  # noqa: E731
    assert extract_facts("Mình là Lan, muốn mua iPhone", complete=fake) == {"customer_name": "Lan"}


def test_extractor_failure_is_not_fatal():
    assert extract_facts("abc", complete=lambda m, s: "hỏng") == {}
