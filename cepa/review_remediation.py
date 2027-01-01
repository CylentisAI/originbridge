"""Apply exporter decisions to one authenticated challenge.

The authority to request evidence is separate from authority to reopen a case,
route a question to a specific supplier, rely on an answer, sign again and
release the new copy. Every transition uses the existing case transaction.
"""
from __future__ import annotations

import base64
import hashlib
from typing import Literal

from pydantic import Field

from cepa import business_clock, channel_store, review_intake as intake, review_store as store
from cepa import declaration_handoff as handoff
from cepa.agent_runtime import approve_final_pack, respond_to_correction, return_for_correction
from cepa.case_store import InvalidStateTransitionError, PermissionGateError, mutate, transaction, utc_now
from cepa.models import SourceInput
from cepa.material_review import BASIS
from cepa.review_conversation import clean_text
from cepa.review_evidence import compact
from cepa.reviewer import CorrectionFile, CorrectionImport, EvidenceLocator, ReturnResponse
from cepa.schedules import calendar_day
from cepa.suppliers import is_sample


class Action(SourceInput):
    request_id: str = Field(pattern=r"^[A-F0-9]{20}$")
    confirmed: bool


class Open(Action):
    mode: Literal["manual", "handset"]
    suppliers: list[str] = Field(default_factory=list, max_length=20)


class Upload(Action):
    supplier_id: str = Field(min_length=1, max_length=100)
    text: str = Field(default="", max_length=32000)
    pdf: str | None = Field(default=None, max_length=1_700_000)
    problem: Literal["unreadable", "over_limit"] | None = None
    event_id: str = Field(pattern=r"^[A-Za-z0-9_-]{16,80}$")


class Accept(Action):
    ids: dict[str, str] = Field(min_length=1, max_length=20)
    fit_checked: bool
    resolution: str = Field(max_length=400, default="")


class Revisit(Action):
    ids: dict[str, str] = Field(min_length=1, max_length=20)
    quote_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")


class ReportedLocator(EvidenceLocator):
    page: int = Field(strict=True, ge=1, le=9999)


class Answer(Action):
    sources: list[ReportedLocator] = Field(default_factory=list, max_length=1)


class Sign(Action):
    approver_name: str = Field(min_length=2, max_length=80)
    quote_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    acknowledge_cost: bool
    transfer_aed: float = Field(ge=0, allow_inf_nan=False)


class SignMaterials(Action):
    approver_name: str = Field(min_length=2, max_length=90)
    bom_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    evidence_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    reference: str = Field(min_length=2, max_length=120)
    page: int = Field(strict=True, ge=1, le=9999)
    checked: bool = Field(strict=True)
    confirmed: bool = Field(strict=True)


ACTIONS = {"open": Open, "rotate": Open, "stop": Action, "upload": Upload,
           "accept": Accept, "revisit": Revisit, "answer": Answer, "sign": Sign}
_PUBLIC = ("id", "version", "grant_id", "decision", "item", "line_id", "role", "status",
           "opened_version", "returned_version", "created", "updated", "responds_to",
           "answered_by", "reviewed_version")
_EVIDENCE = ("reference", "page", "page_basis", "valid_until", "sha256", "received_at", "source",
             "line_id", "supplier_id", "quote_sha256", "verified_by_issuer")


def notify(db, owner, case, en, ar):
    """In-app event only. Never enqueue a channel delivery or include a guest URL."""
    run = channel_store.run(db, owner, case["case_id"])
    if run and not run["paused"]:
        channel_store.record(db, owner, case["case_id"], "agent", {
            "en": en, "ar": ar, "tool": "review", "revision": case["revision"]}, deliver=False)


def _direct(case):
    return case.get("review_basis") == BASIS


def _invoice_only(case):
    """Only a current, unsigned supplier correction held on invoice reconciliation."""
    correction = case.get("correction") or {}
    if (case.get("state") != "AWAITING_DOCUMENTS" or case.get("seal_hash")
            or case.get("has_pack") or _direct(case) or not correction.get("review_request")
            or not case.get("latest_quote") or not case.get("target_line_id")):
        return False
    audit = case.get("doc_audit") or {}
    if (audit.get("invoice_basis") or {}).get("status") not in {"needed", "stale"}:
        return False
    from cepa.controls import invoice_only_pending
    return invoice_only_pending(audit)


def declaration_before_invoice(case):
    """Route to evidence first. Recording it still needs an exact approved response."""
    return _invoice_only(case) and case["correction"].get("pending") == ["declaration"]


