"""Maintain one work queue for shipment planning, follow-through and product care."""
from __future__ import annotations

from contextlib import closing
import json
import logging
import sqlite3
import threading
import time

from cepa import business_clock, ops_store as st
from cepa.case_store import _fetch, _path, init_runtime_db, transaction, view as project
from cepa.channel_policy import WORDS
from cepa.schedules import as_of_today

LOG = logging.getLogger(__name__)
NEXT = {
    "AWAITING_OUTREACH_APPROVAL": ("negotiate", "Review the shortlist and authorise the exact recipients and limits.",
                                  "راجع القائمة واعتمد المستلمين والحدود بدقة."),
    "AWAITING_REPLAN_APPROVAL": ("negotiate","Review the alternative and its delivery window.","راجع البديل وموعد التسليم."),
    "WAITING_FOR_QUOTES": ("negotiate","Watch supplier replies against your deadline.","تابع الردود مقابل المهلة."),
    "AWAITING_EVIDENCE": ("negotiate","Check the declaration against this offer before accepting it.","طابق الإقرار مع العرض قبل القبول."),
    "DOCUMENT_HOLD": ("desk","Reconcile conflicting shipment records.","طابق سجلات الشحنة المتعارضة."),
    "AWAITING_DOCUMENTS": ("desk","Supply the missing shipping documents.","أضف مستندات الشحن الناقصة."),
    "AWAITING_FINAL_APPROVAL": ("desk","Confirm the costs, scope and authorised signer.","أكد التكاليف والنطاق والموقّع المفوّض."),
    "PACK_GENERATED": ("review","Issue a scoped reviewer copy or record the customs outcome.","شارك نسخة محددة للمراجع أو سجّل نتيجة الجمارك."),
    "SCREEN_COMPLETE": ("margin","Test buyer terms for the current materials.","اختبر شروط المشتري للمواد الحالية."),
    "ESCALATED": ("desk","Review the reason for the hold and the available evidence.","راجع سبب التوقف والأدلة المتاحة."),
}


def _after_pack(db, owner, case):
    """Use the current owner projection. A signed edition never proves the shipment outcome."""
    from cepa import outcomes, review_store, review_remediation
    key = case["case_id"]
    book = outcomes.latest(db, owner, key)
    if book and (book.get("integrity") or book["status"] in {"disputed", "rejected"}):
        return ["outcomes", "Check the disputed evidence or rejection before relying on the result.",
                "تحقق من الأدلة المتنازع عليها أو الرفض قبل اعتماد النتيجة."]
    follow_up = False
    try:
        for issue in review_store.issues(db, owner=owner, case_id=key):
            current = review_remediation.projection(issue, case)
            if current["status"] == "requested":
                grant = review_store.by_owner(db, owner=owner, case_id=key, grant_id=issue["grant_id"])
                if review_store.active(grant):
                    return ["review", "Read the reviewer’s request and decide whether to reopen this edition.",
                            "اقرأ طلب المراجع وقرّر إن كنت تريد إعادة فتح هذه النسخة."]
                follow_up = True
            elif current["status"] in {"returned", "follow_up"}:
                follow_up = True
    except (KeyError, ValueError, PermissionError):
        return ["review", "Check the review history before sharing this edition.",
                "تحقق من سجل المراجعة قبل مشاركة هذه النسخة."]
    if book and book.get("pending"):
        return ["outcomes", "Check the new records against the shipment before confirming any amount.",
                "طابق السجلات الجديدة مع الشحنة قبل تأكيد أي مبلغ."]
    if follow_up:
        return ["review", "Check the reviewer’s access and which edition they can see. Nothing is shared automatically.",
                "راجع صلاحية المراجع والنسخة المتاحة له. لا تتم مشاركة أي نسخة تلقائياً."]
    if book:
        if book["closed"]:
            return ["outcomes", "Review the reconciled amounts and differences from the original estimate.",
                    "راجع المبالغ بعد المطابقة والفروق عن التقدير الأول."]
        return ["outcomes", "Check which evidence is still missing before counting the result.",
                "تحقق مما ينقص من الأدلة قبل احتساب النتيجة."]
    return None


