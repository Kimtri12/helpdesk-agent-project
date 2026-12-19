"""Helpdesk Agent · Sao Mai Mobile.

    python main.py "Đơn SM10234 của mình tới đâu rồi?"     # một tin nhắn
    python main.py                                         # trò chuyện nhiều lượt
    python main.py --session lan                           # đặt tên phiên, mở lại được sau khi tắt
    python main.py --mcp                                   # gọi API đơn hàng qua MCP Server
    python main.py --pending                               # nhân viên: xem yêu cầu chờ duyệt
    python main.py --approve lan [--amount 8000000]        # nhân viên: duyệt (có thể giảm số tiền)
    python main.py --reject lan --note "cần kiểm tra máy"  # nhân viên: từ chối

Thêm -v để xem từng bước của vòng lặp.
"""

import argparse
import sys
import uuid

from helpdesk.config import Settings
from helpdesk.workflow import Helpdesk, Reply, vnd


def show(r: Reply) -> None:
    print(f"\nSao Mai> {r.text}\n")


def show_proposal(thread: str, p: dict) -> None:
    what = "Hoàn tiền" if p["resolution"] == "refund" else "Đổi máy"
    print(f"  [CHỜ DUYỆT] phiên {thread}: {what} đơn {p['order_id']} · {', '.join(p['items'])}\n"
          f"              lý do {p['reason']} · đã nhận {p['days_since_delivery']} ngày · "
          f"số tiền {vnd(p['amount_vnd'])} · căn cứ [{p['policy']}]")


def ask_staff(h: Helpdesk, thread: str) -> None:
    """Đóng vai nhân viên ngay trong cửa sổ chat, cho tiện demo."""
    show_proposal(thread, h.pending(thread))
    choice = input("  Nhân viên duyệt? [y = duyệt / n = từ chối / Enter = để sau] ").strip().lower()
    if choice == "y":
        show(h.decide(thread, "approve"))
    elif choice == "n":
        show(h.decide(thread, "reject", note=input("  Lý do từ chối: ").strip()))
    else:
        print(f"  Đã lưu checkpoint. Duyệt sau bằng: python main.py --approve {thread}\n")


def chat(h: Helpdesk, thread: str) -> None:
    print(f"Sao Mai Mobile · phiên {thread} · gõ 'thoat' để kết thúc")
    if h.pending(thread):
        ask_staff(h, thread)
    while True:
        try:
            message = input("Khách> ").strip()
        except (EOFError, KeyboardInterrupt):
            return
        if message.lower() in ("thoat", "thoát", "exit", "quit"):
            return
        if message:
            r = h.send(message, thread)
            show(r)
            if r.proposal:
                ask_staff(h, thread)


def main() -> None:
    for stream in (sys.stdin, sys.stdout):
        stream.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description="Helpdesk Agent · Sao Mai Mobile")
    p.add_argument("message", nargs="?", help="Tin nhắn của khách; bỏ trống để trò chuyện")
    p.add_argument("--session", help="Tên phiên")
    p.add_argument("--mcp", action="store_true", help="Gọi API đơn hàng qua MCP Server")
    p.add_argument("-v", "--verbose", action="store_true", help="In từng bước của vòng lặp")
    p.add_argument("--pending", action="store_true", help="Liệt kê yêu cầu chờ duyệt")
    p.add_argument("--approve", metavar="PHIEN", help="Duyệt yêu cầu của phiên")
    p.add_argument("--reject", metavar="PHIEN", help="Từ chối yêu cầu của phiên")
    p.add_argument("--amount", type=int, help="Số tiền hoàn thấp hơn đề xuất (đồng)")
    p.add_argument("--note", default="", help="Ghi chú cho khách khi từ chối")
    p.add_argument("--by", default="nhanvien01", help="Mã nhân viên duyệt")
    a = p.parse_args()

    h = Helpdesk(Settings(use_mcp=a.mcp), log=print if a.verbose else lambda s: None)
    try:
        if a.pending:
            rows = h.pending_threads()
            for thread, proposal in rows:
                show_proposal(thread, proposal)
            print(f"{len(rows)} yêu cầu chờ duyệt.")
        elif a.approve or a.reject:
            show(h.decide(a.approve or a.reject, "approve" if a.approve else "reject",
                          by=a.by, amount=a.amount, note=a.note))
        elif a.message:
            thread = a.session or uuid.uuid4().hex[:8]
            r = h.send(a.message, thread)
            show(r)
            if r.proposal:
                show_proposal(thread, r.proposal)
                print(f"  Duyệt:   python main.py --approve {thread}\n  Từ chối: python main.py --reject {thread}")
        else:
            chat(h, a.session or uuid.uuid4().hex[:8])
    except ValueError as err:
        sys.exit(f"Lỗi: {err}")
    finally:
        h.close()


if __name__ == "__main__":
    main()
