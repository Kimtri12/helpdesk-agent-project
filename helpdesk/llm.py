"""Kết nối tới API LLM của Khoa (FIT-AI), chuẩn OpenAI.

Cấu hình đọc từ file .env ở thư mục gốc repo (xem .env.example).
"""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

BASE_URL = os.getenv("FIT_BASE_URL", "https://api-fit.hcmus.edu.vn/v1")
MODEL = os.getenv("FIT_MODEL", "Qwen-27B")

# Endpoint trả lại nguyên kết quả cũ cho request giống hệt. Eval phải tắt cache,
# nếu không thì k lượt chạy chỉ là một lượt được chép lại k lần.
use_cache = True


def extra_body() -> dict:
    return {} if use_cache else {"cache": {"no-cache": True}}


@lru_cache(maxsize=1)
def get_client() -> OpenAI:
    api_key = os.getenv("FIT_API_KEY")
    if not api_key:
        raise RuntimeError(
            "Chưa có FIT_API_KEY. Copy .env.example thành .env rồi dán API key FIT-AI vào."
        )
    # max_retries: SDK tự thử lại lỗi 429/5xx với exponential backoff,
    # đúng yêu cầu của tài liệu FIT-AI (không retry liên tục không nghỉ).
    return OpenAI(base_url=BASE_URL, api_key=api_key, max_retries=4, timeout=90)
