"""Origin screening and constrained sourcing. Every surface consumes the same decision."""
from __future__ import annotations

from decimal import Decimal, ROUND_CEILING
import hashlib
import json
import re
from typing import Iterable
from datetime import date

from cepa.controls import review_documents
from cepa.economics import deal, estimate, money, pricing_issue, schedule_evidence
from cepa.schedules import ENTRY, FX_TO_AED, as_of_today, calendar_day, hs_digits, known_component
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
from cepa.schedules import lookup_tariff_8digit
from cepa.suppliers import find_qualifying_suppliers
from cepa.treaties import PARTNER_SCREENS, SIGNED_PENDING_CEPAS
from cepa.treaties import (
    INSUFFICIENT_OPERATIONS,
    PsrRule,
    TreatySpec,
    lookup_psr,
    normalize_hs,
    rulebook_hash,
)

# Foreign manufacturing markers detected inside auxiliary packing lists / invoices / WhatsApp notes
_FOREIGN_ORIGIN_PATTERNS: list[tuple[str, str]] = [
    (r"(?:made in|origin[:\s]+|manufactured in|produced in|imported from)\s*(?:p\.?r\.?c\.?|china|ningbo|shenzhen|guangzhou|zhejiang|foshan|wenzhou|shanghai)", "CN"),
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
    """Bind all declared facts, including each document and expiry, in a stable order."""
    payload = shipment.model_dump(mode="json")
    payload["bom_lines"].sort(key=lambda row: row["line_id"])
    payload["supporting_docs"].sort(key=lambda row: row["doc_id"])
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def detect_origin_contradictions(shipment: ShipmentInput, allowed_countries: set[str]) -> list[ContradictionFlag]:
    """Heuristic text review: flag possible UAE/partner BOM claims contradicted by packing lists or chats."""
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
                or re.search(r"(?<![\w-])" + re.escape(line.line_id.lower()) + r"(?![\w-])", text_low)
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
                                    f"Check {line.line_id} against the factory declaration. "
                                    f"Counted conservatively as non-originating until the {foreign_cc} reference is resolved."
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


def exact(n):
    """Construct from the declared decimal representation, before any money rounding."""
    return Decimal(str(n))


def _fails_ctc(product_hs: str, material_hs: str, ctc_level: str) -> bool:
    if ctc_level == "NONE":
        return False
    if ctc_level == "WO":
        return True
    p = normalize_hs(product_hs)
    m = normalize_hs(material_hs)
    if len(p) < 6 or len(m) < 6:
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
    sub_nom = Decimal(0)
    sub_ctc_failed_nom = Decimal(0)
    sub_ctc_fail = False
    for sb in line.sub_bom:
        cc = (sb.origin_country or "").strip().upper()
        is_orig = (cc in allowed_countries) and sb.origin_verified
        if not is_orig:
            sub_nom += exact(sb.cost_aed)
            if _fails_ctc(line.hs_code, sb.hs_code, sub_psr.ctc_level):
                sub_ctc_fail = True
                sub_ctc_failed_nom += exact(sb.cost_aed)

    sub_val = exact(line.cost_aed)
    sub_rvc = (sub_val - sub_nom) * 100 / sub_val if sub_val else Decimal(0)
    sub_req = sub_psr.rvc_fob_build_down_pct
    sub_rvc_pass = bool(sub_req and (sub_val-sub_nom)*100 >= exact(sub_req)*sub_val)
    # Statutory De Minimis applies ONLY to non-originating materials that actually failed CTC!
    sub_ctc_pass = not sub_ctc_fail or sub_ctc_failed_nom * 100 <= exact(treaty.de_minimis_fob_pct) * sub_val

    if not sub_req:
        rolled_up = sub_ctc_pass
    elif sub_psr.logic == "AND":
        rolled_up = sub_rvc_pass and sub_ctc_pass
    else:
        rolled_up = sub_rvc_pass or sub_ctc_pass

    rolled_up = bool(rolled_up and sub_psr.supported and line.origin_verified
                     and sub_val>0 and known_component(line.hs_code)
                     and sum(exact(sb.cost_aed) for sb in line.sub_bom) <= sub_val
                     and all(sb.origin_country and known_component(sb.hs_code) and sb.cost_aed > 0
                             for sb in line.sub_bom))
    if rolled_up:
        return RollUpEvaluation(
            line_id=line.line_id,
            description=line.description,
            sub_assembly_value_aed=round(line.cost_aed, 2),
            sub_rvc_pct=float(sub_rvc),
            sub_required_pct=sub_req,
            rolled_up_originating=True,
            nom_absorbed_aed=money(sub_nom),
            nom_passed_through_aed=0.0,
            explanation=(
                f"Illustrative subassembly screen passed using {sub_psr.rule_code}. Confirm producer evidence."
            ),
        )
    return RollUpEvaluation(
        line_id=line.line_id,
        description=line.description,
        sub_assembly_value_aed=round(line.cost_aed, 2),
        sub_rvc_pct=float(sub_rvc),
        sub_required_pct=sub_req,
        rolled_up_originating=False,
        nom_absorbed_aed=0.0,
        nom_passed_through_aed=round(line.cost_aed, 2),
        explanation=(
            f"Cannot substantiate {sub_psr.rule_code}. Count the full AED {line.cost_aed:,.0f} as non-originating."
        ),
    )


def precise_pct(value, threshold, decimals=2):
    """Never round a failing number onto the passing boundary in the UI or a PDF."""
    if value < threshold and round(value, decimals) >= threshold:
        return f"below {threshold:g}%"
    return f"{value:.{decimals}f}%"


def _checks(shipment: ShipmentInput, psr: PsrRule, nom: Decimal, originating: Decimal,
            ctc_passed: bool, ctc_exw: bool, *, importing=False) -> list[RuleCheckDetail]:
    checks = []
    if not psr.rvc_fob_build_down_pct:
        return checks
    au = shipment.destination_corridor == "UAE-AU"
    primary = ("Customs value", shipment.customs_value_aed) if importing else ("FOB", shipment.fob_value_aed)
    basis = [(*primary, psr.rvc_fob_build_down_pct, ctc_passed),
             ("Ex-Works", shipment.ex_works_value_aed, psr.rvc_exw_or_buildup_pct, ctc_exw)]
    for name, amount, required, ctc_ok in basis:
        if amount is None:
            continue
        base = Decimal(str(amount))
        target = Decimal(str(required))
        parts = [("Build-Down", base - nom, f"({amount:,.2f} − {nom:,.2f})")]
        direct = originating + exact(shipment.direct_labor_aed) + exact(shipment.direct_overhead_aed)
        if au:
            if shipment.au_profit_aed is not None and (name == "Ex-Works" or shipment.au_other_export_costs_aed is not None):
                direct += Decimal(str(shipment.au_profit_aed))
                if name != "Ex-Works":
                    direct += Decimal(str(shipment.au_other_export_costs_aed))
                parts.append(("Build-Up", direct, f"{direct:,.2f} eligible direct costs and profit"))
        else:
            parts.append(("Build-Up", direct, f"({originating:,.2f} + {shipment.direct_labor_aed:,.2f} + {shipment.direct_overhead_aed:,.2f})"))
        for method, numerator, detail in parts:
            pct = numerator * 100 / base
            difference = numerator * 100 - target * base
            margin = difference / base
            gap = max(Decimal(0), base * target / 100 - numerator)
            valid = 0 <= numerator <= base
            checks.append(RuleCheckDetail(
                method=f"{name} {method}", computed_pct=float(pct), required_pct=required,
                margin_pct=float(margin),
                value_gap_aed=float(gap.quantize(Decimal("0.01"), rounding=ROUND_CEILING)),
                passed=valid and difference >= 0,
                citation=f"{psr.citation} · " + ("UAE Rules of Origin Regulations ss 6–7" if importing
                         else "Art. 3.4" if au else "Art. 3.2(2)"),
                explanation=f"{detail} ÷ {amount:,.2f} × 100 = {precise_pct(pct, target, 4)}."
                            + (" Review inconsistent costs." if not valid else "")
                            + (" Same-basis tariff shift unresolved." if not ctc_ok and psr.logic == "AND" else ""),
            ))
    return checks


def _evaluate_bom_math(
    shipment: ShipmentInput,
    treaty: TreatySpec,
    psr: PsrRule,
    lines: Iterable[BomLine],
    contradicted_line_ids: set[str] | None = None,
    *, authority=None,
) -> dict:
    if shipment.destination_corridor in PARTNER_SCREENS:
        from cepa import partner_materials, partner_screen
        if authority is None:
            authority = partner_screen.screen(shipment.destination_corridor, shipment.product_hs_code,
                                              shipment.import_day(), shipment=shipment)
        return partner_materials.calculate(shipment, tuple(lines), contradicted_line_ids or set(), authority)
    allowed = treaty.allowed_origin_countries
    partner_set = allowed - {"AE"}
    contradicted = contradicted_line_ids or set()
    lines = tuple(lines)
    orig_aed = bilateral_aed = nom_aed = unverified_aed = indirect_excluded_aed = Decimal(0)
    unverified_lines: list[BomLine] = []
    ctc_failed_lines: list[BomLine] = []
    rollup_evals: list[RollUpEvaluation] = []

    for line in lines:
        # Art. 3.8(3) India / Art. 3.12 Australia: Transport/shipment packing (pallets, master cartons) disregarded completely
        if line.packaging_role == "transport":
            indirect_excluded_aed += exact(line.cost_aed)
            continue

        # Indirect / Neutral Materials:
        # - India-UAE Art. 3.10: neither originating nor non-originating (excluded from NOM & CTC)
        # - Australia-UAE Art. 3.8: explicitly treated as ORIGINATING (adds to Build-Up numerator, excluded from NOM & CTC)
        if line.is_indirect_material:
            indirect_excluded_aed += exact(line.cost_aed)
            if treaty.corridor == "UAE-AU":
                orig_aed += exact(line.cost_aed)
            continue

        # Art. 3.8(1) India / Art. 3.10 Australia: Retail packaging classified with good is disregarded for CTC,
        # while STILL counted in RVC/QVC value addition!
        skip_ctc_for_retail_pack = line.packaging_role == "retail"

        # Potential cross-document contradiction overrides an unverified BOM claim
        if line.line_id in contradicted:
            nom_aed += exact(line.cost_aed)
            if not skip_ctc_for_retail_pack and _fails_ctc(shipment.product_hs_code, line.hs_code, psr.ctc_level):
                ctc_failed_lines.append(line)
            continue

        # Multi-tier Intermediate Sub-Assembly Roll-Up / Absorption check
        if line.sub_bom and line.origin_verified and (line.origin_country or "").strip().upper() in allowed:
            ru = _evaluate_intermediate_rollup(line, treaty, allowed)
            rollup_evals.append(ru)
            if ru.rolled_up_originating:
                orig_aed += exact(line.cost_aed)
                if (line.origin_country or "").strip().upper() in partner_set:
                    bilateral_aed += exact(line.cost_aed)
            else:
                nom_aed += exact(line.cost_aed)
                if not skip_ctc_for_retail_pack and _fails_ctc(shipment.product_hs_code, line.hs_code, psr.ctc_level):
                    ctc_failed_lines.append(line)
            continue

        cls = _is_originating_line(line, allowed)
        if cls == "ORIGINATING":
            orig_aed += exact(line.cost_aed)
            if (line.origin_country or "").strip().upper() in partner_set:
                bilateral_aed += exact(line.cost_aed)
        elif cls == "UNVERIFIED":
            unverified_aed += exact(line.cost_aed)
            unverified_lines.append(line)
            nom_aed += exact(line.cost_aed)
            if not skip_ctc_for_retail_pack and _fails_ctc(shipment.product_hs_code, line.hs_code, psr.ctc_level):
                ctc_failed_lines.append(line)
        else:
            nom_aed += exact(line.cost_aed)
            if not skip_ctc_for_retail_pack and _fails_ctc(shipment.product_hs_code, line.hs_code, psr.ctc_level):
                ctc_failed_lines.append(line)

    fob = shipment.fob_value_aed
    exw = shipment.ex_works_value_aed
    # IN Art. 3.1 and AU Art. 3.4 define the factory-gate price by reference
    # to the materials used. Do not use an unreconciled smaller denominator
    # for build-up, tariff-shift tolerance, or proposed replacement plans.
    au_count_indirect = treaty.corridor == "UAE-AU"
    materials = sum((Decimal(str(row.cost_aed)) for row in lines
                     if row.packaging_role != "transport" and (au_count_indirect or not row.is_indirect_material)), Decimal(0))
    valuation_gap = (treaty.corridor in ENTRY and exw is not None and
                     materials > exact(exw))
    if valuation_gap:
        exw = None

    # --- CTC + Statutory De Minimis Check (incl. Ch. 50-63 Textile Weight Rule & WO 1% Cap) ---
    prod_hs_clean = normalize_hs(shipment.product_hs_code)
    is_textile_ch50_63 = len(prod_hs_clean) >= 2 and prod_hs_clean[:2].isdigit() and 50 <= int(prod_hs_clean[:2]) <= 63
    au = treaty.corridor == "UAE-AU"
    failed_value = sum((exact(l.cost_aed) for l in ctc_failed_lines), Decimal(0))
    unidentified = [line.line_id for line in lines if (
        not line.is_indirect_material and line.packaging_role!="transport" and not known_component(line.hs_code))]
    weight_basis = shipment.declared_net_weight_kg if au else shipment.material_weight_kg
    weight_pct = None
    weight_ok = False
    if (is_textile_ch50_63 and weight_basis and ctc_failed_lines and
            all(l.weight_kg and l.weight_kg > 0 for l in ctc_failed_lines)):
        weight = sum((exact(l.weight_kg) for l in ctc_failed_lines), Decimal(0))
        weight_pct = 100 * weight / exact(weight_basis)
        weight_ok = weight * 100 <= 10 * exact(weight_basis) if au else weight * 100 < 7 * exact(weight_basis)
    basis = shipment.model_copy(update={"ex_works_value_aed": None}) if valuation_gap else shipment

    weight_control = None
    if not au and is_textile_ch50_63 and weight_basis and ctc_failed_lines and treaty.corridor == "UAE-IN":
        # India's denominator is the weight of materials used, not the
        # finished consignment. Packaging disregarded for tariff shift and
        # indirect inputs must not dilute a failed material's weight.
        components = [b for b in lines if not b.is_indirect_material and b.packaging_role == "none"]
        missing = [b.line_id for b in components if not b.weight_kg]
        observed = sum((exact(b.weight_kg) for b in components if b.weight_kg), Decimal(0))
        weight_control = {
            "basis":"total_materials", "declared_kg":weight_basis, "listed_kg":float(observed),
            "missing_lines":missing, "arithmetic_pct":float(weight_pct) if weight_pct is not None else None,
            "reconciled":not missing and observed == exact(weight_basis), "hold":False,
        }

    def assess(importing=False, allow_weight=True):
        # Australian domestic implementation uses customs value (not FOB)
        # in the first alternative. No conversion between the two is assumed.
        primary = shipment.customs_value_aed if importing else fob
        value_ok = (not ctc_failed_lines or (primary is not None and
                    failed_value * 100 <= exact(primary) * exact(treaty.de_minimis_fob_pct)))
        exw_ok = (not ctc_failed_lines or (exw is not None and
                  failed_value * 100 <= exact(exw) * exact(treaty.de_minimis_exw_pct)))
        structural = bool(psr.supported and not unidentified)
        first = structural and (value_ok or (allow_weight and weight_ok))
        second = structural and (exw_ok or (allow_weight and weight_ok))
        shift = first or second
        applied = bool(shift and ctc_failed_lines)
        limit = treaty.de_minimis_fob_pct
        used = failed_value * 100 / exact(primary) if primary else None
        via = "customs" if importing else "FOB"
        if not value_ok and exw and (exw_ok or not primary):
            limit, used = treaty.de_minimis_exw_pct, failed_value * 100 / exact(exw)
            via = "EXW"
        if applied and not value_ok and not exw_ok and weight_ok:
            limit, used = (10 if au else 7), weight_pct
            via = "weight"
        checks = _checks(basis, psr, nom_aed, orig_aed, first, second, importing=importing)
        def paired(check):
            return second if check.method.startswith("Ex-Works") else first
        best = max(checks, key=lambda c: (
            int(0 <= c.computed_pct <= 100),
            int(psr.logic != "AND" or paired(c)),
            int(c.passed and "Down" in c.method), c.margin_pct, int("Down" in c.method)),
            default=RuleCheckDetail(method="No value test", passed=False, computed_pct=0, required_pct=0,
                                    margin_pct=0, citation=psr.citation, explanation="No value test evaluated."))
        any_va = any(c.passed for c in checks)
        if not psr.rvc_fob_build_down_pct:
            result = shift
        elif psr.logic=="OR":
            result = shift or any_va
        else:
            result = any(c.passed and paired(c) for c in checks)
        return {"passed":bool(structural and result and not valuation_gap),
                "value_passed":any_va,"ctc_passed":shift,"tolerance_applied":applied,
                "limit":limit,"used":float(used) if used is not None else None,
                "basis":via if used is not None else None,"checks":checks,"best":best}

    agreement = assess()
    selected = agreement
    if weight_control and not weight_control["reconciled"]:
        # Keep the published declared-weight arithmetic available, but no
        # eligibility, pricing, drift headroom or swap can rely on it. A
        # complete, independent value route can still carry the assessment.
        independent = assess(allow_weight=False)
        weight_control["hold"] = not independent["passed"] and (
            agreement["basis"] == "weight" or agreement["passed"] or
            (weight_pct is None and not independent["ctc_passed"]))
        if weight_control["hold"]:
            selected = {**independent, "passed":False}
        else:
            selected = independent
    import_view = None
    conflict = False
    if au and psr.supported:
        selected = assess(importing=True)
        conflict = selected["passed"] != agreement["passed"]
        def perspective(read):
            return {**{k:v for k,v in read.items() if k not in ("checks","best")},
                    "methods":[c.model_dump() for c in read["checks"]]}
        import_view = {
            "country":"AU", "authority":"Customs Act 1901 s 153ZSE(4)–(5) · UAE origin regulations ss 6–7",
            "basis":"customs_value_or_ex_works", "customs_value_aed":shipment.customs_value_aed,
            "treaty":perspective(agreement), "domestic":perspective(selected),
            "decision_differs":conflict, "missing_customs_value":shipment.customs_value_aed is None,
            "label":"Australian import test alongside the agreement model. Confirm valuation and origin evidence.",
        }

    ctc_passed = selected["ctc_passed"]
    applied,limit,used = selected["tolerance_applied"],selected["limit"],selected["used"]
    passed = selected["passed"] and not conflict
    checks = selected["checks"]
    best = selected["best"]
    any_va = selected["value_passed"]
    if import_view:
        # Keep the FOB inspection and its original name for clients. It
        # cannot clear a failing domestic screen or generate a swap.
        checks = checks + [c for c in agreement["checks"] if c.method.startswith("FOB")]
        if not selected["checks"] and agreement["checks"]:
            best = agreement["best"]
    gap = max(0, -best.margin_pct)
    return {
        "orig_aed": money(orig_aed), "bilateral_aed": money(bilateral_aed), "nom_aed": money(nom_aed),
        "unverified_aed": money(unverified_aed), "indirect_excluded_aed": money(indirect_excluded_aed),
        "rollup_evals": rollup_evals, "unverified_lines": unverified_lines, "ctc_failed_lines": ctc_failed_lines,
        "ctc_passed": ctc_passed, "de_minimis_applied": applied, "de_minimis_used": used,
        "weight_control":weight_control,
        "weight_model":agreement if weight_control and weight_control["hold"] else None,
        "import_view": import_view, "unidentified": unidentified, "nom_exceeds_fob": nom_aed > exact(fob),
        "de_minimis_limit": limit, "rvc_checks": checks, "best_rvc": best, "rvc_any_passed": any_va,
        "valuation_gap": float(materials) if valuation_gap else None,
        "psr_passed": bool(psr.supported and passed and not valuation_gap), "shortfall_pct": round(gap, 4) or gap,
        "shortfall_aed": best.value_gap_aed or 0,
    }


def _find_counterfactual_swaps(
    shipment: ShipmentInput,
    treaty: TreatySpec,
    psr: PsrRule,
    duty_saved_per_shipment_aed: float,
    contradicted_line_ids: set[str] | None = None,
    *, authority=None,
) -> list[CounterfactualSwapPlan]:
    """Rank positive, minimal substitutions in a bounded search (18 candidates, 1–4 changes)."""
    if duty_saved_per_shipment_aed <= 0:
        return []
    allowed_countries = treaty.allowed_origin_countries
    contradicted = contradicted_line_ids or set()

    # Build candidate pool with catalogue leads and assumed switch costs
    cand_items: list[dict] = []
    for line in shipment.bom_lines:
        if line.is_indirect_material or line.packaging_role == "transport" or not line.swappable:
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
        matches = find_qualifying_suppliers(
            category=line.category,
            hs_code=line.hs_code,
            allowed_countries=allowed_countries,
            prefer_make_in_uae=True,
            limit=3 if shipment.sourcing_mode == "exercise" else 20,
            exercise=shipment.sourcing_mode == "exercise",
        )
        if not matches:
            if line.custom_switch_premium_pct is None:
                continue
            matches = [SupplierMatch(
                supplier_id=f"SCENARIO-{line.line_id}", name="User-specified UAE sourcing assumption",
                country="AE", zone_or_city="Location unconfirmed", make_in_uae=True,
                categories=[line.category], hs_prefixes=[normalize_hs(line.hs_code)[:4]],
                specialties=[line.description], website="", source_note="Placeholder for cost sensitivity only",
                indicative_price_delta_pct=line.custom_switch_premium_pct,
                estimated_lead_time_days=0, moq_tier="Unknown",
            )]

        top = matches[0]
        premium_pct = line.custom_switch_premium_pct if line.custom_switch_premium_pct is not None else top.indicative_price_delta_pct
        switch_cost = money(line.cost_aed * premium_pct / 100)
        product = authority.national["code"] if authority else shipment.product_hs_code
        ctc_blocker = _fails_ctc(product, line.hs_code, psr.ctc_level)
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
    # Cap search space to top 18 best candidates to bound runtime
    pool = cand_items[:18]
    n = len(pool)
    before = _evaluate_bom_math(shipment, treaty, psr, shipment.bom_lines, contradicted, authority=authority)
    best_solutions: list[tuple[float, int, list[dict], dict]] = []
    worst_kept_cost = duty_saved_per_shipment_aed
    max_depth = 4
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
                    "currency": "AED", "cost_foreign": None,
                    "declaration_expiry_date": None, "sub_bom": [],
                }
            )
        new_lines = [swapped_map.get(l.line_id, l) for l in shipment.bom_lines]
        return _evaluate_bom_math(shipment, treaty, psr, new_lines, rem_contradicted, authority=authority)

    def explore(start: int, chosen: list[dict], cost: float) -> None:
        nonlocal worst_kept_cost
        for idx in range(start, n):
            item = pool[idx]
            next_cost = money(cost + item["switch_cost"])
            if next_cost >= duty_saved_per_shipment_aed or next_cost > worst_kept_cost:
                continue
            combo = [*chosen, item]
            sim = _simulate_combo(combo)
            if sim["psr_passed"]:
                best_solutions.append((next_cost, len(combo), combo, sim))
                best_solutions.sort(key=lambda entry: (entry[0], entry[1]))
                best_solutions[:] = best_solutions[:3]
                if len(best_solutions) == 3:
                    worst_kept_cost = best_solutions[-1][0]
            elif len(combo) < max_depth:
                explore(idx + 1, combo, next_cost)
    explore(0, [], 0.0)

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
            method = sim["best_rvc"].method
            single = sim if len(chosen) == 1 else _simulate_combo([c])
            old_pct = next((x.computed_pct for x in before["rvc_checks"] if x.method == method), None)
            new_pct = next((x.computed_pct for x in single["rvc_checks"] if x.method == method), None)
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
                    rvc_lift_pct=round(new_pct - old_pct, 4) if None not in (old_pct, new_pct) else None,
                    rvc_lift_method=method,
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
                required_rvc_pct=sim["best_rvc"].required_pct or 0.0,
                passes_all_rules=True,
                passes_ctc_after_swap=sim["ctc_passed"],
                duty_saved_per_shipment_aed=duty_saved_per_shipment_aed,
                estimated_switch_cost_aed=round(switch_cost, 2),
                net_savings_per_shipment_aed=net_per,
                annualized_net_savings_aed=annual_net,
                supports_make_in_uae=any_uae,
                economics=deal(shipment, duty_saved_per_shipment_aed, switch_cost),
                summary=(
                    f"Test {swapped_names}. With substantiated origin, the swap passes the modelled rule. "
                    f"AED {duty_saved_per_shipment_aed:,.0f} potential duty relief less AED {switch_cost:,.0f} "
                    f"extra exporter cost leaves AED {net_per:,.0f} combined before other costs."
                ),
            )
        )

    return plans


