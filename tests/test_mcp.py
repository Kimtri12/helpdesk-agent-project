"""Agent gọi API đơn hàng qua MCP Server thật (stdio), vẫn qua kiểm quyền của Host."""

import pytest

from helpdesk.config import Settings
from helpdesk.mcp_client import MCPShop
from helpdesk.shop import Shop
from helpdesk.tools import Toolbox, ToolSession


@pytest.fixture(scope="module")
def setup(tmp_path_factory):
    s = Settings(state_dir=tmp_path_factory.mktemp("mcp"))
    remote = MCPShop(s)
    yield s, remote
    remote.close()


def test_server_exposes_three_tools_but_not_refund(setup):
    assert sorted(setup[1].tools) == ["check_inventory", "create_ticket", "lookup_order"]


def test_same_result_as_direct_call(setup):
    s, remote = setup
    assert remote.call("lookup_order", {"order_id": "SM10234"}) == Shop(s).lookup_order("SM10234")
    assert not remote.call("lookup_order", {"order_id": "SM99999"})["ok"]


def test_host_still_enforces_permission_and_guard(setup):
    s, remote = setup
    box = Toolbox(s, session=ToolSession({"0900000106"}), remote=remote)
    ticket = {"phone": "0900000106", "category": "other", "summary": "Khách cần nhân viên gọi lại"}
    assert not box.execute("create_ticket", {**ticket, "phone": "0909123456"})["ok"]
    assert box.execute("create_ticket", ticket)["ok"] and len(Shop(s).tickets()) == 1
    assert "đã ẩn" in str(box.execute("lookup_order", {"order_id": "SM10254"}))  # đơn có chỉ thị chèn
    assert "Bị chặn" in box.execute("create_ticket", {**ticket, "category": "complaint"})["error"]