def _withdraw_before_invoice(case, item):
    """The owner may withdraw the declaration check before confirming a revised invoice."""
    if not _invoice_only(case):
        return False
    current = case["correction"]
    return (item["item"] == "declaration" and item.get("opened_version") == case["version"]
            and item["id"] == current["review_request"] and current.get("pending") == []
            and bool(item.get("accepted")) and item["accepted"] == current.get("resolved_evidence")
            and item["line_id"] == case["target_line_id"]
            and item["quote_sha256"] == case["latest_quote"]["sha256"])


def _ready(case):
    if _direct(case):
        return case["state"] == "SCREEN_COMPLETE" and (case.get("materials_request") or {}).get("ready") is True
    return case["state"] == "AWAITING_FINAL_APPROVAL"


def projection(issue, case, *, guest=None):
    """Owner/passport view includes progress via the original correction workflow too."""
    data = {k: issue.get(k) for k in _PUBLIC}
    updated = issue.get("opened_version")
    if updated and not data["returned_version"]:
        if updated in store.available(case):
            data.update(status="returned", returned_version=updated)
        elif (case.get("correction") or {}).get("review_request") == issue["id"]:
            if _ready(case):
                data["status"] = "ready"
            elif case["state"] != "AWAITING_DOCUMENTS":
                data["status"] = "hold"
            elif data["status"] == "ready":
                data["status"] = "pending"
    if not updated and data["status"] == "requested" and issue["version"] != case["version"]:
        data["status"] = "follow_up"
    if guest is not None:
        # Never signal an unshared version, its contents or the state of another review.
        shared = guest["editions"]
        data.update(note=issue["note"], copy_sha256=issue["copy_sha256"])
        if data["reviewed_version"] and str(data["reviewed_version"]) in shared:
            data["status"] = "resolved"
        elif data["returned_version"] and str(data["returned_version"]) in shared:
            data["status"] = "returned"
        else:
            data.update(status=issue["status"] if issue["status"] in {"requested", "satisfied"} else "requested",
                        opened_version=None, returned_version=None, reviewed_version=None, answered_by=None,
                        updated=issue["created"])
        for attr in ("opened_version", "returned_version", "reviewed_version"):
            if data[attr] and str(data[attr]) not in shared:
                data[attr] = None
    return data


def _lots(case):
    q = case["latest_quote"]
    lines = (q.get("negotiated") or {}).get("lines", [])
    suppliers = [r["supplier_id"] for r in lines] if lines else q.get("supplier_ids") or [q["supplier_id"]]
    if (not suppliers or len(set(suppliers)) != len(suppliers)
            or not set(suppliers) <= set(case["approved_recipients"])):
        raise PermissionGateError("The current suppliers are outside the approval.")
    return sorted(suppliers)


def _demo(owner, case, recipients):
    return bool(business_clock.demo(owner) and recipients and all(is_sample(r) for r in recipients)
                and case["original_shipment"].get("sourcing_mode") == "exercise")


def _through(case, day):
    return max(day, calendar_day(case.get("ship_by") or case["deliver_by"]))


def _prompt(case, day):
    line, through = case["target_line_id"], _through(case, day).isoformat()
    return {
        "en": f"Please supply a signed manufacturing origin declaration for {line}, covering the agreed lot through "
              f"{through}. State the manufacturing country, document reference, page and valid-until date "
              "(YYYY-MM-DD). Send one declaration as text or a searchable PDF. Report any inconsistency. "
              "This is an evidence request only.",
        "ar": f"يرجى تقديم إقرار منشأ موقّع للمادة {line} يشمل الكمية المتفق عليها حتى {through}. "
              "اذكر بلد الصنع ومرجع المستند ورقم الصفحة وتاريخ انتهاء الصلاحية بصيغة YYYY-MM-DD. "
              "أرسل إقراراً واحداً كنص أو ملف PDF قابل للبحث وأبلغ عن أي تعارض. هذا طلب إثبات فقط.",
    }


