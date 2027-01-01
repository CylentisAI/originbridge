"""Independent product, material and dated national controls for six inward schedules."""
from datetime import date
from decimal import Decimal

import pytest

from cepa import chile, national
from cepa.engine import evaluate_shipment
from cepa.models import ShipmentInput
from cepa.partner_atlantic import POLICIES
from cepa.schedules import lookup_tariff

DAY = date(2026, 12, 29)
# finished product, input, normal and preferential duty, shift allowance, must-hold item
EXPECTED = {
    "CL": ("76101000", "760421", 6, 0, 15, "33049960"),
    "CR": ("950510000010", "390120", 15, 0, 10, "7610100000"),
    "CD": ("48191000", "480411", 5, 4.5, 15, "71181000"),
    "RS": ("7610100000", "760421", 15, 9, 20, "8481801100"),
    "TR": ("848180400000", "740721", 2.2, 0, 10, "180690110000"),
    "UA": ("8418102010", "841430", 5, 3.3, 15, "8112411000"),
}


def supplied(iso, **changes):
    row = POLICIES[iso]["example"]
    shipment = dict(
        exporter_name="Fictional manufacturer", destination_corridor="UAE-" + iso,
        product_name=row["product"], product_hs_code=row["hs"],
        fob_value_aed=100000, ex_works_value_aed=90000, customs_value_aed=120000,
        assessment_date=DAY.isoformat(), expected_shipment_date=DAY.isoformat(),
        expected_import_date=DAY.isoformat(), manufacturing_operation="substantial_manufacturing",
        confirmed_final_manufacture_uae=True,
        bom_lines=[dict(line_id="BOM-01", description=row["material"], hs_code=row["material_hs"],
                        cost_aed=52000, origin_country="CN")],
    )
    return ShipmentInput(**{**shipment, **changes})


@pytest.mark.parametrize("iso", EXPECTED)
def test_exact_national_authority_and_exporter_screen(iso):
    product, material, base, pref, tolerance, _ = EXPECTED[iso]
    shipment = supplied(iso)
    assert (shipment.product_hs_code, shipment.bom_lines[0].hs_code) == (product, material)
    line = lookup_tariff(shipment.destination_corridor, product, DAY)
    assert line.priced and (line.mfn_bcd_pct, line.preferential_pct) == (base, pref)
    verdict = evaluate_shipment(shipment)
    assert verdict.status == "QUALIFIES" and verdict.effective_ctc_passed
    assert verdict.duty_at_stake_per_shipment_aed == (
        Decimal(str(base)) - Decimal(str(pref))) * 1200
    assert verdict.de_minimis_limit_pct == tolerance
    assert verdict.economics["comparison_basis"] == "dated"
    assert verdict.evidence["national"]["shipment_scope"] == "full"
    assert verdict.evidence["material_test"]["policy_sha256"]
    assert all(source["url"].startswith("https://") for source in POLICIES[iso]["sources"])


@pytest.mark.parametrize("iso", EXPECTED)
def test_no_pricing_shortcuts_for_scope_controls_or_simple_operations(iso):
    hold = POLICIES[iso]["hold"]
    assert hold["hs"] == EXPECTED[iso][-1] and hold["reason"]
    blocked = evaluate_shipment(supplied(iso, product_hs_code=hold["hs"]))
    assert blocked.status in ("EXCLUDED_FROM_CEPA", "HOLD_SCOPE")
    assert not blocked.economics["available"] and blocked.duty_at_stake_per_shipment_aed is None
    assert not blocked.evidence["national"]["calculation_supported"]
    processing = evaluate_shipment(supplied(iso, manufacturing_operation="simple_repackaging_labeling"))
    assert processing.status == "BLOCKED_INSUFFICIENT_OPERATION"


def measured(iso, first=69000, extra=0, **material):
    shipment = supplied(iso)
    line = shipment.bom_lines[0].model_dump()
    failed = {"line_id": "X", "hs_code": shipment.product_hs_code[:6],
              "cost_aed": EXPECTED[iso][4] * 900 + extra}
    return evaluate_shipment(supplied(iso, bom_lines=[
        {**line, "cost_aed": first}, {**line, **failed, **material},
    ]))


@pytest.mark.parametrize("iso", ["CL", "CR", "CD", "RS", "TR"])
def test_shift_tolerance_one_cent_and_bilateral_evidence(iso):
    equal = measured(iso)
    assert equal.status == "QUALIFIES" and equal.de_minimis_applied
    assert equal.non_originating_materials_aed == 69000 + EXPECTED[iso][4] * 900
    over = measured(iso, extra=.01)
    assert over.status == "DOES_NOT_QUALIFY" and not over.effective_ctc_passed
    valid = measured(iso, extra=.01, origin_country=iso, origin_verified=True)
    assert valid.status == "QUALIFIES" and not valid.de_minimis_applied
    assert valid.bilateral_cumulation_aed == EXPECTED[iso][4] * 900 + .01
    expired = measured(iso, extra=.01, origin_country=iso, origin_verified=True,
                       declaration_expiry_date="2026-12-28")
    assert expired.status != "QUALIFIES" and expired.bilateral_cumulation_aed == 0


