"""Trace và audit log dạng JSONL, do code ghi chứ không nhờ model tự kể lại.

- logs/trace/<run_id>.jsonl : mỗi dòng một span (model call, tool call, review, duyệt...).
- logs/audit.jsonl          : mọi lời gọi Tool GHI (mức 2, 3), kể cả lời gọi bị chặn,
                              cùng các quyết định duyệt và cảnh báo Injection.
Số điện thoại bị che trước khi ghi.
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime
from pathlib import Path

from .store import append_jsonl
from .text import mask_phones


def new_run_id() -> str:
    return f"r-{datetime.now():%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:6]}"


def _clean(row: dict) -> dict:
    return json.loads(mask_phones(json.dumps(row, ensure_ascii=False, default=str)))


class Tracer:
    def __init__(self, log_dir: Path, run_id: str | None = None):
        self.log_dir = log_dir
        self.run_id = run_id or new_run_id()
        self.trace_path = log_dir / "trace" / f"{self.run_id}.jsonl"
        self.audit_path = log_dir / "audit.jsonl"

    def _row(self, type_: str, fields: dict) -> dict:
        return _clean({"run_id": self.run_id, "ts": datetime.now().isoformat(timespec="milliseconds"),
                       "type": type_, **fields})

    def span(self, type_: str, **fields) -> None:
        append_jsonl(self.trace_path, self._row(type_, fields))

    def audit(self, event: str, **fields) -> None:
        row = self._row(event, fields)
        append_jsonl(self.audit_path, row)
        append_jsonl(self.trace_path, {**row, "type": "audit", "event": event})