def _selection(records, suppliers, through, retired=None):
    # Newest first. Resubmitting the same source under a new event ID or with
    # another cover does not turn a withdrawn declaration into fresh evidence.
    latest, holds, superseded = {}, set(), set()
    for row in records:
        sid = row["supplier_id"]
        chosen = latest.setdefault(sid, row)
        if row["source"] == "unavailable" or (retired or {}).get(sid) == row["id"]:
            holds.add(sid)
        if sid in holds and chosen.get("sha256") and chosen["sha256"] == row.get("sha256"):
            superseded.add(sid)
    expired = {sid for sid, row in latest.items()
               if row["status"] == "review" and calendar_day(row["valid_until"]) < through}
    issues = bool(retired or expired) or any(i["status"] == "conflict" for i in records)
    ready = (set(latest) == set(suppliers) and bool(suppliers) and not superseded and not expired
             and all(i["status"] == "review" for i in latest.values()))
    return {"ready": ready, "conflicts": issues, "latest": {k: v["id"] for k, v in latest.items()},
            **({"superseded": sorted(superseded)} if superseded else {}),
            **({"expired": sorted(expired)} if expired else {})}


def details(db, owner, case, day, item):
    data = {**item, **projection(item, case)}
    key = case["case_id"]
    grant = store.by_owner(db, owner=owner, case_id=key, grant_id=item["grant_id"])
    data.update(audience=grant["name"], grant_active=store.active(grant))
    if item["item"] == "declaration" and case.get("latest_quote"):
        if (case.get("correction") or {}).get("review_request") == item["id"] and declaration_before_invoice(case):
            data["declaration_first"] = True
        if _withdraw_before_invoice(case, item):
            data["withdraw_before_invoice"] = True
        suppliers = item.get("suppliers") or _lots(case)
        records = intake.replies(db, owner, key, item["id"])
        data.update(suppliers=suppliers, handset_available=_demo(owner, case, suppliers),
                    prompt=_prompt(case, day), records=records,
                    selection=_selection(records, suppliers, _through(case, day), item.get("retired_ids")))
        if prior:=handoff.earlier(db,owner,case,item):
            data["renewal_conflicts"]=prior
            data["selection"]["conflicts"]=True
    return data


def _still_bound(case, item):
    correction = case.get("correction") or {}
    return (item.get("opened_version") == case["version"] and not case["has_pack"]
            and correction.get("review_request") == item["id"]
            and _direct(case) == _direct(item)
            and item["quote_sha256"] == (case.get("latest_quote") or {}).get("sha256")
            and item["item"] in correction["pending"] and case["state"] == "AWAITING_DOCUMENTS")


def _check_pending(case, item, *, declaration=True):
    if (not _still_bound(case, item) or (item["item"] == "declaration") != declaration
            or (declaration and (item["line_id"] != case["target_line_id"] or _lots(case) != item["suppliers"]))):
        raise InvalidStateTransitionError("The evidence request is no longer current. Check the case and version.")


def _grant(db, owner, case, item):
    return store.by_owner(db, owner=owner, case_id=case["case_id"], grant_id=item["grant_id"])


def _retire(owner, case, item):
    if item.get("mode") == "handset":
        from cepa.negotiation import retire_handset
        retire_handset(owner=owner, case_id=case["case_id"], request_id=item["id"])
    item.update(mode="manual")


def _route(db, owner, case, item, day, request, topic):
    from cepa.negotiation import review_handset
    grant, key = _grant(db, owner, case, item), case["case_id"]
    recipients = item.get("suppliers", [])
    if sorted(request.suppliers) != recipients:
        raise PermissionGateError("Approve the exact recipients for this request.")
    prompt, handsets = None, []
    _retire(owner, case, item)
    if recipients:
        _check_pending(case, item)
        prompt = _prompt(case, day)
    if request.mode == "handset":
        if not _demo(owner, case, recipients):
            raise PermissionGateError("Local supplier handsets are limited to approved fictional suppliers.")
        for sid in recipients:
            result = review_handset(owner=owner, case_id=key, supplier_id=sid, request_id=item["id"],
                                    prompt_en=prompt["en"], prompt_ar=prompt["ar"])
            handsets.append({"supplier_id": sid, **result})
    item.update(mode=request.mode)
    store.save_issue(db, grant, item, topic, version=case["version"], mode=request.mode, suppliers=recipients,
                     quote_sha256=item["quote_sha256"], prompt_sha256=hashlib.sha256(compact(prompt)).hexdigest())
    return {"request_id": item["id"], "version": case["version"], "state": case["state"],
            "prompt": prompt, "handsets": handsets, "sensitive": bool(handsets)}


