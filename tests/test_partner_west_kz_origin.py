"""Kazakhstan production checks never select a customs term or another member."""
from collections import Counter
from copy import deepcopy
from datetime import date

import pytest

from cepa import eaeu, kazakhstan_origin, market_shipment, national, national_data
from cepa import origin_math, partner_projection, partner_screen
from cepa.engine import evaluate_shipment
from cepa.models import ShipmentInput


def read(code, day="2026-12-29"):
    return national.reading("UAE-EAEU", code, date.fromisoformat(day), value=112000)


def test_exact_set_is_limited_to_independently_structured_non_partial_production_rules():
    counts = Counter()
    items = eaeu._book()["items"]
    for code in national_data._codes("EAEU"):
        raw = items[code]
        if not raw["board"] or not raw["cet"] or not raw["signed"]:
            continue
        source = eaeu.detail(code, eaeu.LAST)
        if source["issue"] not in ("mixed", "margin"):
            continue
        current = read(code)
        later = read(code, "2027-01-11")
        partial = any(c["part"] for c in source["psr"]["candidates"])
        counts[source["issue"], partial] += 1
        for row in (current, later):
            assert not row["calculation_supported"] and not row["comparison_supported"]
            if source["issue"] == "margin" and row is later:
                # Printed future stage only, without a comparable domestic rate.
                example = row["comparison"]
                assert example["illustrative"] and example["preference_aed"] is not None
                assert example["base_aed"] is example["difference_aed"] is example["relief_aed"] is None
            else:
                assert row["comparison"] is None
            assert row["shipment_preference_pct"] is row["shipment_ordinary_pct"] is None
            assert row["shipment_scope"] == ("held" if partial else "origin_only"), code
            assert row["shipment_comparison_basis"] == "review" and not row["eligibility_determined"]
        # The underlying tariff reader continues to hold the comparison.
        assert current["state"] == "conditions" and not origin_math.terms(current)
        if partial:
            assert not partner_screen._terms(current) and not later.get("shipment_outlook")
            continue
        if source["issue"] == "margin":
            assert "2.5(3)" in current["shipment_notice"][0]
            assert later["state"] == "rate_only" and not later.get("shipment_outlook")
        else:
            assert later["state"] == "conditions" and later["eaeu"]["issue"] == "mixed"
            plan = later["shipment_outlook"]
            assert plan["edition"] == partner_projection.edition("EAEU") and plan["kz_mixed"]
            assert plan["date"] == current["as_of"] and plan["source_line"] == current["line_sha256"]
            assert plan["origin_terms"] == partner_screen._terms(current) == partner_screen._terms(later)
            assert plan["route"] == "origin" and plan["origin_assumed"] and plan["recheck_required"]
            assert not plan["statutory"] and plan["comparison_pct"] is plan["preference_pct"] is None
    assert counts == {("mixed", False): 367, ("mixed", True): 33, ("margin", False): 22}


@pytest.mark.parametrize("code", ["0405201000", "0403909100", "7610100000", "7106910009", "8481806310",
                                  "8544700000", "8544700001", "0101210000", "200110", "2001100001"])
def test_other_document_quota_trace_scope_archive_and_unknown_conditions_are_not_duty_questions(code):
    for day in ("2026-12-29", "2027-01-11"):
        row = read(code, day)
        assert not kazakhstan_origin.shipment_terms(row)
        assert row["shipment_scope"] == "held" and not row.get("shipment_outlook"), code


def test_new_mixed_scope_is_limited_to_the_control_and_unchanged_forward_window():
    for day in ("2026-10-05", "2026-10-31", "2028-01-01"):
        assert read("6102109000", day)["shipment_scope"] == "held"
    for day in ("2026-11-01", "2026-12-29", "2026-12-30", "2027-12-31"):
        row = read("6102109000", day)
        assert row["shipment_scope"] == "origin_only"
        assert bool(row.get("shipment_outlook")) == (day > "2026-12-29")
        assert row["page"] == 317 and row["eaeu"]["implementation"]["page"] == 464
        assert row["eaeu"]["psr"]["candidates"][0]["page"] == 481


