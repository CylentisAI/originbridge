"""Private diagnostics must never substitute for an Indonesian product rule."""
from __future__ import annotations

from copy import deepcopy
from decimal import Decimal, ROUND_FLOOR

import pytest

from cepa import indonesia_advisory as advisory, partner_materials, partner_screen
from cepa.engine import evaluate_shipment
from cepa.models import ShipmentInput


def shipment(*rows, **overrides):
    values = dict(
        exporter_name="Fictional workshop", destination_corridor="UAE-ID", product_name="Fictional example",
        product_hs_code="33049990", expected_import_date="2026-12-29", assessment_date="2026-12-29",
        expected_shipment_date="2026-12-29", fob_value_aed=100000, ex_works_value_aed=100000,
        customs_value_aed=123456, confirmed_final_manufacture_uae=True,
        manufacturing_operation="substantial_manufacturing",
        bom_lines=[dict({"line_id": f"M{i}", "description": "Private production specification",
                         "supplier_name": "Private firm", "hs_code": "290545", "cost_aed": 60000,
                         "origin_country": "CN"}, **row) for i, row in enumerate(rows or [{}])],
    )
    return ShipmentInput.model_validate(values | overrides)


def diagnose(*rows, **overrides):
    v = evaluate_shipment(shipment(*rows, **overrides))
    assert v.status.startswith("HOLD_")
    assert v.duty_at_stake_per_shipment_aed is None and not v.economics["available"]
    assert not v.effective_ctc_passed and not v.de_minimis_applied
    assert not v.swap_plans and not v.rvc_checks and not v.evidence["material_test"]["routes_met"]
    note = v.evidence["indonesia_advisory"]
    assert note["private"] and note["use_for_pricing"] is note["eligibility_determined"] is False
    assert len(note["control"]) == 64 and note["shift"]["tolerance"] is None
    assert "Private firm" not in str(note) and "Private production" not in str(note)
    return note


@pytest.mark.parametrize("cost,within,fo,ex", [
    (0.01, (True, True), 59999.99, 64999.99),
    (60000, (True, True), 0, 5000),
    (60000.01, (False, True), -0.01, 4999.99),
    (65000, (False, True), -5000, 0),
    (65000.01, (False, False), -5000.01, -0.01),
    (100000, (False, False), -40000, -35000),
])
def test_cent_boundaries_preserve_hold_even_with_two_content_routes(cost, within, fo, ex):
    note = diagnose(dict(cost_aed=cost, hs_code="330499", swappable=True))
    assert note["status"] == "general_only"
    assert note["shift"]["within"] is False and note["shift"]["failed_lines"] == ["M0"]
    f, x = note["content"]
    assert (f["basis"], f["required_pct"], f["price_aed"], f["limit_aed"]) == ("FOB", 40, 100000, 60000)
    assert (x["basis"], x["required_pct"], x["price_aed"], x["limit_aed"]) == ("EXW", 35, 100000, 65000)
    for i, (route, remaining) in enumerate(zip((f, x), (fo, ex), strict=True)):
        share = (Decimal(100) - Decimal(str(cost))/1000).quantize(Decimal(".0001"), rounding=ROUND_FLOOR)
        assert route["input_aed"] == cost and route["displayed_pct"] == str(share)
        assert route["within"] is within[i] and route["room_aed"] == max(0, remaining)
        assert route["excess_aed"] == max(0, -remaining)
    for text in advisory.message(note):
        assert "33049990" in text and "PMK 88/2023" in text and "PKBSI" in text
        assert "M0" in text and "3304" in text and "FOB" in text and "EXW" in text
        if cost == 60000.01:
            assert "0.01" in text and "39.9999" in text


def test_distinct_denominators_and_independent_heading_route():
    n = diagnose(dict(cost_aed=70000), ex_works_value_aed=95000)
    f, x = n["content"]
    assert f["excess_aed"] == 10000 and x["excess_aed"] == 8250
    assert n["shift"]["within"] and n["shift"]["tested"] == ["M0"]
    assert not n["shift"]["failed_lines"]
    assert n["status"] == "general_only"


