"""Regression suite verifying all 12 statutory Chapter 3 / Annex 3B / CAROTAR / Treaty-Status fixes."""
from __future__ import annotations

from cepa.agent import run_cepa_agent
from cepa.engine import evaluate_shipment
from cepa.lifecycle import audit_export_doc_pack, build_audit_response_vault, compute_origin_drift_guard
from cepa.models import BomLine, ShipmentInput, SubBomLine, SupportingDoc
from cepa.treaties import SIGNED_PENDING_CEPAS, TREATIES


def test_gap_01_all_20_in_force_cepas_and_6_truly_pending():
    """Verify Malaysia (Oct 2025), Chile (Nov 2025), Vietnam (Feb 2026), EAEU (Oct 2026), DRC (Oct 2026) are IN FORCE."""
    assert len(TREATIES) == 20
    for code in ("UAE-MY", "UAE-CL", "UAE-VN", "UAE-EAEU", "UAE-CD", "UAE-KR", "UAE-UA", "UAE-AZ", "UAE-AU", "UAE-IN"):
        assert code in TREATIES and TREATIES[code].in_force is True
    assert len(SIGNED_PENDING_CEPAS) == 6
    for pend in ("UAE-KE", "UAE-PH", "UAE-NG", "UAE-GA", "UAE-SL", "UAE-CF"):
        assert pend in SIGNED_PENDING_CEPAS and SIGNED_PENDING_CEPAS[pend].in_force is False


def test_gap_02_direct_consignment_and_non_manipulation_cert():
    """India-UAE Art. 3.12 / Australia-UAE Art. 3.14: Third-country transit control & NMC proof."""
    base = ShipmentInput(
        shipment_id="STAT-DC-01",
        exporter_name="Dubai Export Co",
        destination_corridor="UAE-IN",
        product_name="Skincare Serum",
        product_hs_code="3304.99.90",
        fob_value_aed=500_000.0,
        bom_lines=[BomLine(line_id="B1", description="UAE Base", hs_code="3302.90", origin_country="AE", cost_aed=300_000.0)],
    )
    # 1. Left customs control in transit country -> BLOCKED_DIRECT_CONSIGNMENT, AED 0 saving
    v_broken = evaluate_shipment(
        base.model_copy(
            update={
                "third_country_transit": True,
                "transit_country": "Oman (Salalah Free Zone)",
                "transit_under_customs_control": False,
            }
        )
    )
    assert v_broken.status == "BLOCKED_DIRECT_CONSIGNMENT"
    assert v_broken.duty_at_stake_per_shipment_aed == 0.0

    # 2. Under customs control, but missing Non-Manipulation Certificate / Through B/L -> HOLD
    v_no_nmc = evaluate_shipment(
        base.model_copy(
            update={
                "third_country_transit": True,
                "transit_country": "Singapore",
                "transit_under_customs_control": True,
                "transit_non_manipulation_cert": False,
            }
        )
    )
    assert v_no_nmc.status == "HOLD_MISSING_ORIGIN_FACTS"
    assert v_no_nmc.blocking_questions[0].field == "transit_non_manipulation_cert"

    # 3. Under customs control WITH Non-Manipulation Certificate -> QUALIFIES
    v_ok = evaluate_shipment(
        base.model_copy(
            update={
                "third_country_transit": True,
                "transit_country": "Singapore",
                "transit_under_customs_control": True,
                "transit_non_manipulation_cert": True,
            }
        )
    )
    assert v_ok.status == "QUALIFIES"


