"""Signed Meta ingress, scoped exporter replies, consent-bound supplier messages and a durable outbox."""
from __future__ import annotations

import base64
from dataclasses import replace
import hashlib
import hmac
from http.client import HTTPException
import json
import logging
import os
import re
import sqlite3
import time

from cepa import channel_ai, channel_store as store, negotiation, ops_store, paired
from cepa.suppliers import is_sample, supplier_label, short_id
from cepa.agent_runtime import ingest_supplier_reply
from cepa.case_store import get_case, get_case_pack_artifacts, owner_digest, transaction
from cepa.channel import Conversation, receive
from cepa.channel_input import AUDIO, Incoming, opted_out, research_reply
from cepa.channel_policy import valid_gate
from cepa.negotiation_link import StaleMessage, check_message_time, pending_evidence
from cepa.negotiation_terms import prepare_supplier_reply
from cepa.whatsapp_graph import (
    Graph,
    Rejected,
    Sandbox,
    TemporaryRefusal,
    UnknownDelivery,
    parse_message,
    route_digest,
    status_template,
    support_contact,
    text_message,
    to_message,
)


LOG = logging.getLogger(__name__)


def verify_whatsapp_challenge(mode, verify_token, challenge):
    expected = os.getenv("WHATSAPP_VERIFY_TOKEN", "")
    if (
        expected
        and mode == "subscribe"
        and verify_token
        and challenge
        and hmac.compare_digest(verify_token.encode(), expected.encode())
    ):
        return challenge
    return None


def verify_meta_signature(raw_body: bytes, signature_header: str | None) -> bool:
    secret = os.getenv("WHATSAPP_APP_SECRET", "").strip()
    if (
        not secret
        or not signature_header
        or not signature_header.isascii()
        or not signature_header.startswith("sha256=")
    ):
        return False
    expected = "sha256=" + hmac.new(secret.encode(), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature_header.strip())


def _channel(phone):
    spec = Sandbox.configured()
    return spec.owner(phone) if spec else owner_digest("whatsapp:" + phone)


def _legacy_signed(msg):
    # Inbound-only deployments retain compatibility. No outbound or media access.
    phone, mid = msg.get("from"), msg.get("id")
    if (
        not isinstance(phone, str)
        or not re.fullmatch("[1-9][0-9]{5,14}", phone)
        or not isinstance(mid, str)
        or not 1 <= len(mid) <= 256
        or msg.get("type", "text") != "text"
    ):
        return None
    return receive(_channel(phone), parse_message(msg, None), mode="signed_local")


def _stop_signal(db, spec, phone, mid, *, human=False, spoken=False):
    """Retire pending supplier contact now. Re-evaluate affected cases on the worker."""
    role, standalone = spec.role(phone), spec.owner(phone)
    if not db.execute("SELECT 1 FROM ob_dialog WHERE owner=?", (standalone,)).fetchone():
        return
    key = hashlib.sha256((spec.subject(phone) + ":" + mid).encode()).hexdigest()
    limit = db.execute("SELECT COALESCE(MAX(id),0) FROM ob_tasks").fetchone()[0]
    data = {"signal": "stop", "role": role, "human": human, "last": limit, "business": spec.business}
    if role != "exporter":
        data["route"] = route_digest(role)
        db.execute("""UPDATE ob_tasks SET state='retired' WHERE kind='paired_send' AND state='ready'
                      AND json_extract(data,'$.route')=? AND json_extract(data,'$.sid')=?""",
                   (data["route"], role))
    if not store.recalled(db, standalone, mid):
        store.remember(db, standalone, mid, {"state": "stopped"})
    # A spoken opt-out already has an inbound task. Queue its ensuing
    # notification under another tag, keeping one idempotent receipt.
    store.enqueue(db, "inbound", standalone, None, ("stop:" if spoken else "in:") + key, data)


def _system_change(db, spec, msg):
    """System notifications carry no service-window, routing or approval authority."""
    system = msg.get("system")
    if (not isinstance(system, dict) or system.get("type") not in {"user_changed_number", "user_changed_user_id"}
            or msg.get("group_id")):
        return None
    prior = {"from": msg.get("from"), "from_user_id": system.get("previous_user_id") or msg.get("from_user_id")}
    phone = paired.observed_address(db, spec, prior, status=False)
    if not phone or not paired.changed_identity(db, spec, phone, event=msg["id"]):
        return None
    _stop_signal(db, spec, phone, msg["id"])
    return {"state": "HANDLED", "sent": False}


