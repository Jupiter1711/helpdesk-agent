"""Tính năng 1: schema Pydantic cho kết quả phân loại ý định.

Ba field theo đề: intent, order_id, phone. Ở trung tâm Toán, "đơn" là đơn đăng ký học,
mã dạng DK và 4 chữ số.

Schema chỉ kiểm cấu trúc. "DK9999" đúng mẫu vẫn có thể là đơn không tồn tại;
việc đó do tool tra đơn kiểm.
"""

from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

Intent = Literal[
    "order_status",  # tình trạng đơn đăng ký: đã xếp lớp chưa, lịch học, học phí còn nợ
    "class_availability",  # lớp còn chỗ không, lịch học, học phí
    "complaint",  # khiếu nại giáo viên, dời lịch, chất lượng dạy
    "transfer_refund",  # chuyển lớp, bảo lưu, hoàn học phí
    "policy_question",  # chính sách học thử, giảm học phí, học bù
    "other",  # chào hỏi, ngoài phạm vi
]

# Hai loại agent xử lý trọn bằng tool. Các loại còn lại chỉ nhận diện rồi chuyển nhân viên.
SUPPORTED_INTENTS = frozenset({"order_status", "class_availability"})


class IntentResult(BaseModel):
    """Output của bộ phân loại. extra="forbid" để model thêm field lạ cũng bị bắt."""

    model_config = ConfigDict(extra="forbid")

    intent: Intent
    order_id: str | None = Field(
        default=None,
        pattern=r"^DK\d{4}$",
        description="Mã đơn đăng ký học: DK và 4 chữ số, ví dụ DK1025. null nếu tin nhắn không có.",
    )
    phone: str | None = Field(
        default=None,
        pattern=r"^0\d{9}$",
        description="Số điện thoại 10 chữ số, bắt đầu bằng 0. null nếu tin nhắn không có.",
    )

    # Chuẩn hoá nhẹ TRƯỚC khi kiểm pattern. Không tự thêm "DK" vào "1025":
    # thiếu tiền tố là lỗi để model tự sửa khi được gửi lại.
    @field_validator("order_id", mode="before")
    @classmethod
    def _clean_order_id(cls, v):
        return re.sub(r"\s", "", v).upper() if isinstance(v, str) else v

    @field_validator("phone", mode="before")
    @classmethod
    def _clean_phone(cls, v):
        if not isinstance(v, str):
            return v
        digits = re.sub(r"[\s.\-()]", "", v)
        return "0" + digits[3:] if digits.startswith("+84") else digits
