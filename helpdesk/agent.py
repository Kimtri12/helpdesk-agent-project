"""Vòng lặp Agent viết tay, có ngân sách bước và bộ phát hiện lặp.

Dựa trên Demo 1.3 (s1_03_agent_loop) và Demo 1.4 (s1_04_stop_conditions):

    01 Dựng ngữ cảnh        (harness)
    02 Model chọn hành động (model: tool_calls hoặc câu trả lời cuối)
    03 Gọi tool             (harness: kiểm tra tên + tham số rồi mới thực thi)
    04 Ghi kết quả, trace   (harness)
    05 Xét điều kiện dừng   (harness: xong / hết ngân sách / phát hiện lặp)

Mọi điều kiện dừng đều do code đếm và kiểm tra, không hỏi model "xong chưa".
"""

from __future__ import annotations

import json
import uuid
from collections import deque
from dataclasses import dataclass, field
from typing import Callable

from .classifier import ClassificationError, classify
from .schemas import IntentClassification
from .tools import Toolbox

# ------------------------------------------------------------------ kiểu dữ liệu


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: str  # JSON string, đúng như model sinh ra


@dataclass
class ModelTurn:
    content: str
    tool_calls: list[ToolCall]
    input_tokens: int = 0
    output_tokens: int = 0


# chat(messages, tools) -> ModelTurn. Tách ra để test bằng model giả.
ChatFn = Callable[[list[dict], list[dict]], ModelTurn]
ClassifyFn = Callable[[str], IntentClassification]


@dataclass
class AgentResult:
    answer: str
    # final_answer | budget_exhausted | token_budget_exhausted | loop_detected | empty_answer
    stop_reason: str
    steps: int
    tool_calls: int
    input_tokens: int
    output_tokens: int
    classification: IntentClassification | None
    partial_observations: list[dict] = field(default_factory=list)

    @property
    def needs_human(self) -> bool:
        return self.stop_reason != "final_answer"


# --------------------------------------------------------------- phát hiện lặp


class LoopDetector:
    """Ba tín hiệu phát hiện lặp (slide 74).

    1. Trùng action: cùng (tool, args) được đề xuất lần thứ max_repeats trong cửa sổ.
       Kiểm tra TRƯỚC khi thực thi (như s1_04): lời gọi lặp bị chặn, không chạy tool.
    2. Trùng observation: args khác nhưng kết quả giống hệt >= max_repeats lần.
    3. Không tiến triển: số observation thành công mới không tăng qua no_progress_steps bước liên tiếp.
    """

    def __init__(self, window: int = 6, max_repeats: int = 3, no_progress_steps: int = 3):
        self.max_repeats = max_repeats
        self.no_progress_steps = no_progress_steps
        self.actions: deque[str] = deque(maxlen=window)
        self.observations: deque[str] = deque(maxlen=window)
        self.useful: set[str] = set()  # observation thành công, khác nhau
        self.steps_without_progress = 0

    @staticmethod
    def _canon_args(arguments: str) -> str:
        try:
            return json.dumps(json.loads(arguments or "{}"), sort_keys=True, ensure_ascii=False)
        except json.JSONDecodeError:
            return arguments.strip()

    def check_action(self, name: str, arguments: str) -> str | None:
        """Gọi TRƯỚC khi thực thi tool; trả lý do nếu action này đã lặp quá ngưỡng."""
        action = f"{name}({self._canon_args(arguments)})"
        self.actions.append(action)
        if self.actions.count(action) >= self.max_repeats:
            return f"trùng action: {action} được đề xuất lần thứ {self.actions.count(action)}"
        return None

    def record_observation(self, result: dict) -> str | None:
        """Gọi SAU khi thực thi tool; trả lý do nếu cùng một kết quả lặp lại quá ngưỡng."""
        obs = json.dumps(result, sort_keys=True, ensure_ascii=False)
        self.observations.append(obs)
        if self.observations.count(obs) >= self.max_repeats:
            return f"trùng observation: cùng một kết quả lặp {self.observations.count(obs)} lần"
        return None

    def end_step(self, step_results: list[dict]) -> str | None:
        """Gọi cuối mỗi bước có tool call; đo tiến triển = số observation hữu ích mới."""
        before = len(self.useful)
        for r in step_results:
            if r.get("ok"):
                self.useful.add(json.dumps(r, sort_keys=True, ensure_ascii=False))
        if len(self.useful) > before:
            self.steps_without_progress = 0
            return None
        self.steps_without_progress += 1
        if self.steps_without_progress >= self.no_progress_steps:
            return f"không tiến triển: {self.steps_without_progress} bước liên tiếp không có thông tin mới"
        return None