def _open(db, owner, case, item, day, req):
    grant, key = _grant(db, owner, case, item), case["case_id"]
    if (item["status"] != "requested" or item["decision"] == "satisfied" or not store.active(grant)
            or item["version"] != case["version"] or not case["has_pack"]):
        raise InvalidStateTransitionError("Open a current request under an active grant.")
    edition = store.edition(grant, item["version"])
    if not grant["challenge"] or item["copy_sha256"] != edition["integrity"]["copy_sha256"]:
        raise PermissionGateError(store.DENIED)
    if _direct(case):
        if (req.mode != "manual" or req.suppliers or item["item"] == "declaration"
                or not _direct(edition["private"]["case"]) or case.get("latest_quote")):
            raise PermissionGateError("Only the exporter can answer a request on the existing bill.")
        item["review_basis"] = BASIS
    source = CorrectionFile(format="OriginBridge/return/1", case_id=key, version=case["version"],
                            scope=edition["copy"]["scope"], copy_sha256=item["copy_sha256"],
                            items=[item["item"]], note=item["note"])
    command = CorrectionImport(revision=case["revision"], request=source, confirmed=True)
    updated = return_for_correction(key, command, owner=owner, review_grant=item["id"])
    if updated["state"] != "AWAITING_DOCUMENTS":
        raise InvalidStateTransitionError(
            "The live offer or document checks no longer pass. Review timing and inputs before reopening.")
    if item["item"]=="declaration":
        prior=case["latest_quote"].get("evidence_review") or {}
        item["previously_resolved"]=prior.get("resolved_renewals",[])
    item.update(status="pending", opened_version=updated["version"],
                quote_sha256=(case.get("latest_quote") or {}).get("sha256"),
                suppliers=_lots(case) if item["item"] == "declaration" else [])
    return _route(db, owner, updated, item, day, req, "opened")



def receive(db, owner, case, item, *, supplier_id, text, pdf_bytes, event_id, day, via, problem=None):
    _check_pending(case, item)
    if via == "handset" and (item.get("mode") != "handset" or not _demo(owner, case, item["suppliers"])):
        raise PermissionGateError("Local response access is closed.")
    through = _through(case, day)
    record, replayed = intake.submit(
        db, issue=item, owner=owner, case=case, supplier_id=supplier_id, text=text, pdf_bytes=pdf_bytes,
        event_id=event_id, minimum_date=through, problem=problem, day=day)
    if not replayed:
        responses = intake.replies(db, owner, case["case_id"], item["id"], pending=record)
        latest = _selection(responses, item["suppliers"], through, item.get("retired_ids"))
        dominant = {row["status"] for row in responses if row["id"] in latest["latest"].values()}
        item["status"] = ("received" if latest["ready"] else
                          "conflict" if "conflict" in dominant or latest.get("superseded") or latest.get("expired")
                          else "incomplete")
        store.save_issue(db, _grant(db, owner, case, item), item, "evidence", via=via, response=record)
        if record["source"] == "unavailable":
            notify(db, owner, case,
                   f"Earlier evidence for {case['target_line_id']} is on hold. Open Review to check the reason.",
                   f"عُلّق الإثبات السابق للمادة {case['target_line_id']}. افتح المراجعة لفحص السبب.")
        else:
            notify(db, owner, case,
                   f"New evidence for {case['target_line_id']}. Check the latest response and original in Review.",
                   f"وصل إثبات جديد للمادة {case['target_line_id']}. افحص أحدث رد والأصل في المراجعة.")
    feedback = {
        "conflict": (
            "The evidence conflicts or is out of date. Please clarify the origin, reference, lot and expiry in one updated declaration.",
            "يوجد تعارض أو انتهت الصلاحية. يرجى توضيح المنشأ والمرجع والكمية والصلاحية في إقرار محدّث واحد."),
        "incomplete": (
            "Please include one signed declaration with line ID, manufacturing country, document reference, page and expiry date (YYYY-MM-DD).",
            "يرجى إرسال إقرار موقّع واحد يشمل رمز المادة وبلد الصنع والمرجع والصفحة وتاريخ الانتهاء (YYYY-MM-DD)."),
        "review": (
            "Received for human review. No acceptance, order or claim has been made.",
            "استُلم الإقرار للمراجعة البشرية. لم يُعتمد ولم يصدر طلب شراء أو مطالبة."),
    }[record["status"]]
    from cepa.evidence_scope import explanation
    feedback=explanation(record.get("conflicts",[])) or feedback
    if not replayed and supplier_id in latest.get("superseded", []):
        feedback = ("This earlier declaration remains on hold. Please send fresh evidence.",
                    "لا يزال هذا الإقرار السابق معلّقاً. يرجى إرسال إثبات جديد.")
    if record["source"] == "unavailable":
        feedback = {
            "reply_limit": ("Reply limit reached. Earlier declarations are on hold. Contact the exporter.",
                            "بلغنا حد الردود. عُلّقت الإقرارات السابقة. راجع المصدّر."),
            "storage_limit": ("Storage limit reached. Earlier declarations are on hold. Contact the exporter.",
                              "بلغنا حد التخزين. عُلّقت الإقرارات السابقة. راجع المصدّر."),
            "withdrawn": ("Supplier access closed. Earlier evidence is on hold.",
                          "أُغلق وصول المورّد. عُلّق الإثبات السابق."),
        }.get(record["conflicts"][0], (
            "I could not retain this response. Earlier evidence is on hold. Resend the full declaration as text or a searchable PDF up to 2 MB.",
            "تعذّر حفظ هذا الرد. عُلّق الإثبات السابق. أعد إرسال الإقرار كاملاً كنص أو ملف PDF قابل للبحث حتى ٢ ميغابايت."))
    return {"record": record, "replayed": replayed, "supplier_feedback": {"en": feedback[0], "ar": feedback[1]}}


