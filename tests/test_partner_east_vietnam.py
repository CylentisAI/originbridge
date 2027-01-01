"""VN declarations use independent annual and ordinary cells, with no grant of origin."""
from collections import Counter
from copy import deepcopy
from datetime import date
from decimal import Decimal

import pytest

from cepa import national, national_data, origin_math, partner_screen, vietnam, vietnam_shipment as evidence
from cepa.engine import evaluate_shipment
from test_partner_east import _case


def read(code="39235000", day="2026-12-29"):
    return national.reading("UAE-VN", code, date.fromisoformat(day))


def assess(code, hs6, cost, *, day="2026-12-29"):
    return evaluate_shipment(_case(
        "VN", [{"hs_code": hs6, "description": "Fictional test material", "cost_aed": cost}],
        product_hs_code=code, product_name="Fictional final article",
        customs_value_aed=100000, expected_import_date=day))


def test_independent_receipt_reconciles_every_ordinal_and_explicit_exception():
    pin = national_data.shipment_pins("VN")
    assert pin == {evidence.FILE: "bc1e4387d9a631e3cc8328010f99ebbeb6830b98416f4e50c0bf9482bdbc0e00"}
    book = national_data.checked(evidence.FILE, pin[evidence.FILE])
    assert book["parents"] == national_data.vietnam_pins() and evidence.FILE not in book["parents"]
    assert evidence.coverage() == {
        "hs8": 11414, "decree_cells": 22828, "treaty_cells": 125554, "statutory_entries": 12193,
        "decree_asterisk": 328, "quota": 31, "chapter98_lines": 523, "chapter98_headings": 6,
        "chapter98_448": 83, "rules": {"fta3a": 90, "gaz24": 90, "gaz49": 90},
    }
    assert len(national_data.CHECKS["VN"]) == 24
    assert tuple(book["rows"]) == national_data._codes("VN")
    src = vietnam._resources()[2]
    assert set(book["chapter98_headings"]) == {str(n) for n in range(7224, 7230)}
    assert sum(map(len, book["chapter98_448"].values())) == 89
    assert sum(len(x[4]) for x in book["rows"].values()) == 12193
    for code, (page, appendix, stage, pair, series, mode, rules) in book["rows"].items():
        gp, tp, _, category, annual, _, _ = vietnam._index()[code]
        assert (page, appendix, stage) == (gp, tp, category)
        assert pair == (["*", "*"] if stage in ("X", "CKD") else annual[:2])
        assert series == [[d, source, p, term.replace(" ", "")] for d, source, p, term in src["lines"][code]]
        origin = vietnam._origin()["index"][code]
        assert (mode, rules) == (origin["mode"], origin["rule_ids"])


def test_coverage_counts_keep_equal_pairs_but_never_negative_or_held_pricing():
    statuses = Counter()
    positive = equal = 0
    for code in national_data._codes("VN"):
        r = read(code)
        statuses[r["shipment_scope"]] += 1
        price = r["vietnam_shipment"]
        normal, reduced = r["shipment_ordinary_pct"], r["shipment_preference_pct"]
        if price["supported"]:
            assert r["origin_test_supported"] and r["calculation_supported"]
            assert Decimal(str(normal)) >= Decimal(str(reduced))
            positive += normal > reduced
            equal += normal == reduced
        else:
            assert normal is reduced is price["pair"] is None
    assert statuses == {"full": 8953, "origin_only": 1116, "held": 1345}
    assert (positive, equal) == (5586, 3367)


@pytest.mark.parametrize("day,scope,term", [
    ("2026-02-02", "held", None), ("2026-05-04", "held", None),
    ("2026-05-05", "full", 7.5), ("2026-12-29", "full", 7.5),
    ("2026-12-30", "forecast", 7.5), ("2026-12-31", "forecast", 7.5),
    ("2027-01-01", "forecast", 5), ("2027-12-31", "forecast", 5),
    ("2028-01-01", "held", None),
])
def test_signed_decree_and_general_observation_have_different_cutoffs(day, scope, term):
    r = read(day=day)
    assert r["shipment_scope"] == scope and r["shipment_preference_pct"] == term
    proof = r["vietnam_shipment"]
    assert proof["ordinary_through"] == "2026-12-29"
    assert proof["preference_pct"] == term
    assert [s["page"] for s in proof["sources"][:2]] == [194, 217]
    assert all(s["url"].endswith(f'#page={s["page"]}') and len(s["sha256"]) == 64 for s in proof["sources"])
    assert not any(r[key] for key in ("line_verified", "staging_verified", "rule_verified"))
    if scope == "forecast":
        assert proof["pair"] is None and proof["status"] == "forward"
        assert r["shipment_outlook"]["route"] == "annual"
        assert r["shipment_outlook"]["recheck_required"] and not r["shipment_outlook"]["statutory"]
    if scope == "full":
        assert proof["pair"] == {"normal": 10, "preference": term}
        assert proof["status"] == "dated" and r["state"] == "unchecked"


@pytest.mark.parametrize("day,route,expected", [
    ("2026-12-29", "dated", 2500), ("2027-01-11", "forecast", 5000),
])
def test_plastic_closures_use_ordinary_and_annual_sources_in_engine(day, route, expected):
    v = assess("39235000", "392330", 65000, day=day)
    assert v.status == "QUALIFIES" and v.duty_at_stake_per_shipment_aed == expected
    assert v.economics["comparison_basis"] == route and not v.effective_ctc_passed
    assert v.evidence["national"]["vietnam_shipment"]["edition_sha256"] == evidence.SHA256
    assert assess("39235000", "392330", 65000.01, day=day).status == "DOES_NOT_QUALIFY"


