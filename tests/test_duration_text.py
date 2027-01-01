"""Check durations at the supplier, exporter and saved-record boundaries."""
from datetime import date, timedelta

import pytest

from cepa.duration_text import days_ar, days_en
from cepa.negotiation_words import counter


@pytest.mark.parametrize("days,en,ordinary,calendar", [
    (1, "1 calendar day", "يوم واحد", "يوم تقويمي واحد"),
    (2, "2 calendar days", "يومان", "يومين تقويميين"),
    (3, "3 calendar days", "3 أيام", "3 أيام تقويمية"),
    (7, "7 calendar days", "7 أيام", "7 أيام تقويمية"),
    (10, "10 calendar days", "10 أيام", "10 أيام تقويمية"),
    (11, "11 calendar days", "11 يوماً", "11 يوماً تقويمياً"),
    (12, "12 calendar days", "12 يوماً", "12 يوماً تقويمياً"),
    (99, "99 calendar days", "99 يوماً", "99 يوماً تقويمياً"),
    (100, "100 calendar days", "100 يوم", "100 يوم تقويمي"),
    (103, "103 calendar days", "103 أيام", "103 أيام تقويمية"),
    (112, "112 calendar days", "112 يوماً", "112 يوماً تقويمياً"),
])
def test_supplier_request_respects_calendar_and_reserve(days, en, ordinary, calendar):
    today = date(2026, 12, 30)
    actual = today + timedelta(days=days + 2)
    mandate = {"deliver_by": actual.isoformat(), "minimum_slack_days": 2, "allow_expedite": False, "allow_alternatives": False}
    case = {"deliver_by": (actual + timedelta(days=3)).isoformat()}
    original = (dict(mandate), dict(case))
    message = counter(case, mandate, {"late"}, today)
    assert en + " from approval" in message["en"]
    assert "خلال " + calendar + " من الاعتماد" in message["ar"]
    assert "No order" in message["en"] and "لا شراء" in message["ar"]
    assert days_ar(days) == ordinary
    assert (mandate, case) == original
    assert counter(case, mandate, {"late"}, actual) is None


def test_unknown_durations_are_distinct_from_zero_and_two_has_a_dual_form():
    assert days_ar(None) == days_ar("—") == days_en("—") == days_en(None) == "—"
    assert days_en(0) == "0 days" and days_ar(0) == "0 يوم"
    assert days_ar(2, oblique=True) == "يومين"
    assert days_ar(2, calendar=True) == "يومان تقويميان"
    assert days_en(1, "supplier") == "1 supplier day"
    assert days_en(2, "supplier") == "2 supplier days"


@pytest.mark.parametrize("qty,word", [(1, "يوم"), (2, "يوم"), (8, "أيام"), (12, "يوماً"), (100, "يوم")])
def test_explicit_browser_edits_preserve_the_digit_and_its_meaning(qty, word):
    from cepa.channel_input import change_request

    for unit, action, label in [(word, "احجز", "حدد المهلة"),
                                ("day" if qty == 1 else "days", "Reserve", "Set deadline to")]:
        assert change_request(f"{action} {qty} {unit}") == {"reserve": qty}
        assert change_request(f"{label} {qty} {unit}") == {"days": qty}
        assert change_request(f"{label} {qty} {unit}?") is None