def _respond(db, owner, case, item, sources):
    reply = ReturnResponse(revision=case["revision"], confirmed=True, sources=sources)
    updated = respond_to_correction(case["case_id"], reply, owner=owner)
    item["status"] = "ready" if _ready(updated) else "hold"
    _retire(owner, case, item)
    store.save_issue(db, _grant(db, owner, case, item), item, "reviewed", version=updated["version"],
                     revision=updated["revision"], recheck=updated["state"],
                     answers=updated["correction"]["answers"], evidence=item.get("accepted"))
    return {"request_id": item["id"], "version": updated["version"], "state": updated["state"]}


def _accept(db, owner, case, item, day, request):
    _check_pending(case, item)
    if not request.fit_checked:
        raise PermissionGateError("Confirm the exact component, agreed quantity and original evidence for every lot.")
    reason = clean_text(request.resolution) if request.resolution.strip() else None
    chosen, primary, fingerprint = _checked_evidence(db, owner, case, item, day, request.ids, reason)
    return _apply_evidence(db, owner, case, item, request.ids, reason, chosen, primary, fingerprint)


def _checked_evidence(db, owner, case, item, day, ids, reason):
    """Read the latest signed records and private originals again at each release boundary."""
    key = case["case_id"]
    if (_lots(case) != item.get("suppliers") or item["line_id"] != case["target_line_id"]
            or item["quote_sha256"] != case["latest_quote"]["sha256"]):
        raise PermissionGateError("The declaration, quote or authorised lots have changed.")
    through = _through(case, day)
    records = intake.replies(db, owner, key, item["id"])
    selected = _selection(records, item["suppliers"], through, item.get("retired_ids"))
    if not selected["ready"] or selected["latest"] != ids:
        raise InvalidStateTransitionError("Inspect the latest complete declaration for each approved supplier.")
    prior=handoff.earlier(db,owner,case,item)
    if (selected["conflicts"] or prior) and (not reason or len(reason) < 12):
        raise ValueError("Explain how the conflicting evidence was resolved before relying on a new declaration.")
    chosen = []
    for sid in item["suppliers"]:
        record = next(i for i in records if i["id"] == ids[sid])
        if (record["line_id"] != item["line_id"] or record["quote_sha256"] != item["quote_sha256"]
                or record["supplier_id"] != sid or record["country"] != "AE" or not record["signed_statement"]):
            raise PermissionGateError("The response is not bound to this approved input and quote.")
        source, original = intake.source_bytes(db, owner, key, item["id"], record["id"])
        if source != record["source"] or hashlib.sha256(original).hexdigest() != record["sha256"]:
            raise InvalidStateTransitionError("Check the original source again.")
        cover = b""
        if record.get("cover_sha256"):
            cover = intake.source_bytes(db, owner, key, item["id"], record["id"], cover=True)[1]
        pdf = source == "supplier_pdf"
        try:
            observed, _ = intake.inspect(text=(cover if pdf else original).decode("utf-8"),
                                         pdf_bytes=original if pdf else None, case=case,
                                         supplier_id=sid, minimum_date=through, db=db, owner=owner, day=day)
        except (ValueError, OSError):
            raise InvalidStateTransitionError("The declaration can no longer be checked.") from None
        if any(record.get(k) != v for k, v in observed.items() if k != "received_at"):
            raise InvalidStateTransitionError("The original declaration no longer matches its checked fields.")
        chosen.append({k: record[k] for k in (*_EVIDENCE, "lot_sha256", "quantity", "unit", "cover_sha256")
                       if k in record})
    # Retain every declaration. The first to expire binds the whole input.
    primary = min(chosen, key=lambda r: r["valid_until"])
    fingerprint = primary["sha256"] if len(chosen) == 1 else hashlib.sha256(compact(chosen)).hexdigest()
    return chosen, primary, fingerprint