def test_material_roles_expiry_and_no_packaging_only_heading_pass():
    n = diagnose(dict(cost_aed=12345.67),
                 dict(cost_aed=4567, hs_code="481920", packaging_role="retail"),
                 dict(cost_aed=60000, hs_code="481910", packaging_role="transport"),
                 dict(cost_aed=5000, is_indirect_material=True),
                 dict(cost_aed=5000, origin_country="ID", origin_verified=True),
                 dict(cost_aed=5000, origin_country="AE", origin_verified=True),
                 dict(cost_aed=5000, origin_country="ID", origin_verified=True,
                      declaration_expiry_date="2026-12-28"))
    assert n["unverified_lines"] == ["M6"] and n["status"] == "inputs_required"
    assert n["shift"]["tested"] == ["M0", "M6"] and n["shift"]["retail_excluded"] == ["M1"]
    assert all(route["input_aed"] == 21912.67 for route in n["content"])
    n = diagnose(dict(origin_country="AE", origin_verified=True),
                 dict(packaging_role="retail", cost_aed=900))
    assert n["shift"]["within"] is None and n["content"][0]["input_aed"] == 900


def test_unknown_origin_or_code_does_not_disappear_or_generate_a_heading_pass():
    n = diagnose(dict(origin_country=None, cost_aed=333),
                 dict(hs_code="999999", cost_aed=999), dict(hs_code="330499", cost_aed=1))
    assert n["unverified_lines"] == ["M0"]
    assert n["content"][0]["input_aed"] == 1333
    assert n["shift"]["failed_lines"] == ["M2"] and n["shift"]["unconfirmed_hs"] == ["M1"]
    assert n["shift"]["within"] is None and n["status"] == "inputs_required"
    assert all("M0" in m and "M1" in m and "M2" in m for m in advisory.message(n))


@pytest.mark.parametrize("amount", [0, 1234.567])
def test_no_free_or_fractional_material_substitution(amount):
    n = diagnose(dict(cost_aed=amount))
    assert n["invalid_cost_lines"] == ["M0"] and n["status"] == "inputs_required"
    assert n["content"] == [] and n["shift"]["within"]


def test_illustrative_exchange_and_processing_assumptions_are_visible():
    n = diagnose(dict(cost_aed=0, currency="USD", cost_foreign=100), expected_import_date=None,
                 confirmed_final_manufacture_uae=None, manufacturing_operation="unconfirmed")
    assert n["status"] == "inputs_required"
    en, ar = advisory.message(n)
    assert "exchange" in en and "production" in en and "registration" in en
    assert "الصرف" in ar and "التصنيع" in ar and "تسجيل الاستيراد" in ar


def test_no_price_or_customs_substitution_even_where_exw_would_work():
    n = diagnose(ex_works_value_aed=None)
    assert [r["basis"] for r in n["content"]] == ["FOB"]
    assert n["content"][0]["price_aed"] == 100000
    n = diagnose(ex_works_value_aed=59999.99)
    assert [r["basis"] for r in n["content"]] == ["FOB"]
    assert n["blocked_bases"] == ["EXW"]
    n = diagnose(fob_value_aed=58000, ex_works_value_aed=55000)
    assert not n["content"] and n["blocked_bases"] == ["FOB", "EXW"]


@pytest.mark.parametrize("code", ["30041020", "39011012", "32071000", "84818099"])
def test_unresolved_subline_allocation_or_secondary_charge_cannot_price(code):
    n = diagnose(product_hs_code=code)
    assert n["code"] == code and "scope" in advisory.message(n)[0] and "الحصص" in advisory.message(n)[1]


