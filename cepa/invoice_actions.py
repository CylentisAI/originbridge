"""Invoice confirmation is a versioned owner decision, never a chat instruction."""
from __future__ import annotations

import re

from cepa import invoice_basis as model
from cepa.case_store import PermissionGateError, InvalidStateTransitionError, _fetch, mutate, transaction
from cepa.commerce_ledger import cash, digest, public, read_model
from cepa.models import ShipmentInput

EDITABLE = {"SCREEN_COMPLETE", "AWAITING_DOCUMENTS", "AWAITING_FINAL_APPROVAL"}
ACTIONS = {"invoice_preview", "invoice_confirm", "invoice_withdraw"}

PRICE = (
    "A saved buyer price or term differs from the recorded invoice. Match the invoice or correct the original evidence.",
    "يختلف السعر أو شرط البيع المحفوظ عن الفاتورة. طابق السعر والشرط أو صحّح المستند الأصلي.",
)
BLOCKED = (
    "Check the source documents and any unresolved discrepancies before reconciling.",
    "راجع المستندات الأصلية وأي تعارضات معلّقة قبل المطابقة.",
)
ORDER = (
    "Finish the material or supplier evidence review before confirming. A signed edition stays read-only.",
    "أتمّ مراجعة أدلة المواد أو المورّد قبل التأكيد. تبقى النسخة الموقّعة للقراءة فقط.",
)
PREVIEW = (
    "Save or discard the buyer comparison before reviewing the original invoice.",
    "احفظ مقارنة المشتري أو ألغِها قبل مراجعة الفاتورة الأصلية.",
)


def _problem(words):
    return " ".join(words)


def _hold(case):
    if (case.get("conversation") or {}).get("paused"):
        return ("Resume this shipment in WhatsApp to review the invoice.",
                "استأنف هذه الشحنة في واتساب لمراجعة الفاتورة.")
    if case.get("recheck_rules"):
        return ("Recheck the shipment against the current rules before reconciling.",
                "أعد فحص الشحنة وفق القواعد الحالية قبل المطابقة.")
    if (case.get("negotiation") or {}).get("selection_held"):
        return ("New supplier evidence is pending. Wait for the review before relying on this check.",
                "أدلة جديدة من المورد قيد المراجعة. انتظر نتيجة المراجعة قبل الاعتماد على المطابقة.")
    return None


def question(text):
    """Read-only direction to an authenticated desk. Never parse approval."""
    from cepa.commerce_questions import folded
    raw = folded(text)
    if re.search(r"\b(?:what if|hypothetical|supplier|draft buyer|switch|instead|invest|paid|settled|payment|"
                 r"outcomes?|actuals?|post[- ]shipment|settlement|customs entry|after shipment|"
                 r"غيرت|افتراض|المورد|البديل|استثم|دفعت|سددت|سددنا|النتيجة|النتيجه|بعد الشحن|السداد|الدفع)\b", raw):
        return False
    invoice = re.search(r"\binvoice\b|فاتور", raw)
    basis = re.search(r"\bfob\b|فوب", raw)
    review = re.search(r"\b(?:reconcil\w*|match\w*|confirm\w*|evidence|proof|review|hold|blocked|why|check\w*|"
                       r"tie out|tie back|convert|missing)\b|طابق|مطابق|راجع|اربط|توفيق|تسوي|احتساب|معلق|موقوف|اثبات", raw)
    return bool((invoice and basis and (review or len(raw.split()) < 5))
                or (invoice or basis) and re.search(r"\breconcil\w*|مطابق|طابق|اربط", raw))


