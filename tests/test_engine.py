"""Comprehensive verification suite for the UAE CEPA Origin & Local Sourcing Agent."""
from __future__ import annotations

import pytest

from cepa.agent import apply_swap_plan, resolve_missing_origin, run_cepa_agent
from cepa.engine import evaluate_shipment
from cepa.examples import DEMO_SCENARIOS
from cepa.intake import parse_bom_csv_or_xlsx, parse_messy_text_to_shipment
from cepa.models import BomLine, ShipmentInput
from cepa.receipt import verify_origin_receipt


def test_flagship_skincare_india_shortfall_and_single_swap():
    ship = ShipmentInput(**DEMO_SCENARIOS["skincare_india"]["shipment"])
    res = run_cepa_agent(ship)
    v = res["verdict"]
    assert v["status"] == "DOES_NOT_QUALIFY"
    assert v["rule_logic"] == "AND"
    assert v["effective_mfn_rate_pct"] == 22.0  # 20% BCD + 10% SWS
    assert v["duty_at_stake_per_shipment_aed"] == 143000.0
    assert v["best_rvc_pct"] < 40.0
    assert len(v["swap_plans"]) >= 1
    top = v["swap_plans"][0]
    assert len(top["swaps"]) == 1
    assert top["swaps"][0]["line_id"] == "BOM-04"
    assert top["net_savings_per_shipment_aed"] > 130000.0
    assert top["supports_make_in_uae"] is True
    assert len(res["rfq_drafts"]) == 1
    assert res["rfq_drafts"][0]["status"] == "HELD_FOR_HUMAN_APPROVAL"
    assert "إقرار منشأ" in res["rfq_drafts"][0]["body_ar"]

    # Apply the recommended swap -> must immediately QUALIFY and emit valid signed receipt
    swapped = apply_swap_plan(ship, top["plan_id"])
    res2 = run_cepa_agent(swapped, reviewer_name="Fatima Al Mansoori")
    v2 = res2["verdict"]
    assert v2["status"] == "QUALIFIES"
    assert v2["best_rvc_pct"] >= 40.0
    assert res2["receipt_bundle"] is not None

    # Verify Ed25519 receipt passes unmodified, FAILS on 1-byte tamper, and FAILS on stale BOM
    check_ok = verify_origin_receipt(
        dossier_text=res2["dossier_text"],
        receipt=res2["receipt_bundle"]["receipt"],
        public_key_hex=res2["receipt_bundle"]["public_key_hex"],
        expected_bom_sha256=v2["bom_sha256"],
    )
    assert check_ok["valid"] is True

    tampered = res2["dossier_text"].replace("QUALIFIES", "QUALIFIED_EDITED")
    check_tamper = verify_origin_receipt(
        dossier_text=tampered,
        receipt=res2["receipt_bundle"]["receipt"],
        public_key_hex=res2["receipt_bundle"]["public_key_hex"],
    )
    assert check_tamper["valid"] is False
    assert any("TAMPER" in r for r in check_tamper["reasons"])

    check_stale = verify_origin_receipt(
        dossier_text=res2["dossier_text"],
        receipt=res2["receipt_bundle"]["receipt"],
        public_key_hex=res2["receipt_bundle"]["public_key_hex"],
        expected_bom_sha256=v["bom_sha256"],  # old pre-swap BOM hash!
    )
    assert check_stale["valid"] is False
    assert any("STALE" in r for r in check_stale["reasons"])


def test_australia_missing_origin_halt_and_human_resolution():
    ship = ShipmentInput(**DEMO_SCENARIOS["valves_australia"]["shipment"])
    res = run_cepa_agent(ship)
    v = res["verdict"]
    assert v["status"] == "HOLD_MISSING_ORIGIN_FACTS"
    assert v["rule_logic"] == "OR"
    assert len(v["blocking_questions"]) == 1
    assert v["blocking_questions"][0]["line_id"] == "BOM-03"
    assert v["customs_filing_codes"]["preference_scheme_type"] == "UAE"
    assert v["customs_filing_codes"]["origin_country"] == "AE"

    # Human confirms BOM-03 is UAE-made with Supplier Declaration -> flips straight to QUALIFIES
    resolved = resolve_missing_origin(ship, line_id="BOM-03", origin_country="AE", origin_verified=True)
    res2 = run_cepa_agent(resolved)
    assert res2["verdict"]["status"] == "QUALIFIES"
    assert res2["verdict"]["duty_at_stake_per_shipment_aed"] == 41000.0


