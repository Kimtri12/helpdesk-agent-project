"""Tính năng 1: phân loại ý định, trích mã đơn và số điện thoại ra JSON có schema.

Cách làm giống Demo 1.1 (s1_01_structured_output):
  1. Gửi tin nhắn + JSON Schema sinh từ Pydantic cho model.
  2. Pydantic kiểm tra output.
  3. Sai thì gửi lại model kèm thông báo lỗi theo từng field, cho sửa (có giới hạn lần thử).
"""

from __future__ import annotations

import json

from .schemas import IntentClassification
from .structured import CompleteFn, StructuredOutputError, ask_json

SYSTEM_PROMPT = f"""Bạn là bộ phân loại tin nhắn khách hàng của Sao Mai Mobile, shop online bán điện thoại và phụ kiện.

Nhiệm vụ: đọc MỘT tin nhắn của khách và trả về DUY NHẤT một object JSON đúng schema sau, không thêm chữ nào khác, không bọc trong ```:
{json.dumps(IntentClassification.model_json_schema(), ensure_ascii=False)}

Ý nghĩa intent:
- order_status: hỏi tình trạng, vị trí, thời gian giao của đơn hàng đã đặt.
- product_availability: hỏi sản phẩm còn hàng không, giá, màu, dung lượng.
- return_refund: muốn đổi máy, trả hàng, hoàn tiền.
- warranty_support: bảo hành, sửa chữa, máy bị lỗi sau thời gian dùng, hỏi kỹ thuật.
- policy_question: hỏi chính sách chung (giao hàng, thanh toán, trả góp, điều kiện đổi trả) không gắn với đơn cụ thể.
- other: chào hỏi, chuyện ngoài lề, không thuộc các loại trên.

Quy tắc:
- order_id: chỉ điền nếu khách ghi mã đơn dạng SM + 5 chữ số, viết hoa, bỏ khoảng trắng. Không tự bịa.
- phone: chỉ điền nếu khách ghi số điện thoại; chuẩn hoá về 10 số bắt đầu bằng 0.
- Nếu tin nhắn có nhiều ý, chọn intent của việc chính khách cần làm.
- reason: một câu tiếng Việt ngắn.

Ví dụ:
Tin nhắn: "đơn sm 10234 của mình tới đâu rồi"
JSON: {{"intent": "order_status", "order_id": "SM10234", "phone": null, "reason": "Khách hỏi tình trạng giao của đơn SM10234"}}
Tin nhắn: "Galaxy S24 còn màu tím không shop, sđt mình 0912 345 678"
JSON: {{"intent": "product_availability", "order_id": null, "phone": "0912345678", "reason": "Khách hỏi còn hàng Galaxy S24 màu tím"}}
"""


ClassificationError = StructuredOutputError


def classify(message: str, complete: CompleteFn | None = None) -> IntentClassification:
    """Phân loại một tin nhắn. Sai schema thì sửa tối đa 2 lần, vẫn sai thì báo ClassificationError."""
    return ask_json(
        [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": f"Tin nhắn: {message!r}"}],
        IntentClassification,
        complete,
    )