def explain(case, context, pricing=None):
    if not case or not case.get("shipment"):
        return ("Open the shipment with the commercial invoice first.", "افتح أولًا ملف الشحنة الذي يتضمن الفاتورة التجارية.")
    audit = (case.get("doc_audit") or {}).get("invoice_basis") or {}
    status = audit.get("status")
    data = model.source(ShipmentInput.model_validate(case["shipment"]))
    if not data:
        if case["shipment"].get("incoterm", "").upper().strip() == "FOB":
            return ("The invoice is already on FOB terms. The amount must match declared FOB and fit the credit limit.",
                    "شرط الفاتورة هو فوب. يجب أن يطابق المبلغ قيمة فوب المصرّح بها وألا يتجاوز سقف الاعتماد.")
        return BLOCKED
    if context is not None:
        context["invoice_review"] = True
    if status == "blocked" or data.get("error"):
        return tuple(data.get("help") or BLOCKED)
    if hold := _hold(case):
        return hold
    if status == "confirmed":
        return ("The exporter reconciled this invoice to the declared FOB. Review the private figures in Buyer terms. "
                "This does not authenticate the documents or approve a new price.",
                "طابق المصدّر الفاتورة مع قيمة فوب المصرّح بها. راجع الأرقام الخاصة في شروط المشتري. "
                "لا تثبت المطابقة صحة المستندات ولا تعتمد سعرًا جديدًا.")
    if pricing and pricing.get("saved") and prices_differ(data, pricing):
        return ("Open Buyer terms. " + PRICE[0] + " Save matching terms before confirming against the original.",
                "افتح شروط المشتري. " + PRICE[1] + " احفظ الشروط المطابقة قبل التأكيد من المستند الأصلي.")
    direction = ("add documented costs up to export loading", "أضف التكاليف الموثقة حتى التحميل للتصدير") if data["add"] else (
        "deduct documented charges after export loading", "اطرح المصاريف الموثقة بعد التحميل للتصدير")
    return (
        f"Open Buyer terms. For {data['term']}, {direction[0]}. "
        "Identify each source and page. Check the invoice against the credit and confirm the exact FOB calculation. "
        "A customs value or chat message cannot do this.",
        f"افتح شروط المشتري. للفاتورة وفق {data['term']}، {direction[1]}. "
        "حدّد مرجع كل مبلغ وصفحته. راجع الفاتورة مقابل الاعتماد وأكّد المطابقة الدقيقة مع فوب. "
        "لا تكفي القيمة الجمركية أو رسالة دردشة.",
    )


def prices_differ(data, margin):
    """A buyer scenario does not amend an invoice or acquire its authority."""
    # Freshly submitted prices must be compared even when the *previous*
    # model became stale after, for example, a change to the credit ceiling.
    if not data or data.get("error") or not margin:
        return False
    terms, offer = margin.get("terms") or {}, margin.get("selected") or {}
    amount = cash(data["invoice_aed"])
    return bool((terms.get("incoterm") and terms["incoterm"] != data["term"])
                or any(x is not None and cash(x) != amount
                       for x in (terms.get("price_aed"), offer.get("price_aed")))
                or terms.get("strategy") == "negotiated" and terms.get("price_change_aed"))


def card(owner, case, margin, *, preview=False):
    if not case or not case.get("shipment"):
        return None
    shipment = ShipmentInput.model_validate(case["shipment"])
    data = model.source(shipment)
    if not data:
        return None
    status = (case.get("doc_audit", {}).get("invoice_basis") or {}).get("status") or "needed"
    raw, private = None, None
    if case.get("case_id") and owner:
        with transaction() as db:
            try:
                raw = _fetch(db, case["case_id"], owner)
            except KeyError:
                pass  # Detached calculator with no editable owner record.
    if raw:
        result = model.review(shipment, raw) or {}
        status = result.get("status", status)
        if status == "confirmed":
            private = raw["_invoice_basis"]
    if data.get("error") or case.get("doc_audit", {}).get("discrepancies"):
        status = "blocked"
    hold = _hold(case)
    can_edit = bool(raw) and not preview and case.get("state") in EDITABLE and not case.get("has_pack")
    can_edit = can_edit and not case.get("recheck_rules") and not (case.get("conversation") or {}).get("paused")
    conflict = bool((margin.get("saved") or preview) and prices_differ(data, margin))
    response = {
        **data, "status": status, "can_withdraw": can_edit and status == "confirmed",
        "can_review": can_edit and not hold and status in ("needed", "stale") and not conflict,
        "price_change": conflict, "preview": preview,
    }
    if status == "blocked":
        response.setdefault("help", list(BLOCKED))
    elif hold:
        response["help"] = list(hold)
    elif conflict:
        response["help"] = list(PRICE)
    elif preview and status != "confirmed":
        response["help"] = list(PREVIEW)
    elif status != "confirmed" and not can_edit:
        response["help"] = list(ORDER)
    if private and status == "confirmed":
        sheet = read_model(model.Worksheet, private["worksheet"])
        response.update(receipt_sha256=private["receipt_sha256"], checked_on=private["checked_on"],
                        worksheet=private["worksheet"], calculation=model.calculate(data, sheet))
    return response


def _trial(card, payload, margin_token):
    term = read_model(model.Worksheet, payload["worksheet"])
    sheet = public(term.model_dump())
    calculation = model.calculate(card, term)
    return {"worksheet": sheet, "calculation": calculation,
            "preview_sha256": digest("invoice-preview/1", margin_token, sheet, calculation),
            "sensitive": True}