@pytest.mark.parametrize("kw", [
    {"product_hs_code": "330499"}, {"product_hs_code": "76101010"}, {"product_hs_code": "01052020"},
    {"import_country": "MY"}, {"expected_import_date": "2028-01-01"},
    {"expected_import_date": "2026-12-27"}, {"confirmed_final_manufacture_uae": False},
    {"expected_import_date": "2023-08-31", "expected_shipment_date": "2023-08-31"},
    {"manufacturing_operation": "simple_repackaging_labeling"},
])
def test_no_diagnostic_with_unreliable_scope_date_or_rejected_operation(kw):
    s = shipment(**kw)
    assert "indonesia_advisory" not in evaluate_shipment(s).evidence


def test_forecast_remains_unpriced_and_identifies_the_last_verified_rules():
    n = diagnose(expected_import_date="2027-01-11")
    assert n["on"] == "2027-01-11" and n["planning"]
    for m in advisory.message(n):
        assert "2027-01-11" in m and "2026-12-29" in m
    assert diagnose()["control"] != n["control"]


def test_no_sub_bom_absorption_claim_no_automatic_exclusive_override():
    verified = evaluate_shipment(shipment(dict(origin_country="AE", origin_verified=True)))
    assert verified.status == "QUALIFIES" and "indonesia_advisory" not in verified.evidence
    sub = dict(sub_line_id="S1", description="unresolved", hs_code="290545", origin_country="CN", cost_aed=100)
    for row in (dict(sub_bom=[sub]), dict(packaging_role="transport"), dict(is_indirect_material=True)):
        assert "indonesia_advisory" not in evaluate_shipment(shipment(row)).evidence


def test_integrity_assignment_scope_and_replay_guards():
    s = shipment()
    a = partner_screen.screen(s.destination_corridor, s.product_hs_code, s.import_day())
    m = partner_materials.calculate(s, s.bom_lines, set(), a)
    h = "HOLD_EVIDENCE"
    first = advisory.assess(s, a, m, h)
    assert first == evaluate_shipment(s).evidence["indonesia_advisory"]
    assert not advisory.assess(s, a, m, "QUALIFIES")
    assert not advisory.assess(s, a, m, "DOES_NOT_QUALIFY")
    assert not advisory.assess(shipment(expected_import_date="2027-01-01"), a, m, h)
    assert not advisory.assess(shipment(destination_corridor="UAE-MY"), a, m, h)
    assert not advisory.assess(s, a, partner_materials.calculate(s, s.bom_lines, {"M0"}, a), h)
    assert not advisory.assess(s, a, {}, h)
    for key in ("line_sha256", "shipment_policy", "code"):
        altered = deepcopy(a)
        altered.national[key] = "00000000"
        assert not advisory.assess(s, altered, m, h)
    for key, value in (("product_rule", "claimed"), ("control", "foreign"), ("foreign_input_supported", True)):
        altered = deepcopy(a)
        altered.national["indonesia_origin"][key] = value
        assert not advisory.assess(s, altered, m, h)
    first["content"].clear()
    first["sources"].clear()
    assert advisory.assess(s, a, m, h)["content"]
    assert advisory.message(None) == ["", ""] and advisory.message(first | {"private": False}) == ["", ""]


def test_pmk_arabic_and_correction_procedure_sources_are_distinct():
    n = diagnose()
    refs = {(r["sha256"], r["page"]) for r in n["sources"]}
    assert ("1fed6b23de1505d9ddfc1cb08c22e0420de07b01dda7dff3595a3fbc1782440f", 8) in refs
    assert ("67d066429dbd6d93d17430e81935174f5935e0ef82bbf62db1e2c69d9792e92a", 28) in refs
    assert ("09a589f58130c8291cfa94873bf847f64b385fe83170e1b4f315465d826800da", 15) in refs
    assert all(r["url"].startswith("https://") and r["url"].endswith(f"#page={r['page']}") for r in n["sources"])
    en, ar = advisory.message(n)
    assert "Indonesian Customs" in en and "الجمارك الإندونيسية" in ar
    assert "unlisted" in en and "إدراجه" in ar
    assert "upload" not in en.lower() and "ارفع" not in ar
