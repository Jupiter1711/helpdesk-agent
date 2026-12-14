"""Vòng lặp agent viết tay, có ngân sách bước và bộ phát hiện lặp.

Một lượt hỏi đi qua hai chặng:
  1. Phân loại ý định (tính năng 1). Loại chưa hỗ trợ thì chuyển nhân viên, không vào vòng lặp.
  2. Vòng lặp: model chọn tool, harness kiểm tra rồi thực thi, gửi kết quả lại, tới khi model trả lời.

Mọi điều kiện dừng do harness đếm và kiểm tra, không hỏi model "xong chưa":
  done         model trả lời mà không gọi tool nữa
  budget       hết số bước cho phép
  loop         bộ phát hiện lặp thấy agent quay vòng
  model_error  không gọi được model (sai key, hết quota, mất mạng) hoặc model trả về rỗng
"""

from __future__ import annotations

import json
from collections import deque
from dataclasses import dataclass, field

from .classifier import classify
from .llm import Model, assistant_message, tool_message
from .schemas import SUPPORTED_INTENTS, IntentResult
from .tools import TOOL_SCHEMAS, execute

SYSTEM_PROMPT = """Bạn là nhân viên chăm sóc khách hàng của Trung tâm Toán Hằng Số, trung tâm dạy Toán \
lớp 6 đến 12 với hai hệ: thường và chuyên. Người nhắn thường là phụ huynh.

- Chỉ nói thông tin lấy từ kết quả tool. Không đoán lịch học, học phí hay số chỗ.
- Tool báo lỗi thì đọc hint và làm theo, không gọi lại y hệt.
- Không hứa chuyển lớp, bảo lưu hay hoàn học phí; việc đó do nhân viên quyết định.
- Trả lời bằng tiếng Việt, ngắn gọn, lịch sự, gọi khách là anh/chị."""

HANDOFF = " Trung tâm đã chuyển câu hỏi cho nhân viên, nhân viên sẽ liên hệ lại anh/chị sớm."
STOP_MESSAGES = {
    "budget": "Xin lỗi anh/chị, trợ lý chưa trả lời xong câu hỏi này trong số bước cho phép.",
    "loop": "Xin lỗi anh/chị, trợ lý đang lặp lại cùng một thao tác nên đã dừng lại.",
    "model_error": "Xin lỗi anh/chị, hệ thống trả lời tự động đang gặp sự cố.",
}


def canonical(name: str, raw_arguments: str) -> str:
    """Cùng tool, cùng args (khác thứ tự key hay khoảng trắng) thì ra cùng một chuỗi."""
    try:
        args = json.dumps(json.loads(raw_arguments or "{}"), sort_keys=True, ensure_ascii=False)
    except json.JSONDecodeError:
        args = raw_arguments
    return f"{name}({args})"


@dataclass
class LoopDetector:
    """Ba tín hiệu lặp:
    - trùng action: cùng (tool, args) xuất hiện lần thứ max_repeats + 1 trong cửa sổ gần đây;
    - trùng observation: args khác nhau nhưng kết quả giống hệt, max_repeats + 1 lần;
    - không tiến triển: max_error_streak kết quả lỗi liên tiếp, không có thông tin mới.
    """

    window: int = 6
    max_repeats: int = 2
    max_error_streak: int = 3
    error_streak: int = field(default=0, init=False)

    def __post_init__(self) -> None:
        self.actions: deque[str] = deque(maxlen=self.window)
        self.observations: deque[tuple[str, str]] = deque(maxlen=self.window)

    def check_action(self, name: str, raw_arguments: str) -> str | None:
        """Gọi TRƯỚC khi thực thi, để lần lặp thứ max_repeats + 1 bị chặn luôn."""
        action = canonical(name, raw_arguments)
        if sum(a == action for a in self.actions) >= self.max_repeats:
            return f"lặp action lần thứ {self.max_repeats + 1}: {action}"
        self.actions.append(action)
        return None

    def check_observation(self, name: str, raw_arguments: str, result: dict) -> str | None:
        """Gọi SAU khi có kết quả tool."""
        action = canonical(name, raw_arguments)
        obs = json.dumps(result, sort_keys=True, ensure_ascii=False)
        same = sum(o == obs and a != action for a, o in self.observations)
        self.observations.append((action, obs))
        self.error_streak = 0 if result.get("ok") else self.error_streak + 1
        if same >= self.max_repeats:
            return f"{self.max_repeats + 1} lời gọi khác nhau cho cùng một kết quả"
        if self.error_streak >= self.max_error_streak:
            return f"{self.error_streak} lỗi tool liên tiếp, không tiến triển"
        return None