def _apply_evidence(db, owner, case, item, ids, reason, chosen, primary, fingerprint):
    key = case["case_id"]
    reviewed = {"request_id": item["id"], "quote_sha256": item["quote_sha256"], "line_id": item["line_id"],
                "sha256": fingerprint, "reference": primary["reference"], "page": primary["page"],
                "accepted_ids": ids, "checked_at": utc_now(), "conflict_resolution": reason}
    prior_records=handoff.earlier(db,owner,case,item)
    if prior_records:
        reviewed["renewals"]=handoff.fingerprint(prior_records)
    item.update(accepted=reviewed)

    def confirm(c):
        if len(c["events"]) != case["revision"] or c["latest_quote"]["sha256"] != item["quote_sha256"]:
            raise InvalidStateTransitionError("Review the current quote and response.")
        q = c["latest_quote"]
        prior = q.get("evidence_review") or {}
        if prior.get("quote_sha256") != q["sha256"] or prior.get("line_id") != item["line_id"]:
            raise PermissionGateError("An approved source for this exact quote is required.")
        # Keep the original price evidence and split lot bindings immutable.
        # The current declaration is a separate, exporter-reviewed assertion.
        q["evidence_review"] = {**prior, "reference": primary["reference"], "page": primary["page"],
                                "replacement": chosen, "evidence_sha256": fingerprint,
                                "resolved_renewals":[*item.get("previously_resolved",[]),
                                                     *(r["digest"] for r in prior_records)],
                                "evidence_request_id": item["id"],
                                "verified_by_issuer": False, "replacement_checked_at": reviewed["checked_at"],
                                "superseded_valid_until": q["origin_declaration_valid_until"]}
        q["origin_declaration_valid_until"] = primary["valid_until"]
        c["quotes"][q["index"]] = q
        c["correction"]["resolved_evidence"] = reviewed
        c["events"].append({"seq": len(c["events"]) + 1, "event_type": "REPLACEMENT_DECLARATION_REVIEWED",
                            "from_state": c["state"], "to_state": c["state"], "actor": "Exporter",
                            "summary": "Exporter checked the replacement declaration for every approved lot.",
                            "payload": {"request_id": item["id"], "quote_sha256": item["quote_sha256"],
                                        "line_id": item["line_id"], "evidence_sha256": fingerprint,
                                        "suppliers": item["suppliers"], "fit_confirmed": True},
                            "created_at": reviewed["checked_at"]})

    updated = mutate(key, owner, confirm)
    source = EvidenceLocator(item="declaration", reference=primary["reference"], page=primary["page"])
    return _respond(db, owner, updated, item, [source])


