"""Tính năng 2: hai tool CHỈ ĐỌC trên dữ liệu giả JSON trong thư mục data/.

- lookup_order: tra đơn đăng ký học theo mã (ứng với "tra đơn hàng" của đề).
- check_class_availability: tra chỗ trống của lớp theo khối và hệ (ứng với "tra tồn kho").

Tool không ném exception vào vòng lặp. Lỗi trả về {"ok": false, "error", "hint"}: model đọc được,
và hint nói rõ phải làm gì khác thay vì gọi lại y hệt.
"""

from __future__ import annotations

import json
import re
import unicodedata
from collections.abc import Callable

from .llm import ROOT

DATA_DIR = ROOT / "data"


def _load(name: str) -> list[dict]:
    return json.loads((DATA_DIR / name).read_text(encoding="utf-8"))


def _error(error: str, hint: str) -> dict:
    return {"ok": False, "error": error, "hint": hint}


def _class_summary(c: dict) -> dict:
    return {
        "id": c["id"],
        "name": c["name"],
        "schedule": c["schedule"],
        "teacher": c["teacher"],
        "fee_vnd_per_month": c["fee_vnd_per_month"],
        "seats_left": c["capacity"] - c["enrolled"],
        "status": c["status"],
        "start_date": c["start_date"],
    }


def lookup_order(order_id: str) -> dict:
    """Tra đơn đăng ký học theo mã, kèm thông tin lớp của đơn."""
    oid = re.sub(r"\s", "", str(order_id)).upper()
    if not re.fullmatch(r"DK\d{4}", oid):
        return _error(f"mã đơn '{order_id}' sai định dạng", "Mã đơn có dạng DK và 4 chữ số, ví dụ DK1025.")
    order = next((o for o in _load("orders.json") if o["id"] == oid), None)
    if order is None:
        return _error(
            f"không có đơn {oid}",
            "Đừng tra lại cùng mã. Hỏi khách kiểm tra lại mã đơn trên tin nhắn xác nhận đăng ký.",
        )
    cls = next(c for c in _load("classes.json") if c["id"] == order["class_id"])
    return {"ok": True, "order": order, "class": _class_summary(cls)}


def _normalize_track(track: str) -> str:
    """Đưa "chuyên", "Chuyen", "hệ chuyên" về cùng một giá trị "chuyen"."""
    plain = unicodedata.normalize("NFD", track.lower()).encode("ascii", "ignore").decode().strip()
    return plain.removeprefix("he ").strip()


def check_class_availability(grade: int, track: str | None = None) -> dict:
    """Tra các lớp của một khối: còn bao nhiêu chỗ, lịch học, học phí."""
    try:
        grade = int(grade)
    except (TypeError, ValueError):
        return _error(f"khối '{grade}' không phải số", "Truyền grade là số nguyên từ 6 đến 12.")
    if not 6 <= grade <= 12:
        return _error(f"trung tâm không dạy khối {grade}", "Trung tâm chỉ dạy khối 6 đến 12; báo khách điều này.")
    wanted = _normalize_track(track) if track else None
    if wanted not in (None, "thuong", "chuyen"):
        return _error(f"hệ '{track}' không có", "track là 'thuong' hoặc 'chuyen'; bỏ trống để xem cả hai hệ.")
    classes = [_class_summary(c) for c in _load("classes.json") if c["grade"] == grade and wanted in (None, c["track"])]
    return {"ok": True, "grade": grade, "classes": classes}


# Danh sách tool được phép. Model chỉ ĐỀ XUẤT lời gọi; harness kiểm tra tên rồi mới thực thi.
TOOLS: dict[str, Callable[..., dict]] = {
    "lookup_order": lookup_order,
    "check_class_availability": check_class_availability,
}

TOOL_SCHEMAS = [
    {
        "type": "function",
        "function": {
            "name": "lookup_order",
            "description": "Tra đơn đăng ký học theo mã đơn: tình trạng xếp lớp, lớp đăng ký, học phí còn nợ, ghi chú.",
            "parameters": {
                "type": "object",
                "properties": {"order_id": {"type": "string", "description": "Mã đơn, ví dụ DK1025"}},
                "required": ["order_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "check_class_availability",
            "description": "Tra các lớp của một khối: số chỗ còn trống, lịch học, giáo viên, học phí mỗi tháng.",
            "parameters": {
                "type": "object",
                "properties": {
                    "grade": {"type": "integer", "description": "Khối lớp, từ 6 đến 12"},
                    "track": {
                        "type": "string",
                        "enum": ["thuong", "chuyen"],
                        "description": "Hệ thường hoặc hệ chuyên. Bỏ trống để xem cả hai hệ.",
                    },
                },
                "required": ["grade"],
            },
        },
    },
]


def execute(name: str, raw_arguments: str) -> dict:
    """Thực thi một tool call do model đề xuất. Mọi lỗi đều thành kết quả lỗi có hint."""
    if name not in TOOLS:
        return _error(f"không có tool '{name}'", f"Chỉ dùng các tool: {', '.join(TOOLS)}.")
    try:
        args = json.loads(raw_arguments or "{}")
    except json.JSONDecodeError:
        return _error("arguments không phải JSON hợp lệ", "Gửi arguments là một JSON object đúng schema.")
    if not isinstance(args, dict):
        return _error("arguments phải là JSON object", "Gửi arguments là một JSON object đúng schema.")
    try:
        return TOOLS[name](**args)
    except TypeError as e:
        return _error(f"tham số sai: {e}", "Xem lại schema của tool: tên tham số và tham số bắt buộc.")
