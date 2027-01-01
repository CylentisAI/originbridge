"""Article 2.18(5) priority never substitutes a price into the Article 3.4 screen."""
from copy import deepcopy
from datetime import date

import pytest

from cepa import commerce, dr_congo, market_shipment, national, partner_projection, partner_screen
from cepa.engine import evaluate_shipment
from cepa.schedules import lookup_tariff
from test_partner_atlantic import supplied


CONTROL = date(2026, 12, 29)
FORWARD = date(2027, 1, 11)
ANNIVERSARY = date(2027, 10, 30)
# Annex XV page, Annex 2A page, ordinary rate, year 1 and year 2.
EXACT = {
    "12081000": (35, 28, 5, 8, 6),
    "18050000": (35, 31, 5, 8, 6),
    "72091700": (35, 93, 5, 9, 8),
    "73170010": (36, 97, 10, 18, 16),
}
# Soybeans, cocoa paste, hot-rolled steel, iron wire.
INPUT = {"12081000": "120190", "18050000": "180310", "72091700": "720827", "73170010": "721710"}


def reading(code, day=FORWARD):
    return national.reading("UAE-CD", code, day, value=120_000)


def product(code, day, cost=58_500, material=None, operation="substantial_manufacturing"):
    return supplied(
        "CD", product_hs_code=code, product_name=dr_congo.label(code)[:94],
        manufacturing_operation=operation, expected_import_date=day.isoformat(), bom_lines=[{
            "line_id": "M1", "description": "Manufacturing input", "cost_aed": cost,
            "origin_country": "CN", "hs_code": material or code[:6],
        }],
    )


@pytest.mark.parametrize("code", EXACT)
@pytest.mark.parametrize("day", [CONTROL, FORWARD, ANNIVERSARY])
def test_lower_ordinary_can_only_supply_the_independent_materials_question(code, day):
    ref_page, ann_page, normal, first, second = EXACT[code]
    n = reading(code, day)
    raw = n["dr_congo"]
    assert raw["treaty"]["annual_pct"][:2] == [first, second]
    assert raw["treaty"]["source"]["page"] == ann_page
    assert n["shipment_scope"] == "origin_only" and not n["calculation_supported"]
    assert not raw["pair"] and not raw["origin_trial"]
    assert n["shipment_ordinary_pct"] is None and n["shipment_preference_pct"] is None
    assert all("2.18(5)" in s for s in n["shipment_notice"])
    if day == CONTROL:
        assert n["state"] == "conditions" and raw["controls"] == ["lower_ordinary"]
        general = raw["statutory"]["general"]
        assert general["page"] == ref_page and general["tag"] == code and general["pct"] == normal < first
        assert any(src["page"] == 14 and "2.18(5)" in src["title"] for src in raw["sources"])
    else:
        o = n["shipment_outlook"]
        assert not o["statutory"] and o["recheck_required"] and o["lower_ordinary_check"]
        assert o["comparison_pct"] is None and o["preference_pct"] is None
        if day == FORWARD:
            assert o["route"] == "two_dates" and o["alternatives"] == dict(calendar=second, anniversary=first)
        else:
            assert o["route"] == "coincident" and not o["alternatives"]
    assert not lookup_tariff("UAE-CD", code, day).priced
    menu = partner_screen._terms(n)
    assert menu["key"] == "3.4" and menu["shift"] == "CTH" and menu["basis"] == {"EXW": 35}
    shipment = product(code, day)
    at = evaluate_shipment(shipment)
    assert at.status == "QUALIFIES"
    assert at.duty_at_stake_per_shipment_aed is None and not at.economics["available"] and not at.swap_plans
    over = evaluate_shipment(product(code, day, 58_500.01))
    assert over.status == "DOES_NOT_QUALIFY" and not over.swap_plans
    shift = evaluate_shipment(product(code, day, 59_000, material=INPUT[code]))
    assert shift.status == "QUALIFIES" and shift.duty_at_stake_per_shipment_aed is None
    limited = evaluate_shipment(product(code, day, operation="simple_repackaging_labeling"))
    assert limited.status == "BLOCKED_INSUFFICIENT_OPERATION"
    doc = shipment.model_dump(mode="json")
    case = dict(case_id="TEST", revision=1, shipment=doc, original_shipment=doc)
    assert commerce.forecast(case=case, saved={}, day=day) is None


@pytest.mark.parametrize("day", [CONTROL, FORWARD, ANNIVERSARY])
def test_lower_ordinary_notice_in_both_public_readings(day):
    p = market_shipment.preview("UAE-CD", hs="12081000", on=day.isoformat())
    v = p["result"]
    assert not v["economics"]["available"] and v["duty_at_stake_per_shipment_aed"] is None
    for lang, notice in zip(("en", "ar"), v["evidence"]["national"]["shipment_notice"], strict=True):
        assert notice in p["summary"][lang] and "2.18(5)" in notice


@pytest.mark.parametrize("code", ["85078000", "38259000", "33079090", "71181000", "09011100"])
def test_other_exclusions_and_conditions_never_use_the_lower_ordinary_route(code):
    for day in (CONTROL, FORWARD, ANNIVERSARY):
        n = reading(code, day)
        assert n["shipment_scope"] == "held"
        assert not n["origin_test_supported"] and not n["calculation_supported"]
        assert not n.get("shipment_outlook")


def test_old_future_and_altered_readings_never_unlock_origin():
    for day in (date(2026, 10, 29), date(2028, 1, 1)):
        assert reading("12081000", day)["shipment_scope"] == "held"
    for day in (CONTROL, FORWARD):
        for mutate in (
            lambda t: t["controls"].append("hazardous"),
            lambda t: t["statutory"]["general"].update(pct=12),
            lambda t: t["psr"].update(exw=30),
            lambda t: t["treaty"]["annual_pct"].__setitem__(1, 8),
            lambda t: t.update(code="18050000"),
            lambda t: t.update(on="2026-12-31"),
        ):
            n = deepcopy(reading("12081000", day))
            n.pop("shipment_outlook", None)
            mutate(n["dr_congo"])
            assert partner_screen._terms(n) is None and partner_projection.forward(n, None) is None


def test_normal_pair_and_uncertain_second_year_keep_separate_prior_treatment():
    now, early, late = (reading("48191000", day) for day in (CONTROL, FORWARD, ANNIVERSARY))
    assert now["shipment_scope"] == "full" and now["shipment_ordinary_pct"] == 5
    assert now["shipment_preference_pct"] == 4.5
    assert early["shipment_scope"] == "origin_only" and early["shipment_ordinary_pct"] is None
    assert early["shipment_outlook"]["alternatives"] == {"calendar": 4, "anniversary": 4.5}
    assert late["shipment_scope"] == "forecast" and late["shipment_preference_pct"] == 4
    assert not late["shipment_outlook"].get("lower_ordinary_check")