def _expiry_issue(value: str | None, valid_through: date) -> str | None:
    if not value:
        return None
    try:
        if calendar_day(value) < valid_through:
            return f"expires {value}, before {valid_through.isoformat()}"
    except ValueError:
        return "has an unreadable validity date"
    return None


def _questions(lines: list[BomLine], shipment: ShipmentInput, treaty: TreatySpec, psr: PsrRule, *, authority=None) -> list[MissingFactQuestion]:
    result = []
    for line in lines:
        confirmed = line.model_copy(update={"origin_country": "AE", "origin_verified": True})
        what_if = [confirmed if row.line_id == line.line_id else row for row in shipment.bom_lines]
        trial = _evaluate_bom_math(shipment, treaty, psr, what_if, authority=authority)
        result.append(MissingFactQuestion(
            question_id=f"ORIGIN-{line.line_id}", line_id=line.line_id, field="origin_country",
            question_en=f"Where was {line.description} ({line.line_id}) manufactured? Provide a current origin declaration for this line.",
            question_ar=f"ما بلد تصنيع هذا المكوّن ({line.line_id})؟ أرفق إقرار منشأ ساري المفعول.",
            why_it_changes_decision=f"AED {line.cost_aed:,.0f} remains in the non-originating total until documented. The supplier address alone is insufficient.",
            impact_if_originating_pct=trial["best_rvc"].computed_pct,
        ))
    return result


