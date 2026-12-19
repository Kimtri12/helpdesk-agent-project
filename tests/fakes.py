"""Model giả để chạy workflow offline."""

import json

from helpdesk.agent import ModelTurn, ToolCall

NO_FACTS = "{}"


def scripted_chat(*turns):
    """Mỗi phần tử là câu trả lời cuối (str) hoặc danh sách (tool, args)."""
    queue = list(turns)
    seen = []

    def chat(messages, tools):
        seen.append(list(messages))
        turn = queue.pop(0)
        if isinstance(turn, str):
            return ModelTurn(turn, [])
        return ModelTurn("", [ToolCall(f"c{len(seen)}-{i}", n, json.dumps(a)) for i, (n, a) in enumerate(turn)])

    chat.seen = seen
    return chat


def fake_complete(intent="return_refund", verdicts=(), facts=NO_FACTS):
    """Trả JSON theo từng schema: phân loại, trích fact, reviewer."""
    verdicts = list(verdicts)

    def complete(messages, schema):
        if schema.__name__ == "IntentClassification":
            return json.dumps({"intent": intent, "order_id": None, "phone": None, "reason": "test"})
        if schema.__name__ == "CustomerFacts":
            return facts(messages[-1]["content"]) if callable(facts) else facts
        return json.dumps(verdicts.pop(0) if verdicts else {"approved": True, "issues": []})

    return complete
