"""Hỏi agent một câu từ dòng lệnh, dùng model FIT-AI.

Ví dụ:
    python -m helpdesk "Đơn DK1025 đã xếp lớp chưa ạ?"
    python -m helpdesk "Lớp Toán 9 chuyên còn chỗ không?" --budget 2
"""

from __future__ import annotations

import argparse
import sys

from .agent import handle_message
from .llm import FitAIModel


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m helpdesk", description="Helpdesk Agent của Trung tâm Toán Hằng Số")
    parser.add_argument("question", help="tin nhắn của khách")
    parser.add_argument("--budget", type=int, default=6, help="số bước tối đa của vòng lặp (mặc định 6)")
    parser.add_argument("--no-loop-detector", action="store_true", help="tắt bộ phát hiện lặp, chỉ còn ngân sách bước")
    args = parser.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")  # để in tiếng Việt cả khi chuyển hướng output trên Windows
    out = handle_message(FitAIModel(), args.question, args.budget, use_loop_detector=not args.no_loop_detector)
    print(out.report(args.question))


if __name__ == "__main__":
    main()