def test_insufficient_operations_blocks_high_rvc():
    ship = ShipmentInput(**DEMO_SCENARIOS["chocolate_trap"]["shipment"])
    v = evaluate_shipment(ship)
    assert v.best_rvc_pct >= 50.0  # Looks like a slam-dunk pass on naive math (50% EXW / 52.5% FOB)!
    assert v.status == "BLOCKED_INSUFFICIENT_OPERATION"
    assert v.insufficient_operation_triggered is True
    assert v.swap_plans == []

    # Switching to genuine local roasting/conching manufacturing unlocks it
    genuine = ship.model_copy(update={"manufacturing_operation": "roasting_conching_processing"})
    v2 = evaluate_shipment(genuine)
    # Wait: BOM-01 is HS 1806.20 while product is 1806.90 -> same 4-digit heading 1806! Fails CTH under India HS 1806!
    assert v2.ctc_passed is False
    assert v2.status == "DOES_NOT_QUALIFY"


def test_exworks_buildup_rescue_saves_unnecessary_swap():
    """FOB Build-Down is 37.5% (< 40%!), BUT UAE-India CEPA allows 35% Build-Up/Ex-Works -> ALREADY QUALIFIES!"""
    ship = ShipmentInput(
        shipment_id="TEST-BUILDUP",
        exporter_name="Dubai Precision Valves LLC",
        exporter_zone="DIC, Dubai",
        destination_corridor="UAE-IN",
        product_name="Industrial Check Valves",
        product_hs_code="8481.30",
        fob_value_aed=500000.0,
        ex_works_value_aed=480000.0,
        direct_labor_aed=90000.0,
        direct_overhead_aed=45000.0,
        bom_lines=[
            BomLine(line_id="B1", description="Steel Castings", hs_code="7325.99", category="valve_assemblies", origin_country="CN", cost_aed=312500.0),
            BomLine(line_id="B2", description="UAE Seals & Fasteners", hs_code="4016.93", category="valve_assemblies", origin_country="AE", cost_aed=40000.0),
        ],
    )
    v = evaluate_shipment(ship)
    fob_check = next(c for c in v.rvc_checks if c.method == "FOB Build-Down")
    bu_check = next(c for c in v.rvc_checks if "Build-Up" in c.method)
    assert fob_check.passed is False  # 37.5% < 40%
    assert bu_check.passed is True  # (40k + 90k + 45k) / 480k = 36.46% >= 35%!
    assert v.status == "QUALIFIES"


def test_de_minimis_rescues_small_ctc_failure():
    """One non-originating component in the SAME HS subheading (6% of FOB <= 10% De Minimis) is rescued."""
    ship = ShipmentInput(
        shipment_id="TEST-DEMINIMIS",
        exporter_name="Al Noor Cosmetics",
        destination_corridor="UAE-IN",
        product_name="Skin Serum",
        product_hs_code="3304.99",
        fob_value_aed=500000.0,
        bom_lines=[
            BomLine(line_id="B1", description="Imported Specialty Base Cream (same 3304.99!)", hs_code="3304.99", category="cosmetic_formulation", origin_country="FR", cost_aed=30000.0),  # 6% of FOB
            BomLine(line_id="B2", description="Chemical Carrier", hs_code="2905.32", category="cosmetic_formulation", origin_country="DE", cost_aed=220000.0),
            BomLine(line_id="B3", description="UAE Packaging", hs_code="3923.30", category="cosmetic_packaging", origin_country="AE", cost_aed=90000.0),
        ],
    )
    v = evaluate_shipment(ship)
    assert v.ctc_failed_lines == ["B1"]
    assert v.de_minimis_applied is True
    assert v.ctc_passed is True
    assert v.status == "QUALIFIES"


