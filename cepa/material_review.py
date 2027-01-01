"""Approval contract for a private record on a bill that needs no substitution.

The approval is specific to the documents, bill, date, version and rule reading.
It does not create a supplier quote, authenticate an issuer or grant outreach.
"""
from __future__ import annotations

import re

from cepa.case_store import PermissionGateError
from cepa.ops_store import digest
from cepa.schedules import as_of_today, calendar_day

BASIS = "current_materials"


def existing_bill(c):
    return bool(c.get("shipment") and c["shipment"] == c.get("original_shipment") and not any(
        c.get(k) for k in ("rfq", "quotes", "latest_quote", "target_line_id", "selected_supplier",
                           "selected_supplier_id", "active_plan", "attempted_supplier_ids",
                           "approved_recipients", "_negotiation", "negotiation", "seal_hash")))


def request(c):
    verdict, evidence = c["verdict"], c["doc_audit"]
    reason = ""
    if not existing_bill(c) or verdict["status"] != "QUALIFIES":
        reason = "Review the shipment and any supplier changes separately."
    elif not evidence["release_ready"]:
        reason = "Complete the document checks before signing."
    elif (c.get("correction") or {}).get("pending"):
        reason = "Answer each returned evidence request before signing."
    elif calendar_day(c["ship_by"]) < as_of_today():
        reason = "The planned dispatch date has passed. Check the dates and evidence."
    snapshot = {key: c.get(key) for key in ("case_id", "version", "shipment", "verdict", "doc_audit",
                                           "ship_by", "deliver_by", "correction")}
    return {"bom_sha256": verdict["bom_sha256"], "evidence_sha256": digest(snapshot),
            "ready": not reason, "reason": reason}


def text_field(value, limit):
    if (not isinstance(value, str) or not 2 <= len(value.strip()) <= limit
            or re.search(r"[\x00-\x1f\x7f-\x9f\u2028-\u202e\u2066-\u2069]", value)):
        raise ValueError("Provide a short, single-line evidence reference and reviewer name.")
    return value.strip()


def attest(c, *, bom_sha256, evidence_sha256, reference, page, checked):
    if c.get("review_basis") != BASIS or checked is not True:
        raise PermissionGateError("Inspect the originals and confirm this exact bill before signing.")
    expected = request(c)
    if (expected != c.get("materials_request") or bom_sha256 != expected["bom_sha256"]
            or evidence_sha256 != expected["evidence_sha256"]):
        raise PermissionGateError("The reviewed materials or evidence changed. Reopen this version.")
    if not expected["ready"]:
        raise PermissionGateError(expected["reason"])
    locator = text_field(reference, 120)
    if type(page) is not int or not 1 <= page <= 9999:
        raise ValueError("Identify the evidence page between 1 and 9999.")
    answer = (c.get("correction") or {}).get("answers", {}).get("materials")
    if answer and (answer["reference"], answer["page"]) != (locator, page):
        raise PermissionGateError("Use the same reference and page as your materials correction.")
    return dict(mode="USER_ATTESTED", reference=locator, page=page, bom_sha256=bom_sha256,
                evidence_sha256=evidence_sha256, version=c["version"], checked_on=as_of_today().isoformat(),
                scope="Exporter inspected the existing bill, production and supporting originals. "
                      "No substitute, supplier acceptance, purchase authorisation or independent authentication.")