def _enqueue_inbound(db, spec, msg):
    """Authenticate the role before queuing. STOP revokes even ahead of busy workers."""
    mid = msg.get("id")
    if not isinstance(mid, str) or not 1 <= len(mid) <= 256 or len(store.dump(msg)) > 16_000:
        return None
    timestamp = int(msg.get("timestamp", 0))
    if msg.get("type") == "system":
        return _system_change(db, spec, msg) if -60 <= time.time() - timestamp < 7 * store.TTL else None
    direct = msg.get("type") == "text" and not any((msg.get("context") or {}).get(k)
                                                    for k in ("forwarded", "frequently_forwarded"))
    text = msg["text"]["body"].strip() if direct else ""
    if not -60 <= time.time() - timestamp < 7 * store.TTL:
        return None
    # Resolve without persisting a phone/BSUID association. A delayed event
    # must not bind an identity to a different journal or extend its window.
    phone = paired.observed_address(db, spec, msg, remember=False)
    if not phone:
        return None
    # Only the exporter can paste a research pre-check. The supplier's own
    # STOP is always processed, regardless of any surrounding text.
    stop = opted_out(text) and not (spec.exporter(phone) and research_reply(text))
    if not stop and time.time() - timestamp >= store.TTL:
        return None
    owner = paired.owner_for(db, spec, phone)
    key = hashlib.sha256((spec.subject(phone) + ":" + mid).encode()).hexdigest()
    queued = db.execute("SELECT state FROM ob_tasks WHERE tag=?", ("in:" + key,)).fetchone()
    if store.recalled(db, owner, mid) or queued:
        return {"state": "QUEUED" if queued and queued[0] in {"ready", "busy"} else "HANDLED", "sent": False}
    role = spec.role(phone)
    joining = "START" if role == "exporter" else (f"JOIN TEST {role[-1]}" if spec.mode == "sandbox" else f"JOIN {role}")
    join = text.upper() == joining
    human = text.casefold() in {"human", "human review", "speak to a person", "موظف", "مراجعة بشرية"}
    unlink = role == "exporter" and text.upper() in {"UNLINK", "إلغاء الربط", "الغاء الربط"}
    restriction = stop or unlink or (human and role != "exporter")
    if not restriction:
        check_message_time(db, spec, phone, msg, timestamp)
    if paired.observed_address(db, spec, msg) != phone or paired.owner_for(db, spec, phone) != owner:
        raise Rejected
    # Carry only the resolved role and its address across the worker boundary.
    msg = {k: v for k, v in msg.items() if k not in {"from", "from_user_id", "from_parent_user_id"}}
    msg["from" if phone.isdigit() else "from_user_id"] = phone
    if restriction:
        if stop or human:
            if not paired.consent(db, spec, phone, timestamp, stop=True):
                return None
        else:
            paired.revoke_phone(db, spec, phone, reason="phone")
        standalone = spec.owner(phone)
        store.open_dialog(db, standalone, mode="cloud", address=phone, received=min(timestamp,int(time.time())))
        paired.bind_role(db, spec, phone, timestamp)
        _stop_signal(db, spec, phone, mid, human=human)
        return {"state": "QUEUED", "sent": False}
    if join and not paired.consent(db, spec, phone, timestamp, stop=False):
        return None
    if paired.blocked(db, spec, phone):
        return None
    epoch = paired.receive_at(db, owner, spec, phone, timestamp)
    claim = paired.claim_digest(text) if spec.exporter(phone) else None
    if claim or re.match(r"^link\s+", text, re.I) or re.search(r"\bLINK\s+[A-Z2-7]{23}\b", store.dump(msg), re.I):
        # Forwarded codes and document captions cannot grant access either.
        # Do not retain an attempted code or echo it into conversation history.
        msg = {k: msg[k] for k in ("id", "from", "from_user_id", "timestamp") if k in msg}
        msg.update(type="text", text={"body": "LINK"})
    data = {"message": msg, "business": spec.business, "account": spec.account, "epoch": epoch}
    if role != "exporter":
        # Match pending requests before a provider recipient ID is assigned.
        data["route"] = route_digest(role)
    if claim:
        data["claim"] = claim
    if join:
        # The opt-in itself can have established the new consent boundary.
        data["join"] = True
    if human:
        data["human"] = True
    store.enqueue(db, "inbound", owner, None, "in:" + key, data)
    if role != "exporter" and msg.get("type") in {"audio", "document", "image"}:
        _signal_pending(db, spec, phone, msg, epoch)
    return {"state": "QUEUED", "sent": False}


_STATUS = {"held": -1, "provider_paused": -1, "accepted": 0, "sent": 1, "delivered": 2, "read": 3, "failed": 4}
_VISIBLE = {"accepted", "sent", "delivered", "read"}


def _progress(current, later):
    return bool(current in _STATUS and later in _STATUS and _STATUS[later] > _STATUS[current]
                and not (later == "failed" and current in {"delivered", "read"}))


def _callback_key(account, mid, subject):
    return hashlib.sha256(f"{account}:{subject}:{mid}".encode()).hexdigest()


def _remember_early(db, spec, mid, subject, state, code):
    """A webhook can beat the return of messages POST on another worker."""
    if not db.execute("SELECT 1 FROM ob_tasks WHERE state='busy' AND kind IN ('paired_send','outbound') LIMIT 1").fetchone():
        return
    key = _callback_key(spec.account, mid, subject)
    row = db.execute("SELECT receipt FROM ob_wa_callbacks WHERE digest=?", (key,)).fetchone()
    if row and not _progress(json.loads(row["receipt"])["state"], state):
        return
    if not row and db.execute("SELECT COUNT(*) FROM ob_wa_callbacks").fetchone()[0] >= 256:
        return
    db.execute("INSERT OR REPLACE INTO ob_wa_callbacks VALUES(?,?,?,unixepoch()+600)",
               (key, subject, store.dump({"state": state, "code": code})))


