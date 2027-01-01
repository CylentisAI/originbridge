"""Review aids. Dates, movement in costs, documents and alternative destinations."""
from __future__ import annotations

from datetime import date, datetime, timezone
import hashlib
import json
import math
import re
from typing import Any

from cepa.controls import review_documents
from cepa.engine import _evaluate_bom_math, evaluate_shipment
from cepa.models import OriginVerdict, ShipmentInput
from cepa.schedules import TABLES, as_of_today, calendar_day, hs_digits, lookup_tariff_8digit
from cepa.treaties import PARTNER_SCREENS, SCREENED, SIGNED_PENDING_CEPAS, TREATIES, lookup_psr
from cepa.planning import lifecycle as planning
from cepa.national import destination_key, profile
from cepa.national_data import matches as national_codes


def run_multi_cepa_radar(shipment: ShipmentInput, verdict: OriginVerdict | None = None) -> dict:
    """An HS6 lead in another country is not an HS8 classification there."""
    v = verdict or evaluate_shipment(shipment)
    # Re-run the real planning engine for each market. Never transplant an
    # eight-digit classification or a rate from one schedule to another.
    radar = planning.run_multi_cepa_radar(shipment)
    models = {row["corridor"]: row for row in radar["corridors"]}
    corridors = []
    hs = destination_key(shipment.destination_corridor, shipment.product_hs_code)[0][:6]
    national = v.evidence.get("national") or {}
    for key, t in TREATIES.items():
        is_selected = key == shipment.destination_corridor
        matches, total = national_codes(key, hs)
        source = profile(key)
        source_rule = next((x["url"] for x in v.evidence.get("sources", ()) if x["kind"]=="rule"), "") if is_selected else ""
        corridors.append({
            "corridor": key, "partner_name": t.partner_name, "planning": models[key],
            "coverage_tier": v.coverage_tier if is_selected else "NATIONAL_REVIEW",
            "shipment_screen": source["shipment_screen"],
            "shipment_scope": national.get("shipment_scope") if is_selected else None,
            "confirmed_code": national.get("display_code") if is_selected and national.get("exact") else None,
            "comparison_basis": v.economics.get("comparison_basis") if is_selected else None,
            "in_force_date": t.in_force_date, "national_entry": source["entry"],
            "national_digits": source["digits"], "national_indexed": source["indexed"],
            "source_version":source["version"], "national_url":source["source_url"],
            "status": v.status if is_selected else "RECLASSIFY_FOR_MARKET",
            "headline": v.headline if is_selected else "Confirm the national classification and destination-specific terms.",
            "rule_summary": v.psr_rule_code if is_selected else "Confirm the national code to test the product rule.",
            "rule_url": source_rule, "candidate_lines": matches[:25],
            "total_candidate_lines": total, "qualifies_now": v.status == "QUALIFIES" if is_selected else None,
            "effective_mfn_rate_pct": v.effective_mfn_rate_pct if is_selected else None,
            "effective_cepa_rate_pct": v.effective_cepa_rate_pct if is_selected else None,
            "duty_at_stake_aed": v.duty_at_stake_per_shipment_aed if is_selected else None,
        })
    return {"total_corridors_scanned": len(corridors), "classifications_evaluated": int(v.corridor in SCREENED and bool(national.get("exact"))),
            "qualifies_today_count": int(v.status == "QUALIFIES"), "unlockable_with_swap_count": int(bool(v.swap_plans)),
            "modelled_passes": radar["qualifies_today_count"],
            "modelled_with_swap": radar["unlockable_with_swap_count"],
            "headline": f"{len(corridors)} markets with planning models and national shipment checks. "
                        "Confirm the classification, proof and rate for each destination.",
            "corridors": corridors, "signed_pending": radar["signed_pending"], "research_only": [
                {"corridor": c, "partner_name": t.partner_name, "status": "HOLD_TREATY_NOT_IN_FORCE"}
                for c, t in SIGNED_PENDING_CEPAS.items()]}


def audit_export_doc_pack(shipment: ShipmentInput, verdict: OriginVerdict) -> dict:
    return review_documents(shipment, verdict.contradictions)


