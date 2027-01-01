"""Autonomous multi-step CEPA Origin & Local Sourcing Agent with trace & human gates."""
from __future__ import annotations

import re
import time
from typing import Any

from cepa.duration_text import days_ar, days_en
from cepa.engine import evaluate_shipment
from cepa.planning.engine import evaluate_shipment as evaluate_model
from cepa.treaties import TREATIES, SIGNED_PENDING_CEPAS
from cepa.examples import DEMO_SCENARIOS
from cepa.origins import COUNTRY_CODES
from cepa.lifecycle import (
    audit_export_doc_pack,
    compute_origin_drift_guard,
    run_multi_cepa_radar,
)
from cepa.models import (
    CounterfactualSwapPlan,
    OriginVerdict,
    RfqDraft,
    ShipmentInput,
    TraceStep,
)
from cepa.models import SupplierMatch
from cepa.treaties import lookup_psr


def draft_bilingual_rfq(shipment: ShipmentInput, verdict: OriginVerdict,
                        plan: CounterfactualSwapPlan, *, selected: SupplierMatch | None = None,
                        deadline_days: int | None = None) -> list[RfqDraft]:
    treaty, _ = lookup_psr(shipment.destination_corridor, shipment.product_hs_code, shipment.import_day())
    drafts = []
    for swap in plan.swaps:
        sup = selected or swap.recommended_suppliers[0]
        if sup.supplier_id not in {s.supplier_id for s in swap.recommended_suppliers}:
            raise ValueError("Supplier outside the current plan.")
        line = next(b for b in shipment.bom_lines if b.line_id == swap.line_id)
        # Never insert a raw WhatsApp line, amount, contact, comment or filename
        # into a message intended for a third party. The buyer can share specs
        # separately. Echo only a catalogue family and bounded reference fields.
        family = line.category.replace("_", " ") if line.category in sup.categories else "component"
        safe_labels = {b["description"] for example in DEMO_SCENARIOS.values()
                       for b in example["shipment"]["bom_lines"]}
        component = line.description if line.description in safe_labels else family
        reference = (line.line_id if re.fullmatch(r"BOM-\d{1,4}", line.line_id)
                     else f"Input-{shipment.bom_lines.index(line)+1:02d}")
        hs = line.hs_code if re.fullmatch(r"\d{4}\.?\d{2}(?:\.?\d{2})?", line.hs_code) else "to confirm"
        en_time = f"We need delivery within {days_en(deadline_days, 'calendar')}. " if deadline_days else ""
        ar_time = f"نحتاج إلى التسليم خلال {days_ar(deadline_days, calendar=True, oblique=True)}. " if deadline_days else ""
        if deadline_days and shipment.expected_shipment_date:
            en_time += f"Declaration must cover shipment on {shipment.expected_shipment_date}. "
            ar_time += f"يجب أن يغطي الإقرار تاريخ الشحن {shipment.expected_shipment_date}. "
        if shipment.expected_import_date and shipment.expected_import_date != shipment.expected_shipment_date:
            en_time += f"Confirm that evidence remains valid through entry on {shipment.expected_import_date}. "
            ar_time += f"أكّد صلاحية الإثبات حتى تاريخ الاستيراد {shipment.expected_import_date}. "
        origin = ("Provide a dated, signed origin declaration identifying the factory, component, "
                  "manufacturing country, lot and validity period. State any conditions or exclusions.")
        subject = f"Quotation request · {reference} · HS {hs}"
        body = (
            f"Dear {sup.name},\n\nPlease quote for {component} ({reference}, input HS {hs}). "
            f"We are assessing the {treaty.partner_name} shipment under {treaty.name}.\n\n"
            f"{en_time}Confirm the delivered total in AED, availability, minimum order, tooling and calendar days to delivery. "
            "Confirm specifications and quantities with us before pricing.\n\n"
            f"{origin}\n\nFor quotation only. No purchase commitment.\nExport operations"
        )
        ar = (
            f"السادة {sup.name}،\n\nنرجو تقديم عرض سعر للمكوّن {component} "
            f"({reference}، الرمز الجمركي {hs}).\n\n"
            f"{ar_time}يرجى تأكيد السعر الإجمالي بالدرهم شاملاً التسليم، والحد الأدنى للطلب، "
            "وتكاليف القوالب، ومدة التسليم بالأيام التقويمية. يرجى تأكيد الكميات والمواصفات معنا قبل التسعير.\n\n"
            "يرجى إرفاق إقرار منشأ مؤرّخ وموقّع يبيّن المصنع والمكوّن وبلد التصنيع والدفعة ومدة الصلاحية وأي استثناءات.\n\n"
            "هذا طلب عرض سعر فقط ولا يمثّل التزاماً بالشراء.\nفريق التصدير"
        )
        drafts.append(RfqDraft(
            draft_id=f"RFQ-{line.line_id}-{sup.supplier_id}", supplier_name=sup.name,
            supplier_country=sup.country, supplier_zone=sup.zone_or_city,
            line_id=line.line_id, component_description=component,
            target_annual_volume_aed=round(swap.current_cost_aed * shipment.annual_shipments, 2),
            subject_en=subject, body_en=body, subject_ar=f"طلب عرض سعر · {reference}", body_ar=ar,
            origin_declaration_clause=origin, bound_bom_sha256=verdict.bom_sha256,
        ))
    return drafts


