"""Policy rule tests. Rule numbers refer to policy.md."""

from datetime import date, timedelta
from decimal import Decimal

import pytest

from backend.main import ExtractedFields, evaluate
from conftest import POLICY_LIMITS

TODAY = date(2026, 12, 15)
GST = "29ABCDE1234F1Z5"
L1_EMPLOYEE, OTHER_L1_EMPLOYEE, L3_EMPLOYEE = 1, 2, 13


def check(grade, category, amount, **fields):
    """Evaluate one bill on its own and return (decision, rule_number)."""
    bill = ExtractedFields.model_validate({
        "vendor": "Vendor", "bill_number": "B-1", "date": TODAY.isoformat(),
        "amount": amount, "category": category, "gst_number": GST,
    } | fields)
    column = {"L1": 2, "L2": 3, "L3": 4}[grade]
    limits = {row[0]: None if row[column] is None else Decimal(row[column]) for row in POLICY_LIMITS}
    verdict = evaluate(bill, grade, limits, bill.amount, bill.amount, TODAY)
    return verdict.decision, verdict.rule_number


# --- Each rule is triggered (Rule 11 needs the database; see the duplicate tests) ---

@pytest.mark.parametrize("expected, grade, category, amount, fields", [
    pytest.param(("reject", 1), "L1", "meal", 501, {}, id="rule1-meal-cap"),
    pytest.param(("reject", 2), "L3", "meal", 400, {"alcohol_items": ["Beer"]}, id="rule2-alcohol"),
    pytest.param(("reject", 3), "L1", "cab", 300, {"trip_time": "14:30"}, id="rule3-daytime-cab"),
    pytest.param(("needs_more_info", 3), "L2", "cab", 300, {}, id="rule3-cab-time-unknown"),
    pytest.param(("reject", 4), "L1", "cab", 801, {"trip_time": "22:00"}, id="rule4-cab-cap"),
    pytest.param(("reject", 5), "L3", "hotel", 8001, {}, id="rule5-hotel-cap"),
    pytest.param(("needs_more_info", 6), "L1", "hotel", 2001, {}, id="rule6-hotel-approval"),
    pytest.param(("reject", 7), "L1", "train", 400, {"train_class": "1A"}, id="rule7-train-class"),
    pytest.param(("reject", 8), "L1", "health", 1001, {}, id="rule8-health-cap"),
    pytest.param(("needs_more_info", 9), "L3", "meal", 501, {"gst_number": None}, id="rule9-gst"),
    pytest.param(("reject", 10), "L1", "meal", 300, {"date": "2026-11-14"}, id="rule10-bill-age"),
    pytest.param(("needs_more_info", 12), "L1", "train", 400,
                 {"travel_start": "2026-12-10", "travel_end": "2026-12-12"}, id="rule12-trip-length"),
])
def test_rule_is_triggered(expected, grade, category, amount, fields):
    assert check(grade, category, amount, **fields) == expected


# --- Claims just inside each limit are approved ---

@pytest.mark.parametrize("grade, category, amount, fields", [
    pytest.param("L1", "meal", 500, {}, id="rule1-at-cap"),
    pytest.param("L1", "cab", 300, {"trip_time": "21:30"}, id="rule3-after-9pm"),
    pytest.param("L1", "cab", 300, {"trip_time": "14:30", "is_airport_trip": True}, id="rule3-airport"),
    pytest.param("L3", "cab", 300, {"trip_time": "14:30"}, id="rule3-L3-anytime"),
    pytest.param("L1", "hotel", 4000, {"hotel_nights": 2}, id="rule5-cap-is-per-night"),
    pytest.param("L1", "hotel", 2001, {"approval_reference": "APR-1"}, id="rule6-approved"),
    pytest.param("L2", "train", 400, {"train_class": "2A"}, id="rule7-allowed-class"),
    pytest.param("L1", "train", 400,
                 {"travel_start": "2026-12-11", "travel_end": "2026-12-12"}, id="rule12-at-limit"),
])
def test_claim_within_limit_is_approved(grade, category, amount, fields):
    assert check(grade, category, amount, **fields) == ("approve", None)


