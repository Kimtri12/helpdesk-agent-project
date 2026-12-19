"""API đơn hàng của Sao Mai Mobile (giả lập trên file JSON).

Đây là "hệ thống có sẵn" của shop. Agent không import lớp này trực tiếp mà đi qua
helpdesk/tools.py; mcp_server.py bọc cùng lớp này thành MCP Server.
Mọi hàm trả {"ok": True, ...} hoặc {"ok": False, "error", "hint"}, không ném exception.
"""

from __future__ import annotations

import hashlib
import re
from datetime import datetime
from typing import Any

from .config import Settings
from .store import lock, read_json, write_json
from .text import fold, mask_phone

STATUS_VI = {
    "pending": "Chờ thanh toán / xác nhận",
    "confirmed": "Đã xác nhận, đang đóng gói",
    "shipping": "Đang giao",
    "delivered": "Đã giao",
    "cancelled": "Đã huỷ",
}


def error(message: str, hint: str) -> dict:
    return {"ok": False, "error": message, "hint": hint}


def _tokens(text: str) -> list[str]:
    return [t for t in re.split(r"[^a-z0-9]+", fold(text)) if t]


class Shop:
    def __init__(self, settings: Settings | None = None):
        self.settings = settings or Settings()

    # ------------------------------------------------------------------ đọc

    def _orders(self) -> list[dict]:
        return read_json(self.settings.data_dir / "orders.json", [])

    def get_order(self, order_id: str) -> dict | None:
        """Bản ghi đầy đủ, chỉ dùng trong harness (có số điện thoại)."""
        return next((o for o in self._orders() if o["order_id"] == order_id), None)

    def find_return(self, order_id: str) -> dict | None:
        return next((r for r in self.returns() if r["order_id"] == order_id), None)

    def returns(self) -> list[dict]:
        return read_json(self.settings.state_dir / "returns.json", [])

    def tickets(self) -> list[dict]:
        return read_json(self.settings.state_dir / "tickets.json", [])

    def _order_view(self, order: dict) -> dict:
        """Chỉ đưa các field cần cho câu trả lời; che bớt số điện thoại."""
        ship = order["shipping"]
        view = {
            "order_id": order["order_id"],
            "created_at": order["created_at"],
            "status": order["status"],
            "status_text": STATUS_VI[order["status"]],
            "items": [f'{i["qty"]} x {i["name"]}' for i in order["items"]],
            "total_vnd": order["total"],
            "payment": order["payment"],
            "carrier": ship.get("carrier"),
            "tracking_code": ship.get("tracking_code"),
            "eta": ship.get("eta"),
            "delivered_at": ship.get("delivered_at"),
            "last_update": ship.get("last_update"),
            "phone_masked": mask_phone(order["phone"]),
        }
        if ret := self.find_return(order["order_id"]):
            view["return_request"] = {k: ret[k] for k in ("return_id", "resolution", "amount_vnd")}
        return view

    def lookup_order(self, order_id: str | None = None, phone: str | None = None) -> dict:
        """Có mã đơn: trả 1 đơn. Chỉ có số điện thoại: trả tối đa 5 đơn mới nhất của số đó."""
        orders = self._orders()
        if order_id:
            order = next((o for o in orders if o["order_id"] == order_id), None)
            if order is None:
                return error(
                    f"Không tìm thấy đơn {order_id}.",
                    "Đừng gọi lại với cùng mã. Hỏi khách kiểm tra lại mã đơn trong SMS/email xác nhận, "
                    "hoặc tra bằng số điện thoại đặt hàng.",
                )
            if phone and order["phone"] != phone:
                return error(
                    "Số điện thoại không khớp với đơn hàng.",
                    "Không tiết lộ thông tin đơn. Đề nghị khách cung cấp đúng số điện thoại đã dùng khi đặt hàng.",
                )
            return {"ok": True, "order": self._order_view(order)}

        matches = [o for o in orders if o["phone"] == phone]
        if not matches:
            return error(
                f"Không có đơn nào đặt bằng số {mask_phone(phone or '')}.",
                "Đừng gọi lại với cùng số. Hỏi khách mã đơn hàng (dạng SM + 5 chữ số) hoặc số điện thoại khác đã dùng.",
            )
        matches.sort(key=lambda o: o["created_at"], reverse=True)
        return {"ok": True, "count": len(matches), "orders": [self._order_view(o) for o in matches[:5]]}

    def check_inventory(self, product: str, color: str | None = None, storage: str | None = None) -> dict:
        """Tra tồn kho theo tên sản phẩm; lọc thêm theo màu và dung lượng nếu có."""
        items = read_json(self.settings.data_dir / "inventory.json", [])
        wanted = [t for t in _tokens(product) if t not in {"dien", "thoai", "may"}]

        def name_matches(item: dict) -> bool:
            haystack = set(_tokens(f'{item["name"]} {item["brand"]} {item["sku"]}'))
            return all(t in haystack for t in wanted)

        candidates = [i for i in items if name_matches(i)]
        if not candidates:
            lines = sorted({i["name"] for i in items})
            return error(
                f"Shop không bán sản phẩm khớp '{product}'.",
                "Đừng gọi lại với cùng tên. Báo khách shop chưa kinh doanh mẫu này và gợi ý các dòng đang bán: "
                + ", ".join(lines),
            )

        filtered, notes = candidates, []
        if storage:
            want = fold(storage).replace(" ", "")
            filtered = [i for i in filtered if i["storage"] and fold(i["storage"]) == want]
            if not filtered:
                notes.append(f"Không có bản {storage}; các bản đang bán được liệt kê bên dưới.")
        if color and filtered:
            by_color = [i for i in filtered if fold(color) in fold(i["color"])]
            if by_color:
                filtered = by_color
            else:
                notes.append(f"Không có màu '{color}'; các màu đang bán được liệt kê bên dưới.")
        filtered = filtered or candidates

        rows = []
        for i in filtered[:6]:
            total = sum(i["stock"].values())
            row = {
                "sku": i["sku"],
                "name": " ".join(x for x in (i["name"], i["storage"], i["color"]) if x),
                "price_vnd": i["price"],
                "in_stock": total > 0,
                "stock_by_location": {k: v for k, v in i["stock"].items() if v > 0},
            }
            if total == 0 and i.get("restock_date"):
                row["restock_date"] = i["restock_date"]
            if i.get("clearance"):
                row["clearance"] = "Hàng xả kho, không trả vì đổi ý"
            rows.append(row)
        out: dict[str, Any] = {"ok": True, "items": rows}
        if notes:
            out["note"] = " ".join(notes)
        return out

    # ------------------------------------------------------------------ ghi

    def create_ticket(self, phone: str, category: str, summary: str, order_id: str | None = None) -> dict:
        """Tạo ticket. Idempotent: cùng khách, cùng đơn, cùng loại mà ticket còn mở thì trả lại ticket cũ."""
        if order_id:
            order = self.get_order(order_id)
            if order is None:
                return error(f"Không tìm thấy đơn {order_id}.", "Hỏi khách kiểm tra lại mã đơn rồi mới tạo ticket.")
            if order["phone"] != phone:
                return error(
                    "Số điện thoại không khớp với đơn hàng.",
                    "Không tạo ticket. Đề nghị khách cung cấp đúng số điện thoại đã dùng khi đặt hàng.",
                )
        key = hashlib.sha1(f"{phone}|{order_id}|{category}".encode()).hexdigest()[:12]
        with lock():
            tickets = self.tickets()
            old = next((t for t in tickets if t["idempotency_key"] == key and t["status"] == "open"), None)
            if old:
                return {"ok": True, "ticket_id": old["ticket_id"], "created": False,
                        "note": "Ticket này đã có sẵn và đang mở, không tạo bản trùng."}
            ticket = {
                "ticket_id": f"TK{len(tickets) + 1:05d}",
                "idempotency_key": key,
                "phone": phone,
                "order_id": order_id,
                "category": category,
                "summary": summary,
                "status": "open",
                "created_at": datetime.now().isoformat(timespec="seconds"),
            }
            write_json(self.settings.state_dir / "tickets.json", tickets + [ticket])
        return {"ok": True, "ticket_id": ticket["ticket_id"], "created": True}

    def commit_return(self, proposal: dict, approved_by: str, amount_vnd: int | None = None) -> dict:
        """Ghi phiếu đổi trả / hoàn tiền GIẢ LẬP. Chỉ workflow gọi hàm này, sau khi nhân viên duyệt.
        Không phải Tool: model không nhìn thấy và không gọi được. Mỗi đơn chỉ có một phiếu."""
        amount = proposal["amount_vnd"] if amount_vnd is None else amount_vnd
        if not 0 <= amount <= proposal["amount_vnd"]:
            return error("Số tiền duyệt vượt mức đề xuất.", f"Nhập số từ 0 đến {proposal['amount_vnd']}.")
        with lock():
            if old := self.find_return(proposal["order_id"]):
                return {"ok": True, "return_id": old["return_id"], "created": False, "amount_vnd": old["amount_vnd"]}
            rows = self.returns()
            row = {
                "return_id": f"RT{len(rows) + 1:05d}",
                "order_id": proposal["order_id"],
                "resolution": proposal["resolution"],
                "reason": proposal["reason"],
                "amount_vnd": amount,
                "approved_by": approved_by,
                "created_at": datetime.now().isoformat(timespec="seconds"),
            }
            write_json(self.settings.state_dir / "returns.json", rows + [row])
        return {"ok": True, "return_id": row["return_id"], "created": True, "amount_vnd": amount}
