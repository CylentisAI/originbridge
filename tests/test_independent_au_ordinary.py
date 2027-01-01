"""Dated Australian import comparisons. No access to source archives or networks.

Verified independently from Customs Tariff Act 1995 compilations, Schedule 3,
Schedule 16, the ABF working tariff and the 11 December 2026 rate snapshot.
Dates and authority references are in docs/independent-in-au.md.
"""
from decimal import Decimal as D, ROUND_HALF_UP

import pytest

from cepa.engine import evaluate_shipment
from cepa.models import ShipmentInput


def screen(goods, raw, day, *, value=1000):
    shipment = ShipmentInput(
        exporter_name="Independent synthetic exporter",
        product_name="Synthetic classification control",
        destination_corridor="UAE-AU",
        product_hs_code=goods, fob_value_aed=value, customs_value_aed=value,
        assessment_date=day, expected_shipment_date=day, annual_shipments=7,
        manufacturing_operation="substantial_manufacturing",
        confirmed_final_manufacture_uae=True,
        bom_lines=[{"line_id": "A", "origin_country": "CN", "origin_verified": True,
                    "description": "Example material", "hs_code": raw, "cost_aed": 400}],
    )
    return evaluate_shipment(shipment)


@pytest.mark.parametrize("day", ["2025-10-01", "2026-06-30", "2026-12-29"])
def test_pre_entry_abolition_cannot_be_claimed_as_new_uae_benefit(day):
    # Act 117 of 2024, Sch 1 Pt 1 item 1 table serial 117. Free since 1 July 2024.
    decision = screen("48022029", "470100", day)
    totals = decision.economics
    assert totals["buyer_gross_aed"] == 0
    assert totals["annual_buyer_gross_aed"] == 0
    assert totals["comparison_pct"] == totals["preference_pct"] == 0


@pytest.mark.parametrize("day,ordinary", [
    ("2025-10-01", 5), ("2026-06-30", 5), ("2026-07-01", 0), ("2026-12-29", 0),
])
def test_midyear_general_rate_cut_does_not_move_with_preference_stage(day, ordinary):
    # Act 67 of 2026, Sch 1 Pt 1. 3205.00.00 has no DCS entry in either period.
    totals = screen("32050000", "320420", day).economics
    assert totals["comparison_pct"] == ordinary
    assert totals["preference_pct"] == 0
    assert totals["buyer_gross_aed"] == ordinary * 10
    assert totals["annual_buyer_gross_aed"] == ordinary * 70


@pytest.mark.parametrize("code,raw", [
    ("22060021", "080610"),  # a positive percentage plus indexed alcohol duty
    ("24021020", "240120"),  # September 2026 indexation in dollars per stick
    ("27101262", "270900"),  # rate numbers for separate blend constituents
    ("04061000", "040120"),  # dollars per kilogram
    ("20092100", "080510"),  # lower of two measures
    ("90181100", "854239"),  # compilation says 5%, ABF and GEN say Free
])
def test_excise_specific_and_authority_conflict_leave_money_unknown(code, raw):
    totals = screen(code, raw, "2026-12-29").economics
    assert totals["available"] is False
    assert totals["buyer_gross_aed"] is None
    assert totals["annual_buyer_gross_aed"] is None


@pytest.mark.parametrize("code,raw", [
    ("33049900", "291100"), ("76101000", "760429"), ("84818090", "848130")
])
def test_true_five_to_zero_control_and_annual_rounding(code, raw):
    totals = screen(code, raw, "2026-12-29", value=1000.10).economics
    leg = (D("1000.10") * D("0.05")).quantize(D("0.01"), rounding=ROUND_HALF_UP)
    assert totals["comparison_pct"] == 5
    assert totals["preference_pct"] == 0
    assert D(str(totals["buyer_gross_aed"])) == leg
    assert D(str(totals["annual_buyer_gross_aed"])) == leg * 7


@pytest.mark.parametrize("day,pref", [
    ("2025-10-01", 4), ("2025-12-31", 4), ("2026-01-01", 3), ("2026-12-29", 3)
])
def test_steel_schedule16_item145_tracks_the_correct_calendar_year(day, pref):
    # General 5%. A separate DCS Free basis cannot be presumed from UAE origin.
    totals = screen("72081000", "720610", day).economics
    assert totals["comparison_pct"] == 5
    assert totals["preference_pct"] == pref
    assert totals["buyer_gross_aed"] == 10 * (5 - pref)
