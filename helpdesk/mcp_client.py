"""MCP Client phía Host: khởi động mcp_server.py qua stdio và gọi Tool bằng giao thức MCP.

Vòng lặp Agent chạy đồng bộ, MCP SDK chạy async, nên phiên kết nối sống trong một luồng riêng.
"""

from __future__ import annotations

import asyncio
import os
import sys
import threading

from fastmcp import Client
from fastmcp.client.transports import StdioTransport

from .config import ROOT, Settings

# Không đưa API key của model sang tiến trình server.
_SECRET = ("KEY", "TOKEN", "SECRET", "PASSWORD")


class MCPShop:
    def __init__(self, settings: Settings):
        env = {k: v for k, v in os.environ.items() if not any(s in k.upper() for s in _SECRET)}
        env |= {"HELPDESK_STATE_DIR": str(settings.state_dir), "PYTHONIOENCODING": "utf-8"}
        self._loop = asyncio.new_event_loop()
        threading.Thread(target=self._loop.run_forever, daemon=True).start()
        self._client = Client(StdioTransport(sys.executable, [str(ROOT / "mcp_server.py")], env=env))
        self._wait(self._client.__aenter__())
        self.tools = [t.name for t in self._wait(self._client.list_tools())]  # tools/list

    def _wait(self, coro, timeout: float = 60):
        return asyncio.run_coroutine_threadsafe(coro, self._loop).result(timeout)

    def call(self, name: str, args: dict) -> dict:
        """tools/call; kết quả vẫn là dữ liệu không tin cậy, Toolbox quét trước khi đưa vào context."""
        args = {k: v for k, v in args.items() if v is not None}
        return self._wait(self._client.call_tool(name, args)).structured_content

    def close(self) -> None:
        self._wait(self._client.__aexit__(None, None, None))
        self._loop.call_soon_threadsafe(self._loop.stop)
