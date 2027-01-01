"""User-requested standalone OpenOrigin signatures, distinct from approved case records."""
from __future__ import annotations

import json

from cepa.controls import review_documents
from cepa.engine import evaluate_shipment
from cepa.markets import NOTICE
from cepa.models import ShipmentInput
from cepa.planning import engine
from cepa.receipt import sign_origin_dossier


def sign_planning_dossier(shipment: ShipmentInput, *, reviewer: str, basis: str,
                          note: str = "", expected: str | None = None) -> dict:
    """Derive the dossier on the server. No arbitrary signing, approval, filing or supplier action."""
    reviewer = reviewer.strip()
    if not 1 <= len(reviewer) <= 96 or not reviewer.isprintable() or len(note) > 1500:
        raise ValueError("A short reviewer label and a note of up to 1,500 characters are required.")
    checked = evaluate_shipment(shipment)
    if basis not in ("planning", "schedule"):
        raise ValueError("Unknown model.")
    v = engine.evaluate_shipment(shipment) if basis == "planning" else checked
    why = None
    if expected is not None and expected != v.bom_sha256:
        why = "The materials changed since the review."
    elif v.status != "QUALIFIES":
        why = "A passing origin model is required for a planning signature."
    elif checked.status not in {"QUALIFIES", "HOLD_CLASSIFICATION", "HOLD_SCOPE"}:
        why = "Resolve the conflicting schedule or evidence screen first."
    elif not review_documents(shipment, checked.contradictions)["planning_allowed"]:
        why = "Resolve conflicting documents before signing a draft."
    result = {"basis": basis, "status": v.status, "screen_status": checked.status, "notice": NOTICE}
    if why:
        return {**result, "signed": False, "reason": why}
    dossier = {
        "schema": "OpenOrigin/0.2/standalone-planning-draft",
        "scope": "Pre-submission modelling only. This signature records the inputs. No issuer, reviewer identity, "
                 "supplier declaration, entitlement, order or filing is certified.",
        "reviewer_label": reviewer, "note": note, **result,
        "shipment": shipment.model_dump(), "decision": v.model_dump(),
        "schedule_screen": {"status": checked.status, "headline": checked.headline,
                            "evidence": {k: v for k, v in checked.evidence.items() if k != "indonesia_advisory"},
                            "rulebook_sha256": checked.rulebook_sha256},
    }
    text = json.dumps(dossier, indent=2, sort_keys=True, ensure_ascii=False, allow_nan=False) + "\n"
    bundle = sign_origin_dossier(dossier_text=text, bom_sha256=v.bom_sha256, rulebook_sha256=v.rulebook_sha256,
                                 verdict_status=v.status, reviewer_name=reviewer, corridor=v.corridor,
                                 planning_draft=True)
    return {**result, "signed": True, "dossier_text": text, **bundle}