# ------------------------------------------------------------------ model thật

SYSTEM_PROMPT = """Bạn là nhân viên chăm sóc khách hàng của Sao Mai Mobile, shop online bán điện thoại và phụ kiện, có 2 cửa hàng ở Quận 1 và Thủ Đức (TP.HCM), giao hàng toàn quốc.

Mục tiêu: giải quyết yêu cầu của khách bằng thông tin thật lấy từ Tool.

Quy tắc:
1. Tình trạng đơn hàng, giá, tồn kho: chỉ nói đúng những gì Tool trả về, không bịa, không đoán.
2. Thiếu mã đơn hoặc số điện thoại để tra thì hỏi lại khách, không tự nghĩ ra.
3. Tool báo lỗi thì đọc "hint" và làm theo; không gọi lại y hệt lời gọi vừa lỗi.
4. Bạn chỉ có quyền ĐỌC. Đổi trả, hoàn tiền, huỷ đơn, bảo hành: nói rõ sẽ chuyển nhân viên phụ trách, không hứa kết quả.
5. Chưa có dữ liệu chính sách: với câu hỏi chính sách, nói sẽ chuyển nhân viên tư vấn, không tự nêu điều khoản.
6. Trả lời tiếng Việt, xưng "Sao Mai", gọi khách là "anh/chị", ngắn gọn; giá viết dạng 19.990.000đ.
"""


def openai_chat(messages: list[dict], tools: list[dict]) -> ModelTurn:
    from .llm import MODEL, get_client

    resp = get_client().chat.completions.create(
        model=MODEL,
        messages=messages,
        tools=tools,
        tool_choice="auto",
        temperature=0.2,
        max_tokens=1000,
    )
    msg = resp.choices[0].message
    calls = [
        ToolCall(
            id=c.id or f"call_{uuid.uuid4().hex[:8]}",
            name=c.function.name,
            arguments=c.function.arguments or "{}",
        )
        for c in (msg.tool_calls or [])
    ]
    usage = resp.usage
    return ModelTurn(
        content=msg.content or "",
        tool_calls=calls,
        input_tokens=usage.prompt_tokens if usage else 0,
        output_tokens=usage.completion_tokens if usage else 0,
    )


# ------------------------------------------------------------------ vòng lặp

HANDOFF = (
    "Dạ Sao Mai xin lỗi, yêu cầu của anh/chị cần nhân viên hỗ trợ trực tiếp. "
    "Sao Mai đã chuyển cho nhân viên chăm sóc khách hàng và sẽ liên hệ lại anh/chị sớm nhất ạ."
)


def _short(obj: object, limit: int = 300) -> str:
    text = obj if isinstance(obj, str) else json.dumps(obj, ensure_ascii=False)
    return text if len(text) <= limit else text[: limit - 3] + "..."


