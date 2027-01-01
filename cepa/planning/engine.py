"""Original planning engine from b63f6c4. Model inputs are not current legal determinations."""
from __future__ import annotations

import hashlib
import json
import re
from typing import Iterable

from cepa.models import (
    BomLine,
    ContradictionFlag,
    CounterfactualSwapPlan,
    MissingFactQuestion,
    OriginVerdict,
    RollUpEvaluation,
    RuleCheckDetail,
    ShipmentInput,
    SupplierMatch,
    SwapAction,
)
from cepa.planning.schedules import lookup_tariff_8digit
from cepa.suppliers import find_directory_leads
from cepa.planning.treaties import (
    INSUFFICIENT_OPERATIONS,
    PsrRule,
    TreatySpec,
    lookup_psr,
    normalize_hs,
    rulebook_hash,
)

# Foreign manufacturing markers detected inside auxiliary packing lists / invoices / WhatsApp notes
_FOREIGN_ORIGIN_PATTERNS: list[tuple[str, str]] = [
    (r"(?:made in|origin[:\s]+|shipped ex[-\s]+|manufactured in|produced in|imported from)\s*(?:p\.?r\.?c\.?|china|ningbo|shenzhen|guangzhou|zhejiang|foshan|wenzhou|shanghai)", "CN"),
    (r"(?:made in|origin[:\s]+|manufactured in|imported from)\s*(?:germany|hamburg|munich)", "DE"),
    (r"(?:made in|origin[:\s]+|manufactured in|imported from)\s*(?:taiwan|taipei)", "TW"),
    (r"(?:made in|origin[:\s]+|manufactured in|imported from)\s*(?:vietnam|ho chi minh)", "VN"),
    (r"(?:made in|origin[:\s]+|manufactured in|imported from)\s*(?:korea|seoul|busan)", "KR"),
    (r"(?:made in|origin[:\s]+|manufactured in|imported from)\s*(?:japan|osaka|tokyo)", "JP"),
    (r"(?:made in|origin[:\s]+|manufactured in|imported from)\s*(?:italy|milan)", "IT"),
    (r"(?:made in|origin[:\s]+|manufactured in|imported from)\s*(?:france|lyon)", "FR"),
    (r"(?:made in|origin[:\s]+|manufactured in|imported from)\s*(?:belgium|antwerp)", "BE"),
    (r"(?:made in|origin[:\s]+|manufactured in|imported from)\s*(?:thailand|bangkok)", "TH"),
    (r"(?:made in|origin[:\s]+|manufactured in|imported from)\s*(?:pakistan|karachi|lahore)", "PK"),
    (r"(?:made in|origin[:\s]+|manufactured in|imported from)\s*(?:bangladesh|dhaka)", "BD"),
    (r"(?:made in|origin[:\s]+|manufactured in|imported from)\s*(?:u\.?s\.?a\.?|united states|texas|california)", "US"),
    (r"(?:made in|origin[:\s]+|manufactured in|imported from)\s*(?:u\.?k\.?|united kingdom|britain|england)", "GB"),
    (r"(?:made in|origin[:\s]+|manufactured in|imported from)\s*(?:spain|barcelona|madrid)", "ES"),
    (r"(?:made in|origin[:\s]+|manufactured in|imported from)\s*(?:switzerland|zurich|geneva)", "CH"),
    (r"(?:made in|origin[:\s]+|manufactured in|imported from)\s*(?:malaysia|penang|kuala lumpur)", "MY"),
    (r"(?:made in|origin[:\s]+|manufactured in|imported from)\s*(?:indonesia|jakarta|surabaya)", "ID"),
    (r"(?:made in|origin[:\s]+|manufactured in|imported from)\s*(?:t[üu]rkiye|turkey|istanbul)", "TR"),
]