def compute_origin_drift_guard(shipment: ShipmentInput, verdict: OriginVerdict, *, fx_shock_pct: float = 0.0) -> dict:
    if not math.isfinite(fx_shock_pct) or not -95 <= fx_shock_pct <= 500:
        raise ValueError("Use a stress between −95% and +500%.")
    authority = None
    if shipment.destination_corridor in PARTNER_SCREENS:
        from cepa.partner_screen import screen
        authority = screen(shipment.destination_corridor, shipment.product_hs_code, shipment.import_day(), shipment=shipment)
        treaty, psr = authority.treaty, authority.psr
    else:
        treaty, psr = lookup_psr(shipment.destination_corridor, shipment.product_hs_code)
    today = date.fromisoformat(shipment.assessment_date) if shipment.assessment_date else as_of_today()
    alerts, exposed = [], []
    for row in shipment.bom_lines:
        if row.declaration_expiry_date:
            try:
                days = (calendar_day(row.declaration_expiry_date) - today).days
            except ValueError:
                days = None
            if days is None or days <= 60:
                alerts.append({"line_id": row.line_id, "supplier_name": row.supplier_name, "days_remaining": days,
                               "expiry_date": row.declaration_expiry_date,
                               "status": "INVALID" if days is None else "EXPIRED" if days < 0 else "RENEW_SOON"})
        if (row.currency.upper() not in ("AED", "USD") and not row.is_indirect_material and
                row.packaging_role != "transport" and (row.origin_country or "").upper() not in treaty.allowed_origin_countries):
            exposed.append(row.line_id)
    exposure = sum(b.cost_aed for b in shipment.bom_lines if b.line_id in exposed)

    def shock_lines(pct):
        return [b.model_copy(update={"cost_aed": round(b.cost_aed * (1 + pct / 100), 2), "cost_foreign": None})
                if b.line_id in exposed else b for b in shipment.bom_lines]

    def passes(pct):
        return _evaluate_bom_math(shipment, treaty, psr, shock_lines(pct), authority=authority)["psr_passed"]

    shocked = evaluate_shipment(shipment.model_copy(update={"bom_lines": shock_lines(fx_shock_pct)})) if fx_shock_pct else verdict
    threshold = valuation = None
    if exposure and verdict.status == "QUALIFIES" and not passes(500):
        lo, hi = 0., 500.
        for _ in range(28):
            mid = (lo + hi) / 2
            if passes(mid):
                lo = mid
            else:
                hi = mid
        first = _evaluate_bom_math(shipment, treaty, psr, shock_lines(hi), authority=authority)
        # A valuation inconsistency stops a scenario, but does not establish
        # the cost change at which the product rule would fail.
        if first["valuation_gap"] is not None:
            valuation = round(lo, 3)
        else:
            threshold = round(lo, 3)
    risk = ("HOLD" if verdict.status != "QUALIFIES" else "REVIEW" if
            alerts or shocked.status != "QUALIFIES" or any(t is not None and t < 8 for t in (threshold,valuation)) else "MONITOR")
    return {
        "risk_level": risk, "headline": f"At {fx_shock_pct:+g}% input cost, {shocked.headline.lower()}.",
        "current_margin_pct": round(verdict.best_rvc_pct - verdict.best_rvc_required_pct, 4) if verdict.rvc_checks else None,
        "foreign_non_originating_aed": verdict.non_originating_materials_aed,
        "floating_fx_exposure_aed": round(exposure, 2), "exposed_lines": exposed,
        "break_even_foreign_cost_rise_aed": round(threshold * exposure / 100, 2) if threshold is not None else None,
        "valuation_review_rise_pct": valuation,
        "break_even_foreign_cost_rise_pct": threshold, "fx_shock_tested_pct": fx_shock_pct,
        "shocked_status": shocked.status, "shocked_rvc_pct": shocked.best_rvc_pct if shocked.rvc_checks else None,
        "shocked_still_qualifies": shocked.status == "QUALIFIES",
        "shocked_duty_exposure_aed": shocked.cepa_duty_aed if shocked.status == "QUALIFIES" else shocked.mfn_duty_aed,
        "expiring_declarations": alerts,
        "monitoring_note": "Fixed FOB and EXW. Only foreign non-originating lines outside AED and USD move. "
                           "The valuation boundary requires reconciliation. The origin threshold is separate from profitability. Blank means no supported crossing within +500% or already held.",
    }


_HS_LEADS = [
    ("3304.99.90", "Skincare Serums, Creams & Lotions", ["serum", "skincare", "cream", "lotion", "moisturizer", "botanical", "cosmetic", "facial", "night"]),
    ("3304.10.00", "Lip Make-Up Preparations", ["lip", "lipstick", "gloss", "balm", "makeup", "make-up"]),
    ("8481.80.30", "Motorized Industrial & HVAC Control Valves", ["valve", "hvac", "chilled", "control", "flow", "industrial", "actuator", "plumbing", "piping"]),
    ("8415.82.10", "Commercial Packaged Air Conditioning & HVAC Chiller Units", ["air conditioning", "ac", "chiller", "cooling unit", "hvac unit", "split"]),
    ("7610.10.00", "Architectural Aluminium Doors, Windows & Curtain Wall Frames", ["aluminium", "aluminum", "facade", "curtain wall", "window", "frame", "extrusion", "door", "structural"]),
    ("1806.90.00", "Confectionery & Assorted Chocolate Preparations", ["chocolate", "cocoa", "confectionery", "gift tin", "praline", "truffle", "sweet", "artisan"]),
    ("8504.40.90", "Static Converters, Solar Inverters & Industrial UPS Systems", ["inverter", "converter", "ups", "power supply", "solar", "rectifier", "electrical"]),
    ("3901.10.10", "Linear Low-Density Polyethylene", ["ldpe", "polyethylene", "polymer", "resin", "plastic pellet", "petrochemical"]),
    ("8708.99.99", "Motor Vehicle Parts, Brackets & Assemblies", ["auto", "automotive", "vehicle", "car part", "bracket", "chassis", "suspension"]),
    ("2710.12.21", "Light Naphtha", ["naphtha", "light naphtha", "petrochemical", "feedstock", "petroleum", "refinery"]),
    ("7108.12.00", "Unwrought Non-Monetary Gold Bullion", ["gold", "bullion", "bar", "precious metal", "jewellery", "jewelry", "7108"]),
    ("7110.11.10", "Platinum Unwrought / Alloys", ["platinum", "palladium", "rhodium", "alloy", "7110", "precious"]),
    ("7408.11.90", "Refined Copper Wire", ["copper", "wire", "rod", "cable", "conductor", "7408"]),
    ("2008.19.20", "Roasted Areca / Betel Nuts", ["areca", "betel", "roasted nut", "nuts", "2008", "0802"]),
    ("7113.19.10", "Plain / Unset Gold Jewellery", ["gold jewellery", "gold jewelry", "jewellery", "jewelry", "bracelet", "necklace", "bangle", "7113"]),
    ("7404.00.12", "Copper Waste & Scrap", ["copper scrap", "metal scrap", "waste scrap", "7404", "7602"]),
    ("1806.31.00", "Filled chocolate bars", ["chocolate", "filled bar", "filled chocolate"]),
]