@dataclass
class TurnResult:
    answer: str
    stop_reason: str  # done | budget | loop | model_error | unsupported
    steps: int = 0  # số lần gọi model trong vòng lặp
    tool_calls: int = 0  # số tool đã thực thi
    trace: list[str] = field(default_factory=list)
    intent: IntentResult | None = None

    def report(self, question: str) -> str:
        """Bản ghi dễ đọc của một lượt: câu hỏi, từng bước, câu trả lời, lý do dừng."""
        lines = [f"Khách: {question}", *(f"  {t}" for t in self.trace), f"Trợ lý: {self.answer}"]
        lines.append(f"Kết thúc: {self.stop_reason}, {self.steps} bước, {self.tool_calls} lần gọi tool")
        return "\n".join(lines)


def _short(result: dict) -> str:
    return "ok" if result.get("ok") else f"lỗi: {result.get('error')}"


def run_loop(model: Model, question: str, budget: int = 6, detector: LoopDetector | None = None) -> TurnResult:
    """Vòng lặp chính. detector=None nghĩa là chỉ có ngân sách bước chặn agent."""
    messages = [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": question}]
    out = TurnResult(answer="", stop_reason="budget")

    def stop(reason: str, why: str = "") -> TurnResult:
        out.stop_reason = reason
        out.answer = STOP_MESSAGES[reason] + HANDOFF
        out.trace.append(f"dừng: {reason}" + (f" ({why})" if why else ""))
        return out

    for step in range(1, budget + 1):  # điều kiện dừng: ngân sách bước
        out.steps = step
        try:
            reply = model.chat(messages, TOOL_SCHEMAS)  # model chọn hành động tiếp theo
        except Exception as e:
            return stop("model_error", type(e).__name__)
        messages.append(assistant_message(reply))
        if not reply.tool_calls:  # điều kiện dừng: model trả lời cuối
            if not reply.content:
                return stop("model_error", "model trả về rỗng")
            out.trace.append(f"bước {step}: trả lời")
            out.answer, out.stop_reason = reply.content, "done"
            return out
        for call in reply.tool_calls:  # harness thực thi tool, không phải model
            if detector and (why := detector.check_action(call.name, call.arguments)):
                return stop("loop", why)
            result = execute(call.name, call.arguments)
            out.tool_calls += 1
            out.trace.append(f"bước {step}: {canonical(call.name, call.arguments)} -> {_short(result)}")
            messages.append(tool_message(call.id, result))
            if detector and (why := detector.check_observation(call.name, call.arguments, result)):
                return stop("loop", why)
    return stop("budget", f"đã dùng hết {budget} bước")


def handle_message(model: Model, text: str, budget: int = 6, use_loop_detector: bool = True) -> TurnResult:
    """Một lượt hỏi đầy đủ: phân loại ý định rồi mới vào vòng lặp."""
    try:
        classification = classify(model, text)
    except Exception as e:
        out = TurnResult(answer=STOP_MESSAGES["model_error"] + HANDOFF, stop_reason="model_error")
        out.trace.append(f"phân loại: không gọi được model ({type(e).__name__})")
        return out
    intent = classification.result
    note = f" sau {classification.attempts} lần thử" if classification.attempts > 1 else ""
    if intent.intent not in SUPPORTED_INTENTS:
        out = TurnResult(
            answer="Trung tâm đã ghi nhận yêu cầu của anh/chị. Trợ lý tự động chưa hỗ trợ loại yêu cầu này." + HANDOFF,
            stop_reason="unsupported",
        )
    else:
        out = run_loop(model, text, budget, LoopDetector() if use_loop_detector else None)
    out.intent = intent
    out.trace.insert(0, f"phân loại{note}: {intent.model_dump_json()}")
    return out
