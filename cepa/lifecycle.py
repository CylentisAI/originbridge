"""Full Dubai CEPA Export Lifecycle Engine:
  1. Multi-CEPA 0% Market Radar (all 4 active UAE corridors in < 5 ms)
  2. Export Document & Bank LC Discrepancy Audit (UCP 600 + CAROTAR pre-flight check)
  3. Silent Origin Drift & Supplier Declaration Expiry Guard (break-even FX/cost stress test)
  4. Upstream HS Code Triage (adjacent Exclusion/TRQ trap warnings)
  5. Downstream 5-Year CAROTAR / CEPA Audit Response Vault
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import date, datetime, timedelta, timezone
from typing import Any

from cepa.engine import evaluate_shipment
from cepa.models import OriginVerdict, ShipmentInput
from cepa.treaties import SIGNED_PENDING_CEPAS, TREATIES, lookup_psr

CORRIDOR_PORTS = {
    "UAE-IN": {"city": "Mumbai", "port": "Nhava Sheva", "code": "BOM"},
    "UAE-AU": {"city": "Sydney", "port": "Port Botany", "code": "SYD"},
    "UAE-TR": {"city": "Istanbul", "port": "Ambarli", "code": "IST"},
    "UAE-ID": {"city": "Jakarta", "port": "Tanjung Priok", "code": "JKT"},
}

# Reference "today" uses real UTC date for expiry checks
def _today_utc() -> date:
    return datetime.now(timezone.utc).date()


def _parse_iso_date(raw: str | None) -> date | None:
    if not raw:
        return None
    try:
        return date.fromisoformat(raw.strip()[:10])
    except ValueError:
        return None


# =====================================================================
# 1. MULTI-CEPA 0% MARKET RADAR (ALL 20 ACTIVE CORRIDORS SIDE-BY-SIDE)
# =====================================================================

def run_multi_cepa_radar(shipment: ShipmentInput) -> dict[str, Any]:
    """Evaluate the exact same Dubai BOM across ALL 20 active in-force UAE CEPA corridors + 6 signed-pending watchlist."""
    corridors_out: list[dict[str, Any]] = []
    qualifies_today_count = 0
    unlockable_with_swap_count = 0

    for cid, treaty in TREATIES.items():
        alt = shipment.model_copy(update={"destination_corridor": cid})
        v = evaluate_shipment(alt)
        top_plan = v.swap_plans[0] if v.swap_plans else None
        qualifies_now = v.status == "QUALIFIES"
        if qualifies_now:
            qualifies_today_count += 1
        elif top_plan and top_plan.passes_all_rules:
            unlockable_with_swap_count += 1

        corridors_out.append(
            {
                "corridor": cid,
                "is_current": cid == shipment.destination_corridor,
                "partner_name": treaty.partner_name,
                "partner_country": treaty.partner_country,
                "region": treaty.region,
                "coverage_tier": treaty.coverage_tier,
                "dest_city": treaty.dest_city or treaty.partner_name,
                "dest_code": treaty.dest_code or treaty.partner_country,
                "in_force_date": treaty.in_force_date,
                "status": v.status,
                "qualifies_now": qualifies_now,
                "effective_mfn_rate_pct": v.effective_mfn_rate_pct,
                "effective_cepa_rate_pct": v.effective_cepa_rate_pct,
                "best_rvc_pct": v.best_rvc_pct,
                "required_rvc_pct": v.best_rvc_required_pct,
                "shortfall_pct": v.rvc_shortfall_pct,
                "duty_saved_now_aed": v.duty_at_stake_per_shipment_aed if qualifies_now else 0.0,
                "annual_saved_now_aed": v.duty_at_stake_annual_aed if qualifies_now else 0.0,
                "duty_at_stake_aed": v.duty_at_stake_per_shipment_aed,
                "swaps_needed": len(top_plan.swaps) if top_plan else 0,
                "net_savings_with_swap_aed": top_plan.net_savings_per_shipment_aed if top_plan else 0.0,
                "annual_net_with_swap_aed": top_plan.annualized_net_savings_aed if top_plan else 0.0,
                "top_swap_supplier": (
                    top_plan.swaps[0].recommended_suppliers[0].name if top_plan and top_plan.swaps else None
                ),
                "rule_summary": f"{v.psr_rule_code} ({v.rule_logic})",
                "action_label": (
                    f"0% READY TODAY (saves AED {v.duty_at_stake_per_shipment_aed:,.0f})"
                    if qualifies_now
                    else (
                        f"{len(top_plan.swaps)} local swap → +AED {top_plan.net_savings_per_shipment_aed:,.0f}"
                        if top_plan
                        else v.status.replace("_", " ").title()
                    )
                ),
            }
        )

    # Sort: Tier-1 verified / highest savings first within qualifying, then swappable, then blocked
    corridors_out.sort(
        key=lambda c: (
            0 if c["qualifies_now"] else (1 if c["swaps_needed"] > 0 else 2),
            0 if c["coverage_tier"] == "DEEP_8DIGIT_VERIFIED" else 1,
            -(c["duty_saved_now_aed"] or c["net_savings_with_swap_aed"]),
        )
    )

    signed_pending_out = [
        {
            "corridor": cid,
            "partner_name": t.partner_name,
            "region": t.region,
            "dest_code": t.dest_code,
            "status_note": t.in_force_date,
            "coverage_tier": t.coverage_tier,
        }
        for cid, t in SIGNED_PENDING_CEPAS.items()
    ]

    if qualifies_today_count > 0:
        headline = f"Already qualifies for 0% duty in {qualifies_today_count} of {len(TREATIES)} active UAE CEPA markets today"
    elif unlockable_with_swap_count > 0:
        headline = f"1 local UAE swap opens 0% duty across {unlockable_with_swap_count} active UAE CEPA markets"
    else:
        headline = "Review statutory blockers before exporting under CEPA"

    return {
        "total_corridors_scanned": len(TREATIES),
        "qualifies_today_count": qualifies_today_count,
        "unlockable_with_swap_count": unlockable_with_swap_count,
        "headline": headline,
        "corridors": corridors_out,
        "signed_pending": signed_pending_out,
    }


# =====================================================================
# 2. PRE-FLIGHT EXPORT DOCUMENT & BANK LC DISCREPANCY AUDITOR (UCP 600)
# =====================================================================

def _clean_hs_digits(code: str | None) -> str:
    return re.sub(r"[^0-9]", "", code or "")


def audit_export_doc_pack(shipment: ShipmentInput, verdict: OriginVerdict) -> dict[str, Any]:
    """Cross-check Commercial Invoice, Packing List, Bill of Lading, LC, and CoO before port departure."""
    docs = shipment.supporting_docs or []
    if not docs:
        return {
            "overall_status": "NO_DOCS_ATTACHED",
            "docs_checked": 0,
            "checks_passed": 0,
            "checks_total": 0,
            "discrepancies": [],
            "estimated_bank_fee_usd": 0.0,
            "estimated_demurrage_risk_aed": 0.0,
            "summary": "No Commercial Invoice, Packing List, Bill of Lading, or LC attached yet. Attach shipping documents to run pre-flight UCP 600 & CAROTAR cross-checks.",
        }

    discrepancies: list[dict[str, Any]] = []
    checks_total = 0
    checks_passed = 0

    ship_hs = _clean_hs_digits(shipment.product_hs_code)
    ship_incoterm = (shipment.incoterm or "FOB").strip().upper()
    ship_consignee = (shipment.consignee_name or "").strip()
    today = _today_utc()

    # Check A: HS Code Consistency across docs vs CoO/Shipment
    hs_docs = [d for d in docs if d.doc_hs_code]
    if hs_docs:
        checks_total += 1
        hs_bad = False
        for d in hs_docs:
            d_hs = _clean_hs_digits(d.doc_hs_code)
            min_len = min(len(ship_hs), len(d_hs))
            if min_len >= 6 and ship_hs[:min_len] != d_hs[:min_len]:
                hs_bad = True
                discrepancies.append(
                    {
                        "code": "HS_CODE_MISMATCH",
                        "severity": "CRITICAL",
                        "category": "HS Code Conflict",
                        "doc_ids": [d.doc_id],
                        "expected": f"HS {shipment.product_hs_code} (CoO / Export BOM)",
                        "found": f"HS {d.doc_hs_code} on {d.doc_type.replace('_', ' ').title()} ({d.doc_id})",
                        "reference": "UCP 600 Art. 14(d) & Partner Customs Tariff Matching",
                        "fix_action": f"Correct {d.doc_id} HS code to match {shipment.product_hs_code} before lodging CoO or bank LC presentation.",
                    }
                )
        if not hs_bad:
            checks_passed += 1

    # Check B: Commercial Invoice / LC Value Alignment
    val_docs = [d for d in docs if d.doc_value_aed is not None]
    if val_docs:
        checks_total += 1
        val_bad = False
        for d in val_docs:
            diff = abs((d.doc_value_aed or 0.0) - shipment.fob_value_aed)
            if d.doc_type == "letter_of_credit" and shipment.fob_value_aed > (d.doc_value_aed or 0.0) * 1.001:
                val_bad = True
                discrepancies.append(
                    {
                        "code": "LC_VALUE_EXCEEDED",
                        "severity": "CRITICAL",
                        "category": "LC Credit Limit Exceeded",
                        "doc_ids": [d.doc_id],
                        "expected": f"<= AED {d.doc_value_aed:,.0f} (LC ceiling)",
                        "found": f"AED {shipment.fob_value_aed:,.0f} declared shipment FOB",
                        "reference": "UCP 600 Art. 18(b) — Commercial Invoice Amount",
                        "fix_action": f"Request LC amendment on {d.doc_id} or align invoice amount before bank presentation.",
                    }
                )
            elif d.doc_type == "commercial_invoice" and diff > max(50.0, shipment.fob_value_aed * 0.005):
                val_bad = True
                discrepancies.append(
                    {
                        "code": "INVOICE_FOB_MISMATCH",
                        "severity": "HIGH",
                        "category": "Invoice vs CoO Value Variance",
                        "doc_ids": [d.doc_id],
                        "expected": f"AED {shipment.fob_value_aed:,.0f} (CoO / BOM FOB)",
                        "found": f"AED {d.doc_value_aed:,.0f} on Invoice {d.doc_id}",
                        "reference": "UCP 600 Art. 14(d) & CEPA Value Verification",
                        "fix_action": f"Reconcile AED {diff:,.0f} variance between Commercial Invoice {d.doc_id} and CEPA cost sheet.",
                    }
                )
        if not val_bad:
            checks_passed += 1

    # Check C: Net Weight Match (Packing List vs Bill of Lading / Declared Weight)
    wt_docs = [d for d in docs if d.doc_net_weight_kg is not None]
    if len(wt_docs) >= 2 or (wt_docs and shipment.declared_net_weight_kg is not None):
        checks_total += 1
        weights = [(d.doc_id, d.doc_type, float(d.doc_net_weight_kg)) for d in wt_docs]
        ref_weight = shipment.declared_net_weight_kg or weights[0][2]
        mismatched = [(did, dt, w) for did, dt, w in weights if abs(w - ref_weight) > max(1.0, ref_weight * 0.005)]
        if mismatched:
            first_bad = mismatched[0]
            base_doc = weights[0]
            discrepancies.append(
                {
                    "code": "WEIGHT_MISMATCH",
                    "severity": "CRITICAL",
                    "category": "Packing List vs B/L Weight Discrepancy",
                    "doc_ids": [base_doc[0], first_bad[0]] if base_doc[0] != first_bad[0] else [first_bad[0]],
                    "expected": f"{ref_weight:,.1f} kg net weight",
                    "found": f"{first_bad[2]:,.1f} kg on {first_bad[1].replace('_', ' ').title()} ({first_bad[0]}) — {abs(first_bad[2] - ref_weight):,.1f} kg variance",
                    "reference": "UCP 600 Art. 14(d) & Destination Port Manifest Clearance",
                    "fix_action": f"Amend {first_bad[0]} net weight before Bill of Lading lock to avoid bank LC rejection and port hold.",
                }
            )
        else:
            checks_passed += 1

    # Check D: Incoterm Consistency (e.g. CIF vs FOB)
    inco_docs = [d for d in docs if d.doc_incoterm]
    if inco_docs:
        checks_total += 1
        inco_bad = False
        for d in inco_docs:
            d_in = (d.doc_incoterm or "").strip().upper()
            if d_in and d_in != ship_incoterm:
                inco_bad = True
                discrepancies.append(
                    {
                        "code": "INCOTERM_CONFLICT",
                        "severity": "CRITICAL",
                        "category": "Incoterm Mismatch (LC / Invoice)",
                        "doc_ids": [d.doc_id],
                        "expected": f"{ship_incoterm} (Shipment / LC Term)",
                        "found": f"{d_in} on {d.doc_type.replace('_', ' ').title()} ({d.doc_id})",
                        "reference": "UCP 600 Art. 18(c) — Trade Terms Consistency",
                        "fix_action": f"Re-issue {d.doc_id} under {ship_incoterm} (or amend LC) before shipping.",
                    }
                )
        if not inco_bad:
            checks_passed += 1

    # Check E: Consignee / Buyer Strict Name Match (UCP 600)
    cons_docs = [d for d in docs if d.doc_consignee]
    if cons_docs and ship_consignee:
        checks_total += 1
        cons_bad = False
        norm_expected = re.sub(r"\s+", " ", ship_consignee.lower()).strip()
        for d in cons_docs:
            norm_found = re.sub(r"\s+", " ", (d.doc_consignee or "").lower()).strip()
            if norm_found != norm_expected:
                cons_bad = True
                discrepancies.append(
                    {
                        "code": "CONSIGNEE_SPELLING_MISMATCH",
                        "severity": "HIGH",
                        "category": "Consignee Name Mismatch",
                        "doc_ids": [d.doc_id],
                        "expected": ship_consignee,
                        "found": f"{d.doc_consignee} ({d.doc_id})",
                        "reference": "UCP 600 Art. 14(d) — Strict Consignee Naming",
                        "fix_action": f"Align legal buyer spelling on {d.doc_id} identically to '{ship_consignee}'.",
                    }
                )
        if not cons_bad:
            checks_passed += 1

    # Check F: LC / Document Expiry Check
    exp_docs = [d for d in docs if d.doc_expiry_date]
    if exp_docs:
        checks_total += 1
        exp_bad = False
        for d in exp_docs:
            dt = _parse_iso_date(d.doc_expiry_date)
            if dt and dt <= today + timedelta(days=7):
                exp_bad = True
                days_left = (dt - today).days
                discrepancies.append(
                    {
                        "code": "LC_EXPIRY_RISK",
                        "severity": "HIGH",
                        "category": "LC / Document Expiry Risk",
                        "doc_ids": [d.doc_id],
                        "expected": "> 7 days remaining before presentation",
                        "found": f"{d.doc_expiry_date} ({'EXPIRED' if days_left < 0 else f'{days_left} days left'})",
                        "reference": "UCP 600 Art. 6(d) — Expiry Date for Presentation",
                        "fix_action": f"Present compliant documents immediately or request LC validity extension on {d.doc_id}.",
                    }
                )
        if not exp_bad:
            checks_passed += 1

    # Check G: CAROTAR Cross-Document Origin Markings (unified with engine contradictions)
    checks_total += 1
    if verdict.contradictions:
        for c in verdict.contradictions:
            discrepancies.append(
                {
                    "code": "CAROTAR_ORIGIN_CONFLICT",
                    "severity": "CRITICAL",
                    "category": "Carton Marking vs BOM Origin Conflict",
                    "doc_ids": [c.doc_id],
                    "expected": f"{c.claimed_origin} (Claimed UAE Origin on {c.line_id})",
                    "found": f"{c.conflicting_origin} marking found in {c.doc_id}: \"{c.evidence_excerpt}\"",
                    "reference": "India CAROTAR 2020 & CEPA Chapter 3 Origin Verification",
                    "fix_action": f"Remove unverified UAE origin claim on {c.line_id} or swap to a verified UAE manufacturer before issuing CoO.",
                }
            )
    else:
        checks_passed += 1

    # Check H: CoO Retroactive Issuance (>3 working days / >5 calendar days post-B/L) & Per-Treaty Expiry (6m Israel / 12m others)
    treaty_spec, _ = lookup_psr(shipment.destination_corridor, shipment.product_hs_code)
    max_validity_days = 183 if treaty_spec.coo_validity_months == 6 else 365
    coo_docs = [d for d in docs if d.doc_type == "certificate_of_origin" and d.doc_issue_date]
    bl_dates = [_parse_iso_date(d.shipped_on_board_date) for d in docs if d.shipped_on_board_date]
    bl_ship_dt = next((dt for dt in bl_dates if dt is not None), None)
    if coo_docs:
        checks_total += 1
        coo_bad = False
        for d in coo_docs:
            iss_dt = _parse_iso_date(d.doc_issue_date)
            if not iss_dt:
                continue
            if (today - iss_dt).days > max_validity_days:
                coo_bad = True
                discrepancies.append(
                    {
                        "code": f"COO_EXPIRED_{treaty_spec.coo_validity_months}M",
                        "severity": "CRITICAL",
                        "category": f"Certificate of Origin Expired (>{treaty_spec.coo_validity_months} Months)",
                        "doc_ids": [d.doc_id],
                        "expected": f"Issued within {treaty_spec.coo_validity_months} months of presentation ({treaty_spec.name})",
                        "found": f"Issued {d.doc_issue_date} ({(today - iss_dt).days} days old)",
                        "reference": f"{treaty_spec.name} · {treaty_spec.chapter_citation} ({treaty_spec.coo_validity_months}-Month CoO Validity)",
                        "fix_action": f"CoO {d.doc_id} exceeded {treaty_spec.partner_name}'s {treaty_spec.coo_validity_months}-month validity window; obtain fresh re-issuance before filing.",
                    }
                )
            elif bl_ship_dt and (iss_dt - bl_ship_dt).days > 5 and not d.retroactive_endorsement:
                coo_bad = True
                lag_days = (iss_dt - bl_ship_dt).days
                discrepancies.append(
                    {
                        "code": "COO_RETROACTIVE_ENDORSEMENT_MISSING",
                        "severity": "CRITICAL",
                        "category": "Missing 'ISSUED RETROACTIVELY' Endorsement",
                        "doc_ids": [d.doc_id],
                        "expected": "Endorsed 'ISSUED RETROACTIVELY' when issued >3 working days after shipment",
                        "found": f"CoO {d.doc_id} issued {lag_days} days after B/L date ({bl_ship_dt.isoformat()}) with no retroactive stamp",
                        "reference": f"{treaty_spec.name} · {treaty_spec.chapter_citation} (Retrospective Issuance Window)",
                        "fix_action": f"Have UAE Ministry of Economy endorse {d.doc_id} 'ISSUED RETROSPECTIVELY' before destination customs presentation.",
                    }
                )
        if not coo_bad:
            checks_passed += 1

    # Check K: Self-Certification / Approved Exporter Declaration Eligibility Gate (Prohibited under India, Indonesia, Malaysia, EAEU, DRC!)
    self_cert_docs = [d for d in docs if d.doc_type == "origin_declaration_self_cert"]
    if self_cert_docs:
        checks_total += 1
        if not treaty_spec.allows_self_certification:
            sc = self_cert_docs[0]
            discrepancies.append(
                {
                    "code": "SELF_CERTIFICATION_NOT_ALLOWED",
                    "severity": "CRITICAL",
                    "category": f"Self-Certification Prohibited Under {treaty_spec.partner_name} CEPA",
                    "doc_ids": [sc.doc_id],
                    "expected": treaty_spec.official_coo_form,
                    "found": f"Exporter self-certified Origin Declaration ({sc.doc_id}) submitted on a competent-authority-only corridor",
                    "reference": f"{treaty_spec.name} · {treaty_spec.chapter_citation} (Proof of Origin)",
                    "fix_action": f"Do NOT ship with an invoice self-declaration to {treaty_spec.partner_name}; obtain an official {treaty_spec.official_coo_form} from UAE Ministry of Economy.",
                }
            )
        else:
            checks_passed += 1

    # Check I: Third-Party Invoicing Declaration Check (Art. 3.15 India / Art. 3.17 Australia)
    tp_inv_docs = [
        d for d in docs
        if d.doc_type == "commercial_invoice"
        and d.doc_issuer_country
        and d.doc_issuer_country.strip().upper() != "AE"
    ]
    if tp_inv_docs:
        checks_total += 1
        if not shipment.third_party_invoicing_declared:
            first_tp = tp_inv_docs[0]
            discrepancies.append(
                {
                    "code": "THIRD_PARTY_INVOICE_UNDECLARED",
                    "severity": "HIGH",
                    "category": "Third-Party Invoicing Not Declared on CoO",
                    "doc_ids": [first_tp.doc_id],
                    "expected": "Box 13 'Third-Party Invoicing' ticked + issuer name, country & invoice no. listed on CoO",
                    "found": f"Invoice {first_tp.doc_id} issued from {first_tp.doc_issuer_country.upper()} ({first_tp.doc_issuer_name or 'Third-Party Trader'}) without CoO third-party declaration",
                    "reference": "India–UAE CEPA Art. 3.15 / Australia–UAE CEPA Art. 3.17 (Third-Party Invoicing)",
                    "fix_action": f"Tick Third-Party Invoicing on the Dubai Chamber CoO and enter {first_tp.doc_issuer_name or 'issuer'} ({first_tp.doc_issuer_country.upper()}) + {first_tp.doc_id}.",
                }
            )
        else:
            checks_passed += 1

    # Check J: Direct Consignment Transit Proof Check (Art. 3.12 / Art. 3.14)
    if shipment.third_country_transit:
        checks_total += 1
        if not shipment.transit_under_customs_control or not shipment.transit_non_manipulation_cert:
            tc = shipment.transit_country.strip() or "transit port"
            discrepancies.append(
                {
                    "code": "DIRECT_CONSIGNMENT_BREACH" if not shipment.transit_under_customs_control else "TRANSIT_PROOF_MISSING",
                    "severity": "CRITICAL",
                    "category": "Direct Consignment / Third-Country Transit Risk",
                    "doc_ids": [d.doc_id for d in docs if d.doc_type == "bill_of_lading"] or ["TRANSIT"],
                    "expected": "Continuous customs control + Through B/L or Non-Manipulation Certificate",
                    "found": (
                        f"Cargo left customs control in {tc} (origin forfeited)"
                        if not shipment.transit_under_customs_control
                        else f"Transshipped via {tc} without confirmed Through B/L or Non-Manipulation Certificate"
                    ),
                    "reference": "India–UAE CEPA Art. 3.12 / Australia–UAE CEPA Art. 3.14 (Direct Consignment)",
                    "fix_action": f"Obtain Customs Non-Manipulation Certificate / Through B/L for {tc}, or route direct from Jebel Ali.",
                }
            )
        else:
            checks_passed += 1

    disc_count = len(discrepancies)
    has_lc = any(d.doc_type == "letter_of_credit" for d in docs)
    # Indicative UCP 600 bank discrepancy fee (~USD $250 per discrepancy if LC present) & 4-day demurrage risk
    est_bank_fee_usd = round(disc_count * 250.0, 2) if (disc_count and has_lc) else 0.0
    est_demurrage_aed = round(disc_count * 3500.0, 2) if disc_count else 0.0

    overall = "CLEAR_FOR_PORT" if disc_count == 0 else "HOLD_DISCREPANCIES_FOUND"
    summary = (
        f"All {checks_passed}/{checks_total} pre-flight UCP 600 & CAROTAR cross-checks passed across {len(docs)} shipping documents."
        if disc_count == 0
        else f"HOLD BEFORE PORT: {disc_count} cross-document discrepancy/discrepancies caught across {len(docs)} export documents (preventing indicative bank LC rejection fees & port demurrage)."
    )

    return {
        "overall_status": overall,
        "docs_checked": len(docs),
        "checks_passed": checks_passed,
        "checks_total": checks_total,
        "discrepancies": discrepancies,
        "estimated_bank_fee_usd": est_bank_fee_usd,
        "estimated_demurrage_risk_aed": est_demurrage_aed,
        "fee_disclosure": "Bank discrepancy fees (~USD $250/item) and port demurrage estimates are indicative operational benchmarks.",
        "documents": [
            {
                "doc_id": d.doc_id,
                "doc_type": d.doc_type,
                "doc_hs_code": d.doc_hs_code,
                "doc_value_aed": d.doc_value_aed,
                "doc_net_weight_kg": d.doc_net_weight_kg,
                "doc_incoterm": d.doc_incoterm,
                "doc_consignee": d.doc_consignee,
                "doc_expiry_date": d.doc_expiry_date,
                "text": d.text,
            }
            for d in docs
        ],
        "summary": summary,
    }


# =====================================================================
# 3. SILENT ORIGIN DRIFT & SUPPLIER DECLARATION EXPIRY GUARD
# =====================================================================

def compute_origin_drift_guard(
    shipment: ShipmentInput,
    verdict: OriginVerdict,
    *,
    fx_shock_pct: float = 0.0,
) -> dict[str, Any]:
    """Compute exact break-even foreign cost / FX headroom and track expiring UAE supplier declarations."""
    today = _today_utc()
    treaty, _ = lookup_psr(shipment.destination_corridor, shipment.product_hs_code)
    allowed_cc = treaty.allowed_origin_countries

    # Identify floating foreign exposure (non-originating inputs; AED is USD-pegged, while EUR/CNY/JPY/etc. float)
    foreign_nom_aed = 0.0
    floating_fx_aed = 0.0
    expiring_declarations: list[dict[str, Any]] = []

    for line in shipment.bom_lines:
        if line.is_indirect_material:
            continue
        cc = (line.origin_country or "").upper()
        is_orig = cc in allowed_cc and line.origin_verified
        if not is_orig:
            foreign_nom_aed += line.cost_aed
            # Non-USD foreign sources carry active FX drift against AED
            if (line.currency or "AED").upper() not in ("USD",) and cc not in ("US",):
                floating_fx_aed += line.cost_aed
        else:
            # Check supplier declaration expiry
            if line.declaration_expiry_date:
                exp_dt = _parse_iso_date(line.declaration_expiry_date)
                if exp_dt:
                    days_left = (exp_dt - today).days
                    if days_left <= 45:
                        expiring_declarations.append(
                            {
                                "line_id": line.line_id,
                                "description": line.description,
                                "supplier_name": line.supplier_name,
                                "expiry_date": line.declaration_expiry_date,
                                "days_remaining": days_left,
                                "status": "EXPIRED" if days_left < 0 else "EXPIRING_SOON",
                                "value_at_risk_aed": line.cost_aed,
                            }
                        )

    def _simulate_shock(shock_pct: float) -> OriginVerdict:
        if shock_pct <= 0.0:
            return verdict
        shocked_lines = []
        delta_aed = 0.0
        total_bom_after = 0.0
        for line in shipment.bom_lines:
            cc = (line.origin_country or "").upper()
            is_orig = cc in allowed_cc and line.origin_verified
            if not is_orig and not line.is_indirect_material:
                new_cost = round(line.cost_aed * (1.0 + shock_pct / 100.0), 2)
                delta_aed += new_cost - line.cost_aed
                total_bom_after += new_cost
                shocked_lines.append(line.model_copy(update={"cost_aed": new_cost}))
            else:
                if not line.is_indirect_material:
                    total_bom_after += line.cost_aed
                shocked_lines.append(line)
        # Under a foreign supplier cost/FX jump, Ex-Works factory cost rises by at least the cost increase
        # when inputs exceed baseline margin (prevents Build-Up from ignoring foreign cost spikes).
        upd: dict[str, Any] = {"bom_lines": shocked_lines}
        if shipment.ex_works_value_aed is not None:
            upd["ex_works_value_aed"] = round(
                max(shipment.ex_works_value_aed + delta_aed, total_bom_after + shipment.direct_labor_aed + shipment.direct_overhead_aed),
                2,
            )
        return evaluate_shipment(shipment.model_copy(update=upd))

    # Compute exact break-even headroom via deterministic binary search over live treaty rules
    margin_pct = round(verdict.best_rvc_pct - verdict.best_rvc_required_pct, 2)
    if verdict.status == "QUALIFIES" and foreign_nom_aed > 0:
        lo, hi = 0.0, 150.0
        if _simulate_shock(hi).status == "QUALIFIES":
            break_even_pct = 150.0
        else:
            for _ in range(18):
                mid = (lo + hi) / 2.0
                if _simulate_shock(mid).status == "QUALIFIES":
                    lo = mid
                else:
                    hi = mid
            break_even_pct = round(lo, 1)
        break_even_aed = round(foreign_nom_aed * (break_even_pct / 100.0), 2)
    else:
        break_even_aed = 0.0
        break_even_pct = 0.0

    # Live stress-test simulation at requested fx_shock_pct (0% to +100%)
    shock = max(0.0, min(100.0, float(fx_shock_pct)))
    sv = _simulate_shock(shock)
    shocked_status = sv.status
    shocked_rvc_pct = sv.best_rvc_pct
    shocked_duty_aed = sv.cepa_duty_aed if sv.status == "QUALIFIES" else sv.mfn_duty_aed

    if verdict.status != "QUALIFIES":
        risk_level = "ALREADY_SHORT"
        headline = f"Currently {verdict.rvc_shortfall_pct:.1f}% below cutoff — apply local UAE swap to establish safety buffer."
    elif break_even_pct < 8.0 or expiring_declarations:
        risk_level = "WATCH"
        headline = (
            f"Thin safety margin (+{break_even_pct:.1f}% foreign cost buffer) or supplier declaration expiring soon — monitor continuously."
        )
    else:
        risk_level = "HEALTHY"
        headline = f"Safe up to +{break_even_pct:.1f}% foreign FX/cost spike (+AED {break_even_aed:,.0f}) before silently losing 0% CEPA duty."

    return {
        "risk_level": risk_level,
        "headline": headline,
        "current_margin_pct": margin_pct,
        "foreign_non_originating_aed": round(foreign_nom_aed, 2),
        "floating_fx_exposure_aed": round(floating_fx_aed, 2),
        "break_even_foreign_cost_rise_aed": break_even_aed,
        "break_even_foreign_cost_rise_pct": break_even_pct,
        "fx_shock_tested_pct": shock,
        "shocked_status": shocked_status,
        "shocked_rvc_pct": shocked_rvc_pct,
        "shocked_still_qualifies": shocked_status == "QUALIFIES",
        "shocked_duty_exposure_aed": shocked_duty_aed,
        "expiring_declarations": expiring_declarations,
        "monitoring_note": "UAE AED is pegged to USD (3.6725), while EUR, CNY, JPY, GBP, and AUD supplier invoices float continuously.",
    }


# =====================================================================
# 4. UPSTREAM HS CODE TRIAGE (ADJACENT EXCLUSION & STAGING TRAP GUARD)
# =====================================================================

_HS_TRIAGE_CATALOG: list[dict[str, Any]] = [
    {
        "hs8": "3304.99.90",
        "title": "Skincare Serums, Creams & Lotions (Other Beauty Preparations)",
        "keywords": ["serum", "skincare", "cream", "lotion", "moisturizer", "botanical", "cosmetic", "facial", "night"],
        "corridor_notes": {
            "UAE-IN": ("0.0% CEPA (vs 22.0% MFN)", "PREFERENTIAL_0"),
            "UAE-AU": ("0.0% CEPA (vs 5.0% MFN)", "PREFERENTIAL_0"),
        },
        "adjacent_trap": "Watch out for 3304.10.00 (Lip make-up / tinted lip balms) — EXCLUDED from UAE–India CEPA (stays 22% MFN).",
    },
    {
        "hs8": "3304.10.00",
        "title": "Lip Make-Up Preparations (Lipsticks, Glosses, Tinted Balms)",
        "keywords": ["lip", "lipstick", "gloss", "balm", "makeup", "make-up"],
        "corridor_notes": {
            "UAE-IN": ("EXCLUDED — Stays 22.0% MFN (India Exclusion List)", "EXCLUDED"),
            "UAE-AU": ("0.0% CEPA (vs 5.0% MFN)", "PREFERENTIAL_0"),
        },
        "adjacent_trap": "Excluded under UAE–India CEPA; consider Australia–UAE or Indonesia–UAE CEPA where 3304 qualifies.",
    },
    {
        "hs8": "8481.80.30",
        "title": "Motorized Industrial & HVAC Control Valves",
        "keywords": ["valve", "hvac", "chilled", "control", "flow", "industrial", "actuator", "plumbing", "piping"],
        "corridor_notes": {
            "UAE-IN": ("0.0% CEPA (vs 8.25% MFN)", "PREFERENTIAL_0"),
            "UAE-AU": ("0.0% CEPA (vs 5.0% MFN · Art. 3.19 Free Zone OK)", "PREFERENTIAL_0"),
        },
        "adjacent_trap": "Watch out for 8415.82.10 (packaged AC chiller units) — 10-year staged at 11% in 2027, NOT 0%.",
    },
    {
        "hs8": "8415.82.10",
        "title": "Commercial Packaged Air Conditioning & HVAC Chiller Units",
        "keywords": ["air conditioning", "ac", "chiller", "cooling unit", "hvac unit", "split"],
        "corridor_notes": {
            "UAE-IN": ("11.0% Phased 2027 (10-Year Staged — NOT 0% yet, vs 22% MFN)", "STAGED_2027"),
            "UAE-AU": ("0.0% CEPA (vs 5.0% MFN)", "PREFERENTIAL_0"),
        },
        "adjacent_trap": "Common mistake: treating 8415.82.10 as 0% in 2027 overstates India savings by 50% (phased to 0% by Year 10).",
    },
    {
        "hs8": "7610.10.00",
        "title": "Architectural Aluminium Doors, Windows & Curtain Wall Frames",
        "keywords": ["aluminium", "aluminum", "facade", "curtain wall", "window", "frame", "extrusion", "door", "structural"],
        "corridor_notes": {
            "UAE-IN": ("0.0% CEPA (vs 11.0% MFN)", "PREFERENTIAL_0"),
            "UAE-AU": ("0.0% CEPA (vs 5.0% MFN)", "PREFERENTIAL_0"),
        },
        "adjacent_trap": "Watch out for 7602.00.10 (Aluminium waste & scrap) — EXCLUDED from UAE–India CEPA.",
    },
    {
        "hs8": "1806.90.00",
        "title": "Confectionery & Assorted Chocolate Preparations (Unfilled / Bulk)",
        "keywords": ["chocolate", "cocoa", "confectionery", "gift tin", "praline", "truffle", "sweet", "artisan"],
        "corridor_notes": {
            "UAE-IN": ("0% only if substantial processing (Art. 3.5 blocks repacking!)", "ART35_WATCH"),
            "UAE-AU": ("0.0% CEPA (vs 5.0% MFN)", "PREFERENTIAL_0"),
        },
        "adjacent_trap": "Watch out for 1806.31.00 (Filled chocolate blocks/bars) — EXCLUDED from UAE–India CEPA (stays 33% MFN), AND simple repacking is blocked under Art. 3.5.",
    },
    {
        "hs8": "8504.40.90",
        "title": "Static Converters, Solar Inverters & Industrial UPS Systems",
        "keywords": ["inverter", "converter", "ups", "power supply", "solar", "rectifier", "electrical"],
        "corridor_notes": {
            "UAE-IN": ("0.0% CEPA (vs 16.5% MFN)", "PREFERENTIAL_0"),
            "UAE-AU": ("0.0% CEPA (vs 5.0% MFN)", "PREFERENTIAL_0"),
        },
        "adjacent_trap": "Verify exact 8-digit subheading under 8504.40 on ICEGATE — consumer charger sub-lines carry different MFN baselines.",
    },
    {
        "hs8": "3901.10.10",
        "title": "Linear Low-Density Polyethylene (LDPE / Polymer Resin)",
        "keywords": ["ldpe", "polyethylene", "polymer", "resin", "plastic pellet", "petrochemical"],
        "corridor_notes": {
            "UAE-IN": ("TRQ GATED — Requires DGFT Table III Authorization (0% within quota)", "TRQ_REQUIRED"),
            "UAE-AU": ("0.0% CEPA (vs 5.0% MFN)", "PREFERENTIAL_0"),
        },
        "adjacent_trap": "Filing without an active DGFT TRQ Authorization triggers full Indian MFN duty at port.",
    },
    {
        "hs8": "8708.99.99",
        "title": "Motor Vehicle Parts, Brackets & Assemblies",
        "keywords": ["auto", "automotive", "vehicle", "car part", "bracket", "chassis", "suspension"],
        "corridor_notes": {
            "UAE-AU": ("1.67% Phased 2027 (AU Schedule 16 Year-2 — NOT 0% yet, vs 5% MFN)", "STAGED_2027"),
            "UAE-IN": ("Check 8708 sub-line — many Indian auto lines excluded or staged", "STAGED_2027"),
        },
        "adjacent_trap": "Australia–UAE Schedule 16 phases 8708.99.99 over 3 years (1.67% in 2027, 0% in 2028) — assuming 0% overstates savings by 40%.",
    },
    {
        "hs8": "2710.12.21",
        "title": "Light Naphtha (Petrochemical Feedstock — Sl. No. 1619)",
        "keywords": ["naphtha", "light naphtha", "petrochemical", "feedstock", "petroleum", "refinery"],
        "corridor_notes": {
            "UAE-IN": ("0.0% CEPA Nil BCD (vs 2.75% MFN+SWS — Notif. 22/2022 Sl. No. 1619)", "PREFERENTIAL_0"),
            "UAE-AU": ("0.0% CEPA (verify ABF excise-equivalent fuel lines)", "PREFERENTIAL_0"),
        },
        "adjacent_trap": "Verified via CESTAT Kolkata Final Order 75939/2026 (Haldia Petrochemicals): substantiate UAE refinery origin & match CoO dates pre-flight.",
    },
    {
        "hs8": "7108.12.00",
        "title": "Unwrought Non-Monetary Gold Bullion (Table III TRQ)",
        "keywords": ["gold", "bullion", "bar", "precious metal", "jewellery", "jewelry", "7108"],
        "corridor_notes": {
            "UAE-IN": ("TRQ GATED — 14.0% TRQ vs 15.0% MFN (May 2026 Notif. 18/2026; 180t/yr DGFT/IIBX)", "TRQ_REQUIRED"),
            "UAE-AU": ("0.0% CEPA (Schedule 16 — verify purity & AML customs declarations)", "PREFERENTIAL_0"),
        },
        "adjacent_trap": "Gujarat HC SCA 9206/2025 (Tikka Jewellers): NO active DGFT TRQ Authorization = full 15% MFN (10% BCD + 5% AIDC). Do NOT blend gold into 7110 platinum!",
    },
    {
        "hs8": "7110.11.10",
        "title": "Platinum Unwrought / Alloys (DGFT Restricted >=99% Purity Rule)",
        "keywords": ["platinum", "palladium", "rhodium", "alloy", "7110", "precious"],
        "corridor_notes": {
            "UAE-IN": ("RESTRICTED — DGFT Notif. 60/2024-25 & 18/2025-26 (>=99% Pt & <1% Au or License)", "TRQ_REQUIRED"),
            "UAE-AU": ("0.0% CEPA (Schedule 16)", "PREFERENTIAL_0"),
        },
        "adjacent_trap": "DGFT Notif. 60/2024-25 closed the 98% gold / 2% platinum alloy loophole: alloys under 99% platinum purity require explicit DGFT Import Authorization.",
    },
    {
        "hs8": "7408.11.90",
        "title": "Refined Copper Wire (>6mm Cross-Section — Table III TRQ)",
        "keywords": ["copper", "wire", "rod", "cable", "conductor", "7408"],
        "corridor_notes": {
            "UAE-IN": ("TRQ GATED — 0.0% In-Quota vs 5.5% MFN+SWS (DGFT IMS TRQ Authorization)", "TRQ_REQUIRED"),
            "UAE-AU": ("0.0% CEPA (vs 5.0% MFN)", "PREFERENTIAL_0"),
        },
        "adjacent_trap": "Table III Copper Wire requires an active DGFT IMS TRQ Authorization per financial year; out-of-quota imports pay full 5.5% MFN+SWS.",
    },
    {
        "hs8": "2008.19.20",
        "title": "Roasted Areca / Betel Nuts (CAAR Chapter 20 vs India Exclusion & MIP)",
        "keywords": ["areca", "betel", "roasted nut", "nuts", "2008", "0802"],
        "corridor_notes": {
            "UAE-IN": ("EXCLUDED + DGFT MIP (Rs. 351/kg floor — No CEPA 0% concession)", "EXCLUDED"),
            "UAE-AU": ("0.0% CEPA (subject to biosecurity import permits)", "PREFERENTIAL_0"),
        },
        "adjacent_trap": "CAAR/MUM/ARC/44/2022 & Madras HC CMA 600/2023 confirmed true roasting moves 0802 -> 2008.19.20, but India keeps areca nuts excluded & under Rs. 351/kg MIP.",
    },
    {
        "hs8": "7113.19.10",
        "title": "Plain / Unset Gold Jewellery (Annex 3B Special 3.5% VA Rule)",
        "keywords": ["gold jewellery", "gold jewelry", "jewellery", "jewelry", "bracelet", "necklace", "bangle", "7113"],
        "corridor_notes": {
            "UAE-IN": ("TRQ GATED — Special Annex 3B 3.5% VA (NOT 40%!) · 15% In-Quota vs 22% MFN", "TRQ_REQUIRED"),
            "UAE-AU": ("0.0% CEPA (Schedule 16 — vs 5.0% MFN)", "PREFERENTIAL_0"),
        },
        "adjacent_trap": "Annex 3B sets 3.5% VA for plain gold (7113.19.10), 6.0% for pearls/coloured stones (7113.19.20), and 7.0% for diamond-studded (7113.19.30) — NOT the standard 40%!",
    },
    {
        "hs8": "7404.00.12",
        "title": "Copper Waste & Scrap (India Universal Exclusion Heading 7404)",
        "keywords": ["copper scrap", "metal scrap", "waste scrap", "7404", "7602"],
        "corridor_notes": {
            "UAE-IN": ("EXCLUDED — Non-Ferrous Metal Scrap (7404 / 7602) Carved Out", "EXCLUDED"),
            "UAE-AU": ("0.0% CEPA", "PREFERENTIAL_0"),
        },
        "adjacent_trap": "Both Copper Scrap (7404) and Aluminium Scrap (7602) are universally excluded under India–UAE CEPA Annex 2A.",
    },
]


def triage_hs_candidates(product_description: str, corridor: str = "UAE-IN") -> dict[str, Any]:
    """Suggest candidate 8-digit HS codes from a plain product description and flag Exclusion/TRQ traps."""
    query = (product_description or "").strip().lower()
    tokens = set(re.findall(r"[a-z0-9]+", query))
    scored: list[tuple[int, dict[str, Any]]] = []

    for item in _HS_TRIAGE_CATALOG:
        score = 0
        for kw in item["keywords"]:
            if kw in query:
                score += 3 if " " in kw else 2
            elif kw in tokens:
                score += 1
        if item["hs8"].replace(".", "")[:4] in query.replace(".", ""):
            score += 5
        if score > 0:
            scored.append((score, item))

    scored.sort(key=lambda x: -x[0])
    top = [x[1] for x in scored[:4]]
    if not top:
        top = _HS_TRIAGE_CATALOG[:3]

    candidates = []
    for item in top:
        note, tag = item["corridor_notes"].get(corridor, ("Standard CEPA tariff lookup (confirm 8-digit sub-line)", "CHECK_SCHEDULE"))
        candidates.append(
            {
                "hs8": item["hs8"],
                "title": item["title"],
                "corridor": corridor,
                "cepa_2027_treatment": note,
                "risk_tag": tag,
                "adjacent_trap_warning": item["adjacent_trap"],
            }
        )

    return {
        "query": product_description,
        "corridor": corridor,
        "requires_customs_broker_confirmation": True,
        "candidates": candidates,
        "notice": "Indicative HS triage only — final 8/10-digit tariff classification must be confirmed by a licensed customs broker on ICEGATE / ABF Working Tariff.",
    }


# =====================================================================
# 5. DOWNSTREAM 5-YEAR CAROTAR / CEPA AUDIT RESPONSE VAULT
# =====================================================================

def build_audit_response_vault(
    *,
    shipment: ShipmentInput,
    verdict: OriginVerdict,
    doc_audit: dict[str, Any],
    drift_guard: dict[str, Any],
    dossier_text: str | None,
    receipt_bundle: dict[str, Any] | None,
    supplier_declaration_ref: str = "",
) -> dict[str, Any]:
    """Assemble a 5-year CAROTAR / CEPA 30-day customs audit response bundle."""
    today = _today_utc()
    retain_until = date(today.year + 5, today.month, min(today.day, 28)).isoformat()
    decl_expiry = date(today.year + 1, today.month, min(today.day, 28)).isoformat()

    vault_body = {
        "schema": "OpenOrigin-AuditVault/0.1",
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "statutory_retention_until": retain_until,
        "retention_basis": (
            "UAE–India CEPA Art. 3.24 & CAROTAR 2020 (5-year record retention; 30-day customs verification response) "
            "/ Australia–UAE CEPA Art. 3.25 (5-year record retention)."
        ),
        "shipment_id": shipment.shipment_id,
        "corridor": verdict.corridor,
        "exporter": shipment.exporter_name,
        "product": f"{shipment.product_name} (HS {shipment.product_hs_code})",
        "verdict_status": verdict.status,
        "best_rvc_pct": verdict.best_rvc_pct,
        "required_rvc_pct": verdict.best_rvc_required_pct,
        "bom_sha256": verdict.bom_sha256,
        "rulebook_sha256": verdict.rulebook_sha256,
        "supplier_declaration_attached": {
            "reference": supplier_declaration_ref.strip() or "Pending supplier signed PDF attachment",
            "valid_until": decl_expiry if supplier_declaration_ref.strip() else None,
        },
        "export_doc_audit_summary": {
            "overall_status": doc_audit["overall_status"],
            "checks_passed": doc_audit["checks_passed"],
            "checks_total": doc_audit["checks_total"],
            "discrepancy_count": len(doc_audit["discrepancies"]),
        },
        "drift_guard_baseline": {
            "risk_level": drift_guard["risk_level"],
            "break_even_foreign_cost_rise_pct": drift_guard["break_even_foreign_cost_rise_pct"],
            "break_even_foreign_cost_rise_aed": drift_guard["break_even_foreign_cost_rise_aed"],
        },
        "carotar_form_i_summary": {
            "statutory_basis": "Section 28DA Customs Act 1962 & CAROTAR 2020 Form I",
            "origin_criterion": verdict.psr_rule_code,
            "manufacturing_process": shipment.manufacturing_operation,
            "raw_material_origin_countries": sorted(
                {(b.origin_country or "UNVERIFIED").upper() for b in shipment.bom_lines if not b.is_indirect_material}
            ),
            "de_minimis_invoked": verdict.de_minimis_applied,
            "bilateral_cumulation_invoked": verdict.bilateral_cumulation_aed > 0,
            "intermediate_rollup_invoked": len(verdict.rollup_evaluations) > 0,
            "third_party_invoicing_declared": shipment.third_party_invoicing_declared,
            "direct_consignment_verified": (
                True
                if not shipment.third_country_transit
                else (shipment.transit_under_customs_control and shipment.transit_non_manipulation_cert)
            ),
        },
        "signed_openorigin_receipt": receipt_bundle,
        "dossier_text": dossier_text,
        "offline_verification_command": (
            "python tools/verify_origin_receipt.py dossier.txt receipt.openorigin.json public-key.txt"
        ),
    }
    canonical = json.dumps(vault_body, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return {
        "vault_sha256": hashlib.sha256(canonical).hexdigest(),
        **vault_body,
    }
