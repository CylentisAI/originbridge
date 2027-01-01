"""Dated shipment evidence, independent boundary amounts and material controls."""
from datetime import date
from decimal import Decimal
import json

import pytest

from cepa import origin_math, partner_materials, schedules
from cepa.models import BomLine, ShipmentInput
from cepa.partner_screen import screen
from cepa.partner_west import POLICIES

# Code, effective date, normal and conditional rate, VNM limit, CTH relief.
# All material examples use EXW 100 and a different four-digit heading.
SOURCE = {
    "JO": ("3923309000", "2025-05-15", None, None, 65, 15),
    "KH": ("33049920", "2024-01-31", 35, 0, 65, 15),
    "AZ": ("7610100000", "2026-04-15", 15, 0, 65, 20),
    "GE": ("39233090100", "2024-06-27", 12, 0, 65, 20),
    "IL": ("2008199100/0", "2023-04-01", 21, 18.9, 60, 15),
    "EAEU": ("4819300001", "2026-10-06", 10, 8.3, 60, 10),
}


def _read(iso, name="example"):
    x = POLICIES[iso][name]
    return screen("UAE-" + iso, x["hs"], date.fromisoformat(x["on"]))


def _calculate(iso, *rows, production=True):
    entry = POLICIES[iso]["example"]
    record = ShipmentInput(
        exporter_name="Fictional UAE exercise", product_name=entry["product"],
        product_hs_code=entry["hs"], destination_corridor="UAE-" + iso,
        confirmed_final_manufacture_uae=production, manufacturing_operation="substantial_manufacturing",
        assessment_date=entry["on"], fob_value_aed=110, ex_works_value_aed=100,
        customs_value_aed=120, bom_lines=list(rows),
    )
    return partner_materials.calculate(record, record.bom_lines, set(), _read(iso))


def _material(iso, amount=45, **fields):
    x = POLICIES[iso]["example"]
    args = dict(line_id="R1", description=x["material"], hs_code=x["material_hs"],
                origin_country="CN", origin_verified=False, cost_aed=amount)
    return BomLine(**{**args, **fields})


@pytest.mark.parametrize("iso", SOURCE)
def test_exact_filing_keys_dates_and_duty_evidence(iso):
    code, start, normal, preferential, *_ = SOURCE[iso]
    assert set(POLICIES) == set(SOURCE)
    pol = POLICIES[iso]
    assert pol == json.loads(json.dumps(pol, allow_nan=False))
    assert all(src["url"].startswith("https://") for src in pol["sources"])
    assert pol["example"]["hs"] == code
    assert pol["example"]["on"] == "2026-12-29"
    observed = _read(iso)
    r = observed.national
    assert r["entry"] == start and r["display_code"] == code
    assert r["origin_test_supported"] and len(r["line_sha256"]) == 64
    assert observed.treaty.allowed_origin_countries == {"AE", "KZ" if iso == "EAEU" else iso}
    assert observed.terms["shift"] == "CTH"
    assert observed.terms["control"] == r["version"]
    assert observed.terms["sources"] and all(src["url"] for src in observed.terms["sources"])
    line = schedules.lookup_tariff("UAE-" + iso, code, date(2026, 12, 29))
    assert line.hs8 == code
    if iso == "JO":
        assert r["shipment_scope"] == "origin_only" and not r["calculation_supported"]
        assert line.mfn_bcd_pct is None and line.preferential_pct is None
    else:
        assert r["shipment_scope"] == "full" and r["shipment_comparison_basis"] == "dated"
        assert r["calculation_supported"] and line.import_note["general_verified"]
        assert (line.mfn_bcd_pct, line.preferential_pct) == (normal, preferential)
        assert (Decimal(str(normal)) - Decimal(str(preferential))) * Decimal(1000) == {
            "KH": 35000, "AZ": 15000, "GE": 12000, "IL": 2100, "EAEU": 1700
        }[iso]
    material = _material(iso)
    assert schedules.known_component(material.hs_code) and material.hs_code[:4] != code[:4]
    result = _calculate(iso, material)
    assert result["psr_passed"] and result["ctc_passed"] and result["nom_aed"] == 45
    assert not result["partner"]["review"]


@pytest.mark.parametrize("iso", SOURCE)
def test_exact_duty_restrictions_and_ambiguous_codes_are_not_priced(iso):
    r = _read(iso, "hold")
    expected = {"JO": "collision", "KH": "period_review", "AZ": "excluded", "GE": "conditions",
                "IL": "quota", "EAEU": "quota"}
    assert r.national["state"] == expected[iso] and r.national["shipment_scope"] == "held"
    assert not r.national["calculation_supported"] and r.terms is None
    assert r.line is None or r.line.mfn_bcd_pct is None
    with pytest.raises(ValueError):
        origin_math.evaluate(r.national, {"basis": "EXW", "price_aed": "100", "vnm_aed": "20"})
    short = screen("UAE-" + iso, SOURCE[iso][0][:6], date(2026, 12, 29))
    assert short.national["shipment_scope"] == "held" and not short.national["calculation_supported"]


@pytest.mark.parametrize("iso", SOURCE)
def test_tolerance_and_value_test_are_separate_and_exact_to_the_cent(iso):
    observed = _read(iso)
    *_, maximum, tolerated = SOURCE[iso]
    inputs = dict(basis="EXW", price_aed="100", vnm_aed=str(maximum),
                  failed_shift_aed=str(tolerated))
    key = "ceiling" if iso == "JO" else "content"
    for over_value in (False, True):
        for over_shift in (False, True):
            data = {**inputs, "vnm_aed": str(maximum) + (".01" if over_value else ""),
                    "failed_shift_aed": str(tolerated) + (".01" if over_shift else "")}
            result = origin_math.evaluate(observed.national, data)
            assert result["tolerance"]["within"] is not over_shift
            assert result[key]["within"] is not over_value
            assert not result["shipment_changed"] and not result["eligibility_determined"]


