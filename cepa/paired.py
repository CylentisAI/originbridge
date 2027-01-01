"""Permission scope and file references for opted-in suppliers and test handsets.

An approval covers one request and at most one same-terms reminder OR
correction. Processing inbound evidence never authorises another recipient.
"""
from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
import hashlib
import json
import os
import re
import time

from cepa import channel_store as store
from cepa.channel_policy import valid_gate
from cepa.negotiation_link import (
    alert_allowed, bind_role, blocked, changed_identity, claim, claim_digest, consent, expire_links,
    match_code, observed_address, owner_for, receive_at,
    revoke_phone, sender, unlink,
)
from cepa.whatsapp_graph import Graph, Rejected, Sandbox, route_digest, text_message

# One transport entry point for both the approval worker and journal routes.
__all__ = [
    "PendingInput", "Sandbox", "active", "alert_allowed", "approved_route", "bind_role", "blocked",
    "changed_identity", "claim", "claim_digest", "consent", "current_request", "expire_links", "follow_up",
    "inspection", "local_inputs_enabled", "match_code", "negotiated_pdf", "observed_address", "operator_grant",
    "owner_for", "peer_payload", "queue_request", "receive_at", "remember_pdf", "revoke_phone", "route_digest",
    "sender", "unlink", "using_transport", "validate_dispatch",
]

_recording = ContextVar("ob_offline_recording", default=False)


@contextmanager
def using_transport(client):
    """An explicitly injected recorder can exercise the chain without a live operator.

    The offline flag alone never confers operator authority. The real Graph
    boundary checks the configured operator independently before a send.
    """
    recording = (client is not None and not isinstance(client, Graph)
                 and os.getenv("CEPA_OFFLINE_ONLY") == "1" and isinstance(getattr(client, "sent", None), list))
    token = _recording.set(recording)
    try:
        yield
    finally:
        _recording.reset(token)


def operator_grant(db, owner, *, spec=None, live=False):
    """An inbound customer may use self-service. Direct procurement is operator-only."""
    spec = spec or Sandbox.configured()
    row = sender(db, owner, spec=spec) if owner and spec else None
    if not row or not spec.exporter(row["address"]):
        return None
    recording = not live and _recording.get() and os.getenv("CEPA_OFFLINE_ONLY") == "1"
    if row["address"] not in spec.exporters and not recording:
        return None
    return hashlib.sha256(store.dump([spec.account, owner, row["epoch"], spec.subject(row["address"]),
                                      "operator" if row["address"] in spec.exporters else "recorder"]).encode()).hexdigest()


def local_inputs_enabled():
    """Only the offline two-phone instrument may route a custom test shipment between peers."""
    return bool(os.getenv("OB_HANDSETS_PRIVATE") and os.getenv("CEPA_OFFLINE_ONLY") == "1")


def _consent(db, sid):
    spec = Sandbox.configured()
    if spec and sid in spec.suppliers:
        phone = spec.suppliers[sid]
        row = sender(db, spec.owner(phone), spec=spec)
        info = json.loads(row["draft"]) if row and row["last_in"] > time.time() - store.TTL + 30 else {}
        if info.get("joined") == sid:
            return info.get("consent")
    return None


def approved_route(db, sid, *, owner=None):
    """One consent epoch per supplier. An opt-out or route change expires existing approval buttons."""
    token = _consent(db, sid)
    operator = operator_grant(db, owner)
    if not token or not operator:
        return None
    return hashlib.sha256(f"{route_digest(sid)}:{token}:{operator}".encode()).hexdigest()


class PendingInput(Rejected):
    """A local deferral before any network write, never a provider retry."""


def validate_dispatch(db, task, data, payload):
    """Reject stale or changed material before transport and again at live egress."""
    from cepa.case_store import get_case
    from cepa.negotiation import peer_payload as negotiated_message

    owner, key = task["owner"], task["case_id"]
    run = store.run(db, owner, key)
    if not key or not run or run["paused"] or task["kind"] != "paired_send":
        raise Rejected
    if data.get("purpose") == "negotiation":
        expected = negotiated_message(db, owner, key, task, data)
    else:
        if run["exercise"] != "paired":
            raise Rejected
        expected = peer_payload(db, owner, get_case(key, owner=owner), task, data)
    if payload != expected:
        raise Rejected
    # A stop, revised limit or material reply may have arrived since the
    # worker claimed this job. The messages POST has not been attempted.
    if db.execute("""SELECT 1 FROM ob_tasks WHERE kind='inbound' AND state IN ('ready','busy')
                     AND (owner=? OR json_extract(data,'$.route')=?) LIMIT 1""",
                  (owner, data.get("route"))).fetchone():
        raise PendingInput