@pytest.mark.parametrize("day", ["2026-12-29", "2027-01-11"])
def test_changed_evidence_member_pricing_and_new_conditions_never_supply_a_rule(day):
    r = read("6102109000", day)
    assert kazakhstan_origin.shipment_terms(r)
    for k, v in (("state", "comparison"), ("trace_required", True), ("quota", True), ("caution", True),
                 ("collisions", 2), ("exact", False), ("line_verified", False), ("rule_verified", False),
                 ("staging_verified", False), ("code", "0201409910"), ("display_code", "61021090"),
                 ("direction", "AE imports"), ("corridor", "UAE-KR"), ("version", "other"),
                 ("source_sha256", "a"*64), ("line_sha256", "b"*64), ("payload_sha256", "c"*64),
                 ("page", 300), ("source_url", None), ("comparison", {"amount": 0}),
                 ("general_pct", 0), ("preference_pct", 0), ("shipment_preference_pct", 0)):
        assert not kazakhstan_origin.shipment_terms({**r, k: v}), k
    for key, value in (("issue", "scope"), ("pair", {"normal": 0}), ("conditions", [1]),
                       ("pool", {"annual": 10}), ("structured", False), ("wood_wording", True),
                       ("trace_required", True), ("on", "2027-03-01")):
        changed = {**r, "eaeu": {**r["eaeu"], key: value}}
        assert not kazakhstan_origin.shipment_terms(changed), key
        if day > "2026-12-29":
            assert not partner_projection.forward(changed, None)
    wrong = deepcopy(r)
    wrong["eaeu"]["psr"]["candidates"][0]["part"] = True
    assert not kazakhstan_origin.shipment_terms(wrong)
    wrong = deepcopy(r)
    wrong["eaeu"]["implementation"]["selected"] = "0"
    assert not kazakhstan_origin.shipment_terms(wrong)
    if day > "2026-12-29":
        for key, value in (("comparison_pct", 0), ("edition", "other"), ("origin_terms", {}),
                           ("origin_hash", "x"), ("kz_mixed", False), ("statutory", True)):
            changed = {**r, "shipment_outlook": {**r["shipment_outlook"], key: value}}
            assert not kazakhstan_origin.shipment_terms(changed), key


def assess(member="KZ", *, code="6102109000", name="Knitted wool anoraks", item="510610",
           material="Carded wool yarn", amount=60000, day="2027-01-11"):
    source = market_shipment.example("UAE-EAEU").model_dump()
    source.update(product_hs_code=code, product_name=name, import_country=member,
                  expected_shipment_date=day, expected_import_date=day)
    source["bom_lines"][0].update(hs_code=item, description=material, cost_aed=amount)
    case = evaluate_shipment(ShipmentInput.model_validate(source))
    assert not case.economics["available"] and case.economics["comparison_basis"] == "review"
    assert case.duty_at_stake_per_shipment_aed is case.economics["comparison_aed"] is case.economics["preference_aed"] is None
    assert case.tariff_treatment == ("REVIEW" if member == "KZ" else "UNPRICED") and not case.swap_plans
    return case


def test_knitted_wool_garment_uses_cc_with_ten_percent_tolerance_but_no_priced_route():
    clean = assess()
    assert clean.status == "QUALIFIES" and clean.ctc_required == "CC" and not clean.de_minimis_applied
    assert clean.evidence["material_test"]["routes_met"] == ["EXW:shift"]
    assert "quantity" in clean.economics["reason"] and "2026-12-29" in clean.economics["reason"]
    # 10% of AED 88,000. A qualifying value-content alternative does not exist for this product.
    parts = dict(item="611790", material="Knitted garment parts")
    at_limit = assess(**parts, amount=8800)
    assert at_limit.status == "QUALIFIES" and at_limit.de_minimis_applied
    assert assess(**parts, amount=8800.01).status == "DOES_NOT_QUALIFY"


def test_same_heading_value_threshold_is_independent_of_a_preference_margin_question():
    args = dict(code="2602000000", name="Manganese concentrate", item="260200", material="Manganese ore",
                day="2026-12-29")
    # 40% EXW at the exact AED 52,800 non-originating ceiling.
    edge = assess(**args, amount=52800)
    assert edge.status == "QUALIFIES" and edge.evidence["material_test"]["routes_met"] == ["EXW:content"]
    assert "2.5(3)" in edge.economics["reason"] and "113" in edge.economics["reason"]
    assert assess(**args, amount=52800.01).status == "DOES_NOT_QUALIFY"


@pytest.mark.parametrize("member", ["AM", "BY", "KG", "RU", None])
def test_non_kazakhstan_or_unspecified_member_cannot_borrow_the_shipment_route(member):
    held = assess(member)
    assert held.status == "HOLD_EVIDENCE" and not held.evidence["exact_tariff_line"]
    trace = held.evidence.get("material_test", {})
    assert not any(trace.get(k) for k in ("routes_met", "measurements", "rule_key", "shift", "method", "exclusive_met"))
    assert all(item["shift"] == "unavailable" for item in trace.get("assignments", []))
    n = held.evidence["national"]
    assert n["shipment_scope"] == "held" and n["member_hold"]
    assert not {"eaeu", "shipment_outlook", "origin_terms"}.intersection(n)
