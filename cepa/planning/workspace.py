"""A planning lens over the same validated shipment, case desk and signing tools."""
from __future__ import annotations

import time

from cepa.agent import apply_evaluated_swap, draft_bilingual_rfq, resolve_missing_origin
from cepa.controls import review_documents
from cepa.engine import evaluate_shipment as schedule_check
from cepa.markets import NOTICE
from cepa.models import ShipmentInput
from cepa.planning import engine, lifecycle
from cepa.receipt import verify_origin_receipt
from cepa.treaties import TREATIES, SIGNED_PENDING_CEPAS


def run(s: ShipmentInput):
    if s.destination_corridor not in TREATIES and s.destination_corridor not in SIGNED_PENDING_CEPAS:
        raise ValueError("Choose a destination to compare the shipment.")
    start = time.perf_counter()
    trace = []

    def step(name, result, actor="DETERMINISTIC_ENGINE"):
        nonlocal last
        end = time.perf_counter()
        trace.append({"step": len(trace)+1, "stage": name, "outcome": result, "actor": actor,
                      "duration_ms": round(1000*(end-last), 2)})
        last = end

    last = start
    step("Materials", f"{len(s.bom_lines)} input lines")
    verdict = engine.evaluate_shipment(s)
    step("Planning model", verdict.headline)
    checked = schedule_check(s)
    step("Schedule screen", checked.headline)
    drafts = draft_bilingual_rfq(s, verdict, verdict.swap_plans[0]) if verdict.swap_plans else []
    step("Supplier directory", f"{len(drafts)} bilingual drafts held", "SUPPLIER_TOOL")
    radar = lifecycle.run_multi_cepa_radar(s)
    step("Market radar", radar["headline"])
    audit = lifecycle.audit_export_doc_pack(s, verdict)
    current = review_documents(s, checked.contradictions)
    drift = lifecycle.compute_origin_drift_guard(s, verdict)
    step("Evidence and drift", audit["overall_status"])
    step("Review", "No contact, case approval or signature.", "HUMAN_GATE")
    return {"shipment": s.model_dump(), "verdict": verdict.model_dump(), "basis": "planning",
            "notice": NOTICE, "schedule_verdict": checked.model_dump(), "current_review": current,
            "rfq_drafts": [d.model_dump() for d in drafts], "dossier_text": None, "receipt_bundle": None,
            "radar": radar, "doc_audit": audit, "drift_guard": drift, "trace": trace,
            "telemetry": {"total_duration_ms": round((time.perf_counter()-start)*1000, 2),
                          "estimated_cost_usd": 0.0}}


def swap(s, plan_id, overrides):
    return run(apply_evaluated_swap(s, engine.evaluate_shipment(s), plan_id, overrides))


def resolve(s, **fields):
    return run(resolve_missing_origin(s, **fields))


def vault(s, ref, proof=None):
    v = engine.evaluate_shipment(s)
    receipt, dossier = None, None
    if proof:
        dossier = proof["dossier_text"]
        receipt = {"receipt": proof["receipt"], "public_key_hex": proof["public_key_hex"]}
        check = verify_origin_receipt(dossier_text=dossier, expected_bom_sha256=v.bom_sha256, **receipt)
        import json
        signed = json.loads(dossier)
        if (not check["valid"] or not check["matches_running_key"] or not isinstance(signed, dict)
                or signed.get("shipment") != s.model_dump() or signed.get("decision") != v.model_dump()
                or receipt["receipt"].get("status") != "planning_draft"):
            raise ValueError("Only the matching signed planning draft belongs in this vault.")
    return lifecycle.build_audit_response_vault(
        shipment=s, verdict=v, doc_audit=lifecycle.audit_export_doc_pack(s, v),
        drift_guard=lifecycle.compute_origin_drift_guard(s, v), supplier_declaration_ref=ref,
        dossier_text=dossier, receipt_bundle=receipt)
