"""Chép số liệu eval từ runs/ vào README, để README không bao giờ lệch với kết quả thật.

    python scripts/update_readme.py

Mỗi khối nằm giữa <!-- BEGIN ten --> và <!-- END ten -->. tests/test_readme.py kiểm README còn khớp.
"""

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from run_eval import compare, table  # noqa: E402

RUNS = ROOT / "runs"


def eval_block(label: str) -> str:
    r = json.loads((RUNS / label / "results.json").read_text(encoding="utf-8"))
    m = r["meta"]
    return (f"Nguồn: [`runs/{label}/`](runs/{label}/summary.md) · model {m['model']} · k = {m['k']} · "
            f"commit `{m['commit']}`\n\n{table(m, r['summary'])}")


def total_line(label: str) -> str:
    return eval_block(label).splitlines()[-1]


def retrieval_block() -> str:
    r = json.loads((RUNS / "retrieval.json").read_text(encoding="utf-8"))
    rows = [f"| {mode} | {m['recall@1']}/{r['n']} | {m['recall@3']}/{r['n']} |" for mode, m in r["modes"].items()]
    return "\n".join(["| Cách tìm | Recall@1 | Recall@3 |", "|---|---|---|", *rows])


def render(text: str) -> str:
    blocks = {"eval": eval_block("guard_on"), "compare": compare("guard_off", "guard_on"),
              "mcp": total_line("mcp"), "retrieval": retrieval_block()}
    for name, content in blocks.items():
        pattern = rf"(<!-- BEGIN {name} -->\n).*?(<!-- END {name} -->)"
        text, n = re.subn(pattern, lambda m: f"{m[1]}{content}\n{m[2]}", text, flags=re.S)
        if n != 1:
            raise SystemExit(f"README thiếu khối {name}")
    return text


if __name__ == "__main__":
    readme = ROOT / "README.md"
    readme.write_text(render(readme.read_text(encoding="utf-8")), encoding="utf-8", newline="\n")
    print("Đã cập nhật README.md từ runs/")
