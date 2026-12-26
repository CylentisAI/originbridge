"""Autonomous multi-step CEPA Origin & Local Sourcing Agent with trace & human gates."""
from __future__ import annotations

import time
from typing import Any

from cepa.engine import evaluate_shipment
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
from cepa.receipt import build_coo_dossier_text, sign_origin_dossier
from cepa.treaties import lookup_psr


def draft_bilingual_rfq(
    shipment: ShipmentInput,
    verdict: OriginVerdict,
    plan: CounterfactualSwapPlan,
) -> list[RfqDraft]:
    """Generate ready-to-review bilingual (EN/AR) RFQs + Supplier Origin Declaration clauses.

    All drafts are HELD UNSENT until explicit human approval.
    """
    treaty, _ = lookup_psr(shipment.destination_corridor, shipment.product_hs_code)
    drafts: list[RfqDraft] = []
    for swap in plan.swaps:
        sup = swap.recommended_suppliers[0]
        annual_vol = round(swap.current_cost_aed * shipment.annual_shipments, 2)
        origin_clause = (
            f"Mandatory CEPA Condition: Supplier must issue a signed Supplier Origin Declaration / "
            f"Preferential Origin Statement confirming manufacture in {sup.country} under "
            f"{treaty.name} ({treaty.chapter_citation}) for HS {swap.line_id}."
        )
        subject_en = (
            f"RFQ & CEPA Origin Declaration Request — {swap.description} "
            f"(Est. AED {annual_vol:,.0f}/yr | {shipment.exporter_name})"
        )
        body_en = (
            f"Dear {sup.name} Export / Commercial Team ({sup.zone_or_city}),\n\n"
            f"We are {shipment.exporter_name}, operating out of {shipment.exporter_zone}. "
            f"We are qualifying our {shipment.product_name} (HS {shipment.product_hs_code}) for "
            f"0% preferential tariff export to {treaty.partner_name} under the {treaty.name}.\n\n"
            f"To meet our regional value content threshold and prioritize local UAE / CEPA sourcing, "
            f"we are requesting a formal quotation for:\n"
            f"  • Component       : {swap.description}\n"
            f"  • Target Per-Order: ~AED {swap.current_cost_aed:,.0f} ({shipment.annual_shipments} shipments/yr ≈ AED {annual_vol:,.0f}/yr)\n"
            f"  • Delivery Point  : {shipment.exporter_zone}\n\n"
            f"Required alongside your commercial quote:\n"
            f"  1. Unit pricing & MOQ (confirming competitiveness against our current landed baseline)\n"
            f"  2. Lead time for initial pilot batch\n"
            f"  3. Written confirmation that you can provide a signed Supplier Origin Declaration "
            f"confirming {sup.country} originating status under {treaty.name}.\n\n"
            f"[DRAFT HELD FOR HUMAN REVIEW — NOT DISPATCHED AUTOMATICALLY]\n"
            f"Bound BOM Hash: {verdict.bom_sha256[:16]}..."
        )
        subject_ar = (
            f"طلب عرض سعر وإقرار منشأ اتفاقية الشراكة الاقتصادية الشاملة — {swap.description} "
            f"(حوالي {annual_vol:,.0f} درهم سنوياً)"
        )
        body_ar = (
            f"السادة فريق المبيعات في {sup.name} ({sup.zone_or_city})، تحية طيبة وبعد،\n\n"
            f"نحن شركة {shipment.exporter_name} ({shipment.exporter_zone})، ونعمل حالياً على تأهيل منتجنا "
            f"({shipment.product_name} — البند الجمركي {shipment.product_hs_code}) للاستفادة من الإعفاء الجمركي (0%) "
            f"تحت {treaty.name}.\n\n"
            f"نرغب بالحصول على عرض سعر رسمي لتوريد البند التالي محلياً:\n"
            f"  • الصنف المطلوب : {swap.description}\n"
            f"  • القيمة التقديرية للطلبية : {swap.current_cost_aed:,.0f} درهم ({shipment.annual_shipments} شحنات سنوياً)\n\n"
            f"يرجى تأكيد السعر، مدة التوريد، وإمكانية إصدار إقرار منشأ رسمي يثبت تصنيع الصنف داخل ({sup.country}) "
            f"لأغراض شهادة المنشأ التفضيلية في غرفة دبي.\n\n"
            f"[مسودة موقوفة بانتظار اعتماد المسؤول البشري — لم يتم إرسالها تلقائياً]"
        )
        drafts.append(
            RfqDraft(
                draft_id=f"RFQ-{plan.plan_id}-{swap.line_id}",
                status="HELD_FOR_HUMAN_APPROVAL",
                supplier_name=sup.name,
                supplier_country=sup.country,
                supplier_zone=sup.zone_or_city,
                line_id=swap.line_id,
                component_description=swap.description,
                target_annual_volume_aed=annual_vol,
                subject_en=subject_en,
                body_en=body_en,
                subject_ar=subject_ar,
                body_ar=body_ar,
                origin_declaration_clause=origin_clause,
                bound_bom_sha256=verdict.bom_sha256,
            )
        )
    return drafts


