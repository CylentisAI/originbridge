"""UAE production against six exact dated destinations. All inputs are fictional."""

from datetime import date, timedelta
from decimal import Decimal

import pytest

from cepa import market_shipment, national, partner_screen, schedules
from cepa.engine import evaluate_shipment
from cepa.models import ShipmentInput
from cepa.partner_east import POLICIES


DAY = date(2026, 12, 29)
# Import code, entry into force, input HS6, general, conditional, shift, tolerance,
# excluded or unresolved control and the expected planning term on 15 January.
CHECKS = {
    "ID": ("33049990", "2023-09-01", "290545", 15, 6.4, None, 0, "76101010", 4.3),
    "MY": ("8481807100", "2025-10-01", "390210", 25, 16.7, "CTH", 20, "8409991300", 12.5),
    "KR": ("3304991000", "2026-05-01", "290545", 6.5, 5.2, "CTSH", 15, "8481802000", 3.9),
    "NZ": ("3304990019D", "2025-08-28", "290545", 5, 0, "CTSH", 15, "9605000000", 0),
    "VN": ("76101010", "2026-02-03", "760421", 15, 13.1, "CTH", 20, "04072100", 11.3),
    "MU": ("46021900", "2025-04-01", "140190", 15, 7.5, "CTH", 15, "76101000", 7.5),
}


def _case(iso, rows=None, **changes):
    hs, _, material_hs, *_ = CHECKS[iso]
    product = POLICIES[iso]["example"]
    values = dict(
        exporter_name="Fictional materials workshop", destination_corridor="UAE-" + iso,
        product_name=product["product"], product_hs_code=hs, expected_import_date=DAY.isoformat(),
        expected_shipment_date=DAY.isoformat(), assessment_date=DAY.isoformat(),
        fob_value_aed=100000, ex_works_value_aed=100000, customs_value_aed=123456,
        confirmed_final_manufacture_uae=True, manufacturing_operation="substantial_manufacturing",
        bom_lines=[dict({"line_id": f"M{ix}", "hs_code": material_hs, "description": product["material"],
                         "cost_aed": 35000, "origin_country": "CN"}, **row)
                   for ix, row in enumerate(rows or [{}])],
    )
    return ShipmentInput(**{**values, **changes})


@pytest.mark.parametrize("iso", CHECKS)
def test_import_line_and_current_authority(iso):
    hs, start, material_hs, normal, rate, shift, limit, *_ = CHECKS[iso]
    corridor = "UAE-" + iso
    assert CHECKS.keys() == POLICIES.keys()
    ex = market_shipment.example(corridor)
    assert ex.product_hs_code == hs and ex.bom_lines[0].hs_code == material_hs
    assert ex.bom_lines[0].origin_verified is (iso == "ID")
    assert schedules.known_component(material_hs)
    seen = partner_screen.screen(corridor, hs, DAY)
    assert seen.treaty.allowed_origin_countries == {"AE", iso}
    assert seen.national["display_code"] == hs and seen.national["entry"] == start
    assert seen.national["shipment_scope"] == "full"
    assert seen.terms["shift"] == shift and (seen.terms["tolerance"] or 0) == limit
    assert seen.line.priced and (seen.line.mfn_bcd_pct, seen.line.preferential_pct) == (normal, rate)
    assert all(src["url"].startswith("https://") and src["url"].endswith(f"#page={src['page']}")
               and len(src["sha256"]) == 64 for src in POLICIES[iso]["sources"])
    early = national.reading(corridor, hs, date.fromisoformat(start) - timedelta(days=1))
    assert early["shipment_scope"] == "held" and not early["calculation_supported"]
    v = evaluate_shipment(ex)
    expected = (Decimal(str(normal)) - Decimal(str(rate))) * 1120
    assert v.status == "QUALIFIES" and Decimal(str(v.duty_at_stake_per_shipment_aed)) == expected
    assert v.economics["comparison_basis"] == "dated"
    assert v.evidence["material_test"]["exclusive_met"] is (iso == "ID")
    assert v.effective_ctc_passed is bool(shift)