def _status(db, spec, status):
    """Monotonic receipts scoped to the recipient, exact provider account and request."""
    mid, state = status.get("id"), status.get("status")
    if not isinstance(state, str) or state not in {"sent", "delivered", "read", "failed"}:
        return
    address = paired.observed_address(db, spec, status, status=True)
    if not address or not isinstance(mid, str) or not 1 <= len(mid) <= 256:
        return
    errors = status.get("errors")
    error = errors[0] if isinstance(errors, list) and errors and isinstance(errors[0], dict) else {}
    candidate = error.get("code")
    code = candidate if isinstance(candidate, int) and not isinstance(candidate, bool) else None
    subject = spec.subject(address)
    task = db.execute(
        "SELECT * FROM ob_tasks WHERE external=? AND kind IN ('outbound','paired_send')", (mid,)
    ).fetchone()
    if not task:
        _remember_early(db, spec, mid, subject, state, code)
        return
    data = json.loads(task["data"])
    if (not _progress(task["result"], state) or data.get("business") != spec.business
            or (data.get("account") and data["account"] != spec.account)
            or (data.get("subject") != subject if data.get("subject") else data.get("destination") != spec.owner(address))):
        return
    if code is not None and state == "failed":
        data["provider_error"] = code
    db.execute("UPDATE ob_tasks SET result=?,data=? WHERE id=?", (state, store.dump(data), task["id"]))
    if task["kind"] == "paired_send":
        if data.get("purpose") == "negotiation":
            negotiation.delivery_receipt(db, task, data, state, error_code=code)
        # Meta may send read without a delivered callback. Notify once,
        # including when the intermediate delivery receipt arrives later.
        first_delivery = state in {"delivered", "read"} and task["result"] not in {"delivered", "read"}
        if not first_delivery and state != "failed":
            return
        conv = Conversation(db, task["owner"], focus=task["case_id"])
        if conv.ob and not conv.ob["paused"]:
            if first_delivery:
                conv.say(
                    f"WhatsApp reports delivery to {supplier_label(data['sid'])}.",
                    f"أبلغ واتساب عن التسليم إلى {supplier_label(data['sid'])}.",
                    tool="delivery_receipt",
                )
            else:
                conv.say(
                    "WhatsApp reported a failed delivery. I stopped before any retry.",
                    "فشل التسليم حسب واتساب. لم أعد الإرسال.",
                    tool="delivery_failed",
                )


def _items(obj, field):
    value = obj.get(field)
    return (item for item in value if isinstance(item, dict)) if isinstance(value, list) else ()


def handle_whatsapp_webhook_payload(payload):
    spec = Sandbox.configured()
    cloud = bool(
        os.getenv("ORIGINBRIDGE_WHATSAPP_MODE")
        or os.getenv("WHATSAPP_PHONE_NUMBER_ID")
        or os.getenv("WHATSAPP_ACCESS_TOKEN")
    )
    if not isinstance(payload, dict) or cloud and (not spec or payload.get("object") != "whatsapp_business_account"):
        return {"ok": True, "handled_count": 0, "results": []}
    results = []
    stale = 0
    for entry in _items(payload, "entry"):
        for change in _items(entry, "changes"):
            value = change.get("value")
            if not isinstance(value, dict):
                continue
            if cloud and (
                change.get("field") != "messages"
                or value.get("messaging_product") != "whatsapp"
                or not isinstance(value.get("metadata"), dict)
                or value["metadata"].get("phone_number_id") != spec.business
            ):
                continue
            if cloud:
                with transaction(write=True) as db:
                    for status in _items(value, "statuses"):
                        _status(db, spec, status)
            for msg in _items(value, "messages"):
                try:
                    if cloud:
                        with transaction(write=True) as db:
                            result = _enqueue_inbound(db, spec, msg)
                    else:
                        result = _legacy_signed(msg)
                except StaleMessage:
                    stale += 1
                    result = None
                except (TypeError, ValueError, KeyError, AttributeError, PermissionError, OverflowError, Rejected):
                    result = None
                if result:
                    results.append(result)
    response = {"ok": True, "handled_count": len(results), "results": results}
    if stale:
        # Acknowledge the webhook. Re-delivering the same signed event
        # cannot resolve this ambiguity. Do not contact a potential former owner.
        response["ignored_at_boundary"] = stale
        LOG.info("Ignored %d WhatsApp events at a consent or journal change. "
                 "The sender can send a new message after the next second.", stale)
    return response


def _open(db, owner, address, *, epoch=None, window=True):
    live = paired.sender(db, owner)
    if (not live or live["address"] != address or epoch and live["epoch"] != epoch
            or window and live["last_in"] <= time.time() - store.TTL + 30):
        raise Rejected
    return live


def _peer_request(db, spec, phone, event, epoch):
    """Neither a phone number nor a typed case reference can select a conversation."""
    owner = spec.owner(phone)
    dlg = _open(db, owner, phone, epoch=epoch)
    sid = spec.role(phone)
    if (not event.context or event.action or event.forwarded or json.loads(dlg["draft"]).get("joined") != sid):
        return None
    prior = db.execute("""SELECT * FROM ob_tasks WHERE kind='paired_send' AND external=? AND state='done'""",
                       (event.context,)).fetchone()
    if not prior or prior["result"] not in _VISIBLE:
        return None
    request = json.loads(prior["data"])
    if (request.get("destination") != owner or request["sid"] != sid or request["business"] != spec.business
            or request.get("account", spec.account) != spec.account
            or request.get("recipient_epoch", epoch) != epoch):
        return None
    if request["purpose"] == "negotiation":
        parse_scope = negotiation.peer_context(db, prior, request)
    else:
        parse_scope = None
        c = get_case(prior["case_id"], owner=prior["owner"])
        run = store.run(db, prior["owner"], prior["case_id"])
        if (not run or run["exercise"] != "paired" or run["paused"] or c["selected_supplier_id"] != sid
                or c["state"] not in {"WAITING_FOR_QUOTES", "AWAITING_EVIDENCE"}
                or not paired.current_request(db, c, prior, request)):
            return None
    return dict(prior), request, parse_scope