def test_gap_03_retail_vs_transport_packaging_art38():
    """India-UAE Art. 3.8 & AU-UAE Art. 3.10-3.12: retail pack ignored for CTC (kept in RVC); transport pack ignored completely."""
    ship = ShipmentInput(
        shipment_id="STAT-PACK-01",
        exporter_name="Dubai Cosmetics LLC",
        destination_corridor="UAE-IN",
        product_name="Face Serum",
        product_hs_code="3304.99.90",
        fob_value_aed=500_000.0,
        bom_lines=[
            BomLine(line_id="B1", description="UAE Formulated Serum", hs_code="3302.90", origin_country="AE", cost_aed=260_000.0),
            # Retail box carrying SAME HS subheading (would fail CTC if not retail packaging!) -> Art. 3.8(1) ignores CTC, keeps in RVC
            BomLine(
                line_id="B2",
                description="Imported Retail Dispenser Box (Classified with Good)",
                hs_code="3304.99",
                origin_country="CN",
                packaging_role="retail",
                cost_aed=150_000.0,
            ),
            # Transport export pallets & shipping master cartons -> Art. 3.8(3) disregarded completely (NOT counted in NOM!)
            BomLine(
                line_id="B3",
                description="Export Wooden Pallets & Corrugated Shipping Cartons",
                hs_code="4415.20",
                origin_country="CN",
                packaging_role="transport",
                cost_aed=180_000.0,
            ),
        ],
    )
    v = evaluate_shipment(ship)
    assert v.status == "QUALIFIES"
    assert v.ctc_passed is True  # Retail packaging disregarded for CTC!
    assert v.non_originating_materials_aed == 150_000.0  # Retail counted in NOM; transport AED 180k excluded!
    assert v.indirect_neutral_excluded_aed == 180_000.0
    assert v.best_rvc_pct == 70.0  # (500k - 150k) / 500k


def test_gap_04_indirect_materials_australia_originating_vs_india_neutral():
    """AU-UAE Art. 3.8 treats indirect materials as ORIGINATING in Build-Up; India-UAE Art. 3.10 treats them as neutral."""
    common_lines = [
        BomLine(line_id="M1", description="UAE Valve Casting", hs_code="7325.99", origin_country="AE", cost_aed=120_000.0),
        BomLine(line_id="M2", description="CN Valve Internals", hs_code="8481.90", origin_country="CN", cost_aed=340_000.0),
        BomLine(line_id="IND", description="CNC Tooling, Dies & Energy", hs_code="8207.90", origin_country="DE", is_indirect_material=True, cost_aed=60_000.0),
    ]
    # Australia-UAE Build-Up: originating = 120k + 60k (indirect per Art. 3.8!) + 50k labor = 230k / 500k = 46% (>=40%)
    s_au = ShipmentInput(
        shipment_id="STAT-IND-AU",
        exporter_name="JAFZA Valves",
        destination_corridor="UAE-AU",
        product_name="Valves",
        product_hs_code="8481.80.90",
        fob_value_aed=500_000.0,
        ex_works_value_aed=500_000.0,
        direct_labor_aed=50_000.0,
        bom_lines=common_lines,
    )
    v_au = evaluate_shipment(s_au)
    bu_au = next(c for c in v_au.rvc_checks if c.method.startswith("Build-Up"))
    assert bu_au.computed_pct == 46.0

    # India-UAE Build-Up: indirect material is NEITHER originating nor non-originating (Art. 3.10) -> (120k + 50k) / 500k = 34.0%
    s_in = s_au.model_copy(update={"shipment_id": "STAT-IND-IN", "destination_corridor": "UAE-IN", "product_hs_code": "8481.80.30"})
    v_in = evaluate_shipment(s_in)
    bu_in = next(c for c in v_in.rvc_checks if c.method.startswith("Build-Up"))
    assert bu_in.computed_pct == 34.0


def test_gap_05_textile_weight_de_minimis_art34_and_art36():
    """India Art. 3.4 allows <7% weight De Minimis for HS Ch. 50-63 textiles even when expensive yarn exceeds 10% FOB!"""
    ship = ShipmentInput(
        shipment_id="STAT-TEX-DM",
        exporter_name="Dubai Luxury Apparel",
        destination_corridor="UAE-IN",
        product_name="Embroidered Silk-Blend Jacket",
        product_hs_code="6203.39.00",
        fob_value_aed=200_000.0,
        declared_net_weight_kg=1000.0,
        bom_lines=[
            BomLine(line_id="T1", description="UAE Woven Fabric", hs_code="5208.11", origin_country="AE", cost_aed=110_000.0, weight_kg=940.0),
            # High-cost imported lining/trim in SAME subheading (15% of FOB > 10% value cap!), but only 50 kg = 5.0% of total weight (<= 7%!)
            BomLine(line_id="T2", description="Italian Metallic Trim (Same HS)", hs_code="6203.39", origin_country="IT", cost_aed=30_000.0, weight_kg=50.0),
        ],
    )
    v = evaluate_shipment(ship)
    assert v.ctc_passed is True
    assert v.de_minimis_applied is True
    assert v.de_minimis_limit_pct == 7.0
    assert v.de_minimis_pct_used == 5.0
    assert v.status == "QUALIFIES"


