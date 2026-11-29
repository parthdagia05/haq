from datetime import date
from app import rules, config


def test_compensation_math():
    m = {"work_name": "तालाब", "days_worked": 12, "wage_rate": 300, "end_date": "2026-10-28", "stage": "fto_second_sign"}
    e = rules.compute_entitlement(m, today=date(2026, 11, 29))
    assert e.wages_owed == 3600
    assert e.due_date == "2026-11-12"          # closure + 15 days
    assert e.days_late == 17
    assert e.compensation == round(3600 * 0.0005 * 17, 2) == 30.6
    assert e.stage_level == "state"


def test_not_late_and_paid():
    m = {"work_name": "x", "days_worked": 5, "wage_rate": 300, "end_date": "2026-11-20", "stage": "centre_pending"}
    assert rules.compute_entitlement(m, today=date(2026, 11, 29)).days_late == 0
    m["end_date"], m["stage"] = "2026-01-01", "paid"
    assert rules.compute_entitlement(m, today=date(2026, 11, 29)).compensation == 0