@pytest.mark.parametrize("iso", SOURCE)
def test_partner_material_needs_documentation_before_it_can_accumulate(iso):
    party = "KZ" if iso == "EAEU" else iso
    good = _material(iso, origin_country=party, origin_verified=True, declaration_expiry_date="2026-12-29")
    valid = _calculate(iso, good)
    assert valid["bilateral_aed"] == valid["orig_aed"] == 45
    for changed in ({"origin_verified": False}, {"declaration_expiry_date": "2026-12-28"},
                    {"origin_country": "RU" if iso == "EAEU" else "DE"}):
        result = _calculate(iso, good.model_copy(update=changed))
        assert result["bilateral_aed"] == result["orig_aed"] == 0
        assert result["nom_aed"] == 45


@pytest.mark.parametrize("iso", SOURCE)
def test_origin_of_packing_and_indirect_inputs_is_not_copied_between_agreements(iso):
    material = _material(iso)
    auxiliary = _material(iso, 8, line_id="AUX", description="Tooling", hs_code="820730", is_indirect_material=True)
    retail = _material(iso, 7, line_id="BOX", description="Carton", hs_code="481920", packaging_role="retail")
    transit = _material(iso, 4, line_id="SHIP", description="Shipping crate", hs_code="441510", packaging_role="transport")
    result = _calculate(iso, material, auxiliary)
    if iso in ("KH", "GE", "AZ"):
        assert result["orig_aed"] == 8 and not result["indirect_excluded_aed"]
    else:
        assert result["indirect_excluded_aed"] == 8 and not result["orig_aed"]
    result = _calculate(iso, material, retail)
    if iso == "JO":
        assert result["partner"]["review"] and not result["psr_passed"]
    else:
        assert result["nom_aed"] == 52
        expected = "changes" if iso in ("IL", "AZ", "GE") else "disregarded"
        assert result["partner"]["assignments"][-1]["shift"] == expected
    result = _calculate(iso, material, transit)
    if iso in ("JO", "IL"):
        assert result["partner"]["review"] and not result["psr_passed"]
    else:
        assert result["indirect_excluded_aed"] == 4 and result["nom_aed"] == 45


def test_exclusive_production_has_primary_locators_and_distinct_retail_scope():
    for iso, (citation, page) in {
        "JO": ("7.1(1)(c)", 38), "KH": ("3.2(c)", 19), "AZ": ("3.2(c)", 17),
        "GE": ("3.2(c)", 19), "IL": ("3.2(b)", 665), "EAEU": ("3.3(c)", 457),
    }.items():
        policy = POLICIES[iso]
        assert citation in policy["exclusive"]
        assert any(src["url"].endswith(f"#page={page}") for src in policy["sources"])
        assert bool(policy.get("retail_exclusive_exempt")) is (iso == "KH")
        assert bool(policy.get("retail_shift_annex_only")) is (iso in ("GE", "AZ"))


@pytest.mark.parametrize("iso", SOURCE)
def test_exclusive_route_needs_verified_actual_input_and_correct_scope_for_retail(iso):
    material = _material(iso, origin_verified=True, origin_country="AE")
    pack = _material(iso, 7, line_id="BOX", description="Retail carton", hs_code="481920", packaging_role="retail")
    known = _calculate(iso, material)
    assert known["partner"]["exclusive_met"]
    assert not _calculate(iso, material, production=False)["partner"]["exclusive_met"]
    unknown = _calculate(iso, material.model_copy(update={"origin_verified": False}))
    assert not unknown["partner"]["exclusive_met"]
    packed = _calculate(iso, material, pack)
    assert packed["partner"]["exclusive_met"] is (iso == "KH")
    assert packed["nom_aed"] == 7
    assert not _calculate(iso, pack)["partner"]["exclusive_met"]


@pytest.mark.parametrize("iso,hs,branch", [("GE", "09021000000", "georgia"), ("AZ", "8415101000", "azerbaijan")])
def test_retail_shift_exception_is_tied_to_an_express_annex_rule(iso, hs, branch):
    day = date(2026, 12, 29)
    explicit = screen("UAE-" + iso, hs, day)
    assert explicit.national[branch]["psr"]["specific"]
    assert not _read(iso).national[branch]["psr"]["specific"]
    assert explicit.terms
    pack = _material(iso, 7, line_id="BOX", description="Retail carton", hs_code="481920", packaging_role="retail")
    totals = partner_materials._compile([pack], set(), explicit, explicit.terms, day)
    assert totals.non_originating == 7 and totals.assignments[0]["shift"] == "disregarded"


def test_fob_bases_have_distinct_shift_limits():
    inputs = dict(basis="FOB", price_aed="110", vnm_aed="66", failed_shift_aed="11")
    kh = _read("KH").national
    az = _read("AZ").national
    assert origin_math.evaluate(kh, inputs)["tolerance"]["within"]
    assert not origin_math.evaluate(kh, {**inputs, "failed_shift_aed": "11.01"})["tolerance"]["within"]
    with pytest.raises(ValueError, match="separate ex-works"):
        origin_math.evaluate(az, inputs)
    assert origin_math.evaluate(az, {**inputs, "exw_aed": "100",
                                    "failed_shift_aed": "20"})["tolerance"]["within"]
    assert not origin_math.evaluate(az, {**inputs, "exw_aed": "100",
                                        "failed_shift_aed": "20.01"})["tolerance"]["within"]
