"""Official 8-Digit UAE CEPA Tariff Staging, Exclusion Lists, TRQ Gates & FX Rates.

Anchors tariff lookups to specific 8-digit ITC(HS) / Australian Working Tariff codes:
  - UAE-India CEPA: CBIC Notification No. 22/2022-Customs (as amended through Year 5, 2026-2027)
    including immediate/5-year 0% lines, 7/10-year intermediate 2027 staged rates,
    Table III DGFT TRQ-gated lines, and India's 1,157-line Exclusion List.
  - Australia-UAE CEPA: Customs Tariff Act 1995 Schedule 16 (in force 1 Oct 2025;
    Year 2 = 2026-2027 staging vs immediate Free lines).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal


TariffTreatment = Literal["STANDARD_PREF", "STAGED_2027", "TRQ_REQUIRED", "EXCLUDED"]


@dataclass(frozen=True)
class TariffLine8:
    corridor: str
    hs8: str
    description: str
    mfn_bcd_pct: float
    surcharge_on_bcd_pct: float
    cepa_2027_pct: float
    treatment: TariffTreatment
    staging_label: str
    source_citation: str
    compliance_warning: str = ""
    mfn_aidc_pct: float = 0.0
    cepa_aidc_pct: float = 0.0


# Fixed auditable FX table to AED (AED is pegged to USD at 3.6725; others are indicative Q4 2026 reference rates)
FX_TO_AED: dict[str, float] = {
    "AED": 1.0,
    "USD": 3.6725,
    "EUR": 4.02,
    "CNY": 0.51,
    "RMB": 0.51,
    "INR": 0.044,
    "GBP": 4.68,
    "AUD": 2.42,
    "JPY": 0.0245,
    "CHF": 4.18,
    "KRW": 0.0027,
    "TRY": 0.105,
    "IDR": 0.00023,
    "MYR": 0.83,
    "VND": 0.000145,
    "CLP": 0.0038,
    "NZD": 2.15,
    "JOD": 5.18,
    "SGD": 2.74,
    "SAR": 0.98,
    "KZT": 0.0074,
}


TARIFF_8DIGIT: dict[tuple[str, str], TariffLine8] = {
    # --- UAE -> INDIA (Year 5 = 2026/2027 under CBIC Notification 22/2022-Customs) ---
    ("UAE-IN", "33049990"): TariffLine8(
        corridor="UAE-IN",
        hs8="33049990",
        description="Skincare serums & beauty preparations (Other)",
        mfn_bcd_pct=20.0,
        surcharge_on_bcd_pct=10.0,
        cepa_2027_pct=0.0,
        treatment="STANDARD_PREF",
        staging_label="Year-5 Matured (0% CEPA)",
        source_citation="India-UAE CEPA Annex 2A / Notification 22/2022-Customs (ITC-HS 33049990)",
    ),
    ("UAE-IN", "33041000"): TariffLine8(
        corridor="UAE-IN",
        hs8="33041000",
        description="Lip make-up preparations (India Sensitive Exclusion Line)",
        mfn_bcd_pct=20.0,
        surcharge_on_bcd_pct=10.0,
        cepa_2027_pct=20.0,
        treatment="EXCLUDED",
        staging_label="Exclusion List (No CEPA Concession)",
        source_citation="India-UAE CEPA Annex 2A Exclusion List (Sensitive Cosmetics)",
        compliance_warning="HS 33041000 is on India's CEPA Exclusion List. Preferential 0% claim is NOT permitted; full 22% MFN+SWS applies.",
    ),
    ("UAE-IN", "84818030"): TariffLine8(
        corridor="UAE-IN",
        hs8="84818030",
        description="Industrial valves (pipes, boilers, HVAC flow control)",
        mfn_bcd_pct=7.5,
        surcharge_on_bcd_pct=10.0,
        cepa_2027_pct=0.0,
        treatment="STANDARD_PREF",
        staging_label="Year-5 Matured (0% CEPA)",
        source_citation="India-UAE CEPA Annex 2A / Notification 22/2022-Customs (ITC-HS 84818030: MFN 7.5% + 10% SWS = 8.25%)",
    ),
    ("UAE-IN", "84813000"): TariffLine8(
        corridor="UAE-IN",
        hs8="84813000",
        description="Check (non-return) valves",
        mfn_bcd_pct=7.5,
        surcharge_on_bcd_pct=10.0,
        cepa_2027_pct=0.0,
        treatment="STANDARD_PREF",
        staging_label="Year-5 Matured (0% CEPA)",
        source_citation="India-UAE CEPA Annex 2A / Notification 22/2022-Customs (ITC-HS 84813000: MFN 7.5% + 10% SWS = 8.25%)",
    ),
    ("UAE-IN", "84158210"): TariffLine8(
        corridor="UAE-IN",
        hs8="84158210",
        description="Commercial split/chiller air conditioning units (10-Year Staged Line)",
        mfn_bcd_pct=20.0,
        surcharge_on_bcd_pct=10.0,
        cepa_2027_pct=10.0,
        treatment="STAGED_2027",
        staging_label="10-Year Linear Phase-Out (Year-5 2027 Rate = 10% BCD + 10% SWS = 11%, NOT 0%)",
        source_citation="India-UAE CEPA Annex 2A (10-Year Staging Track E10: 50% cut in Year 5 = 10% BCD; 0% in 2032)",
        compliance_warning="Staged line: Year-5 (2026-2027) preferential BCD is 10.0% (+10% SWS = 11.0%), saving 11.0% vs 22.0% MFN — do NOT file as 0%.",
    ),
    ("UAE-IN", "85044090"): TariffLine8(
        corridor="UAE-IN",
        hs8="85044090",
        description="Static converters, power inverters & industrial UPS modules",
        mfn_bcd_pct=15.0,
        surcharge_on_bcd_pct=10.0,
        cepa_2027_pct=0.0,
        treatment="STANDARD_PREF",
        staging_label="Year-5 Matured (0% CEPA)",
        source_citation="India-UAE CEPA Annex 2A / Notification 22/2022-Customs (ITC-HS 85044090: MFN 15% + 10% SWS = 16.5%)",
    ),
    ("UAE-IN", "76101000"): TariffLine8(
        corridor="UAE-IN",
        hs8="76101000",
        description="Aluminium doors, windows, curtain wall frames",
        mfn_bcd_pct=10.0,
        surcharge_on_bcd_pct=10.0,
        cepa_2027_pct=0.0,
        treatment="STANDARD_PREF",
        staging_label="Year-5 Matured (0% CEPA)",
        source_citation="India-UAE CEPA Annex 2A / Notification 22/2022-Customs (ITC-HS 76101000: MFN 10% + 10% SWS = 11%)",
    ),
    ("UAE-IN", "76020010"): TariffLine8(
        corridor="UAE-IN",
        hs8="76020010",
        description="Aluminium waste and scrap (India Exclusion List)",
        mfn_bcd_pct=2.5,
        surcharge_on_bcd_pct=10.0,
        cepa_2027_pct=2.5,
        treatment="EXCLUDED",
        staging_label="Exclusion List (No CEPA Concession)",
        source_citation="India-UAE CEPA Annex 2A Exclusion List (Aluminium & Copper Scrap Excluded)",
        compliance_warning="Aluminium scrap (HS 76020010) is excluded from India-UAE CEPA concessions.",
    ),
    ("UAE-IN", "18063100"): TariffLine8(
        corridor="UAE-IN",
        hs8="18063100",
        description="Filled chocolate bars & blocks (India Exclusion List)",
        mfn_bcd_pct=30.0,
        surcharge_on_bcd_pct=10.0,
        cepa_2027_pct=30.0,
        treatment="EXCLUDED",
        staging_label="Exclusion List (No CEPA Concession)",
        source_citation="India-UAE CEPA Annex 2A Exclusion List (Sensitive Cocoa/Confectionery Lines)",
        compliance_warning="HS 18063100 is on India's Exclusion List. Even if origin rules pass, preferential tariff = MFN (33% effective); zero duty savings.",
    ),
    ("UAE-IN", "04022100"): TariffLine8(
        corridor="UAE-IN",
        hs8="04022100",
        description="Whole milk powder (India Dairy Exclusion List)",
        mfn_bcd_pct=60.0,
        surcharge_on_bcd_pct=10.0,
        cepa_2027_pct=60.0,
        treatment="EXCLUDED",
        staging_label="Exclusion List (Dairy Fully Excluded)",
        source_citation="India-UAE CEPA Annex 2A Exclusion List (Dairy Sector Carve-Out)",
        compliance_warning="Dairy products (Chapter 04) are completely excluded from India-UAE CEPA tariff concessions.",
    ),
    ("UAE-IN", "39011010"): TariffLine8(
        corridor="UAE-IN",
        hs8="39011010",
        description="Linear Low-Density Polyethylene (LDPE) polymers (TRQ-Gated)",
        mfn_bcd_pct=7.5,
        surcharge_on_bcd_pct=10.0,
        cepa_2027_pct=0.0,
        treatment="TRQ_REQUIRED",
        staging_label="Table III TRQ Quota (Requires Pre-Import DGFT TRQ Authorization)",
        source_citation="India-UAE CEPA Notification 22/2022-Customs Table III (LDPE Petrochemical TRQ)",
        compliance_warning="TRQ-GATED: Concessional 0% rate applies ONLY with an active DGFT TRQ Authorization; out-of-quota shipments pay full 8.25% MFN+SWS.",
    ),
    ("UAE-IN", "27101221"): TariffLine8(
        corridor="UAE-IN",
        hs8="27101221",
        description="Light Naphtha (Petrochemical Feedstock — Sl. No. 1619)",
        mfn_bcd_pct=2.5,
        surcharge_on_bcd_pct=10.0,
        cepa_2027_pct=0.0,
        treatment="STANDARD_PREF",
        staging_label="Immediate 0% Nil BCD (Notification 22/2022-Customs Sl. No. 1619)",
        source_citation=(
            "India-UAE CEPA Notification 22/2022-Customs Sl. No. 1619 (MFN 2.5% BCD + 10% SWS = 2.75% vs 0% CEPA; "
            "verified against CESTAT Kolkata Final Order No. 75939/2026 — M/s. Haldia Petrochemicals Ltd.)"
        ),
    ),
    ("UAE-IN", "71081200"): TariffLine8(
        corridor="UAE-IN",
        hs8="71081200",
        description="Non-Monetary Unwrought Gold Bullion (Excl. Dore — Table III TRQ)",
        mfn_bcd_pct=10.0,
        surcharge_on_bcd_pct=0.0,
        cepa_2027_pct=10.0,
        mfn_aidc_pct=5.0,
        cepa_aidc_pct=4.0,
        treatment="TRQ_REQUIRED",
        staging_label="Table III Sl. No. 12 Gold TRQ (180t/yr via DGFT / IIBX GIFT City: 14.0% TRQ vs 15.0% MFN)",
        source_citation=(
            "Notification 22/2022-Customs Table III Sl. No. 12 as amended by 15/2026 & 18/2026-Customs (eff. 13 May 2026: "
            "10% BCD + 4% AIDC = 14% TRQ vs 10% BCD + 5% AIDC = 15% MFN; Gujarat HC SCA 9206/2025 — Tikka Jewellers)"
        ),
        compliance_warning=(
            "TRQ-GATED: Requires active DGFT TRQ Authorization & IIBX/nominated agency channel (1% margin only, NOT 0%). "
            "Without TRQ authorization, full 15.0% MFN (10% BCD + 5% AIDC) applies."
        ),
    ),
    ("UAE-IN", "71101110"): TariffLine8(
        corridor="UAE-IN",
        hs8="71101110",
        description="Platinum Unwrought / Bars & Alloys (DGFT Restricted — >=99% Purity Rule)",
        mfn_bcd_pct=10.0,
        surcharge_on_bcd_pct=10.0,
        cepa_2027_pct=5.0,
        treatment="TRQ_REQUIRED",
        staging_label="DGFT Restricted Import Policy (Free ONLY for >=99% Platinum Purity & <1% Gold)",
        source_citation=(
            "DGFT Notification No. 60/2024-25 (5 Mar 2025) & Notification No. 18/2025-26 (Jun 2025) "
            "restricting ITC(HS) 71101110/71101120/71101900 gold-blended alloy tariff arbitrage under India-UAE CEPA"
        ),
        compliance_warning=(
            "RESTRICTED POLICY GATE: Imports under 71101110 are Restricted unless assay proves >=99% pure platinum (<1% gold) "
            "OR explicit DGFT Import Authorization is held. Gold-blended alloys cannot bypass HS 7108 gold TRQs."
        ),
    ),
    ("UAE-IN", "71101120"): TariffLine8(
        corridor="UAE-IN",
        hs8="71101120",
        description="Platinum Powder & Alloys (DGFT Restricted — >=99% Purity Rule)",
        mfn_bcd_pct=10.0,
        surcharge_on_bcd_pct=10.0,
        cepa_2027_pct=5.0,
        treatment="TRQ_REQUIRED",
        staging_label="DGFT Restricted Import Policy (Free ONLY for >=99% Platinum Purity & <1% Gold)",
        source_citation="DGFT Notification No. 60/2024-25 (5 Mar 2025) & No. 18/2025-26 (Jun 2025)",
        compliance_warning=(
            "RESTRICTED POLICY GATE: Requires >=99% platinum purity assay (<1% gold) or explicit DGFT Import Authorization."
        ),
    ),
    ("UAE-IN", "71101900"): TariffLine8(
        corridor="UAE-IN",
        hs8="71101900",
        description="Other Platinum Alloys / Semi-Manufactured (DGFT Restricted — >=99% Purity Rule)",
        mfn_bcd_pct=10.0,
        surcharge_on_bcd_pct=10.0,
        cepa_2027_pct=5.0,
        treatment="TRQ_REQUIRED",
        staging_label="DGFT Restricted Import Policy (Free ONLY for >=99% Platinum Purity & <1% Gold)",
        source_citation="DGFT Notification No. 60/2024-25 (5 Mar 2025) & No. 18/2025-26 (Jun 2025)",
        compliance_warning=(
            "RESTRICTED POLICY GATE: Requires >=99% platinum purity assay (<1% gold) or explicit DGFT Import Authorization."
        ),
    ),
    ("UAE-IN", "74081190"): TariffLine8(
        corridor="UAE-IN",
        hs8="74081190",
        description="Refined Copper Wire (>6mm cross-section — Table III TRQ)",
        mfn_bcd_pct=5.0,
        surcharge_on_bcd_pct=10.0,
        cepa_2027_pct=0.0,
        treatment="TRQ_REQUIRED",
        staging_label="Table III Copper Wire TRQ (Requires Active DGFT IMS TRQ Authorization)",
        source_citation="India-UAE CEPA Notification 22/2022-Customs Table III (Refined Copper Wire TRQ: 5% MFN + 10% SWS = 5.5%)",
        compliance_warning="TRQ-GATED: Concessional in-quota rate applies ONLY with an active DGFT TRQ Authorization; out-of-quota imports pay 5.5% MFN+SWS.",
    ),
    ("UAE-IN", "20081920"): TariffLine8(
        corridor="UAE-IN",
        hs8="20081920",
        description="Roasted Areca / Betel Nuts (Sensitive Agricultural Exclusion & DGFT MIP)",
        mfn_bcd_pct=30.0,
        surcharge_on_bcd_pct=10.0,
        cepa_2027_pct=30.0,
        treatment="EXCLUDED",
        staging_label="Sensitive Agricultural Exclusion & DGFT Minimum Import Price (Rs. 351/kg MIP)",
        source_citation=(
            "CAAR Mumbai Ruling CAAR/MUM/ARC/44/2022 & Madras HC CMA 600/2023 (Shahnaz Commodities — roasted areca "
            "classified under 2008 19 20); India sensitive agricultural exclusion & DGFT MIP restriction"
        ),
        compliance_warning=(
            "EXCLUDED & MIP-PROHIBITED: Even though genuine thermal roasting achieves Chapter 20 classification (2008 19 20), "
            "areca nuts are excluded from India-UAE CEPA concessions and subject to DGFT Minimum Import Price (Rs. 351/kg)."
        ),
    ),
    ("UAE-IN", "71131910"): TariffLine8(
        corridor="UAE-IN",
        hs8="71131910",
        description="Plain / Unset Gold Jewellery (Annex 3B 3.5% VA · TRQ-Gated)",
        mfn_bcd_pct=20.0,
        surcharge_on_bcd_pct=10.0,
        cepa_2027_pct=15.0,
        treatment="TRQ_REQUIRED",
        staging_label="Gold Jewellery TRQ (Post-Feb 2025 20% MFN BCD vs In-Quota 15% Floor; 3.5% Annex 3B VA)",
        source_citation="India-UAE CEPA Notification 22/2022-Customs & Annex 3B (Ex 7113: Unset Gold Jewellery = 3.5% VA; TRQ via DGFT/IIBX)",
        compliance_warning="TRQ-GATED: Requires active DGFT/IIBX TRQ Authorization. Out-of-quota shipments pay full 22.0% effective MFN.",
    ),
    ("UAE-IN", "71131920"): TariffLine8(
        corridor="UAE-IN",
        hs8="71131920",
        description="Gold Jewellery Set with Pearls / Coloured Stones (Annex 3B 6% VA · TRQ-Gated)",
        mfn_bcd_pct=20.0,
        surcharge_on_bcd_pct=10.0,
        cepa_2027_pct=15.0,
        treatment="TRQ_REQUIRED",
        staging_label="Gold Jewellery TRQ (6.0% Annex 3B VA; DGFT/IIBX TRQ Required)",
        source_citation="India-UAE CEPA Notification 22/2022-Customs & Annex 3B (Ex 7113: Pearls/Stones = 6.0% VA)",
        compliance_warning="TRQ-GATED: Requires active DGFT/IIBX TRQ Authorization.",
    ),
    ("UAE-IN", "71131930"): TariffLine8(
        corridor="UAE-IN",
        hs8="71131930",
        description="Gold Jewellery Set with Diamonds (Annex 3B 7% VA · TRQ-Gated)",
        mfn_bcd_pct=20.0,
        surcharge_on_bcd_pct=10.0,
        cepa_2027_pct=15.0,
        treatment="TRQ_REQUIRED",
        staging_label="Gold Jewellery TRQ (7.0% Annex 3B VA; DGFT/IIBX TRQ Required)",
        source_citation="India-UAE CEPA Notification 22/2022-Customs & Annex 3B (Ex 7113: Diamond-Studded = 7.0% VA)",
        compliance_warning="TRQ-GATED: Requires active DGFT/IIBX TRQ Authorization.",
    ),
    ("UAE-IN", "74040012"): TariffLine8(
        corridor="UAE-IN",
        hs8="74040012",
        description="Copper Waste and Scrap (India Exclusion List)",
        mfn_bcd_pct=2.5,
        surcharge_on_bcd_pct=10.0,
        cepa_2027_pct=2.5,
        treatment="EXCLUDED",
        staging_label="Exclusion List (Copper Scrap Excluded)",
        source_citation="India-UAE CEPA Annex 2A Exclusion List (Non-Ferrous Metal Scrap Carve-Out)",
        compliance_warning="Copper waste and scrap (Heading 7404) are completely excluded from India-UAE CEPA tariff concessions.",
    ),
    ("UAE-IN", "40111010"): TariffLine8(
        corridor="UAE-IN",
        hs8="40111010",
        description="New Pneumatic Rubber Tyres for Motor Cars (India Exclusion List)",
        mfn_bcd_pct=15.0,
        surcharge_on_bcd_pct=10.0,
        cepa_2027_pct=15.0,
        treatment="EXCLUDED",
        staging_label="Exclusion List (Rubber & Tyres Excluded)",
        source_citation="India-UAE CEPA Annex 2A Exclusion List (Natural Rubber & Pneumatic Tyres)",
        compliance_warning="Pneumatic tyres (40111010) are on India's CEPA Exclusion List; zero preferential tariff saving.",
    ),
    ("UAE-IN", "87032391"): TariffLine8(
        corridor="UAE-IN",
        hs8="87032391",
        description="Completely Built-Up (CBU) Passenger Motor Cars (India Exclusion List)",
        mfn_bcd_pct=70.0,
        surcharge_on_bcd_pct=10.0,
        cepa_2027_pct=70.0,
        treatment="EXCLUDED",
        staging_label="Exclusion List (CBU Automobiles Excluded)",
        source_citation="India-UAE CEPA Annex 2A Exclusion List (Passenger Vehicles Carve-Out)",
        compliance_warning="Finished passenger cars (8703) are excluded from India-UAE CEPA concessions.",
    ),
    ("UAE-IN", "17019990"): TariffLine8(
        corridor="UAE-IN",
        hs8="17019990",
        description="Refined Cane / Beet Sugar (India Agricultural Exclusion List)",
        mfn_bcd_pct=100.0,
        surcharge_on_bcd_pct=10.0,
        cepa_2027_pct=100.0,
        treatment="EXCLUDED",
        staging_label="Exclusion List (Sugar Sector Excluded)",
        source_citation="India-UAE CEPA Annex 2A Exclusion List (Sugar Carve-Out)",
        compliance_warning="Refined sugar (1701) is completely excluded from India-UAE CEPA tariff concessions.",
    ),
    ("UAE-IN", "10063010"): TariffLine8(
        corridor="UAE-IN",
        hs8="10063010",
        description="Parboiled / Milled Rice (India Cereals Exclusion List)",
        mfn_bcd_pct=70.0,
        surcharge_on_bcd_pct=10.0,
        cepa_2027_pct=70.0,
        treatment="EXCLUDED",
        staging_label="Exclusion List (Cereals & Rice Excluded)",
        source_citation="India-UAE CEPA Annex 2A Exclusion List (Basic Agricultural Staples)",
        compliance_warning="Rice and basic cereals (Chapter 10) are excluded from India-UAE CEPA concessions.",
    ),
    ("UAE-IN", "24022090"): TariffLine8(
        corridor="UAE-IN",
        hs8="24022090",
        description="Cigarettes Containing Tobacco (India Tobacco Exclusion List)",
        mfn_bcd_pct=30.0,
        surcharge_on_bcd_pct=10.0,
        cepa_2027_pct=30.0,
        treatment="EXCLUDED",
        staging_label="Exclusion List (Chapter 24 Tobacco Fully Excluded)",
        source_citation="India-UAE CEPA Annex 2A Exclusion List (Tobacco Carve-Out)",
        compliance_warning="All Chapter 24 tobacco products are excluded from India-UAE CEPA tariff concessions.",
    ),
    ("UAE-IN", "85287219"): TariffLine8(
        corridor="UAE-IN",
        hs8="85287219",
        description="Colour Television Receivers (India Sensitive Electronics Exclusion)",
        mfn_bcd_pct=20.0,
        surcharge_on_bcd_pct=10.0,
        cepa_2027_pct=20.0,
        treatment="EXCLUDED",
        staging_label="Exclusion List (TVs & Picture Tubes Excluded)",
        source_citation="India-UAE CEPA Annex 2A Exclusion List (Sensitive Consumer Electronics)",
        compliance_warning="Television sets (8528) are excluded from India-UAE CEPA tariff concessions.",
    ),
    # --- UAE -> AUSTRALIA (In force 1 Oct 2025; Schedule 16 Year 2 = 2026-2027) ---
    ("UAE-AU", "84818090"): TariffLine8(
        corridor="UAE-AU",
        hs8="84818090",
        description="HVAC & industrial flow-control valves (Immediate Free)",
        mfn_bcd_pct=5.0,
        surcharge_on_bcd_pct=0.0,
        cepa_2027_pct=0.0,
        treatment="STANDARD_PREF",
        staging_label="Immediate Elimination (0% from 1 Oct 2025)",
        source_citation="Australia Customs Tariff Act 1995 s.16(1)(v) & Schedule 16 (UAE Originating Goods)",
    ),
    ("UAE-AU", "87089999"): TariffLine8(
        corridor="UAE-AU",
        hs8="87089999",
        description="Motor vehicle chassis & suspension parts (Schedule 16 3-Year Staging)",
        mfn_bcd_pct=5.0,
        surcharge_on_bcd_pct=0.0,
        cepa_2027_pct=1.67,
        treatment="STAGED_2027",
        staging_label="Schedule 16 3-Year Linear Staging (Year-2 2026/27 Rate = 1.67%, 0% in Year 3)",
        source_citation="Australia-UAE CEPA Annex 2A / Customs Tariff Act Schedule 16 (3-Year Automotive Staging)",
        compliance_warning="Schedule 16 staged line: Year-2 preferential duty is 1.67% (saving 3.33% vs 5% MFN, not full 5% until Year 3).",
    ),
    ("UAE-AU", "33049900"): TariffLine8(
        corridor="UAE-AU",
        hs8="33049900",
        description="Beauty & skincare preparations (Immediate Free)",
        mfn_bcd_pct=5.0,
        surcharge_on_bcd_pct=0.0,
        cepa_2027_pct=0.0,
        treatment="STANDARD_PREF",
        staging_label="Immediate Elimination (0% from 1 Oct 2025)",
        source_citation="Australia-UAE CEPA Schedule 16 (HS 33049900)",
    ),
    ("UAE-AU", "39231000"): TariffLine8(
        corridor="UAE-AU",
        hs8="39231000",
        description="Plastic boxes, cases & containers (Immediate Free)",
        mfn_bcd_pct=5.0,
        surcharge_on_bcd_pct=0.0,
        cepa_2027_pct=0.0,
        treatment="STANDARD_PREF",
        staging_label="Immediate Elimination (0% from 1 Oct 2025)",
        source_citation="Australia-UAE CEPA Schedule 16 (HS 39231000)",
    ),
}


def convert_to_aed(amount: float, currency: str) -> float:
    code = (currency or "AED").strip().upper()
    rate = FX_TO_AED.get(code)
    if rate is None:
        raise ValueError(f"Unsupported currency '{currency}'. Supported: {sorted(FX_TO_AED)}")
    return round(amount * rate, 2)


# Universal India CEPA Annex 2A sector-level exclusions (catches ANY 8-digit code in these carved-out chapters/headings!)
_INDIA_UNIVERSAL_EXCLUSION_PREFIXES: dict[str, tuple[str, float, str]] = {
    "04": ("Dairy Products (Chapter 04 Fully Excluded)", 60.0, "India-UAE CEPA Annex 2A Exclusion List (Dairy Carve-Out)"),
    "24": ("Tobacco & Manufactured Tobacco Substitutes (Chapter 24 Fully Excluded)", 30.0, "India-UAE CEPA Annex 2A Exclusion List (Tobacco Carve-Out)"),
    "7404": ("Copper Waste & Scrap (Heading 7404 Excluded)", 2.5, "India-UAE CEPA Annex 2A Exclusion List (Copper Scrap Carve-Out)"),
    "7602": ("Aluminium Waste & Scrap (Heading 7602 Excluded)", 2.5, "India-UAE CEPA Annex 2A Exclusion List (Aluminium Scrap Carve-Out)"),
}


def lookup_tariff_8digit(corridor: str, product_hs_code: str) -> TariffLine8 | None:
    digits = "".join(ch for ch in str(product_hs_code) if ch.isdigit())
    if len(digits) >= 8:
        hit = TARIFF_8DIGIT.get((corridor, digits[:8]))
        if hit:
            return hit
    # Also allow 6-digit exact prefix match only if unambiguous single line
    if len(digits) == 6:
        matches = [v for (c, k), v in TARIFF_8DIGIT.items() if c == corridor and k.startswith(digits)]
        if len(matches) == 1:
            return matches[0]
    # Universal sector-level exclusion guardrail for India CEPA (catches any Dairy 04xx, Tobacco 24xx, Scrap 7404/7602!)
    if corridor == "UAE-IN" and len(digits) >= 4:
        for pref in (digits[:4], digits[:2]):
            if pref in _INDIA_UNIVERSAL_EXCLUSION_PREFIXES:
                desc, mfn, cite = _INDIA_UNIVERSAL_EXCLUSION_PREFIXES[pref]
                return TariffLine8(
                    corridor="UAE-IN",
                    hs8=digits[:8].ljust(8, "0"),
                    description=desc,
                    mfn_bcd_pct=mfn,
                    surcharge_on_bcd_pct=10.0,
                    cepa_2027_pct=mfn,
                    treatment="EXCLUDED",
                    staging_label=f"Exclusion List ({desc})",
                    source_citation=cite,
                    compliance_warning=f"HS {product_hs_code} falls under India's universal {desc} carve-out. Zero CEPA tariff concession applies.",
                )
    return None