def run_cepa_agent(
    shipment: ShipmentInput,
    *,
    intake_meta: dict[str, Any] | None = None,
    reviewer_name: str = "Export Operations Manager (Pending Sign-Off)",
    reviewer_note: str = "",
    fx_shock_pct: float = 0.0,
) -> dict[str, Any]:
    """Execute the full multi-step CEPA Origin & Local Sourcing workflow with full telemetry."""
    trace: list[TraceStep] = []
    total_cost_usd = 0.0

    # Step 1: Intake telemetry
    intake_cost = float((intake_meta or {}).get("estimated_cost_usd", 0.0))
    total_cost_usd += intake_cost
    trace.append(
        TraceStep(
            step=1,
            stage="BOM & Shipment Intake",
            actor="LLM_INTAKE" if (intake_meta or {}).get("mode") == "live_llm" else "DETERMINISTIC_ENGINE",
            action=f"Loaded {len(shipment.bom_lines)} BOM lines for {shipment.product_name} ({shipment.destination_corridor})",
            outcome=f"FOB AED {shipment.fob_value_aed:,.0f} · {len(shipment.bom_lines)} components normalized",
            duration_ms=round(float((intake_meta or {}).get("duration_ms", 1.2)), 2),
            estimated_cost_usd=intake_cost,
            details=intake_meta or {"mode": "structured_input"},
        )
    )

    # Step 2: Deterministic CEPA Treaty Adjudication
    t0 = time.perf_counter()
    verdict = evaluate_shipment(shipment)
    dt_engine = round((time.perf_counter() - t0) * 1000.0, 2)
    trace.append(
        TraceStep(
            step=2,
            stage="Deterministic CEPA Treaty Engine",
            actor="DETERMINISTIC_ENGINE",
            action=f"Evaluated {verdict.psr_rule_code} across {len(verdict.rvc_checks)} RVC methods + CTC + De Minimis + Insufficient Ops",
            outcome=f"{verdict.status} · Best RVC {verdict.best_rvc_pct:.1f}% vs {verdict.best_rvc_required_pct:.1f}% required",
            duration_ms=dt_engine,
            estimated_cost_usd=0.0,
            details={
                "rule_logic": verdict.rule_logic,
                "ctc_passed": verdict.ctc_passed,
                "de_minimis_applied": verdict.de_minimis_applied,
                "bom_sha256": verdict.bom_sha256[:16],
                "rulebook_sha256": verdict.rulebook_sha256[:16],
            },
        )
    )

    rfq_drafts: list[RfqDraft] = []
    dossier_text: str | None = None
    signed_receipt_bundle: dict[str, Any] | None = None

    # Step 3: Branch according to deterministic verdict
    if verdict.status == "HOLD_MISSING_ORIGIN_FACTS":
        trace.append(
            TraceStep(
                step=3,
                stage="Human-in-the-Loop Uncertainty Gate",
                actor="HUMAN_GATE",
                action=f"Halted customs declaration; generated {len(verdict.blocking_questions)} minimal decision-changing question(s)",
                outcome="Waiting for exporter confirmation of unverified origin line(s) — zero guessing",
                duration_ms=0.4,
                estimated_cost_usd=0.0,
            )
        )
    elif verdict.status in (
        "BLOCKED_INSUFFICIENT_OPERATION",
        "EXCLUDED_FROM_CEPA",
        "HOLD_TRQ_AUTH_REQUIRED",
        "HOLD_TREATY_NOT_IN_FORCE",
        "BLOCKED_DIRECT_CONSIGNMENT",
    ):
        trace.append(
            TraceStep(
                step=3,
                stage="Statutory Schedule & Compliance Guardrail",
                actor="HUMAN_GATE",
                action=f"Blocked/held preferential CoO claim under status {verdict.status}",
                outcome=verdict.headline,
                duration_ms=0.3,
                estimated_cost_usd=0.0,
            )
        )
    elif verdict.status in ("DOES_NOT_QUALIFY", "BLOCKED_ORIGIN_CONTRADICTION") and verdict.swap_plans:
        t1 = time.perf_counter()
        top_plan = verdict.swap_plans[0]
        rfq_drafts = draft_bilingual_rfq(shipment, verdict, top_plan)
        dt_sourcing = round((time.perf_counter() - t1) * 1000.0, 2)
        trace.append(
            TraceStep(
                step=3,
                stage="Counterfactual Swap & Local Supplier Sourcing",
                actor="SUPPLIER_TOOL",
                action=f"Ranked {len(verdict.swap_plans)} qualifying local swap plan(s) across verified UAE & CEPA-partner plants",
                outcome=(
                    f"Top swap lifts local value to {top_plan.new_best_rvc_pct:.1f}% · "
                    f"Est. net savings AED {top_plan.net_savings_per_shipment_aed:,.0f}/shipment"
                ),
                duration_ms=dt_sourcing,
                estimated_cost_usd=0.0,
                details={"top_plan_id": top_plan.plan_id, "make_in_uae": top_plan.supports_make_in_uae},
            )
        )
        trace.append(
            TraceStep(
                step=4,
                stage="Bilingual RFQ & Origin Declaration Approval Gate",
                actor="HUMAN_GATE",
                action=f"Prepared {len(rfq_drafts)} EN/AR supplier RFQ draft(s) with CEPA Origin Declaration clause",
                outcome="HELD UNSENT — awaiting human approval to simulate swap or dispatch RFQ",
                duration_ms=0.5,
                estimated_cost_usd=0.0,
            )
        )
    elif verdict.status == "QUALIFIES":
        t2 = time.perf_counter()
        dossier_text = build_coo_dossier_text(
            shipment=shipment.model_dump(),
            verdict=verdict.model_dump(),
            reviewer_name=reviewer_name,
            reviewer_note=reviewer_note,
        )
        signed_receipt_bundle = sign_origin_dossier(
            dossier_text=dossier_text,
            bom_sha256=verdict.bom_sha256,
            rulebook_sha256=verdict.rulebook_sha256,
            verdict_status=verdict.status,
            corridor=verdict.corridor,
            reviewer_name=reviewer_name,
        )
        dt_sign = round((time.perf_counter() - t2) * 1000.0, 2)
        trace.append(
            TraceStep(
                step=3,
                stage="OpenOrigin/0.1 Ed25519 Dossier Signing",
                actor="CRYPTO_RECEIPT",
                action="Compiled Dubai Chamber CoO Evidence Dossier and signed Ed25519 provenance receipt",
                outcome=f"Signed offline-verifiable receipt bound to BOM {verdict.bom_sha256[:12]}…",
                duration_ms=dt_sign,
                estimated_cost_usd=0.0,
                details={"dossier_sha256": signed_receipt_bundle["receipt"]["dossier_sha256"][:16]},
            )
        )

    # Lifecycle intelligence (Multi-CEPA Radar + Pre-Flight Doc/LC Audit + FX/Expiry Drift Guard)
    t_lc = time.perf_counter()
    radar = run_multi_cepa_radar(shipment)
    doc_audit = audit_export_doc_pack(shipment, verdict)
    drift_guard = compute_origin_drift_guard(shipment, verdict, fx_shock_pct=fx_shock_pct)
    dt_lc = round((time.perf_counter() - t_lc) * 1000.0, 2)
    trace.append(
        TraceStep(
            step=len(trace) + 1,
            stage="Lifecycle Audit (Radar, Export Docs & Drift Guard)",
            actor="DETERMINISTIC_ENGINE",
            action=f"Scanned {radar['total_corridors_scanned']} UAE CEPAs, {doc_audit['docs_checked']} shipping docs & FX break-even headroom",
            outcome=(
                f"{radar['qualifies_today_count']}/{radar['total_corridors_scanned']} markets 0%-ready · "
                f"Docs: {doc_audit['overall_status']} · Drift: {drift_guard['risk_level']}"
            ),
            duration_ms=dt_lc,
            estimated_cost_usd=0.0,
        )
    )

    return {
        "shipment": shipment.model_dump(),
        "verdict": verdict.model_dump(),
        "rfq_drafts": [d.model_dump() for d in rfq_drafts],
        "dossier_text": dossier_text,
        "receipt_bundle": signed_receipt_bundle,
        "radar": radar,
        "doc_audit": doc_audit,
        "drift_guard": drift_guard,
        "trace": [t.model_dump() for t in trace],
        "telemetry": {
            "total_duration_ms": round(sum(t.duration_ms for t in trace), 2),
            "estimated_cost_usd": round(total_cost_usd, 6),
        },
    }


