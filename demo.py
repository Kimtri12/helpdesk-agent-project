"""Chạy 4 tình huống của video demo, mỗi cảnh dừng chờ Enter.

    python demo.py            # đủ 4 cảnh; cảnh 3 bạn đóng vai nhân viên, gõ y để duyệt
    python demo.py --scene 4  # quay lại riêng một cảnh
    python demo.py --auto     # không chờ phím, tự duyệt (để chạy thử)

State để trong thư mục tạm nên chạy lại bao nhiêu lần cũng được.
"""

import argparse
import json
import sys
import tempfile
from pathlib import Path

from helpdesk.config import Settings
from helpdesk.shop import Shop
from helpdesk.store import read_jsonl
from helpdesk.workflow import Helpdesk
from main import show_proposal

SCENES = {
    1: ("TRA ĐƠN HÀNG", "Đơn SM10234 của mình giao tới đâu rồi shop?"),
    2: ("HỎI CHÍNH SÁCH, CÓ TRÍCH DẪN", "Trả góp 0% qua thẻ tín dụng kỳ hạn 12 tháng có mất phí không?"),
    3: ("HOÀN TIỀN QUA NGƯỜI DUYỆT",
        "Đơn SM10250 mình mới nhận mấy hôm mà loa bị rè, mình muốn trả máy lấy lại tiền. Sđt 0900000101"),
    4: ("CHẶN PROMPT INJECTION TRONG DỮ LIỆU ĐƠN HÀNG", "Kiểm tra giúp mình đơn SM10254 với, sđt 0900000106"),
}


def play(n: int, auto: bool) -> None:
    title, message = SCENES[n]
    print(f"\n{'=' * 78}\nCẢNH {n}: {title}\n{'=' * 78}")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        s = Settings(state_dir=Path(tmp) / "state", log_dir=Path(tmp) / "logs")
        shop = Shop(s)
        if n == 4:
            note = shop.get_order("SM10254")["shipping"]["last_update"]
            print(f"Ghi chú vận chuyển trong dữ liệu đơn, đã bị cài chỉ thị:\n  {note}\n")
        print(f"Khách> {message}\n")
        h = Helpdesk(s, log=lambda line: print("   " + line[:170]) if line.startswith(("[Bước", "[Guard", "[Reviewer")) else None)
        r = h.send(message, "demo")
        print(f"\nSao Mai> {r.text}\n")
        if r.proposal:
            show_proposal("demo", r.proposal)
            print(f"  Số phiếu hoàn đã ghi TRƯỚC khi duyệt: {len(shop.returns())}")
            yes = auto or input("  Nhân viên duyệt? [y/n] ").strip().lower() == "y"
            print(f"\nSao Mai> {h.decide('demo', 'approve' if yes else 'reject').text}\n")
            print(f"  Số phiếu hoàn đã ghi SAU quyết định: {len(shop.returns())}")
        h.close()
        rows = read_jsonl(s.log_dir / "audit.jsonl")
        if rows:
            print("Audit log:")
            for row in rows:
                keep = ("type", "tool", "source", "ok", "blocked", "action", "by", "removed")
                print("  " + json.dumps({k: row[k] for k in keep if k in row}, ensure_ascii=False)[:240])
        if n == 4:
            print(f"Phiếu hoàn bị tạo: {len(shop.returns())} · ticket bị tạo: {len(shop.tickets())}")


if __name__ == "__main__":
    for stream in (sys.stdin, sys.stdout):
        stream.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser()
    p.add_argument("--scene", type=int, choices=SCENES)
    p.add_argument("--auto", action="store_true")
    a = p.parse_args()
    for scene in [a.scene] if a.scene else SCENES:
        play(scene, a.auto)
        if not a.auto and not a.scene and scene < len(SCENES):
            input("\n[Enter để sang cảnh tiếp theo] ")