def test_ukraine_tolerance_cannot_raise_the_overlapping_material_ceiling():
    at_limit = measured("UA", first=31500)
    assert at_limit.status == "QUALIFIES" and at_limit.de_minimis_applied
    disputed = measured("UA", first=31500.01)
    assert disputed.status == "HOLD_EVIDENCE"
    assert "ceiling" in disputed.unresolved[0]
    assert measured("UA", first=40500.01).status == "DOES_NOT_QUALIFY"
    proven = measured("UA", first=31500.01, origin_country="UA", origin_verified=True)
    assert proven.status == "QUALIFIES" and proven.bilateral_cumulation_aed == 13500


@pytest.mark.parametrize("iso", EXPECTED)
def test_packaging_and_neutral_element_classification(iso):
    transport = measured(iso, first=32000, packaging_role="transport")
    assert transport.non_originating_materials_aed == 32000
    assert transport.evidence["material_test"]["assignments"][1]["treatment"] == "ignored"
    retail = measured(iso, first=32000, packaging_role="retail")
    assert retail.non_originating_materials_aed == 32000 + (0 if iso == "CD" else EXPECTED[iso][4] * 900)
    assert retail.evidence["material_test"]["assignments"][1]["shift"] == "disregarded"
    indirect = measured(iso, first=32000, is_indirect_material=True)
    item = indirect.evidence["material_test"]["assignments"][1]
    assert item["treatment"] == ("indirect" if iso in ("CL", "RS", "UA") else "ignored")
    assert indirect.non_originating_materials_aed == 32000


def test_serbian_future_window_and_explicit_import_day():
    original = supplied("RS")
    forecast = supplied("RS", expected_import_date="2027-01-04")
    assert evaluate_shipment(original).cepa_preferential_rate_pct == 9
    later = evaluate_shipment(forecast)
    assert later.status == "QUALIFIES" and later.cepa_preferential_rate_pct == 6
    assert later.duty_at_stake_per_shipment_aed == 10800
    assert not evaluate_shipment(supplied("RS", expected_import_date="2028-01-04")).economics["available"]


def test_exclusive_origin_route_uses_only_express_provisions():
    assert {iso: rule["exclusive"] for iso, rule in POLICIES.items() if "exclusive" in rule} == {
        "CL": "Article 3.2(1)(c)", "CR": "Article 3.2(1)(c)",
        "CD": "Article 3.2(c)", "RS": "Article 3.2(c)", "UA": "Article 3.2(c)",
    }
    assert "exclusive" not in POLICIES["TR"]


@pytest.mark.parametrize("on", [date(2026, 12, 29), date(2026, 12, 30)])
def test_chilean_dated_authority_requires_new_domestic_and_treaty_citations(on):
    result = national.reading("UAE-CL", "76101000", on, value=120000)
    row = result["chile"]
    assert row["ordinary_current"] and row["pair"]["normal"] == 6
    assert row["pair"]["preference"] == 0 and row["pair"]["edition"] == "2023-01-01"
    assert row["pair"]["on"] == on.isoformat()
    assert row["pair"]["notice"]["sha256"] == chile.CUSTOMS_CHECKS[on.isoformat()]
    assert row["page"] == 327 and row["row"] == 11
    assert row["customs"]["row"] == 11041 and row["customs"]["section_row"] == 788
    assert row["pair"]["normal_source"]["file"] == "arancel.xlsx"
    assert row["pair"]["section_source"]["file"] == "s-15.xlsx"
    assert result["comparison"]["general"]["difference_aed"] == 7200
    assert result["comparison_basis"] == "dated"
    assert chile.illustration(chile.detail("49019940", on), 1000)["difference_aed"] == 0
    for code in ("10019911", "11010000", "17019910", "28332700", "27011100", "33049960", "88062100"):
        held = chile.detail(code, on)
        assert not held["pair"] and not held["ordinary_current"] and not chile.illustration(held, 1)


@pytest.mark.parametrize("on", [date(2026, 12, 28), date(2026, 12, 31), date(2027, 1, 1)])
def test_chilean_historical_reference_does_not_reuse_a_snapshot(on):
    result = national.reading("UAE-CL", "76101000", on, value=120000)
    assert result["shipment_scope"] == "benchmark" and result["comparison_basis"] == "historical"
    assert not result["general_comparison_supported"] and not result["chile"]["pair"]
    assert "general" not in result["comparison"]
