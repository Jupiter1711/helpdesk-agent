from helpdesk.agent import LoopDetector, handle_message, run_loop
from helpdesk.llm import FakeModel, text_reply, tool_reply

CLASSIFY_ORDER = text_reply('{"intent": "order_status", "order_id": "DK1025", "phone": null}')


def test_answers_after_tool_call():
    model = FakeModel([tool_reply("lookup_order", order_id="DK1025"), text_reply("Đơn DK1025 đang chờ xếp lớp.")])
    out = run_loop(model, "Đơn DK1025 đã xếp lớp chưa?", detector=LoopDetector())
    assert out.stop_reason == "done"
    assert out.steps == 2
    assert out.tool_calls == 1
    tool_result = model.requests[1][-1]
    assert tool_result["role"] == "tool"
    assert '"waitlist"' in tool_result["content"]


def test_budget_stops_before_answer_and_says_so():
    # Bốn lời gọi tool rồi trả lời ở bước 5. Ngân sách 2 bước thì dừng khi chưa có câu trả lời.
    calls = [tool_reply("check_class_availability", grade=g) for g in (6, 7, 8, 9)]
    model = FakeModel([*calls, text_reply("Tổng hợp chỗ trống...")])
    assert run_loop(model, "Lớp 6 đến 9 còn chỗ không?", budget=6).stop_reason == "done"

    model = FakeModel([*calls, text_reply("Tổng hợp chỗ trống...")])
    out = run_loop(model, "Lớp 6 đến 9 còn chỗ không?", budget=2)
    assert out.stop_reason == "budget"
    assert out.tool_calls == 2
    assert "chưa trả lời xong" in out.answer


def stuck_model():
    """Agent bị kẹt: lần nào cũng tra lại cùng một đơn."""
    return FakeModel([lambda _: tool_reply("lookup_order", order_id="DK1025")], repeat_last=True)


def test_budget_only_runs_the_same_tool_eight_times():
    out = run_loop(stuck_model(), "Đơn DK1025?", budget=8, detector=None)
    assert out.stop_reason == "budget"
    assert out.tool_calls == 8


def test_loop_detector_stops_at_third_repeat():
    out = run_loop(stuck_model(), "Đơn DK1025?", budget=8, detector=LoopDetector())
    assert out.stop_reason == "loop"
    assert out.steps == 3
    assert out.tool_calls == 2  # lần thứ 3 bị chặn trước khi thực thi
    assert "nhân viên" in out.answer


def test_loop_detector_same_observation_with_different_args():
    d = LoopDetector()
    not_found = {"ok": False, "error": "x", "hint": "y"}
    assert d.check_observation("lookup_order", '{"order_id": "DK9001"}', not_found) is None
    assert d.check_observation("lookup_order", '{"order_id": "DK9002"}', not_found) is None
    assert d.check_observation("lookup_order", '{"order_id": "DK9003"}', not_found) is not None


def test_loop_detector_no_progress_after_error_streak():
    d = LoopDetector()
    for i in range(2):
        assert d.check_observation("lookup_order", f'{{"order_id": "DK900{i}"}}', {"ok": False, "error": i}) is None
    assert "liên tiếp" in d.check_observation("check_class_availability", '{"grade": 5}', {"ok": False, "error": 5})


def test_unsupported_intent_skips_the_loop():
    model = FakeModel([text_reply('{"intent": "complaint", "order_id": null, "phone": null}')])
    out = handle_message(model, "Lớp con tôi bị dời lịch hoài.")
    assert out.stop_reason == "unsupported"
    assert out.intent.intent == "complaint"
    assert len(model.requests) == 1  # chỉ một lần gọi model để phân loại


def test_handle_message_classifies_then_runs_loop():
    model = FakeModel([CLASSIFY_ORDER, tool_reply("lookup_order", order_id="DK1025"), text_reply("Đang chờ xếp lớp.")])
    out = handle_message(model, "Đơn DK1025 đã xếp lớp chưa?")
    assert out.stop_reason == "done"
    assert out.trace[0].startswith("phân loại")


def test_model_error_stops_the_turn():
    def broken(_):
        raise ConnectionError("mất mạng")

    out = handle_message(FakeModel([CLASSIFY_ORDER, broken]), "Đơn DK1025?")
    assert out.stop_reason == "model_error"
    assert "sự cố" in out.answer
