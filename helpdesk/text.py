"""Hàm xử lý văn bản tiếng Việt dùng chung."""

from __future__ import annotations

import re
import unicodedata

PHONE_RE = re.compile(r"(?<!\d)(?:\+?84|0)(?:[\s.\-]?\d){9}(?!\d)")
ORDER_RE = re.compile(r"\bSM[\s\-#]?(\d{5})\b", re.IGNORECASE)


def fold(text: str) -> str:
    """Chữ thường, bỏ dấu tiếng Việt: 'Xanh Dương' -> 'xanh duong'."""
    text = unicodedata.normalize("NFD", text.lower()).replace("đ", "d")
    return "".join(c for c in text if unicodedata.category(c) != "Mn")


def find_phones(text: str) -> list[str]:
    """Số di động Việt Nam do khách tự gõ, chuẩn hoá về 10 số."""
    out = []
    for m in PHONE_RE.finditer(text):
        digits = re.sub(r"\D", "", m.group())
        if digits.startswith("84"):
            digits = "0" + digits[2:]
        if re.fullmatch(r"0[35789]\d{8}", digits) and digits not in out:
            out.append(digits)
    return out


def find_orders(text: str) -> list[str]:
    return list(dict.fromkeys(f"SM{d}" for d in ORDER_RE.findall(text)))


def mask_phone(phone: str) -> str:
    return phone[:3] + "****" + phone[-3:]


def mask_phones(text: str) -> str:
    """Che số điện thoại trước khi ghi log."""
    return PHONE_RE.sub(lambda m: mask_phone(re.sub(r"\D", "", m.group())), text)
