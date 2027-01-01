"""One event consumer for WhatsApp Cloud API, local handset and background wake-ups."""
from __future__ import annotations

import json
import os
import re
import secrets
import time
from datetime import timedelta
from zipfile import BadZipFile

from cepa.duration_text import days_ar
from cepa import agent_runtime as rt
from cepa import channel_store as store
from cepa import business_clock, case_activity, channel_catalogue, channel_review, local_ports, paired, recovery
from cepa.reviewer import CorrectionImport, ReturnResponse
from cepa.case_store import _fetch, get_case, list_cases, transaction
from cepa.channel_ai import capabilities, prepare
from cepa.channel_input import (
    SAMPLE_PROMPT,
    Incoming,
    change_request,
    conversation_language,
    demo,
    intake,
    possible_quote,
    sheet_changes,
    sourcing_request,
)
from cepa.channel_policy import (
    WORDS,
    approved,
    approved_label,
    check_materials,
    decide,
    number,
    quote_turn,
    ref,
    remaining,
    sourcing_screen,
    valid_gate,
)
from cepa.desk import answer
from cepa.import_duty import basis_text
from cepa.intent import normalize
from cepa.schedules import as_of_today, calendar_day
from cepa.models import SwapAction
from cepa.sourcing import rank_candidates
from cepa.suppliers import supplier_label
from cepa.models import ShipmentInput
from cepa.examples import DEMO_SCENARIOS

REFUSAL = (
    "That didn’t authorise anything. Use the current button or the full approval with its code. Send “status” to review.",
    "لم يتم اعتماد شيء. استخدم الزر الحالي أو نص الاعتماد مع الرمز. أرسل «حالة» للمراجعة.",
)
START = (
    "Send the destination and days to shipment, then the cost sheet. Try “Source serum” for named leads, or “Demo serum” for a simulated case. Each new supplier and the final record need your approval.",
    "أرسل الوجهة والمهلة ثم ملف التكلفة. اكتب «توريد السيروم» لأسماء الموردين أو «تجربة السيروم» للمحاكاة. كل مورد جديد والملف النهائي يحتاجان موافقتك.",
)
HELP = (
    "Ask about timing, costs or evidence. “What if we had 9 days?” explores without changing the case. “Set deadline to 9 days” edits it. “Skip A” declines the proposed A. “Set limit AED 9000” caps the extra cost. “Reset sourcing” clears limits and exclusions. “Activity” shows what was sent. “Markets” compares all 20 models. “Suppliers 3923” searches named leads. Try “Find suppliers for 28mm screw caps”, “Vet 1”, “Draft 1” or “Supplier updates” to check new evidence. “Pause” stops the case. “Resume” continues. “Shipments” lists your cases. “New shipment” starts another.",
    "اسأل عن المهلة أو التكلفة أو الإثبات. «ماذا لو كان لدينا 9 أيام؟» للاستكشاف. «حدد المهلة 9 أيام» للتعديل. جرّب «ابحث عن موردين لأغطية لولبية ٢٨ مم» ثم «افحص ١» أو «مسودة ١». اكتب «تحديثات الموردين» لمراجعة الأدلة. «توقف» للإيقاف و«استئناف» للمتابعة. «الشحنات» لعرض الحالات و«شحنة جديدة» للبدء.",
)
ACTIONISH = re.compile(
    r"^(?:approve|approved|confirm|reopen|source|مرجع|اعادة فتح|اعاده فتح|send |submit|file |order |purchase|checked|yep|yes|okk?|sure|go ahead|"
    r"اعتمد|اعتماد|الموافقه|موافق[ةه]?|اوافق|نعم|تأكيد|تاكيد|تحققت|ارسل|قدم)\b",
    re.I,
)
ACTIVE = ("WAITING_FOR_QUOTES", "AWAITING_EVIDENCE")


def _read_only(c, event, owner=None):
    raw = event.body
    language = conversation_language(raw) or event.language or "en"
    pick = event.suggestion
    rescue = recovery.requested(raw)
    if rescue or pick == "recover":
        via_model = pick == "recover" and not rescue
        if owner and c.get("negotiation"):
            from cepa.negotiation_answers import recovery_answer
            revised = recovery_answer(owner, c, raw)
            if revised:
                if via_model:
                    revised["router"] = "Qwen3 1.7B"
                return revised.pop("en"), revised.pop("ar"), {**revised, "language": language}
        en, ar, meta = recovery.search(c, raw)
        return en, ar, {**meta, "language": language, "router": "Qwen3 1.7B" if via_model else "OriginBridge"}
    answers = {}
    for lang in ("en", "ar"):
        result = answer(raw, case=c, language=lang)
        if (
            pick
            and pick != "help"
            and result["intent"] not in {"control", "privacy"}
            and (result["intent"] == "clarify" or result["nearest_similarity"] < 0.63)
        ):
            result = answer(raw, case=c, language=lang, suggested_tool=pick)
            result["model_used"] = result.get("model_tool") == pick
        answers[lang] = result
    selected = answers[language]
    if owner and c.get("negotiation"):
        from cepa.negotiation_answers import guarded
        revised = guarded(owner, c, raw, base=selected, suggestion=pick)
        if revised:
            return revised.pop("en"), revised.pop("ar"), {**revised, "language": language}
    used = selected.get("model_used", False)
    if selected["tool"] == "clarify":
        return (
            "I’m not sure which check you mean. Ask about the supplier, your margin, timing or documents.",
            "لم يتضح الفحص المطلوب. اسأل عن المورد أو هامش الربح أو المهلة أو المستندات.",
            {"tool": "clarify"},
        )
    return (
        answers["en"]["answer"],
        answers["ar"]["answer"],
        {
            "tool": selected["tool"],
            "read_only": True,
            "sources": selected.get("sources", [])[:4],
            "router": "Qwen3 1.7B" if used else "OriginBridge",
            "language": language,
        },
    )


def policy_events(c, observed):
    for item in c["events"][observed:]:
        if item["event_type"] == "QUOTE_RECEIVED":
            idx = sum(e["event_type"] == "QUOTE_RECEIVED" for e in c["events"][: item["seq"]]) - 1
            yield quote_turn(c, c["quotes"][idx])


