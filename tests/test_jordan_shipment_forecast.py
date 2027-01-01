"""Carry the same printed origin test, never a Jordanian price or a fabricated suffix."""
from collections import Counter
from copy import deepcopy
from datetime import date

import pytest

from cepa import jordan_gazette, jordan_shipment, market_shipment, national, national_data
from cepa import partner_projection, partner_screen
from cepa.engine import evaluate_shipment
from cepa.models import ShipmentInput


def reading(code, on="2027-01-11"):
    return national.reading("UAE-JO", code, date.fromisoformat(on), value=112000)


def test_gazette_and_declaration_sets_match_the_control_without_projecting_duty():
    for keys, expected in ((set(national_data._codes("JO")), (6195, 800)), (jordan_shipment.codes(), (188, 57))):
        outcomes = Counter()
        for code in sorted(keys):
            prior = reading(code, "2026-12-29")
            outcomes[prior["shipment_scope"]] += 1
            assert not prior.get("shipment_outlook") and not prior["calculation_supported"]
            later = reading(code)
            assert later["shipment_scope"] == prior["shipment_scope"], code
            assert not later["calculation_supported"] and later["comparison"] is None
            assert later["shipment_ordinary_pct"] is later["shipment_preference_pct"] is None
            if later["shipment_scope"] == "origin_only":
                report = later["shipment_outlook"]
                assert report["source_line"] == prior["line_sha256"] == later["line_sha256"]
                assert report["origin_terms"] == partner_screen._terms(prior)
                assert report["recheck_required"] and report["origin_assumed"] and not report["statutory"]
                assert report["comparison_pct"] is report["preference_pct"] is None
                assert report["route"] == "origin" and report["date"] == "2026-12-29"
            else:
                assert not later.get("shipment_outlook")
        assert outcomes == {"origin_only": expected[0], "held": expected[1]}


def test_jordan_edition_pins_the_rule_separately_from_other_corridors():
    for iso in ("JO", "KH"):
        n = national.reading("UAE-" + iso, "3923219000" if iso == "JO" else "33049920", date(2026, 12, 30))
        assert n["shipment_policy"] == partner_screen.policy_digest(iso)
        if iso == "JO":
            assert n["shipment_outlook"]["edition"] == partner_projection.edition(iso)
            assert partner_projection.edition(iso).startswith(partner_projection.VERSION + ".JO.")
        else:
            assert partner_projection.edition(iso) == partner_projection.VERSION


@pytest.mark.parametrize("day", ["2026-12-30", "2027-01-11", "2027-12-31"])
def test_forward_origin_is_not_a_tariff_verification_or_a_customs_crosswalk(day):
    item = reading("3923219000", day)
    assert item["state"] == "unchecked" and item["origin_test_supported"]
    assert not item["line_verified"] and not item["rule_verified"] and not item["staging_verified"]
    gazette = item["jo_gazette"]
    assert gazette["claim"]["timing"] == "future_review"
    line, = gazette["lines"]
    assert line["page"] == 186 and line["source"]["sha256"] == jordan_gazette.GAZETTE["sha256"]
    assert line["uae_page"] == item["page"] == 66
    assert item["source_sha256"] == jordan_gazette.UAE["sha256"]
    assert "2026-12-29" in item["shipment_notice"][1] and "GAFTA" in item["shipment_reason"]
    assert item["shipment_outlook"]["origin_terms"]["shift"] == "CTH"
    assert item["shipment_outlook"]["origin_terms"]["cap"] == {"pct": 65, "materials": "non_originating"}
    # Three observed declaration items exist. None is the printed line plus a zero.
    assert reading("39232190000", day)["shipment_scope"] == "held"
    for code in ("39232190100", "39232190200", "39232190900"):
        row = reading(code, day)
        assert row["shipment_scope"] == "origin_only" and not row["exact"]
        observed = row["jo_shipment"]
        assert observed["agreement"] == [] and observed["rule"] == gazette["rule"]
        assert observed["pair"] is observed["selected_code"] is None
        assert not observed["crosswalk"] and not observed["origin_only"] and not observed["apply_rate"]
        assert row["shipment_outlook"]["source_line"] != item["line_sha256"]