def _signal_pending(db, spec, phone, msg, epoch):
    """Refresh the owning journal only for a live, directly referenced request."""
    try:
        context = _peer_request(db, spec, phone, _unreadable(msg), epoch)
    except (KeyError, ValueError, PermissionError, Rejected):
        return
    if context and context[2]:
        prior, request, _ = context
        if pending_evidence(db, owner=prior["owner"], case_id=prior["case_id"],
                            mandate_id=request["mandate_id"], supplier_id=request["sid"]):
            ops_store.bump(db, prior["owner"])


def _peer_event(phone, spec, event, *, media_id=None, epoch=None):
    """Signed, consenting suppliers must reply to one exact issued request."""
    owner, sid = spec.owner(phone), spec.role(phone)
    joining = f"JOIN TEST {sid[-1]}" if spec.mode == "sandbox" else f"JOIN {sid}"
    with transaction(write=True) as db:
        if store.recalled(db, owner, event.mid):
            return
        dlg = _open(db, owner, phone, epoch=epoch)
        if event.user_command and event.body.upper() == joining:
            previous = json.loads(dlg["draft"])
            consent = previous.get("consent") if previous.get("joined") == sid else None
            store.set_focus(db, owner, None, {"joined": sid, "consent": consent or event.mid})
            store.record(
                db, owner, None, "agent",
                {
                    "en": f"Test handset {sid[-1]} joined for simulated quotes. Reply to a test request directly. Send STOP to leave.",
                    "ar": f"انضم هاتف الاختبار {sid[-1]} للمحاكاة. أرسل الرد على رسالة الطلب مباشرة. أرسل STOP للمغادرة.",
                } if spec.mode == "sandbox" else {
                    "en": f"Opted in for quotation requests as {sid}. Reply directly. Your terms are for the requesting exporter’s review only. Send STOP to leave.",
                    "ar": f"اشتركت لتلقي طلبات عروض الأسعار باسم {sid}. يرجى الرد مباشرة. الشروط لمراجعة المصدّر الطالب فقط. أرسل STOP للإلغاء.",
                }, deliver=True,
            )
            store.remember(db, owner, event.mid, {"state": "joined"})
            return
        context = _peer_request(db, spec, phone, event, epoch)
        if not context:
            store.remember(db, owner, event.mid, {"state": "ignored"})
            return
    # CPU-heavy OCR, speech and optional question classification never hold
    # the database lock. Match the request and consent again after processing.
    event = channel_ai.prepare(event, consult=False)
    parse_scope = context[2]
    prepared = None
    if parse_scope:
        event, prepared = prepare_supplier_reply(event, **parse_scope)
    with transaction(write=True) as db:
        if store.recalled(db, owner, event.mid):
            return
        latest = _peer_request(db, spec, phone, event, epoch)
        if not latest or latest[0]["id"] != context[0]["id"] or latest[2] != parse_scope:
            store.remember(db, owner, event.mid, {"state": "expired"})
            return
        prior, request, _ = latest
        key, exporter = prior["case_id"], prior["owner"]
        # Mark this input in the same write transaction as the evidence
        # update. Reassessment excludes just this file, never a later one.
        disposition = ("unreadable" if prepared else "ignored") if event.problem else "quote"
        store.remember(db, owner, event.mid, {"state": disposition})
        if prepared:
            room = ops_store.workspace(db, exporter) if event.file or event.problem or event.voice else None
            negotiation.receive_offer(owner=exporter, case_id=key, supplier_id=sid,
                                      mandate_id=request["mandate_id"], channel="paired",
                                      event=event, prepared=prepared)
            # Identical replacement bytes may clear a hold without adding
            # a new quotation or changing the case revision.
            current = ops_store.workspace(db, exporter) if room else None
            if current and room["revision"] == current["revision"]:
                ops_store.bump(db, exporter)
        elif not event.problem:
            conv = Conversation(db, exporter, focus=key)
            updated = ingest_supplier_reply(key, owner=exporter, revision=conv.c["revision"],
                                            supplier_id=sid, **event.offer_inputs())
            paired.remember_pdf(db, updated, media_id)
            conv.drive(updated)


def _reply_context(owner, event):
    """A literal reply to a specific WhatsApp decision can omit the printed code."""
    if not event.context or not event.user_command:
        return event
    with transaction() as db:
        prior = db.execute(
            "SELECT * FROM ob_tasks WHERE owner=? AND external=? AND kind='outbound'", (owner, event.context)
        ).fetchone()
        if (prior and prior["result"] in _VISIBLE and json.loads(prior["data"]).get("part") == "message"):
            data = json.loads(prior["data"])
            row = db.execute(
                "SELECT body FROM ob_turns WHERE seq=? AND owner=?", (data["seq"], owner)
            ).fetchone()
            gate = row and json.loads(row["body"]).get("gate")
            if gate:
                cmds = {
                    "request": ("APPROVE", "اعتماد"),
                    "pivot": ("APPROVE PIVOT", "اعتماد بديل"),
                    "seal": ("APPROVE PACK", "اعتماد الملف"),
                    "mandate": ("APPROVE MANDATE", "اعتماد التفويض"),
                    "choice": ("APPROVE REVIEW", "اعتماد الاختيار"),
                }
                if event.body.upper() in cmds.get(gate["type"], ()):
                    return replace(event, text=gate["command"])
                if event.action == gate["action"]:
                    return event
    if event.action:
        return replace(event, action="expired")
    return event


