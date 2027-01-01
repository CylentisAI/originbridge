"""Durable, revision-checked agent wakeups. No dependency on an open browser."""
from __future__ import annotations

from contextlib import closing
from datetime import datetime
import json
import logging
import sqlite3
import threading
import time

from cepa import agent_runtime as rt
from cepa import channel_store as store
from cepa import paired, business_clock
from cepa.case_store import _path, init_runtime_db, transaction
from cepa.channel import Conversation
from cepa.channel_policy import AUTOMATIC, remaining
from cepa.documents import DocumentEdit
from cepa.schedules import as_of_today

LOG = logging.getLogger(__name__)
REMOTE = ("outbound", "inbound", "paired_send")


def _reconsider(db, task):
    """Act until a new input, a timer or permission is required. No I/O here."""
    conv = Conversation(db, task["owner"], focus=task["case_id"])
    run = conv.ob
    if not run or run["paused"]:
        return "paused"
    c, kind = conv.c, task["kind"]
    data, exercise = json.loads(task["data"]), run["exercise"]
    if kind == "observe" or run["observed"] != c["revision"]:
        conv.drive()
        return "done"
    if c["revision"] != data["revision"]:
        return "retired"
    args = {"owner": conv.owner, "revision": c["revision"]}
    from cepa.negotiation import TIMER, active, tick_case
    if c.get("recheck_rules"):
        conv.drive(repeat=True)
        return "retired"
    if active(c):
        # Retire jobs queued before restriction or by previous app versions.
        # A multi-supplier mandate has no single waiting supplier. A stale
        # mandate can be resumed only through a freshly authorised round.
        if kind != TIMER or c["negotiation"]["status"] == "stale":
            return "retired"
        # A projected scheduler wake-up must not move the business clock.
        # Re-enqueuing for the same future instant in real time would cause
        # a tight loop of duplicate assessments ahead of the actual deadline.
        due = data.get("business_due")
        if due and datetime.fromisoformat(due) > business_clock.now(task["owner"]):
            return "later"
        updated = rt.mutate(conv.key, conv.owner, lambda current: tick_case(conv.owner, current))
        conv.drive(updated)
        return "done"
    if kind == TIMER:
        return "retired"
    if kind == "clock":
        if data["day"] == as_of_today().isoformat():
            return "later"
        if c["state"] == "WAITING_FOR_QUOTES" and c["selected_supplier"][
            "estimated_lead_time_days"
        ] > remaining(c):
            conv.drive(rt.no_response(conv.key, **args))
        elif c["state"] in rt.EDITABLE:
            conv.drive(rt.refresh_clock(conv.key, **args))
        return "done"
    if kind == "reminder" and c["state"] == "WAITING_FOR_QUOTES":
        if exercise == "paired":
            if paired.follow_up(db, conv.owner, c):
                conv.say(
                    "Still waiting. I queued the one reminder you authorised to the same recipient.",
                    "ما زلت أنتظر. أدرجت التذكير الوحيد المصرح به لهاتف الاختبار نفسه.",
                    tool="follow_up",
                )
            else:
                conv.say(
                    "There’s no quote. I could not verify permission to follow up. I stopped.",
                    "لم يصل عرض. تعذر التحقق من إذن المتابعة فتوقفت.",
                    tool="needs_review",
                )
        elif exercise == "quiet":
            conv.say(
                "The simulated supplier hasn’t replied. I followed up once in the simulator with the same terms.",
                "لم يرد المورد التجريبي. تابعت الطلب مرة واحدة في المحاكاة بالشروط نفسها.",
                tool="follow_up",
            )
        else:
            conv.say(
                "The quote is still missing. Here’s a follow-up you can forward.\n\nPlease confirm the total in AED, calendar days to delivery and the signed origin declaration for "
                + c["target_line_id"]
                + ".",
                "لم يصل العرض بعد. مسودة للمتابعة\n\nيرجى تأكيد السعر بالدرهم وأيام التسليم وإقرار المنشأ الموقّع للمكوّن "
                + c["target_line_id"]
                + ".",
                tool="follow_up",
            )
        return "done"
    if exercise not in AUTOMATIC:
        return "retired"
    if kind in {"reply", "correction"}:
        if c["state"] != ("WAITING_FOR_QUOTES" if kind == "reply" else "AWAITING_EVIDENCE"):
            return "retired"
        # Test supplier actors only generate files. All decisions below flow
        # through the same quote reader and case engine as forwarded evidence.
        sid = c["selected_supplier_id"]
        problem = exercise != "clean" and sid == "AE-SAMPLE-B" and kind == "reply"
        scenario = "expired_declaration" if problem else "supplier_quote"
        conv.drive(rt.ingest_supplier_reply(conv.key, supplier_id=sid, scenario=scenario, **args))
    elif kind == "documents" and c["state"] == "AWAITING_DOCUMENTS" and c["sample_fields_available"]:
        edit = DocumentEdit(revision=c["revision"], add_sample_fields=True)
        updated = rt.update_documents(conv.key, edit, owner=conv.owner)
        conv.say(
            "Sample invoice, packing list, transport and credit fields arrived. I rechecked the offer.",
            "وصلت بيانات الفاتورة وقائمة التعبئة والنقل والاعتماد التجريبية. أعدت فحص العرض.",
            role="evidence",
            tool="receive_documents",
            simulated=True,
        )
        conv.drive(updated)
    else:
        return "retired"
    return "done"