@pytest.mark.parametrize("code", ["3923219000", "0901210000", "39232190900"])
def test_dated_assumptions_cannot_substitute_a_new_rule_line_authority_or_price(code):
    original = reading(code)
    assert partner_projection.forward(original, None) == original["shipment_outlook"]
    for k, v in (("direction", "AE imports"), ("code", "3304990000"), ("source_sha256", "1" * 64),
                 ("line_sha256", "2" * 64), ("source_url", None), ("preference_pct", 0),
                 ("exact", not original["exact"]), ("state", "conditions"), ("trace_required", True),
                 ("caution", True), ("quota", True), ("collisions", [code]), ("version", "changed")):
        assert partner_projection.forward({**original, k: v}, None) is None, k
    field = "jo_gazette" if len(code) == 10 else "jo_shipment"
    for k, v in (("rule", {}), ("claim", {"timing": "observed"}), ("pair", {"normal": 5, "preferred": 0}),
                 ("apply_rate", True), ("crosswalk", True), ("selected_code", "39232190000")):
        changed = deepcopy(original)
        changed[field][k] = v
        assert partner_projection.forward(changed, None) is None, k
    changed = deepcopy(original)
    if len(code) == 10:
        changed[field]["lines"][0]["source"]["page"] += 1
    else:
        changed[field]["declaration"]["display_duty"] = "0"
    assert partner_projection.forward(changed, None) is None
    for day in ("2025-05-14", "2025-07-12", "2028-01-01"):
        result = reading(code, day)
        assert result["shipment_scope"] == "held" and "shipment_outlook" not in result


def test_duplicates_missing_product_proof_partial_rules_and_specific_duties_stay_held():
    for code in ("0303570000", "2102209000", "8441590000", "721310000", "03035700000", "0101210000",
                 "2203000000", "22030010000", "4819200000", "3705001000", "33049900000"):
        r = reading(code)
        assert r["shipment_scope"] == "held" and not r.get("shipment_outlook"), code


@pytest.mark.parametrize("code", ["3923219000", "39232190900"])
@pytest.mark.parametrize("input_hs,cost,result,route", [
    ("390120", 60000, "QUALIFIES", "EXW:shift"),
    ("392390", 57200, "QUALIFIES", "EXW:materials_ceiling"),
    ("392390", 57200.01, "DOES_NOT_QUALIFY", None),
])
def test_manufactured_bags_follow_the_original_ceiling_and_shift_without_a_saving(code, input_hs, cost, result, route):
    source = market_shipment.example("UAE-JO").model_dump()
    source.update(product_name="Polyethylene bags", product_hs_code=code, assessment_date="2026-12-30",
                  expected_shipment_date="2027-01-11", expected_import_date="2027-01-13")
    material = "Ethylene polymer in primary form" if input_hs == "390120" else "Other plastic packing components"
    source["bom_lines"][0].update(description=material, hs_code=input_hs, origin_country="CN",
                                  origin_verified=False, cost_aed=cost)
    v = evaluate_shipment(ShipmentInput.model_validate(source))
    assert source["ex_works_value_aed"] * .65 == 57200 and v.status == result
    assert v.evidence["material_test"]["routes_met"] == ([route] if route else [])
    assert not v.economics["available"] and v.economics["comparison_basis"] == "review"
    assert v.economics["preference_aed"] is v.economics["comparison_aed"] is v.duty_at_stake_per_shipment_aed is None
    assert v.tariff_treatment == "REVIEW" and not v.swap_plans
    assert "GAFTA" in v.economics["reason"] and "2026-12-29" in v.economics["reason"]