def _retry_delay(task, refusal):
    """At most two further attempts after a known refusal or failed read."""
    delay = max(4 ** (2 + min(task["tries"], 2)), refusal.seconds)
    return delay if task["tries"] < 2 and delay <= 3600 else None


def _unreadable(msg):
    """Retain routing only for media. Never treat its caption as a correction."""
    context = msg.get("context")
    if msg.get("type") not in {"document", "image", "audio"} or not isinstance(context, dict):
        context = {}
    ref = context.get("id")
    voice = msg.get("type") == "audio"
    return Incoming(msg["id"], context=ref if isinstance(ref, str) and len(ref) <= 256 else "",
                    forwarded=bool(context.get("forwarded") or context.get("frequently_forwarded")),
                    voice=voice, problem="speech" if voice else "attachment")


def _inbound(task, spec, client):
    data = json.loads(task["data"])
    if data.get("signal") == "stop":
        if data.get("role") != "exporter":
            with transaction(write=True) as db:
                negotiation.stop_counterparty(db, sid=data["role"], route=data["route"],
                                              last_task_id=data["last"], human=data["human"])
        return
    msg = data["message"]
    phone, owner = spec.address(msg), task["owner"]
    if (not phone or data.get("account") != spec.account or time.time() - int(msg["timestamp"]) >= store.TTL):
        raise Rejected
    with transaction(write=True) as db:
        _open(db, owner, phone, epoch=data["epoch"])
        if store.recalled(db, owner, msg["id"]):
            return
        if not data.get("join"):
            # Revalidate delayed retries and pending work from an older schema.
            check_message_time(db, spec, phone, msg, int(msg["timestamp"]))
        # A wrong, forwarded or stale document reference cannot delay a
        # valid supplier response behind retries. Unscoped audio must still
        # be heard for a spoken opt-out.
        if not spec.exporter(phone) and msg.get("type") in {"document", "image"}:
            if not _peer_request(db, spec, phone, _unreadable(msg), data["epoch"]):
                store.remember(db, owner, msg["id"], {"state": "ignored"})
                return
        if data.get("claim") and spec.exporter(phone):
            code, days, alerts = data["claim"]
            ok = paired.claim(db, spec, phone, challenge=code, days=days, alerts=alerts,
                              timestamp=int(msg["timestamp"]))
            check = ("the phone ending", "أرقام الهاتف") if phone.isdigit() or not ok else (
                "this comparison code " + paired.match_code(ok), "رمز المطابقة " + paired.match_code(ok))
            store.record(db, owner, None, "agent", {
                "en": (f"Open your own browser journal and confirm {check[0]} to activate access. "
                       "If you did not request this, send UNLINK now." if ok else
                       "No connection made. Use a fresh request from your own private journal."),
                "ar": (f"افتح سجلك الخاص في المتصفح وأكد {check[1]} لتفعيل الوصول. "
                       "إن لم تطلب ذلك فأرسل UNLINK الآن." if ok else "لم يتم الربط. استخدم طلباً جديداً من سجلك الخاص."),
            }, deliver=True)
            store.remember(db, owner, msg["id"], {"state": "link_pending" if ok else "not_linked"})
            return
        if data.get("human") and spec.exporter(phone):
            if re.search("[ء-ي]", msg.get("text", {}).get("body", "")):
                db.execute("UPDATE ob_dialog SET lang='ar' WHERE owner=?", (owner,))
            conv = Conversation(db, owner)
            if conv.ob and not conv.ob["paused"]:
                conv._pause(True)
            # Resolve the published support address only at dispatch. Never
            # embed configuration values in case history or model prompts.
            conv.say("For human assistance, contact your export operations administrator.",
                     "للمساعدة من موظف، يرجى التواصل مع مسؤول عمليات التصدير.",
                     tool="paused", support_request=True)
            store.remember(db, owner, msg["id"], {"state": "handoff"})
            return
    try:
        event = parse_message(msg, client)
    except (TemporaryRefusal, HTTPException, OSError) as exc:
        # Media GETs cannot send anything. On a final read failure, the new
        # supplier response still calls the earlier quotation into question.
        refusal = exc if isinstance(exc, TemporaryRefusal) else TemporaryRefusal()
        if _retry_delay(task, refusal) is not None:
            raise refusal from None
        event = _unreadable(msg)
    except (KeyError, ValueError, TypeError, AttributeError, Rejected):
        event = _unreadable(msg)
    if event.file and event.suffix in AUDIO:
        event = channel_ai.prepare(event, consult=False)
        if (event.voice and not event.forwarded and opted_out(event.body)
                and not (spec.exporter(phone) and research_reply(event.text))):
            with transaction(write=True) as db:
                _open(db, owner, phone, epoch=data["epoch"])
                if paired.consent(db, spec, phone, int(msg["timestamp"]), stop=True):
                    _stop_signal(db, spec, phone, msg["id"], spoken=True)
            return
    if spec.exporter(phone):
        event = _reply_context(owner, event)
        receive(owner, event, mode="cloud", address=phone, received=int(msg["timestamp"]),
                transport_epoch=data["epoch"])
    else:
        _peer_event(
            phone, spec, event, epoch=data["epoch"],
            media_id=(msg.get("document") or {}).get("id") if event.file else None
        )