def _next(db, remote, now):
    if remote:
        # Never replay an ambiguous POST after a crash. Inbound processing is
        # safe to recover because message IDs and business changes are atomic.
        interrupted = db.execute(
            """UPDATE ob_tasks SET state='uncertain',result='uncertain' WHERE state='busy'
                      AND kind IN ('outbound','paired_send') AND due<=? RETURNING *""",
            (now,),
        ).fetchall()
        for task in interrupted:
            if task["kind"] != "paired_send":
                continue
            data = json.loads(task["data"])
            if data.get("purpose") == "negotiation":
                from cepa.negotiation import delivery_receipt
                delivery_receipt(db, task, data, "uncertain")
        db.execute(
            "UPDATE ob_tasks SET state='ready' WHERE state='busy' AND kind='inbound' AND due<=?", (now,)
        )
        # An earlier queued request can already have been overtaken by a
        # restriction from its exporter or a supplier's corrected reply.
        # Process both parties' outstanding inbound work before dispatch.
        return db.execute(
            """SELECT t.* FROM ob_tasks t WHERE t.state='ready' AND t.due<=?
            AND t.kind IN ('inbound','outbound','paired_send') AND NOT EXISTS (
               SELECT 1 FROM ob_tasks earlier WHERE earlier.owner=t.owner AND earlier.id<t.id
               AND earlier.kind=t.kind AND earlier.state IN ('ready','busy'))
            AND (t.kind != 'paired_send' OR NOT EXISTS (
               SELECT 1 FROM ob_tasks incoming WHERE incoming.kind='inbound'
               AND incoming.state IN ('ready','busy')
               AND (incoming.owner=t.owner
                    OR json_extract(incoming.data,'$.route')=json_extract(t.data,'$.route'))))
            ORDER BY t.due,t.id LIMIT 1""",
            (now,),
        ).fetchone()
    return db.execute(
        """SELECT * FROM ob_tasks WHERE state='ready' AND due<=?
            AND kind NOT IN ('inbound','outbound','paired_send') ORDER BY due,id LIMIT 1""",
        (now,),
    ).fetchone()


def run_once(*, remote=False, client=None, now=None):
    """Claim one job. 'now' controls wakeups in tests only, never business dates."""
    now = time.time() if now is None else now
    with transaction(write=True) as db:
        row = _next(db, remote, now)
        if not row:
            return False
        task = dict(row)
        db.execute("UPDATE ob_tasks SET state='busy',due=?,tries=tries+1 WHERE id=?", (now + 180, task["id"]))
        if not remote:
            try:
                with business_clock.scope(task["owner"]), transaction(write=True):
                    state = _reconsider(db, task)
            except sqlite3.OperationalError:
                raise  # A transient database lock can be retried.
            except Exception as error:
                # Isolate a bad job. A failed alert must not resurrect it or starve other cases.
                LOG.warning("Agent stopped a scheduled check (%s)", type(error).__name__)
                state = "stopped"
                try:
                    with transaction(write=True):
                        Conversation(db, task["owner"], focus=task["case_id"]).say(
                            "I stopped this check. Please inspect the latest evidence or send status.",
                            "أوقفت الفحص. راجع الأدلة الأخيرة أو أرسل «حالة».",
                            tool="needs_review",
                        )
                except (ValueError, KeyError, PermissionError):
                    pass
            if state == "later":
                db.execute("UPDATE ob_tasks SET state='ready',due=? WHERE id=?", (now + 300, task["id"]))
            else:
                db.execute("UPDATE ob_tasks SET state=? WHERE id=?", (state, task["id"]))
            return True
    from cepa.whatsapp_adapter import process_delivery

    process_delivery(task, client=client)
    return True


class Worker:
    """One schedule lane and one I/O lane. SQLite coordinates multiple app workers."""

    def __init__(self):
        self.stop = threading.Event()
        self.threads = []

    def start(self):
        init_runtime_db()
        for remote in (False, True):
            worker = threading.Thread(
                target=self._run, args=(remote,), daemon=True, name="ob-transport" if remote else "ob-agent"
            )
            worker.start()
            self.threads.append(worker)

    def close(self):
        self.stop.set()
        for worker in self.threads:
            worker.join(timeout=3)

    def _run(self, remote):
        cleanup = time.time() + 60
        with closing(sqlite3.connect(_path(), timeout=5)) as db:
            while not self.stop.is_set():
                try:
                    now = time.time()
                    if not remote and now >= cleanup:
                        with transaction(write=True):
                            pass
                        cleanup = now + 60
                    if store.work_due(db, now) and run_once(remote=remote):
                        continue
                except Exception as error:
                    # No phones, filenames, model output, tokens or message bodies in logs.
                    LOG.warning("Agent queue check failed (%s)", type(error).__name__)
                    self.stop.wait(1)
                self.stop.wait(0.35)