def apply_swap_plan(
    shipment: ShipmentInput,
    plan_id: str,
    supplier_overrides: dict[str, str] | None = None,
) -> ShipmentInput:
    """Apply a deterministic swap plan to produce an updated ShipmentInput for live re-adjudication."""
    verdict = evaluate_shipment(shipment)
    plan = next((p for p in verdict.swap_plans if p.plan_id == plan_id), None)
    if not plan:
        raise ValueError(f"Swap plan '{plan_id}' not found for shipment {shipment.shipment_id}.")

    overrides = supplier_overrides or {}
    updates: dict[str, dict[str, Any]] = {}
    for swap in plan.swaps:
        chosen_id = overrides.get(swap.line_id)
        sup = next((s for s in swap.recommended_suppliers if s.supplier_id == chosen_id), swap.recommended_suppliers[0])
        delta_aed = round(swap.current_cost_aed * (sup.indicative_price_delta_pct / 100.0), 2)
        updates[swap.line_id] = {
            "origin_country": sup.country,
            "origin_verified": True,
            "supplier_name": f"{sup.name} ({sup.zone_or_city})",
            "cost_aed": round(swap.current_cost_aed + delta_aed, 2),
            "source_reference": f"Local CEPA swap via {sup.supplier_id} (indicative +{sup.indicative_price_delta_pct:.1f}% pending RFQ)",
        }

    new_lines = [
        line.model_copy(update=updates[line.line_id]) if line.line_id in updates else line
        for line in shipment.bom_lines
    ]
    return shipment.model_copy(update={"bom_lines": new_lines})


def resolve_missing_origin(
    shipment: ShipmentInput,
    *,
    line_id: str,
    origin_country: str,
    origin_verified: bool = True,
    supplier_name: str | None = None,
) -> ShipmentInput:
    """Apply an exporter's human answer to a missing origin question and re-evaluate."""
    new_lines = []
    found = False
    for line in shipment.bom_lines:
        if line.line_id == line_id:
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
