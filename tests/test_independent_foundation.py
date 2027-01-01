"""Independent controls for the original India and Australia UAE-export screens.

All observations are synthetic, with dates supplied explicitly. See
docs/independent-in-au.md for attribution and scope of the legal checks.
"""
from datetime import date
from decimal import Decimal as D

from pydantic import ValidationError
import pytest

from cepa.engine import evaluate_shipment
from cepa.models import ShipmentInput
from cepa.schedules import TABLES, lookup_tariff_8digit
from cepa.treaties import lookup_psr


def material(code, amount, **details):
    return {"description": "Sample material", "hs_code": code, "origin_country": "CN",
            "origin_verified": True, "cost_aed": amount, **details}


def sample(*lines, code="33049990", partner="IN", fob=1000, when="2026-12-29", **kwargs):
    return ShipmentInput(exporter_name="Independent UAE fixture", product_name="Independent control",
                         destination_corridor="UAE-" + partner, product_hs_code=code,
                         fob_value_aed=fob, customs_value_aed=fob,
                         assessment_date=when, expected_shipment_date=when,
                         manufacturing_operation="substantial_manufacturing",
                         confirmed_final_manufacture_uae=True,
                         bom_lines=[{"line_id": "M" + str(i), **m} for i, m in enumerate(lines)],
                         **kwargs)


