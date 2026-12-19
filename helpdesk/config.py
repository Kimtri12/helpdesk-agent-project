"""Cấu hình của Agent: đường dẫn dữ liệu và công tắc bật/tắt từng lớp harness.

Mọi thứ phụ thuộc môi trường đi qua Settings, nhờ đó eval chạy mỗi lượt trên một
thư mục state riêng, và so sánh được "trước / sau" khi đổi đúng một yếu tố.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


@dataclass
class Settings:
    data_dir: Path = ROOT / "data"
    skills_dir: Path = ROOT / "skills"
    state_dir: Path = ROOT / "state"      # dữ liệu Agent ghi ra: memory, ticket, phiếu đổi trả, checkpoint
    log_dir: Path = ROOT / "logs"         # trace/<run_id>.jsonl và audit.jsonl
    extra_policy_dirs: list[Path] = field(default_factory=list)  # tài liệu nạp thêm (fixture của eval)

    step_budget: int = 8                  # số bước tối đa của vòng lặp trong một lượt
    max_review_rounds: int = 2            # số lần soạn tối đa trước khi chuyển người
    guard: bool = True                    # quét chỉ thị chèn trong dữ liệu + chặn Tool ghi khi bị nhiễm
    reviewer: bool = True                 # kiểm câu trả lời trước khi gửi
    use_mcp: bool = False                 # gọi API đơn hàng qua MCP Server thay cho import trực tiếp

    @property
    def today(self) -> date:
        """Ngày mô phỏng của shop. Cố định trong data/shop.json để hạn 7 ngày / 30 ngày
        của dữ liệu mẫu không đổi theo ngày chạy; ghi đè bằng biến HELPDESK_TODAY."""
        raw = os.getenv("HELPDESK_TODAY") or json.loads(
            (self.data_dir / "shop.json").read_text(encoding="utf-8")
        )["today"]
        return date.fromisoformat(raw)
