"""Tính năng 7: workflow LangGraph bọc vòng lặp Agent, có người duyệt và checkpoint.

    intake -> agent -> review -> finalize
                 |        |-> agent (soạn lại, tối đa max_review_rounds)
                 |        '-> handoff -> finalize
                 |-> approve [interrupt] -> settle (GHI) -> finalize
                 '-> handoff -> finalize

approve chỉ hỏi người, không ghi gì. Việc ghi nằm ở node settle phía sau, nên khi chạy tiếp
(node chứa interrupt bị chạy lại từ đầu) không thể hoàn tiền hai lần.
"""

from __future__ import annotations

import json
import sqlite3
import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Callable, TypedDict

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from .agent import HANDOFF, SYSTEM_PROMPT, ChatFn, run_agent
from .audit import Tracer, new_run_id
from .classifier import classify
from .config import Settings
from .guard import scan
from .memory import Memory, extract_facts, render
from .reviewer import check_answer, llm_review, neutral_address
from .store import append_jsonl
from .structured import CompleteFn
from .text import find_orders, find_phones
from .tools import Toolbox, ToolSession

HISTORY_TURNS = 6  # số lượt cũ giữ trong context


class State(TypedDict, total=False):
    # sống qua các lượt của một phiên
    thread: str
    phones: list[str]
    order_id: str | None
    history: list[dict]
    pending_facts: dict[str, str]
    # đặt lại ở đầu mỗi lượt
    message: str
    run_id: str
    tainted: bool
    intent: str | None
    known: str
    messages: list[dict]
    observations: list[dict]
    sources: dict[str, str]
    skills: list[str]
    draft: str
    attempts: int
    stop_reason: str
    issues: list[str]
    proposal: dict | None
    decision: dict | None
    reply: str
    outcome: str  # answered | returned | rejected | handoff


@dataclass
class Reply:
    text: str
    outcome: str  # như State.outcome, hoặc waiting_approval
    thread: str
    run_id: str
    proposal: dict | None = None


def vnd(amount: int) -> str:
    return f"{amount:,}đ".replace(",", ".")