def run_cepa_agent(shipment: ShipmentInput, *, intake_meta: dict[str, Any] | None = None,
                   reviewer_name: str = "", reviewer_note: str = "", fx_shock_pct: float = 0.0) -> dict[str, Any]:
    """Read-only analysis. Approval, signing and the final document live in the case runtime."""
    start = time.perf_counter()
    meta = intake_meta or {}
    trace = []
    last = start

    def step(title, action, outcome, actor="DETERMINISTIC_ENGINE"):
        nonlocal last
        now = time.perf_counter()
        trace.append(TraceStep(step=len(trace)+1, stage=title, actor=actor, action=action,
                               outcome=outcome, duration_ms=round((now - last) * 1000, 3)).model_dump())
        last = now

    step("Intake", f"Read {len(shipment.bom_lines)} materials from {meta.get('mode', 'structured data')}",
         f"{shipment.destination_corridor} · HS {shipment.product_hs_code}",
         "LLM_INTAKE" if meta.get("mode") == "live_llm" else "DETERMINISTIC_ENGINE")
    verdict = evaluate_shipment(shipment)
    step("Origin and tariff", verdict.psr_rule_code, verdict.headline)
    drafts = []
    if verdict.swap_plans:
        drafts = draft_bilingual_rfq(shipment, verdict, verdict.swap_plans[0])
        step("Local sourcing", "Compare sourcing leads by line, rule and incremental cost",
             f"{len(verdict.swap_plans)} options · {len(drafts)} bilingual requests held", "SUPPLIER_TOOL")
    elif verdict.blocking_questions:
        step("Evidence request", "Hold unverified components", verdict.blocking_questions[0].question_en, "HUMAN_GATE")
    radar = run_multi_cepa_radar(shipment, verdict)
    model = (evaluate_model(shipment) if shipment.destination_corridor in TREATIES
             or shipment.destination_corridor in SIGNED_PENDING_CEPAS else None)
    step("Market radar", "Recalculate the materials under each corridor model", radar["headline"])
    audit = audit_export_doc_pack(shipment, verdict)
    drift = compute_origin_drift_guard(shipment, verdict, fx_shock_pct=fx_shock_pct)
    step("Evidence", f"Review {audit['docs_checked']} documents, input exposure and alternative tariff lines",
         f"{audit['overall_status']} · {drift['risk_level']}")
    step("Human control", "Stop before external action or record approval",
         "No messages sent, purchases made or preference filed.", "HUMAN_GATE")
    return {
        "shipment": shipment.model_dump(), "verdict": verdict.model_dump(),
        "rfq_drafts": [d.model_dump() for d in drafts], "dossier_text": None, "receipt_bundle": None,
        "planning_verdict": model.model_dump() if model else None,
        "radar": radar, "doc_audit": audit, "drift_guard": drift, "trace": trace,
        "telemetry": {"total_duration_ms": round((time.perf_counter() - start) * 1000, 3),
                      "scope": "Server analysis after intake. Excludes human response and network.",
                      "intake_ms": meta.get("duration_ms"), "estimated_cost_usd": meta.get("estimated_cost_usd")},
    }


