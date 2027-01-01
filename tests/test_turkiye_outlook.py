"""Turkish material-only decisions and separate, conditional forward pricing."""
from copy import deepcopy
from datetime import date

import pytest

from cepa import commerce, market_shipment, national, partner_projection, partner_screen, turkiye
from cepa.engine import evaluate_shipment
from cepa.schedules import lookup_tariff
from test_partner_atlantic import supplied


CONTROL = turkiye.LAST
FORWARD = date(2027, 1, 11)


def reading(code, day=FORWARD):
    return national.reading("UAE-TR", code, day, value=120_000)


def product(code, day=FORWARD, price=45_000):
    return supplied(
        "TR", product_hs_code=code, product_name=turkiye.label(code)[-94:],
        expected_import_date=day.isoformat(), bom_lines=[{
            "line_id": "M1", "description": "Manufacturing input", "cost_aed": price,
            "origin_country": "CN", "hs_code": "740721",
        }],
    )


@pytest.mark.parametrize("code,ordinary,route,saving", [
    ("848180400000", 2.2, "immediate", 2640),  # previously available
    ("842531000011", 0, "immediate", 0),       # alternative ceiling
    ("844630000000", 1.7, "immediate", 2040),
    ("851769909029", 0, "tr_zero", 0),         # no benefit under either schedule
    ("854470000000", 0, "tr_zero", 0),
])
def test_projected_pairs_never_change_the_statutory_reader(code, ordinary, route, saving):
    checked, future = reading(code, CONTROL), reading(code)
    assert checked["shipment_scope"] == "full" and not checked.get("shipment_outlook")
    assert future["state"] == "period_review" and future["shipment_scope"] == "forecast"
    assert not future["general_comparison_supported"] and not future["turkiye"]["pair"]
    plan = future["shipment_outlook"]
    assert plan["route"] == route and plan["origin_assumed"]
    assert not plan["statutory"] and plan["recheck_required"]
    assert plan["edition"] == partner_projection.edition("TR")
    assert plan["source_line"] == checked["line_sha256"] == future["line_sha256"]
    assert plan["origin_terms"] == partner_screen._terms(checked)
    assert plan["comparison_pct"] == ordinary and plan["preference_pct"] == 0
    assert "Forecast" in future["shipment_notice"][0] and "توقع" in future["shipment_notice"][1]
    if route == "immediate":
        en, ar = future["shipment_notice"]
        assert "stated preference applies" in en and "both rates" in en
        assert "وسريان التفضيل" in ar and "النسبتين" in ar
    if route == "tr_zero":
        assert checked["turkiye"]["commitment"]["category"] == "7"
        assert any(link["url"].endswith("#page=11") for link in plan["sources"])
    verdict = evaluate_shipment(product(code))
    assert verdict.status == "QUALIFIES" and verdict.duty_at_stake_per_shipment_aed == saving
    assert verdict.economics["comparison_basis"] == "forecast" and not verdict.economics["comparison_checked"]
    assert verdict.tariff_treatment == ("REDUCED" if saving else "UNCHANGED")


@pytest.mark.parametrize("day", [CONTROL, FORWARD])
@pytest.mark.parametrize("code", ["842531000011", "844630000000"])
def test_column_four_can_establish_origin_but_failure_needs_column_three(day, code):
    n = reading(code, day)
    assert "column 3" in n["shipment_notice"][0] and "العمود 3" in n["shipment_notice"][1]
    menu = partner_screen._terms(n)
    assert menu["cap"] == {"pct": 50, "materials": "non_originating"}
    assert not menu["shift"] and "column 3" in menu["manual_route"]
    assert any(s["page"] == 137 for s in menu["sources"])
    at_limit = evaluate_shipment(product(code, day))
    assert at_limit.status == "QUALIFIES"
    over = evaluate_shipment(product(code, day, 45_000.01))
    assert over.status == "HOLD_EVIDENCE" and not over.swap_plans
    assert "Annex 7-2 column 3" in " ".join(over.unresolved)


@pytest.mark.parametrize("code,route", [
    ("330499001000", "tr_igv"), ("842541000000", "tr_igv"),
    ("760429900000", "tr_excluded"), ("711620800000", "tr_excluded"),
    ("840211000000", "tr_precision"),
])
@pytest.mark.parametrize("day", [CONTROL, FORWARD])
def test_unsettled_charges_preserve_origin_but_never_amounts_or_swaps(code, route, day):
    n = reading(code, day)
    t = n["turkiye"]
    assert n["shipment_scope"] == "origin_only" and t["additional"] and t["pair"] is None
    assert not n["calculation_supported"] and not n.get("general_comparison_supported")
    assert n["shipment_preference_pct"] is n["shipment_ordinary_pct"] is None
    if day == FORWARD:
        o = n["shipment_outlook"]
        assert o["route"] == route and not o["statutory"]
        assert o["preference_pct"] is o["comparison_pct"] is None
        assert any(x["url"] == t["additional"]["source"]["url"] for x in o["sources"])
        assert "No saving calculated" in n["shipment_notice"][0]
    if route == "tr_precision":
        assert not t["cross_checked"] and not t["origin_trial"]
        assert t["main"]["precision"]["displayed"] == "1.7"
        assert t["main"]["precision"]["raw"] == "1.7181818181818178"
        assert "stored and displayed" in n["shipment_notice"][0] and "المخزّنة" in n["shipment_notice"][1]
    tariff = lookup_tariff("UAE-TR", code, day)
    assert not tariff.priced
    shipment = product(code, day)
    v = evaluate_shipment(shipment)
    assert v.status == "QUALIFIES"
    assert v.duty_at_stake_per_shipment_aed is None and not v.economics["available"] and not v.swap_plans
    raw = shipment.model_dump(mode="json")
    c = {"case_id": "TEST", "revision": 1, "shipment": raw, "original_shipment": raw}
    assert commerce.forecast(case=c, saved={}, day=day) is None


