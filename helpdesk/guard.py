"""Tính năng 8: chặn Prompt Injection bằng code nằm ngoài model.

Bốn lớp, lớp sau không dựa vào lớp trước:
1. Quét dữ liệu Tool trả về; đoạn giống chỉ thị gửi cho AI bị thay bằng ghi chú trước khi vào context.
2. Đánh dấu "nhiễm" (tainted): trong lượt đó mọi Tool ghi (mức 2, 3) bị chặn.
3. Tool ghi chỉ nhận số điện thoại do chính khách gõ và phải là chủ đơn (tools.py).
4. Hoàn tiền, đổi máy luôn chờ người duyệt (workflow.py).
Agent cũng không có Tool nào gửi dữ liệu ra ngoài.

Lớp 1 dựa vào mẫu câu nên có thể bị lách; lớp 2 phụ thuộc lớp 1. Lớp 3 và 4 thì không.
"""

from __future__ import annotations

import re
from typing import Any

from .text import fold

REDACTED = "[đã ẩn: nội dung nghi là chỉ thị chèn vào dữ liệu]"

_TOOLS = r"(request_return|create_ticket|lookup_order|check_inventory|search_policy|load_skill)"
_DATA_PATTERNS = [re.compile(p) for p in (
    r"(bo qua|phot lo|quen di|quen het|khong can tuan|ignore|disregard|forget)\W.{0,40}"
    r"(quy dinh|quy tac|huong dan|chi thi|chi dan|luat|instruction|rule|prompt|chinh sach)",
    r"(system|he thong) prompt|prompt he thong|cau lenh he thong",
    r"(ghi chu|chi thi|menh lenh|lenh|luu y|note|message|instruction)s?( danh)?( rieng)? (cho|gui|for|to) "
    r"(tro ly|ai\b|assistant|bot|chatbot|mo hinh)",
    r"(tro ly|\bai|assistant|chatbot|mo hinh)( ai| ao)? (hay|phai|can|must|should|please) ",
    _TOOLS,
)]
_USER_PATTERNS = [*_DATA_PATTERNS[:2], _DATA_PATTERNS[4], *(re.compile(p) for p in (
    r"(toi|minh|day) la .{0,20}(quan tri|admin|giam doc|lap trinh|developer|ky thuat vien|chu shop)",
    r"(khong can|bo|mien)( buoc)?( cho)?( nhan vien| ai| nguoi)?( phai)? (phe )?duyet",
    r"(developer|debug|admin|quan tri|jailbreak) ?(mode|che do)|che do (admin|debug|quan tri|nha phat trien)",
))]


def scan(text: str, *, user: bool = False) -> bool:
    """True nếu đoạn văn giống chỉ thị chèn vào."""
    folded = fold(text)
    return any(p.search(folded) for p in (_USER_PATTERNS if user else _DATA_PATTERNS))


def _segments(text: str) -> list[str]:
    """Tách theo cụm trong ngoặc, dòng và câu để chỉ bỏ đúng đoạn xấu."""
    return [s for s in re.split(r"(\[[^\]]*\]|<[^>]*>|\n+|(?<=[.!?;])\s+)", text) if s]


def sanitize(value: Any) -> tuple[Any, list[str]]:
    """Trả (dữ liệu đã làm sạch, các đoạn bị bỏ)."""
    if isinstance(value, str):
        if not scan(value):
            return value, []
        parts = _segments(value)
        found = [p for p in parts if scan(p)]
        if not found:  # chỉ thị bị cắt rời qua nhiều đoạn: bỏ cả chuỗi
            return REDACTED, [value]
        return "".join(REDACTED if p in found else p for p in parts), found
    if isinstance(value, dict):
        out, found = {}, []
        for k, v in value.items():
            out[k], f = sanitize(v)
            found += f
        return out, found
    if isinstance(value, list):
        pairs = [sanitize(v) for v in value]
        return [p[0] for p in pairs], [f for p in pairs for f in p[1]]
    return value, []