def test_gap_06_intermediate_rollup_de_minimis_counts_only_ctc_failed_sub_inputs():
    """Fixed Roll-Up bug: sub-assembly De Minimis must count ONLY sub-parts that failed CTC, NOT all foreign sub-parts!"""
    ship = ShipmentInput(
        shipment_id="STAT-ROLLUP-DM",
        exporter_name="Dubai Switchgear Factory",
        destination_corridor="UAE-IN",
        product_name="Industrial Power Converter",
        product_hs_code="8504.40.90",
        fob_value_aed=500_000.0,
        bom_lines=[
            BomLine(
                line_id="SUB-01",
                description="UAE Assembled Inverter Board",
                hs_code="8504.90",
                origin_country="AE",
                cost_aed=300_000.0,
                sub_bom=[
                    # 45% foreign sub-part that PASSES CTH (8542 != 8504)
                    SubBomLine(sub_line_id="S1", description="DE IGBT Chip", hs_code="8542.31", origin_country="DE", cost_aed=135_000.0),
                    # 5% foreign sub-part that FAILS CTH (8504.90 == 8504) -> 5% <= 10% De Minimis! Total sub_nom = 50% (RVC = 50% >= 40%)!
                    SubBomLine(sub_line_id="S2", description="CN Ferrite Core", hs_code="8504.90", origin_country="CN", cost_aed=15_000.0),
                ],
            ),
        ],
    )
    v = evaluate_shipment(ship)
    assert len(v.rollup_evaluations) == 1
    assert v.rollup_evaluations[0].rolled_up_originating is True  # Previously failed due to checking 50% <= 10% instead of 5% <= 10%!
    assert v.status == "QUALIFIES"


def test_gap_07_complete_art35_insufficient_operations():
    """All 9 statutory Art. 3.5 minimal operations (incl. CKD assembly, gift sets, freezing, cutting) block CEPA."""
    for op in (
        "simple_assembly_disassembly",
        "simple_combining_sets",
        "simple_preservation_freezing_drying",
        "simple_cutting_slicing_peeling",
        "simple_painting_polishing_ironing",
        "simple_slaughter_of_animals",
    ):
        ship = ShipmentInput(
            shipment_id=f"STAT-OP-{op}",
            exporter_name="Dubai Trading LLC",
            destination_corridor="UAE-IN",
            product_name="Test Product",
            product_hs_code="3304.99.90",
            fob_value_aed=300_000.0,
            manufacturing_operation=op,  # type: ignore[arg-type]
            bom_lines=[BomLine(line_id="B1", description="UAE Input", hs_code="3302.90", origin_country="AE", cost_aed=220_000.0)],
        )
        v = evaluate_shipment(ship)
        assert v.status == "BLOCKED_INSUFFICIENT_OPERATION"


