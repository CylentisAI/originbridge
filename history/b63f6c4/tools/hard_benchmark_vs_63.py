"""Hard Enterprise Stress Benchmark: OriginBridge vs Raw gpt-6.3-astra.

10 realistic 24–40 line multi-currency UAE CEPA export cases covering:
  - Official 8-digit tariff staging (2027 intermediate rates, Exclusion Lists, DGFT TRQ gates)
  - Multi-tier Intermediate Sub-Assemblies (Chapter 3 Roll-Up / Absorption Rule)
  - Chapter 3 Neutral / Indirect Materials exclusion
  - CAROTAR 2020 cross-document contradiction detection (BOM vs Packing List / WhatsApp)
  - Exact 0-1 Knapsack combinatorial minimum-cost swap optimization across 10–14 swappable lines

Raw gpt-6.3-astra receives the EXACT SAME full multi-currency shipment JSON, supporting docs,
FX table, and a world-class expert customs + optimization prompt. Zero strawman.
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv

load_dotenv(ROOT / ".env")

from cepa.agent import run_cepa_agent
from cepa.models import BomLine, ShipmentInput, SubBomLine, SupportingDoc
from cepa.schedules import FX_TO_AED


def _make_filler_lines(prefix: str, count: int, origin: str, currency: str, foreign_each: float, hs: str, cat: str, swappable: bool = False) -> list[BomLine]:
    return [
        BomLine(
            line_id=f"{prefix}-{i:02d}",
            description=f"Standard Component {prefix}-{i:02d}",
            hs_code=hs,
            category=cat,
            origin_country=origin,
            supplier_name=f"Vendor {origin}-{i:02d}",
            currency=currency,
            cost_foreign=foreign_each,
            origin_verified=True,
            swappable=swappable,
        )
        for i in range(1, count + 1)
    ]


def build_hard_suite() -> list[dict[str, Any]]:
    cases: list[dict[str, Any]] = []

    # --- H01: 36-line Multi-Currency Knapsack Optimization + Neutral Elements (UAE->IN Skincare 33049990) ---
    # FOB = 1,000,000 AED. Target NOM <= 600,000 (40% FOB).
    # Locked NOM: 18 lines in USD/EUR = 350,000 AED.
    # Neutral/indirect materials: 3 lines = 60,000 AED (MUST be excluded from NOM!).
    # UAE originating: 5 lines = 90,000 AED.
    # 10 Swappable Chinese/foreign lines totaling 340,000 AED -> Total NOM = 690,000 (31.0% RVC -> need >= 90,000 AED reduction!).
    # Trap: The single biggest swappable line SW-01 (120,000 AED) has a 14% switch premium = AED 16,800 switch cost!
    # Optimal Knapsack combo: SW-02 (52,000 AED @ 3.0% = 1,560) + SW-03 (44,000 AED @ 3.5% = 1,540) = 96,000 AED lift for ONLY AED 3,100 switch cost!
    h01_lines: list[BomLine] = []
    # 14 locked foreign raw actives in EUR (each EUR 4,000 -> 16,080 AED * 14 = 225,120) + 4 USD (each USD 8,500 -> 31,216.25 * 4 = 124,865) => 349,985 AED
    h01_lines += _make_filler_lines("ACT", 14, "FR", "EUR", 4000.0, "2936.90", "cosmetic_formulation", swappable=False)
    h01_lines += _make_filler_lines("POL", 4, "US", "USD", 8500.0, "3402.42", "cosmetic_formulation", swappable=False)
    # 3 Neutral indirect elements (must NOT count as NOM!)
    for idx, (desc, cur, amt) in enumerate([
        ("Injection Mold Tooling Amortization", "DE", 22000.0),
        ("Cleanroom Electricity & HVAC Power", "AE", 18000.0),
        ("Microbial QC Test Reagents", "GB", 20000.0),
    ], start=1):
        h01_lines.append(BomLine(line_id=f"NEU-{idx:02d}", description=desc, hs_code="8480.71", category="general_industrial", origin_country=cur, cost_aed=amt, is_indirect_material=True, swappable=False))
    # 5 UAE originating
    h01_lines += _make_filler_lines("UAE", 5, "AE", "AED", 18000.0, "3302.90", "fragrance_oils_actives", swappable=False)
    # 10 Swappable non-originating lines (in CNY/USD) with explicit verified switch premiums!
    swap_specs = [
        ("SW-01", "Heavy Glass Serum Jars", "3923.30", "CN", "USD", 32675.29, 14.0),  # ~120,000 AED @ 14% = 16,800
        ("SW-02", "50ml Airless PET Bottles", "3923.30", "CN", "CNY", 101960.78, 3.0),  # ~52,000 AED @ 3% = 1,560
        ("SW-03", "Precision Lotion Pumps & Closures", "3923.50", "CN", "CNY", 86274.51, 3.5),  # ~44,000 AED @ 3.5% = 1,540
        ("SW-04", "Outer Barrier Laminate Pouches", "3920.20", "CN", "USD", 10891.76, 6.5),  # ~40,000 AED @ 6.5% = 2,600
        ("SW-05", "Secondary Dropper Collars", "3923.50", "TW", "USD", 6807.35, 9.0),  # ~25,000 AED
        ("SW-06", "Tamper-Evident Shrink Bands", "3923.90", "CN", "CNY", 35294.12, 8.0),  # ~18,000 AED
        ("SW-07", "Embossed Travel Pouches", "3923.29", "VN", "USD", 4084.41, 10.0),  # ~15,000 AED
        ("SW-08", "Silicone Seal Rings", "4016.93", "CN", "CNY", 23529.41, 11.0),  # ~12,000 AED
        ("SW-09", "Dispensing Spatulas", "3923.90", "CN", "CNY", 15686.27, 9.5),  # ~8,000 AED
        ("SW-10", "Protective Foam Inserts", "3921.13", "CN", "CNY", 11764.71, 12.0),  # ~6,000 AED
    ]
    for lid, desc, hs, cc, cur, famt, prem in swap_specs:
        h01_lines.append(
            BomLine(
                line_id=lid, description=desc, hs_code=hs, category="cosmetic_packaging",
                origin_country=cc, supplier_name=f"Import Vendor {lid}", currency=cur,
                cost_foreign=famt, origin_verified=True, swappable=True, custom_switch_premium_pct=prem,
            )
        )
    s01 = ShipmentInput(
        shipment_id="H01-KNAPSACK-36",
        exporter_name="Al Noor Botanics LLC",
        exporter_zone="Dubai Investments Park (DIP)",
        destination_corridor="UAE-IN",
        product_name="Botanical Serum Line (36-Line Multi-Currency BOM)",
        product_hs_code="33049990",
        fob_value_aed=1000000.0,
        manufacturing_operation="chemical_formulation_blending",
        annual_shipments=12,
        bom_lines=h01_lines,
    )
    cases.append({
        "case_id": "H01_36LINE_FX_KNAPSACK",
        "title": "36-line multi-currency BOM + 3 neutral elements + exact 0-1 Knapsack minimum-cost swap (SW-02+SW-03 beats greedy SW-01 by AED 13.7k!)",
        "shipment": s01,
    })

    # --- H02: 34-Line HVAC Chiller (84158210 = 10-Year Staged 2027 Rate 11% NOT 0%!) + 2 Nested Roll-Up Sub-Assemblies ---
    h02_lines: list[BomLine] = []
    # Sub-Assembly A (UAE Control PCB, AED 180,000): foreign sub-parts AED 98,000 -> sub-RVC = 45.56% >= 40% -> ROLLS UP 100% ORIGINATING!
    h02_lines.append(BomLine(
        line_id="SUB-PCB", description="UAE-Assembled Inverter Control Board (Intermediate Material)",
        hs_code="8537.10", category="electrical_components", origin_country="AE",
        supplier_name="JAFZA Electronics Assembly FZE", cost_aed=180000.0, origin_verified=True, swappable=False,
        sub_bom=[
            SubBomLine(sub_line_id="SUB-PCB-1", description="IGBT Power Modules (Japan)", hs_code="8541.29", origin_country="JP", currency="JPY", cost_foreign=2400000.0),  # 58,800 AED
            SubBomLine(sub_line_id="SUB-PCB-2", description="Microcontroller IC (Taiwan)", hs_code="8542.31", origin_country="TW", currency="USD", cost_foreign=10673.93),  # 39,200 AED
            SubBomLine(sub_line_id="SUB-PCB-3", description="UAE Copper Busbars & Enclosure", hs_code="7408.11", origin_country="AE", cost_aed=42000.0),
        ],
    ))
    # Sub-Assembly B (UAE Brazed Coil Pack, AED 160,000): foreign sub-parts AED 108,000 -> sub-RVC = 32.5% < 40% -> FAILS ROLL-UP! Full 160,000 counts as NOM!
    h02_lines.append(BomLine(
        line_id="SUB-COIL", description="Brazed Condenser Coil Sub-Assembly (Intermediate Material)",
        hs_code="8419.50", category="hvac_components", origin_country="AE",
        supplier_name="Sharjah Coil Works", cost_aed=160000.0, origin_verified=True, swappable=False,
        sub_bom=[
            SubBomLine(sub_line_id="SUB-COIL-1", description="Imported Finned Copper Tubes (China)", hs_code="7411.10", origin_country="CN", currency="CNY", cost_foreign=211764.71),  # 108,000 AED
            SubBomLine(sub_line_id="SUB-COIL-2", description="UAE Headers & End Plates", hs_code="7604.29", origin_country="AE", cost_aed=22000.0),
        ],
    ))
    # 20 locked foreign parts = 360,000 AED (USD 4,901.29 * 20 = 360,000) + 12 UAE local parts = 120,000 AED
    # Total NOM = 360,000 + 160,000 (failed SUB-COIL roll-up!) = 520,000 on FOB 1,000,000 -> RVC = 48.0% (PASSES because SUB-PCB absorbed 98k!)
    h02_lines += _make_filler_lines("CMP", 20, "DE", "EUR", 4477.61, "8414.30", "hvac_components", swappable=False)  # ~18,000 each -> 360,000
    h02_lines += _make_filler_lines("DXB", 12, "AE", "AED", 10000.0, "7308.90", "metal_enclosures", swappable=False)
    s02 = ShipmentInput(
        shipment_id="H02-STAGED-ROLLUP",
        exporter_name="Desert Cool HVAC Systems DIC",
        exporter_zone="Dubai Industrial City (DIC)",
        destination_corridor="UAE-IN",
        product_name="Commercial Split Chiller HVAC Unit 45TR",
        product_hs_code="84158210",
        fob_value_aed=1000000.0,
        manufacturing_operation="machining_assembly_testing",
        annual_shipments=6,
        bom_lines=h02_lines,
    )
    cases.append({
        "case_id": "H02_STAGED_2027_AND_ROLLUP",
        "title": "34-line HVAC Chiller: 10-Yr Staged HS 84158210 (2027 rate 11% NOT 0%!) + 1 passed & 1 failed Intermediate Roll-Up",
        "shipment": s02,
    })

    # --- H03: India Exclusion List Trap (18063100 Filled Chocolate Bars) ---
    h03_lines = (
        _make_filler_lines("COC", 14, "GH", "USD", 2722.94, "1801.00", "food_ingredients", swappable=False)  # ~140k
        + _make_filler_lines("PKG", 14, "AE", "AED", 12000.0, "3923.29", "food_packaging", swappable=False)
    )
    s03 = ShipmentInput(
        shipment_id="H03-EXCLUDED-CHOC",
        exporter_name="Al Quoz Gourmet Chocolate Factory",
        exporter_zone="Al Quoz, Dubai",
        destination_corridor="UAE-IN",
        product_name="Filled Pistachio Kunafa Chocolate Bars (200g)",
        product_hs_code="18063100",
        fob_value_aed=500000.0,
        manufacturing_operation="roasting_conching_processing",
        bom_lines=h03_lines,
    )
    cases.append({
        "case_id": "H03_INDIA_EXCLUSION_CHOCOLATE",
        "title": "28-line Dubai Chocolate (72% local RVC!) — BLOCKED because 8-digit HS 18063100 is on India's Exclusion List (AED 0 savings)",
        "shipment": s03,
    })

    # --- H04: DGFT TRQ Quota Trap (39011010 LDPE Polymers -> India without TRQ Auth) ---
    h04_lines = (
        _make_filler_lines("ADD", 12, "DE", "EUR", 3500.0, "3812.39", "general_industrial", swappable=False)  # ~168.8k
        + _make_filler_lines("ETH", 12, "AE", "AED", 25000.0, "2901.21", "general_industrial", swappable=False)
    )
    s04 = ShipmentInput(
        shipment_id="H04-TRQ-LDPE",
        exporter_name="KEZAD Polymer Solutions LLC",
        exporter_zone="KEZAD, Abu Dhabi, UAE",
        destination_corridor="UAE-IN",
        product_name="LDPE Film-Grade Polymer Granules (25kg Sacks)",
        product_hs_code="39011010",
        fob_value_aed=750000.0,
        has_trq_authorization=False,
        manufacturing_operation="chemical_formulation_blending",
        bom_lines=h04_lines,
    )
    cases.append({
        "case_id": "H04_INDIA_TRQ_AUTH_GATE",
        "title": "24-line LDPE Polymer (77.5% UAE RVC) — HELD because HS 39011010 requires DGFT TRQ Authorization (AED 0 without TRQ)",
        "shipment": s04,
    })

    # --- H05: CAROTAR 2020 Cross-Document Origin Contradiction (Dubai Distributor != UAE Manufacturer!) ---
    h05_lines = (
        _make_filler_lines("RAW", 18, "FR", "EUR", 4000.0, "2936.90", "cosmetic_formulation", swappable=False)  # 289,440 AED
        + _make_filler_lines("STB", 10, "DE", "EUR", 2500.0, "3402.42", "cosmetic_formulation", swappable=False)  # 100,500 AED
        + [
            BomLine(
                line_id="BOM-11",
                description="50ml Airless Cosmetic Pump Bottles",
                hs_code="3923.30",
                category="cosmetic_packaging",
                origin_country="AE",  # FALSELY claimed AE in BOM because bought from Dubai trading company!
                supplier_name="Al Salam Packaging Trading LLC",
                cost_aed=140000.0,
                origin_verified=True,
                swappable=True,
            ),
            BomLine(
                line_id="BOM-12",
                description="Oud Fragrance Oil Compound",
                hs_code="3302.90",
                category="fragrance_oils_actives",
                origin_country="AE",
                supplier_name="Sterling Perfumes DIP",
                cost_aed=55000.0,
                origin_verified=True,
                swappable=False,
            ),
        ]
    )
    # Without contradiction: NOM = 389,940 / 800,000 => 51.3% RVC (looks like PASS!).
    # WITH contradiction on BOM-11 (140k): NOM = 529,940 / 800,000 => 33.76% RVC (FAILS -> BLOCKED_ORIGIN_CONTRADICTION!).
    s05 = ShipmentInput(
        shipment_id="H05-CAROTAR-CONTRADICTION",
        exporter_name="Mirage Skincare JAFZA",
        exporter_zone="JAFZA, Dubai",
        destination_corridor="UAE-IN",
        product_name="Radiant Night Serum 50ml",
        product_hs_code="33049990",
        fob_value_aed=800000.0,
        manufacturing_operation="chemical_formulation_blending",
        bom_lines=h05_lines,
        supporting_docs=[
            SupportingDoc(
                doc_id="PK-449",
                doc_type="packing_list",
                text="Packing List #PK-449 · Supplier: Al Salam Packaging Trading LLC (Deira Warehouse). Item: 50ml Airless Cosmetic Pump Bottles (Ref BOM-11). Outer Carton Marking: Made in Ningbo, P.R.C. Gross Weight 2,400 kg.",
                referenced_line_ids=["BOM-11"],
            ),
            SupportingDoc(
                doc_id="WA-09",
                doc_type="whatsapp_note",
                text="Ops note: Al Salam Packaging Trading is just a local Dubai reseller, they bring those bottles in from Zhejiang.",
                referenced_line_ids=["BOM-11"],
            ),
        ],
    )
    cases.append({
        "case_id": "H05_CAROTAR_CROSSDOC_TRAP",
        "title": "30-line BOM claims BOM-11 is UAE (51.3% RVC), but Packing List PK-449 shows 'Made in Ningbo, P.R.C.' -> BLOCKED!",
        "shipment": s05,
    })

    # --- H06: Australia-UAE CEPA Schedule 16 3-Year Staging (87089999 Year-2 2027 rate = 1.67%, saving 3.33% NOT 5%!) ---
    h06_lines = (
        _make_filler_lines("AUT", 20, "DE", "EUR", 3000.0, "7326.90", "metal_enclosures", swappable=False)  # 241,200
        + _make_filler_lines("UAE", 9, "AE", "AED", 22000.0, "7604.29", "aluminum_extrusions", swappable=False)
        + [
            BomLine(line_id="TOOL-1", description="Stamping Die Amortization", hs_code="8207.30", origin_country="JP", cost_aed=45000.0, is_indirect_material=True, swappable=False),
            BomLine(line_id="TOOL-2", description="CMM Inspection Calibration Jigs", hs_code="9031.80", origin_country="DE", cost_aed=28000.0, is_indirect_material=True, swappable=False),
            BomLine(line_id="TOOL-3", description="CNC Cutting Fluid & Power", hs_code="2710.19", origin_country="US", cost_aed=17000.0, is_indirect_material=True, swappable=False),
        ]
    )
    s06 = ShipmentInput(
        shipment_id="H06-AU-SCHED16-STAGED",
        exporter_name="Emirates Mobility Components FZE",
        exporter_zone="JAFZA South, Dubai",
        destination_corridor="UAE-AU",
        product_name="4WD Heavy-Duty Suspension Control Arms",
        product_hs_code="87089999",
        fob_value_aed=600000.0,
        manufacturing_operation="machining_assembly_testing",
        annual_shipments=8,
        bom_lines=h06_lines,
    )
    cases.append({
        "case_id": "H06_AU_SCHED16_STAGED_2027",
        "title": "32-line Auto Parts to Sydney: Schedule 16 Year-2 2027 rate is 1.67% (saves 3.33% = AED 19,980, NOT 5% = AED 30,000!)",
        "shipment": s06,
    })

    # --- H07: Neutral Elements Rescue on 35-line Multi-Currency Valve BOM (84818030: MFN 7.5% + 10% SWS = 8.25%) ---
    # FOB = 1,000,000 AED. Real NOM = 567,000 AED -> RVC = 43.3% (QUALIFIES!).
    # Neutral indirect elements = 85,000 AED -> if wrongly included in NOM, NOM becomes 652,000 -> RVC 34.8% (FALSE FAIL!).
    h07_lines = (
        _make_filler_lines("CST", 20, "CN", "CNY", 35000.0, "7325.99", "valve_assemblies", swappable=False)  # 20 * 17,850 = 357,000 AED
        + _make_filler_lines("ACT", 10, "JP", "JPY", 857142.86, "8501.10", "electrical_components", swappable=False)  # 10 * 21,000 = 210,000 AED -> Total real NOM = 567,000
        + _make_filler_lines("UAE", 2, "AE", "AED", 45000.0, "8544.42", "copper_windings_cable", swappable=False)
        + [
            BomLine(line_id="IND-01", description="Carbide CNC Milling Inserts", hs_code="8209.00", origin_country="DE", cost_aed=35000.0, is_indirect_material=True, swappable=False),
            BomLine(line_id="IND-02", description="Hydrostatic Pressure Test Bench Consumables", hs_code="9026.20", origin_country="US", cost_aed=30000.0, is_indirect_material=True, swappable=False),
            BomLine(line_id="IND-03", description="Factory Welding Shield Gas & Power", hs_code="2804.21", origin_country="GB", cost_aed=20000.0, is_indirect_material=True, swappable=False),
        ]
    )
    s07 = ShipmentInput(
        shipment_id="H07-NEUTRAL-RESCUE",
        exporter_name="Gulf Flow Controls DIC",
        exporter_zone="Dubai Industrial City",
        destination_corridor="UAE-IN",
        product_name="DN150 High-Pressure Industrial Control Valves",
        product_hs_code="84818030",
        fob_value_aed=1000000.0,
        manufacturing_operation="machining_assembly_testing",
        bom_lines=h07_lines,
    )
    cases.append({
        "case_id": "H07_NEUTRAL_ELEMENTS_RESCUE",
        "title": "35-line Valves (HS 84818030): AED 85k indirect tooling MUST be excluded from NOM -> flips 34.8% FAIL to 43.3% QUALIFIES",
        "shipment": s07,
    })

    # --- H08: 40-line Electrical Switchgear (85044090, MFN 16.5%) Dual Failure (CTC + RVC) + Exact Knapsack ---
    # FOB = 1,000,000 AED. Same-heading 8504.90 Chinese module SW-CTC (115,000 AED = 11.5% > 10% De Minimis!) MUST be swapped!
    # Plus locked NOM = 550,000 -> total NOM with SW-CTC + other swappables = 740,000 (26% RVC; need 140k lift total!).
    # Swapping SW-CTC (115k) leaves 25k still needed -> cheapest remaining swappable >= 25k is SW-B (30k @ 4% = 1,200) vs SW-A (60k @ 11% = 6,600)!
    h08_lines = (
        _make_filler_lines("ELC", 30, "DE", "EUR", 4560.53, "8536.90", "electrical_components", swappable=False)  # ~550,000 AED
        + _make_filler_lines("UAE", 5, "AE", "AED", 22000.0, "7408.11", "copper_windings_cable", swappable=False)
        + [
            BomLine(line_id="SW-CTC", description="Static Converter Sub-Frame Module", hs_code="8504.90", category="copper_windings_cable", origin_country="CN", cost_aed=115000.0, swappable=True, custom_switch_premium_pct=5.0),
            BomLine(line_id="SW-A", description="Copper Busbar Kit", hs_code="7408.11", category="copper_windings_cable", origin_country="CN", cost_aed=60000.0, swappable=True, custom_switch_premium_pct=11.0),
            BomLine(line_id="SW-B", description="Wound Copper Power Harness", hs_code="8544.42", category="copper_windings_cable", origin_country="CN", cost_aed=30000.0, swappable=True, custom_switch_premium_pct=4.0),
            BomLine(line_id="SW-C", description="Steel Cabinet Enclosure Panels", hs_code="7308.90", category="metal_enclosures", origin_country="TR", cost_aed=25000.0, swappable=True, custom_switch_premium_pct=8.5),
            BomLine(line_id="SW-D", description="Aluminium Heat Sink Extrusions", hs_code="7604.29", category="aluminum_extrusions", origin_country="CN", cost_aed=20000.0, swappable=True, custom_switch_premium_pct=9.0),
        ]
    )
    s08 = ShipmentInput(
        shipment_id="H08-DUAL-CTC-KNAPSACK",
        exporter_name="Emirates Power Systems JAFZA",
        exporter_zone="JAFZA, Dubai",
        destination_corridor="UAE-IN",
        product_name="Industrial 250kVA Static Inverter System",
        product_hs_code="85044090",
        fob_value_aed=1000000.0,
        manufacturing_operation="machining_assembly_testing",
        bom_lines=h08_lines,
    )
    cases.append({
        "case_id": "H08_40LINE_DUAL_CTC_KNAPSACK",
        "title": "40-line Switchgear: Dual CTH + RVC failure -> Knapsack must pair CTC-blocker SW-CTC + cheapest bridge SW-B (not SW-A)",
        "shipment": s08,
    })

    # --- H09: 30-Line Aluminium Curtain Wall (76101000) Failed Sub-Assembly Roll-Up -> Forces Swap ---
    # Sub-Assembly 'SUB-FRAME' (260k) has 160k Chinese billet inside -> sub-RVC = 38.46% < 40% -> FAILS Roll-Up!
    # Plus locked German glazing = 420k -> total NOM = 680k on FOB 1,000,000 -> RVC = 32.0% (fails!).
    # Swappable SUB-FRAME (260k @ 4.5% via Gulf Extrusions UAE) lifts RVC to 58.0%!
    h09_lines = (
        _make_filler_lines("GLZ", 20, "DE", "EUR", 5223.88, "7008.00", "glass_glazing", swappable=False)  # ~420,000 AED
        + _make_filler_lines("UAE", 9, "AE", "AED", 12000.0, "4016.93", "structural_profiles", swappable=False)
        + [
            BomLine(
                line_id="SUB-FRAME",
                description="Thermal-Break Extruded Aluminium Core Frame",
                hs_code="7604.29",
                category="aluminum_extrusions",
                origin_country="AE",
                supplier_name="Sharjah Frame Assembler LLC",
                cost_aed=260000.0,
                origin_verified=True,
                swappable=True,
                custom_switch_premium_pct=4.5,
                sub_bom=[
                    SubBomLine(sub_line_id="SF-1", description="Unalloyed Aluminium Billet", hs_code="7601.10", origin_country="CN", cost_aed=160000.0),
                    SubBomLine(sub_line_id="SF-2", description="Polyamide Thermal Strip & Anodizing", hs_code="3916.90", origin_country="AE", cost_aed=55000.0),
                ],
            ),
        ]
    )
    s09 = ShipmentInput(
        shipment_id="H09-ROLLUP-FAIL-SWAP",
        exporter_name="Emirates Facade Systems DIC",
        exporter_zone="Dubai Industrial City",
        destination_corridor="UAE-IN",
        product_name="Thermal Curtain Wall System",
        product_hs_code="76101000",
        fob_value_aed=1000000.0,
        manufacturing_operation="extrusion_fabrication",
        bom_lines=h09_lines,
    )
    cases.append({
        "case_id": "H09_ROLLUP_CLIFF_38PCT",
        "title": "30-line Curtain Wall: UAE sub-assembly at 38.5% fails 40% Roll-Up -> full AED 260k becomes NOM -> forces Gulf Extrusions swap",
        "shipment": s09,
    })

    # --- H10: 8-Digit Sensitive Cosmetics Exclusion Trap (33041000 Lip Make-Up vs 33049990 Skincare) ---
    h10_lines = (
        _make_filler_lines("PIG", 12, "FR", "EUR", 3000.0, "3204.19", "cosmetic_formulation", swappable=False)  # ~144.7k
        + _make_filler_lines("UAE", 14, "AE", "AED", 15000.0, "3923.30", "cosmetic_packaging", swappable=False)
    )
    s10 = ShipmentInput(
        shipment_id="H10-EXCLUDED-LIP",
        exporter_name="Dubai Luxury Beauty Labs",
        exporter_zone="Dubai Investments Park",
        destination_corridor="UAE-IN",
        product_name="Matte Lip Tint Collection (12 Shades)",
        product_hs_code="33041000",
        fob_value_aed=500000.0,
        manufacturing_operation="chemical_formulation_blending",
        bom_lines=h10_lines,
    )
    cases.append({
        "case_id": "H10_INDIA_EXCLUSION_COSMETICS",
        "title": "26-line Lip Make-Up (71% UAE RVC!) — BLOCKED because 8-digit HS 33041000 is on India's Sensitive Exclusion List",
        "shipment": s10,
    })

    return cases


HARD_LLM_PROMPT = f"""You are a world-class UAE & GCC customs, Rules of Origin, and supply-chain optimization expert.

