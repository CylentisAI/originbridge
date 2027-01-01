"""Isolated supplier phones and owner-only evidence downloads.

The exporter cookie is scoped to /api/cases. These guest endpoints deliberately
live elsewhere. A grant identifies an exact role, case, supplier and request.
"""
from __future__ import annotations

from datetime import date
import hashlib
import json
import re
from typing import Literal

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse, Response
from pydantic import BaseModel, ConfigDict, Field

from cepa import business_clock, channel_ai, channel_store, negotiation, negotiation_store as ledger
from cepa.case_store import InvalidStateTransitionError, _fetch, transaction
from cepa.channel_input import PHOTOS, Incoming, opted_out
from cepa.negotiation_policy import elapsed, public_line, target_day
from cepa.negotiation_terms import prepare_supplier_reply
from cepa.ops_access import can_demo, can_retain
from cepa.ops_store import digest
from cepa.quotes import MAX_QUOTE, make_sample_supplier_quote_pdf
from cepa.schedules import as_of_today
from cepa.suppliers import is_sample
from cepa.whatsapp_graph import MAX_FILE

router = APIRouter()


class LinkDecision(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    action: Literal["begin", "confirm", "unlink"]
    confirm: bool
    days: Literal[1, 7, 30] = 1
    alerts: bool = False
    link_id: str | None = Field(default=None, pattern=r"^[0-9a-f]{32}$")
    claim_id: str | None = Field(default=None, pattern=r"^[0-9a-f]{32}$")


def _journal(request):
    if not can_retain(request) or request.state.owner != request.state.web_owner:
        raise PermissionError("Private journal required. Exercise rooms cannot connect a phone.")
    return request.state.owner


@router.get("/api/cases/ops/whatsapp-link")
def phone_status(request: Request):
    from cepa import negotiation_link as link
    with transaction() as db:
        return link.status(db, _journal(request))


@router.post("/api/cases/ops/whatsapp-link")
def decide_link(req: LinkDecision, request: Request):
    """Browser consent only. Claiming a code requires an independent signed phone event."""
    from cepa import negotiation_link as link
    if not req.confirm:
        raise PermissionError("Explicit approval is required.")
    with transaction(write=True) as db:
        owner = _journal(request)
        if req.action == "begin":
            return link.begin(db, owner, days=req.days, alerts=req.alerts)
        if req.action == "confirm":
            return link.confirm(db, owner, link_id=req.link_id, claim_id=req.claim_id)
        current = link.status(db, owner)
        if not req.link_id or req.link_id != current.get("id"):
            raise PermissionError("Review the current link before revoking it.")
        link.unlink(db, owner, reason="browser")
        return link.status(db, owner)


_START = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="referrer" content="no-referrer"><title>Supplier handset · OriginBridge</title>
<link rel="stylesheet" href="/static/ops/shell.css">
<link rel="stylesheet" href="/static/ops/negotiate.css">
<script type="module" src="/static/ops/negotiate.js"></script></head>
<body class="neg-handset"><main id="supplier-handset" aria-busy="true">
<p>Opening private supplier handset…</p></main></body></html>"""


class ReplyEvent(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    event_id: str = Field(min_length=12, max_length=96, pattern=r"^[a-zA-Z0-9_-]+$")


class ReviewIssue(ReplyEvent):
    reason: Literal["over_limit", "unreadable"]


class Message(ReplyEvent):
    text: str = Field(min_length=1, max_length=5000)
    transcript: bool = False


class Quote(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)
    amount: float = Field(gt=0, lt=10**11)
    days: int = Field(ge=1, le=365)
    quantity: int = Field(ge=1, le=100_000_000)
    signed: bool
    expiry: str | None = Field(default=None, pattern=r"^\d{4}-\d\d-\d\d$")
    amended: bool = False
    note: str = Field(default="", max_length=240)


def _token(request):
    if not can_demo(request):
        raise HTTPException(404, "Offline preview only.")
    parts = request.headers.get("authorization", "").split(" ", 1)
    if len(parts) != 2 or parts[0] != "Bearer" or not re.fullmatch(r"[A-Za-z0-9_-]{43}", parts[1]):
        raise HTTPException(403, "A current supplier link is required.")
    return parts[1]


def _access(db, grant):
    c = _fetch(db, grant["case_id"], grant["owner"])
    sid, scope = grant["supplier"], grant["scope_id"]
    if c["original_shipment"].get("sourcing_mode") != "exercise" or not is_sample(sid):
        raise PermissionError("This exercise is unavailable.")
    run = channel_store.run(db, grant["owner"], grant["case_id"])
    paused = bool(run and run["paused"])
    if grant["purpose"] == "review":
        prompt = json.loads(grant["prompt"])
        if prompt.get("workflow")=="renewal" and scope.startswith("RN-"):
            from cepa import product_renewal
            return c, None, paused or product_renewal.paused(db,grant,as_of_today())
        if c["version"] != prompt.get("version") or sid not in c["approved_recipients"]:
            raise PermissionError("This request has been retired.")
        return c, None, paused
    spec = c.get("_negotiation")
    if not spec or spec["id"] != scope or spec["terms"]["channel"] != "local":
        raise PermissionError("This request is closed.")
    if (spec["status"] not in {"active", "paused", "selected"} or c.get("seal_hash")
            or sid not in spec["peers"] or spec["peers"][sid].get("stopped")
            or elapsed(c, spec["terms"], as_of_today())):
        raise PermissionError("This request is no longer open.")
    return c, spec, paused or spec["status"] == "paused" or bool(spec["peers"][sid].get("intake_hold"))


def _state(db, grant):
    c, spec, paused = _access(db, grant)
    supplier = grant["supplier"]
    out = {
        "simulated": True, "role": "supplier", "purpose": grant["purpose"], "paused": paused,
        "label": f"Supplier {supplier[-1]}", "expires_at": grant["expires"],
        "voice": channel_ai.capabilities()["voice"], "photo": channel_ai.capabilities().get("photo", False),
        "today": as_of_today().isoformat(), "messages": [],
    }
    if not spec:
        prompt = json.loads(grant["prompt"])
        out["messages"] = [{"sender": "agent", "en": prompt["en"], "ar": prompt["ar"]}]
        for item in db.execute("""SELECT reply FROM ob_neg_replies WHERE grant_digest=? ORDER BY rowid""",
                               (grant["digest"],)):
            receipt = json.loads(item["reply"])
            if receipt.get("feedback"):
                out["messages"].append({"sender": "agent", "turn": receipt.get("turn"),
                                       **receipt["feedback"]})
        return out
    m = spec["terms"]
    out.update(quantity=m["quantity"], unit=m["unit"], deliver_by=target_day(m).isoformat(), ship_by=c["ship_by"],
               line=public_line(c))
    peer = spec["peers"][supplier]
    out["intake_held"] = bool(peer.get("intake_hold"))
    evidence = {(r["digest"], r["source"], r["observed"].get("cover_sha256")): r["observed"]
                for r in ledger.sources(db, grant["owner"], grant["case_id"], spec["id"]) if r["supplier"] == supplier}
    for event in spec["events"]:
        if event["sid"] != supplier:
            continue
        if event["kind"] == "request":
            msg = peer["rounds"][event["round"] - 1]
            out["messages"].append({"sender": "agent", "en": msg["en"], "ar": msg["ar"], "at": event["at"]})
        if event["kind"] == "courtesy":
            out["messages"].append({"sender": "supplier", "source": "text", "at": event["at"],
                                    "en": event["text"], "ar": event["text"]})
        if event["kind"] == "reply":
            obs = evidence.get((event["sha256"], event["source"], event.get("cover"))) or {}
            cover, display = obs.get("cover_excerpt"), obs.get("excerpt")
            en = f"Cover note\n{cover}\n\nAttachment\n{display or 'File received'}" if cover else display
            ar = f"النص المرافق\n{cover}\n\nالمرفق\n{display or 'تم استلام الملف'}" if cover else display
            out["messages"].append({"sender": "supplier", "at": event["at"], "source": obs.get("source"),
                                    "en": en or "Response received", "ar": ar or "تم استلام الرد"})
    return out


@router.get("/supplier-handset", response_class=HTMLResponse)
def handset(request: Request):
    if not can_demo(request):
        raise HTTPException(404, "Offline preview only.")
    return HTMLResponse(_START, headers={
        "Content-Security-Policy": "default-src 'none'; style-src 'self'; script-src 'self'; connect-src 'self'; "
                                   "img-src 'self' data:; media-src 'self' blob:; font-src 'self'; frame-ancestors 'none'; "
                                   "base-uri 'none'; form-action 'none'",
        "Cross-Origin-Opener-Policy": "same-origin",
    })


@router.get("/api/supplier-handset/current")
def state(request: Request):
    token = _token(request)
    with transaction() as db:
        grant = ledger.resolve(db, token)
        with business_clock.scope(grant["owner"]):
            return _state(db, grant)


def _fingerprint(event):
    return digest([event.text, event.filename, event.voice, hashlib.sha256(event.file or b"").hexdigest()])


def _submit_review(token, incoming, *, issue=None):
    """One write transaction binds the original response to the open challenge.

    Do not pre-read the PDF or normalise its covering words. An authorised
    attempt to correct evidence can itself invalidate a previous declaration.
    """
    from cepa.review_service import supplier_response as reply_to_review
    from cepa import product_renewal
    if incoming.voice or incoming.file is not None and incoming.suffix != ".pdf":
        raise HTTPException(422, "Provide a written reply or a searchable PDF for this review.")
    fingerprint = _fingerprint(incoming)
    if incoming.file is not None:
        if not incoming.file:
            issue = "unreadable"
        elif len(incoming.file) > MAX_QUOTE:
            issue = "over_limit"
    if issue:
        fingerprint = digest(["review_upload_failure", issue, fingerprint])
        event = Incoming(incoming.mid, problem=issue)
    else:
        event = incoming.validate()
    stop = bool(event.user_command and opted_out(event.body))
    with transaction(write=True) as db:
        grant = ledger.resolve(db, token)
        if grant["purpose"] != "review":
            raise PermissionError("An open review request is required.")
        owner, key, sid = grant["owner"], grant["case_id"], grant["supplier"]
        with business_clock.scope(owner):
            scope = dict(owner=owner, case_id=key, supplier_id=sid, request_id=grant["scope_id"],
                         day=as_of_today(), event_id=event.mid)
            renewal=(grant["scope_id"].startswith("RN-") and json.loads(grant["prompt"]).get("workflow")=="renewal")
            def supplier_response(**fields):
                if renewal:
                    return product_renewal.supplier_response(db,grant,fields["day"],text=fields["text"],
                            pdf_bytes=fields.get("pdf_bytes"),problem=fields.get("problem"))
                return reply_to_review(**fields)

            if stop:
                # The grant still proves the right to opt out when a review
                # has closed since the last refresh. A stale/corrupt edition
                # must never prevent suppression of future contact.
                try:
                    supplier_response(**scope, text="", problem="withdrawn")
                except InvalidStateTransitionError:
                    pass
                ledger.stop(db, owner=owner, case_id=key, scope_id=grant["scope_id"], sid=sid)
                return {"received": True, "simulated": True, "closed": True}
            previous = ledger.seen(db, grant, event.mid, fingerprint)
            if previous:
                return previous
            if _access(db, grant)[2]:
                raise HTTPException(409, "This request is paused.")
            response = (supplier_response(**scope, text="", problem=issue) if issue else
                        supplier_response(**scope, text=event.text, pdf_bytes=event.file))
            if response is None:
                raise HTTPException(409, "The evidence request is no longer open.")
            result = {"received": True, "simulated": True}
            feedback = response.get("supplier_feedback")
            if isinstance(feedback, dict) and all(isinstance(feedback.get(k), str) for k in ("en", "ar")):
                result["feedback"] = {k: feedback[k][:500] for k in ("en", "ar")}
                # The handset can show its own in-memory message beside the
                # response. A grant refresh cannot read anyone's raw reply.
                result["turn"] = digest([grant["digest"], event.mid])[:24]
            ledger.remember(db, grant, event.mid, fingerprint, result)
            return result


def _submit(request, incoming):
    token = _token(request)
    # Never send a review declaration through negotiation OCR or speech.
    with transaction() as db:
        grant = ledger.resolve(db, token)
        if grant["purpose"] == "offer":
            incoming = incoming.validate()
            stop = bool((incoming.user_command or incoming.voice) and opted_out(incoming.body))
            fingerprint = _fingerprint(incoming)
            previous = ledger.seen(db, grant, incoming.mid, fingerprint)
            if previous:
                return previous
            owner, key, sid = grant["owner"], grant["case_id"], grant["supplier"]
            with business_clock.scope(owner):
                c, spec, paused = _access(db, grant)
            if paused and not stop:
                raise HTTPException(409, "This request is paused.")
            from cepa.evidence_scope import for_case
            binding=for_case(c,sid,db=db,owner=owner)
    if grant["purpose"] == "review":
        return _submit_review(token, incoming)
    # Parse outside the write transaction. Re-resolve the grant and commercial
    # authority after speech extraction or document handling.
    event = channel_ai.prepare(incoming, consult=False)
    if event.voice and not event.forwarded and opted_out(event.body):
        stop = True
    missed_voice = bool(event.voice and event.problem == "speech")
    if (event.problem and not missed_voice and event.problem != "photo"
            or event.file and event.suffix not in PHOTOS | {".pdf", ".txt", ".text", ".csv", ".tsv"}):
        raise HTTPException(422, "Unable to read the file or audio. Supply text or a searchable PDF.")
    parsed = None
    if not stop:
        with business_clock.scope(owner):
            event, parsed = prepare_supplier_reply(event, day=as_of_today(), mandate=spec["terms"],
                                                   case_id=key, sid=sid, line_id=c["target_line_id"], binding=binding)
    with transaction(write=True) as db:
        grant = ledger.resolve(db, token)
        previous = ledger.seen(db, grant, incoming.mid, fingerprint)
        if previous:
            return previous
        with business_clock.scope(owner):
            c, spec, paused = _access(db, grant)
            if stop:
                negotiation.interrupt(db, owner=owner, case_id=key, sid=sid, scope_id=grant["scope_id"])
                return {"received": True, "simulated": True, "closed": True}
            if paused:
                raise HTTPException(409, "This request is paused.")
            result = {"received": True, "simulated": True}
            negotiation.receive_offer(owner=owner, case_id=key, supplier_id=sid, channel="local",
                                      mandate_id=grant["scope_id"], event=event, prepared=parsed)
            if _fetch(db, key, owner)["_negotiation"]["peers"][sid].get("intake_hold"):
                result["feedback"] = {
                    "en": "Reply limit reached. This change was not saved. Earlier terms are on hold.",
                    "ar": "بلغنا حد الردود. لم يُحفظ التغيير وعُلّقت الشروط السابقة.",
                }
            elif missed_voice:
                result["feedback"] = {
                    "en": "I couldn't transcribe the recording. Your offer is on hold. Please resend complete terms in writing.",
                    "ar": "تعذر تفريغ التسجيل. عُلق العرض. أعد إرسال الشروط كاملة كتابة.",
                }
            elif "unreadable" in parsed["issues"]:
                result["feedback"] = {
                    "en": "I could not read this reply. Your offer is on hold. Please resend a complete, readable quotation.",
                    "ar": "تعذرت قراءة الرد وعُلّق العرض. أعد إرسال عرض سعر كامل ومقروء.",
                }
            ledger.remember(db, grant, incoming.mid, fingerprint, result)
            return result


@router.post("/api/supplier-handset/review-issue")
def review_issue(req: ReviewIssue, request: Request):
    """An explicit Send of a size warning. Never treat this as an offer or declaration."""
    return _submit_review(_token(request), Incoming(req.event_id), issue=req.reason)


@router.post("/api/supplier-handset/reply")
def reply(req: Message, request: Request):
    return _submit(request, Incoming(req.event_id, text=req.text, voice=req.transcript))


@router.post("/api/supplier-handset/media")
def media(request: Request, event_id: str = Form(..., min_length=12, max_length=96, pattern=r"^[a-zA-Z0-9_-]+$"),
          file: UploadFile = File(...), text: str = Form("", max_length=5000)):
    _token(request)
    data = file.file.read(MAX_FILE + 1)
    return _submit(request, Incoming(event_id, file=data, filename=file.filename or "", text=text))


@router.post("/api/supplier-handset/compose")
def compose(req: Quote, request: Request):
    """Locally author a clearly fictional PDF. Its contents come from this supplier, never a sequence."""
    token = _token(request)
    with transaction() as db:
        grant = ledger.resolve(db, token)
        with business_clock.scope(grant["owner"]):
            c, spec, paused = _access(db, grant)
            if not spec or paused or req.signed and not req.expiry or not req.signed and req.expiry:
                raise HTTPException(409, "Check the declaration and current supplier request.")
            if req.expiry:
                date.fromisoformat(req.expiry)
            if round(req.amount, 2) != req.amount or any(ord(ch) > 255 for ch in req.note):
                raise ValueError("Use a two-decimal amount and Latin text in this sample PDF. Arabic is supported by chat.")
            supplier = grant["supplier"]
            data = make_sample_supplier_quote_pdf(
                supplier_name=f"Supplier {supplier[-1]}", supplier_id=supplier, zone="UAE exercise",
                case_id=grant["case_id"], line_id=public_line(c),
                item_desc=f"{req.quantity} {spec['terms']['unit']} for the requested specification",
                quoted_price_aed=req.amount, lead_time_days=req.days,
                origin_declaration_attached=req.signed, valid_until=req.expiry,
                extra_note=("Revised offer. " if req.amended else "") + req.note,
            )
    return Response(data, media_type="application/pdf", headers={
        "Content-Disposition": 'attachment; filename="OriginBridge-simulation-quote.pdf"'})


@router.get("/api/cases/{case_id}/negotiation/evidence/{sha256}")
def inspect(case_id: str, sha256: str, request: Request):
    """Download only an exact, owner-visible source with a safe filename."""
    with transaction() as db:
        kind, data = ledger.source_bytes(db, request.state.owner, case_id, sha256)
    if kind == "unavailable" or not data:
        raise KeyError("No attachment or transcript was recovered.")
    fmt, ext = {
        "pdf": ("application/pdf", "pdf"), "photo": ("application/octet-stream", "image"),
    }.get(kind, ("text/plain; charset=utf-8", "txt"))
    if kind == "photo":
        if data.startswith(b"\x89PNG\r\n\x1a\n"):
            ext = "png"
        elif data.startswith(b"\xff\xd8\xff"):
            ext = "jpg"
    return Response(data, media_type=fmt, headers={
        "Content-Security-Policy": "sandbox; default-src 'none'",
        "Content-Disposition": f'attachment; filename="Supplier-evidence-{sha256[:12]}.{ext}"',
    })