class Helpdesk:
    def __init__(self, settings: Settings | None = None, *, chat: ChatFn | None = None,
                 complete: CompleteFn | None = None, log: Callable[[str], None] = lambda s: None):
        self.settings = settings or Settings()
        self.chat, self.complete, self.log = chat, complete, log
        self.memory = Memory(self.settings)
        self.mcp = None
        if self.settings.use_mcp:
            from .mcp_client import MCPShop
            self.mcp = MCPShop(self.settings)
        self.settings.state_dir.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(self.settings.state_dir / "checkpoints.sqlite", check_same_thread=False)
        self.saver = SqliteSaver(self._db)
        self.graph = self._build()

    def close(self) -> None:
        if self.mcp:
            self.mcp.close()
        self._db.close()

    # ------------------------------------------------------------------ đồ thị

    def _build(self):
        g = StateGraph(State)
        for name in ("intake", "agent", "review", "approve", "settle", "handoff", "finalize"):
            g.add_node(name, getattr(self, f"_{name}"))
        g.add_edge(START, "intake")
        g.add_edge("intake", "agent")
        g.add_conditional_edges("agent", _after_agent, ["approve", "handoff", "review"])
        g.add_conditional_edges("review", self._after_review, ["finalize", "agent", "handoff"])
        g.add_edge("approve", "settle")
        g.add_edge("settle", "finalize")
        g.add_edge("handoff", "finalize")
        g.add_edge("finalize", END)
        return g.compile(checkpointer=self.saver)

    def _tracer(self, s: State) -> Tracer:
        return Tracer(self.settings.log_dir, s["run_id"])

    def _intake(self, s: State) -> State:
        """Lấy số điện thoại, mã đơn từ lời khách bằng code và quét chỉ thị vượt quyền."""
        message, tracer = s["message"], self._tracer(s)
        phones = list(dict.fromkeys([*find_phones(message), *s.get("phones", [])]))
        orders = find_orders(message)
        tainted = self.settings.guard and scan(message, user=True)
        tracer.span("user_message", thread=s["thread"], message=message)
        if tainted:
            tracer.audit("injection_detected", source="user_message", removed=[message])
            self.log("[Guard] Tin nhắn có dấu hiệu đòi vượt quyền: khoá mọi Tool ghi trong lượt này.")
        return {"phones": phones, "order_id": orders[0] if orders else s.get("order_id"), "tainted": tainted,
                "history": s.get("history", []), "pending_facts": s.get("pending_facts", {}),
                "intent": None, "known": "", "messages": [], "observations": [], "sources": {}, "skills": [],
                "draft": "", "attempts": 0, "stop_reason": "", "issues": [], "proposal": None, "decision": None,
                "reply": "", "outcome": ""}

    def _context(self, s: State, intent: str) -> str:
        lines = [f"- Hôm nay: {self.settings.today.isoformat()}"]
        if s["phones"]:
            lines.append(f"- Số điện thoại khách đã cung cấp: {s['phones'][0]}")
        if s.get("order_id"):
            lines.append(f"- Mã đơn đang nói tới: {s['order_id']}")
        if s["phones"] and (facts := self.memory.recall(s["phones"][0], intent)):
            lines.append("- Khách quay lại, đã biết từ phiên trước:\n" + render(facts))
        return "\n".join(lines)

    def _agent(self, s: State) -> State:
        session = ToolSession(phones=set(s["phones"]), sources=dict(s["sources"]), skills=set(s["skills"]),
                              tainted=s["tainted"])
        toolbox = Toolbox(self.settings, self._tracer(s), session, remote=self.mcp)
        kw = dict(toolbox=toolbox, budget=self.settings.step_budget, chat=self.chat, log=self.log)
        known = s["known"]
        if s["issues"]:  # soạn lại theo góp ý của reviewer
            feedback = ("[Bộ kiểm duyệt nội bộ] Câu trả lời trên CHƯA được gửi vì:\n- " + "\n- ".join(s["issues"])
                        + "\nViết lại câu trả lời hoàn chỉnh cho khách, không nhắc tới việc kiểm duyệt.")
            r = run_agent(s["message"], resume=[*s["messages"], {"role": "user", "content": feedback}], **kw)
            intent = s["intent"]
        else:
            def classify_first(message):
                nonlocal known
                c = classify(message, self.complete)
                known = self._context(s, c.intent)
                toolbox.tracer.span("classification", **c.model_dump())
                return c

            # context cần intent để chọn fact, nên dựng ngay sau khi phân loại.
            r = run_agent(s["message"], classify_fn=classify_first, context=lambda: known, history=s["history"], **kw)
            intent = r.classification.intent if r.classification else None
        return {"messages": r.messages, "observations": s["observations"] + r.observations, "known": known,
                "sources": session.sources, "skills": sorted(session.skills), "tainted": session.tainted,
                "draft": r.answer, "attempts": s["attempts"] + 1, "stop_reason": r.stop_reason,
                "intent": intent, "proposal": r.proposal}

    def _review(self, s: State) -> State:
        reply = neutral_address(s["draft"], s["message"])
        if not self.settings.reviewer:
            return {"issues": [], "reply": reply, "outcome": "answered"}
        known = " ".join([s["message"], s["known"], *(h["content"] for h in s["history"])])
        issues = check_answer(
            s["draft"], sources=s["sources"], observations=s["observations"], known_text=known,
            phones=set(s["phones"]), system_prompt=SYSTEM_PROMPT, policy_question=s["intent"] == "policy_question",
            today=self.settings.today)
        by = "code"
        if not issues and s["sources"]:
            issues, by = llm_review(s["message"], s["draft"], s["sources"], s["observations"], self.complete), "llm"
        self._tracer(s).span("review", round=s["attempts"], by=by, approved=not issues, issues=issues,
                             draft=s["draft"])
        self.log(f"[Reviewer] vòng {s['attempts']}: {'đạt' if not issues else 'chưa đạt: ' + ' | '.join(issues)}")
        return {"issues": issues, "reply": reply, "outcome": "answered"}

    def _after_review(self, s: State) -> str:
        if not s["issues"]:
            return "finalize"
        return "agent" if s["attempts"] < self.settings.max_review_rounds else "handoff"

    def _approve(self, s: State) -> State:
        """Chỉ hỏi người. KHÔNG đặt hành động ghi nào ở đây."""
        return {"decision": interrupt(s["proposal"])}

    def _settle(self, s: State) -> State:
        """Thực hiện quyết định của nhân viên. Đây là nơi duy nhất ghi phiếu đổi trả."""
        p, d, tracer = s["proposal"], s["decision"], self._tracer(s)
        tracer.audit("approval", order_id=p["order_id"], proposed_vnd=p["amount_vnd"], **d)
        what = "hoàn tiền" if p["resolution"] == "refund" else "đổi máy"
        if d["action"] != "approve":
            note = f" Lý do: {d['note']}." if d.get("note") else ""
            return {"outcome": "rejected", "reply":
                    f"Dạ, yêu cầu {what} cho đơn {p['order_id']} chưa được duyệt.{note} "
                    "Nhân viên Sao Mai sẽ gọi lại để trao đổi thêm với anh/chị ạ."}
        r = Toolbox(self.settings).shop.commit_return(p, d["by"], d.get("amount"))
        tracer.audit("write_tool_call", tool="commit_return", args=p, blocked=False, ok=r["ok"], detail=r)
        if not r["ok"]:
            return {"outcome": "handoff", "reply": HANDOFF}
        if p["resolution"] == "refund":
            text = (f"Dạ, yêu cầu hoàn tiền cho đơn {p['order_id']} đã được duyệt, mã phiếu {r['return_id']}.\n"
                    f"- Số tiền hoàn: {vnd(r['amount_vnd'])} [{p['policy']}]\n"
                    "- Tiền về đúng phương thức thanh toán ban đầu [hoan_tien#2], "
                    "trong 3 đến 5 ngày làm việc [hoan_tien#1]")
        else:
            text = (f"Dạ, yêu cầu đổi máy cho đơn {p['order_id']} đã được duyệt [{p['policy']}], "
                    f"mã phiếu {r['return_id']}.\nNhân viên Sao Mai sẽ liên hệ để hẹn đổi máy ạ.")
        return {"outcome": "returned", "reply": text,
                "observations": s["observations"] + [{"tool": "commit_return", "result": r}]}

    def _handoff(self, s: State) -> State:
        self._escalate(s, "reviewer_rejected" if s["issues"] else s["stop_reason"])
        return {"reply": HANDOFF, "outcome": "handoff"}

    def _escalate(self, s: State, reason: str) -> None:
        """Ghi yêu cầu cho nhân viên kèm đủ ngữ cảnh để không phải hỏi lại khách."""
        append_jsonl(self.settings.state_dir / "handoffs.jsonl", {
            "handoff_id": f"HO-{uuid.uuid4().hex[:6]}", "ts": datetime.now().isoformat(timespec="seconds"),
            "thread": s["thread"], "run_id": s["run_id"], "reason": reason, "phones": s["phones"],
            "order_id": s.get("order_id"), "message": s["message"], "draft_rejected": s["draft"] if s["issues"] else None,
            "issues": s["issues"], "observations": s["observations"]})
        self._tracer(s).span("handoff", reason=reason)
        self.log(f"[Chuyển nhân viên] lý do: {reason}")

    def _finalize(self, s: State) -> State:
        facts = dict(s["pending_facts"])
        if s["tainted"] and s["outcome"] != "handoff":
            self._escalate(s, "suspected_injection")  # khách vẫn được trả lời, nhân viên xem lại sau
        if not s["tainted"]:  # không nhớ gì từ lượt bị nghi Injection
            facts |= extract_facts(s["message"], self.complete)
            if s.get("order_id"):
                facts["last_order"] = s["order_id"]
            for o in s["observations"]:
                if o["tool"] == "create_ticket" and o["result"].get("ok"):
                    facts["open_ticket"] = o["result"]["ticket_id"]
                if o["tool"] == "commit_return":
                    facts["last_return"] = o["result"]["return_id"]
        if s["phones"]:
            self.memory.remember(s["phones"][0], facts, f"phiên {s['thread']}", self.settings.today)
            facts = {}
        history = s["history"] + [{"role": "user", "content": s["message"]},
                                  {"role": "assistant", "content": s["reply"]}]
        self._tracer(s).span("reply", outcome=s["outcome"], text=s["reply"])
        return {"pending_facts": facts, "history": history[-2 * HISTORY_TURNS:], "messages": []}

    # ------------------------------------------------------------------ dùng từ ngoài

    def _cfg(self, thread: str) -> dict:
        return {"configurable": {"thread_id": thread}}

    def pending(self, thread: str) -> dict | None:
        snap = self.graph.get_state(self._cfg(thread))
        return snap.values.get("proposal") if "approve" in snap.next else None

    def pending_threads(self) -> list[tuple[str, dict]]:
        rows = self._db.execute("SELECT DISTINCT thread_id FROM checkpoints ORDER BY thread_id").fetchall()
        return [(t, p) for (t,) in rows if (p := self.pending(t))]

    def _reply(self, thread: str) -> Reply:
        s = self.graph.get_state(self._cfg(thread)).values
        if p := self.pending(thread):
            return Reply(f"Dạ, Sao Mai đã gửi yêu cầu cho đơn {p['order_id']} tới nhân viên duyệt "
                         "và sẽ báo lại anh/chị ngay khi có kết quả ạ.", "waiting_approval", thread, s["run_id"], p)
        return Reply(s["reply"], s["outcome"], thread, s["run_id"])

    def send(self, message: str, thread: str | None = None) -> Reply:
        """Khách gửi một tin nhắn vào phiên `thread`."""
        thread = thread or uuid.uuid4().hex[:8]
        if self.pending(thread):
            return self._reply(thread)  # đang chờ duyệt: không chạy đè lên checkpoint
        self.graph.invoke({"thread": thread, "message": message, "run_id": new_run_id()}, self._cfg(thread))
        return self._reply(thread)

    def decide(self, thread: str, action: str, *, by: str = "nhanvien01", amount: int | None = None,
               note: str = "") -> Reply:
        """Nhân viên duyệt (approve) hoặc từ chối (reject); gọi được từ một tiến trình khác, sau khi tắt máy."""
        p = self.pending(thread)
        if not p:
            raise ValueError(f"Phiên {thread} không có yêu cầu nào chờ duyệt.")
        if action not in ("approve", "reject"):
            raise ValueError("action phải là approve hoặc reject")
        if amount is not None and not 0 <= amount <= p["amount_vnd"]:
            raise ValueError(f"Số tiền phải từ 0 đến {p['amount_vnd']}.")
        self.graph.invoke(Command(resume={"action": action, "by": by, "amount": amount, "note": note}),
                          self._cfg(thread))
        return self._reply(thread)


def _after_agent(s: State) -> str:
    if s["stop_reason"] == "needs_approval":
        return "approve"
    return "review" if s["stop_reason"] == "final_answer" else "handoff"