def _reply_payload(db, spec, owner, dialog, content, data):
    """Make human escalation discoverable without altering supplier terms or templates."""
    language = dialog["lang"]
    payload = to_message(content, language)
    contact = support_contact()
    if not contact:
        return payload
    if content.get("support_request"):
        payload["text"]["body"] += "\n" + contact
        return payload
    if spec.mode != "exporter" or db.execute(
        """SELECT 1 FROM ob_tasks WHERE owner=? AND kind='outbound' AND state='done'
           AND result IN ('accepted','sent','delivered','read') AND created>?
           AND json_extract(data,'$.recipient_epoch')=? AND json_extract(data,'$.support_hint')=1 LIMIT 1""",
        (owner, time.time()-store.TTL, dialog["epoch"]),
    ).fetchone():
        return payload
    # The exporter receives the endpoint on request. A supplier's HUMAN
    # instruction instead suspends pursuit and asks the requesting exporter
    # for review. Only the opt-in acknowledgement enters this supplier branch.
    if spec.exporter(dialog["address"]):
        hint = ("أرسل HUMAN للتواصل مع موظف أو STOP لإيقاف الرسائل." if language == "ar"
                else "Send HUMAN for help from a person or STOP to opt out.")
    else:
        hint = ("أرسل HUMAN لطلب مراجعة المصدّر." if language == "ar"
                else "Send HUMAN to request an exporter review.")
    if payload["type"] == "interactive":
        body, field, limit = payload["interactive"]["body"], "text", 1024
    else:
        body, field, limit = payload["text"], "body", 4096
    # Keep working buttons and all business text. Defer the hint if full.
    if len(body[field]) + 2 + len(hint) <= limit:
        body[field] += "\n\n" + hint
        data["support_hint"] = True
    return payload


