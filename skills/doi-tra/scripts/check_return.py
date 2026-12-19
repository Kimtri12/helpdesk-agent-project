"""Bước kiểm của skill đổi trả: quyết định bằng code, không để model tự tính.

    python skills/doi-tra/scripts/check_return.py SM10250 defect refund

Luật ở đây phải khớp data/policies/doi_tra.md (bản 3.0).
"""

from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path

REFUND_DAYS, EXCHANGE_DAYS, CHANGE_MIND_FEE = 7, 30, 10  # ngày, ngày, %


def no(message: str, hint: str, source: str) -> dict:
    return {"ok": False, "error": message, "hint": hint, "policy": source}


def check_return(order: dict, reason: str, resolution: str, today: date, clearance_skus: set[str]) -> dict:
    """Trả {"ok": True, "amount_vnd", ...} nếu đủ điều kiện, ngược lại {"ok": False, "error", "hint"}."""
    status = order["status"]
    if status in ("pending", "confirmed"):
        return no("Đơn chưa giao nên chưa có gì để đổi trả.",
                  "Nếu khách muốn huỷ, tạo ticket cancel_order.", "hoan_tien#3")
    if status == "shipping":
        return no("Đơn đang trên đường giao.",
                  "Hướng dẫn khách từ chối nhận hàng; shop hoàn tiền khi hàng về kho.", "hoan_tien#3")
    if status == "cancelled":
        return no("Đơn đã huỷ trước đó.", "Không đổi trả được đơn đã huỷ.", "hoan_tien#3")
    if reason == "user_damage":
        return no("Hư hỏng do người dùng không được đổi trả.",
                  "Đề xuất sửa chữa có tính phí, tạo ticket warranty nếu khách đồng ý.", "doi_tra#4")

    days = (today - date.fromisoformat(order["shipping"]["delivered_at"])).days
    if reason == "change_mind":
        for item in order["items"]:
            if item["sku"] in clearance_skus:
                return no("Hàng xả kho không được trả vì đổi ý.", "Giải thích điều khoản cho khách.", "doi_tra#4")
            if "tai nghe" in item["name"].lower():
                return no("Tai nghe đã mở hộp không được trả vì đổi ý.", "Giải thích điều khoản cho khách.", "doi_tra#4")
    if days > EXCHANGE_DAYS:
        return no(f"Đơn đã nhận {days} ngày, quá hạn đổi trả.",
                  "Nếu máy lỗi, chuyển sang bảo hành bằng ticket warranty.", "doi_tra#2")
    if days > REFUND_DAYS and not (reason == "defect" and resolution == "exchange"):
        hint = ("Đề xuất đổi máy (resolution = exchange) nếu khách đồng ý."
                if reason == "defect" else "Giải thích điều khoản cho khách.")
        return no(f"Đơn đã nhận {days} ngày, quá hạn {REFUND_DAYS} ngày.", hint,
                  "doi_tra#2" if reason == "defect" else "doi_tra#1")

    amount = 0
    if resolution == "refund":
        fee = CHANGE_MIND_FEE if reason == "change_mind" else 0
        amount = order["total"] * (100 - fee) // 100
    return {"ok": True, "days_since_delivery": days, "amount_vnd": amount,
            "policy": "doi_tra#3" if reason == "change_mind" else "doi_tra#2"}


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    data = Path(__file__).resolve().parents[3] / "data"
    load = lambda name: json.loads((data / name).read_text(encoding="utf-8"))  # noqa: E731
    order_id, reason_, resolution_ = sys.argv[1:4]
    order_ = next(o for o in load("orders.json") if o["order_id"] == order_id)
    result = check_return(order_, reason_, resolution_, date.fromisoformat(load("shop.json")["today"]),
                          {i["sku"] for i in load("inventory.json") if i.get("clearance")})
    print(json.dumps(result, ensure_ascii=False, indent=2))
    sys.exit(0 if result["ok"] else 1)