def _change(case, owner, day, *, approval=None):
    """Re-run the release gate inside the same write as the owner decision."""
    from cepa import agent_runtime as ar, assessment_change

    def update(c):
        ar._expect(c, *EDITABLE, revision=case["revision"])
        if c.get("seal_hash"):
            raise PermissionGateError(_problem(ORDER))
        assessment_change.require_current(c)
        resume = c["state"]
        ship = ShipmentInput.model_validate(c["shipment"])
        was = model.review(ship, c) or {}
        if approval:
            if was.get("status") not in {"needed", "stale"}:
                raise PermissionGateError(_problem(BLOCKED))
            if (c.get("latest_quote") or {}).get("negotiated"):
                from cepa.negotiation import validate_selection
                validate_selection(c, owner)
            receipt = {"identity": model.identity(ship, c), "worksheet": approval["worksheet"],
                       "event_seq": len(c["events"]) + 1, "checked_on": day.isoformat(), "checked": True}
            checksum = digest(receipt)
            c["_invoice_basis"] = {**receipt, "receipt_sha256": checksum}
            event, text = "INVOICE_CONFIRMED", "Exporter reconciled the invoice to FOB against the listed originals."
        else:
            if was.get("status") != "confirmed":
                raise PermissionGateError(_problem(BLOCKED))
            checksum = c.pop("_invoice_basis")["receipt_sha256"]
            event, text = "INVOICE_WITHDRAWN", "Exporter withdrew the invoice reconciliation. Recheck before release."
        # This attestation never changes a source field. Preserve any accepted
        # answer bound to that source, including a fresh supplier declaration.
        # The case recheck still withholds release until every check passes.
        ar._event(c, event, "RECHECKING_DOCUMENTS", text, actor="Exporter", facts={"receipt_sha256": checksum})
        ar._recheck_documents(c, ar._base(c), resume)
        after = c["doc_audit"].get("invoice_basis") or {}
        if (c["state"] not in EDITABLE or approval and after.get("receipt_sha256") != checksum
                or not approval and c["doc_audit"]["release_ready"]):
            raise InvalidStateTransitionError(
                "The evidence or offer changed. Reopen the case before reconciling. تغيّرت الأدلة أو العرض. أعد فتح الملف."
            )
        ar._message(c, text, "طابق المصدّر الفاتورة مع قيمة فوب استنادًا إلى المستندات الأصلية." if approval
                    else "سحب المصدّر مطابقة الفاتورة. أعد التحقّق قبل إصدار السجل.")

    updated = mutate(case["case_id"], owner, update)
    case.clear()
    case.update(updated)


def command(owner, case, saved, day, action, payload, token, margin):
    from cepa import commerce, outcomes, ops_store

    keys = {"invoice_preview": ("worksheet",), "invoice_confirm": ("worksheet", "preview_sha256", "checked"),
            "invoice_withdraw": ("receipt_sha256", "checked")}
    commerce._guard(payload, keys[action], token)
    data = card(owner, case, margin)
    withdrawing = action == "invoice_withdraw"
    if not data or not data["can_withdraw" if withdrawing else "can_review"]:
        raise PermissionGateError(_problem((data or {}).get("help") or ORDER))
    trial = None
    if not withdrawing:
        trial = _trial(data, payload, token)
        if action == "invoice_preview":
            return trial
        if not trial["calculation"]["balanced"] or trial["preview_sha256"] != payload["preview_sha256"]:
            raise PermissionGateError("Review the exact balanced calculation. راجع المطابقة المتوازنة نفسها.")
    elif data["receipt_sha256"] != payload["receipt_sha256"]:
        raise PermissionGateError(_problem(BLOCKED))
    if payload.get("checked") is not True:
        raise PermissionGateError("Confirm the decision explicitly. أكّد القرار صراحة.")
    with transaction(write=True) as db:
        _change(case, owner, day, approval=trial)
        prior = saved.get("approval") or {}
        if prior.get("status") == "approved":
            amended = {**saved, "sequence": saved["sequence"] + 1, "approval": {
                **prior, "status": "revoked", "day": day.isoformat()}}
            ops_store.save(db, owner, "margin", amended, case["case_id"])
        outcomes.snapshot(db, owner, case, day)
    return {"invoice": "withdrawn" if withdrawing else "confirmed", "state": case["state"],
            "sent": False, "sensitive": True}


def price_update(owner, case, day, current):
    """A saved new invoice or term invalidates an open pre-filing check."""
    if case.get("state") not in EDITABLE or case.get("has_pack"):
        return False
    if (case.get("doc_audit", {}).get("invoice_basis") or {}).get("status") != "confirmed":
        return False
    if not prices_differ(model.source(ShipmentInput.model_validate(case["shipment"])), current):
        return False
    _change(case, owner, day)
    return True