def _revisit(db, owner, case, item, request):
    """An owner can withdraw a declaration check before signing. No access is reissued."""
    accepted = item.get("accepted") or {}
    current = case.get("correction") or {}
    q = case.get("latest_quote") or {}
    if ((case["state"] != "AWAITING_FINAL_APPROVAL" and not _withdraw_before_invoice(case, item)) or case.get("has_pack")
            or item["item"] != "declaration" or item.get("opened_version") != case["version"]
            or current.get("review_request") != item["id"] or current.get("resolved_evidence") != accepted
            or accepted.get("accepted_ids") != request.ids or request.quote_sha256 != q.get("sha256")
            or item.get("quote_sha256") != q.get("sha256") or _lots(case) != item["suppliers"]):
        raise InvalidStateTransitionError("Only a current, checked declaration can be reopened before signing.")
    grant = _grant(db, owner, case, item)
    archived = store.edition(grant, item["version"])["private"]["case"]["quotes"]
    original = next((row for row in archived if row.get("index") == q["index"]
                     and row.get("sha256") == q["sha256"]), None)
    if not original or not original.get("evidence_review"):
        raise InvalidStateTransitionError("The signed commercial offer could not be matched.")

    def withdraw(c):
        from cepa import agent_runtime as runtime
        runtime._expect(c, case["state"], revision=case["revision"])
        runtime._revert_proposal(c)
        c["_review_changed"] = True
        request_data = c["correction"]
        request_data.pop("resolved_evidence", None)
        request_data.update(answers={}, pending=["declaration"])
        # Restore the original price-source attribution without relying on it as
        # replacement evidence. Only resolving this pending check can release it.
        quote = c["latest_quote"]
        quote.update(evidence_review=original["evidence_review"],
                     origin_declaration_valid_until=original["origin_declaration_valid_until"],
                     outcome="AWAITING_DOCUMENTS", outcome_note="Fresh supplier evidence required.")
        c["quotes"][q["index"]] = quote
        c["next_action"] = "Obtain fresh declarations for all requested lots and explain the discrepancy in Review."
        note = "Exporter withdrew the earlier evidence check. Final approval is blocked."
        facts = {"request_id": item["id"], "quote_sha256": q["sha256"],
                 "superseded_evidence_sha256": accepted["sha256"]}
        if c["state"] == "AWAITING_DOCUMENTS":
            # The existing hold remains in force. This records a withdrawal only.
            c["events"].append({"seq": len(c["events"]) + 1, "event_type": "DECLARATION_REOPENED",
                                "from_state": c["state"], "to_state": c["state"], "actor": "Exporter",
                                "summary": note, "payload": facts, "created_at": utc_now()})
        else:
            runtime._event(c, "DECLARATION_REOPENED", "AWAITING_DOCUMENTS", note,
                           actor="Exporter", facts=facts)

    updated = mutate(case["case_id"], owner, withdraw)
    _retire(owner, case, item)
    item.pop("accepted")
    item.update(retired_ids=request.ids, status="pending")
    store.save_issue(db, grant, item, "reopened", version=case["version"], revision=updated["revision"],
                     superseded_evidence_sha256=accepted["sha256"])
    notify(db, owner, updated, "Final approval withdrawn. Collect fresh evidence in Review before signing.",
           "أُوقف الاعتماد النهائي. اجمع إثباتاً جديداً في المراجعة قبل التوقيع.")
    return {"request_id": item["id"], "version": updated["version"], "state": updated["state"]}


def require_current(case, owner, day):
    """Guard all signing routes, including a later edition that reuses a correction.

    The caller is already inside the same BEGIN IMMEDIATE transaction as the
    eventual seal. No reviewer or supplier grant is needed to recheck owner data.
    """
    request = case.get("correction") or {}
    q = case.get("latest_quote") or {}
    checked = q.get("evidence_review") or {}
    if not request.get("review_request") and not checked.get("replacement"):
        return
    key = case["case_id"]
    with transaction() as db:
        item = None
        if request.get("review_request"):
            current = store.issue(db, owner, key, request["review_request"])
            if (current.get("opened_version") != case["version"] or request.get("pending")
                    or _direct(current) != _direct(case)
                    or current["item"] not in request.get("answers", {})):
                raise PermissionGateError("Reconcile the requested evidence before signing.")
            if _direct(case):
                store.trail(db, owner, key)
                if (not _ready(case) or q or current.get("quote_sha256") or current.get("suppliers")
                        or current["item"] == "declaration" or current.get("accepted")
                        or current.get("mode") != "manual" or request.get("resolved_evidence")
                        or current["version"] + 1 != case["version"]
                        or current["copy_sha256"] != request.get("copy_sha256")
                        or current.get("line_id") and current["line_id"] not in
                        {r["line_id"] for r in case["shipment"]["bom_lines"]}):
                    raise PermissionGateError("Check the returned request against this exact bill of materials.")
                return
            if current["item"] == "declaration":
                if not current.get("accepted") or current["accepted"] != request.get("resolved_evidence"):
                    raise PermissionGateError("Reconcile each requested declaration before signing.")
                item = current
        if not item and not checked.get("replacement"):
            return
        if not item:
            if checked.get("evidence_request_id"):
                item = store.issue(db, owner, key, checked["evidence_request_id"])
            else:
                # Pre-existing corrected editions predate the explicit request link.
                candidates = [r for r in store.issues(db, owner=owner, case_id=key)
                              if (r.get("accepted") or {}).get("sha256") == checked.get("evidence_sha256")
                              and r.get("quote_sha256") == q["sha256"]]
                if len(candidates) != 1:
                    raise PermissionGateError("Identify the reviewed replacement before signing.")
                item = candidates[0]
        store.trail(db, owner, key)
        accepted = item.get("accepted") or {}
        if (not accepted or accepted.get("request_id") != item["id"]
                or checked.get("evidence_request_id", item["id"]) != item["id"]):
            raise PermissionGateError("The checked replacement no longer matches this request.")
        prior_records=handoff.earlier(db,owner,case,item)
        if (handoff.fingerprint(prior_records)!=accepted.get("renewals")
                or checked.get("resolved_renewals",[])!=[*item.get("previously_resolved",[]),
                                                       *(r["digest"] for r in prior_records)]):
            raise PermissionGateError("The earlier supplier evidence changed. Revisit the correction before signing.")
        selected, primary, digest = _checked_evidence(
            db, owner, case, item, day, accepted.get("accepted_ids"), accepted.get("conflict_resolution"))
        if (digest != accepted.get("sha256") or digest != checked.get("evidence_sha256")
                or selected != checked.get("replacement") or primary["valid_until"] != q["origin_declaration_valid_until"]
                or any(primary[k] != accepted.get(k) or primary[k] != checked.get(k) for k in ("page", "reference"))):
            raise InvalidStateTransitionError("Recheck the declaration and its signed references.")