class Conversation:
    def __init__(self, db, owner, *, focus=None, base_url=""):
        row = db.execute("SELECT * FROM ob_dialog WHERE owner=?", (owner,)).fetchone()
        if not row:
            raise KeyError("Conversation expired.")
        self.db, self.owner, self.mode, self.language = db, owner, row["mode"], row["lang"]
        # A private journal stays local in storage. The time-limited
        # independently approved phone grant supplies only a delivery route.
        if self.mode == "local" and paired.sender(db, owner):
            self.mode = "cloud"
        self.deliver = self.mode == "cloud"
        self.base_url = base_url or os.getenv("ORIGINBRIDGE_PUBLIC_URL", "")
        self.key = focus or row["active"]
        self.draft = json.loads(row["draft"])
        self.c = get_case(self.key, owner=owner) if self.key else None
        self.ob = store.run(db, owner, self.key)
        self.verdict = ""

    def say(self, en, ar, *, role="agent", **details):
        body = {"en": en, "ar": ar, **details}
        if self.c:
            body.update(shipment=ref(self.c), revision=self.c["revision"])
        store.record(self.db, self.owner, self.key, role, body, deliver=self.deliver)

    def _activity(self):
        """Report dispatched work from receipts. No inference from a drafted request."""
        mode = self.ob["exercise"]
        rows = case_activity.receipts(self.db, self.owner, self.key)
        en, ar = [], []
        if mode == "paired" or rows:
            if (self.c["channel"] == "whatsapp_directory" or
                    self.c["original_shipment"].get("sourcing_mode") == "directory"):
                en.append("Registered WhatsApp recipients.")
                ar.append("جهات اتصال واتساب المسجلة.")
            else:
                en.append("Paired test handsets only.")
                ar.append("هواتف الاختبار المرتبطة فقط.")
            if not rows:
                en.append("No supplier request has been queued.")
                ar.append("لم يدرج أي طلب لمورد.")
            for row in rows:
                en.append("• " + row["en"])
                ar.append("• " + row["ar"])
        else:
            en.append("I haven’t sent anything to a supplier. Requests are drafts or simulations.")
            ar.append("لم أرسل شيئاً إلى أي مورد. الطلبات مسودات أو محاكاة.")
            if self.c.get("negotiation"):
                spec = _fetch(self.db, self.key, self.owner)["_negotiation"]
                for sid, peer in spec["peers"].items():
                    requests, replies = len(peer["rounds"]), peer["reply_count"]
                    label = supplier_label(sid)
                    en.append(f"• {label} · Requests {requests} · Replies {replies}")
                    ar.append(f"• {label} · الطلبات {requests} · الردود {replies}")
        recipients = ", ".join(supplier_label(s) for s in self.c["approved_recipients"]) or "—"
        count = (self.c.get("negotiation") or {}).get("responses", len(self.c["quotes"]))
        pivots = self.c["replan_count"]
        en.append(f"Approved recipients · {recipients}\nOffers read · {count} · Replans · {pivots}")
        ar.append(f"المستلمون المعتمدون · {recipients}\nالعروض المقروءة · {count} · إعادة التخطيط · {pivots}")
        en.append("No purchase, filing or message to a chamber.")
        ar.append("لا شراء ولا تقديم رسمي ولا رسالة إلى غرفة التجارة.")
        self.say("\n".join(en), "\n".join(ar), tool="activity", read_only=True)

    def _timers(self, work):
        from cepa.negotiation import active, next_timer, TIMER
        # Replace obsolete intentions. The next tool checks revision again at execution.
        self.db.execute(
            """UPDATE ob_tasks SET state='retired' WHERE case_id=? AND state='ready'
                           AND kind NOT IN ('inbound','outbound','paired_send')""",
            (self.key,),
        )
        timer = next_timer(self.db, self.owner, self.c)
        if active(self.c):
            # A suspended mandate deliberately has no follow-up timer.
            # Never fall through to a legacy single-supplier clock job.
            work = [(TIMER, timer)] if timer is not None else []
        elif not self.c.get("recheck_rules") and self.c["state"] not in {"PACK_GENERATED", "ESCALATED", "SCREEN_COMPLETE"}:
            work = [*work, ("clock", 300)]
        for kind, delay in work:
            store.enqueue(
                self.db,
                kind,
                self.owner,
                self.key,
                secrets.token_hex(16),
                {"revision": self.c["revision"], "day": as_of_today().isoformat(),
                 "business_due": (business_clock.now(self.owner) + timedelta(seconds=delay)).isoformat()},
                delay=delay,
            )

    def drive(self, c=None, *, repeat=False, single_request=False):
        """Synchronise the policy after *any* case change, including desk actions."""
        if c:
            self.c = c
        if not self.c:
            return
        self.ob = store.run(self.db, self.owner, self.key)
        if not self.ob or self.ob["paused"]:
            return
        c, exercise = self.c, self.ob["exercise"]
        changed = self.ob["observed"] != c["revision"]
        # A closed negotiation never grants authority for its predecessor.
        # An explicit return can only display a new, independently gated request.
        return_to_request = (single_request and repeat
                             and (c.get("negotiation") or {}).get("status") in {"revoked", "expired"}
                             and c["state"] in {"AWAITING_OUTREACH_APPROVAL", "AWAITING_REPLAN_APPROVAL"})
        if c.get("negotiation") and not return_to_request:
            from cepa import negotiation_chat
            if negotiation_chat.drive(self, c, repeat=repeat):
                return
        from cepa import founder_replay
        forwarded = any(q["source"] != "sample_pdf" for q in c["quotes"])
        if ((exercise in {"practice", "quiet", "clean"} and forwarded)
                or (exercise == founder_replay.KIND and (self.deliver or not founder_replay.eligible(c)))):
            self.db.execute("UPDATE ob_runs SET exercise='manual' WHERE case_id=?", (self.key,))
            exercise = "manual"
        if not changed and not repeat:
            return
        for body in policy_events(c, self.ob["observed"]):
            self.say(**body, role="evidence")
        # Offer direct contact only when the intended supplier has opted in.
        # A later opt-in cannot upgrade a pre-existing forward-only approval.
        route = None
        if self.deliver and c["channel"] == "whatsapp_directory" and c["state"] in {
            "AWAITING_OUTREACH_APPROVAL", "AWAITING_REPLAN_APPROVAL"
        }:
            route = paired.approved_route(self.db, c["selected_supplier_id"], owner=self.owner)
            exercise = "paired" if route else "forward"
            self.db.execute("UPDATE ob_runs SET exercise=? WHERE case_id=?", (exercise, self.key))
        plan = decide(c, exercise)
        if route and plan.gate:
            plan.gate["consent_epoch"] = route
        if changed:
            self._timers(plan.work)
        if not changed and not c.get("recheck_rules") and c["state"] == "WAITING_FOR_QUOTES":
            self.say(
                "Still waiting for this quote. I have not started another request.",
                "ما زلت أنتظر العرض نفسه. لم أبدأ طلباً آخر.",
                tool="check_status",
            )
            return
        # A repeated status may reissue an expired gate but never duplicate a job.
        prev = json.loads(self.ob["gate"])
        keep = not changed and valid_gate(c, exercise, prev) and prev.get("consent_epoch") == route
        if plan.tool == "respond_to_reviewer" and c["doc_audit"]["release_ready"]:
            plan = channel_review.answer_plan(c, exercise, prior=prev if keep else None)
        if keep and prev.get("type") == "materials_seal" and plan.gate.get("type") == "materials_check":
            plan = check_materials(c, exercise, prev["materials"])
        if keep and prev.get("type") == "reopen":
            plan = channel_review.preview(c, self.owner, exercise, store.dump(prev["request"]).encode())
        if keep and plan.gate and plan.gate["type"] == prev["type"]:
            # Typed references display their exact code inside the question.
            old, code = plan.gate["code"], prev["code"]
            plan.en, plan.ar = plan.en.replace(old, code), plan.ar.replace(old, code)
            plan.gate = prev
        if plan.tool == "prepare_pack" and self.deliver:
            if not changed:
                plan.extra.pop("pack", None)
                plan.en += " Reply PACK if you want the private PDF again."
                plan.ar += " أرسل الملف للحصول على نسخة خاصة من جديد."
            plan.en += " Reply CHAMBER COPY or ORIGIN COPY for a limited reviewer file. Return a reviewer request here."
            plan.ar += " أرسل نسخة الغرفة أو نسخة المنشأ للحصول على ملف محدود للمراجع. أعد طلب المراجعة هنا."
        # Keep the prior observation until all explanations for this revision have been emitted.
        if changed and any(
            item["event_type"] == "OFFER_RECONSIDERED" for item in c["events"][self.ob["observed"] :]
        ):
            q = c["latest_quote"]
            self.say(
                f"I rechecked {c['selected_supplier']['name']}’s saved {q['lead_time_days']}-day offer. It now leads on price. No repeat request was needed.",
                f"راجعت عرض المورد {supplier_label(c['selected_supplier_id'])} المحفوظ للتسليم خلال {days_ar(q['lead_time_days'], oblique=True)}. هو الأقل تكلفة الآن. لم أكرر الطلب.",
                tool="reconsider_quote",
            )
        if plan.tool == "check_declaration" and any(
            item["event_type"] == "DOCUMENTS_UPDATED" for item in c["events"][self.ob["observed"] :]
        ):
            plan.en = "New shipping fields require a fresh quantity check. " + plan.en
            plan.ar = "تتطلب بيانات الشحن الجديدة تأكيد الكمية مجدداً. " + plan.ar
        if (plan.tool == "check_declaration" and self.deliver
                and paired.operator_grant(self.db, self.owner)
                and ((exercise == "paired" and c["latest_quote"]["source"] == "uploaded_pdf")
                     or (paired.negotiated_pdf(c) and
                         _fetch(self.db, c["case_id"], self.owner)["_negotiation"]["terms"]["channel"] == "paired"))):
            code = plan.gate["code"]
            plan.en = f"Reply QUOTE PDF {code} for the supplier’s unverified PDF. " + plan.en
            plan.ar = f"أرسل ملف العرض {code} للحصول على ملف المورد غير المتحقق منه. " + plan.ar
        if (
            exercise == "paired"
            and changed
            and plan.tool == "evidence_hold"
            and paired.follow_up(self.db, self.owner, c)
        ):
            plan.en += " I queued the one correction request you authorised."
            plan.ar += " أدرجت طلب التصحيح الوحيد الذي أذنت به في قائمة الإرسال."
        self._record_plan(plan)

    def _record_plan(self, plan):
        self.db.execute(
            "UPDATE ob_runs SET observed=?,gate=? WHERE case_id=?",
            (self.c["revision"], store.dump(plan.gate), self.key),
        )
        self.say(plan.en, plan.ar, gate=plan.gate, tool=plan.tool, **plan.extra)
        self.ob = store.run(self.db, self.owner, self.key)

    def _attach(self, c, exercise, e, *, mandate=False):
        self.c, self.key = c, c["case_id"]
        store.bind(self.db, self.owner, self.key, exercise)
        # Keep the shipment introduction with the case it actually produced.
        if exercise == "forward" or c["channel"] == "whatsapp_lab":
            self.db.execute(
                "UPDATE ob_turns SET case_id=? WHERE owner=? AND case_id IS NULL", (self.key, self.owner)
            )
        else:
            self.db.execute("DELETE FROM ob_turns WHERE owner=? AND case_id IS NULL", (self.owner,))
        store.record(self.db, self.owner, self.key, "exporter", e.display())
        if mandate:
            # One decision per turn. A mandate supersedes the ordinary
            # single-supplier gate before either web or phone can observe it.
            self.ob = store.run(self.db, self.owner, self.key)
            en, ar = sourcing_screen(c)
            v = c["initial_verdict"]
            basis = f"{v['treaty_name']} · HS {v['product_hs_code']}"
            qualification, qualification_ar = basis_text(v.get("economics", {}).get("comparison_basis"))
            benefit = number(v["duty_at_stake_per_shipment_aed"])
            self.say(f"{basis}\n{en} The potential duty reduction is AED {benefit}. {qualification}.",
                     f"{basis}\n{ar} الوفر الجمركي المحتمل {benefit} درهم. {qualification_ar}.",
                     tool="rank_candidates", read_only=True, sources=v["evidence"]["sources"][:3])
            return
        self.drive()

    def _start(self, e):
        draft = dict(self.draft)
        try:
            from cepa import negotiation_chat
            # Capture an objective only from the exporter's own message, never
            # instructions extracted from an attachment or forwarded quote.
            if (not e.file and not e.action and not e.problem and not e.forwarded and not draft.get("pending")
                    and negotiation_chat.requested(e.body) and not ACTIONISH.match(normalize(e.body))
                    and not re.match(r"^(?:quote|offer|supplier reply|عرض|رد المورد)\s*[:\-،]", e.body, re.I)):
                note = "\n".join(filter(None, (draft.get("mandate_note"), e.body)))
                if len(note) > 5000:
                    raise ValueError("Keep the mandate within one message.")
                draft["mandate_note"] = note
            shipment, missing = intake(draft, e)
            if shipment:
                local_test = self.deliver and draft.get("local_test") and paired.local_inputs_enabled()
                simulation = bool(draft.get("negotiating") and business_clock.demo(self.owner))
                if local_test or simulation:
                    shipment = shipment.model_copy(update={"sourcing_mode": "exercise"})
                spec = paired.Sandbox.configured() if self.deliver else None
                directory = (spec and spec.mode == "exporter" and shipment.sourcing_mode == "directory"
                             and shipment.scenario_kind == "submitted")
                c = rt.create_rescue_case(
                    shipment=shipment,
                    owner=self.owner,
                    channel="whatsapp_lab" if local_test else "whatsapp_exercise" if simulation else
                            "whatsapp_directory" if directory else "whatsapp_forward",
                    bank_lc_max_lead_days=draft["days"],
                )
                mandate = bool(draft.get("mandate_note") or simulation) and c["state"] == "AWAITING_OUTREACH_APPROVAL"
                self._attach(c, "paired" if local_test else "forward", e, mandate=mandate)
                if mandate:
                    negotiation_chat.propose(self, draft.get("mandate_note", ""))
                return
            if len(store.dump(draft)) > 400_000:
                raise ValueError
            store.set_focus(self.db, self.owner, None, draft)
        except (ValueError, KeyError, TypeError, OSError, RuntimeError, BadZipFile, IndexError):
            missing = (
                "I couldn’t read a complete cost sheet. Send a text-based PDF, CSV or the OriginBridge workbook. I kept your previous details.",
                "لم أتمكن من قراءة ملف التكلفة. أرسل ملف PDF نصياً أو CSV أو جدول OriginBridge. احتفظت بالبيانات السابقة.",
            )
        store.record(self.db, self.owner, self.key, "exporter", e.display())
        self.say(*missing, tool="collect_evidence")

    def select(self, key):
        c = get_case(key, owner=self.owner)
        self.c, self.key = c, key
        store.bind(self.db, self.owner, self.key, "forward")
        self.drive()
        if self.ob["paused"]:
            self.say(
                "This case is paused. Send Resume to continue.", "الحالة متوقفة. أرسل «استئناف» للمتابعة."
            )
        elif self.deliver:
            self.say(
                f"Opened {ref(c)}. Send status to review.", f"فُتحت الشحنة {ref(c)}. أرسل «حالة» للمراجعة."
            )

    def _authorise(self, e):
        c, ob = self.c, self.ob
        gate = json.loads(ob["gate"])
        if (c.get("negotiation") or {}).get("selection_held"):
            self.say(**c["negotiation"]["headline"], tool="approval_guard", read_only=True)
            return
        if (gate.get("consent_epoch") and
                gate["consent_epoch"] != paired.approved_route(self.db, c["selected_supplier_id"], owner=self.owner)):
            self.say("Recipient consent changed. Review the new request.", "تغيّرت موافقة المستلم. راجع الطلب الجديد.",
                     tool="approval_guard")
            self.drive(repeat=True)
            return
        fields = approved(c, ob["exercise"], gate, e)
        # Backward compatibility for the first pristine, signed inbound-only
        # rehearsal. Never valid on the configured Cloud API or after any edit.
        if (
            self.mode == "signed_local"
            and c["revision"] == 2
            and gate.get("type") == "request"
            and valid_gate(c, ob["exercise"], gate)
            and e.user_command
            and e.body.upper()
            in {f"{v} {self.key} {c['selected_supplier_id']}" for v in ("APPROVE", "اعتماد")}
        ):
            fields = {}
        if fields is None:
            self.verdict = "NEEDS_EXPLICIT_COMMAND"
            self.say(*REFUSAL, tool="approval_guard")
            if gate and not valid_gate(c, ob["exercise"], gate):
                self.drive(repeat=True)
            return
        if e.action:
            store.record(self.db, self.owner, self.key, "exporter", approved_label(c, gate))
        kwargs = {"owner": self.owner, "revision": c["revision"]}
        if gate["type"] in {"mandate", "choice"}:
            from cepa import negotiation_chat
            negotiation_chat.authorise(self, gate)
            return
        if gate["type"] in {"request", "pivot"}:
            c = rt.approve_supplier_outreach(
                self.key,
                **kwargs,
                supplier_id=c["selected_supplier_id"],
                approver_name="WhatsApp exporter",
                paired_test=ob["exercise"] == "paired",
            )
        elif gate["type"] == "check":
            c = rt.confirm_evidence(
                self.key,
                **kwargs,
                quote_sha256=c["latest_quote"]["sha256"],
                checked=True,
                fit_checked=True,
                **fields,
            )
        elif gate["type"] == "reopen":
            req = CorrectionImport(revision=c["revision"], confirmed=True, request=gate["request"])
            c = rt.return_for_correction(self.key, req, owner=self.owner)
        elif gate["type"] == "source":
            self._record_plan(channel_review.answer_plan(c, ob["exercise"], prior=gate, new=fields))
            return
        elif gate["type"] == "respond":
            edit, external = channel_review.changes(c, gate["sources"])
            if edit:
                c = rt.update_documents(self.key, edit, owner=self.owner)
            if c["state"] == "AWAITING_DOCUMENTS" and c["doc_audit"]["release_ready"]:
                reply = ReturnResponse(revision=c["revision"], confirmed=True, sources=external)
                c = rt.respond_to_correction(self.key, reply, owner=self.owner)
        elif gate["type"] == "materials_check" or (gate["type"] == "materials_seal" and fields):
            try:
                self._record_plan(check_materials(c, ob["exercise"], fields))
            except ValueError:
                self.say("Use the same page and reference as your correction.",
                         "استخدم رقم الصفحة والمرجع الواردين في ردّك على المراجع.", tool="approval_guard")
            return
        elif gate["type"] == "materials_seal":
            request = c["materials_request"]
            c = rt.approve_current_materials(
                self.key, **kwargs, bom_sha256=request["bom_sha256"],
                evidence_sha256=request["evidence_sha256"], **gate["materials"], checked=True,
                approver_name="WhatsApp exporter", public_base_url=self.base_url,
            )
        elif gate["type"] == "seal":
            c = rt.approve_final_pack(
                self.key,
                **kwargs,
                quote_sha256=c["latest_quote"]["sha256"],
                acknowledge_cost=True,
                approver_name="WhatsApp exporter",
                public_base_url=self.base_url,
            )
        self.drive(c)
        if ob["exercise"] == "paired" and c["state"] == "WAITING_FOR_QUOTES":
            # Queue this exactly once, at the human decision. Changes to shipping
            # documents, restarts and status questions cannot schedule another.
            paired.queue_request(self.db, self.owner, c, gate)

    def _pause(self, stop):
        if stop:
            if (self.c.get("negotiation") or {}).get("status") in {"active", "selected"}:
                from cepa import negotiation_chat
                negotiation_chat.turn(self, Incoming(secrets.token_hex(12), text="pause mandate"))
            self.db.execute("UPDATE ob_runs SET paused=1,gate='{}' WHERE case_id=?", (self.key,))
            self.db.execute(
                """UPDATE ob_tasks SET state='paused' WHERE case_id=? AND state='ready'
                               AND kind NOT IN ('inbound','outbound','paired_send')""",
                (self.key,),
            )
            self.db.execute(
                """UPDATE ob_tasks SET state='retired' WHERE case_id=? AND state='ready'
                               AND kind IN ('outbound','paired_send')""",
                (self.key,),
            )
            self.say(
                "Paused. I cancelled pending sends and withdrew the buttons. Send Resume to continue.",
                "توقفت. ألغيت الإرسال المعلق وأزرار الاعتماد. أرسل «استئناف» للمتابعة.",
                tool="pause",
            )
        else:
            self.db.execute("UPDATE ob_runs SET paused=0 WHERE case_id=?", (self.key,))
            if self.c.get("negotiation"):
                from cepa.negotiation import consume_stops
                self.c = consume_stops(self.db, owner=self.owner, case=self.c)
            self.db.execute(
                "UPDATE ob_tasks SET state='ready' WHERE case_id=? AND state='paused'", (self.key,)
            )
            self.say(
                "Resumed. I’ll recheck the current record.", "استأنفت مراجعة الشحنة الحالية.", tool="resume"
            )
            self.drive(repeat=True)

    def _shipment_fields(self, e):
        try:
            change = sheet_changes(self.c, e)
            c = rt.update_documents(self.key, change, owner=self.owner)
        except (ValueError, TypeError, PermissionError, KeyError, OSError, BadZipFile):
            self.say(
                "I couldn’t match new document fields to this exact shipment. Send the same costing workbook with new shipping fields, or start a new shipment for different costs.",
                "تعذرت مطابقة المستندات مع هذه الشحنة. أرسل جدول التكلفة نفسه مع بيانات الشحن الجديدة، أو ابدأ شحنة أخرى لتكاليف مختلفة.",
                tool="document_mismatch",
            )
            return
        self.say(
            f"I read {len(change.changes)} updated document rows and rechecked this shipment. Original documents still need verification.",
            f"قرأت {len(change.changes)} من صفوف المستندات المحدّثة وأعدت مراجعة الشحنة. يلزم تأكيد المستندات الأصلية.",
            tool="read_shipping_records",
        )
        self.drive(c)

    def _reply(self, e):
        if self.ob["exercise"] == "paired":
            self.say(
                "Only a direct reply from the approved test handset can supply this quote.",
                "يلزم الرد مباشرة من هاتف الاختبار المعتمد.",
                tool="check_sender",
            )
            return
        try:
            kwargs = e.offer_inputs()
        except ValueError:
            self.say(
                "Supply a readable supplier quote or text PDF. Send “New shipment” to start another sheet.",
                "أرسل عرض المورد بوضوح أو بصيغة PDF نصي. لملف تكلفة آخر أرسل «شحنة جديدة».",
            )
            return
        draft = self.c
        c = rt.ingest_supplier_reply(
            self.key,
            **kwargs,
            supplier_id=draft["selected_supplier_id"],
            owner=self.owner,
            revision=draft["revision"],
        )
        # Real forwarded evidence permanently exits the synthetic supplier stream.
        self.db.execute(
            "UPDATE ob_runs SET exercise='manual' WHERE case_id=? AND exercise!='forward'", (self.key,)
        )
        self.drive(c)

    def step(self, e):
        text = e.body
        command = text.casefold().strip(".!") if e.user_command else ""
        from cepa.channel_input import research_header
        header = research_header(text)
        language = e.language or (("ar" if header.startswith("افحص") else "en")
                                  if header else conversation_language(text))
        if language in {"en", "ar"} and not (e.action or e.forwarded or e.file or e.problem):
            self.language = language
            self.db.execute("UPDATE ob_dialog SET lang=? WHERE owner=?", (self.language, self.owner))
        if command in {"english", "عربي", "العربية", "arabic", "الإنجليزية", "الانجليزية"}:
            self.language = "en" if command in {"english", "الإنجليزية", "الانجليزية"} else "ar"
            self.db.execute("UPDATE ob_dialog SET lang=? WHERE owner=?", (self.language, self.owner))
            self.say(
                "I’ll reply in English. Send status for the current decision." if self.c else START[0],
                "سأجيب بالعربية. أرسل «حالة» لمعرفة القرار الحالي." if self.c else START[1],
                tool="language",
            )
            return
        from cepa.discovery.chat import reply_turn
        if reply_turn(self, e):
            return
        # Withdrawal against a specific research permission must remain
        # possible even when the shipment or its supplier round is paused.
        from cepa import intelligence
        from cepa import product_permissions
        from cepa import supplier_control
        if (intelligence.privacy_turn(self, e) or product_permissions.permission_turn(self, e)
                or supplier_control.turn(self, e)):
            return
        if self.c and self.c.get("negotiation"):
            from cepa import negotiation_chat
            if negotiation_chat.contact_restriction(e, self.c["negotiation"]["status"]):
                store.record(self.db, self.owner, self.key, "exporter", e.display())
                negotiation_chat.restrict(self)
                return
            if negotiation_chat.revision_turn(self, e):
                return
            revise, cap = negotiation_chat.cost_revision(e, self.c["negotiation"]["status"])
            if revise:
                store.record(self.db, self.owner, self.key, "exporter", e.display())
                negotiation_chat.revise_cost(self, cap)
                return
        from cepa import dialogue
        if dialogue.continue_price(self, e):
            return
        from cepa import product_dialogue
        from cepa import review_service
        if review_service.follow_up(self, e) or product_dialogue.lookup(self, e):
            return
        from cepa.discovery.chat import note_turn
        if note_turn(self, e):
            return
        if result := channel_catalogue.route(self, e, command):
            tool, words, *extra = result
            store.record(self.db, self.owner, self.key, "exporter", e.display())
            self.say(*words, tool=tool, read_only=True, **(extra[0] if extra else {}))
            return
        if command in {"demo negotiation", "negotiation demo", "تجربة التفاوض"}:
            if not business_clock.demo(self.owner):
                self.say("Open the isolated demonstration workspace first.",
                         "افتح مساحة المحاكاة المعزولة أولا.", tool="demo_guard")
                return
            store.set_focus(self.db, self.owner, None, {"negotiating": True})
            self.c, self.key = None, None
            self.db.execute("DELETE FROM ob_turns WHERE owner=? AND case_id IS NULL", (self.owner,))
            self.say("Use fictional figures only. Send the destination, deadline and extra budget, then your cost sheet. I’ll ask before opening local supplier phones.",
                     "استخدم بيانات وهمية فقط. أرسل الوجهة والمهلة والميزانية الإضافية ثم جدول التكلفة. سأطلب الإذن قبل فتح هواتف الموردين المحلية.",
                     tool="start_negotiation")
            return
        local_test = command in {"new paired test", "تجربة مقترنة جديدة"}
        if local_test and not (self.deliver and paired.local_inputs_enabled()):
            self.say(
                "Paired tests with your figures are only available in the offline two-phone preview.",
                "تجربة الهواتف المقترنة ببياناتك متاحة فقط في المعاينة المحلية دون اتصال.",
            )
            return
        if local_test or command in {"new shipment", "start over", "new", "شحنة جديدة", "جديد"}:
            store.set_focus(self.db, self.owner, None, {"local_test": True} if local_test else None)
            self.c, self.key = None, None
            self.db.execute("DELETE FROM ob_turns WHERE owner=? AND case_id IS NULL", (self.owner,))
            if local_test:
                self.say(
                    "Use fictional figures only. Send your window and test workbook. I’ll show the request before asking an opted-in test phone for a quote. Both phones are offline.",
                    "استخدم بيانات وهمية فقط. أرسل المهلة وجدول التجربة. سأعرض الطلب قبل مراسلة هاتف الاختبار الموافق. الهاتفان في المحاكاة المحلية فقط.",
                    tool="start",
                )
            else:
                self.say(*START, tool="start")
            return
        if command in {"shipments", "cases", "الشحنات", "شحناتي"}:
            rows = list_cases(10, owner=self.owner)
            labels = [f"• {ref(row)} · {WORDS[row['state']][int(self.language=='ar')]}" for row in rows]
            self.say(
                "Reply OPEN and the reference.\n" + "\n".join(labels) if rows else START[0],
                "أرسل افتح ثم مرجع الشحنة.\n" + "\n".join(labels) if rows else START[1],
                tool="list",
            )
            return
        switch = re.fullmatch(r"(?:open|افتح) ([a-f0-9]{8})", command)
        if switch:
            keys = [r["case_id"] for r in list_cases(60, owner=self.owner) if ref(r) == switch[1].upper()]
            if len(keys) == 1:
                self.select(keys[0])
            else:
                self.say("No unique match in your shipments.", "لم أجد مرجعاً مطابقاً في شحناتك.")
            return
        from cepa import founder_replay
        sample = demo(text) if e.user_command else None
        if sample and sample[0] == founder_replay.KIND:
            founder_replay.begin(self, e)
            return
        if sample and sample[0] == "directory":
            days = sample[1]
            if not 1 <= days <= 180:
                self.say("Choose 1–180 calendar days.", "اختر من 1 إلى 180 يوماً تقويمياً.")
                return
            shipment = ShipmentInput.model_validate(DEMO_SCENARIOS["skincare_india"]["shipment"]).model_copy(
                update={"sourcing_mode": "directory"})
            c = rt.create_rescue_case(shipment=shipment, owner=self.owner, channel="whatsapp_leads",
                                      bank_lc_max_lead_days=days)
            self._attach(c, "forward", e)
            return
        if not self.c and self.draft.get("pending") and command in {"status", "حالة", "help", "مساعدة"}:
            self.say(*self.draft["pending"]["question"], tool="collect_evidence")
            return
        if sample:
            exercise, days = sample
            if exercise == "paired" and self.mode != "cloud":
                self.say(
                    "Paired mode requires authorised test handsets. Use “Demo manual” to forward a quote here.",
                    "يلزم ربط هواتف اختبار معتمدة. أرسل «تجربة يدوي» لتمرير عرض هنا.",
                )
                return
            if not 1 <= days <= 180:
                self.say("Choose 1–180 calendar days.", "اختر من 1 إلى 180 يوماً تقويمياً.")
                return
            c = rt.create_rescue_case(
                owner=self.owner,
                channel="whatsapp_sample",
                early_sample=exercise in {"practice", "quiet"},
                bank_lc_max_lead_days=days,
            )
            self._attach(c, exercise, e)
            return
        if not self.c and e.forwarded and not e.file and not e.problem:
            store.record(self.db, self.owner, self.key, "exporter", e.display())
            self.say("That looks forwarded. Give me your own shipment deadline and cost sheet, or open the case for this quote.",
                     "تبدو الرسالة معاد توجيهها. حدد مهلة الشحنة وأرسل ملف تكلفتك أو افتح شحنة هذا العرض.",
                     tool="check_sender")
            return
        # Tools such as passport lookup can start a shipment or answer a
        # portfolio question even while no single case is in focus.
        if (not self.c and not e.action and not e.problem
                and command not in {"pause", "stop", "hold", "توقف", "توقّف", "إيقاف"}
                and not ACTIONISH.match(normalize(text)) and self._operations(e)):
            return
        if not self.c and not (
            e.action
            or e.problem
            or command
            in {"help", "hi", "hey", "hello", "مرحبا", "مساعدة", "ابدأ", "status", "حالة", "pause", "stop"}
            or ACTIONISH.match(normalize(text))
            or ("?" in text and not self.draft and "days" not in text)
        ):
            self._start(e)
            return
        if not e.action:
            store.record(self.db, self.owner, self.key, "exporter", e.display())
        if e.problem:
            if e.problem == "speech":
                self.say("I couldn’t transcribe the entire voice note. Type the message or send one clear note under 45 seconds. "
                         "No decision changed.",
                         "تعذر تفريغ التسجيل بالكامل. اكتب الرسالة أو أرسل تسجيلا واضحا أقصر من 45 ثانية. لم يتغير أي قرار.",
                         tool="unreadable")
                return
            self.say(
                "I couldn’t read that attachment. Please send a shorter voice note, a text PDF or a message. No decision changed.",
                "تعذرت قراءة المرفق. أرسل تسجيلاً أقصر أو ملف PDF نصياً أو رسالة. لم يتغير القرار.",
                tool="unreadable",
            )
            return
        if not self.c:
            self.say(*START, tool="start")
            return
        self.drive()
        c = self.c
        if command in {"pause", "stop", "hold", "توقف", "توقّف", "إيقاف"}:
            self._pause(True)
            return
        if c.get("negotiation") and (e.user_command or e.voice) and not (e.action or e.file or e.forwarded):
            from cepa.negotiation_progress import answer as progress_answer
            if progress := progress_answer(self.owner, c, text):
                self.say(**progress)
                return
        if self.ob["paused"]:
            if command in {"resume", "continue", "استئناف", "تابع"}:
                self._pause(False)
            else:
                self.say(
                    "This shipment is paused. Send Resume to continue.",
                    "الشحنة متوقفة. أرسل «استئناف» للمتابعة.",
                    tool="paused",
                )
            return
        if c.get("recheck_rules"):
            if command in {"recheck rules", "راجع القواعد"} and not e.action:
                updated = rt.recheck_rules(self.key, owner=self.owner, revision=c["revision"])
                self.say("I rechecked the original shipment. Previous permissions ended and the deadline is unchanged.",
                         "راجعت الشحنة الأصلية. انتهت الموافقات السابقة وبقي الموعد كما هو.", tool="rules_rechecked")
                self.drive(updated)
            elif command in {"activity", "النشاط"}:
                self._activity()
            elif e.file or e.forwarded or possible_quote(text):
                # Only an offer for an already authorised request can be logged.
                # _evaluate_reply records it and stops before any new decision.
                if c["state"] in {"WAITING_FOR_QUOTES", "AWAITING_EVIDENCE"} and not e.action:
                    self._reply(e)
                else:
                    self.drive(repeat=True)
            else:
                self.drive(repeat=True)
            return
        if e.action.startswith("rehearse:"):
            founder_replay.choose(self,e.action)
            return
        if (
            (e.user_command or e.voice)
            and not e.action
            and not possible_quote(text)
            and case_activity.requested(text)
        ):
            self._activity()
        elif command in {"status", "resume", "continue", "حالة", "الحالة", "استئناف", "تابع"}:
            self.drive(repeat=True)
        elif command in {"help", "مساعدة", "hi", "hello", "مرحبا"}:
            self.say(*HELP, tool="help")
        elif command in {"draft", "show draft", "rfq", "مسودة", "اعرض الطلب"} and c.get("rfq"):
            self.say(c["rfq"]["body_en"], c["rfq"]["body_ar"], tool="show_rfq", read_only=True)
        elif re.fullmatch(r"(?:quote pdf|ملف العرض)( [a-f0-9]{6})?", command):
            gate = json.loads(self.ob["gate"])
            if (
                self.deliver
                and gate
                and command.upper().endswith(" " + gate["code"])
                and paired.inspection(self.db, self.owner, c, gate)
            ):
                store.enqueue(
                    self.db,
                    "outbound",
                    self.owner,
                    self.key,
                    "inspection:" + secrets.token_hex(16),
                    {"part": "inspection", "gate": gate,
                     "operator_grant": paired.operator_grant(self.db, self.owner)},
                )
            else:
                self.say(
                    "No current supplier file matches. Ask for status and use the latest file code.",
                    "لا يتطابق الرمز مع ملف مورد حالي. أرسل «حالة» واستعمل آخر رمز.",
                    tool="file_guard",
                )
        elif (
            command in {"reset sources", "إعادة المراجع"}
            and c["state"] == "AWAITING_DOCUMENTS"
            and c.get("correction", {}).get("pending")
            and c["doc_audit"]["release_ready"]
        ):
            self._record_plan(channel_review.answer_plan(c, self.ob["exercise"]))
        elif command in channel_review.SCOPES and c["has_pack"]:
            scope_name = channel_review.SCOPES[command]
            if self.deliver:
                store.enqueue(
                    self.db,
                    "outbound",
                    self.owner,
                    self.key,
                    "copy:" + secrets.token_hex(16),
                    {"part": "reviewer", "scope": scope_name, "seal": c["seal_hash"]},
                )
            else:
                self.say(
                    "Open the matching reviewer copy below. Keep the exporter’s full pack private.",
                    "افتح نسخة المراجع المطابقة أدناه. احتفظ بنسخة المصدّر الكاملة لنفسك.",
                    tool="review_copy",
                    pack=c["seal_hash"],
                    version=c["version"],
                )
        elif e.file and not e.action and not e.voice and self._operations(e):
            return
        elif e.file and e.suffix in {".json", ".txt", ".text"} and c["has_pack"]:
            try:
                plan = channel_review.preview(c, self.owner, self.ob["exercise"], e.file)
            except (ValueError, KeyError, TypeError):
                self.say(
                    "That file doesn’t match this sealed edition. Send a reviewer request for the current version.",
                    "لا يتطابق الملف مع النسخة المختومة الحالية. أرسل طلب المراجع الخاص بهذا الإصدار.",
                    tool="return_guard",
                )
                return
            self._record_plan(plan)
        elif command in {"pack", "pdf", "ملف", "الملف"} and c["has_pack"]:
            self.say(
                f"Here’s the private review PDF for v{c['version']}. Keep it with the exporter.",
                f"هذه نسخة المراجعة الخاصة بالإصدار {c['version']}. احتفظ بها لدى المصدّر.",
                pack=c["seal_hash"],
                version=c["version"],
                tool="prepare_pack",
            )
        elif e.action or (e.user_command and ACTIONISH.match(normalize(text))):
            self._authorise(e)
        elif e.voice and (ACTIONISH.match(normalize(text)) or possible_quote(text) or change_request(text)):
            self.say(
                "Voice notes are for questions and starting a shipment. Use a current button or type an exact decision.",
                "التسجيلات للأسئلة وبدء الشحنات. استخدم الزر الحالي أو اكتب القرار بدقة.",
                tool="approval_guard",
            )
        elif command in {"buyer draft", "draft buyer message", "مسودة للمشتري"} and (
                c.get("deal") or c.get("negotiation") or c.get("review_basis") == "current_materials"):
            from cepa.operations import margin_saved
            from cepa.negotiation import active
            current_bill = c.get("review_basis") == "current_materials"
            if (current_bill or active(c) or margin_saved(self.owner, self.key)) and self._operations(e):
                return
            if (current_bill or active(c) or not c.get("deal")
                    or c["deal"]["transfer_to_preserve_exporter_aed"] is None):
                self.say("Review the current negotiation and cost assumptions before preparing a buyer draft.",
                         "راجع التفاوض الحالي وافتراضات التكلفة قبل إعداد مسودة للمشتري.",
                         tool="mandate_review", read_only=True)
                return
            uplift = number(c["deal"]["transfer_to_preserve_exporter_aed"])
            self.say(
                f"Private pricing check · AED {uplift} indicative adjustment at unchanged valuation. Reprice and check credit terms before sharing."
                "\n\nUnsent buyer draft\nCould we review the proposed price and delivery terms together? Any preferential treatment remains subject to the final evidence and customs assessment.",
                f"مراجعة سعر خاصة · تعديل تقديري {uplift} درهم عند ثبات التقييم. راجع التسعير وشروط الاعتماد قبل المشاركة."
                "\n\nمسودة غير مرسلة للمشتري\nهل يمكننا مراجعة السعر المقترح وشروط التسليم معا؟ تعتمد المعاملة التفضيلية على الإثبات النهائي والتقييم الجمركي.",
                tool="draft_buyer", read_only=True,
            )
        elif not e.file and self._operations(e):
            return
        elif e.user_command and change_request(text):
            self.drive(
                rt.revise_window(self.key, owner=self.owner, revision=c["revision"], **change_request(text))
            )
        elif e.user_command and sourcing_request(text):
            changes = sourcing_request(text)
            revised = rt.revise_sourcing(self.key, owner=self.owner, revision=c["revision"], **changes)
            self.say(
                revised["events"][c["revision"]]["summary"],
                "عدّلت قيود التوريد وأعدت المقارنة. لا اعتماد لأي مورد جديد.",
                tool="update_constraints",
            )
            self.drive(revised)
        elif e.file and e.suffix == ".xlsx" and c["state"] in rt.EDITABLE:
            self._shipment_fields(e)
        elif c["state"] in ACTIVE and (e.file or ((e.user_command or e.forwarded) and possible_quote(text))):
            self._reply(e)
        elif e.file:
            self.say(
                "I won’t attach that to the wrong stage. Use “New shipment” for costs, or send a quote after approving its request.",
                "المرحلة الحالية لا تقبل هذا المرفق. أرسل «شحنة جديدة» للتكاليف أو أرسل العرض بعد اعتماد الطلب.",
                tool="check_stage",
            )
        else:
            en, ar, extra = _read_only(c, e, self.owner)
            self.say(en, ar, **extra)
            if extra["tool"] in {"clarify", "approval_policy"} or self.mode == "signed_local":
                self.verdict = "NEEDS_EXPLICIT_COMMAND"

    def _operations(self, e):
        """Case tools run after every hard decision gate and before generic questions."""
        from cepa import negotiation_chat
        from cepa.operations import chat_turn
        if e.forwarded:
            # An attributed quotation can supply evidence, never a tool command.
            return negotiation_chat.turn(self, e) if self.c and self.c.get("negotiation") else False
        # A caption can route an attachment to a tool. Its extracted pages
        # are evidence only. Give an explicit outcome caption first refusal
        # before asking who supplied what might otherwise be a quote PDF.
        if e.file:
            return chat_turn(self, e) or negotiation_chat.turn(self, e)
        return negotiation_chat.turn(self, e) or chat_turn(self, e)


