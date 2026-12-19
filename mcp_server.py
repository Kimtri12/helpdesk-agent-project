"""Tính năng 9: API đơn hàng của shop dưới dạng MCP Server (FastMCP, stdio).

    python mcp_server.py                                            # client tự khởi động tiến trình này
    npx @modelcontextprotocol/inspector python mcp_server.py        # xem bằng Inspector

Server chỉ bọc API có sẵn. Kiểm quyền, quét Injection, audit và người duyệt nằm ở phía Host (Agent).
Ghi phiếu đổi trả KHÔNG được đưa ra đây: chỉ workflow ghi, sau khi nhân viên duyệt.
"""

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from fastmcp import FastMCP  # noqa: E402

from helpdesk.config import ROOT, Settings  # noqa: E402
from helpdesk.shop import Shop  # noqa: E402

settings = Settings(state_dir=Path(os.getenv("HELPDESK_STATE_DIR") or ROOT / "state"))
shop = Shop(settings)
mcp = FastMCP("sao-mai-mobile-shop")


@mcp.tool(annotations={"readOnlyHint": True})
def lookup_order(order_id: str | None = None, phone: str | None = None) -> dict:
    """Tra cứu đơn hàng theo mã đơn (vd SM10234) và/hoặc số điện thoại đặt hàng. Chỉ đọc."""
    return shop.lookup_order(order_id, phone)


@mcp.tool(annotations={"readOnlyHint": True})
def check_inventory(product: str, color: str | None = None, storage: str | None = None) -> dict:
    """Tra tồn kho và giá theo tên sản phẩm, màu, dung lượng (vd iPhone 15, đen, 128GB). Chỉ đọc."""
    return shop.check_inventory(product, color, storage)


@mcp.tool(annotations={"readOnlyHint": False, "destructiveHint": False, "idempotentHint": True})
def create_ticket(phone: str, category: str, summary: str, order_id: str | None = None) -> dict:
    """Tạo ticket cho nhân viên xử lý. GHI dữ liệu; gọi lại với cùng nội dung không tạo trùng."""
    return shop.create_ticket(phone, category, summary, order_id)


@mcp.resource("shop://policies/{doc_id}")
def policy(doc_id: str) -> str:
    """Nguyên văn một tài liệu chính sách, vd shop://policies/doi_tra."""
    docs = {p.stem: p for p in (settings.data_dir / "policies").glob("*.md")}
    return docs[doc_id].read_text(encoding="utf-8")


if __name__ == "__main__":
    mcp.run(show_banner=False)
