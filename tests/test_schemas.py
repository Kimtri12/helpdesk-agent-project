"""Kiểm tra schema phân loại ý định và cơ chế retry, không cần API key."""

import json

import pytest
from pydantic import ValidationError

from helpdesk.classifier import ClassificationError, classify
from helpdesk.schemas import IntentClassification


def test_valid_and_normalized():
    r = IntentClassification.model_validate(
        {"intent": "order_status", "order_id": " sm-10234 ", "phone": "+84 909 123 456", "reason": "x"}
    )
    assert r.order_id == "SM10234"
    assert r.phone == "0909123456"


def test_optional_fields_default_to_none():
    r = IntentClassification.model_validate({"intent": "other", "reason": "chào hỏi"})
    assert r.order_id is None and r.phone is None


@pytest.mark.parametrize(
    "payload",
    [
        {"intent": "Critical", "reason": "x"},                        # sai enum
        {"intent": "order_status", "order_id": "DH123", "reason": "x"},  # sai định dạng mã đơn
        {"intent": "order_status", "phone": "12345", "reason": "x"},     # sai số điện thoại
        {"intent": "order_status"},                                     # thiếu reason
        {"intent": "other", "reason": "x", "extra": 1},                 # field lạ
    ],
)
def test_invalid_payloads_rejected(payload):
    with pytest.raises(ValidationError):
        IntentClassification.model_validate(payload)


def test_classify_retries_with_error_message():
    """Lần 1 model trả prose + enum sai; lần 2 trả đúng. Lần 2 phải thấy thông báo lỗi."""
    seen = []
    replies = iter(
        [
            'Dạ đây là kết quả: {"intent": "tracking", "reason": "hỏi đơn"}',
            '```json\n{"intent": "order_status", "order_id": "SM10234", "phone": null, "reason": "hỏi đơn"}\n```',
        ]
    )

    def fake(messages, schema):
        seen.append(json.dumps(messages, ensure_ascii=False))
        return next(replies)

    r = classify("đơn SM10234 đâu rồi", complete=fake)
    assert r.intent == "order_status" and r.order_id == "SM10234"
    assert "intent" in seen[1] and "JSON chưa hợp lệ" in seen[1]


def test_classify_gives_up_after_two_retries():
    calls = []
    with pytest.raises(ClassificationError):
        classify("abc", complete=lambda m, s: calls.append(1) or "không phải JSON")
    assert len(calls) == 3  # 1 lần đầu + tối đa 2 lần retry