def _terms(c):
    return hashlib.sha256(
        store.dump(
            [
                c["case_id"],
                c["selected_supplier_id"],
                c["target_line_id"],
                c["rfq"]["body_en"],
                c["rfq"]["body_ar"],
                c["ship_by"],
                c["deliver_by"],
            ]
        ).encode()
    ).hexdigest()


def queue_request(db, owner, c, gate):
    key, sid = c["case_id"], c["selected_supplier_id"]
    grant = operator_grant(db, owner)
    if not grant:
        raise PermissionError("Direct contact requires an approved operator.")
    store.enqueue(
        db,
        "paired_send",
        owner,
        key,
        f"pair:{key}:{gate['action']}",
        {
            "revision": c["revision"],
            "sid": sid,
            "route": route_digest(sid),
            "operator_grant": grant,
            "consent": _consent(db, sid),
            "terms": _terms(c),
            "purpose": "request",
        },
    )


def current_request(db, c, task, request):
    from cepa.supplier_control import permitted
    sid = c["selected_supplier_id"]
    return bool(
        sid
        and not c.get("recheck_rules")
        and sid == request.get("sid")
        and task["case_id"] == c["case_id"]
        and permitted(db,task["owner"],c["case_id"],request.get("revision",0))
        and request.get("operator_grant")
        and request["operator_grant"] == operator_grant(db, task["owner"])
        and request.get("route")
        and request["route"] == route_digest(sid)
        and request.get("terms") == _terms(c)
        and request.get("consent")
        and request["consent"] == _consent(db, sid)
        and not any(
            item["event_type"] in {"RECIPIENT_APPROVED", "DOCUMENTS_UPDATED", "CONSTRAINT_CHANGED", "RULES_RECHECKED"}
            for item in c["events"][request["revision"] :]
        )
    )


def active(db, owner, c):
    for task in db.execute(
        """SELECT * FROM ob_tasks WHERE owner=? AND case_id=? AND kind='paired_send'
                             AND state='done' AND result IN ('accepted','sent','delivered','read')
                             ORDER BY id DESC""",
        (owner, c["case_id"]),
    ):
        data = json.loads(task["data"])
        if data.get("purpose") == "request" and current_request(db, c, task, data):
            return task, data
    return None


def follow_up(db, owner, c):
    """One slot per approved request, even after a restart, repeated events or status check."""
    if c["state"] not in ("AWAITING_EVIDENCE", "WAITING_FOR_QUOTES") or c["can_attest"]:
        return False
    request = active(db, owner, c)
    if not request:
        return False
    task, data = request
    if c["state"] == "AWAITING_EVIDENCE" and c["latest_quote"].get("prompt_injection_flags"):
        return False
    tag = "follow:" + str(task["id"])
    if db.execute("SELECT 1 FROM ob_tasks WHERE tag=?", (tag,)).fetchone():
        return False
    purpose = "reminder" if c["state"] == "WAITING_FOR_QUOTES" else "correction"
    store.enqueue(
        db,
        "paired_send",
        owner,
        c["case_id"],
        tag,
        {
            "purpose": purpose,
            "parent": task["id"],
            "revision": c["revision"],
            "sid": data["sid"],
            "route": data["route"],
            "operator_grant": data["operator_grant"],
            "consent": data["consent"],
            "terms": data["terms"],
        },
    )
    return True