def evaluate_shipment(shipment: ShipmentInput) -> OriginVerdict:
    """Evaluate a declared scenario. Only reference-backed cases may enter the rescue planner."""
    corridor = shipment.destination_corridor
    today = calendar_day(shipment.assessment_date) if shipment.assessment_date else as_of_today()
    dispatch = calendar_day(shipment.expected_shipment_date) if shipment.expected_shipment_date else today
    on = shipment.import_day()
    authority = None
    if corridor in PARTNER_SCREENS:
        from cepa.partner_screen import screen
        authority = screen(corridor, shipment.product_hs_code, on, value=shipment.customs_value_aed, shipment=shipment)
        treaty, psr, line = authority.treaty, authority.psr, authority.line
        hs = authority.national["code"]
    else:
        treaty, psr = lookup_psr(corridor, shipment.product_hs_code, on)
        hs = hs_digits(shipment.product_hs_code)
        line = lookup_tariff_8digit(corridor, shipment.product_hs_code, on)
    evidence = schedule_evidence(shipment, line, psr, on, authority=authority)
    evidence["entry_date_basis"] = ("import" if shipment.expected_import_date else
                                    "dispatch_assumption" if shipment.expected_shipment_date else
                                    "assessment_assumption")
    evidence["illustrative_fx_to_aed"] = {
        row.currency: FX_TO_AED[row.currency] for row in shipment.bom_lines
        if row.currency != "AED" and row.cost_foreign is not None
    }
    contradictions = detect_origin_contradictions(shipment, treaty.allowed_origin_countries)
    contradicted = {c.line_id for c in contradictions}
    math = _evaluate_bom_math(shipment, treaty, psr, shipment.bom_lines, contradicted, authority=authority)
    best = math["best_rvc"]
    issues = []
    if "partner" in math:
        evidence["material_test"] = math["partner"]
        issues.extend(math["partner"]["review"])
    if shipment.import_country and shipment.import_country != treaty.partner_country:
        issues.append(f"Confirm the import country. This calculation is specific to {treaty.partner_name}.")
    if corridor == "UAE-EAEU" and shipment.import_country != "KZ":
        issues.append("Confirm Kazakhstan as the importing member. These domestic duty terms cannot be used for another member.")
    if shipment.expected_import_date and on < dispatch:
        issues.append("Customs entry cannot precede dispatch. Confirm both dates.")
    control = math["weight_control"]
    if control:
        from cepa.schedules import INDIA_WEIGHT_SOURCES
        evidence["weight_control"] = control
        evidence["sources"].extend({"label":title,"url":url,"kind":"rule"} for title,url in INDIA_WEIGHT_SOURCES)
        if control["hold"]:
            missing = " Incomplete weights for " + ", ".join(control["missing_lines"]) + "." if control["missing_lines"] else ""
            issues.append(f"Reconcile the {control['declared_kg']:g} kg materials total with {control['listed_kg']:g} kg listed."
                          + missing + " The declared-weight tolerance is illustrative only.")
    insufficient = shipment.manufacturing_operation in INSUFFICIENT_OPERATIONS
    for row in shipment.bom_lines:
        if row.is_indirect_material or row.packaging_role == "transport":
            continue
        if row.cost_aed <= 0:
            issues.append(f"{row.line_id} needs a positive material value.")
        if row.line_id in math["unidentified"]:
            issues.append(f"{row.line_id} needs a recognised component HS classification. "
                          "Confirm the six-digit family and edition with the broker.")
        if (row.origin_country or "").strip().upper() in treaty.allowed_origin_countries:
            expiration = _expiry_issue(row.declaration_expiry_date, max(today, on))
            if expiration:
                issues.append(f"{row.line_id} declaration {expiration}.")
        if row.sub_bom:
            issues.append(f"{row.line_id} requires intermediate production and valuation evidence. Roll-up is illustrative.")
    discrepancies = review_documents(shipment, contradictions)["discrepancies"]
    for issue in discrepancies:
        if issue["code"] == "MATERIAL_MISMATCH":
            issues.append(f"{issue['category']} differs between {' and '.join(issue['doc_ids'])}. Check the lot and production records.")
        elif issue["code"] != "CAROTAR_ORIGIN_CONFLICT":
            issues.append(f"{issue['doc_ids'][0]} · {issue['category']} requires review.")
    if not shipment.bom_lines or not any(b.packaging_role != "transport" and not b.is_indirect_material for b in shipment.bom_lines):
        issues.append("Enter the material lines of a real production process.")
    if dispatch < today:
        issues.append("The planned shipment date precedes the assessment date.")
    if shipment.manufacturing_operation == "unconfirmed" or shipment.confirmed_final_manufacture_uae is not True:
        issues.append("Confirm final manufacturing in the UAE and describe the actual production process.")
    if math["valuation_gap"] is not None:
        basis = treaty.chapter_citation if authority else "Art. 3.1" if corridor == "UAE-IN" else "Art. 3.4"
        issues.append(f"Reconcile Ex-Works value with AED {math['valuation_gap']:,.2f} of materials ({basis}). "
                      "Check quantities, valuation, taxes and the invoice before using this price.")
    local = math["import_view"]
    if local:
        evidence["import_screen"] = local
        if local["decision_differs"]:
            issues.append("Australia’s customs-value / ex-works test and the FOB / ex-works agreement screen "
                          "yield different results. Reconcile the Australian customs valuation before relying on either.")
        elif local["missing_customs_value"] and not local["domestic"]["passed"]:
            issues.append("Supply Australian customs value or establish an independent tariff change or ex-works route.")
    if math["nom_exceeds_fob"] or any((c.computed_pct or 0) > 100 for c in math["rvc_checks"]):
        issues.append("Reconcile the materials and eligible costs with the declared values.")

    questions, plans = [], []
    reason = None
    if corridor in SIGNED_PENDING_CEPAS:
        status, headline = "HOLD_TREATY_NOT_IN_FORCE", "Watchlist destination"
        reason = "The planning register marks this corridor pending. Confirm entry into force before considering relief."
    elif authority and authority.national["state"] == "before_entry":
        status, headline = "HOLD_TREATY_NOT_IN_FORCE", "Before entry into force"
        reason = authority.national["shipment_reason"]
    elif authority and authority.national["state"] == "member_review":
        status, headline = "HOLD_EVIDENCE", "Confirm the importing member"
        reason = authority.national["shipment_reason"]
    elif authority and not line:
        national = authority.national
        classification = national["state"] in ("classification", "unknown", "collision")
        headline = "Confirm the full national classification" if classification else "Review destination evidence"
        status = "HOLD_CLASSIFICATION" if classification else "HOLD_SCOPE"
        reason = national["shipment_reason"]
        if national["state"]=="classification":
            from cepa.national import code_format
            reason = f"Enter the {code_format(national)[0]} for the destination. " + reason
    elif not authority and corridor not in ENTRY:
        status, headline = "HOLD_SCOPE", "Destination needs a verified rule set"
        reason = "No product and tariff rules are loaded for this destination. No rate or eligibility assumed."
    elif not authority and on < ENTRY[corridor]:
        status, headline = "HOLD_TREATY_NOT_IN_FORCE", "Before entry into force"
        reason = f"The selected date precedes {ENTRY[corridor]}."
    elif not authority and (len(hs) != 8 or not line):
        status, headline = "HOLD_CLASSIFICATION", "Confirm the destination's eight-digit code"
        reason = "The agreement snapshot needs an exact eight-digit line. Six-digit HS is insufficient for pricing."
    elif contradictions:
        status, headline = "BLOCKED_ORIGIN_CONTRADICTION", "A document conflicts with the origin claim"
        reason = f"Resolve the possible conflict on {', '.join(sorted(contradicted))}. Replacing the line cannot erase the original evidence."
    elif insufficient:
        status, headline = "BLOCKED_INSUFFICIENT_OPERATION", "Production needs substantive review"
        reason = (INSUFFICIENT_OPERATIONS[shipment.manufacturing_operation] if corridor == "UAE-IN" else
                  f"Review the process and origin route under {treaty.insufficient_ops_article}. This tool holds simple operations, including where another route might be available.")
    elif line.import_note["category"] == "scope":
        status, headline = "HOLD_SCOPE", "Confirm classification and scope"
        reason = pricing_issue(line,shipment.assumed_surcharge_pct)
    elif line.treatment == "EXCLUDED":
        status, headline = "EXCLUDED_FROM_CEPA", "Excluded in the agreement schedule"
        reason = f"{line.source_citation} is marked EXC. Check for amendments before relying on the classification."
    elif line.treatment == "TRQ_REQUIRED":
        status, headline = "HOLD_TRQ_AUTH_REQUIRED", "Quota and allocation need review"
        reason = ("Confirm the replacement national classification. " if line.import_note.get("withdrawn") else "") + (
            "A checkbox cannot establish quota entitlement, available volume or the applicable rate.")
    elif not psr.supported:
        status, headline = "HOLD_SCOPE", psr.label
        reason = (authority.national["shipment_reason"] if authority else
                  f"{psr.citation}. This rule needs evidence beyond the automatic screen.")
    elif not authority and pricing_issue(line,shipment.assumed_surcharge_pct):
        status, headline = "HOLD_SCOPE", "Check the tariff line and applicable conditions"
        reason = pricing_issue(line,shipment.assumed_surcharge_pct)
    elif shipment.third_country_transit and not (shipment.transit_under_customs_control and shipment.transit_non_manipulation_cert):
        status, headline = "BLOCKED_DIRECT_CONSIGNMENT", "Transit evidence required"
        reason = "Document customs control, routing and non-alteration before relying on preferential treatment."
        if authority:
            reason += " " + authority.policy["transit"]
    elif issues:
        status, headline = "HOLD_EVIDENCE", "Resolve the evidence gaps"
        reason = " ".join(issues)
    elif math["unverified_lines"]:
        status, headline = "HOLD_MISSING_ORIGIN_FACTS", "Document the missing origin"
        questions = _questions(math["unverified_lines"], shipment, treaty, psr, authority=authority)
        reason = questions[0].question_en
    elif math["psr_passed"]:
        status, headline = "QUALIFIES", "Passes the modelled origin screen"
    else:
        status, headline = "DOES_NOT_QUALIFY", "Current bill of materials misses the rule"
    if corridor == "UAE-ID" and authority and status.startswith("HOLD_"):
        # Only the shipment owner sees this separate, unpriced illustration.
        # It cannot supply a pass, trigger a swap or amend the schedule.
        from cepa.indonesia_advisory import assess
        if advisory := assess(shipment, authority, math, status):
            evidence["indonesia_advisory"] = advisory
    econ = estimate(shipment, line, reason)
    # A treaty base alone is a benchmark. No supplier recommendation
    # may depend on a difference against an unverified historical rate.
    historical_partner = bool(authority and econ["comparison_basis"] == "historical")
    if status == "DOES_NOT_QUALIFY" and econ["buyer_gross_aed"] and not historical_partner:
        plans = _find_counterfactual_swaps(shipment, treaty, psr, econ["buyer_gross_aed"], authority=authority)
    if reason:
        summary = reason
    else:
        summary = f"{psr.rule_code}. "
        if math["rvc_checks"]:
            summary += f"{best.method} gives {precise_pct(best.computed_pct, best.required_pct)} against {best.required_pct:g}%. "
        if authority:
            detail = math["partner"]
            if detail["shift"]:
                summary += f"{detail['shift']} {'passes' if math['ctc_passed'] else 'fails'} the modelled change of classification. "
            if detail["exclusive_met"]:
                summary += "All relevant inputs are declared originating. " + detail["exclusive"] + ". "
            if detail["routes_met"]:
                summary += "Route met · " + ", ".join(key.replace("_", " ") for key in detail["routes_met"]) + "."
            elif detail["measurements"]:
                summary += "No tested route passed. Check product-specific processing alternatives."
            if econ["comparison_basis"] == "forecast" or authority.national.get("surveillance"):
                summary += " " + authority.national["shipment_notice"][0]
            if econ["comparison_basis"] == "historical":
                summary += " The duty difference uses the historical treaty base. Confirm the ordinary rate at entry."
        else:
            summary += f"{psr.ctc_level} {'passes' if math['ctc_passed'] else 'fails'} the screen."
        if local:
            summary += (" The Australian import check uses customs value or ex-works price. "
                        "The FOB calculation is a treaty reference only.")
        if plans:
            summary += " " + plans[0].summary
        elif status == "DOES_NOT_QUALIFY" and not any(row.swappable for row in shipment.bom_lines):
            summary += " No replacement is authorised. Check permission with the buyer before enabling an input."
        if not econ["available"]:
            summary += " " + econ["reason"]
        elif econ["comparison_pct"] < econ["preference_pct"]:
            from cepa.economics import lower_duty_message
            lower = lower_duty_message(econ)
            summary += " " + (lower[0] if lower else "Ordinary duty is lower. No additional relief is modelled from CEPA.")
        if status == "QUALIFIES":
            summary += " This is a conditional screen. Verify source evidence and current rates with a specialist."
    # Legacy CTC fields report the requested arithmetic sensitivity, including
    # the strict 7% boundary. effective_ctc_passed is the operational gate.
    declared = math["weight_model"]
    return OriginVerdict(
        shipment_id=shipment.shipment_id, corridor=corridor,
        treaty_name="UAE → EAEU" if authority and authority.national.get("member_hold") else treaty.name,
        treaty_citation=psr.citation, coverage_tier=treaty.coverage_tier,
        in_force_date=evidence["national"]["entry"] or treaty.in_force_date,
        product_hs_code=shipment.product_hs_code, product_category_label=psr.label,
        scenario_kind=shipment.scenario_kind, screening_date=today.isoformat(),
        status=status, headline=headline, plain_english_summary=summary, evidence=evidence,
        economics=econ, unresolved=([reason] if reason and reason != " ".join(issues) else []) + issues,
        free_zone_eligible=treaty.free_zone_eligible, free_zone_citation=treaty.free_zone_article,
        tariff_treatment=line.treatment if line else "UNPRICED",
        tariff_staging_label=line.staging_label if line else (evidence["national"].get("stage_note")
            or "National line requires review" if evidence["national"]["exact"] else "No exact schedule line"),
        mfn_duty_rate_pct=econ["comparison_pct"], effective_mfn_rate_pct=econ["comparison_with_surcharge_pct"],
        surcharge_rate_pct=econ["assumed_surcharge_pct"] if econ["available"] else None,
        cepa_preferential_rate_pct=econ["preference_pct"], effective_cepa_rate_pct=econ["preference_with_surcharge_pct"],
        mfn_duty_aed=econ["comparison_aed"], cepa_duty_aed=econ["preference_aed"],
        duty_at_stake_per_shipment_aed=econ["buyer_gross_aed"], duty_at_stake_annual_aed=econ["annual_buyer_gross_aed"],
        tariff_source_note=line.source_citation if line else (evidence["national"].get("source_title") or "No schedule row"),
        rule_logic=psr.logic, psr_rule_code=psr.rule_code, ctc_required=math.get("partner", {}).get("shift") or psr.ctc_level,
        ctc_passed=declared["ctc_passed"] if declared else math["ctc_passed"],
        effective_ctc_passed=math["ctc_passed"], ctc_failed_lines=[b.line_id for b in math["ctc_failed_lines"]],
        de_minimis_applied=declared["tolerance_applied"] if declared else math["de_minimis_applied"],
        de_minimis_pct_used=declared["used"] if declared else math["de_minimis_used"],
        de_minimis_limit_pct=declared["limit"] if declared else math["de_minimis_limit"], rvc_checks=math["rvc_checks"],
        best_rvc_method=best.method, best_rvc_pct=best.computed_pct, best_rvc_required_pct=best.required_pct,
        rvc_shortfall_pct=math["shortfall_pct"], rvc_shortfall_aed=math["shortfall_aed"],
        originating_materials_aed=math["orig_aed"], bilateral_cumulation_aed=math["bilateral_aed"],
        non_originating_materials_aed=math["nom_aed"], unverified_materials_aed=math["unverified_aed"],
        indirect_neutral_excluded_aed=math["indirect_excluded_aed"], rollup_evaluations=math["rollup_evals"],
        contradictions=contradictions, insufficient_operation_triggered=insufficient,
        blocking_questions=questions, swap_plans=plans, customs_filing_codes={},
        bom_sha256=bom_snapshot_hash(shipment), rulebook_sha256=rulebook_hash(corridor, shipment.product_hs_code),
    )