def test_updated_general_duty_does_not_use_zero_treaty_base():
    row = read("72091810")
    assert row["vietnam"]["base"] == "0"
    assert [s["term"] for s in row["vietnam"]["general"]["series"]] == ["0", "0", "7"]
    assert any("199/2025" in s["title"] and s["page"] == 6 for s in row["vietnam_shipment"]["sources"])
    assert row["vietnam_shipment"]["pair"] == {"normal": 7, "preference": 0}
    assert assess("72091810", "720918", 65000).duty_at_stake_per_shipment_aed == 7000


@pytest.mark.parametrize("code,reason", [
    ("33049990", "chapter98"), ("84818083", "chapter98"), ("84818093", "chapter98"),
    ("72241000", "chapter98_heading"), ("22072011", "lower_general"), ("85434000", "permission"),
    ("27071000", "temporary"), ("27101920", "feedstock"), ("87021060", "used"),
    ("87021010", "no_preference"), ("04072100", "no_preference"),
    ("08011100", "product_rule"), ("08021100", "product_rule"), ("04061010", "product_rule"),
    ("71070000", "product_rule"), ("71081210", "product_rule"),
])
def test_special_or_unresolved_terms_supply_no_price_or_carry(code, reason):
    for day in ("2026-12-29", "2027-01-11", "2027-12-31"):
        row = read(code, day)
        proof = row["vietnam_shipment"]
        assert proof["reason"] == reason
        assert proof["pair"] is None and proof["preference_pct"] is None
        assert not row.get("shipment_outlook") and not row["calculation_supported"]
        assert row["shipment_ordinary_pct"] is row["shipment_preference_pct"] is None
        if reason in ("no_preference", "product_rule"):
            assert row["shipment_scope"] == "held"


@pytest.mark.parametrize("code,page", [("40114000", 39), ("85122091", 40), ("87141050", 41), ("87141090", 42)])
def test_new_special_scope_is_effective_in_february_not_at_publication(code, page):
    assert read(code, "2027-01-31")["shipment_scope"] == "forecast"
    r = read(code, "2027-02-01")
    proof = r["vietnam_shipment"]
    assert r["shipment_scope"] == "origin_only" and proof["reason"] == "chapter98_448"
    assert any(src["page"] == page and "448/2026" in src["title"] for src in proof["sources"])
    assert any("448" in en and "448" in ar for en, ar in r["guidance"])
    assert not read(code, "2027-12-31")["calculation_supported"]


@pytest.mark.parametrize("code,component,level,threshold", [
    ("09011190", "090121", "CC", 35), ("09021010", "090220", "CC", 35),
    ("25151100", "251512", "CTH", 35), ("71021000", "710231", "CTH", 30),
])
def test_only_sufficient_common_conditions_across_both_product_descriptions(code, component, level, threshold):
    r = read(code)
    rule = partner_screen._terms(r)
    assert origin_math.terms(r) is None  # The general materials form retains its description check.
    assert rule["shift"] == level and rule["basis"] == {"EXW": threshold}
    assert "manual_route" in rule
    threshold_cost = (100 - threshold) * 1000
    v = assess(code, component, threshold_cost)
    assert v.status == "QUALIFIES" and not v.effective_ctc_passed
    assert v.evidence["material_test"]["routes_met"] == ["EXW:content"]
    # A subheading change would pass the ex entry but cannot decide its applicability.
    held = assess(code, component, threshold_cost + 0.01)
    assert held.status == "HOLD_EVIDENCE" and held.duty_at_stake_per_shipment_aed is None
    assert "ex entry" in held.evidence["material_test"]["omitted_routes"][0]


def test_different_annex_conditions_not_replaced_with_a_default():
    assert assess("71131990", "711319", 70000).status == "QUALIFIES"
    assert assess("71131990", "711319", 70000.01).status == "DOES_NOT_QUALIFY"
    shift = assess("81011000", "810194", 79000)
    assert shift.status == "QUALIFIES" and shift.effective_ctc_passed
    assert shift.duty_at_stake_per_shipment_aed == 0
    plants = assess("11010011", "110100", 65000.01)
    assert plants.status == "HOLD_EVIDENCE"
    assert "note 10" in plants.evidence["material_test"]["omitted_routes"][0]


def test_wrong_country_suffix_edition_code_or_terms_rejected_even_with_matching_prices():
    for key, value in (("country", "KR"), ("corridor", "UAE-MY"), ("code", "09011120"),
                       ("exact", False), ("line_sha256", "0"*64), ("as_of", "2027-01-11")):
        copy = {**read("09011190"), key: value}
        evidence.attach(copy)
        assert "vietnam_shipment" not in copy and evidence.common_terms(copy) is None
    for key in ("origin", "term", "path", "general", "edition_sha256"):
        copy = deepcopy(read("09011190"))
        copy["vietnam"][key] = None
        evidence.attach(copy)
        assert "vietnam_shipment" not in copy and evidence.common_terms(copy) is None
    for code in ("090111", "09011110", "090111901"):
        assert "vietnam_shipment" not in read(code)