@pytest.mark.parametrize("code", ["840211000000", "330499001000"])
def test_bilingual_notice_on_the_public_shipment_exercise(code):
    sample = market_shipment.preview("UAE-TR", hs=code, on=FORWARD.isoformat())
    v = sample["result"]
    assert not v["economics"]["available"] and v["duty_at_stake_per_shipment_aed"] is None
    for lang, notice in zip(("en", "ar"), v["evidence"]["national"]["shipment_notice"], strict=True):
        assert notice in sample["summary"][lang] and "İGV" in notice


@pytest.mark.parametrize("code", [
    "180690110000", "853650800010", "010121000000", "170490991011",
    "151710100000", "390110900011", "390761000000", "841370519000", "850163000000",
])
def test_no_rollover_of_a_quota_safeguard_trace_or_classification_hold(code):
    for day in (CONTROL, FORWARD):
        n = reading(code, day)
        assert not n.get("shipment_outlook") and n["shipment_scope"] == "held"
        assert not n["origin_test_supported"] and not n["calculation_supported"]


@pytest.mark.parametrize("code", ["330499001000", "842531000011", "840211000000", "851769909029"])
def test_changed_assumptions_or_out_of_period_never_receive_a_projection(code):
    past, current = reading(code, CONTROL), reading(code)
    orig, future = past["turkiye"], current["turkiye"]
    assert turkiye.forecast_basis(future, orig)
    assert not turkiye.forecast_basis(orig, orig)
    assert reading(code, date(2027, 12, 31))["origin_test_supported"]
    assert not reading(code, date(2028, 1, 1)).get("shipment_outlook")
    for name, value in (("code", "000000000000"), ("line_sha256", "0" * 64),
                        ("as_of", "2027-02-13"), ("quota", ["x"]), ("collisions", ["x"]),
                        ("version", "other"), ("trace_required", True)):
        assert not partner_projection.forward({**current, name: value}, None)
    for row in (orig, future):
        for key, value in (("additional", {}), ("edition_sha256", "x"), ("origin_quota", {}),
                           ("commitment", {}), ("safeguards", ["x"]), ("sources", [])):
            altered = {**row, key: value}
            left, right = (future, altered) if row is orig else (altered, orig)
            assert not turkiye.forecast_basis(left, right)
        bad = deepcopy(row)
        bad["psr"]["candidates"][0]["column4"] = "Different terms"
        left, right = (future, bad) if row is orig else (bad, orig)
        assert not turkiye.forecast_basis(left, right)


def test_a_precision_hold_with_any_other_issue_remains_a_hold():
    n = reading("840211000000", CONTROL)
    assert partner_screen._terms(n)
    for key, value in (("exact", False), ("trace_required", True), ("quota", True),
                       ("line_sha256", ""), ("collisions", ["z"]), ("caution", True),
                       ("as_of", "2026-10-05"), ("general_pct", 0), ("preference_pct", 0)):
        assert not partner_screen._terms({**n, key: value})
    row = n["turkiye"]
    for key, value in (("controls", ["precision", "additional", "special_scope"]),
                       ("main", {}), ("psr", {}), ("additional", None), ("origin_quota", ["a"])):
        assert not turkiye.precision_rule({**row, key: value})


@pytest.mark.parametrize("day", [CONTROL, FORWARD])
def test_a_different_independent_ceiling_is_read_from_the_corresponding_row(day):
    code = "910511000000"
    n = reading(code, day)
    assert n["shipment_scope"] == "origin_only" and n["turkiye"]["psr"]["page"] == 209
    menu = partner_screen._terms(n)
    assert not menu["shift"] and menu["cap"]["pct"] == 30
    assert all(mention in " ".join(n["shipment_notice"]) for mention in ("column 3", "العمود 3", "İGV"))
    at_limit = evaluate_shipment(product(code, day, 27_000))
    over = evaluate_shipment(product(code, day, 27_000.01))
    assert at_limit.status == "QUALIFIES" and over.status == "HOLD_EVIDENCE"
    assert not any(v.economics["available"] or v.swap_plans for v in (at_limit, over))
