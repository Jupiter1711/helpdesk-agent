"""Kết nối model: FIT-AI qua API tương thích OpenAI, và một model giả lập để test offline.

Hai model có cùng giao diện chat(messages, tools) trả về Reply, nên vòng lặp không cần biết
mình đang nói chuyện với model nào. Message theo chuẩn OpenAI chat:
  {"role": "system" | "user", "content": str}
  {"role": "assistant", "content": str | None, "tool_calls": [...]}
  {"role": "tool", "tool_call_id": str, "content": str}
"""

from __future__ import annotations

import json
import os
import re
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

ROOT = Path(__file__).resolve().parent.parent
BASE_URL = "https://api-fit.hcmus.edu.vn/v1"
DEFAULT_MODEL = "Qwen-27B"
API_KEY_ENV = "FITAI_API_KEY"


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: str  # chuỗi JSON đúng như model sinh ra; harness tự parse và kiểm tra


@dataclass
class Reply:
    content: str | None
    tool_calls: list[ToolCall] = field(default_factory=list)


class Model(Protocol):
    name: str

    def chat(self, messages: list[dict], tools: list[dict] | None = None) -> Reply: ...


def load_dotenv(path: Path = ROOT / ".env") -> None:
    """Đọc file .env dạng KEY=VALUE vào biến môi trường, không ghi đè biến đã có."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip("\"'"))


def _valid_json_object(raw: str) -> str:
    """Server FIT-AI parse lại arguments của các tool call cũ trong history. Một chuỗi JSON hỏng
    sẽ làm hỏng mọi request sau, nên history chỉ giữ JSON object hợp lệ; bản hỏng được bọc lại."""
    try:
        if isinstance(json.loads(raw or "{}"), dict):
            return raw or "{}"
    except json.JSONDecodeError:
        pass
    return json.dumps({"_invalid_arguments": raw}, ensure_ascii=False)


def assistant_message(reply: Reply) -> dict:
    """Lượt của model đưa vào history, giữ tool_calls để ghép với kết quả tool theo id."""
    msg: dict = {"role": "assistant", "content": reply.content}
    if reply.tool_calls:
        msg["tool_calls"] = [
            {"id": c.id, "type": "function", "function": {"name": c.name, "arguments": _valid_json_object(c.arguments)}}
            for c in reply.tool_calls
        ]
    return msg


def tool_message(call_id: str, result: dict) -> dict:
    """Kết quả tool gửi lại model, gắn với đúng tool_call_id."""
    return {"role": "tool", "tool_call_id": call_id, "content": json.dumps(result, ensure_ascii=False)}


_THINK_RE = re.compile(r"<think>.*?</think>", re.S)
_INLINE_CALL_RE = re.compile(r"<tool_call>\s*(\{.*?\})\s*</tool_call>", re.S)


def _clean_reply(content: str | None, calls: list[ToolCall]) -> Reply:
    """Model họ Qwen đôi khi trả phần suy nghĩ trong <think>, hoặc để tool call dạng chữ
    <tool_call>{...}</tool_call> trong content. Khách không được thấy cả hai thứ này."""
    text = _THINK_RE.sub("", content or "").strip()
    if not calls:
        for m in _INLINE_CALL_RE.finditer(text):
            try:
                data = json.loads(m.group(1))
                calls.append(
                    ToolCall(f"call_{uuid.uuid4().hex[:8]}", data["name"], json.dumps(data.get("arguments", {})))
                )
            except (json.JSONDecodeError, KeyError, TypeError):
                continue
        if calls:
            text = _INLINE_CALL_RE.sub("", text).strip()
    return Reply(text or None, calls)


class FitAIModel:
    """Model thật qua API FIT-AI. Key đọc từ biến môi trường FITAI_API_KEY (đặt trong file .env)."""

    def __init__(self, model: str = DEFAULT_MODEL, base_url: str = BASE_URL, temperature: float = 0.0):
        from openai import OpenAI

        load_dotenv()
        key = os.getenv(API_KEY_ENV)
        if not key:
            raise RuntimeError(f"Thiếu {API_KEY_ENV}: tạo file .env có dòng {API_KEY_ENV}=<key của bạn>.")
        self.name = model
        self.temperature = temperature
        self._client = OpenAI(api_key=key, base_url=base_url, timeout=60, max_retries=2)

    def chat(self, messages: list[dict], tools: list[dict] | None = None) -> Reply:
        kwargs: dict = {"model": self.name, "messages": messages, "temperature": self.temperature}
        if tools:
            kwargs["tools"] = tools
        msg = self._client.chat.completions.create(**kwargs).choices[0].message
        calls = [ToolCall(c.id, c.function.name, c.function.arguments or "{}") for c in msg.tool_calls or []]
        return _clean_reply(msg.content, calls)


Step = Reply | Callable[[list[dict]], Reply]


class FakeModel:
    """Model giả lập cho test: trả lần lượt các bước soạn sẵn và ghi lại mọi request nhận được.

    Mỗi bước là một Reply, hoặc một hàm nhận messages rồi trả Reply.
    repeat_last=True: hết kịch bản thì lặp lại bước cuối mãi, dùng để giả một agent bị kẹt.
    """

    name = "fake"

    def __init__(self, script: list[Step], repeat_last: bool = False):
        self.script = list(script)
        self.repeat_last = repeat_last
        self.requests: list[list[dict]] = []

    def chat(self, messages: list[dict], tools: list[dict] | None = None) -> Reply:
        self.requests.append(list(messages))
        if not self.script:
            raise RuntimeError("FakeModel đã hết kịch bản")
        step = self.script[0] if self.repeat_last and len(self.script) == 1 else self.script.pop(0)
        return step(messages) if callable(step) else step


def text_reply(content: str) -> Reply:
    return Reply(content)


def tool_reply(name: str, **arguments) -> Reply:
    """Một lượt model chỉ gọi một tool, id mới mỗi lần như model thật."""
    return Reply(None, [ToolCall(f"call_{uuid.uuid4().hex[:8]}", name, json.dumps(arguments, ensure_ascii=False))])
