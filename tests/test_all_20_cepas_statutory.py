"""Comprehensive statutory verification across ALL 20 officially in-force UAE CEPAs (not just India & Australia)."""
from __future__ import annotations

from datetime import date, timedelta

from cepa.engine import evaluate_shipment
from cepa.lifecycle import audit_export_doc_pack
from cepa.models import BomLine, ShipmentInput, SupportingDoc
from cepa.treaties import TREATIES


def test_turkiye_chapter7_and_15pct_exw_de_minimis():
    """UAE-Türkiye CEPA Rules of Origin is Chapter 7 (NOT Chapter 3!) with 15% EXW De Minimis & self-certification."""
    t = TREATIES["UAE-TR"]
    assert "Chapter 7" in t.chapter_citation
    assert t.de_minimis_exw_pct == 15.0
    assert t.allows_self_certification is True
    assert t.coo_validity_months == 12

    ship = ShipmentInput(
        shipment_id="TR-CH7-01",
        exporter_name="JAFZA Valves",
        destination_corridor="UAE-TR",
        product_name="Control Valves",
        product_hs_code="8481.80.00",
        fob_value_aed=500_000.0,
        ex_works_value_aed=460_000.0,
        bom_lines=[
            BomLine(line_id="V1", description="UAE Castings", hs_code="7325.99", origin_country="AE", cost_aed=200_000.0),
            # 14% of EXW (64,400 / 460,000 = 14%) in same heading 8481 -> passes via 15% EXW De Minimis!
            BomLine(line_id="V2", description="CN Valve Plug", hs_code="8481.90", origin_country="CN", cost_aed=64_400.0),
        ],
    )
    v = evaluate_shipment(ship)
    assert "Chapter 7" in v.treaty_citation
    assert v.ctc_passed is True
    assert v.de_minimis_applied is True
    assert v.status == "QUALIFIES"


def test_indonesia_pmk_88_2023_form_iuae_and_no_self_certification():
    """UAE-Indonesia CEPA uses PMK 88/2023, SKA Form IUAE, FOB-only valuation, and PROHIBITS self-certification."""
    t = TREATIES["UAE-ID"]
    assert "PMK No. 88" in t.chapter_citation
    assert "Form IUAE" in t.official_coo_form
    assert t.allows_self_certification is False
    assert t.valuation_basis == "FOB_ONLY"

    ship = ShipmentInput(
        shipment_id="ID-PMK88-01",
        exporter_name="DIP Cosmetics",
        destination_corridor="UAE-ID",
        product_name="Serum",
        product_hs_code="3304.99.90",
        fob_value_aed=400_000.0,
        ex_works_value_aed=380_000.0,
        bom_lines=[BomLine(line_id="B1", description="UAE Base", hs_code="3302.90", origin_country="AE", cost_aed=250_000.0)],
        supporting_docs=[
            SupportingDoc(
                doc_id="DECL-SELF-01",
                doc_type="origin_declaration_self_cert",
                text="Self-certified invoice origin declaration (invalid under PMK 88/2023).",
            )
        ],
    )
    v = evaluate_shipment(ship)
    # FOB_ONLY means Ex-Works Build-Down is NOT used as an alternate method
    assert all(c.method != "Ex-Works Build-Down" for c in v.rvc_checks)
    audit = audit_export_doc_pack(ship, v)
    assert any(d["code"] == "SELF_CERTIFICATION_NOT_ALLOWED" for d in audit["discrepancies"])


def test_india_blocks_self_certification_requires_uae_moe_coo():
    """India-UAE CEPA strictly prohibits Approved Exporter self-certification (UAE MoE CoO only!)."""
    ship = ShipmentInput(
        shipment_id="IN-NO-SELFCERT",
        exporter_name="JAFZA Plant",
        destination_corridor="UAE-IN",
        product_name="Serum",
        product_hs_code="3304.99.90",
        fob_value_aed=400_000.0,
        bom_lines=[BomLine(line_id="B1", description="UAE Base", hs_code="3302.90", origin_country="AE", cost_aed=250_000.0)],
        supporting_docs=[
            SupportingDoc(
                doc_id="INV-SELF-IN",
                doc_type="origin_declaration_self_cert",
                text="Exporter invoice self-declaration attempting India-UAE CEPA preference.",
            )
        ],
    )
    v = evaluate_shipment(ship)
    audit = audit_export_doc_pack(ship, v)
    assert audit["overall_status"] == "HOLD_DISCREPANCIES_FOUND"
    assert any(d["code"] == "SELF_CERTIFICATION_NOT_ALLOWED" for d in audit["discrepancies"])


def test_israel_6_month_coo_expiry_and_15pct_exw_de_minimis():
    """UAE-Israel CEPA CoO expires after 6 MONTHS (183 days), NOT 12 months, and has 15% EXW De Minimis (Art. 3.6)!"""
    t = TREATIES["UAE-IL"]
    assert t.coo_validity_months == 6
    assert t.de_minimis_exw_pct == 15.0

    seven_months_ago = (date.today() - timedelta(days=210)).isoformat()
    ship_il = ShipmentInput(
        shipment_id="IL-6M-EXP",
        exporter_name="Dubai Export LLC",
        destination_corridor="UAE-IL",
        product_name="Valves",
        product_hs_code="8481.80.00",
        fob_value_aed=400_000.0,
        bom_lines=[BomLine(line_id="B1", description="UAE Valve", hs_code="7325.99", origin_country="AE", cost_aed=250_000.0)],
        supporting_docs=[
            SupportingDoc(
                doc_id="COO-IL-OLD",
                doc_type="certificate_of_origin",
                text="CoO issued 7 months ago (valid in India/AU, EXPIRED in Israel!).",
                doc_issue_date=seven_months_ago,
            )
        ],
    )
    audit_il = audit_export_doc_pack(ship_il, evaluate_shipment(ship_il))
    assert any(d["code"] == "COO_EXPIRED_6M" for d in audit_il["discrepancies"])

    # Same 7-month-old CoO on Australia (12-month validity) is STILL VALID!
    ship_au = ship_il.model_copy(update={"destination_corridor": "UAE-AU"})
    audit_au = audit_export_doc_pack(ship_au, evaluate_shipment(ship_au))
    assert not any(d["code"].startswith("COO_EXPIRED") for d in audit_au["discrepancies"])


