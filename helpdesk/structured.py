"""Gọi model lấy JSON đúng schema Pydantic, sai thì gửi lại lỗi theo field để model sửa.

Dùng chung cho phân loại ý định, trích fact vào memory và reviewer.
"""

from __future__ import annotations

import re
from typing import Callable, TypeVar

from pydantic import BaseModel, ValidationError

M = TypeVar("M", bound=BaseModel)
# complete(messages, schema) -> text của model. Tách ra để test không cần API.
CompleteFn = Callable[[list[dict], type[BaseModel]], str]

MAX_RETRIES = 2
_constrained_ok = True  # tắt nếu endpoint không nhận response_format


class StructuredOutputError(RuntimeError):
    """Hết số lần thử mà model vẫn không trả JSON hợp lệ."""


def extract_json(text: str) -> str:
    """Model hay bọc JSON trong ``` hoặc thêm chữ: lấy đoạn {...} ngoài cùng."""
    text = re.sub(r"```(?:json)?", "", text).strip()
    start, end = text.find("{"), text.rfind("}")
    return text[start : end + 1] if start != -1 and end > start else text


def format_errors(err: ValidationError) -> str:
    return "\n".join(f"- {'.'.join(map(str, e['loc'])) or '(toàn bộ JSON)'}: {e['msg']}" for e in err.errors())


def openai_complete(messages: list[dict], schema: type[BaseModel]) -> str:
    """Constrained output bằng JSON Schema; endpoint không hỗ trợ thì quay về prompt-only.

    Vẫn giữ Pydantic + retry phía sau vì constrained output không chạy được mọi validator.
    """
    global _constrained_ok
    from openai import BadRequestError

    from .llm import MODEL, extra_body, get_client

    kw = dict(model=MODEL, messages=messages, temperature=0, max_tokens=500, extra_body=extra_body())
    if _constrained_ok:
        fmt = {"type": "json_schema", "json_schema": {"name": schema.__name__, "schema": schema.model_json_schema()}}
        try:
            resp = get_client().chat.completions.create(**kw, response_format=fmt)
            return resp.choices[0].message.content or ""
        except BadRequestError:
            _constrained_ok = False
    resp = get_client().chat.completions.create(**kw)
    return resp.choices[0].message.content or ""


def ask_json(messages: list[dict], schema: type[M], complete: CompleteFn | None = None,
             max_retries: int = MAX_RETRIES) -> M:
    complete = complete or openai_complete
    messages, last_error = list(messages), ""
    for _ in range(1 + max_retries):
        raw = complete(messages, schema)
        try:
            return schema.model_validate_json(extract_json(raw))
        except ValidationError as err:
            last_error = format_errors(err)
            messages += [
                {"role": "assistant", "content": raw},
                {"role": "user", "content": f"JSON chưa hợp lệ theo schema:\n{last_error}\n"
                                            "Hãy trả lại DUY NHẤT object JSON đã sửa."},
            ]
    raise StructuredOutputError(f"Model không trả JSON hợp lệ sau {max_retries} lần sửa:\n{last_error}")