def route(case, *, db=None, owner=None, day=None):
    """One owner decision for the work queue and the persisted observation."""
    if not case:
        return ["whatsapp", "Send a commercial objective or a cost sheet.", "أرسل هدفاً تجارياً أو جدول تكلفة."]
    if case.get("conversation",{}).get("paused"):
        return ["whatsapp", "This shipment is paused. Resume it in WhatsApp.", "الشحنة متوقفة مؤقتاً. استأنفها عبر واتساب."]
    if case.get("recheck_rules"):
        return ["whatsapp", "Send “Recheck rules” before relying on the earlier assessment.",
                "أرسل «راجع القواعد» قبل اعتماد الفحص السابق."]
    stage = case["state"]
    if stage == "PACK_GENERATED":
        if db is not None and owner and (step := _after_pack(db, owner, case)):
            return step
        return list(NEXT[stage])
    # A negotiation can span several suppliers while the original shipment
    # stage still describes its first candidate. Authority takes precedence.
    talk = case.get("negotiation") or {}
    status = talk.get("status")
    if talk.get("selection_held") or status in {"draft", "stale", "paused", "active"}:
        guidance = talk.get("headline") or {}
        if guidance.get("en") and guidance.get("ar"):
            return ["negotiate", guidance["en"], guidance["ar"]]
        return ["negotiate", "Check the current contact limits and supplier replies.",
                "راجع حدود التواصل الحالية وردود الموردين."]
    from cepa.review_remediation import declaration_before_invoice
    from cepa.channel_policy import _invoice_step
    if declaration_before_invoice(case):
        return ["review", "Check the replacement declaration first. Then reconcile the invoice to FOB.",
                "تحقق من الإقرار البديل أولاً ثم طابق الفاتورة مع قيمة فوب."]
    correction = case.get("correction") or {}
    if correction.get("review_request") and correction.get("pending"):
        return ["review", "Resolve the requested correction using the original evidence.",
                "استكمل التصحيح الذي طلبه المراجع باستخدام الأدلة الأصلية."]
    if guidance := _invoice_step(case):
        return ["margin", *guidance]
    if correction.get("review_request") and stage in {"AWAITING_FINAL_APPROVAL", "SCREEN_COMPLETE"}:
        return ["review", "Check the revised evidence and decide whether to sign the new edition.",
                "راجع الأدلة المصححة وقرّر إن كنت تريد توقيع النسخة الجديدة."]
    if stage == "SCREEN_COMPLETE":
        due = case.get("ship_by")
        if due and day and due < day.isoformat():
            return ["desk", "The planned shipment date has passed. Check the dates and evidence before using this bill.",
                    "انقضى تاريخ الشحن المخطط. تحقق من التواريخ والإثباتات قبل استخدام هذه القائمة."]
        if (case.get("materials_request") or {}).get("ready"):
            return ["desk", "Check the original documents and material references before signing this bill.",
                    "راجع المستندات الأصلية ومراجع المواد قبل توقيع هذه القائمة."]
        economics = case["verdict"]["economics"]
        if not economics["available"] or economics["comparison_basis"] == "historical":
            return ["markets", "Verify the entry date, duty and valuation before pricing.",
                    "تحقق من تاريخ الاستيراد والرسم والتقييم قبل التسعير."]
        if economics.get("lower_duty_aed") is not None:
            return ["markets", "Ordinary duty is lower. Confirm the applicable treatment before quoting.",
                    "الرسم العادي أقل. تأكد من المعاملة المطبقة قبل التسعير."]
    if stage == "ESCALATED" and case["verdict"]["status"] == "QUALIFIES":
        return ["margin", "Confirm evidence and test buyer terms before pricing.", "تأكد من الأدلة واختبر شروط المشتري قبل التسعير."]
    return list(NEXT.get(stage, ("desk","Review the current shipment.","راجع الشحنة الحالية.")))


def view(tab, *, owner, case, passports, day):
    with transaction() as db:
        k = case and case["case_id"]
        selected = st.saved(db,owner,"objective",k) if k else {}
        progress = []
        decision = None
        for row in db.execute("SELECT id FROM ob_cases WHERE owner=? ORDER BY updated DESC,rowid DESC LIMIT 60",(owner,)):
            try:
                curr = project(_fetch(db,row["id"],owner),conn=db,owner=owner)
            except KeyError:
                continue
            shipment = curr["shipment"]
            step = route(curr, db=db, owner=owner, day=day)
            if k == curr["case_id"]:
                decision = step
            progress.append({"id":curr["case_id"], "name":shipment["product_name"], "corridor":shipment["destination_corridor"],
                             "due":curr["deliver_by"], "stage":WORDS.get(curr["state"],[curr["state"]]*2),
                             "decision":step, "status":curr["verdict"]["status"]})
        alerts = [json.loads(row[0]) for row in db.execute("""SELECT a.notice FROM ob_alerts a
                  JOIN ob_products p ON a.product=p.id AND a.owner=p.owner WHERE a.owner=? AND p.monitored=1
                  AND a.status IN ('queued','sent') ORDER BY a.priority DESC,a.created DESC LIMIT 5""", (owner,))]
        return {"objective":selected, "decision":decision or route(case, db=db, owner=owner, day=day), "progress":progress, "alerts":alerts,
                "history":st.history(db, owner, k)}