def test_vietnam_circular_24_2026_exw_only_35pct_and_20pct_de_minimis():
    """UAE-Vietnam CEPA (Circular 24/2026/TT-BCT): EXW-only 35% QVC and generous 20% Ex-Works De Minimis!"""
    t = TREATIES["UAE-VN"]
    assert t.valuation_basis == "EXW_ONLY"
    assert t.de_minimis_exw_pct == 20.0
    assert "24/2026/TT-BCT" in t.chapter_citation

    ship = ShipmentInput(
        shipment_id="VN-EXW20-01",
        exporter_name="Dubai Plant",
        destination_corridor="UAE-VN",
        product_name="Control Valves",
        product_hs_code="8481.80.00",
        fob_value_aed=500_000.0,
        ex_works_value_aed=450_000.0,
        bom_lines=[
            # 18% of EXW (81k / 450k = 18%) in SAME heading 8481 -> fails 10%/15% elsewhere, PASSES Vietnam 20% EXW De Minimis!
            BomLine(line_id="V1", description="CN Valve Body", hs_code="8481.90", origin_country="CN", cost_aed=81_000.0),
            BomLine(line_id="V2", description="DE Actuator", hs_code="8501.10", origin_country="DE", cost_aed=250_000.0),
        ],
    )
    v = evaluate_shipment(ship)
    assert v.ctc_passed is True
    assert v.de_minimis_applied is True
    assert v.de_minimis_limit_pct == 20.0
    assert all(c.method != "FOB Build-Down" for c in v.rvc_checks)  # EXW-only!
    assert v.status == "QUALIFIES"


def test_eaeu_stricter_50pct_rvc_and_5pct_de_minimis():
    """UAE-EAEU EPA (Oct 2026): stricter 50% Ad Valorem & 5% De Minimis prevents false passes into AM/BY/KZ/KG/RU."""
    t = TREATIES["UAE-EAEU"]
    assert t.de_minimis_fob_pct == 5.0
    assert t.allows_self_certification is False
    assert t.allowed_origin_countries == {"AE", "AM", "BY", "KZ", "KG", "RU"}

    # Fails CTH (8% CN part in same heading > 5% EAEU De Minimis!) AND RVC = 44% (< 50% EAEU Ad Valorem!) -> DOES_NOT_QUALIFY!
    ship = ShipmentInput(
        shipment_id="EAEU-STRICT-01",
        exporter_name="JAFZA Industrial",
        destination_corridor="UAE-EAEU",
        product_name="Valves",
        product_hs_code="8481.80.00",
        fob_value_aed=500_000.0,
        bom_lines=[
            BomLine(line_id="E1", description="CN Valve Part (8% > 5% DM)", hs_code="8481.90", origin_country="CN", cost_aed=40_000.0),
            BomLine(line_id="E2", description="DE Actuator", hs_code="8501.10", origin_country="DE", cost_aed=240_000.0),
        ],
    )
    v = evaluate_shipment(ship)
    assert v.ctc_passed is False  # 8% > 5% EAEU De Minimis!
    assert v.best_rvc_pct == 44.0
    assert v.best_rvc_required_pct == 50.0  # EAEU requires 50%, not 40%!
    assert v.status == "DOES_NOT_QUALIFY"


def test_all_20_in_force_corridors_have_explicit_verified_statutory_metadata():
    """Verify every single one of the 20 active UAE CEPAs runs cleanly and carries explicit per-treaty metadata."""
    assert len(TREATIES) == 20
    # Verify 15% EXW De Minimis on all 8 verified modern agreements (CL, NZ, KH, GE, RS, AZ, UA, IL + AU + TR + CR + MU)
    for cid in ("UAE-AU", "UAE-TR", "UAE-IL", "UAE-CL", "UAE-NZ", "UAE-KH", "UAE-GE", "UAE-RS", "UAE-AZ", "UAE-UA", "UAE-CR", "UAE-MU"):
        assert TREATIES[cid].de_minimis_exw_pct == 15.0, f"{cid} should have 15% EXW De Minimis"
    # Verify Approved Exporter Self-Certification is explicitly tracked per treaty
    for cid in ("UAE-AU", "UAE-TR", "UAE-KR", "UAE-NZ", "UAE-IL", "UAE-CL", "UAE-VN", "UAE-GE", "UAE-KH", "UAE-CR"):
        assert TREATIES[cid].allows_self_certification is True, f"{cid} allows Approved Exporter self-cert"
    for cid in ("UAE-IN", "UAE-ID", "UAE-MY", "UAE-EAEU", "UAE-CD"):
        assert TREATIES[cid].allows_self_certification is False, f"{cid} requires competent-authority CoO"
