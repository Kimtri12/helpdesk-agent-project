"""Tính năng 3: nhớ khách qua nhiều phiên.

Mỗi fact có key, value, source, date, status. Ghi giá trị mới thì fact cũ chuyển sang
"superseded" và giữ lại để truy vết, không xoá.

Hai nguồn fact, đều không lấy từ kết quả Tool do bên ngoài ghi được:
- harness ghi từ sự kiện thật (đơn vừa nhắc, ticket, phiếu đổi trả);
- model trích từ LỜI KHÁCH, và code chỉ nhận giá trị xuất hiện nguyên văn trong lời khách.
"""

from __future__ import annotations

from datetime import date

from pydantic import BaseModel, ConfigDict, Field

from .config import Settings
from .store import lock, read_json, write_json
from .structured import CompleteFn, StructuredOutputError, ask_json
from .text import fold

LABELS = {
    "customer_name": "Tên khách",
    "product_interest": "Sản phẩm đang quan tâm",
    "preferred_color": "Màu ưa thích",
    "preferred_storage": "Dung lượng muốn mua",
    "preferred_store": "Cửa hàng tiện nhất",
    "budget": "Ngân sách",
    "last_order": "Đơn nhắc tới gần nhất",
    "open_ticket": "Ticket đang mở",
    "last_return": "Phiếu đổi trả gần nhất",
}
# Nạp có chọn lọc: mỗi loại yêu cầu chỉ cần vài fact.
_SHOPPING = {"product_interest", "preferred_color", "preferred_storage", "preferred_store", "budget"}
_SERVICE = {"last_order", "open_ticket", "last_return", "preferred_store"}
RELEVANT = {
    "product_availability": _SHOPPING,
    "order_status": _SERVICE,
    "return_refund": _SERVICE,
    "warranty_support": _SERVICE,
    "policy_question": _SHOPPING | {"last_order"},
}


class CustomerFacts(BaseModel):
    """Fact bền vững khách tự nói ra."""

    model_config = ConfigDict(extra="forbid")
    customer_name: str | None = Field(default=None, description="Tên khách tự xưng")
    product_interest: str | None = Field(default=None, description="Sản phẩm khách muốn MUA, không phải sản phẩm đã mua")
    preferred_color: str | None = Field(default=None, description="Màu khách thích")
    preferred_storage: str | None = Field(default=None, description="Dung lượng khách muốn mua, vd 256GB")
    preferred_store: str | None = Field(default=None, description="Cửa hàng khách thấy tiện: Quận 1 hoặc Thủ Đức")
    budget: str | None = Field(default=None, description="Ngân sách khách nêu")


_PROMPT = """Trích các fact sau từ MỘT tin nhắn của khách shop điện thoại, trả JSON đúng schema.
Chép nguyên văn cụm từ của khách, không diễn giải. Khách không nói thì để null. Không trích số điện thoại, mã đơn, than phiền hay cảm xúc."""


def extract_facts(message: str, complete: CompleteFn | None = None) -> dict[str, str]:
    """Trích fact từ lời khách; lỗi thì bỏ qua vì memory không được làm hỏng lượt trả lời."""
    try:
        facts = ask_json([{"role": "system", "content": _PROMPT}, {"role": "user", "content": message}],
                         CustomerFacts, complete)
    except StructuredOutputError:
        return {}
    said = fold(message)
    return {k: v.strip() for k, v in facts.model_dump().items() if v and v.strip() and fold(v.strip()) in said}


class Memory:
    def __init__(self, settings: Settings):
        self.path = settings.state_dir / "memory.json"

    def all(self, phone: str) -> list[dict]:
        return read_json(self.path, {}).get(phone, [])

    def recall(self, phone: str, intent: str | None = None) -> list[dict]:
        """Fact còn hiệu lực, chỉ lấy loại cần cho intent (không có intent thì lấy hết)."""
        active = [f for f in self.all(phone) if f["status"] == "active"]
        if intent is None:
            return active
        keep = RELEVANT.get(intent, set()) | {"customer_name"}
        return [f for f in active if f["key"] in keep]

    def remember(self, phone: str, facts: dict[str, str], source: str, today: date) -> None:
        if not facts:
            return
        with lock():
            db = read_json(self.path, {})
            rows = db.setdefault(phone, [])
            for key, value in facts.items():
                old = next((f for f in rows if f["key"] == key and f["status"] == "active"), None)
                if old:
                    if fold(old["value"]) == fold(value):
                        continue
                    old.update(status="superseded", replaced_on=today.isoformat())
                rows.append({"key": key, "value": value, "source": source,
                             "date": today.isoformat(), "status": "active"})
            write_json(self.path, db)


def render(facts: list[dict]) -> str:
    return "\n".join(f"  - {LABELS[f['key']]}: {f['value']} (nguồn: {f['source']}, ngày {f['date']})" for f in facts)