def test_bilateral_cumulation_asymmetry_india_vs_australia():
    """Indian-origin packaging counts as ORIGINATING for UAE-IN, NON-ORIGINATING for UAE-AU."""
    common_lines = [
        BomLine(line_id="B1", description="Imported Valve Body (same heading 8481!)", hs_code="8481.90", category="valve_assemblies", origin_country="CN", cost_aed=250000.0),
        BomLine(line_id="B2", description="Indian Brass Stems", hs_code="7419.80", category="valve_assemblies", origin_country="IN", cost_aed=150000.0),
    ]
    # Note: for UAE-IN, B1 fails CTH (>10%), so let's test pure RVC cumulation with CTH passing
    lines_cth_ok = [
        BomLine(line_id="B1", description="German Actuator", hs_code="8501.10", category="electrical_components", origin_country="DE", cost_aed=250000.0),
        BomLine(line_id="B2", description="Indian Castings", hs_code="7325.99", category="valve_assemblies", origin_country="IN", cost_aed=150000.0),
    ]
    s_in = ShipmentInput(
        shipment_id="CUM-IN", exporter_name="Test", destination_corridor="UAE-IN",
        product_name="Valve", product_hs_code="8481.80", fob_value_aed=500000.0, bom_lines=lines_cth_ok,
    )
    s_au = ShipmentInput(
        shipment_id="CUM-AU", exporter_name="Test", destination_corridor="UAE-AU",
        product_name="Valve", product_hs_code="8481.80", fob_value_aed=500000.0, bom_lines=lines_cth_ok,
    )
    v_in = evaluate_shipment(s_in)
    v_au = evaluate_shipment(s_au)
    assert v_in.bilateral_cumulation_aed == 150000.0
    assert v_in.best_rvc_pct == 50.0  # (500k - 250k) / 500k
    assert v_au.bilateral_cumulation_aed == 0.0
    assert v_au.best_rvc_pct == 20.0  # (500k - 400k) / 500k — Indian input is NOM under UAE-AU!
    # Yet under UAE-AU OR rule, CTH still passes!
    assert v_au.status == "QUALIFIES"


def test_aluminum_india_swap_to_make_in_uae():
    ship = ShipmentInput(**DEMO_SCENARIOS["aluminum_india"]["shipment"])
    v = evaluate_shipment(ship)
    assert v.status == "DOES_NOT_QUALIFY"
    assert len(v.swap_plans) >= 1
    assert v.swap_plans[0].supports_make_in_uae is True
    assert "Gulf Extrusions" in v.swap_plans[0].swaps[0].recommended_suppliers[0].name


def test_csv_and_messy_note_intake_never_guesses_missing_origin():
    csv_bytes = (
        "line_id,description,hs_code,origin_country,supplier_name,cost_aed\n"
        "L1,Airless PET Bottles,3923.30,China,Ningbo Pack,110000\n"
        "L2,Oud Fragrance Oil,3302.90,UAE,Sterling DIP,60000\n"
        "L3,Mystery Active Extract,2936.90,,Unknown Supplier,95000\n"
    ).encode("utf-8")
    lines = parse_bom_csv_or_xlsx(csv_bytes, "bom.csv")
    assert len(lines) == 3
    assert lines[0].origin_country == "CN"
    assert lines[1].origin_country == "AE"
    assert lines[2].origin_country is None
    assert lines[2].origin_verified is False

    note = (
        "Exporting skincare serum HS 3304.99 to Mumbai India, FOB AED 500,000.\n"
        "- Active base HS 2936.90 from France AED 190,000\n"
        "- Pump bottles HS 3923.30 from China AED 120,000\n"
        "- Fragrance oil HS 3302.90 AED 40,000 origin unknown\n"
    )
    ship, meta = parse_messy_text_to_shipment(note, use_live_llm=False)
    assert ship.destination_corridor == "UAE-IN"
    assert len(ship.bom_lines) == 3
    assert ship.bom_lines[2].origin_country is None
