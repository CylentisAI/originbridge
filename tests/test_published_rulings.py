"""Examples previously labelled court validation. These are scope and source checks only."""
from datetime import date
import pytest
from conftest import fixture
from cepa.engine import evaluate_shipment
from cepa.reference_checks import compare, run_checks
from cepa.schedules import MANIFEST, TABLES, lookup_tariff_8digit


def test_arithmetic_schedule_intersection():
    assert MANIFEST["counts"] == {"IN":11908,"AU":6752,"AU_rules":5612,"IN_2026":10955}
    pairs = [(row[4][4], TABLES["IN_2026"][hs][2]) for hs, row in TABLES["IN"].items()
             if row[4] and hs in TABLES["IN_2026"]]
    assert len(pairs) == 9392
    assert all(a == b for a,b in pairs)


@pytest.mark.parametrize("code,decision", [
    ("71081200","HOLD_TRQ_AUTH_REQUIRED"), ("71101110","HOLD_SCOPE"),
    ("74081190","HOLD_TRQ_AUTH_REQUIRED"), ("20081920","HOLD_SCOPE"),
    ("76020010","EXCLUDED_FROM_CEPA"), ("62034200","HOLD_CLASSIFICATION"),
])
def test_cannot_assert_new_code_quota_or_unpriced_goods(code,decision):
    ship = fixture("C03").model_copy(update={"product_hs_code":code})
    v = evaluate_shipment(ship)
    assert v.status == decision and v.duty_at_stake_per_shipment_aed is None
    assert not v.swap_plans and v.customs_filing_codes == {}


def test_naphtha_schedule_line_does_not_prove_legal_entitlement():
    t = lookup_tariff_8digit("UAE-IN","2710.12.21",date(2026,12,28))
    assert t.mfn_bcd_pct == 2.5 and t.preferential_pct == 0 and t.serial == 1963


def test_agreement_before_entry_after_window():
    assert lookup_tariff_8digit("UAE-AU","76101000",date(2025,9,30)).preferential_pct is None
    assert lookup_tariff_8digit("UAE-IN","33049990",date(2033,1,1)).preferential_pct is None
    assert not lookup_tariff_8digit("UAE-IN","x33049990")
    assert not lookup_tariff_8digit("UAE-IN","330499900")


def test_reference_suite_and_bad_evaluator(client):
    data = run_checks()
    assert data["passed"] == data["total_cases"] == 45
    assert not data["failed"] and data["negative_control_rejected"]
    assert all(not compare(case, lambda topic, query: ({}, None))["passed"] for case in data["cases"])
    for route in ("/api/benchmark", "/api/v1/rulings-validation"):
        payload = client.get(route).json()
        assert payload == data
        assert "No broker validation" in payload["scope"]