# --- Missing GST ---

def test_missing_gst_above_500_needs_more_info():
    assert check("L3", "meal", "500.01", gst_number=None) == ("needs_more_info", 9)


def test_missing_gst_at_500_is_approved():
    assert check("L3", "meal", 500, gst_number=None) == ("approve", None)


# --- Bill age ---

@pytest.mark.parametrize("age_days, expected", [(30, ("approve", None)), (31, ("reject", 10))])
def test_bill_age_limit(age_days, expected):
    bill_date = (TODAY - timedelta(days=age_days)).isoformat()
    assert check("L1", "meal", 300, date=bill_date) == expected


# --- Same claim, different grade ---

@pytest.mark.parametrize("category, amount, fields, l1_expected", [
    pytest.param("meal", 1000, {}, ("reject", 1), id="meal"),
    pytest.param("cab", 1000, {"trip_time": "22:00"}, ("reject", 4), id="cab"),
    pytest.param("hotel", 5000, {}, ("needs_more_info", 6), id="hotel"),
    pytest.param("health", 5000, {}, ("reject", 8), id="health"),
    pytest.param("train", 1000, {"train_class": "1A"}, ("reject", 7), id="train"),
])
def test_same_claim_fails_for_l1_but_passes_for_l3(category, amount, fields, l1_expected):
    assert check("L1", category, amount, **fields) == l1_expected
    assert check("L3", category, amount, **fields) == ("approve", None)


# --- Daily meal cap across claims (database) ---

def test_second_meal_over_daily_cap_is_rejected(submit):
    first = submit(L1_EMPLOYEE, bill_number="M-1", amount=300)
    second = submit(L1_EMPLOYEE, bill_number="M-2", amount=250)
    assert (first["decision"], first["daily_total"]) == ("approve", 300)
    assert (second["decision"], second["rule_number"], second["daily_total"]) == ("reject", 1, 550)


def test_daily_cap_is_separate_per_employee_and_day(submit):
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    submit(L1_EMPLOYEE, bill_number="M-1", amount=300)
    assert submit(OTHER_L1_EMPLOYEE, bill_number="M-2", amount=300)["decision"] == "approve"
    assert submit(L1_EMPLOYEE, bill_number="M-3", amount=300, date=yesterday)["decision"] == "approve"


def test_rejected_meal_does_not_use_up_daily_cap(submit):
    assert submit(L1_EMPLOYEE, bill_number="M-1", amount=1000)["decision"] == "reject"
    second = submit(L1_EMPLOYEE, bill_number="M-2", amount=200)
    assert (second["decision"], second["daily_total"]) == ("approve", 200)


# --- Rule 11: duplicates (database) ---

@pytest.mark.parametrize("second_employee", [L1_EMPLOYEE, OTHER_L1_EMPLOYEE])
def test_duplicate_bill_is_rejected(submit, client, second_employee):
    assert submit(L1_EMPLOYEE)["decision"] == "approve"
    duplicate = submit(second_employee)
    assert (duplicate["decision"], duplicate["rule_number"]) == ("reject", 11)
    assert len(client.get("/claims").json()) == 1


def test_different_bill_number_is_not_a_duplicate(submit):
    submit(L3_EMPLOYEE, bill_number="A-1")
    assert submit(L3_EMPLOYEE, bill_number="A-2")["decision"] == "approve"


def test_needs_more_info_claim_can_be_resubmitted(submit):
    first = submit(L3_EMPLOYEE, amount=900, gst_number=None)
    assert (first["decision"], first["rule_number"]) == ("needs_more_info", 9)
    second = submit(L3_EMPLOYEE, amount=900)
    assert (second["decision"], second["claim_id"]) == ("approve", first["claim_id"])
    assert submit(L3_EMPLOYEE, amount=900)["rule_number"] == 11


def test_rejected_claim_cannot_be_resubmitted(submit):
    assert submit(L1_EMPLOYEE, amount=900)["rule_number"] == 1
    assert submit(L1_EMPLOYEE, amount=900)["rule_number"] == 11
