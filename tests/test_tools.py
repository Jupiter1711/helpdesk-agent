import json

import pytest

from helpdesk.tools import _load, check_class_availability, execute, lookup_order


def test_data_is_consistent():
    class_ids = {c["id"] for c in _load("classes.json")}
    for order in _load("orders.json"):
        assert order["class_id"] in class_ids
    for c in _load("classes.json"):
        assert 0 <= c["enrolled"] <= c["capacity"]


def test_lookup_order_found_with_class_info():
    r = lookup_order("dk1026")
    assert r["ok"]
    assert r["order"]["student_name"] == "Nguyễn Minh Anh"
    assert r["order"]["outstanding_vnd"] == 1_300_000
    assert r["class"]["id"] == "TOAN7-T1"


@pytest.mark.parametrize("order_id", ["1025", "BN1024", "DK12"])
def test_lookup_order_bad_format_has_hint(order_id):
    r = lookup_order(order_id)
    assert not r["ok"]
    assert "DK" in r["hint"]


def test_lookup_order_not_found_tells_model_not_to_retry():
    r = lookup_order("DK9999")
    assert not r["ok"]
    assert "Đừng tra lại" in r["hint"]


def test_class_availability_by_grade_and_track():
    r = check_class_availability(9, "chuyen")
    assert r["ok"]
    assert [c["id"] for c in r["classes"]] == ["TOAN9-C1"]
    assert r["classes"][0]["seats_left"] == 1


def test_class_availability_accepts_vietnamese_track_and_both_tracks():
    assert check_class_availability(10, "Hệ chuyên")["classes"][0]["seats_left"] == 0
    assert {c["id"] for c in check_class_availability(6)["classes"]} == {"TOAN6-T1", "TOAN6-C1"}


@pytest.mark.parametrize(("grade", "track"), [(5, None), ("mười", None), (9, "nâng cao")])
def test_class_availability_errors(grade, track):
    r = check_class_availability(grade, track)
    assert not r["ok"]
    assert r["hint"]


def test_execute_checks_tool_name_and_arguments():
    assert not execute("delete_order", "{}")["ok"]
    assert not execute("lookup_order", "{oops")["ok"]
    assert not execute("lookup_order", json.dumps({"id": "DK1024"}))["ok"]
    assert execute("lookup_order", json.dumps({"order_id": "DK1024"}))["ok"]
