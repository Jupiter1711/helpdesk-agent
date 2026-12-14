"""Chạy 3 câu hỏi mẫu với model thật FIT-AI rồi lưu toàn bộ output vào runs/buoi1.txt.

    python scripts/run_samples.py

Cần FITAI_API_KEY trong file .env.
"""

from __future__ import annotations

import datetime as dt
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from helpdesk.agent import handle_message  # noqa: E402
from helpdesk.llm import BASE_URL, FitAIModel  # noqa: E402

OUTPUT = ROOT / "runs" / "buoi1.txt"

# (câu hỏi, ngân sách bước)
SAMPLES = [
    ("Chào trung tâm, đơn DK1026 của cháu Minh Anh còn nợ học phí không ạ?", 6),
    ("Lớp Toán 9 chuyên bên mình còn chỗ không, học phí một tháng bao nhiêu vậy?", 6),
    # Câu này cần hai lần tra nối tiếp (tra đơn mới biết khối, rồi tra lớp) và một bước trả lời.
    # Ngân sách 2 bước buộc agent dừng khi chưa xong, để thấy điều kiện dừng hoạt động.
    ("Đơn DK1025 của bé Ngọc đăng ký lớp nào? Nếu lớp đó đầy thì lớp thường cùng khối còn chỗ không?", 2),
]


def main() -> None:
    model = FitAIModel()
    started = dt.datetime.now().astimezone().strftime("%Y-%m-%d %H:%M %z")
    lines = ["Helpdesk Agent: Trung tâm Toán Hằng Số", f"Model: {model.name} qua {BASE_URL}", f"Chạy lúc: {started}"]
    for i, (question, budget) in enumerate(SAMPLES, 1):
        out = handle_message(model, question, budget=budget)
        lines += ["", f"=== Câu {i} (ngân sách {budget} bước) ===", out.report(question)]
    text = "\n".join(lines) + "\n"
    OUTPUT.parent.mkdir(exist_ok=True)
    OUTPUT.write_text(text, encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    print(text)
    print(f"Đã lưu vào {OUTPUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