def run_agent(
    message: str,
    *,
    toolbox: Toolbox | None = None,
    budget: int = 6,
    max_total_tokens: int = 40_000,
    detector: LoopDetector | None = None,
    use_detector: bool = True,
    chat: ChatFn | None = None,
    classify_fn: ClassifyFn | None = None,
    log: Callable[[str], None] = print,
) -> AgentResult:
    """Chạy Helpdesk Agent cho MỘT tin nhắn của khách."""
    chat = chat or openai_chat
    classify_fn = classify_fn or classify
    toolbox = toolbox or Toolbox()
    if use_detector and detector is None:
        detector = LoopDetector()
    if not use_detector:
        detector = None

    # Tính năng 1: phân loại ý định ra JSON có schema.
    classification: IntentClassification | None
    try:
        classification = classify_fn(message)
        log(f"[Phân loại] {classification.model_dump_json()}")
    except ClassificationError as err:
        classification = None
        log(f"[Phân loại] thất bại, Agent chạy tiếp không có nhãn: {_short(str(err))}")

    # 01 Dựng ngữ cảnh. System prompt giữ cố định ở đầu để tận dụng prefix caching.
    user_content = message
    if classification:
        user_content += "\n\n[Phân loại tự động của hệ thống] " + classification.model_dump_json()
    messages: list[dict] = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_content},
    ]

    in_tok = out_tok = n_calls = 0
    partial: list[dict] = []

    def finish(answer: str, reason: str, steps: int) -> AgentResult:
        log(
            f"[Dừng] {reason} sau {steps} bước · {n_calls} lần gọi tool · "
            f"token vào {in_tok} / ra {out_tok}"
        )
        if reason != "final_answer":
            log("[Chuyển người] Kết quả dở dang đã ghi lại cho nhân viên: " + _short(partial, 500))
        log(f"[Trả lời] {answer}")
        return AgentResult(answer, reason, steps, n_calls, in_tok, out_tok, classification, partial)

    for step in range(1, budget + 1):  # điều kiện dừng: ngân sách bước
        # 02 Model chọn hành động tiếp theo.
        turn = chat(messages, toolbox.schemas())
        in_tok += turn.input_tokens
        out_tok += turn.output_tokens
        assistant_msg: dict = {"role": "assistant", "content": turn.content}
        if turn.tool_calls:
            assistant_msg["tool_calls"] = [
                {"id": c.id, "type": "function", "function": {"name": c.name, "arguments": c.arguments}}
                for c in turn.tool_calls
            ]
        messages.append(assistant_msg)

        if not turn.tool_calls:  # điều kiện dừng: model trả lời cuối
            answer = turn.content.strip()
            if answer:
                log(f"[Bước {step}] Model trả lời cuối, không gọi tool.")
                return finish(answer, "final_answer", step)
            log(f"[Bước {step}] Model trả về rỗng, coi như không hoàn thành.")
            return finish(HANDOFF, "empty_answer", step)

        # 03 + 04 Harness thực thi tool và ghi observation.
        step_results = []
        loop_reason = None
        for call in turn.tool_calls:
            log(f"[Bước {step}] Model gọi {call.name}({call.arguments})")
            if detector:  # chặn action lặp TRƯỚC khi thực thi
                loop_reason = detector.check_action(call.name, call.arguments)
                if loop_reason:
                    log("         -> không thực thi: lời gọi lặp lại")
                    break
            n_calls += 1
            result = toolbox.execute(call.name, call.arguments)
            step_results.append(result)
            if result.get("ok"):
                partial.append({"tool": call.name, "args": call.arguments, "result": result})
            log(f"         -> {_short(result)}")
            messages.append(
                {"role": "tool", "tool_call_id": call.id, "content": json.dumps(result, ensure_ascii=False)}
            )
            if detector:
                loop_reason = detector.record_observation(result)
                if loop_reason:
                    break

        # 05 Xét điều kiện dừng do harness kiểm tra.
        if detector and loop_reason is None:
            loop_reason = detector.end_step(step_results)
        if loop_reason:
            log(f"[Phát hiện lặp] {loop_reason}")
            return finish(HANDOFF, "loop_detected", step)
        if in_tok + out_tok > max_total_tokens:
            return finish(HANDOFF, "token_budget_exhausted", step)

    log(f"[Hết ngân sách] Đã dùng hết {budget} bước mà chưa có câu trả lời cuối.")
    return finish(HANDOFF, "budget_exhausted", budget)
