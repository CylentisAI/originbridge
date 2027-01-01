"""MRA integrated tariff note 3 and the separate Mauritius materials question."""

from collections import Counter
from datetime import date

import pytest

from cepa import mauritius as mu, mauritius_origin, national, origin_math
from cepa.engine import evaluate_shipment
from cepa.models import ShipmentInput


CHECKED = "2026-12-29"


def reading(code, when=CHECKED):
    return national.reading("UAE-MU", code, date.fromisoformat(when), value=100000)


def evaluate(code, material, cost, when=CHECKED, **other):
    facts = dict(exporter_name="Fictional manufacturer", destination_corridor="UAE-MU",
                 product_name=mu.label(code), product_hs_code=code,
                 assessment_date=CHECKED, expected_shipment_date=CHECKED, expected_import_date=when,
                 confirmed_final_manufacture_uae=True, manufacturing_operation="substantial_manufacturing",
                 ex_works_value_aed=100000, fob_value_aed=100000, customs_value_aed=112000,
                 bom_lines=[dict(line_id="M01", description="Test input", hs_code=material,
                                 origin_country="CN", cost_aed=cost)])
    return evaluate_shipment(ShipmentInput(**{**facts, **other}))


@pytest.mark.parametrize("code,general,annex,kind", [
    ("18069091", 102, 43, "either"), ("18069099", 102, 43, "either"),
    ("84818000", 655, 265, "parts"), ("09021000", 66, 30, "combined"),
    ("71061000", 527, 210, "metal"), ("71023900", 525, 209, "stones"),
    ("71039100", 526, 210, "worked"),
])
def test_checked_general_and_uae_cells_are_zero_and_only_origin_is_active(code, general, annex, kind):
    row = reading(code)
    evidence = row["mauritius"]
    assert row["state"] == "normal_only" and row["shipment_scope"] == "origin_only"
    assert evidence["controls"] == ["equal"] and evidence["psr"]["kind"] == kind
    assert row["calculation_supported"] is False and row["comparison"] is None
    assert not evidence["pair"] and row["shipment_ordinary_pct"] is row["shipment_preference_pct"] is None
    assert evidence["treaty"]["source"]["page"] == annex and evidence["treaty"]["cell"] == "0"
    for key in ("general", "uae"):
        source = evidence["statutory"][key]
        assert (source["raw"], source["pct"], source["source"]["page"]) == ("0", 0, general)
        assert source["source"]["sha256"] == "c631ca50bfe4d5e8117983c35822af2dca858aa19285f5ce7d25de23141b035a"
    assert evidence["origin_trial"] and origin_math.terms(row)
    assert "zero" in row["next"][0] and "صفر" in row["next"][1]


def test_all_covered_families_preserve_holds_and_no_general_comparison():
    counts = Counter()
    for code in mu._book()["editions"]["2026-10-01"]:
        item = mu.detail(code, date.fromisoformat(CHECKED))
        if item.get("issue") != "equal":
            assert not mauritius_origin.equal_supported(item)
            continue
        selector = item["psr"]
        counts[selector["kind"] if item["origin_trial"] else "held"] += 1
        assert item["pair"] is None and not item["eligibility_determined"]
    assert counts == {
        "either": 3366, "shift": 52, "parts": 1038, "combined": 77, "metal": 15,
        "stones": 11, "worked": 2, "held": 1566,
    }


@pytest.mark.parametrize("when", [CHECKED, "2026-12-31", "2027-01-11", "2027-04-01"])
def test_no_earlier_zero_copied_as_a_later_rate_or_as_a_saving(when):
    r = reading("18069099", when)
    assert r["shipment_scope"] == "origin_only"
    assert (r["state"] == "normal_only") is (when <= "2026-12-31")
    assert r["shipment_ordinary_pct"] is r["shipment_preference_pct"] is None
    assert r["mauritius"]["date_in_scope"] is (when <= "2026-12-31")
    v = evaluate("18069099", "180500", 70000, when)
    assert v.status == "QUALIFIES" and v.effective_ctc_passed
    assert not v.economics["available"] and v.duty_at_stake_per_shipment_aed is None
    failed = evaluate("18069099", "180690", 65000.01, when)
    assert failed.status == "DOES_NOT_QUALIFY" and failed.duty_at_stake_per_shipment_aed is None


def test_unresolved_stone_scope_has_only_a_common_value_route_and_specific_operation_stays_manual():
    r = reading("71023900")
    menu = origin_math.terms(r)
    assert menu["shift"] is None and menu["basis"] == {"EXW": 30}
    assert evaluate("71023900", "710231", 70000).status == "QUALIFIES"
    assert evaluate("71023900", "710231", 70000.01).status == "HOLD_EVIDENCE"
    assert evaluate("71061000", "710691", 70000).status == "HOLD_EVIDENCE"
    assert evaluate("71061000", "711299", 70000).status == "QUALIFIES"


def test_combined_and_parts_routes_without_a_duty_claim():
    assert evaluate("09021000", "090220", 75000).status == "QUALIFIES"
    assert evaluate("09021000", "090220", 75000.01).status == "DOES_NOT_QUALIFY"
    assert evaluate("84818000", "848190", 75000).status == "HOLD_EVIDENCE"
    assert evaluate("84818000", "848190", 75000, parts_heading="same_heading").status == "QUALIFIES"
    assert evaluate("84818000", "848190", 75000.01, parts_heading="same_heading").status == "DOES_NOT_QUALIFY"


@pytest.mark.parametrize("code", ["01012100", "28011000", "71070000", "39232912", "39232919", "33049990"])
def test_wholly_obtained_scope_process_qualifiers_environment_and_revised_products_do_not_leak(code):
    r = reading(code)
    assert not mauritius_origin.equal_supported(r["mauritius"])
    assert r["shipment_scope"] == "held" and not mauritius_origin.shipment_terms(r)


def test_only_exact_legal_edition_and_dated_equal_values():
    for key, value in [("on", "2027-01-11"), ("code", "18069091"), ("edition_sha256", "0" * 64),
                       ("stage_known", False), ("structured", False), ("trace_required", True)]:
        d = reading("18069099")["mauritius"]
        assert not mauritius_origin.equal_supported({**d, key: value})
    for key in ("general", "uae"):
        d = reading("18069099")["mauritius"]
        d["statutory"][key]["pct"] = 1
        assert not mauritius_origin.equal_supported(d)


def test_chemical_scope_and_cap_are_independent_of_exw_content():
    # A change caused by separation can be disqualifying under Appendix I rule 7.
    # Dated arithmetic and a live production conclusion are separate questions.
    assert reading("28011000", "2027-01-11")["shipment_scope"] == "held"
    numeric = national.material_trial("UAE-MU", "34060000", CHECKED,
        {"basis":"EXW", "price_aed":"100000", "vnm_aed":"40000", "same_heading_aed":"40000",
         "failed_shift_aed":"40000"})
    assert numeric["content"]["within"] and not numeric["same_heading"]["within"]
    assert not numeric["eligibility_determined"]
    v = evaluate("34060000", "340600", 40000)
    assert v.status == "HOLD_EVIDENCE" and v.duty_at_stake_per_shipment_aed is None
