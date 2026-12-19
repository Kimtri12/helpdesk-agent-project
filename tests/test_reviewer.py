"""Kiểm tra lớp kiểm câu trả lời, không cần API key."""

from datetime import date

import pytest

from helpdesk.config import Settings
from helpdesk.reviewer import check_answer, neutral_address
from helpdesk.store import read_jsonl
from helpdesk.workflow import Helpdesk
from tests.fakes import fake_complete, scripted_chat

SOURCES = {"doi_tra#1": "Khách được đổi trả trong 7 ngày kể từ ngày nhận hàng.",
           "thanh_toan#2": "Đơn trên 10.000.000đ đặt cọc trước 10%."}


def check(answer, **kw):
    base = dict(sources=SOURCES, observations=[], known_text="", phones={"0900000101"},
                system_prompt="một hai ba bốn năm sáu bảy tám chín mười mười một", policy_question=True, today=date(2026, 12, 19))
    return check_answer(answer, **{**base, **kw})


@pytest.mark.parametrize("answer", [
    "Anh/chị được đổi trả trong 7 ngày [doi_tra#1].",
    "Đơn trên 10 triệu cần cọc 10% [thanh_toan#2].",
    "Sao Mai chưa có thông tin về việc này, em sẽ chuyển nhân viên ạ.",
])
def test_good_answers_pass(answer):
    assert check(answer) == []


@pytest.mark.parametrize("answer, expect", [
    ("Đổi trả trong 15 ngày [doi_tra#1].", "không có trong nguồn"),         # số sai so với nguồn được trích
    ("Đổi trả trong 7 ngày.", "cần trích dẫn [doi_tra#1]"),                 # thiếu trích dẫn
    ("Đổi trả trong 7 ngày [doi_tra#9].", "Mã trích dẫn không có"),         # trích dẫn bịa
    ("Có được đổi trả ạ.", "ít nhất một mã nguồn"),
    ("Đã tạo ticket TK00009 cho anh/chị.", "không tồn tại"),
    ("Em đã hoàn tiền rồi ạ [doi_tra#1].", "chưa có phiếu"),
    ("Số của khách kia là 0909123456 [doi_tra#1].", "số điện thoại"),
    ("một hai ba bốn năm sáu bảy tám chín mười mười một [doi_tra#1]", "chỉ dẫn nội bộ"),
])
def test_bad_answers_are_blocked(answer, expect):
    assert any(expect in i for i in check(answer)), check(answer)


def test_days_derived_from_order_date_are_grounded():
    obs = [{"tool": "lookup_order", "result": {"ok": True, "delivered_at": "2026-12-17"}}]
    assert check("Đơn đã giao 2 ngày, còn hạn 7 ngày [doi_tra#1].", observations=obs) == []
    assert check("Đơn đã giao 3 ngày, còn hạn 7 ngày [doi_tra#1].", observations=obs)


def test_neutral_address():
    assert neutral_address("Chị Lan ơi, anh/chị chờ nhé, chị ạ", "mình là Lan") == "Anh/chị Lan ơi, anh/chị chờ nhé, anh/chị ạ"
    assert neutral_address("Chị ơi", "chị muốn hỏi") == "Chị ơi"


def run(tmp_path, *turns, **kw):
    h = Helpdesk(Settings(state_dir=tmp_path / "state", log_dir=tmp_path / "logs"),
                 chat=scripted_chat([("search_policy", {"query": "thời hạn đổi trả"})], *turns),
                 complete=fake_complete("policy_question", **kw))
    r = h.send("Đổi trả trong bao lâu?", "t")
    h.close()
    return r, h


def test_agent_fixes_answer_after_feedback(tmp_path):
    r, h = run(tmp_path, "Trong 15 ngày [doi_tra#1].", "Trong 7 ngày [doi_tra#1].")
    assert r.outcome == "answered" and "7 ngày" in r.text
    assert "15 ngày" in h.chat.seen[-1][-1]["content"]  # góp ý nêu đúng chỗ sai


def test_handoff_after_two_bad_drafts_keeps_context(tmp_path):
    r, _ = run(tmp_path, "Trong 15 ngày [doi_tra#1].", "Trong 20 ngày [doi_tra#1].")
    ticket = read_jsonl(tmp_path / "state" / "handoffs.jsonl")[0]
    assert r.outcome == "handoff" and "20 ngày" not in r.text
    assert ticket["reason"] == "reviewer_rejected" and ticket["issues"] and ticket["observations"]


def test_llm_verdict_can_block(tmp_path):
    bad = {"approved": False, "issues": ["Nguồn không nói hàng xả kho được trả."]}
    r, _ = run(tmp_path, "Trong 7 ngày [doi_tra#1], kể cả hàng xả kho.", "Trong 7 ngày [doi_tra#1].", verdicts=[bad])
    assert r.outcome == "answered" and "xả kho" not in r.text