def triage_hs_candidates(product_description: str, corridor: str = "UAE-IN") -> dict:
    query = product_description.casefold()
    if corridor in PARTNER_SCREENS:
        result = planning.triage_hs_candidates(product_description, corridor)
        for row in result["candidates"]:
            row.update(source_url="", rule_url="", rule=row["cepa_2027_treatment"],
                       treatment="PLANNING_LEAD", source="Original planning model", alternatives=0)
        from cepa.national import normal_code, reading
        # A planning suggestion may supply only an HS family. Do not reuse
        # the seed model's suffix in a different national classification.
        families=list(dict.fromkeys(normal_code(x.get("hs8",""))[:6] for x in result["candidates"]))
        raw, control = destination_key(corridor, product_description)
        if raw and len(raw)>=6:
            families=[raw + (control or "")]
        result["national"]=[reading(corridor,p,as_of_today()) for p in families[:6] if len(p)>=6]
        return result
    if corridor not in SCREENED:
        return {"query": product_description, "candidates": [], "requires_customs_broker_confirmation": True,
                "notice": "Destination outside the supported schedule set."}
    ranked = {}
    clean = hs_digits(query)
    for code, title, keywords in _HS_LEADS:
        digits = hs_digits(code)
        score = sum(len(kw) for kw in keywords if re.search(r"(?<!\w)" + re.escape(kw) + r"(?!\w)", query))
        if len(clean) >= 4 and digits.startswith(clean):
            score += 100
        if not score:
            continue
        ranked[digits[:6]] = max((score, title), ranked.get(digits[:6], (0, "")))
    if len(clean) in (6, 8):
        ranked[clean[:6]] = (200, f"HS {clean[:6]}")
    book = TABLES[TREATIES[corridor].partner_country]
    candidates = []
    for prefix, (score, title) in sorted(ranked.items(), key=lambda entry: -entry[1][0])[:4]:
        possible = [k for k in book if k.startswith(prefix)]
        possible.sort(key=lambda k: (k != clean, k not in {hs_digits(x[0]) for x in _HS_LEADS}, k))
        for code in possible[:3]:
            if len(clean) == 8 and code != clean:
                continue
            t = lookup_tariff_8digit(corridor, code)
            _, psr = lookup_psr(corridor, code)
            candidates.append({"hs8": f"{code[:4]}.{code[4:6]}.{code[6:]}", "title": title,
                               "source_url": t.source_url, "rule_url": psr.url, "rule": psr.rule_code,
                               "treatment": t.treatment, "source": t.source_citation,
                               "alternatives": len(possible)})
    return {"query": product_description, "corridor": corridor, "requires_customs_broker_confirmation": True,
            "candidates": candidates, "notice": "Keyword leads only. Check product composition, HS edition and exact national descriptions with a broker."}


def build_audit_response_vault(*, shipment: ShipmentInput, verdict: OriginVerdict, doc_audit: dict[str, Any],
                               drift_guard: dict[str, Any], dossier_text: str | None, receipt_bundle: dict | None,
                               supplier_declaration_ref: str = "") -> dict:
    body = {
        "schema": "OriginBridge/Review-1", "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "notice": "Planning record. Retention, declarations, tariff relief and document authenticity require independent review.",
        "shipment_id": shipment.shipment_id, "corridor": shipment.destination_corridor,
        "shipment": shipment.model_dump(mode="json"), "verdict_status": verdict.status,
        "verdict": verdict.model_dump(mode="json"), "doc_review": doc_audit, "stress": drift_guard,
        "supplier_declaration_reference_only": supplier_declaration_ref or None,
        "signed_openorigin_receipt": receipt_bundle, "dossier_text": dossier_text,
    }
    return {"vault_sha256": hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":")).encode()).hexdigest(), **body}