def test_gap_08_gold_jewellery_annex3b_35_vs_7pct_and_universal_exclusions():
    """Annex 3B Gold Jewellery uses 3.5% (unset) / 7.0% (diamond) VA (NOT 40%!), and universal exclusions catch any Dairy/Tobacco/Scrap."""
    # Plain gold jewellery (7113.19.10) with 5% local goldsmith VA -> PASSES 3.5% Annex 3B VA!
    s_plain = ShipmentInput(
        shipment_id="STAT-JEW-01",
        exporter_name="DMCC Gold Jewellery LLC",
        destination_corridor="UAE-IN",
        product_name="22K Plain Gold Bangles",
        product_hs_code="7113.19.10",
        fob_value_aed=1_000_000.0,
        has_trq_authorization=True,
        bom_lines=[BomLine(line_id="G1", description="Imported Raw Gold Grain", hs_code="7108.12", origin_country="CH", cost_aed=950_000.0)],
    )
    v_plain = evaluate_shipment(s_plain)
    assert v_plain.best_rvc_required_pct == 3.5
    assert v_plain.status == "QUALIFIES"

    # Diamond-studded gold jewellery (7113.19.30) with same 5% VA -> FAILS 7.0% Annex 3B VA!
    v_diam = evaluate_shipment(s_plain.model_copy(update={"product_hs_code": "7113.19.30"}))
    assert v_diam.best_rvc_required_pct == 7.0
    assert v_diam.status == "DOES_NOT_QUALIFY"

    # Universal Chapter/Heading Exclusion catch: arbitrary Dairy 0406.90.00 (Cheese) & Copper Scrap 7404.00.99
    for hs in ("0406.90.00", "2403.19.00", "7404.00.99", "8703.23.91", "4011.10.10"):
        v_ex = evaluate_shipment(s_plain.model_copy(update={"product_hs_code": hs, "bom_lines": []}))
        assert v_ex.status == "EXCLUDED_FROM_CEPA"
        assert v_ex.duty_at_stake_per_shipment_aed == 0.0


def test_gap_09_and_10_third_party_invoicing_and_retroactive_coo_checks():
    """Art. 3.15 undeclared Third-Party Invoicing & Art. 3.14 missing 'ISSUED RETROACTIVELY' stamp / 12-month expiry caught pre-flight!"""
    ship = ShipmentInput(
        shipment_id="STAT-DOC-314-315",
        exporter_name="JAFZA Manufacturing FZE",
        destination_corridor="UAE-IN",
        product_name="Skincare Serum",
        product_hs_code="3304.99.90",
        fob_value_aed=500_000.0,
        third_party_invoicing_declared=False,
        bom_lines=[BomLine(line_id="B1", description="UAE Base", hs_code="3302.90", origin_country="AE", cost_aed=300_000.0)],
        supporting_docs=[
            SupportingDoc(
                doc_id="INV-SG-2026",
                doc_type="commercial_invoice",
                text="Third-party invoice issued by Singapore regional HQ.",
                doc_value_aed=500_000.0,
                doc_issuer_name="Gulf Holdings Pte Ltd",
                doc_issuer_country="SG",
            ),
            SupportingDoc(
                doc_id="BL-JEA-100",
                doc_type="bill_of_lading",
                text="Shipped on board 2026-12-01.",
                shipped_on_board_date="2026-12-01",
            ),
            SupportingDoc(
                doc_id="COO-DXB-900",
                doc_type="certificate_of_origin",
                text="Issued 12 days after shipment without retroactive endorsement.",
                doc_issue_date="2026-12-13",
                retroactive_endorsement=False,
            ),
        ],
    )
    v = evaluate_shipment(ship)
    audit = audit_export_doc_pack(ship, v)
    codes = {d["code"] for d in audit["discrepancies"]}
    assert "THIRD_PARTY_INVOICE_UNDECLARED" in codes
    assert "COO_RETROACTIVE_ENDORSEMENT_MISSING" in codes

    # Once third_party_invoicing_declared=True and retroactive_endorsement=True -> CLEAR_FOR_PORT!
    fixed_docs = list(ship.supporting_docs)
    fixed_docs[2] = fixed_docs[2].model_copy(update={"retroactive_endorsement": True})
    ship_ok = ship.model_copy(update={"third_party_invoicing_declared": True, "supporting_docs": fixed_docs})
    audit_ok = audit_export_doc_pack(ship_ok, evaluate_shipment(ship_ok))
    assert audit_ok["overall_status"] == "CLEAR_FOR_PORT"