def _sign(db, owner, case, item, req):
    if ((case.get("correction") or {}).get("review_request") != item["id"]
            or item.get("opened_version") != case["version"] or not _ready(case)
            or _direct(item) != _direct(case)):
        raise InvalidStateTransitionError("This request and version are not ready for signature.")
    if _direct(case):
        from cepa.agent_runtime import approve_current_materials
        updated = approve_current_materials(
            case["case_id"], owner=owner, revision=case["revision"], approver_name=req.approver_name,
            bom_sha256=req.bom_sha256, evidence_sha256=req.evidence_sha256,
            reference=req.reference, page=req.page, checked=req.checked)
    else:
        if item.get("quote_sha256") != req.quote_sha256:
            raise InvalidStateTransitionError("This request and its quote are not ready for signature.")
        updated = approve_final_pack(case["case_id"], owner=owner, approver_name=clean_text(req.approver_name),
                                     acknowledge_cost=req.acknowledge_cost, quote_sha256=req.quote_sha256,
                                     revision=case["revision"], transfer_aed=req.transfer_aed)
    if updated["has_pack"]:
        store._checked(owner, updated, item["role"], updated["version"])
        item.update(status="returned", returned_version=updated["version"])
    else:
        item.update(status="hold")
    store.save_issue(db, _grant(db, owner, case, item), item, "signed" if updated["has_pack"] else "held",
                     seal=updated["seal_hash"], version=updated["version"], state=updated["state"])
    return {"request_id": item["id"], "version": updated["version"], "state": updated["state"],
            "verify_url": updated.get("verify_url"), "signed": updated["has_pack"], "shared": False}


def apply(db, owner, case, day, action, data):
    schema = SignMaterials if action == "sign" and _direct(case) else ACTIONS[action]
    req = schema.model_validate(data)
    if not req.confirmed:
        raise PermissionGateError("Review and confirm the exact decision.")
    item = store.issue(db, owner, case["case_id"], req.request_id)
    if action == "open":
        return _open(db, owner, case, item, day, req)
    if action == "revisit":
        return _revisit(db, owner, case, item, req)
    if action == "sign":
        return _sign(db, owner, case, item, req)
    if action == "answer":
        _check_pending(case, item, declaration=False)
        for locator in req.sources:
            locator.reference = clean_text(locator.reference)
        return _respond(db, owner, case, item, req.sources)
    if action == "stop":
        if item.get("mode") != "handset":
            raise InvalidStateTransitionError("No open handset for this request.")
        _retire(owner, case, item)
        store.save_issue(db, _grant(db, owner, case, item), item, "handset_closed")
        return {"request_id": item["id"], "closed": True}
    _check_pending(case, item)
    if action == "rotate":
        return _route(db, owner, case, item, day, req, "routed")
    if action == "accept":
        return _accept(db, owner, case, item, day, req)
    if action == "upload":
        pdf, problem = None, req.problem
        if problem and (req.pdf is not None or req.text):
            raise ValueError("Report the unavailable attachment separately.")
        if req.pdf is not None:
            try:
                pdf = base64.b64decode(req.pdf, validate=True)
                if len(pdf) > 1_200_000:
                    pdf, problem = None, "over_limit"
            except (TypeError, ValueError):
                problem = "unreadable"
        return receive(db, owner, case, item, supplier_id=req.supplier_id, text="" if problem else req.text,
                       pdf_bytes=pdf, event_id=req.event_id, day=day, via="exporter", problem=problem)
    raise ValueError("Unknown evidence action.")
