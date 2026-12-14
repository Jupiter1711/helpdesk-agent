"""Tính năng 1: gọi model phân loại ý định, kiểm tra bằng Pydantic, sai thì gửi lại kèm lỗi.

Khi output sai, model nhận lại đúng tên field bị lỗi và schema, không chỉ một câu "thử lại".
Hết số lần thử mà vẫn sai thì trả intent "other" để agent chuyển nhân viên, không làm hỏng cả lượt.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

from pydantic import ValidationError

from .llm import Model
from .schemas import IntentResult

CLASSIFIER_PROMPT = """Bạn phân loại tin nhắn gửi tới Trung tâm Toán Hằng Số, trung tâm dạy Toán lớp 6 đến 12, \
có hệ thường và hệ chuyên. Người nhắn thường là phụ huynh.

Chỉ trả về MỘT JSON object, không thêm chữ nào khác:
{"intent": "...", "order_id": "..." hoặc null, "phone": "..." hoặc null}

intent là một trong:
- order_status: hỏi tình trạng đơn đăng ký học (đã xếp lớp chưa, lịch học, học phí còn nợ)
- class_availability: hỏi lớp còn chỗ không, lịch học hoặc học phí của lớp
- complaint: khiếu nại về giáo viên, dời lịch, chất lượng dạy
- transfer_refund: muốn chuyển lớp, bảo lưu, hoàn học phí
- policy_question: hỏi chính sách học thử, giảm học phí, học bù
- other: chào hỏi hoặc không thuộc các loại trên

order_id: mã đơn đăng ký dạng DK và 4 chữ số, ví dụ DK1025.
phone: số điện thoại 10 chữ số bắt đầu bằng 0."""


@dataclass
class Classification:
    result: IntentResult
    attempts: int
    errors: list[str] = field(default_factory=list)  # lỗi của từng lần thử hỏng, để xem trong trace
    fallback: bool = False


def extract_json(text: str | None) -> dict:
    """Model có thể bọc JSON trong code fence hoặc thêm chữ xung quanh: lấy object JSON đầu tiên."""
    match = re.search(r"\{.*\}", text or "", re.S)
    data = json.loads(match.group(0) if match else (text or ""))
    if not isinstance(data, dict):
        raise ValueError("output phải là một JSON object")
    return data


def describe_error(e: Exception) -> str:
    """Pydantic báo lỗi theo tên field, ví dụ "order_id: String should match pattern ..."."""
    if isinstance(e, ValidationError):
        return "; ".join(f"{'.'.join(map(str, err['loc'])) or 'root'}: {err['msg']}" for err in e.errors())
    return f"{type(e).__name__}: {e}"


def classify(model: Model, text: str, max_retries: int = 2) -> Classification:
    messages = [{"role": "system", "content": CLASSIFIER_PROMPT}, {"role": "user", "content": text}]
    schema = json.dumps(IntentResult.model_json_schema(), ensure_ascii=False)
    errors: list[str] = []
    for attempt in range(1, max_retries + 2):
        reply = model.chat(messages)
        try:
            return Classification(IntentResult.model_validate(extract_json(reply.content)), attempt, errors)
        except (ValidationError, ValueError) as e:  # json.JSONDecodeError cũng là ValueError
            problem = describe_error(e)
            errors.append(problem)
            messages.append({"role": "assistant", "content": reply.content or ""})
            messages.append(
                {
                    "role": "user",
                    "content": f"Output trên không hợp lệ: {problem}. "
                    f"Chỉ trả về một JSON object đúng schema sau, không thêm chữ nào khác: {schema}",
                }
            )
    return Classification(IntentResult(intent="other"), max_retries + 1, errors, fallback=True)
