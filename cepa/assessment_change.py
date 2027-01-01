"""Recognise a replaced evidence edition on an open single-supplier case.

A sealed dossier keeps its original evidence. Multi-supplier mandates and
reviewer returns have their own reconciliation and revocation workflows.
"""
from __future__ import annotations

from cepa import treaties


def pending(case):
    if (
        case.get("seal_hash")
        or case.get("correction")
        or case.get("history")
        or case.get("_negotiation")
        or case.get("negotiation")
        or case.get("state") == "PACK_GENERATED"
    ):
        return False
    initial = case.get("initial_verdict", {})
    original = case.get("original_shipment", {})
    if not original or not initial:
        return False
    version = treaties.rulebook_hash(original["destination_corridor"], original["product_hs_code"])
    return initial.get("rulebook_sha256") != version


def require_current(case):
    if pending(case):
        from cepa.case_store import InvalidStateTransitionError

        raise InvalidStateTransitionError("The rules changed. Recheck this shipment before continuing.")
