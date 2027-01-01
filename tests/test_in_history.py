"""Check exemption, transfer and retirement dates against the earlier schedules."""
from datetime import date
from copy import deepcopy
import pytest

from cepa import national, import_duty as duty, market_chat
from cepa.engine import evaluate_shipment
from cepa.schedules import lookup_tariff_8digit
from cepa.models import ShipmentInput
from test_independent_in_ordinary import scenario


def record(code, day):
    return national.explore("UAE-IN", code, day, value=10000)["national"]


def test_documented_history_never_extrapolates_an_old_waiver():
    source = duty.pack("IN")["ordinary_history"]
    assert source["coverage"] == {"lines": 252, "entries": 314, "transfers": 131, "exemptions": 20}
    for k, periods in source["lines"].items():
        for period in periods:
            end = period.get("end")
            assert not end or period["start"] < end
            member = duty.india(k, date.fromisoformat(period["start"]), None, None)
            assert member["ordinary"]["locator"] == period["locator"]
            assert any(r["url"].endswith(f"#page={period['page']}") for r in member["sources"])
            if end:
                later = duty.india(k, date.fromisoformat(end), None, None)
                assert later.get("ordinary", {}).get("locator") != period["locator"]
    assert record("25051011", "2024-07-23")["base_pct"] == 2.5
    for day in ("2024-07-24", "2026-04-30", "2026-05-01"):
        r = record("25051011", day)
        assert r["base_pct"] == 0 and r["annex_base_pct"] == 2.5
        assert r["import_duty"]["general_verified"]
        assert r["comparison"]["relief_aed"] == 0


def test_negative_difference_is_extra_cost_not_an_importer_gain():
    lower = record("28152000", "2026-02-01")
    assert lower["comparison"]["difference_aed"] == -200
    assert lower["comparison"]["relief_aed"] == 0
    assert "lower" in lower["guidance"][0][0] and "أقل" in lower["guidance"][0][1]
    assert lower["import_duty"]["ordinary_lower"]
    up = record("28152000", "2026-02-02")
    assert (up["base_pct"], up["preference_pct"]) == (7.5, 2.0)
    assert up["comparison"]["relief_aed"] == 550
    assert not up["import_duty"].get("sws_exempt_from")
    bill = scenario("IN", "28152000")
    bill.update(assessment_date="2026-02-01", expected_shipment_date="2026-02-01")
    v = evaluate_shipment(ShipmentInput.model_validate(bill))
    assert v.economics["buyer_gross_aed"] == 0 and not v.swap_plans


@pytest.mark.parametrize("code", ["25041010", "25061010", "28112200", "38011000"])
def test_sws_change_maintains_zero_surcharge_before_and_after_may(code):
    for day in ("2026-04-30", "2026-05-01"):
        line = lookup_tariff_8digit("UAE-IN", code, date.fromisoformat(day))
        assert line.import_note["sws_exempt_from"] <= day
        assert line.import_note["comparison_pct"] == 2.5
        assert any(
            "255670.pdf" in x["url"] if day < "2026-05-01" else "269755.pdf#page=33" in x["url"]
            for x in line.import_note["sources"]
        )
        bill = scenario("IN", code, 10)
        bill.update(assessment_date=day, expected_shipment_date=day)
        verdict = evaluate_shipment(ShipmentInput.model_validate(bill))
        assert not verdict.economics["available"] and not verdict.swap_plans
        assert "surcharge exemption" in verdict.economics["reason"]
        bill["assumed_surcharge_pct"] = 0
        allowed = evaluate_shipment(ShipmentInput.model_validate(bill))
        if allowed.economics["available"]:
            assert allowed.economics["comparison_aed"] == 16250


@pytest.mark.parametrize("code", ["73181500", "73181600", "73182990"])
def test_omitted_exemption_is_not_a_jump_in_duty(code):
    for day in ("2025-11-01", "2026-02-01", "2026-02-02", "2026-12-29"):
        n = record(code, day)
        assert n["comparison_basis"] == "dated"
        assert n["base_pct"] == 15 and n["comparison"]["difference_aed"] == 1500
        assert any(
            "03/2026" not in x["label"] and x["url"].endswith("#page=24") for x in n["import_duty"]["sources"]
        )


def test_kites_no_backdating_and_no_silent_transfer_of_residual_code():
    for day in ("2025-11-01", "2026-04-30"):
        a = record("48239090", day)
        assert a["annex_base_pct"] == 20
        assert a["state"] == "conditions" and a["comparison"] is None
        assert "kites" in a["import_duty"]["issue"]
    b = record("48239090", "2026-05-01")
    assert b["base_pct"] == 10 and b["comparison"]["relief_aed"] == 1000
    c = record("48239040", "2026-05-01")
    assert not c["comparison"] and c["import_duty"]["ordinary"]["standard_text"] == "20%"
    assert record("21069050", "2026-05-01")["import_duty"]["withdrawn"]["codes"] == ["21069051", "21069059"]
    assert record("26122000", "2026-02-02")["state"] == "conditions"
    assert record("28469090", "2026-05-01")["state"] == "conditions"


def test_notice_priority_and_change_isolation():
    a = record("48239090", "2026-05-01")
    b = deepcopy(a)
    x = a["import_duty"]
    x["notices"][0]["codes"].append("00000000")
    x["annex"]["description"] = "edited"
    x["ordinary"]["confirmation"]["page"] = 999
    a["import_coverage"]["ordinary_history"]["transfers"] = 999
    assert b == record("48239090", "2026-05-01")
    _, _, parts = market_chat.query("Market IN 71081210 2026-05-13", None)
    assert parts["sources"][0]["url"].endswith("272491.pdf#page=2")
    _, _, parts = market_chat.query("Market IN 48239090 2026-05-01", None)
    assert parts["sources"][0]["kind"] == "notification"