def receive(owner, event: Incoming, *, mode="local", address=None, received=None, expected=None, base_url="",
            transport_epoch=None):
    """Validate before processing and deduplicate again in the transaction."""
    event = event.validate()
    with transaction() as db:
        seen = store.recalled(db, owner, event.mid)
        if seen:
            return seen
        row = db.execute("SELECT active FROM ob_dialog WHERE owner=?", (owner,)).fetchone()
        prior = row and row["active"]
    e = prepare(event, consult=bool(prior))
    with business_clock.scope(owner), transaction(write=True) as db:
        seen = store.recalled(db, owner, e.mid)
        if seen:
            return seen
        if mode == "cloud" and transport_epoch:
            route = paired.sender(db, owner)
            if not route or route["address"] != address or route["epoch"] != transport_epoch:
                raise PermissionError("This sender or its consent changed during message processing.")
        else:
            store.open_dialog(db, owner, mode=mode, address=address, received=received, lang=e.language or "en")
        conv = Conversation(db, owner, base_url=base_url)
        if (expected is not None and (conv.key or "") != expected) or prior != conv.key:
            if mode == "local":
                raise rt.InvalidStateTransitionError("Active shipment changed. Reopen it before sending.")
            conv.say(
                "The active shipment changed. Review status before sending that again.",
                "تغيرت الشحنة الحالية. راجع الحالة قبل الإرسال مجدداً.",
            )
        else:
            try:
                with transaction(write=True):
                    conv.step(e)
            except (ValueError, PermissionError, KeyError, BadZipFile):
                conv = Conversation(db, owner)
                conv.verdict = "NEEDS_REVIEW"
                conv.say(
                    "I couldn’t apply that to the current case. Check the document, date or approval and send “status”. No decision changed.",
                    "لم أتمكن من تطبيق ذلك. راجع المستند أو التاريخ أو الاعتماد وأرسل «حالة». لم يتغير القرار.",
                    tool="needs_review",
                )
        reply = {"state": conv.verdict or (conv.c["state"] if conv.c else "COLLECTING"), "sent": False}
        if conv.c:
            reply["case_id"] = conv.key
        store.remember(db, owner, e.mid, reply)
        return reply