def peer_payload(db, owner, c, task, data):
    if not current_request(db, c, task, data) or c["revision"] != data["revision"]:
        raise Rejected
    named = c["channel"] == "whatsapp_directory"
    label = ("OriginBridge · RFQ · " if named else "OriginBridge · SIMULATED TEST · ") + c["case_id"] + "\n"
    if data["purpose"] == "request" and c["state"] == "WAITING_FOR_QUOTES":
        return text_message(
            label
            + c["rfq"]["body_en"]
            + "\n\n"
            + c["rfq"]["body_ar"]
            + ("\n\nReply to this request with terms or a searchable PDF. Send STOP to opt out." if named else
               "\n\nReply directly to this message with test terms or a sample PDF.")
        )
    original = active(db, owner, c)
    if not original or original[0]["id"] != data.get("parent"):
        raise Rejected
    correction = data["purpose"] == "correction" and c["state"] == "AWAITING_EVIDENCE" and not c["can_attest"]
    reminder = data["purpose"] == "reminder" and c["state"] == "WAITING_FOR_QUOTES"
    if not (correction or reminder):
        raise Rejected
    # No supplier text, costs or internal deadline calculations in an outbound correction.
    reason = "We’re still waiting for the requested offer."
    ar = "ما زلنا ننتظر العرض المطلوب."
    if correction:
        q = c["latest_quote"]
        until = q.get("origin_declaration_valid_until")
        if not q.get("issues") and until and until < c["ship_by"]:
            reason = f"The declaration expires {until}. Please replace it with one covering shipment on {c['ship_by']}."
            ar = f"ينتهي الإقرار في {until}. يرجى استبداله بإقرار سارٍ حتى تاريخ الشحن {c['ship_by']}."
        elif not q.get("issues") and q.get("origin_denied"):
            reason = "The signed origin declaration is missing. Please include it with the full offer."
            ar = "إقرار المنشأ الموقّع غير مرفق. يرجى إرساله مع العرض الكامل."
        else:
            reason = "Please correct the incomplete or inconsistent offer."
            ar = "يرجى تصحيح النقص أو التعارض في العرض."
    message = text_message(
        label + reason + " Same terms. Reply here with one total in AED, calendar days to "
        "delivery and the signed origin declaration covering shipment, with its expiry date. Test data only.\n\n"
        + ar
        + " بالشروط نفسها، يرجى الرد بالسعر الإجمالي بالدرهم ومدة التسليم بالأيام التقويمية وإقرار المنشأ"
        " الموقّع الساري حتى الشحن وتاريخ انتهائه. بيانات اختبار فقط."
    )
    if named:
        text = message["text"]["body"]
        message = text_message(text.replace("Test data only.", "Send STOP to opt out.").replace("بيانات اختبار فقط.", "أرسل STOP للإلغاء."))
    return {**message, "context": {"message_id": original[0]["external"]}}


def remember_pdf(db, c, media_id):
    """Keep only a verified media reference. No supplier bytes in the case, logs or pack."""
    q = c["latest_quote"]
    if (
        q.get("source") == "uploaded_pdf"
        and isinstance(media_id, str)
        and re.fullmatch(r"[0-9]{1,32}", media_id)
    ):
        db.execute(
            "INSERT INTO ob_peer_files VALUES(?,?,?,?,?)",
            (c["case_id"], q["index"], q["sha256"], route_digest(q["supplier_id"]), media_id),
        )


def negotiated_pdf(c):
    """A single named supplier's actual PDF, never a cover note or a combined digest."""
    q = c.get("latest_quote") or {}
    lines = (q.get("negotiated") or {}).get("lines") or []
    if (q.get("source") == "negotiated" and len(lines) == 1 and lines[0].get("source") == "pdf"
            and lines[0].get("declaration_document") and lines[0]["supplier_id"] == c["selected_supplier_id"]):
        return lines[0]["sha256"]
    return None


def inspection(db, owner, c, gate):
    """Only the owning exporter can request a copy of the exact item awaiting their check."""
    run = store.run(db, owner, c["case_id"])
    if (
        not run
        or not operator_grant(db, owner)
        or run["paused"]
        or gate.get("type") != "check"
        or json.loads(run["gate"]) != gate
        or not valid_gate(c, run["exercise"], gate)
        or not c["can_attest"]
    ):
        return None
    if proof := negotiated_pdf(c):
        from cepa import negotiation
        from cepa.case_store import _fetch
        private = _fetch(db, c["case_id"], owner)
        spec = private.get("_negotiation")
        if not spec or spec["terms"]["channel"] != "paired" or negotiated_pdf(private) != proof:
            return None
        try:
            negotiation.validate_selection(private, owner)
        except (KeyError, ValueError, PermissionError):
            return None
        return {"source": "negotiated", "digest": proof}
    if run["exercise"] != "paired":
        return None
    q = c["latest_quote"]
    row = db.execute(
        """SELECT media_id FROM ob_peer_files WHERE case_id=? AND quote_index=? AND digest=?
                        AND route=?""",
        (c["case_id"], q["index"], q["sha256"], route_digest(q["supplier_id"])),
    ).fetchone()
    return {"source": "provider", "digest": q["sha256"], "media_id": row["media_id"]} if row else None