@pytest.mark.parametrize("partner,code", [("IN", "33049990"), ("AU", "33049900")])
@pytest.mark.parametrize("fob", [1000, 10_000_000_000])
def test_ctc_limit_excludes_the_first_fil_above_ten_percent(partner, code, fob):
    # IN Art 3.4(1)(a) and AU Art 3.6(1)(a). Make AU's parallel value
    # route fail independently, using an input from a different heading.
    other = [material("291100", 6 * fob // 10)] if partner == "AU" else []
    for fils in (0, 1):
        shift_failure = D(fob) / 10 + D(fils) / 100
        verdict = evaluate_shipment(sample(material("330499", float(shift_failure)), *other,
                                            partner=partner, code=code, fob=fob))
        acceptable = shift_failure * 100 <= 10 * fob
        assert verdict.ctc_passed is acceptable
        assert verdict.de_minimis_applied is acceptable
        assert verdict.status == ("QUALIFIES" if acceptable else "DOES_NOT_QUALIFY")


def test_eligibility_does_not_round_away_a_fraction_of_a_fil():
    # The model can reject unsupported money precision at ingestion. If
    # accepted, the original non-originating amount must govern the test.
    try:
        declared = sample(material("291100", 600.001))
    except ValidationError:
        return
    verdict = evaluate_shipment(declared)
    assert verdict.status != "QUALIFIES"
    assert not verdict.swap_plans
    assert not any(check.passed for check in verdict.rvc_checks)


@pytest.mark.parametrize("partner,code", [("IN", "33049990"), ("AU", "33049900")])
@pytest.mark.parametrize("phantom", ["888888", "300001"])
def test_nonexistent_heading_cannot_supply_a_tariff_shift(partner, code, phantom):
    assert phantom not in TABLES["AU_rules"]
    assert not any(hs.startswith(phantom) for hs in TABLES["IN"])
    try:
        declared = sample(material(phantom, 500), partner=partner, code=code)
    except ValidationError:
        return
    verdict = evaluate_shipment(declared)
    assert verdict.status.startswith("HOLD_")
    assert not verdict.economics["available"]
    assert not verdict.swap_plans


def au_screen(*lines, customs=850, fob=1000, **kwargs):
    data = sample(*lines, code="33049900", partner="AU", fob=fob, **kwargs).model_dump()
    return evaluate_shipment(ShipmentInput.model_validate({**data, "customs_value_aed": customs}))


@pytest.mark.parametrize("cost", [510, 510.01, 560])
def test_australian_build_down_under_the_import_customs_value(cost):
    # CTH fails. The treaty's headline FOB ratio of (1000-560)/1000
    # passes, while s153ZSE(5)(b) / reg 6 require (850-560)/850.
    v = au_screen(material("330499", cost))
    pct = (D(850) - D(str(cost))) * 100 / 850
    assert (v.status == "QUALIFIES") is (pct >= 40)
    if pct < 40:
        assert not v.swap_plans


@pytest.mark.parametrize("first", [85, 85.01, 90])
def test_australian_change_of_heading_tolerance_uses_import_customs_value(first):
    # The other input changes heading but causes both QVC methods to fail.
    # Customs Act s153ZSE(4)(d)(i) permits at most 10% of 850.
    v = au_screen(material("330499", first), material("291100", 540))
    assert (v.status == "QUALIFIES") is (D(str(first)) <= 85)


def test_australian_direct_value_uses_customs_value_and_separate_exworks_costs():
    # ABF guidance pp. 32–33 and the treaty definition of 'Other Costs'.
    # A higher customs value makes (300+100)/1100 insufficient even though
    # the same numerator would equal 40% against the declared 1000 FOB.
    v = au_screen(material("330499", 700), customs=1100, direct_labor_aed=300,
                  au_profit_aed=0, au_other_export_costs_aed=100)
    assert v.status != "QUALIFIES"
    # Independent physical tariff shift remains usable on both bases.
    physical = au_screen(material("291100", 700))
    assert physical.status == "QUALIFIES"


@pytest.mark.parametrize("partner,code,before,start", [
    ("IN", "76101000", "2022-04-30", "2022-05-01"),
    ("AU", "72081000", "2025-09-30", "2025-10-01"),
])
def test_entry_into_force_is_a_hard_pricing_boundary(partner, code, before, start):
    earlier = lookup_tariff_8digit("UAE-" + partner, code, date.fromisoformat(before))
    first = lookup_tariff_8digit("UAE-" + partner, code, date.fromisoformat(start))
    assert not earlier.priced and earlier.year == 0
    assert first.priced and first.year == 1
    v = evaluate_shipment(sample(material("291100", 300), partner=partner, code=code, when=before))
    assert v.status == "HOLD_TREATY_NOT_IN_FORCE"
    assert v.economics["buyer_gross_aed"] is None


@pytest.mark.parametrize("day,year,pct", [
    ("2022-05-01", 1, 8), ("2023-03-31", 1, 8), ("2023-04-01", 2, 6),
    ("2025-03-31", 3, 4), ("2025-04-01", 4, 2), ("2026-03-31", 4, 2),
    ("2026-04-01", 5, 0),
])
def test_india_aluminium_frame_fiscal_stage_and_origin_thresholds(day, year, pct):
    # Annex 2A p.247 serial 8974, Annex 3B p.8. 760429 changes subheading.
    t = lookup_tariff_8digit("UAE-IN", "76101000", date.fromisoformat(day))
    assert t.year == year and t.preferential_pct == pct
    _, rule = lookup_psr("UAE-IN", "76101000")
    assert (rule.ctc_level, rule.logic) == ("CTSH", "AND")
    assert (rule.rvc_fob_build_down_pct, rule.rvc_exw_or_buildup_pct) == (45, 40)
    for value in (D("550"), D("550.01")):
        v = evaluate_shipment(sample(material("760429", float(value)), code="76101000", when=day))
        assert v.ctc_passed
        assert (v.status == "QUALIFIES") is (100 * (1000 - value) >= 45 * 1000)
    ex = evaluate_shipment(sample(material("760429", 560), code="76101000", when=day, ex_works_value_aed=950))
    assert ex.status == "QUALIFIES" and ex.best_rvc_required_pct == 40
    assert D(str(ex.best_rvc_pct)).quantize(D("0.001")) == D("41.053")


@pytest.mark.parametrize("partner,code,failed,limit", [
    ("IN", "60062100", "6.999", 7), ("IN", "60062100", "7", 7),
    ("AU", "61091000", "10", 10), ("AU", "61091000", "10.001", 10),
])
def test_textile_weight_tolerance_lawfully_distinguishes_strict_and_inclusive_limits(
        partner, code, failed, limit):
    # The same-heading cost exceeds both countries' value tolerance, so
    # only the weight limb can rescue the change of classification.
    mass = D(failed)
    total = 100 if partner == "IN" else 123  # AU uses finished product weight.
    q = sample(material(code[:6], 175, weight_kg=float(mass)),
               material("520100", 200, weight_kg=float(total - mass)),
               code=code, partner=partner, material_weight_kg=total, declared_net_weight_kg=100)
    v = evaluate_shipment(q)
    expected = mass < limit if partner == "IN" else mass <= limit
    assert v.ctc_passed is expected
    assert v.de_minimis_applied is expected
    assert v.status == ("QUALIFIES" if expected else "DOES_NOT_QUALIFY")


def test_india_complete_component_weights_conflict_with_claimed_tolerance_denominator():
    # 6.999/10 is 69.99%, whereas an unreconciled 100 kg total would
    # incorrectly place this below 7%. The value route fails at 17.5%.
    try:
        q = sample(material("600621", 175, weight_kg=6.999),
                   material("520100", 200, weight_kg=3.001),
                   code="60062100", material_weight_kg=100)
    except ValidationError:
        return
    v = evaluate_shipment(q)
    assert v.status != "QUALIFIES"
    assert not v.swap_plans
    from cepa.commerce_screen import assessment
    assert v.effective_ctc_passed is False
    assert assessment(v)["ctc_passed"] is False
    previous = v.model_copy(update={"effective_ctc_passed": None, "ctc_passed": True})
    assert assessment(previous)["ctc_passed"] is True