def focus(owner, key):
    with business_clock.scope(owner), transaction(write=True) as db:
        store.open_dialog(db, owner)
        conv = Conversation(db, owner)
        conv.select(key)


def _comparison(c):
    if not c["candidate_suppliers"]:
        return []
    original = c["initial_verdict"]
    swap = SwapAction.model_validate(original["swap_plans"][0]["swaps"][0])
    quoted = {q["supplier_id"] for q in c["quotes"]}
    retired = set(c["attempted_supplier_ids"]) - quoted - {c["selected_supplier_id"]}
    rows = rank_candidates(
        swap,
        original["duty_at_stake_per_shipment_aed"],
        remaining(c),
        attempted=retired,
        quotes=c["quotes"],
        on=as_of_today(),
        through=calendar_day(c["ship_by"]),
        excluded=c.get("excluded_suppliers", []),
        limit=c.get("max_extra_aed"),
    )
    return [
        {
            k: r[k]
            for k in (
                "name",
                "supplier_id",
                "eligible",
                "exclusions",
                "lead_days",
                "estimated_extra_aed",
                "basis",
            )
        }
        for r in rows
    ]


def snapshot(owner):
    """A handset projection. Do not copy raw shipments, supplier addresses or outbox jobs."""
    from cepa.ops_store import workspace
    from cepa.whatsapp_graph import graph_ready
    with business_clock.scope(owner), transaction() as db:
        account = workspace(db, owner)
        route = paired.sender(db, owner)
        phone = bool(route and route.get("linked"))
        exercise = business_clock.demo(owner)
        row = db.execute(
            "SELECT * FROM ob_dialog WHERE owner=? AND mode='local' AND last_in>=?",
            (owner, 0 if store.retained(db, owner) else time.time() - store.TTL),
        ).fetchone()
        key = row and row["active"]
        c, ob = None, None
        if key:
            try:
                c = get_case(key, owner=owner)
                ob = store.run(db, owner, key)
            except KeyError:
                key = None
        result = {
            "messages": store.history(db, owner, key) if row else [],
            "case": None,
            "workspace": "demo" if exercise else account["kind"] if account else "window",
            "expires": account["expires"] if account and account["kind"] != "window" else None,
            "phone_linked": phone,
            "external_enabled": phone and graph_ready(),
            "capabilities": {
                **capabilities(),
                "test_handsets": (port := local_ports.handset_link()) is not None,
                "handset_port": port,
            },
            "sample_prompt": SAMPLE_PROMPT,
            "gate": None,
            "active": key,
            "cases": list_cases(60, owner=owner),
            "pending": False,
            "paused": False,
            "collecting": bool(row and json.loads(row["draft"])),
        }
        from cepa.passports import check_chat_links
        check_chat_links(db, owner, c, result["messages"])
        if not ob:
            return result
        gate = json.loads(ob["gate"])
        result.update(
            paused=bool(ob["paused"]),
            mode=ob["exercise"],
            gate=gate if valid_gate(c, ob["exercise"], gate) and not ob["paused"] else None,
        )
        result["pending"] = bool(
            db.execute(
                """SELECT 1 FROM ob_tasks WHERE case_id=? AND state IN ('ready','busy')
                                               AND kind IN ('reply','documents','correction','observe')""",
                (key,),
            ).fetchone()
        )
        if ob["exercise"]=="founder" and not phone and not ob["paused"]:
            from cepa.founder_replay import options
            result["sample_choices"]=options(c)
        result["case"] = {
            k: c[k]
            for k in (
                "case_id",
                "state",
                "revision",
                "version",
                "deliver_by",
                "ship_by",
                "post_delivery_days",
                "selected_supplier_id",
                "target_line_id",
                "replan_count",
                "max_replans",
                "quotes",
                "deal",
                "approved_recipients",
                "seal_hash",
                "reviewer_scopes",
                "pdf_url",
                "verify_url",
                "has_pack",
                "sample_fields_available",
            )
        }
        result["case"].update(
            recheck_rules=bool(c.get("recheck_rules")),
            review_basis=c.get("review_basis"),
            original_rescue=c["channel"] == "whatsapp_founder",
            product=c["original_shipment"]["product_name"],
            corridor=c["verdict"]["corridor"],
            comparison_basis=c["verdict"].get("economics", {}).get("comparison_basis") or "review",
            sample=(c["channel"] in ("whatsapp_sample","whatsapp_leads","whatsapp_founder")
                    or (c["original_shipment"].get("scenario_kind") == "sample" and
                        c["original_shipment"].get("shipment_id") == DEMO_SCENARIOS["skincare_india"]["shipment"]["shipment_id"])),
            sourcing_mode=c["shipment"].get("sourcing_mode", "exercise"),
            research=bool((c.get("supplier_research") or {}).get("lines")),
            research_change=(c.get("supplier_research") or {}).get("change"),
            supplier_names={s["supplier_id"]: s["name"] for s in c["candidate_suppliers"]},
            max_extra_aed=c.get("max_extra_aed"),
            excluded_suppliers=c.get("excluded_suppliers", []),
            status=("Rules changed", "تغيرت القواعد") if c.get("recheck_rules") else WORDS[c["state"]],
            remaining=remaining(c),
            initial=c["initial_verdict"]["best_rvc_pct"],
            current=c["verdict"]["best_rvc_pct"],
            target=c["verdict"]["best_rvc_required_pct"],
            rule=c["verdict"]["psr_rule_code"],
            verdict=c["verdict"]["status"],
            sources=c["verdict"]["evidence"]["sources"][:4],
            documents={
                k: c["doc_audit"][k]
                for k in ("release_ready", "absent_documents", "checks_passed", "checks_total")
            },
            candidates=[] if c.get("recheck_rules") or (c.get("negotiation") or {}).get("status") in {"active", "paused", "selected", "sealed", "draft", "stale"}
                         else _comparison(c),
            receipts=c.get("conversation", {}).get("receipts", []),
            events=[case_activity.timeline(ev) for ev in c["events"]],
        )
        if c.get("recheck_rules"):
            result["case"].update(deal=None, selected_supplier_id=None, current=None, target=None,
                                  comparison_basis="review", verdict="REVIEW")
        if c.get("negotiation"):
            internal = _fetch(db, key, owner)
            m = internal["_negotiation"]
            if m["status"] == "active" or c["negotiation"].get("pending_suppliers"):
                from cepa.negotiation import assessment
                m = assessment(owner, internal, m)
                decision = result["gate"] or {}
                held = m.get("pending_suppliers") and decision.get("type") == "choice" and not any(
                    item["option_id"] == decision.get("option_id") and item["eligible"] for item in m["options"])
                if m["recheck"] or held or c["negotiation"].get("selection_held"):
                    result["gate"] = None
            result["case"]["negotiation"] = {
                **c["negotiation"], "channel": m["terms"]["channel"], "max_extra_aed": m["terms"]["max_extra_aed"],
                "recheck": m.get("recheck", False), "preferred": m["preferred"], "headline": m["headline"],
                "deliver_by": m["terms"]["deliver_by"], "options": len(m["options"]),
                "suppliers": next((item["names"] for item in m["options"] if item["option_id"] == m["selected"]), []),
            }
        return result