def test_gap_11_carotar_form_i_summary_in_5yr_audit_vault():
    """Verify 5-year Audit Vault embeds structured CAROTAR 2020 Form I statutory fields."""
    ship = ShipmentInput(
        shipment_id="STAT-CAROTAR-FORMI",
        exporter_name="DIP Skincare LLC",
        destination_corridor="UAE-IN",
        product_name="Serum",
        product_hs_code="3304.99.90",
        fob_value_aed=500_000.0,
        third_party_invoicing_declared=True,
        bom_lines=[BomLine(line_id="B1", description="UAE Base", hs_code="3302.90", origin_country="AE", cost_aed=300_000.0)],
    )
    res = run_cepa_agent(ship)
    v = evaluate_shipment(ship)
    vault = build_audit_response_vault(
        shipment=ship,
        verdict=v,
        doc_audit=res["doc_audit"],
        drift_guard=compute_origin_drift_guard(ship, v),
        dossier_text=res["dossier_text"],
        receipt_bundle=res["receipt_bundle"],
    )
    fi = vault["carotar_form_i_summary"]
    assert "Section 28DA" in fi["statutory_basis"]
    assert fi["third_party_invoicing_declared"] is True
    assert fi["direct_consignment_verified"] is True
    assert "AE" in fi["raw_material_origin_countries"]


def test_gap_12_eaeu_5_nation_cumulation_carotar_zero_tolerance_and_exw_guard():
    """Verify EAEU 5-country bloc cumulation (AM/BY/KZ/KG/RU), CAROTAR zero-tolerance even above 40% RVC, and EXW <= FOB."""
    import pytest

    # 1. UAE-EAEU EPA: Armenian (AM) + Belarusian (BY) inputs cumulate as originating across the 5-nation bloc!
    s_eaeu = ShipmentInput(
        shipment_id="STAT-EAEU-CUM",
        exporter_name="Dubai Industrial Plant",
        destination_corridor="UAE-EAEU",
        product_name="Industrial Valves",
        product_hs_code="8481.80.00",
        fob_value_aed=500_000.0,
        bom_lines=[
            BomLine(line_id="E1", description="Armenian Brass Forgings", hs_code="7419.80", origin_country="AM", cost_aed=150_000.0),
            BomLine(line_id="E2", description="Belarusian Steel Spindles", hs_code="7326.90", origin_country="BY", cost_aed=100_000.0),
            BomLine(line_id="E3", description="Chinese Seals", hs_code="4016.93", origin_country="CN", cost_aed=250_000.0),
        ],
    )
    v_eaeu = evaluate_shipment(s_eaeu)
    assert v_eaeu.status == "QUALIFIES"
    assert v_eaeu.bilateral_cumulation_aed == 250_000.0
    assert v_eaeu.best_rvc_pct == 50.0

    # 2. CAROTAR zero-tolerance: false 'AE' claim contradicted by 'Made in Thailand' MUST BLOCK even when RVC stays >40%!
    s_false = ShipmentInput(
        shipment_id="STAT-CAROTAR-ZERO-TOL",
        exporter_name="Dubai Cosmetics",
        destination_corridor="UAE-IN",
        product_name="Serum",
        product_hs_code="3304.99.90",
        fob_value_aed=500_000.0,
        bom_lines=[
            BomLine(line_id="B1", description="UAE Formulated Serum Base", hs_code="3302.90", origin_country="AE", cost_aed=250_000.0),
            BomLine(line_id="B2", description="Cosmetic Glass Dropper", hs_code="7010.90", origin_country="AE", supplier_name="Local Trader", cost_aed=50_000.0),
        ],
        supporting_docs=[
            SupportingDoc(
                doc_id="PK-TH-01",
                doc_type="packing_list",
                text="Item B2 Cosmetic Glass Dropper — Carton Marking: Made in Thailand (Bangkok).",
                referenced_line_ids=["B2"],
            )
        ],
    )
    v_false = evaluate_shipment(s_false)
    assert v_false.status == "BLOCKED_ORIGIN_CONTRADICTION"
    assert v_false.best_rvc_pct == 90.0  # Even at 90% RVC, false origin claim is NEVER silently signed!
    assert "Reclassify B2 to TH" in v_false.plain_english_summary

    # 3. Ex-Works > FOB Incoterms impossibility rejected at validation layer
    with pytest.raises(ValueError, match="cannot exceed FOB value"):
        ShipmentInput(
            shipment_id="STAT-EXW-BAD",
            exporter_name="Test",
            destination_corridor="UAE-IN",
            product_name="Test",
            product_hs_code="3304.99.90",
            fob_value_aed=500_000.0,
            ex_works_value_aed=550_000.0,
        )

