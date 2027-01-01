"""Independent tariff evidence and reconciliation across local operations.

The inputs reuse a fictional bill solely as a stable arithmetic control while
the destination item changes. No classification or process is inferred. The
market comparison excludes optional surcharge, so use zero surcharge unless
a test explicitly checks its separate effect.
"""
from copy import deepcopy
from datetime import date, datetime, timezone
from decimal import Decimal as D

import pytest

from cepa import business_clock
from cepa.examples import DEMO_SCENARIOS
from cepa.schedules import lookup_tariff_8digit
from test_product_operations import act, session, state


DAY = "2026-12-29"


def scenario(iso, code, surcharge=0):
    shipment = deepcopy(DEMO_SCENARIOS["skincare_india"]["shipment"])
    shipment.update(
        product_hs_code=code, destination_corridor="UAE-" + iso,
        product_name="Independent arithmetic control " + code, shipment_id="TEST-" + code,
        supporting_docs=[], assessment_date=DAY, expected_shipment_date=DAY,
        sourcing_mode="directory", scenario_kind="sample", assumed_surcharge_pct=surcharge,
    )
    assert shipment["customs_value_aed"] == 650000
    return shipment


def read(response):
    assert response.status_code == 200, response.text[:150]
    return response.json()


def fixture_product(c, key, code):
    params = {
        "sku": "FICT-" + code, "confirmed": True,
        "components": {"BOM-04": {"key": "PET-50ML", "unit": "each",
                                    "label": "50 mL airless PET bottle with pump", "quantity": 12000}},
    }
    saved = act(c, "products", "create", params, key=key)
    return next(q for q in state(c, "products", key)["passports"] if q["id"] == saved["product"])


@pytest.mark.parametrize("iso,code,annex,ordinary,preference,category,dated", [
    ("IN", "48239090", 20, 10, 0, "annex", True),
    ("IN", "72026000", 2.5, 0, 0, "annex", True),
    ("IN", "60063100", 20, None, None, "mixed", False),
    ("IN", "39076110", 7.5, None, None, "conditional", False),
    ("IN", "33049990", 20, 20, 0, "annex", False),
    ("IN", "39042200", 10, 7.5, 5, "annex", True),
    ("AU", "32050000", 5, 0, 0, "simple", True),
    ("AU", "90181100", 0, None, None, "conflict", False),
])
def test_operations_and_trade_use_the_same_origin_and_duty_basis(
        client, monkeypatch, iso, code, annex, ordinary, preference, category, dated):
    monkeypatch.setenv("ORIGINBRIDGE_DEMO", "1")
    fixed = datetime(2026, 12, 29, 9, tzinfo=timezone.utc)
    monkeypatch.setattr(business_clock, "now", lambda owner=None: fixed)
    session(client, "demo")
    s = scenario(iso, code)
    corridor = s["destination_corridor"]
    args = {"on": DAY, "value": 650000}
    supported = ordinary is not None
    basis = "dated" if dated else "historical" if supported else "review"
    expected = None if not supported else D("6500") * (D(str(ordinary)) - D(str(preference)))
    notice = read(client.get(f"/api/v1/schedule/{corridor}/{code}", params=args))
    trade = read(client.post(f"/api/markets/{corridor}/compare", json={"hs": code, **args}))
    for r in (notice, trade):
        n = r["national"]
        assert n["code"] == code
        assert n["annex_base_pct"] == annex
        assert n["comparison_supported"] is supported
        assert n["comparison_basis"] == basis
        assert n["import_duty"]["category"] == category
        assert n["import_duty"]["general_verified"] is dated
        assert n["import_duty"]["sources"] and n["import_duty"]["pack_sha256"]
        if supported:
            assert n["base_pct"] == ordinary and n["preference_pct"] == preference
            assert n["comparison"]["difference_aed"] == expected
            assert not n["comparison"]["includes_other_charges"]
        else:
            assert n["comparison"] is None
    run = read(client.post("/api/run", json={"shipment": s}))
    planning = read(client.post("/api/planning/run", json={"shipment": s}))
    assert planning["basis"] == "planning"
    case = read(client.post("/api/cases", json={"shipment": s}))
    key = case["case_id"]
    stored = read(client.get("/api/cases/" + key))
    passport = fixture_product(client, key, code)
    v0 = run["verdict"]
    for v in (v0, planning["schedule_verdict"], case["verdict"], stored["verdict"], passport["verdict"]):
        assert v["status"] == v0["status"]
        economic = v["economics"]
        assert economic["comparison_basis"] == basis
        assert economic["comparison_checked"] is dated
        assert economic["available"] is supported
        assert economic["buyer_gross_aed"] == expected
        assert economic["comparison_pct"] == ordinary
        assert economic["preference_pct"] == preference
        assert economic["annual_buyer_gross_aed"] == (expected * 12 if supported else None)
        if not supported or expected == 0:
            assert not v["swap_plans"]
    margin = state(client, "margin", key)["data"]
    invest = state(client, "invest", key)["data"]
    item, = invest["inventory"]["products"]
    assert item["hs"] == code
    for evidence in (margin["evidence"], item["evidence"]):
        assert evidence["comparison_basis"] == evidence["national"]["comparison_basis"] == basis
        assert evidence["import_duty"]["category"] == category
        assert evidence["national"]["comparison_supported"] is supported
        assert evidence["national"]["import_duty"]["general_verified"] is dated
        assert evidence["import_duty"]["pack_sha256"] == trade["national"]["import_duty"]["pack_sha256"]
        assert evidence["national"]["guidance"] == trade["national"]["guidance"]
    windows = item["windows"]
    assert windows and all(w["basis"]["import_duty"]["forecast"] for w in windows)
    assert all(w["basis"]["comparison_basis"] == ("forecast" if supported else "review") for w in windows)
    if supported:
        assert windows[0]["pair"][0] == ordinary
        if margin["available"]:
            assert margin["selected"]["gross_aed"] == expected
        win = invest["result"]["recommended"]
        if win:
            for product in win["products"]:
                for period in product["intervals"]:
                    assert period["basis"]["import_duty"]["forecast"]
                    if expected == 0:
                        assert period["duty_aed"] == 0
    else:
        assert all(w["pair"] is None for w in windows)
        assert not margin["available"] and not margin["can_approve"]
        assert invest["result"]["recommended"] is None