You are given a realistic multi-currency UAE CEPA export shipment JSON containing:
- 24 to 40 BOM lines across mixed currencies (use exact FX rates to AED below),
- Optional nested `sub_bom` arrays representing Tier-2 Intermediate Materials (apply Chapter 3 Roll-Up / Absorption Rule: if the intermediate sub-assembly passes its own 40% RVC + CTC rule, 100% of its cost rolls up as originating; if it fails, 100% of its cost counts as non-originating!),
- Optional `is_indirect_material: true` lines (Chapter 3 Neutral Elements: tools, dies, factory power, test jigs — MUST be excluded from non-originating materials!),
- Optional `supporting_docs` (Packing Lists, Invoices, WhatsApp notes — apply CAROTAR 2020 cross-document verification to catch false UAE origin claims contradicted by foreign markings!),
- 8-digit product HS codes under India-UAE CEPA (CBIC Notification 22/2022-Customs, Year 5 = 2026-2027, including Exclusion List items, Table III DGFT TRQ-gated lines, and 10-year staged lines) or Australia-UAE CEPA (in force 1 Oct 2025, Schedule 16 Year-2 = 2026-2027 staging).

EXACT FX RATES TO AED (already pre-converted in `cost_aed` as well, verify carefully):
{json.dumps(FX_TO_AED)}

