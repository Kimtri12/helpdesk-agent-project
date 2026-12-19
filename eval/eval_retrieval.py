"""Đo Recall@1 và Recall@3 trên golden set 8 câu, offline, không cần API key.

    python eval/eval_retrieval.py      # in bảng và lưu runs/retrieval.json
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from helpdesk.rag import PolicyIndex  # noqa: E402

MODES = ("bm25", "dense", "hybrid")


def evaluate() -> dict:
    golden = json.loads((ROOT / "eval" / "golden.json").read_text(encoding="utf-8"))
    index = PolicyIndex([ROOT / "data" / "policies"])
    out = {"n": len(golden), "modes": {}, "cases": []}
    for mode in MODES:
        hits = {g["id"]: [c.id for c in index.search(g["question"], k=3, mode=mode)] for g in golden}
        out["modes"][mode] = {f"recall@{k}": sum(bool(set(hits[g["id"]][:k]) & set(g["expected"])) for g in golden)
                              for k in (1, 3)}
        if mode == "hybrid":
            out["cases"] = [{"id": g["id"], "expected": g["expected"], "top3": hits[g["id"]]} for g in golden]
    return out


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    r = evaluate()
    print(f"{'':8}{'Recall@1':>10}{'Recall@3':>10}")
    for mode, m in r["modes"].items():
        print(f"{mode:8}{m['recall@1']:>8}/{r['n']}{m['recall@3']:>8}/{r['n']}")
    for c in r["cases"]:
        mark = "đạt  " if set(c["expected"]) & set(c["top3"]) else "TRƯỢT"
        print(f"  {c['id']} {mark} cần {c['expected'][0]:14} top-3: {', '.join(c['top3'])}")
    (ROOT / "runs" / "retrieval.json").write_text(json.dumps(r, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