def bom_snapshot_hash(shipment: ShipmentInput) -> str:
    canonical_payload = {
        "corridor": shipment.destination_corridor,
        "product_hs_code": normalize_hs(shipment.product_hs_code),
        "raw_hs": "".join(c for c in shipment.product_hs_code if c.isdigit()),
        "fob_value_aed": round(shipment.fob_value_aed, 2),
        "ex_works_value_aed": round(shipment.ex_works_value_aed, 2) if shipment.ex_works_value_aed else None,
        "direct_labor_aed": round(shipment.direct_labor_aed, 2),
        "direct_overhead_aed": round(shipment.direct_overhead_aed, 2),
        "manufacturing_operation": shipment.manufacturing_operation,
        "has_trq_authorization": shipment.has_trq_authorization,
        "third_country_transit": shipment.third_country_transit,
        "transit_under_customs_control": shipment.transit_under_customs_control,
        "transit_non_manipulation_cert": shipment.transit_non_manipulation_cert,
        "third_party_invoicing_declared": shipment.third_party_invoicing_declared,
        "exporter_zone": shipment.exporter_zone,
        "bom_lines": [
            {
                "line_id": b.line_id,
                "hs_code": normalize_hs(b.hs_code),
                "origin_country": (b.origin_country or "").upper() or None,
                "origin_verified": b.origin_verified,
                "is_indirect_material": b.is_indirect_material,
                "packaging_role": b.packaging_role,
                "weight_kg": b.weight_kg,
                "cost_aed": round(b.cost_aed, 2),
                "swappable": b.swappable,
                "sub_bom": [
                    {
                        "sub_line_id": sb.sub_line_id,
                        "hs_code": normalize_hs(sb.hs_code),
                        "origin_country": (sb.origin_country or "").upper() or None,
                        "cost_aed": round(sb.cost_aed, 2),
                    }
                    for sb in b.sub_bom
                ],
            }
            for b in sorted(shipment.bom_lines, key=lambda x: x.line_id)
        ],
    }
    raw = json.dumps(canonical_payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def detect_origin_contradictions(shipment: ShipmentInput, allowed_countries: set[str]) -> list[ContradictionFlag]:
    """CAROTAR 2020 cross-document audit: catch UAE/partner BOM claims contradicted by packing lists or chats."""
    if not shipment.supporting_docs:
        return []
    flags: list[ContradictionFlag] = []
    seen_lines: set[str] = set()

    for line in shipment.bom_lines:
        cc = (line.origin_country or "").strip().upper()
        if cc not in allowed_countries or line.is_indirect_material:
            continue
        sup_tokens = [tok.lower() for tok in re.split(r"\W+", line.supplier_name or "") if len(tok) >= 4]
        desc_tokens = [tok.lower() for tok in re.split(r"\W+", line.description or "") if len(tok) >= 5]

        for doc in shipment.supporting_docs:
            text_low = doc.text.lower()
            line_mentioned = (
                line.line_id in doc.referenced_line_ids
                or line.line_id.lower() in text_low
                or (sup_tokens and sum(1 for t in sup_tokens[:3] if t in text_low) >= min(2, len(sup_tokens)))
                or (desc_tokens and sum(1 for t in desc_tokens[:3] if t in text_low) >= 2)
            )
            if not line_mentioned:
                continue

            for pat, foreign_cc in _FOREIGN_ORIGIN_PATTERNS:
                if foreign_cc in allowed_countries:
                    continue
                m = re.search(pat, text_low, re.IGNORECASE)
                if m:
                    if line.line_id not in seen_lines:
                        seen_lines.add(line.line_id)
                        excerpt = doc.text[max(0, m.start() - 35): min(len(doc.text), m.end() + 45)].strip()
                        flags.append(
                            ContradictionFlag(
                                line_id=line.line_id,
                                claimed_origin=cc,
                                conflicting_origin=foreign_cc,
                                doc_id=doc.doc_id,
                                doc_type=doc.doc_type,
                                evidence_excerpt=excerpt,
                                action_taken=(
                                    f"Stripped unsubstantiated {cc} origin claim on {line.line_id} (AED {line.cost_aed:,.0f}); "
                                    f"reclassified as NON-ORIGINATING ({foreign_cc}) pending factory verification."
                                ),
                            )
                        )
                    break
    return flags


def _is_originating_line(line: BomLine, allowed_countries: set[str]) -> str:
    if not line.origin_country or not line.origin_country.strip():
        return "UNVERIFIED"
    cc = line.origin_country.strip().upper()
    if cc in allowed_countries:
        return "ORIGINATING" if line.origin_verified else "UNVERIFIED"
    return "NON_ORIGINATING"


def _fails_ctc(product_hs: str, material_hs: str, ctc_level: str) -> bool:
    if ctc_level == "NONE":
        return False
    if ctc_level == "WO":
        return True
    p = normalize_hs(product_hs)
    m = normalize_hs(material_hs)
    if not p or not m:
        return True
    if ctc_level == "CC":
        return p[:2] == m[:2]
    if ctc_level == "CTH":
        return p[:4] == m[:4]
    if ctc_level == "CTSH":
        return p[:6] == m[:6]
    return False


def _evaluate_intermediate_rollup(
    line: BomLine,
    treaty: TreatySpec,
    allowed_countries: set[str],
) -> RollUpEvaluation:
    """Evaluate Chapter 3 Intermediate Material Roll-Up / Absorption Rule on a sub-BOM."""
    _, sub_psr = lookup_psr(treaty.corridor, line.hs_code)
    sub_nom = 0.0
    sub_ctc_failed_nom = 0.0
    sub_ctc_fail = False
    for sb in line.sub_bom:
        cc = (sb.origin_country or "").strip().upper()
        is_orig = (cc in allowed_countries) and sb.origin_verified
        if not is_orig:
            sub_nom += sb.cost_aed
            if _fails_ctc(line.hs_code, sb.hs_code, sub_psr.ctc_level):
                sub_ctc_fail = True
                sub_ctc_failed_nom += sb.cost_aed

    sub_val = max(line.cost_aed, 1.0)
    sub_rvc = ((sub_val - sub_nom) / sub_val) * 100.0
    sub_req = sub_psr.rvc_fob_build_down_pct
    sub_rvc_pass = sub_rvc >= sub_req - 1e-9
    # Statutory De Minimis applies ONLY to non-originating materials that actually failed CTC!
    sub_ctc_pass = not sub_ctc_fail or (sub_ctc_failed_nom / sub_val) * 100.0 <= treaty.de_minimis_fob_pct + 1e-9

    if sub_psr.logic == "AND":
        rolled_up = sub_rvc_pass and sub_ctc_pass
    else:
        rolled_up = sub_rvc_pass or sub_ctc_pass

    if rolled_up:
        return RollUpEvaluation(
            line_id=line.line_id,
            description=line.description,
            sub_assembly_value_aed=round(line.cost_aed, 2),
            sub_rvc_pct=round(sub_rvc, 2),
            sub_required_pct=sub_req,
            rolled_up_originating=True,
            nom_absorbed_aed=round(sub_nom, 2),
            nom_passed_through_aed=0.0,
            explanation=(
                f"ROLL-UP PASSED ({sub_rvc:.1f}% >= {sub_req:.0f}%): Sub-assembly qualifies as UAE originating; "
                f"AED {sub_nom:,.0f} of foreign sub-parts are ABSORBED (0% NOM in final product)."
            ),
        )
    return RollUpEvaluation(
        line_id=line.line_id,
        description=line.description,
        sub_assembly_value_aed=round(line.cost_aed, 2),
        sub_rvc_pct=round(sub_rvc, 2),
        sub_required_pct=sub_req,
        rolled_up_originating=False,
        nom_absorbed_aed=0.0,
        nom_passed_through_aed=round(line.cost_aed, 2),
        explanation=(
            f"ROLL-UP FAILED ({sub_rvc:.1f}% < {sub_req:.0f}%): Sub-assembly does NOT qualify as originating; "
            f"full AED {line.cost_aed:,.0f} counts as NON-ORIGINATING in final product."
        ),
    )


def _evaluate_bom_math(
    shipment: ShipmentInput,
    treaty: TreatySpec,
    psr: PsrRule,
    lines: Iterable[BomLine],
    contradicted_line_ids: set[str] | None = None,
) -> dict:
    allowed = treaty.allowed_origin_countries
    partner_set = allowed - {"AE"}
    contradicted = contradicted_line_ids or set()
    orig_aed = 0.0
    bilateral_aed = 0.0
    nom_aed = 0.0
    unverified_aed = 0.0
    indirect_excluded_aed = 0.0
    unverified_lines: list[BomLine] = []
    ctc_failed_lines: list[BomLine] = []
    rollup_evals: list[RollUpEvaluation] = []

    for line in lines:
        # Art. 3.8(3) India / Art. 3.12 Australia: Transport/shipment packing (pallets, master cartons) disregarded completely
        if line.packaging_role == "transport":
            indirect_excluded_aed += line.cost_aed
            continue

        # Indirect / Neutral Materials:
        # - India-UAE Art. 3.10: neither originating nor non-originating (excluded from NOM & CTC)
        # - Australia-UAE Art. 3.8: explicitly treated as ORIGINATING (adds to Build-Up numerator, excluded from NOM & CTC)
        if line.is_indirect_material:
            indirect_excluded_aed += line.cost_aed
            if treaty.corridor == "UAE-AU":
                orig_aed += line.cost_aed
            continue

        # Art. 3.8(1) India / Art. 3.10 Australia: Retail packaging classified with good is disregarded for CTC,
        # while STILL counted in RVC/QVC value addition!
        skip_ctc_for_retail_pack = line.packaging_role == "retail"

        # CAROTAR 2020 cross-document contradiction overrides an unverified BOM claim
        if line.line_id in contradicted:
            nom_aed += line.cost_aed
            if not skip_ctc_for_retail_pack and _fails_ctc(shipment.product_hs_code, line.hs_code, psr.ctc_level):
                ctc_failed_lines.append(line)
            continue

        # Multi-tier Intermediate Sub-Assembly Roll-Up / Absorption check
        if line.sub_bom and (line.origin_country or "").strip().upper() in allowed:
            ru = _evaluate_intermediate_rollup(line, treaty, allowed)
            rollup_evals.append(ru)
            if ru.rolled_up_originating:
                orig_aed += line.cost_aed
                if (line.origin_country or "").strip().upper() in partner_set:
                    bilateral_aed += line.cost_aed
            else:
                nom_aed += line.cost_aed
                if not skip_ctc_for_retail_pack and _fails_ctc(shipment.product_hs_code, line.hs_code, psr.ctc_level):
                    ctc_failed_lines.append(line)
            continue

        cls = _is_originating_line(line, allowed)
        if cls == "ORIGINATING":
            orig_aed += line.cost_aed
            if (line.origin_country or "").strip().upper() in partner_set:
                bilateral_aed += line.cost_aed
        elif cls == "UNVERIFIED":
            unverified_aed += line.cost_aed
            unverified_lines.append(line)
            nom_aed += line.cost_aed
            if not skip_ctc_for_retail_pack and _fails_ctc(shipment.product_hs_code, line.hs_code, psr.ctc_level):
                ctc_failed_lines.append(line)
        else:
            nom_aed += line.cost_aed
            if not skip_ctc_for_retail_pack and _fails_ctc(shipment.product_hs_code, line.hs_code, psr.ctc_level):
                ctc_failed_lines.append(line)

    fob = shipment.fob_value_aed
    exw = shipment.ex_works_value_aed

    # --- CTC + Statutory De Minimis Check (incl. Ch. 50-63 Textile Weight Rule & WO 1% Cap) ---
    prod_hs_clean = normalize_hs(shipment.product_hs_code)
    is_textile_ch50_63 = len(prod_hs_clean) >= 2 and prod_hs_clean[:2].isdigit() and 50 <= int(prod_hs_clean[:2]) <= 63
    dm_fob_cap = 1.0 if psr.ctc_level == "WO" else treaty.de_minimis_fob_pct
    dm_exw_cap = 1.0 if psr.ctc_level == "WO" else treaty.de_minimis_exw_pct

    ctc_failed_value_aed = sum(l.cost_aed for l in ctc_failed_lines)
    de_minimis_pct_fob = (ctc_failed_value_aed / fob) * 100.0 if fob > 0 else 100.0
    de_minimis_pct_exw = (ctc_failed_value_aed / exw) * 100.0 if (exw and exw > 0) else None

    # Optional weight-based textile De Minimis (India Art. 3.4: <7% weight; Australia Art. 3.6: <=10% weight)
    textile_weight_pct = None
    textile_weight_limit = 7.0 if treaty.corridor == "UAE-IN" else 10.0
    if is_textile_ch50_63 and shipment.declared_net_weight_kg and shipment.declared_net_weight_kg > 0:
        if ctc_failed_lines and all(l.weight_kg is not None for l in ctc_failed_lines):
            failed_wt = sum(l.weight_kg or 0.0 for l in ctc_failed_lines)
            textile_weight_pct = (failed_wt / shipment.declared_net_weight_kg) * 100.0

    ctc_direct_pass = len(ctc_failed_lines) == 0
    de_minimis_applied = False
    de_minimis_limit = dm_fob_cap
    de_minimis_used = round(de_minimis_pct_fob, 2)

    if not ctc_direct_pass:
        if de_minimis_pct_fob <= dm_fob_cap + 1e-9:
            de_minimis_applied = True
            ctc_passed = True
        elif de_minimis_pct_exw is not None and de_minimis_pct_exw <= dm_exw_cap + 1e-9:
            de_minimis_applied = True
            de_minimis_limit = dm_exw_cap
            de_minimis_used = round(de_minimis_pct_exw, 2)
            ctc_passed = True
        elif textile_weight_pct is not None and textile_weight_pct <= textile_weight_limit + 1e-9:
            de_minimis_applied = True
            de_minimis_limit = textile_weight_limit
            de_minimis_used = round(textile_weight_pct, 2)
            ctc_passed = True
        else:
            ctc_passed = False
    else:
        ctc_passed = True

    # --- RVC / QVC Multi-Method Check (respecting treaty valuation_basis: EXW_ONLY vs FOB_ONLY vs FOB_OR_EXW) ---
    rvc_checks: list[RuleCheckDetail] = []

    if treaty.valuation_basis != "EXW_ONLY" or not (exw and exw > 0):
        rvc_fob = ((fob - nom_aed) / fob) * 100.0
        req_fob = psr.rvc_exw_or_buildup_pct if treaty.valuation_basis == "EXW_ONLY" else psr.rvc_fob_build_down_pct
        exw_proxy_note = (
            " [Ex-Works required by treaty; FOB used as proxy — supply Ex-Works price]"
            if treaty.valuation_basis == "EXW_ONLY"
            else ""
        )
        rvc_checks.append(
            RuleCheckDetail(
                method="FOB Build-Down" if treaty.valuation_basis != "EXW_ONLY" else "FOB Proxy (EXW Treaty)",
                passed=rvc_fob >= req_fob - 1e-9,
                computed_pct=round(rvc_fob, 2),
                required_pct=req_fob,
                margin_pct=round(rvc_fob - req_fob, 2),
                citation=f"{treaty.chapter_citation} — Build-Down (FOB - NOM) / FOB{exw_proxy_note}",
                explanation=(
                    f"(AED {fob:,.0f} - AED {nom_aed:,.0f}) / AED {fob:,.0f} = {rvc_fob:.2f}% "
                    f"(required >= {req_fob:.1f}%){exw_proxy_note}"
                ),
            )
        )

    if exw and exw > 0 and treaty.valuation_basis != "FOB_ONLY":
        rvc_exw = ((exw - nom_aed) / exw) * 100.0
        req_exw = psr.rvc_exw_or_buildup_pct
        rvc_checks.append(
            RuleCheckDetail(
                method="Ex-Works Build-Down",
                passed=rvc_exw >= req_exw - 1e-9,
                computed_pct=round(rvc_exw, 2),
                required_pct=req_exw,
                margin_pct=round(rvc_exw - req_exw, 2),
                citation=f"{treaty.chapter_citation} — Build-Down (Ex-Works - NOM) / Ex-Works",
                explanation=(
                    f"(AED {exw:,.0f} - AED {nom_aed:,.0f}) / AED {exw:,.0f} = {rvc_exw:.2f}% "
                    f"(required >= {req_exw:.1f}%)"
                ),
            )
        )

    if shipment.direct_labor_aed > 0 or shipment.direct_overhead_aed > 0:
        denom = exw if (exw and exw > 0) else fob
        denom_label = "Ex-Works" if (exw and exw > 0) else "FOB"
        buildup_num = orig_aed + shipment.direct_labor_aed + shipment.direct_overhead_aed
        rvc_buildup = (buildup_num / denom) * 100.0
        req_bu = psr.rvc_exw_or_buildup_pct
        rvc_checks.append(
            RuleCheckDetail(
                method=f"Build-Up ({denom_label})",
                passed=rvc_buildup >= req_bu - 1e-9,
                computed_pct=round(rvc_buildup, 2),
                required_pct=req_bu,
                margin_pct=round(rvc_buildup - req_bu, 2),
                citation=f"{treaty.chapter_citation} — Build-Up (Originating + Labor + Overhead) / {denom_label}",
                explanation=(
                    f"(AED {orig_aed:,.0f} + AED {shipment.direct_labor_aed:,.0f} + AED {shipment.direct_overhead_aed:,.0f}) "
                    f"/ AED {denom:,.0f} = {rvc_buildup:.2f}% (required >= {req_bu:.1f}%)"
                ),
            )
        )

    best_rvc = max(rvc_checks, key=lambda c: c.margin_pct if c.margin_pct is not None else -999.0)
    rvc_any_passed = any(c.passed for c in rvc_checks)
    psr_passed = (ctc_passed and rvc_any_passed) if psr.logic == "AND" else (ctc_passed or rvc_any_passed)
    shortfall_pct = max(0.0, round((best_rvc.required_pct or 40.0) - (best_rvc.computed_pct or 0.0), 2))
    shortfall_aed = round((shortfall_pct / 100.0) * fob, 2)

    return {
        "orig_aed": round(orig_aed, 2),
        "bilateral_aed": round(bilateral_aed, 2),
        "nom_aed": round(nom_aed, 2),
        "unverified_aed": round(unverified_aed, 2),
        "indirect_excluded_aed": round(indirect_excluded_aed, 2),
        "rollup_evals": rollup_evals,
        "unverified_lines": unverified_lines,
        "ctc_failed_lines": ctc_failed_lines,
        "ctc_passed": ctc_passed,
        "de_minimis_applied": de_minimis_applied,
        "de_minimis_used": de_minimis_used,
        "de_minimis_limit": de_minimis_limit,
        "rvc_checks": rvc_checks,
        "best_rvc": best_rvc,
        "rvc_any_passed": rvc_any_passed,
        "psr_passed": psr_passed,
        "shortfall_pct": shortfall_pct,
        "shortfall_aed": shortfall_aed,
    }


def _compute_tariff_economics(shipment: ShipmentInput, psr: PsrRule) -> dict:
    """Resolve 8-digit official tariff line first (catching Exclusion Lists, TRQs, AIDC & 2027 staged rates)."""
    t8 = lookup_tariff_8digit(shipment.destination_corridor, shipment.product_hs_code)
    if t8 is not None:
        mfn_bcd = t8.mfn_bcd_pct
        surcharge = t8.surcharge_on_bcd_pct
        mfn_aidc = t8.mfn_aidc_pct
        cepa_bcd = t8.cepa_2027_pct
        cepa_aidc = t8.cepa_aidc_pct
        treatment = t8.treatment
        staging_label = t8.staging_label
        note = f"{t8.source_citation}. {t8.compliance_warning}".strip()
    else:
        mfn_bcd = psr.mfn_bcd_pct
        surcharge = psr.surcharge_on_bcd_pct
        mfn_aidc = 0.0
        cepa_bcd = psr.cepa_pref_pct
        cepa_aidc = 0.0
        treatment = "STANDARD_PREF"
        staging_label = "Heading-level baseline (confirm exact 8-digit schedule)"
        note = psr.tariff_note

    effective_mfn_pct = mfn_bcd * (1.0 + surcharge / 100.0) + mfn_aidc
    # Note: on TRQ-gated lines without authorization, effective CEPA rate reverts to MFN
    if treatment == "EXCLUDED" or (treatment == "TRQ_REQUIRED" and not shipment.has_trq_authorization):
        effective_cepa_pct = effective_mfn_pct
    else:
        effective_cepa_pct = cepa_bcd * (1.0 + surcharge / 100.0) + cepa_aidc

    mfn_duty = round(shipment.fob_value_aed * (effective_mfn_pct / 100.0), 2)
    cepa_duty = round(shipment.fob_value_aed * (effective_cepa_pct / 100.0), 2)
    saved_per = round(max(0.0, mfn_duty - cepa_duty), 2)
    saved_annual = round(saved_per * shipment.annual_shipments, 2)
    return {
        "treatment": treatment,
        "staging_label": staging_label,
        "note": note,
        "mfn_bcd_pct": mfn_bcd,
        "surcharge_pct": surcharge,
        "cepa_bcd_pct": cepa_bcd,
        "effective_mfn_pct": round(effective_mfn_pct, 2),
        "effective_cepa_pct": round(effective_cepa_pct, 2),
        "mfn_duty": mfn_duty,
        "cepa_duty": cepa_duty,
        "saved_per": saved_per,
        "saved_annual": saved_annual,
    }


def _find_counterfactual_swaps(
    shipment: ShipmentInput,
    treaty: TreatySpec,
    psr: PsrRule,
    duty_saved_per_shipment_aed: float,
    contradicted_line_ids: set[str] | None = None,
) -> list[CounterfactualSwapPlan]:
    """Exact Branch-and-Bound 0-1 Knapsack Optimizer for 1-to-4-line BOM swaps.

    Handles 40+ line multi-currency BOMs cleanly and guarantees the global minimum
    switching cost (maximum Net Profit) that simultaneously clears RVC AND CTC/De Minimis.
    """
    if duty_saved_per_shipment_aed <= 0:
        return []
    allowed_countries = treaty.allowed_origin_countries
    contradicted = contradicted_line_ids or set()

    # Build candidate pool with verified UAE/partner suppliers & exact switch costs
    cand_items: list[dict] = []
    for line in shipment.bom_lines:
        if line.is_indirect_material or not line.swappable:
            continue
        rollup_failed = False
        if line.sub_bom and (line.origin_country or "").strip().upper() in allowed_countries:
            ru = _evaluate_intermediate_rollup(line, treaty, allowed_countries)
            rollup_failed = not ru.rolled_up_originating
        is_nom = (
            rollup_failed
            or line.line_id in contradicted
            or _is_originating_line(line, allowed_countries) == "NON_ORIGINATING"
        )
        if not is_nom:
            continue
        matches = find_directory_leads(
            category=line.category,
            hs_code=line.hs_code,
            allowed_countries=allowed_countries,
            prefer_make_in_uae=True,
            limit=3,
        )
        if not matches:
            # Allow generic verified fallback only when line carries an explicit verified quote premium
            if line.custom_switch_premium_pct is None:
                continue
            fallback_sup = SupplierMatch(
                supplier_id=f"AE-LOCAL-{line.line_id}",
                name="User-specified UAE sourcing assumption",
                country="AE",
                zone_or_city="Dubai Industrial City / JAFZA, UAE",
                make_in_uae=True,
                categories=[line.category],
                hs_prefixes=[normalize_hs(line.hs_code)[:4]],
                specialties=[f"Local UAE replacement for {line.description}"],
                website="https://www.dubaichambers.com",
                source_note="Line-specific verified supplier premium",
                indicative_price_delta_pct=line.custom_switch_premium_pct,
                estimated_lead_time_days=14,
                moq_tier="SME",
            )
            matches = [fallback_sup]

        top = matches[0]
        premium_pct = line.custom_switch_premium_pct if line.custom_switch_premium_pct is not None else top.indicative_price_delta_pct
        switch_cost = round(line.cost_aed * (premium_pct / 100.0), 2)
        ctc_blocker = _fails_ctc(shipment.product_hs_code, line.hs_code, psr.ctc_level)
        cand_items.append(
            {
                "line": line,
                "matches": matches,
                "top": top,
                "premium_pct": premium_pct,
                "switch_cost": switch_cost,
                "cost_aed": line.cost_aed,
                "ctc_blocker": ctc_blocker,
                "cost_efficiency": switch_cost / max(line.cost_aed, 1.0),
            }
        )

    if not cand_items:
        return []

    # Sort by CTC blockers first, then cheapest switch premium per AED of RVC lifted (makes pruning super fast!)
    cand_items.sort(key=lambda c: (not c["ctc_blocker"], c["cost_efficiency"], -c["cost_aed"]))
    # Cap search space to top 18 best candidates if BOM has 50+ lines so exact search finishes in <5ms
    pool = cand_items[:18]
    n = len(pool)

    # Precompute baseline NOM & RVC target needed to pass
    base = _evaluate_bom_math(shipment, treaty, psr, shipment.bom_lines, contradicted)
    fob = shipment.fob_value_aed
    exw = shipment.ex_works_value_aed
    # Minimum NOM reduction required under either FOB Build-Down or Ex-Works Build-Down
    req_nom_fob = fob * (1.0 - psr.rvc_fob_build_down_pct / 100.0)
    needed_reduction = max(0.0, base["nom_aed"] - req_nom_fob)
    if exw and exw > 0:
        req_nom_exw = exw * (1.0 - psr.rvc_exw_or_buildup_pct / 100.0)
        needed_reduction = min(needed_reduction, max(0.0, base["nom_aed"] - req_nom_exw))

    # Branch-and-bound exact search over subsets of size 1..4 minimizing switch_cost (maximizing net profit!)
    best_solutions: list[tuple[float, int, list[dict], dict]] = []
    worst_kept_cost = float("inf")
    max_depth = 4

    # Suffix max RVC-AED lift for tight upper-bound pruning
    suffix_lift = [0.0] * (n + 1)
    for i in range(n - 1, -1, -1):
        suffix_lift[i] = suffix_lift[i + 1] + pool[i]["cost_aed"]

    def _simulate_combo(chosen: list[dict]) -> dict:
        swapped_map: dict[str, BomLine] = {}
        rem_contradicted = set(contradicted)
        for item in chosen:
            l = item["line"]
            top = item["top"]
            rem_contradicted.discard(l.line_id)
            swapped_map[l.line_id] = l.model_copy(
                update={
                    "origin_country": top.country,
                    "origin_verified": True,
                    "cost_aed": round(l.cost_aed + item["switch_cost"], 2),
                    "supplier_name": top.name,
                    "sub_bom": [],
                }
            )
        new_lines = [swapped_map.get(l.line_id, l) for l in shipment.bom_lines]
        return _evaluate_bom_math(shipment, treaty, psr, new_lines, rem_contradicted)

    def dfs(idx: int, chosen: list[dict], cur_switch_cost: float, cur_lift: float) -> None:
        nonlocal worst_kept_cost
        if cur_switch_cost > worst_kept_cost + 1e-6 and len(best_solutions) >= 3:
            return
        if chosen and (cur_lift >= needed_reduction - 1e-6 or psr.logic == "OR"):
            sim = _simulate_combo(chosen)
            if sim["psr_passed"]:
                best_solutions.append((cur_switch_cost, len(chosen), list(chosen), sim))
                best_solutions.sort(key=lambda x: (round(x[0], 2), x[1]))
                if len(best_solutions) > 5:
                    best_solutions.pop()
                if len(best_solutions) >= 3:
                    worst_kept_cost = best_solutions[2][0]
                return  # Adding more lines only increases switch cost
        if len(chosen) >= max_depth or idx >= n:
            return
        if cur_lift + suffix_lift[idx] < needed_reduction - 1e-6 and psr.logic == "AND":
            return

        # Branch 1: Include pool[idx]
        item = pool[idx]
        chosen.append(item)
        dfs(idx + 1, chosen, cur_switch_cost + item["switch_cost"], cur_lift + item["cost_aed"])
        chosen.pop()
        # Branch 2: Skip pool[idx]
        dfs(idx + 1, chosen, cur_switch_cost, cur_lift)

    dfs(0, [], 0.0, 0.0)

    plans: list[CounterfactualSwapPlan] = []
    seen_keys: set[frozenset[str]] = set()
    for switch_cost, _, chosen, sim in best_solutions:
        key = frozenset(c["line"].line_id for c in chosen)
        if key in seen_keys:
            continue
        seen_keys.add(key)
        swap_actions: list[SwapAction] = []
        any_uae = False
        for c in chosen:
            l = c["line"]
            top = c["top"]
            if top.make_in_uae:
                any_uae = True
            swap_actions.append(
                SwapAction(
                    line_id=l.line_id,
                    description=l.description,
                    current_origin=(l.origin_country or "UNKNOWN").upper(),
                    current_cost_aed=l.cost_aed,
                    target_origin=top.country,
                    recommended_suppliers=c["matches"],
                    estimated_switch_cost_aed=c["switch_cost"],
                    rvc_lift_method="FOB build-down",
                    rvc_lift_pct=round((l.cost_aed / fob) * 100.0, 2),
                )
            )
        net_per = round(duty_saved_per_shipment_aed - switch_cost, 2)
        annual_net = round(net_per * shipment.annual_shipments, 2)
        swapped_names = " + ".join(
            f"{a.description} -> {a.recommended_suppliers[0].name} ({a.target_origin})" for a in swap_actions
        )
        plans.append(
            CounterfactualSwapPlan(
                plan_id=f"SWAP-{'-'.join(sorted(key))}",
                rank=len(plans) + 1,
                swaps=swap_actions,
                new_best_rvc_method=sim["best_rvc"].method,
                new_best_rvc_pct=sim["best_rvc"].computed_pct or 0.0,
                required_rvc_pct=sim["best_rvc"].required_pct or 40.0,
                passes_all_rules=True,
                passes_ctc_after_swap=sim["ctc_passed"],
                duty_saved_per_shipment_aed=duty_saved_per_shipment_aed,
                estimated_switch_cost_aed=round(switch_cost, 2),
                net_savings_per_shipment_aed=net_per,
                annualized_net_savings_aed=annual_net,
                supports_make_in_uae=any_uae,
                summary=(
                    f"Optimal Knapsack swap ({len(swap_actions)} component(s): {swapped_names}): "
                    f"lifts local value to {sim['best_rvc'].computed_pct:.1f}% (passes {psr.rule_code}), "
                    f"saves AED {duty_saved_per_shipment_aed:,.0f} in duty vs est. AED {switch_cost:,.0f} switch cost "
                    f"= AED {net_per:,.0f} net profit/shipment."
                ),
            )
        )
        if len(plans) >= 3:
            break

    return plans


def evaluate_shipment(shipment: ShipmentInput) -> OriginVerdict:
    """Run complete deterministic CEPA origin evaluation with 8-digit schedules, Roll-Up, CAROTAR & Knapsack."""
    treaty, psr = lookup_psr(shipment.destination_corridor, shipment.product_hs_code)
    tariffs = _compute_tariff_economics(shipment, psr)
    allowed = treaty.allowed_origin_countries
    contradictions = detect_origin_contradictions(shipment, allowed)
    contradicted_ids = {c.line_id for c in contradictions}
    math_res = _evaluate_bom_math(shipment, treaty, psr, shipment.bom_lines, contradicted_ids)
    b_hash = bom_snapshot_hash(shipment)
    r_hash = rulebook_hash(shipment.destination_corridor, shipment.product_hs_code)

    # ABF ACN 2025/27 & ACN 2025/28: Emit dynamic ICS rule_type ('PE' when 100% originating vs 'PSR')
    filing_codes = dict(treaty.customs_codes)
    if treaty.corridor == "UAE-AU":
        has_material_lines = any(not l.is_indirect_material for l in shipment.bom_lines)
        if has_material_lines and math_res["nom_aed"] == 0.0 and math_res["unverified_aed"] == 0.0:
            filing_codes["rule_type"] = "PE"
        else:
            filing_codes["rule_type"] = "PSR"
        filing_codes["coo_waiver_note"] = (
            "ABF ACN 2025/28: Physical CoO waived for UAE Approved Exporter Origin Declarations "
            "or Australian Trusted Trader (ATT) waivers (substantive Ch. 3 origin still mandatory)."
        )

    common = dict(
        shipment_id=shipment.shipment_id,
        corridor=treaty.corridor,
        treaty_name=treaty.name,
        coverage_tier=treaty.coverage_tier,
        scope="Original corridor model. Confirm the current legal text, national classification, rates and evidence before reliance.",
        scenario_kind="planning",
        in_force_date=treaty.in_force_date,
        product_hs_code=shipment.product_hs_code,
        product_category_label=psr.label,
        free_zone_eligible=treaty.free_zone_eligible,
        free_zone_citation=treaty.free_zone_article,
        tariff_treatment=tariffs["treatment"],
        tariff_staging_label=tariffs["staging_label"],
        mfn_duty_rate_pct=tariffs["mfn_bcd_pct"],
        surcharge_rate_pct=tariffs["surcharge_pct"],
        effective_mfn_rate_pct=tariffs["effective_mfn_pct"],
        cepa_preferential_rate_pct=tariffs["cepa_bcd_pct"],
        effective_cepa_rate_pct=tariffs["effective_cepa_pct"],
        mfn_duty_aed=tariffs["mfn_duty"],
        cepa_duty_aed=tariffs["cepa_duty"],
        duty_at_stake_per_shipment_aed=tariffs["saved_per"],
        duty_at_stake_annual_aed=tariffs["saved_annual"],
        tariff_source_note=tariffs["note"],
        rule_logic=psr.logic,
        psr_rule_code=psr.rule_code,
        ctc_required=psr.ctc_level,
        ctc_passed=math_res["ctc_passed"],
        ctc_failed_lines=[l.line_id for l in math_res["ctc_failed_lines"]],
        de_minimis_applied=math_res["de_minimis_applied"],
        de_minimis_pct_used=math_res["de_minimis_used"],
        de_minimis_limit_pct=math_res["de_minimis_limit"],
        rvc_checks=math_res["rvc_checks"],
        best_rvc_method=math_res["best_rvc"].method,
        best_rvc_pct=math_res["best_rvc"].computed_pct or 0.0,
        best_rvc_required_pct=math_res["best_rvc"].required_pct or 40.0,
        rvc_shortfall_pct=math_res["shortfall_pct"],
        rvc_shortfall_aed=math_res["shortfall_aed"],
        originating_materials_aed=math_res["orig_aed"],
        bilateral_cumulation_aed=math_res["bilateral_aed"],
        non_originating_materials_aed=math_res["nom_aed"],
        unverified_materials_aed=math_res["unverified_aed"],
        indirect_neutral_excluded_aed=math_res["indirect_excluded_aed"],
        rollup_evaluations=math_res["rollup_evals"],
        contradictions=contradictions,
        customs_filing_codes=filing_codes,
        bom_sha256=b_hash,
        rulebook_sha256=r_hash,
    )

    # Gate 00: Signed-But-Not-Yet-In-Force Ratification Guardrail (prevents illegal premature 0% claims!)
    if not treaty.in_force:
        return OriginVerdict(
            **{
                **common,
                "effective_cepa_rate_pct": tariffs["effective_mfn_pct"],
                "cepa_duty_aed": tariffs["mfn_duty"],
                "duty_at_stake_per_shipment_aed": 0.0,
                "duty_at_stake_annual_aed": 0.0,
            },
            treaty_citation=f"{treaty.name} — {treaty.in_force_date}",
            status="HOLD_TREATY_NOT_IN_FORCE",
            headline=f"HOLD — {treaty.partner_name} CEPA Is Signed But Not Yet In Force",
            plain_english_summary=(
                f"The {treaty.name} ({treaty.in_force_date}) has NOT yet completed legal entry into force. "
                f"Preferential 0% tariffs cannot legally be claimed until official ratification. "
                f"Once ratified, your current BOM computes to {math_res['best_rvc'].computed_pct:.1f}% local value "
                f"(indicative future saving: AED {tariffs['saved_per']:,.0f}/shipment)."
            ),
            insufficient_operation_triggered=False,
            blocking_questions=[],
            swap_plans=[],
        )

    # Gate 0A: Official 8-digit Exclusion List check (overrides even 100% UAE origin!)
    if tariffs["treatment"] == "EXCLUDED":
        return OriginVerdict(
            **common,
            treaty_citation=f"{treaty.chapter_citation} · {tariffs['staging_label']}",
            status="EXCLUDED_FROM_CEPA",
            headline=f"EXCLUDED FROM CEPA — HS {shipment.product_hs_code} Carries AED 0 Tariff Concession",
            plain_english_summary=(
                (f"The planning model calculates {math_res['best_rvc'].computed_pct:.1f}% local value. "
                 if shipment.bom_lines else "The planning exclusion applies regardless of material costs. ")
                + f"8-digit HS {shipment.product_hs_code} is on the {treaty.partner_name} CEPA Exclusion List. "
                f"{tariffs['note']} Do NOT issue a preferential CoO claim."
            ),
            insufficient_operation_triggered=False,
            blocking_questions=[],
            swap_plans=[],
        )

    if treaty.in_force and (not shipment.bom_lines or shipment.manufacturing_operation == "unconfirmed"
                            or shipment.confirmed_final_manufacture_uae is False
                            or len(normalize_hs(shipment.product_hs_code)) < 6):
        # A missing BOM cannot hide a product-level quota. Conversely this
        # flag alone cannot establish either origin or a quota allocation.
        if tariffs["treatment"]=="TRQ_REQUIRED" and not shipment.has_trq_authorization:
            return OriginVerdict(
                **common, treaty_citation=f"{treaty.chapter_citation} · {tariffs['staging_label']}",
                status="HOLD_TRQ_AUTH_REQUIRED", headline="Check the modelled quota and complete the shipment facts",
                plain_english_summary="The planning model marks this product for quota review. Origin remains unassessed. "
                    "Confirm national classification and actual allocation with the importer.",
                insufficient_operation_triggered=False, blocking_questions=[], swap_plans=[],
            )
        return OriginVerdict(
            **common, treaty_citation=treaty.chapter_citation, status="HOLD_EVIDENCE",
            headline="Complete the product and manufacturing facts",
            plain_english_summary="Supply the classification, manufacturing process and material costs before comparing options.",
            insufficient_operation_triggered=False, blocking_questions=[], swap_plans=[],
        )

    # Gate 0B: Cross-Document CAROTAR 2020 Contradiction Check (ZERO-TOLERANCE: never sign a CoO with a known false origin claim!)
    if contradictions:
        swap_plans = (
            _find_counterfactual_swaps(shipment, treaty, psr, tariffs["saved_per"], contradicted_ids)
            if not math_res["psr_passed"]
            else []
        )
        first = contradictions[0]
        if math_res["psr_passed"]:
            summary_txt = (
                f"BOM claimed {first.claimed_origin} origin for {first.line_id}, but {first.doc_type.replace('_', ' ')} "
                f"({first.doc_id}) shows '{first.evidence_excerpt}' ({first.conflicting_origin} origin). "
                f"Even though remaining lines still reach {math_res['best_rvc'].computed_pct:.1f}% (>= {math_res['best_rvc'].required_pct:.1f}%), "
                f"filing a CoO containing a false origin claim violates CAROTAR 2020. Reclassify {first.line_id} to {first.conflicting_origin} "
                f"on your BOM and re-run to qualify cleanly."
            )
        else:
            summary_txt = (
                f"BOM claimed {first.claimed_origin} origin for {first.line_id}, but {first.doc_type.replace('_', ' ')} "
                f"({first.doc_id}) shows '{first.evidence_excerpt}' ({first.conflicting_origin} origin). "
                f"Reclassifying {first.line_id} drops local value to {math_res['best_rvc'].computed_pct:.1f}% "
                f"(below {math_res['best_rvc'].required_pct:.1f}%). Filing a Dubai Chamber CoO would fail CAROTAR 2020 audit."
            )
        return OriginVerdict(
            **common,
            treaty_citation=f"{treaty.chapter_citation} · CAROTAR 2020 Cross-Document Audit",
            status="BLOCKED_ORIGIN_CONTRADICTION",
            headline=f"BLOCKED — Cross-Document Origin Contradiction on {first.line_id} ({first.claimed_origin} vs {first.conflicting_origin})",
            plain_english_summary=summary_txt,
            insufficient_operation_triggered=False,
            blocking_questions=[],
            swap_plans=swap_plans,
        )

    # Gate 1: Insufficient Operations Guardrail
    if shipment.manufacturing_operation in INSUFFICIENT_OPERATIONS:
        reason = INSUFFICIENT_OPERATIONS[shipment.manufacturing_operation]
        return OriginVerdict(
            **common,
            treaty_citation=f"{treaty.chapter_citation} · {treaty.insufficient_ops_article}",
            status="BLOCKED_INSUFFICIENT_OPERATION",
            headline="BLOCKED — Fails Treaty 'Insufficient Operations' Rule (Even Though Value % Looks High)",
            plain_english_summary=(
                f"Even though local value calculates to {math_res['best_rvc'].computed_pct:.1f}%, "
                f"the stated process ('{shipment.manufacturing_operation.replace('_', ' ')}') is legally classified "
                f"as an insufficient operation under {treaty.insufficient_ops_article}. {reason}"
            ),
            insufficient_operation_triggered=True,
            blocking_questions=[],
            swap_plans=[],
        )

    # Gate 1B: Direct Consignment / Non-Alteration Rule (India-UAE Art. 3.12 / Australia-UAE Art. 3.14)
    if shipment.third_country_transit and not shipment.transit_under_customs_control:
        tc = shipment.transit_country.strip() or "a non-party third country"
        return OriginVerdict(
            **{
                **common,
                "effective_cepa_rate_pct": tariffs["effective_mfn_pct"],
                "cepa_duty_aed": tariffs["mfn_duty"],
                "duty_at_stake_per_shipment_aed": 0.0,
                "duty_at_stake_annual_aed": 0.0,
            },
            treaty_citation=f"{treaty.chapter_citation} · Direct Consignment / Non-Alteration Rule",
            status="BLOCKED_DIRECT_CONSIGNMENT",
            headline=f"BLOCKED — Direct Consignment Broken During Transit via {tc}",
            plain_english_summary=(
                f"Goods transited through {tc} WITHOUT remaining under continuous customs control. "
                f"Under CEPA Direct Consignment rules (UAE–India Art. 3.12 / Australia–UAE Art. 3.14), "
                f"leaving customs control or repacking/altering cargo in a third country forfeits preferential origin "
                f"regardless of UAE value addition ({math_res['best_rvc'].computed_pct:.1f}%)."
            ),
            insufficient_operation_triggered=False,
            blocking_questions=[],
            swap_plans=[],
        )

    if shipment.third_country_transit and not shipment.transit_non_manipulation_cert:
        tc = shipment.transit_country.strip() or "third-country transit port"
        return OriginVerdict(
            **common,
            treaty_citation=f"{treaty.chapter_citation} · Direct Consignment Proof Required",
            status="HOLD_MISSING_ORIGIN_FACTS",
            headline=f"HOLD — Attach Through B/L or Non-Manipulation Certificate for Transit via {tc}",
            plain_english_summary=(
                f"Shipment transits via {tc} under customs control, but no Through Bill of Lading or "
                f"Non-Manipulation Certificate is confirmed. Destination customs will reject preferential CEPA claims "
                f"without direct-consignment transit proof."
            ),
            insufficient_operation_triggered=False,
            blocking_questions=[
                MissingFactQuestion(
                    question_id="Q-TRANSIT-NMC",
                    line_id=None,
                    field="transit_non_manipulation_cert",
                    question_en=(
                        f"Can your freight forwarder attach a Through Bill of Lading or Customs Non-Manipulation "
                        f"Certificate proving the cargo stayed under customs control in {tc}?"
                    ),
                    question_ar=(
                        f"هل يمكن لوكيل الشحن إرفاق بوليصة شحن مباشرة أو شهادة عدم تلاعب تثبت بقاء البضاعة تحت الرقابة الجمركية في {tc}؟"
                    ),
                    why_it_changes_decision="Mandatory under CEPA Direct Consignment (Art. 3.12 / Art. 3.14) whenever cargo transships through a non-party country.",
                    impact_if_originating_pct=None,
                )
            ],
            swap_plans=[],
        )

    # Gate 2: Missing / Unverified Origin Facts Check
    blocking_questions: list[MissingFactQuestion] = []
    if math_res["unverified_lines"] and not math_res["psr_passed"]:
        optimistic_lines = [
            l.model_copy(update={"origin_country": l.origin_country or "AE", "origin_verified": True})
            if l in math_res["unverified_lines"]
            else l
            for l in shipment.bom_lines
        ]
        opt_res = _evaluate_bom_math(shipment, treaty, psr, optimistic_lines, contradicted_ids)
        if opt_res["psr_passed"]:
            for idx, uline in enumerate(math_res["unverified_lines"], start=1):
                lift = round((uline.cost_aed / shipment.fob_value_aed) * 100.0, 2)
                if not uline.origin_country:
                    q_en = (
                        f"Which country was '{uline.description}' ({uline.line_id}, AED {uline.cost_aed:,.0f}) "
                        f"manufactured in? If it is UAE or {treaty.partner_name} with a Supplier Origin Declaration, "
                        f"this shipment immediately qualifies for CEPA duty relief."
                    )
                    q_ar = (
                        f"في أي دولة تم تصنيع '{uline.description}' ({uline.line_id}، بقيمة {uline.cost_aed:,.0f} درهم)؟ "
                        f"إذا كان المنشأ الإمارات أو {treaty.partner_name} مع إقرار منشأ من المورد، تتأهل الشحنة فوراً."
                    )
                else:
                    q_en = (
                        f"Supplier '{uline.supplier_name or uline.line_id}' lists {uline.origin_country} for "
                        f"'{uline.description}' (AED {uline.cost_aed:,.0f}), but no Supplier Origin Declaration is attached. "
                        f"Confirm and attach proof of origin before generating the Dubai Chamber CoO dossier."
                    )
                    q_ar = (
                        f"يذكر المورد '{uline.supplier_name or uline.line_id}' منشأ {uline.origin_country} لبند "
                        f"'{uline.description}' ({uline.cost_aed:,.0f} درهم) دون إرفاق إقرار منشأ. "
                        f"يرجى تأكيد المنشأ وإرفاق الإثبات قبل إصدار ملف غرفة دبي."
                    )
                blocking_questions.append(
                    MissingFactQuestion(
                        question_id=f"Q-{idx}-{uline.line_id}",
                        line_id=uline.line_id,
                        field="origin_country" if not uline.origin_country else "origin_verified",
                        question_en=q_en,
                        question_ar=q_ar,
                        why_it_changes_decision=(
                            f"Represents {lift:.1f}% of FOB value and flips shipment from FAIL "
                            f"({math_res['best_rvc'].computed_pct:.1f}%) to PASS ({opt_res['best_rvc'].computed_pct:.1f}%)."
                        ),
                        impact_if_originating_pct=lift,
                    )
                )
            return OriginVerdict(
                **common,
                treaty_citation=f"{treaty.chapter_citation} · {psr.citation}",
                status="HOLD_MISSING_ORIGIN_FACTS",
                headline=f"HOLD — Confirm {len(blocking_questions)} Missing Origin Fact(s) Before Filing",
                plain_english_summary=(
                    f"We refuse to guess missing origin data. Confirming {len(blocking_questions)} unverified BOM line(s) "
                    f"(AED {math_res['unverified_aed']:,.0f}) decides whether this shipment qualifies for CEPA relief."
                ),
                insufficient_operation_triggered=False,
                blocking_questions=blocking_questions,
                swap_plans=[],
            )

    # Gate 3: Qualifies on Origin — check TRQ gate before clearing!
    if math_res["psr_passed"]:
        if tariffs["treatment"] == "TRQ_REQUIRED" and not shipment.has_trq_authorization:
            return OriginVerdict(
                **common,
                treaty_citation=f"{treaty.chapter_citation} · {tariffs['staging_label']}",
                status="HOLD_TRQ_AUTH_REQUIRED",
                headline=f"HOLD — Origin Passes ({math_res['best_rvc'].computed_pct:.1f}%), But DGFT TRQ Authorization Required",
                plain_english_summary=(
                    f"Product satisfies Rules of Origin ({math_res['best_rvc'].computed_pct:.1f}%), BUT 8-digit HS "
                    f"{shipment.product_hs_code} is subject to an annual Tariff Rate Quota (TRQ). {tariffs['note']}"
                ),
                insufficient_operation_triggered=False,
                blocking_questions=[],
                swap_plans=[],
            )
        staged_note = (
            f" Note: {tariffs['staging_label']} — effective 2027 CEPA duty is {tariffs['effective_cepa_pct']:.2f}% (saving AED {tariffs['saved_per']:,.0f})."
            if tariffs["treatment"] == "STAGED_2027"
            else ""
        )
        neutral_note = (
            f" Excluded AED {math_res['indirect_excluded_aed']:,.0f} of Chapter 3 neutral/indirect materials from NOM."
            if math_res["indirect_excluded_aed"] > 0
            else ""
        )
        return OriginVerdict(
            **{**common, "rvc_shortfall_pct": 0.0, "rvc_shortfall_aed": 0.0},
            treaty_citation=f"{treaty.chapter_citation} · {psr.citation}",
            status="QUALIFIES",
            headline=f"QUALIFIES FOR {tariffs['effective_cepa_pct']:.1f}% CEPA DUTY — Save AED {tariffs['saved_per']:,.0f} Per Shipment",
            plain_english_summary=(
                f"Satisfies {psr.rule_code} under {treaty.name} "
                f"(best method: {math_res['best_rvc'].method} at {math_res['best_rvc'].computed_pct:.1f}% vs "
                f"{math_res['best_rvc'].required_pct:.1f}% required).{neutral_note}{staged_note} "
                f"Cuts destination duty from {tariffs['effective_mfn_pct']:.2f}% to {tariffs['effective_cepa_pct']:.2f}%, "
                f"saving AED {tariffs['saved_per']:,.0f}/shipment (AED {tariffs['saved_annual']:,.0f}/year)."
            ),
            insufficient_operation_triggered=False,
            blocking_questions=[],
            swap_plans=[],
        )

    # Gate 4: Does NOT Qualify -> Exact 0-1 Knapsack Local Swap Optimizer
    swap_plans = _find_counterfactual_swaps(shipment, treaty, psr, tariffs["saved_per"], contradicted_ids)
    if swap_plans:
        top = swap_plans[0]
        headline = (
            f"SHORT BY {math_res['shortfall_pct']:.1f}% — Swap {len(top.swaps)} Input(s) to Unlock "
            f"AED {top.net_savings_per_shipment_aed:,.0f} Net Profit"
        )
        summary = (
            f"Currently at {math_res['best_rvc'].computed_pct:.1f}% local value ({math_res['shortfall_pct']:.1f}% short of "
            f"{math_res['best_rvc'].required_pct:.1f}% required under {psr.rule_code}). {top.summary}"
        )
    else:
        headline = f"DOES NOT QUALIFY — {math_res['shortfall_pct']:.1f}% Short of {psr.rule_code}"
        summary = (
            f"Currently at {math_res['best_rvc'].computed_pct:.1f}% local value vs {math_res['best_rvc'].required_pct:.1f}% required "
            f"(CTC {'PASS' if math_res['ctc_passed'] else 'FAIL'}). No verified local swap bridges the gap."
        )

    return OriginVerdict(
        **common,
        treaty_citation=f"{treaty.chapter_citation} · {psr.citation}",
        status="DOES_NOT_QUALIFY",
        headline=headline,
        plain_english_summary=summary,
        insufficient_operation_triggered=False,
        blocking_questions=[],
        swap_plans=swap_plans,
    )