def command(tab, action, payload, *, owner, case, passports, day):
    if action == "objective" and case:
        label = payload.get("goal")
        if not isinstance(label,str) or not 3 <= len(label.strip()) <= 500:
            raise ValueError("Describe your commercial goal in 3–500 characters.")
        with transaction(write=True) as db:
            # This describes intent. A goal never changes the authorised budget or permissions.
            st.save(db,owner,"objective",{"goal":label.strip(),"day":day.isoformat()},case["case_id"])
            st.record(db,owner,"objective",{"reference":st.digest(label)},case_id=case["case_id"])
        return {"saved":True}
    raise ValueError("Choose a case and a supported goal.")


def observe(db, owner, *, force=False):
    """Process state transitions with their observations. A failed tool rolls back its wakeup."""
    room = st.workspace(db,owner)
    if not room:
        return {}
    changed = db.execute("SELECT case_id,reason FROM ob_wake WHERE owner=? AND pending=1",(owner,)).fetchall()
    if not force and not changed and room["next_watch"] > time.time():
        return {}
    from cepa import outcomes
    results = {"shipments":0}
    day = as_of_today()
    for wake in changed:
        key = wake["case_id"]
        try:
            case = project(_fetch(db,key,owner),conn=db,owner=owner)
        except KeyError:
            continue
        db.execute("UPDATE ob_wake SET pending=0 WHERE case_id=?",(key,))
        outcomes.snapshot(db,owner,case,day)
        decision = route(case, db=db, owner=owner, day=day)
        st.record(db,owner,"observed", {"cause":wake["reason"],"stage":case["state"],
                  "revision":case["revision"],"reason":decision[1:], "tool":decision[0],
                  "evidence":case["verdict"]["evidence"].get("payload_sha256")}, case_id=key)
        if case["seal_hash"] and case["state"]=="PACK_GENERATED":
            from cepa.passports import capture
            capture(db,owner,case,day)
        results["shipments"] += 1
    from cepa.discovery.casework import watch as watch_suppliers
    watch_suppliers(db, owner, day)
    from cepa.product_watch import check
    results["products"]=check(db,owner,day,force=force)
    results["requests"]=outcomes.remind(db,owner,day)
    db.execute("UPDATE ob_workspace SET next_watch=? WHERE owner=?", (int(time.time()) + 180,owner))
    return results


def sweep(limit=6):
    """Select without a writer lock. The transaction rechecks due time and ownership."""
    with closing(sqlite3.connect(_path(),timeout=5)) as db:
        rows = db.execute("""SELECT owner FROM ob_workspace WHERE next_watch<=unixepoch()
                 AND expires>unixepoch() ORDER BY next_watch,created LIMIT ?""",(limit,)).fetchall()
    for (owner,) in rows:
        try:
            with transaction(write=True) as db, business_clock.scope(owner):
                observe(db,owner)
        except Exception as exc:
            LOG.warning("Shipment monitor held a transaction (%s)", type(exc).__name__)
            with transaction(write=True) as db:
                db.execute("UPDATE ob_workspace SET next_watch=unixepoch()+60 WHERE owner=?",(owner,))
    # A chat-only shipment has no ob_workspace. Give it an independent
    # bounded batch so desk traffic cannot starve it or vice versa.
    from cepa.discovery import casework
    with closing(sqlite3.connect(_path(),timeout=5)) as db:
        transient = casework.transient_due(db, limit)
    refreshed = 0
    for (owner,) in transient:
        try:
            with transaction(write=True) as db, business_clock.scope(owner):
                if not st.workspace(db, owner):
                    casework.watch(db, owner, as_of_today())
                    refreshed += 1
        except Exception as exc:
            LOG.warning("Supplier monitor held a transaction (%s)", type(exc).__name__)
    return len(rows) + refreshed


class Monitor:
    def __init__(self):
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self.run, daemon=True, name="ob-product-care")

    def start(self):
        init_runtime_db()
        self.thread.start()

    def run(self):
        delay = 2
        while not self.stop.wait(delay):
            try:
                delay = 1 if sweep() >= 6 else 8
            except Exception as exc:
                LOG.warning("Shipment monitor will retry (%s)", type(exc).__name__)
                delay = 15

    def close(self):
        self.stop.set()
        self.thread.join(6)