def test_surcharge_is_an_assumption_distinct_from_the_base_tariff(client):
    s = scenario("IN", "48239090", surcharge=10)
    result = read(client.post("/api/run", json={"shipment": s}))["verdict"]["economics"]
    assert result["assumed_surcharge_pct"] == 10
    assert result["comparison_pct"] == 10
    assert result["comparison_with_surcharge_pct"] == 11
    assert result["buyer_gross_aed"] == D("650000") * D("0.10") * D("1.10")


@pytest.mark.parametrize("code", [
    "60041000", "60049000", "60062200", "60063100", "60063200",
    "60063300", "60063400", "60064200", "60069000",
])
def test_nine_2025_mixed_rate_floors_cannot_be_treated_as_ad_valorem(code):
    t = lookup_tariff_8digit("UAE-IN", code, date(2026, 12, 29))
    assert not t.priced
    assert t.import_note["ordinary"]["start"] == "2025-02-02"
    assert t.import_note["ordinary"]["category"] == "mixed"
    assert "INR 115" in t.import_note["ordinary"]["standard_text"]


def test_quota_pool_and_later_gold_changes_remain_explicit(client):
    def info(code, when):
        result = read(client.get("/api/markets/UAE-IN", params={"hs": code, "on": when, "value": 650000}))
        n = result["national"]
        assert n["comparison"] is None and not n["calculation_supported"]
        return n["import_duty"]

    old = info("71081200", "2026-05-01")
    assert {"71081210", "71081290"} <= set(old["withdrawn"]["codes"])
    for day, bcd, aidc in (("2026-05-12", "4", "1"), ("2026-05-13", "10", "4")):
        gold, = info("71081210", day)["notices"]
        assert str(gold["bcd"]) == bcd and str(gold["aidc"]) == aidc
    quota, = info("39041010", DAY)["notices"]
    assert quota["table"] == "III" and str(quota["serial"]) == "8"
    assert len(quota["pool_codes"]) == 9
    assert {"39041010", "39042100", "39049090"} <= set(quota["pool_codes"])


def test_investment_cannot_merge_a_forecast_with_identical_historical_rate_cells():
    from cepa.commerce_screen import duty_condition
    from cepa.investment_engine import _windows
    from cepa.models import ShipmentInput

    # The first projected month falls exactly on the evidence cut-off.
    # Both dates are in the same Indian stage and both show 20% to 0%.
    product = ShipmentInput.model_validate(scenario("IN", "33049990"))
    known, projected = _windows(product, date(2026, 11, 29), 3)
    assert known["pair"] == projected["pair"] == (20, 0)
    assert known["year"] == projected["year"] == 5
    assert known["through"] == 1 and projected["from"] == 2 and projected["through"] == 3
    assert known["basis"]["comparison_basis"] == "historical"
    assert projected["basis"]["comparison_basis"] == "forecast"
    assert not known["basis"]["import_duty"]["forecast"]
    assert projected["basis"]["import_duty"]["forecast"]
    en, ar = duty_condition(known["basis"], projected["basis"])
    assert "Historical comparison" in en and "forecasts" in en
    assert "مقارنة تاريخية" in ar and "توقعات" in ar


def test_non_cepa_dcs_alternative_is_disclosed_at_zero_too():
    from cepa.commerce_screen import duty_condition, duty_context

    t = lookup_tariff_8digit("UAE-AU", "72081000", date.fromisoformat(DAY))
    assert t.import_note["alternative_pct"] == 0
    en, ar = duty_condition(duty_context("AU", t.import_note, t.priced))
    assert "Dated duty comparison" in en and "مقارنة رسوم مؤرخة" in ar
    assert "DCS" in en and "DCS" in ar