def apply_swap_plan(
    shipment: ShipmentInput,
    plan_id: str,
    supplier_overrides: dict[str, str] | None = None,
) -> ShipmentInput:
    """Apply a deterministic swap plan to produce an updated ShipmentInput for live re-adjudication."""
    return apply_evaluated_swap(shipment, evaluate_shipment(shipment), plan_id, supplier_overrides)


def apply_evaluated_swap(shipment: ShipmentInput, verdict: OriginVerdict, plan_id: str,
                         supplier_overrides: dict[str, str] | None = None) -> ShipmentInput:
    """Apply only a candidate from a fresh, server-computed assessment."""
    plan = next((p for p in verdict.swap_plans if p.plan_id == plan_id), None)
    if not plan:
        raise ValueError(f"Swap plan '{plan_id}' not found for shipment {shipment.shipment_id}.")

    overrides = supplier_overrides or {}
    if set(overrides) - {s.line_id for s in plan.swaps}:
        raise ValueError("Supplier override outside plan.")
    updates: dict[str, dict[str, Any]] = {}
    for swap in plan.swaps:
        chosen_id = overrides.get(swap.line_id)
        sup = next((s for s in swap.recommended_suppliers if s.supplier_id == chosen_id), swap.recommended_suppliers[0])
        if chosen_id and sup.supplier_id != chosen_id:
            raise ValueError("Supplier is not a candidate for this line.")
        delta_aed = (swap.estimated_switch_cost_aed if sup == swap.recommended_suppliers[0] else
                     round(swap.current_cost_aed * (sup.indicative_price_delta_pct / 100.0), 2))
        updates[swap.line_id] = {
            "origin_country": sup.country,
            "origin_verified": True,
            "supplier_name": f"{sup.name} ({sup.zone_or_city})",
            "cost_aed": round(swap.current_cost_aed + delta_aed, 2),
            "currency": "AED", "cost_foreign": None, "sub_bom": [], "declaration_expiry_date": None,
            "source_reference": f"Counterfactual {sup.supplier_id} · assumes evidence and AED {delta_aed:,.2f} premium",
        }

    new_lines = [
        line.model_copy(update=updates[line.line_id]) if line.line_id in updates else line
        for line in shipment.bom_lines
    ]
    return shipment.model_copy(update={"bom_lines": new_lines, "scenario_kind": "what_if"})


def resolve_missing_origin(
    shipment: ShipmentInput,
    *,
    line_id: str,
    origin_country: str,
    origin_verified: bool = False,
    supplier_name: str | None = None,
) -> ShipmentInput:
    """Apply an exporter's human answer to a missing origin question and re-evaluate."""
    if not origin_country.isascii() or origin_country.upper() not in COUNTRY_CODES:
        raise ValueError("Provide an ISO two-letter country code.")
    new_lines = []
    found = False
    for line in shipment.bom_lines:
        if line.line_id == line_id:
            if line.origin_country and line.origin_verified:
                raise ValueError("Only missing origin facts can be resolved here.")
            found = True
            upd: dict[str, Any] = {
                "origin_country": origin_country.strip().upper(),
                "origin_verified": origin_verified,
                "source_reference": f"{line.source_reference} · Human-confirmed origin={origin_country.upper()}",
            }
            if supplier_name:
                upd["supplier_name"] = supplier_name
            new_lines.append(line.model_copy(update=upd))
        else:
            new_lines.append(line)
    if not found:
        raise ValueError(f"BOM line '{line_id}' not found.")
    return shipment.model_copy(update={"bom_lines": new_lines})