def _outbound(task, spec, client):
    data = json.loads(task["data"])
    owner, key = task["owner"], task["case_id"]
    pdf, content, inspect, copy_file = None, {}, None, None
    template = False
    with transaction(write=True) as db:
        dialog = paired.sender(db, owner, spec=spec)
        if not dialog:
            raise Rejected
        address, lang = dialog["address"], dialog["lang"]
        destination, recipient_epoch = owner, dialog["epoch"]
        from cepa.product_permissions import task_allowed
        if not task_allowed(db, owner, task):
            raise Rejected
        in_window = dialog["last_in"] > time.time() - store.TTL + 30
        if task["kind"] != "paired_send" and not in_window:
            if data.get("part") != "message" or not spec.exporter(address):
                raise Rejected
            turn = db.execute("SELECT body FROM ob_turns WHERE owner=? AND seq=? AND case_id IS ?",
                              (owner, data["seq"], key)).fetchone()
            content = json.loads(turn["body"]) if turn else {}
            if (content.get("tool") not in {"product_alert", "outcome_alert"}
                    or not paired.alert_allowed(db, spec, owner, lang, task_id=task["id"], reserve=True)):
                raise Rejected
            payload = status_template(lang)
            template = True
            data["template"] = payload["template"]["name"]
        elif task["kind"] == "paired_send":
            c = get_case(key, owner=owner)
            run = store.run(db, owner, key)
            sid = data["sid"]
            negotiating = data["purpose"] == "negotiation"
            if (
                not run
                or not negotiating and run["exercise"] != "paired"
                or run["paused"]
                or not spec.exporter(address)
                or not data.get("operator_grant") or data["operator_grant"] != paired.operator_grant(db, owner, spec=spec)
                or data["route"] != route_digest(sid)
                or not negotiating and not (
                    (c["channel"] == "whatsapp_sample" and spec.mode == "sandbox")
                    or (spec.mode == "exporter" and c["channel"] == "whatsapp_directory"
                        and c["original_shipment"]["sourcing_mode"] == "directory")
                    or (c["channel"] == "whatsapp_lab" and paired.local_inputs_enabled())
                )
                or not negotiating and c["selected_supplier_id"] != sid
                or sid not in c["approved_recipients"]
                or sid not in spec.suppliers
            ):
                raise Rejected
            address = spec.suppliers[sid]
            destination = spec.owner(address)
            peer = _open(db, destination, address)
            recipient_epoch = peer["epoch"]
            if json.loads(peer["draft"]).get("joined") != sid:
                raise Rejected
            if negotiating:
                payload = negotiation.peer_payload(db, owner, key, task, data)
            else:
                payload = paired.peer_payload(db, owner, c, task, data)
        elif data["part"] == "reviewer" and spec.exporter(address):
            pack = get_case_pack_artifacts(key, owner=owner)
            scope = data["scope"]
            if scope not in {"chamber", "origin"} or data["seal"] != pack["seal_hash"]:
                raise Rejected
            copy_file = pack["reviewer_files"][scope + ".json"].encode("utf-8")
            expected = pack["reviewer_file_hashes"][scope + ".json"]
            if hashlib.sha256(copy_file).hexdigest() != expected:
                raise Rejected
            version = pack["version"]
        elif data["part"] == "inspection" and spec.exporter(address):
            c = get_case(key, owner=owner)
            inspect = paired.inspection(db, owner, c, data["gate"])
            if (not inspect or not data.get("operator_grant")
                    or data["operator_grant"] != paired.operator_grant(db, owner, spec=spec)):
                raise Rejected
            digest, label = inspect["digest"], short_id(c["selected_supplier_id"])
            if inspect["source"] == "negotiated":
                from cepa.negotiation_store import source_bytes
                kind, blob = source_bytes(db, owner, key, digest)
                if kind != "pdf":
                    raise Rejected
        else:
            turn = db.execute(
                "SELECT body FROM ob_turns WHERE owner=? AND seq=? AND case_id IS ?",
                (owner, data["seq"], key),
            ).fetchone()
            if not turn:
                raise Rejected
            content = json.loads(turn["body"])
            if not spec.exporter(address):
                if (
                    address not in spec.suppliers.values()
                    or key
                    or not json.loads(dialog["draft"]).get("joined")
                ):
                    raise Rejected
            if content.get("gate") or data["part"] in {"rfq", "forward", "pack"} or content.get("pack"):
                run = store.run(db, owner, key)
                c = get_case(key, owner=owner)
                if not run or run["paused"] or c["revision"] != content["revision"]:
                    raise Rejected
                if content.get("gate") and (
                    not valid_gate(c, run["exercise"], content["gate"])
                    or json.loads(run["gate"]) != content["gate"]
                ):
                    raise Rejected
            if data["part"] == "pack":
                if not c["has_pack"] or c["seal_hash"] != content["pack"]:
                    raise Rejected
                pdf = base64.b64decode(get_case_pack_artifacts(key, owner=owner)["pdf_b64"])
            elif data["part"] in {"rfq", "forward"}:
                payload = text_message(
                    ("مسودة · " if lang == "ar" else "Draft · ") + content[data["part"]][lang]
                )
            else:
                payload = _reply_payload(db, spec, owner, dialog, content, data)
    if copy_file:
        media_id = client.upload_reviewer(copy_file)
        caption = (
            "ملف موقّع. افتح الملف في قارئ المراجعة الخاص بأوريجن بريدج."
            if lang == "ar"
            else "Signed reviewer file. Open this .txt in the OriginBridge reviewer."
        )
        name = f"OriginBridge-{key[-8:]}-v{version}-{scope}.txt"
        payload = {"type": "document", "document": {"id": media_id, "filename": name, "caption": caption}}
    if inspect:
        # Confirm the same bytes again on explicit request. The supplier file is unverified.
        if inspect["source"] == "provider":
            meta, blob = client.retrieve(inspect["media_id"])
            if str(meta["id"]) != inspect["media_id"] or meta["mime_type"] != "application/pdf":
                raise Rejected
        if not blob or hashlib.sha256(blob).hexdigest() != digest:
            raise Rejected
        media_id = client.upload(blob)
        payload = {
            "type": "document",
            "document": {
                "id": media_id,
                "filename": f"Supplier-quote-{label}.pdf" if spec.mode == "exporter" else f"Test-quote-{label}.pdf",
                "caption": (
                    ("ملف مورد غير متحقق منه" if lang == "ar" else "Unverified supplier file") if spec.mode == "exporter" else
                    ("ملف مورد تجريبي غير متحقق منه" if lang == "ar" else "Unverified test supplier file")
                ),
            },
        }
    if pdf:
        media_id = client.upload(pdf)
        payload = {
            "type": "document",
            "document": {
                "id": media_id,
                "filename": f"OriginBridge-{key[-8:]}.pdf",
                "caption": "نسخة مراجعة" if lang == "ar" else "Review copy only",
            },
        }
    with transaction() as db:
        if Sandbox.configured() != spec:
            raise Rejected
        _open(db, destination, address, epoch=recipient_epoch, window=not template)
        _open(db, owner, dialog["address"], epoch=dialog["epoch"], window=False)
        active_task = db.execute("SELECT * FROM ob_tasks WHERE id=? AND state='busy'", (task["id"],)).fetchone()
        if not active_task or not task_allowed(db, owner, active_task):
            raise Rejected
        if template and not paired.alert_allowed(db, spec, owner, lang, task_id=task["id"]):
            raise Rejected
        if key:
            run = store.run(db, owner, key)
            if (not run and content.get("tool") not in {"product_alert", "outcome_alert"}) or (
                run and run["paused"]
                and (task["kind"] == "paired_send" or content.get("tool") not in {"pause", "paused"})
            ):
                raise Rejected
            if task["kind"] == "paired_send":
                paired.validate_dispatch(db, task, data, payload)
            if content.get("gate"):
                active = get_case(key, owner=owner)
                if (not valid_gate(active, run["exercise"], content["gate"])
                        or json.loads(run["gate"]) != content["gate"]):
                    raise Rejected
            if inspect and inspect != paired.inspection(db, owner, get_case(key, owner=owner), data["gate"]):
                raise Rejected
            if copy_file and get_case(key, owner=owner).get("seal_hash") != data["seal"]:
                raise Rejected
            if pdf and get_case(key, owner=owner).get("seal_hash") != content["pack"]:
                raise Rejected
    options = ({"expected_owner": destination, "expected_epoch": recipient_epoch, "task_id": task["id"]}
               if isinstance(client, Graph) else {})
    try:
        mid = client.send(address, payload, **options)
    except (HTTPException, OSError):
        raise UnknownDelivery from None
    if not isinstance(mid, str) or not 1 <= len(mid) <= 256:
        raise UnknownDelivery
    return mid, {**data, "destination": destination, "business": spec.business, "account": spec.account,
                 "subject": spec.subject(address), "recipient_epoch": recipient_epoch}


