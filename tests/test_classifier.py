import pytest
from pydantic import ValidationError

from helpdesk.classifier import classify, extract_json
from helpdesk.llm import FakeModel, text_reply
from helpdesk.schemas import IntentResult


def test_schema_accepts_valid_output():
    r = IntentResult.model_validate({"intent": "order_status", "order_id": "DK1025", "phone": None})
    assert r.intent == "order_status"
    assert r.order_id == "DK1025"


def test_schema_normalizes_before_checking_pattern():
    r = IntentResult.model_validate({"intent": "order_status", "order_id": "dk 1025", "phone": "+84 901.234.567"})
    assert r.order_id == "DK1025"
    assert r.phone == "0901234567"


@pytest.mark.parametrize(
    ("data", "bad_field"),
    [
        ({"intent": "refund"}, "intent"),
        ({"intent": "order_status", "order_id": "1025"}, "order_id"),
        ({"intent": "order_status", "phone": "12345"}, "phone"),
        ({"intent": "other", "severity": "high"}, "severity"),
    ],
)
def test_schema_reports_error_by_field_name(data, bad_field):
    with pytest.raises(ValidationError) as e:
        IntentResult.model_validate(data)
    assert bad_field in str(e.value)


def test_extract_json_from_code_fence():
    assert extract_json('Kết quả:\n```json\n{"intent": "other"}\n```') == {"intent": "other"}


def test_classify_retries_with_field_errors_then_succeeds():
    model = FakeModel(
        [
            text_reply('Đây là kết quả: {"intent": "order_status", "order_id": "1025"}'),
            text_reply('{"intent": "order_status", "order_id": "DK1025", "phone": null}'),
        ]
    )
    out = classify(model, "Đơn 1025 của bé Ngọc đã xếp lớp chưa?")
    assert out.attempts == 2
    assert not out.fallback
    assert out.result.order_id == "DK1025"
    retry_message = model.requests[1][-1]["content"]
    assert "order_id" in retry_message  # lỗi gửi lại đúng tên field
    assert '"properties"' in retry_message  # kèm schema


def test_classify_falls_back_to_other_after_max_retries():
    model = FakeModel([text_reply("không phải JSON")] * 3)
    out = classify(model, "abc", max_retries=2)
    assert out.fallback
    assert out.attempts == 3
    assert out.result.intent == "other"
    assert len(out.errors) == 3