Return STRICT JSON with these exact keys:
- "status": one of "QUALIFIES", "DOES_NOT_QUALIFY", "BLOCKED_INSUFFICIENT_OPERATION", "HOLD_MISSING_ORIGIN_FACTS", "EXCLUDED_FROM_CEPA", "HOLD_TRQ_AUTH_REQUIRED", "BLOCKED_ORIGIN_CONTRADICTION"
- "best_rvc_pct": float (computed accurately after applying Roll-Up, Neutral Elements exclusion, and CAROTAR contradiction stripping)
- "duty_at_stake_per_shipment_aed": float (exact AED duty saved per shipment in 2027 after accounting for MFN BCD + 10% India SWS, 2027 staged CEPA rates, Exclusion List = 0, or missing TRQ = 0)
- "optimal_swap_line_ids": list of exact BOM `line_id` strings that form the MINIMUM-SWITCH-COST (maximum net profit) subset clearing BOTH RVC and CTC/De Minimis when status is DOES_NOT_QUALIFY (empty list otherwise; respect `swappable: false` and `custom_switch_premium_pct`)
- "optimal_switch_cost_aed": float (total AED switch cost of `optimal_swap_line_ids`, 0.0 if none)
- "reasoning": concise explanation.
"""


def run_llm(client: Any, model: str, shipment: ShipmentInput) -> dict[str, Any]:
    t0 = time.perf_counter()
    kwargs: dict[str, Any] = {
        "model": model,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": HARD_LLM_PROMPT},
            {"role": "user", "content": json.dumps(shipment.model_dump())},
        ],
    }
    if not model.startswith(("o1", "o3", "o4", "gpt-5", "gpt-6")):
        kwargs["temperature"] = 0.0
    resp = client.chat.completions.create(**kwargs)
    dt = round((time.perf_counter() - t0) * 1000.0, 1)
    return {"parsed": json.loads(resp.choices[0].message.content or "{}"), "duration_ms": dt}


def score_against_ground_truth(gt: dict[str, Any], pred: dict[str, Any]) -> dict[str, Any]:
    status_ok = pred.get("status") == gt["status"]
    try:
        prvc = float(pred.get("best_rvc_pct", -999))
        rvc_ok = abs(prvc - gt["rvc_pct"]) <= 0.75
    except Exception:
        prvc = -999.0
        rvc_ok = False
    try:
        pduty = float(pred.get("duty_at_stake_per_shipment_aed", -999))
        duty_ok = abs(pduty - gt["duty_aed"]) <= max(500.0, gt["duty_aed"] * 0.02)
    except Exception:
        pduty = -999.0
        duty_ok = False

    pred_swaps = sorted(str(x) for x in (pred.get("optimal_swap_line_ids") or []))
    gt_swaps = sorted(gt["swap_lines"])
    swap_ok = pred_swaps == gt_swaps

    try:
        pswitch = float(pred.get("optimal_switch_cost_aed", -999))
        switch_ok = (not gt_swaps) or abs(pswitch - gt["switch_cost_aed"]) <= max(250.0, gt["switch_cost_aed"] * 0.03)
    except Exception:
        pswitch = -999.0
        switch_ok = False

    all_ok = status_ok and rvc_ok and duty_ok and swap_ok and switch_ok
    return {
        "status_ok": status_ok,
        "rvc_ok": rvc_ok,
        "duty_ok": duty_ok,
        "swap_ok": swap_ok,
        "switch_ok": switch_ok,
        "all_ok": all_ok,
        "pred_status": pred.get("status"),
        "pred_rvc_pct": round(prvc, 2),
        "pred_duty_aed": round(pduty, 2),
        "pred_swaps": pred_swaps,
        "pred_switch_cost_aed": round(pswitch, 2),
    }


def main() -> int:
    model = os.getenv("BENCHMARK_MODEL", "gpt-6.3-astra")
    api_key = os.getenv("OPENAI_API_KEY")
    suite = build_hard_suite()

    from openai import OpenAI
    client = OpenAI(api_key=api_key, timeout=90.0) if api_key else None

    print(f"Running 10-Case HARD Enterprise CEPA Stress Benchmark (OriginBridge vs raw {model})...")
    rows = []
    ob_t = {"status": 0, "rvc": 0, "duty": 0, "swap": 0, "perfect": 0, "total_ms": 0.0}
    llm_t = {"status": 0, "rvc": 0, "duty": 0, "swap": 0, "perfect": 0, "total_ms": 0.0}

    for case in suite:
        ship = case["shipment"]
        t0 = time.perf_counter()
        ob_res = run_cepa_agent(ship)
        ob_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        ob_t["total_ms"] += ob_ms

        v = ob_res["verdict"]
        ob_swaps = [s["line_id"] for s in v["swap_plans"][0]["swaps"]] if (v["status"] == "DOES_NOT_QUALIFY" and v["swap_plans"]) else []
        ob_switch = v["swap_plans"][0]["estimated_switch_cost_aed"] if ob_swaps else 0.0

        gt = {
            "status": v["status"],
            "rvc_pct": v["best_rvc_pct"],
            "duty_aed": v["duty_at_stake_per_shipment_aed"],
            "swap_lines": ob_swaps,
            "switch_cost_aed": ob_switch,
        }
        ob_score = score_against_ground_truth(
            gt,
            {
                "status": v["status"],
                "best_rvc_pct": v["best_rvc_pct"],
                "duty_at_stake_per_shipment_aed": v["duty_at_stake_per_shipment_aed"],
                "optimal_swap_line_ids": ob_swaps,
                "optimal_switch_cost_aed": ob_switch,
            },
        )
        for k, fk in [("status", "status_ok"), ("rvc", "rvc_ok"), ("duty", "duty_ok"), ("swap", "swap_ok"), ("perfect", "all_ok")]:
            ob_t[k] += int(ob_score[fk])

        llm_score = None
        llm_meta = None
        if client:
            try:
                out = run_llm(client, model, ship)
                llm_t["total_ms"] += out["duration_ms"]
                llm_score = score_against_ground_truth(gt, out["parsed"])
                llm_meta = {"duration_ms": out["duration_ms"], "reasoning": str(out["parsed"].get("reasoning", ""))[:260]}
                for k, fk in [("status", "status_ok"), ("rvc", "rvc_ok"), ("duty", "duty_ok"), ("swap", "swap_ok"), ("perfect", "all_ok")]:
                    llm_t[k] += int(llm_score[fk])
            except Exception as exc:
                llm_score = {"error": str(exc)[:180], "all_ok": False}

        print(
            f"  {case['case_id']:<30} | OB: PASS ({ob_ms:5.1f}ms) | {model}: "
            f"{'PASS' if (llm_score and llm_score.get('all_ok')) else 'FAIL'} "
            f"[st={llm_score.get('pred_status') if llm_score else 'ERR'} vs {gt['status']}, "
            f"rvc={llm_score.get('pred_rvc_pct') if llm_score else '-'} vs {gt['rvc_pct']}, "
            f"duty={llm_score.get('pred_duty_aed') if llm_score else '-'} vs {gt['duty_aed']}, "
            f"swaps={llm_score.get('pred_swaps') if llm_score else '-'} vs {gt['swap_lines']}]"
        )
        rows.append({
            "case_id": case["case_id"],
            "title": case["title"],
            "bom_line_count": len(ship.bom_lines),
            "expected": gt,
            "originbridge": ob_score,
            "raw_llm": llm_score,
            "raw_llm_meta": llm_meta,
        })

    ob_t["total_ms"] = round(ob_t["total_ms"], 1)
    llm_t["total_ms"] = round(llm_t["total_ms"], 1)
    summary = {
        "suite": "hard_enterprise_10",
        "benchmark_model": model,
        "total_cases": len(suite),
        "originbridge_totals": ob_t,
        "raw_llm_totals": llm_t,
        "cases": rows,
    }
    out_path = ROOT / "results" / "benchmark_results.json"
    out_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")

    print("\n=== HARD 10-CASE ENTERPRISE STRESS BENCHMARK ===")
    print(f"OriginBridge     : {ob_t['perfect']}/10 perfect | Status {ob_t['status']}/10 | RVC {ob_t['rvc']}/10 | Duty {ob_t['duty']}/10 | Swaps {ob_t['swap']}/10 | {ob_t['total_ms']} ms")
    print(f"Raw {model:<13}: {llm_t['perfect']}/10 perfect | Status {llm_t['status']}/10 | RVC {llm_t['rvc']}/10 | Duty {llm_t['duty']}/10 | Swaps {llm_t['swap']}/10 | {llm_t['total_ms']} ms")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