def process_delivery(task, *, client=None):
    """Perform I/O outside of write transactions. An ambiguous send is never repeated."""
    status, result, external = "done", "handled", None
    data = {} if task["kind"] == "inbound" else json.loads(task["data"])
    try:
        spec = Sandbox.configured()
        if not spec:
            raise Rejected
        # Suppression and pause requests require no network. They still
        # take effect even if a missing support route disables live replies.
        incoming = json.loads(task["data"]) if task["kind"] == "inbound" else {}
        control = incoming.get("signal") == "stop" or incoming.get("human")
        transport = client if client is not None or control else Graph()
        with paired.using_transport(transport):
            if task["kind"] == "inbound":
                _inbound(task, spec, transport)
            else:
                external, data = _outbound(task, spec, transport)
                result = getattr(external, "status", "accepted")
    except paired.PendingInput:
        # Claimed just before a new inbound message. No POST took place.
        # Give the worker back its slot and evaluate the fresh decision first.
        with transaction(write=True) as db:
            db.execute("""UPDATE ob_tasks SET state='ready',tries=max(tries-1,0),due=?
                          WHERE id=? AND kind='paired_send' AND state='busy'""", (time.time(), task["id"]))
        return
    except TemporaryRefusal as exc:
        # A definitive throttling rejection or a failed media read is
        # retryable. A timeout during a messages POST is always ambiguous.
        delay = _retry_delay(task, exc)
        if delay is not None:
            with transaction(write=True) as db:
                db.execute("""UPDATE ob_tasks SET state='ready',result='retry_wait',due=?
                              WHERE id=? AND state='busy'""", (time.time()+delay, task["id"]))
            return
        status, result = "stopped", "failed"
        if exc.code and data:
            data["provider_error"] = exc.code
    except UnknownDelivery:
        status, result = "uncertain", "uncertain"
    except (Rejected, KeyError, TypeError, ValueError, AttributeError, HTTPException, OSError, PermissionError):
        status, result = "stopped", "failed"
    with transaction(write=True) as db:
        if external:
            callback_key = _callback_key(spec.account, external, data["subject"])
            row = db.execute("""SELECT receipt FROM ob_wa_callbacks WHERE digest=? AND participant=?
                                AND expires>unixepoch()""", (callback_key, data["subject"])).fetchone()
            if row:
                receipt = json.loads(row["receipt"])
                if _progress(result, receipt["state"]):
                    result = receipt["state"]
                    if receipt.get("code"):
                        data["provider_error"] = receipt["code"]
                db.execute("DELETE FROM ob_wa_callbacks WHERE digest=?", (callback_key,))
        try:
            update = db.execute(
                """UPDATE ob_tasks SET state=?,result=?,external=?,data=?
                        WHERE id=? AND state='busy'""",
                (status, result, external, store.dump(data), task["id"]),
            )
        except sqlite3.IntegrityError:
            db.execute("UPDATE ob_tasks SET state='uncertain',result='uncertain' WHERE id=?", (task["id"],))
            return
        if update.rowcount and data.get("part") in {"inspection", "reviewer"} and result not in _VISIBLE:
            conv = Conversation(db, task["owner"], focus=task["case_id"])
            if conv.ob and not conv.ob["paused"]:
                conv.say(
                    "I couldn’t confirm that file transfer. Verify the original separately. No automatic retry.",
                    "تعذر تأكيد نقل الملف. راجع الأصل بشكل مستقل. لم أعد المحاولة.",
                    tool="file_failed",
                )
        if update.rowcount and task["kind"] == "paired_send":
            if data.get("purpose") == "negotiation":
                negotiation.delivery_receipt(db, task, data, result, error_code=data.get("provider_error"))
            conv = Conversation(db, task["owner"], focus=task["case_id"])
            if not conv.ob or conv.ob["paused"]:
                return
            if result in {"held", "provider_paused"}:
                conv.say(
                    f"WhatsApp held the request to {supplier_label(data['sid'])}. Delivery is unconfirmed. I will not repeat it.",
                    f"علّق واتساب الطلب إلى {supplier_label(data['sid'])}. التسليم غير مؤكد. لن أكرر الإرسال.",
                    tool="delivery_held",
                )
            elif result in {"delivered", "read"}:
                conv.say(
                    f"WhatsApp reports delivery to {supplier_label(data['sid'])}.",
                    f"أبلغ واتساب عن التسليم إلى {supplier_label(data['sid'])}.",
                    tool="delivery_receipt",
                )
            elif result in {"accepted", "sent"} and data.get("purpose") in {"reminder", "correction"}:
                conv.say(
                    "WhatsApp accepted the single follow-up. Delivery is unconfirmed.",
                    "قَبِل واتساب المتابعة الوحيدة. لم يتأكد التسليم بعد.",
                    tool="accepted",
                )
            elif result in {"accepted", "sent"}:
                conv.say(
                    "WhatsApp accepted the request. Delivery is unconfirmed." if not is_sample(data["sid"]) else
                    "WhatsApp accepted the test request. Delivery is unconfirmed.",
                    "قَبِل واتساب الطلب. لم يتأكد التسليم بعد.",
                    tool="accepted",
                )
            elif result == "uncertain":
                conv.say(
                    "I can’t confirm whether the request left. I stopped before retrying." if not is_sample(data["sid"]) else
                    "I can’t confirm whether the test request left. I stopped before retrying.",
                    "لم أتمكن من تأكيد الإرسال. أوقفت إعادة المحاولة.",
                    tool="delivery_uncertain",
                )
            else:
                conv.say(
                    "I couldn’t send the request. Check recipient consent and the service window. No automatic retry." if not is_sample(data["sid"]) else
                    "I couldn’t send the test request. Check handset opt-in and the service window. No automatic retry.",
                    "تعذر إرسال الطلب. راجع موافقة الهاتف والمهلة. لا إعادة إرسال آلية.",
                    tool="delivery_failed",
                )