@pytest.mark.parametrize("iso", CHECKS)
def test_restricted_classification_and_missing_manufacturing_confirmation_are_unpriced(iso):
    hold = CHECKS[iso][7]
    assert POLICIES[iso]["hold"]["hs"] == hold
    s = market_shipment.example("UAE-" + iso)
    v = evaluate_shipment(s.model_copy(update={"product_hs_code": hold}))
    assert v.status in {"HOLD_TRQ_AUTH_REQUIRED", "HOLD_SCOPE", "EXCLUDED_FROM_CEPA"}
    assert not v.economics["available"] and v.duty_at_stake_per_shipment_aed is None
    assert v.evidence["national"]["shipment_scope"] == "held"
    missing = evaluate_shipment(s.model_copy(update={"confirmed_final_manufacture_uae": False}))
    assert missing.status == "HOLD_EVIDENCE" and missing.duty_at_stake_per_shipment_aed is None


@pytest.mark.parametrize("iso", CHECKS)
def test_forward_rate_never_presented_as_dated_ordinary_evidence(iso):
    normal, projected = CHECKS[iso][3], CHECKS[iso][-1]
    s = market_shipment.example("UAE-" + iso)
    v = evaluate_shipment(s.model_copy(update={"expected_import_date": "2027-01-15"}))
    assert v.status == "QUALIFIES"
    assert v.evidence["national"]["shipment_scope"] == "forecast"
    assert v.economics["comparison_basis"] == "forecast"
    assert Decimal(str(v.duty_at_stake_per_shipment_aed)) == (Decimal(str(normal)) - Decimal(str(projected))) * 1120


@pytest.mark.parametrize("iso", CHECKS)
def test_exclusively_originating_and_bilateral_materials_require_proof(iso):
    inputs = [{"origin_country": "AE", "origin_verified": True},
              {"origin_country": iso, "origin_verified": True}]
    v = evaluate_shipment(_case(iso, inputs))
    measured = v.evidence["material_test"]
    assert v.status == "QUALIFIES" and measured["exclusive_met"]
    assert [m["treatment"] for m in measured["assignments"]] == ["domestic", "cumulation"]
    inputs[1]["origin_verified"] = False
    missing = evaluate_shipment(_case(iso, inputs))
    assert not missing.evidence["material_test"]["exclusive_met"]
    assert missing.status != "QUALIFIES"
    high_cost = evaluate_shipment(_case(iso, inputs[:1], ex_works_value_aed=34999.99))
    assert high_cost.status != "QUALIFIES" and high_cost.duty_at_stake_per_shipment_aed is None


@pytest.mark.parametrize("iso", CHECKS)
def test_transport_retail_and_indirect_do_not_share_one_default_treatment(iso):
    rows = [
        {"origin_country": "AE", "origin_verified": True},
        {"hs_code": "481910", "cost_aed": 400, "packaging_role": "transport"},
        {"hs_code": "481920", "cost_aed": 300, "packaging_role": "retail"},
        {"hs_code": "340319", "cost_aed": 200, "is_indirect_material": True},
    ]
    v = evaluate_shipment(_case(iso, rows))
    record = v.evidence["material_test"]
    assert [x["treatment"] for x in record["assignments"]] == [
        "domestic", "ignored", "third_country", "ignored" if iso == "MY" else "indirect"]
    assert all(x["shift"] == "disregarded" for x in record["assignments"])
    assert record["exclusive_met"] is (iso == "MU")
    assert record["materials_aed"] == (35300 if iso == "MY" else 35500)
    assert record["valuation_floor_aed"] == 35500
    assert v.status == ("HOLD_EVIDENCE" if iso == "ID" else "QUALIFIES")


@pytest.mark.parametrize("iso", ["MY", "NZ", "KR", "VN", "MU"])
def test_value_and_tariff_shift_boundaries_by_one_fils(iso):
    hs, _, _, _, _, _, tolerance, *_ = CHECKS[iso]
    failed = hs[:6]
    # Same HS6 fails both shift levels. FOB 100k also fails its 40% test.
    for cost, passes in ((65000, True), (65000.01, False)):
        result = evaluate_shipment(_case(iso, [{"hs_code": failed, "cost_aed": cost}]))
        assert result.status == ("QUALIFIES" if passes else "DOES_NOT_QUALIFY")
        assert not result.effective_ctc_passed
        assert ("EXW:content" in result.evidence["material_test"]["routes_met"]) is passes
    for extra, passes in ((0, True), (0.01, False)):
        rows = [{"hs_code": failed, "cost_aed": tolerance * 1000 + extra}, {"cost_aed": 55000}]
        result = evaluate_shipment(_case(iso, rows))
        assert result.status == ("QUALIFIES" if passes else "DOES_NOT_QUALIFY")
        assert result.effective_ctc_passed is passes
        assert result.evidence["material_test"]["failed_shift_aed"] == tolerance * 1000 + extra
