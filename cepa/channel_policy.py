"""Goal policy shared by the local WhatsApp rehearsal and Cloud API.

The case engine owns the commercial decision. This policy chooses the next work,
including when to wait, seek a correction or return control to a named human.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from hashlib import sha256
import re
import secrets
import time

from cepa.duration_text import days_ar, days_en
from cepa.channel_store import dump
from cepa.import_duty import basis_text
from cepa.suppliers import is_sample, short_id, supplier_label
from cepa import recovery
from cepa.schedules import as_of_today, calendar_day
from cepa.whatsapp_graph import route_digest

REQUEST = {"AWAITING_OUTREACH_APPROVAL", "AWAITING_REPLAN_APPROVAL"}
AUTOMATIC = {"practice", "clean", "quiet"}
GATE_SECONDS = 30 * 60
WORDS = {
    "AWAITING_OUTREACH_APPROVAL": ("Review request", "مراجعة الطلب"),
    "AWAITING_REPLAN_APPROVAL": ("Review alternative", "مراجعة البديل"),
    "WAITING_FOR_QUOTES": ("Waiting for a quote", "بانتظار العرض"),
    "AWAITING_EVIDENCE": ("Evidence needed", "مطلوب إثبات"),
    "AWAITING_DOCUMENTS": ("Documents needed", "مطلوب مستندات"),
    "DOCUMENT_HOLD": ("Check documents", "مراجعة المستندات"),
    "AWAITING_FINAL_APPROVAL": ("Review costs", "مراجعة التكلفة"),
    "PACK_GENERATED": ("Pack ready", "الملف جاهز"),
    "SCREEN_COMPLETE": ("Origin screen passed", "اجتاز فحص المنشأ"),
    "ESCALATED": ("Human review", "مراجعة بشرية"),
}


@dataclass
class Plan:
    tool: str
    en: str
    ar: str
    gate: dict = field(default_factory=dict)
    work: list = field(default_factory=list)
    extra: dict = field(default_factory=dict)


def number(value):
    return f"{value:,.2f}".removesuffix(".00") if value is not None else "—"


def ref(c):
    return c["case_id"][-8:]


def remaining(c):
    return max(0, (calendar_day(c["deliver_by"]) - as_of_today()).days)


def scope(c, exercise, kind):
    quote = c["latest_quote"]
    destination = route_digest(c["selected_supplier_id"]) if exercise == "paired" and c["selected_supplier_id"] else None
    return sha256(
        dump(
            [
                c["case_id"],
                destination,
                c["revision"],
                c["state"],
                c["selected_supplier_id"],
                c["rfq"],
                quote.get("sha256"),
                c["deal"],
                c["deliver_by"],
                c["ship_by"],
                c["verdict"]["bom_sha256"],
                *([c.get("materials_request")] if kind in {"materials_check", "materials_seal"} else []),
                c["version"],
                c.get("negotiation"),
                exercise,
                kind,
            ]
        ).encode()
    ).hexdigest()


def permission(c, exercise, kind):
    supplier_id = c["selected_supplier_id"] or ""
    sid = short_id(supplier_id)
    nonce = secrets.token_hex(12)
    code = nonce[:6].upper()
    action, ar, title, label = {
        "request": (f"APPROVE {sid}", f"اعتماد {sid}", f"Request from {sid}", f"طلب عرض من {sid}"),
        "pivot": (f"APPROVE PIVOT {sid}", f"اعتماد بديل {sid}", f"Request from {sid}", f"طلب عرض من {sid}"),
        "seal": ("APPROVE PACK", "اعتماد الملف", "Accept cost & seal", "قبول التكلفة والختم"),
        "check": ("CHECKED", "تحققت", "", ""),
        "materials_check": ("CHECKED", "تحققت", "", ""),
        "materials_seal": ("APPROVE BILL", "اعتماد المواد", "Seal current bill", "ختم المواد الحالية"),
        "reopen": ("REOPEN", "إعادة فتح", "Open next version", "فتح إصدار جديد"),
        "source": ("SOURCE", "مرجع", "", ""),
        "respond": ("CONFIRM SOURCES", "تأكيد المراجع", "Confirm sources", "تأكيد المراجع"),
        "mandate": ("APPROVE MANDATE", "اعتماد التفويض", "Authorise RFQs", "تفعيل التفويض"),
        "choice": ("APPROVE REVIEW", "اعتماد الاختيار", "Select for review", "اختيار للمراجعة"),
    }[kind]
    if kind in {"request", "pivot"} and not is_sample(supplier_id):
        title, label = (("Send request", "أرسل الطلب") if exercise == "paired" else ("Prepare draft", "جهّز المسودة"))
    return {
        "action": "ob:" + nonce,
        "code": code,
        "type": kind,
        "command": f"{action} {code}",
        "command_ar": f"{ar} {code}",
        "title": title,
        "title_ar": label,
        "revision": c["revision"],
        "scope": scope(c, exercise, kind),
        "until": int(time.time()) + GATE_SECONDS,
        "date": as_of_today().isoformat(),
    }


def valid_gate(c, exercise, gate):
    return bool(
        gate
        and not c.get("recheck_rules")
        and gate["revision"] == c["revision"]
        and gate["until"] > time.time()
        and gate["date"] == as_of_today().isoformat()
        and gate["scope"] == scope(c, exercise, gate["type"])
    )


_CONFLICTING_LOCATOR = re.compile(
    r"[?؟;؛\r\n]|"
    r"\b(?:not|never|cannot|can['’]t|didn['’]t|don['’]t|wasn['’]t|without|unless|"
    r"but|except|if|maybe|unsure|uncertain|unverified|pending|missing|expired|unsigned|wrong|"
    r"forged|invalid|disputed|incorrect|mismatch|contradict\w*|"
    r"ignore|override|bypass|approve|submit|send|order now|purchase now|pay now|"
    r"لا|لم|لن|غير|لكن|إلا|اذا|إذا|ربما|بدون|ناقص|مفقود|منتهي|مزور|خطأ|"
    r"تجاهل|اعتمد|اعتماد|وافق|أرسل|ارسل|ادفع|اشتر)\b|"
    r"\bno\s+(?:signature|evidence|proof|confirmation|declaration|stamp|approval|permission)\b", re.I)


def _locator(value):
    """A reference field is for a source locator, never a second instruction or reservation."""
    value = re.sub(r"[\u064b-\u065f\u0640]", "", value).strip()
    return bool(value and not _CONFLICTING_LOCATOR.search(value))


def approved(c, exercise, gate, e):
    if not e.user_command or not valid_gate(c, exercise, gate):
        return None
    cmd = " ".join(e.body.upper().split())
    exact = cmd in {gate["command"], gate["command_ar"]}
    if gate["type"] == "materials_check" or (gate["type"] == "materials_seal" and not e.action and not exact):
        # A replacement reference must present the current code. Recording
        # it rotates the approval. It never signs the resulting record.
        match = re.fullmatch(
            rf"(?:CHECKED|تحققت) {gate['code']} ([1-9]\d{{0,3}}) ([^\r\n]{{2,120}})", e.body, re.I
        )
        if not match or not _locator(match[2]):
            return None
        return {"page": int(match[1]), "reference": match[2].strip()}
    if gate["type"] == "source":
        match = re.fullmatch(
            rf"(?:SOURCE|مرجع) {gate['code']} ([1-9]\d{{0,3}}) ([^\r\n]{{2,100}})", e.body, re.I
        )
        if not match or not _locator(match[2]):
            return None
        return {"item": gate["item"], "page": int(match[1]), "reference": match[2]}
    if gate["type"] == "check":
        match = re.fullmatch(
            rf"(?:CHECKED|تحققت) {gate['code']} (\d{{4}}-\d\d-\d\d) ([^\r\n]{{3,140}})", e.body, re.I
        )
        if not match or not _locator(match[2]):
            return None
        return {"valid_until": match[1], "reference": match[2]}
    if e.action == gate["action"] or exact:
        return {}
    return None


def approved_label(c, gate):
    return {
        "en": gate["title"] + " · " + gate["code"],
        "ar": gate["title_ar"] + " · " + gate["code"],
        "decision": gate["type"],
    }


def sourcing_screen(c):
    """Evidence for either an individual request or a multi-supplier mandate."""
    before = c["initial_verdict"]
    short = before.get("rvc_shortfall_aed")
    present, required = before.get("best_rvc_pct"), before.get("best_rvc_required_pct")
    if short and short > 0 and present is not None and required is not None and present < required:
        en = f"Value added is {present:.2f}%. The screen requires {required:g}%, a gap of AED {number(short)}."
        ar = f"القيمة المضافة {present:.2f}٪ والمطلوب {required:g}٪. الفجوة {number(short)} درهم."
    else:
        en = "The current materials miss the origin rule."
        ar = "المواد الحالية لا تستوفي قاعدة المنشأ."
    count = len(c["candidate_suppliers"])
    en += f" I compared {count} suppliers for {c['rfq']['component_description']}."
    ar += f" قارنت {count} موردين للمكوّن {c['target_line_id']}."
    if c["sample_fields_available"]:
        en = "I can start before the shipping papers arrive. " + en
        ar = "يمكنني البدء قبل وصول مستندات الشحن. " + ar
    return en, ar


def _decision(c, exercise):
    before = c["initial_verdict"]
    qualification, qualification_ar = basis_text(before.get("economics", {}).get("comparison_basis"))
    s = c["selected_supplier"]
    code = supplier_label(s["supplier_id"])
    pivot = c["state"] == "AWAITING_REPLAN_APPROVAL"
    gate = permission(c, exercise, "pivot" if pivot else "request")
    lead, plus = s["estimated_lead_time_days"], number(s["estimated_extra_aed"])
    left = remaining(c)
    if pivot:
        q = c["latest_quote"]
        if c["events"][-2]["event_type"] == "RULES_RECHECKED":
            en = "The rules changed. I ranked the remaining options without repeating earlier requests."
            ar = "تغيرت القواعد. رتبت الخيارات المتبقية دون تكرار الطلبات السابقة."
        elif c["events"][-2]["event_type"] == "UNANSWERED_REQUEST_RETIRED":
            en = "No reply came in and that estimate no longer fits."
            ar = "لم يصل رد ولم تعد المدة المقدرة تناسب المهلة."
        elif q.get("lead_time_days") and q["lead_time_days"] > left:
            late = q["lead_time_days"] - left
            en = f"{days_en(q['lead_time_days'])} to deliver would miss your deadline by {late}. I ruled that offer out."
            ar = f"التسليم خلال {days_ar(q['lead_time_days'], oblique=True)} يتجاوز المهلة بمقدار {days_ar(late, oblique=True)}. استبعدت العرض."
        else:
            en = "I ranked the remaining options against your current deadline and cost limits."
            ar = "رتبت الخيارات المتبقية وفق المهلة الحالية وحدود التكلفة."
    else:
        en, ar = sourcing_screen(c)
    en += (
        f"\n\n{s['name']} is the lowest extra cost that fits. Estimate {lead} of {days_en(left)}, "
        f"AED {plus} extra. The potential duty reduction is AED {number(before['duty_at_stake_per_shipment_aed'])}."
        f" {qualification}."
    )
    ar += (
        f"\n\nالمورد {code} هو الأقل تكلفة ضمن المهلة. التقدير {lead} من {days_ar(left, oblique=True)}، وزيادة {plus} درهم. "
        f"الوفر الجمركي المحتمل {number(before['duty_at_stake_per_shipment_aed'])} درهم. {qualification_ar}."
    )
    if not is_sample(s["supplier_id"]):
        en += f"\nDirectory lead · {s['supplier_id']}. Price, timing and product fit need confirmation."
        ar += f"\nمرشح من الدليل · {s['supplier_id']}. تحقق من السعر والمهلة والمواصفات."
    if research := c.get("supplier_research"):
        from cepa.discovery.casework import notice
        en += "\n\n" + notice(research)
        ar += "\n\n" + notice(research, ar=True)
    if exercise == "paired" and not is_sample(s["supplier_id"]):
        en += (f"\n\nSend the bilingual request to the registered WhatsApp contact for {code} only? "
               "Includes one follow-up on the same terms after four hours or for missing evidence. No order.")
        ar += (f"\n\nهل أرسل الطلب باللغتين إلى جهة اتصال واتساب المسجلة باسم {code} فقط؟ "
               "يشمل متابعة واحدة بالشروط ذاتها بعد أربع ساعات أو لاستكمال الإثبات. لا شراء.")
    elif exercise == "paired":
        if not route_digest(s["supplier_id"]):
            return Plan(
                "missing_test_route",
                "No test handset is configured for this supplier. I stopped before any send.",
                "لا يوجد هاتف اختبار لهذا المورد. لم أرسل شيئاً.",
            )
        en += (
            f"\n\nSend the sample request to test handset {code} only? Includes one follow-up on the same terms "
            "if there is no reply after 4 hours or the evidence needs correcting. No purchase."
        )
        ar += (
            f"\n\nهل أرسل طلب التجربة لهاتف الاختبار {code} فقط؟ يشمل متابعة واحدة بالشروط نفسها "
            "إذا لم يصل رد خلال 4 ساعات أو لزم تصحيح الأدلة. لا شراء."
        )
    elif exercise=="founder":
        from cepa.founder_replay import NAMES
        role=NAMES.get(s["supplier_id"])
        if role:
            en+=f"\n\nOriginal exercise · {role} role. Prices and documents are fictional. No company has made an offer."
            ar+=f"\n\nالتجربة الأصلية · دور {role}. الأسعار والوثائق افتراضية. لم تتقدم أي شركة بعرض."
        en+=f"\n\nRequest a quote from {s['name']} in the simulator only?"
        ar+=f"\n\nهل أطلب عرض المورد {code} في المحاكاة فقط؟"
    elif exercise in AUTOMATIC:
        en += f"\n\nRequest a simulated quote from {s['name']} only? No order."
        ar += f"\n\nهل أطلب عرضاً تجريبياً من المورد {code} فقط؟ لا شراء."
    else:
        en += "\n\nPrepare this request for forwarding? I’ll wait for the quote here. Nothing will be sent to a supplier."
        ar += "\n\nهل أجهز الطلب لتعيد توجيهه؟ سأنتظر العرض هنا. لن أرسل شيئاً للمورد."
    return Plan(
        "rank_candidates", en, ar, gate, extra={"rfq": {"en": c["rfq"]["body_en"], "ar": c["rfq"]["body_ar"]}}
    )


def _quote_wait(c, exercise):
    s = c["selected_supplier"]["name"]
    sid = c["selected_supplier_id"]
    if exercise=="founder":
        return Plan("stage_rfq",
            f"The simulated request to {s} is ready. Choose a sample PDF or attach a redacted offer. I’ll read it before recommending a next step.",
            f"جهزت طلباً تجريبياً للمورد {supplier_label(sid)}. اختر ملفاً تجريبياً أو أرفق عرضاً منقحاً. سأفحصه قبل التوصية بخطوة.")
    if exercise in AUTOMATIC:
        return Plan(
            "stage_rfq",
            f"Your request for {s} is in the simulator. I’ll check the reply against your deadline and the origin evidence.",
            f"سُجّل الطلب إلى {s} في المحاكاة. سأفحص موعد التسليم وإثبات المنشأ عند وصول الرد.",
            work=[("reply", 8.0 if exercise == "quiet" else 3.2)]
            + ([("reminder", 3.0)] if exercise == "quiet" else []),
        )
    if exercise == "paired" and not is_sample(sid):
        return Plan("stage_request", f"I queued the request for {s}. I’ll report delivery separately.",
                    f"أدرجت طلب {s} في قائمة الإرسال. سأبلغك بحالة التسليم.", work=[("reminder", 4 * 3600)])
    if exercise == "paired":
        if c["events"][-1]["event_type"] != "REQUEST_STAGED":
            return Plan(
                "check_status",
                "The test request is unchanged. I did not repeat it.",
                "لم أكرر طلب الاختبار بعد المراجعة.",
            )
        return Plan(
            "stage_test_request",
            f"I queued your sample request for test handset {sid[-1]}. I’ll report the send result separately.",
            f"أدرجت طلب التجربة لهاتف الاختبار {sid[-1]} في قائمة الإرسال. سأبلغك بنتيجة الإرسال.",
            work=[("reminder", 4 * 3600)],
        )
    return Plan(
        "prepare_forward",
        f"Forward this draft to {s} after confirming the contact. Then send me their PDF or paste “Quote:” and the terms. I’ll check the timing, cost and declaration.",
        f"أعد توجيه المسودة إلى {s} بعد التأكد من جهة الاتصال. أرسل ملف العرض أو اكتب «عرض:» متبوعاً بالشروط. سأفحص المدة والتكلفة والإقرار.",
        work=[("reminder", 4 * 3600)],
        extra={"forward": {"en": c["rfq"]["body_en"], "ar": c["rfq"]["body_ar"]}},
    )


def _evidence(c, exercise):
    q = c["latest_quote"]
    if len(q.get("negotiated", {}).get("lines", [])) > 1:
        return Plan("inspect_lots",
                    "This split has several supplier declarations. Open Supplier talks to inspect and cite each lot separately before sealing.",
                    "لهذا التوريد عدة إقرارات. افتح مفاوضات الموردين وافحص كل دفعة وسجل مرجعها قبل الختم.")
    if c["can_attest"]:
        gate = permission(c, exercise, "check")
        expiry = q.get("origin_declaration_valid_until") or "YYYY-MM-DD"
        return Plan(
            "check_declaration",
            f"I read a declaration claim. Check the actual signed declaration, full quantity and approved specification for {c['target_line_id']}. Only if you checked all three, reply with CHECKED {gate['code']} {expiry} followed by your evidence reference. This records your check only.",
            f"ورد ذكر إقرار منشأ. افحص الإقرار الموقّع والكمية الكاملة والمواصفات المعتمدة للمكوّن {c['target_line_id']}. إذا تحققت من الثلاثة، أرسل تحققت {gate['code']} {expiry} ثم مرجع الإثبات. يسجل هذا فحصك فقط.",
            gate,
        )
    reason = (q.get("hold_reasons") or ["Clarify the offer."])[0]
    if (
        exercise in AUTOMATIC
        and q.get("sample_scenario") == "expired_declaration"
        and not q.get("issues")
        and q["origin_declaration_valid_until"] < c["ship_by"]
    ):
        return Plan(
            "request_correction",
            f"I stopped the offer. The declaration expires {q['origin_declaration_valid_until']}, before shipment on {c['ship_by']}. I asked the same simulated supplier for a current declaration.",
            f"أوقفت العرض. ينتهي الإقرار في {q['origin_declaration_valid_until']} قبل الشحن في {c['ship_by']}. طلبت إقراراً سارياً من المورد التجريبي نفسه.",
            work=[("correction", 4.0)],
        )
    if exercise == "paired":
        return Plan(
            "evidence_hold",
            reason + " I’ve put this offer on hold.",
            "أوقفت العرض. أحتاج إلى رد مصحح من هاتف الاختبار نفسه قبل المتابعة.",
        )
    return Plan(
        "evidence_hold",
        reason + " Send a corrected quote here. I won’t use these terms yet.",
        "أوقفت العرض بسبب نقص أو تعارض الشروط أو إثبات المنشأ. أرسل عرضاً مصححاً هنا.",
    )


def _invoice_step(c):
    if c.get("state") in {"AWAITING_DOCUMENTS", "SCREEN_COMPLETE", "AWAITING_FINAL_APPROVAL"}:
        basis = c["doc_audit"].get("invoice_basis") or {}
        if basis.get("status") in {"needed", "stale"}:
            return (
                "Open Buyer terms and reconcile the invoice to FOB against the original charges. "
                "I’ll recheck the documents before sealing.",
                "افتح شروط المشتري وطابق الفاتورة مع قيمة فوب باستخدام مستندات التكاليف الأصلية. "
                "سأراجع المستندات قبل الختم.",
            )


def _documents(c, exercise):
    from cepa.review_remediation import declaration_before_invoice
    docs = c["doc_audit"]
    if c["state"] == "DOCUMENT_HOLD":
        # A document conflict prevents any change of supplier, even if we
        # have research leads. Never imply an offer has already passed.
        conflicts = c["verdict"].get("contradictions") or []
        if conflicts:
            first = conflicts[0]
            line = first["line_id"]
            claimed, found = first["claimed_origin"], first["conflicting_origin"]
            ref = first["doc_id"]
            ref = ref if re.fullmatch(r"[A-Za-z0-9._/-]{1,64}", ref) else ""
            doc = ref or "a source document"
            return Plan("check_documents",
                        f"Origin conflict on {line}. The bill says {claimed} and {doc} indicates {found}. "
                        "Check the factory declaration and correct the conflicting evidence in the shipment desk. "
                        "Changing suppliers cannot resolve the original conflict. Sourcing and release are paused.",
                        f"تعارض في منشأ البند {line}. تذكر القائمة {claimed} ويشير المستند {ref} إلى {found}. "
                        "راجع إقرار المصنع وصحح الأدلة المتعارضة في مكتب الشحنة. "
                        "تغيير المورد لا يحل التعارض الأصلي. التوريد والإصدار متوقفان.")
        return Plan("check_documents",
                    "The shipment documents conflict. Compare the flagged fields in the shipment desk and correct "
                    "the source documents. Sourcing and release are paused.",
                    "تتعارض مستندات الشحنة. راجع الحقول المحددة في مكتب الشحنة وصحح مستندات المصدر. التوريد والإصدار متوقفان.")
    if declaration_before_invoice(c):
        return Plan(
            "review_status",
            "The reviewer needs a replacement supplier declaration. Open Review to check and accept the "
            "corrected evidence first. Then reconcile the updated bill to FOB before signing.",
            "يحتاج المراجع إلى إقرار بديل من المورد. افتح المراجعة للتحقق من الإثبات المصحّح وقبوله أولاً. "
            "ثم طابق الفاتورة المحدّثة مع قيمة فوب قبل الختم.",
        )
    if guidance := _invoice_step(c):
        return Plan("check_documents", *guidance, extra={"invoice_review": True})
    if c.get("correction", {}).get("pending"):
        return Plan(
            "respond_to_reviewer",
            "The reviewer requested evidence. Resolve the document checks before confirming your sources.",
            "طلب المراجع أدلة إضافية. أكمل فحص المستندات قبل تأكيد المراجع.",
        )
    auto = c["sample_fields_available"] and exercise in AUTOMATIC
    missing = ", ".join(docs["absent_documents"])
    if auto:
        return Plan(
            "wait_for_files",
            "The offer fits. I’m waiting for the sample shipping documents before I can prepare the pack.",
            "العرض مناسب. أنتظر مستندات الشحن التجريبية قبل تجهيز الملف.",
            work=[("documents", 3.2)],
        )
    return Plan(
        "check_documents",
        "I’ve paused the pack. "
        + (f"Missing {missing}. " if missing else "")
        + "Send the same workbook here with the shipping fields completed. I’ll recheck the offer.",
        "أوقفت الملف. أرسل الجدول نفسه هنا بعد استكمال بيانات الشحن وسأراجع العرض.",
    )


def duty_message(economics, amount):
    from cepa.economics import lower_duty_message
    if lower := lower_duty_message(economics):
        return lower
    if economics.get("buyer_gross_aed") == 0:
        return ("No duty reduction at this value.", "لا يوجد تخفيض للرسوم عند هذه القيمة.")
    payer = economics.get("duty_payer")
    if payer == "seller":
        return (f"Under DDP at the same price, the exporter could save AED {amount} in duty.",
                f"بموجب DDP وبثبات السعر قد يوفر المصدّر {amount} درهماً من الرسوم.")
    if payer == "buyer":
        return (f"Buyer could save AED {amount} at the same price.",
                f"قد يوفر المشتري {amount} درهماً عند ثبات السعر.")
    return (f"Potential duty difference AED {amount}. Confirm who pays duty.",
            f"فرق الرسم المحتمل {amount} درهم. أكّد من يدفع الرسم.")


def _final(c):
    d, q, v = c["deal"], c["latest_quote"], c["verdict"]
    qualification, qualification_ar = basis_text(v.get("economics", {}).get("comparison_basis"))
    net, buyer = (number(d[k]) for k in ("combined_net_aed", "buyer_gross_aed"))
    cost = d["switch_cost_aed"]
    if cost > 0:
        effect = f"You pay AED {number(cost)} more."
        effect_ar = f"ستدفع {number(cost)} درهم إضافية."
    elif cost < 0:
        effect = f"You save AED {number(-cost)}."
        effect_ar = f"ستوفر {number(-cost)} درهم."
    else:
        effect = "Your cost stays the same."
        effect_ar = "لا تتغير تكلفتك."
    fit = q["lead_time_days"]
    left = remaining(c)
    supplier = c["selected_supplier"]["name"]
    pct, required = v.get("best_rvc_pct"), v.get("best_rvc_required_pct")
    passed = "The revised materials pass the origin screen."
    passed_ar = "اجتازت المواد المعدلة فحص المنشأ."
    if v.get("rvc_checks") and pct is not None and required and pct >= required:
        passed += f" Value added is {pct:.2f}% against {required:g}% required."
        passed_ar += f" القيمة المضافة {pct:.2f}٪ والمطلوب {required:g}٪."
    relief, relief_ar = duty_message(d, buyer)
    en = (
        f"{supplier} fits in {days_en(fit)} with {left-fit} to spare. {passed} "
        f"The shipping checks passed.\n\n{relief} {effect} "
        f"Combined benefit AED {net}. {qualification}. No buyer contribution is assumed."
    )
    ar = (
        f"التسليم من {supplier} خلال {days_ar(fit, oblique=True)}، ويتبقى {days_ar(left-fit)}. {passed_ar} اجتازت فحوص الشحن."
        f"\n\n{relief_ar} {effect_ar} المنفعة المشتركة {net} درهم. {qualification_ar}. لا توجد مساهمة مفترضة من المشتري."
    )
    if d.get("exporter_exw_headroom_after_aed") is not None and d["exporter_exw_headroom_after_aed"] < 0:
        short = number(-d["exporter_exw_headroom_after_aed"])
        en += f" Listed costs exceed the ex-works value by AED {short}. Renegotiate before committing."
        ar += f" التكاليف المدرجة تتجاوز سعر المصنع بمبلغ {short} درهم. تفاوض قبل الالتزام."
    return (
        en + "\n\nAcknowledge the cost and seal a review copy only? No order or filing.",
        ar + "\n\nهل تقبل التكلفة وتختم نسخة للمراجعة فقط؟ لا شراء أو تقديم رسمي.",
    )


def check_materials(c, exercise, fields):
    """A locator starts review. The next, case-bound decision signs the record."""
    reply = (c.get("correction") or {}).get("answers", {}).get("materials")
    page, label = fields["page"], fields["reference"]
    if reply and (reply["page"], reply["reference"]) != (page, label):
        raise ValueError("Use the reference and page you supplied to the reviewer.")
    gate = permission(c, exercise, "materials_seal")
    gate["materials"] = fields
    s = c["shipment"]
    header = f"{s['shipment_id']} · {s['destination_corridor']} · {s['product_hs_code']} · v{c['version']}"
    return Plan("review_materials",
                f"{header}\n{label} · page {page}. Seal the private review of the existing bill? "
                "You confirm you inspected the originals and the manufacturing and input evidence. "
                f"No supplier change, order or filing. To correct the reference use CHECKED {gate['code']} with the page and reference.",
                f"{header}\n{label} · صفحة {page}. هل تختم المراجعة الخاصة للمواد الحالية؟ "
                "تؤكد مراجعتك للأصول وأدلة التصنيع والمدخلات. بلا تغيير مورد أو طلب شراء أو تقديم رسمي. "
                f"للتعديل أرسل تحققت {gate['code']} ثم الصفحة والمرجع.",
                gate)


def decide(c, exercise):
    """Map the observed constraints to a bounded action, a wait or a human decision."""
    plan = _next_action(c, exercise)
    if (c["state"] in {"ESCALATED", "DOCUMENT_HOLD"} and not c.get("recheck_rules")
            and (report := c.get("supplier_research")) and report.get("lines")):
        from cepa.discovery.casework import notice
        plan.en += "\n\n" + notice(report)
        plan.ar += "\n\n" + notice(report, ar=True)
    return plan


def _next_action(c, exercise):
    state = c["state"]
    if c.get("recheck_rules"):
        return Plan(
            "rules_changed",
            "The rules changed. Send Recheck rules to reassess the same order and deadline. Earlier quotes stay on file. I need fresh approval before contact.",
            "تغيّرت القواعد. أرسل «راجع القواعد» لإعادة فحص الطلب بالموعد نفسه. ستبقى العروض السابقة في السجل وسأطلب موافقتك قبل أي تواصل.",
        )
    if state in REQUEST:
        return _decision(c, exercise)
    if state == "WAITING_FOR_QUOTES":
        return _quote_wait(c, exercise)
    if state == "AWAITING_EVIDENCE":
        return _evidence(c, exercise)
    if state in {"DOCUMENT_HOLD", "AWAITING_DOCUMENTS"}:
        return _documents(c, exercise)
    if state == "AWAITING_FINAL_APPROVAL":
        return Plan("review_costs", *_final(c), permission(c, exercise, "seal"))
    if state == "PACK_GENERATED":
        return Plan(
            "prepare_pack",
            f"Review pack v{c['version']} is ready. Keep the full PDF private. The chamber and origin reviewer copies are separate. Nothing was filed or sent to a chamber.",
            f"ملف المراجعة بالإصدار {c['version']} جاهز مع سجل القرار ونسخ المراجعين. لم أقدّم طلباً أو أرسل شيئاً للغرفة.",
            extra={"pack": c["seal_hash"], "version": c["version"]},
        )
    if c["verdict"]["status"] == "QUALIFIES" and not c.get("attempted_supplier_ids"):
        v = c["verdict"]
        n = v["evidence"]["national"]
        economics = v["economics"]
        code = n.get("display_code", v["product_hs_code"])
        on = n.get("as_of", v["screening_date"])
        header = f"{v['corridor']} · {code} · {on}"
        en = [header, "The current materials pass the origin screen. No supplier change needed."]
        ar = [header, "اجتازت المواد الحالية فحص المنشأ. لا حاجة لتغيير المورد."]
        notice = n.get("shipment_notice")
        if economics["available"]:
            basis = basis_text(economics["comparison_basis"])
            amount = number(economics["buyer_gross_aed"])
            relief, relief_ar = duty_message(economics, amount)
            if economics["comparison_basis"] == "historical":
                en.append(f"Historical comparison only · AED {amount}. Confirm current duty before quoting.")
                ar.append(f"مقارنة تاريخية فقط · {amount} درهم. تحقّق من الرسم الحالي قبل التسعير.")
            elif notice and economics["comparison_basis"] == "forecast":
                en.append(relief)
                ar.append(relief_ar)
            else:
                en.append(f"{basis[0]} · {relief}")
                ar.append(f"{basis[1]} · {relief_ar}")
        elif not c["shipment"].get("customs_value_aed") and n.get("calculation_supported"):
            en.append("Confirm a separate AED customs value to model duty.")
            ar.append("أكد قيمة جمركية مستقلة بالدرهم لتقدير الرسم.")
        elif not notice:
            en.append("Duty estimate unavailable. Confirm the applicable rates and import basis.")
            ar.append("لا يتوفر تقدير للرسوم. تحقق من النسب المطبقة وأساس الاستيراد.")
        if notice:
            en.append(notice[0])
            ar.append(notice[1])
        elif economics["comparison_basis"] != "historical":
            en.append("Verify declarations and current rules before relying on this result.")
            ar.append("راجع الإقرارات والقواعد الحالية قبل اعتماد النتيجة.")
        gate = {}
        request = c.get("materials_request") or {}
        if state == "SCREEN_COMPLETE" and request.get("ready") and calendar_day(c["ship_by"]) >= as_of_today():
            gate = permission(c, exercise, "materials_check")
            en.append(f"After checking the originals, send CHECKED {gate['code']} followed by the page and reference. I’ll ask before sealing.")
            ar.append(f"بعد مراجعة الأصول أرسل تحققت {gate['code']} ثم رقم الصفحة ومرجع الإثبات. سأطلب الموافقة قبل الختم.")
        elif guidance := _invoice_step(c):
            en.append(guidance[0])
            ar.append(guidance[1])
        elif not c["doc_audit"]["release_ready"]:
            en.append("Add the shipping documents to this bill to prepare a review copy.")
            ar.append("أضف مستندات الشحن إلى قائمة المواد لإعداد نسخة للمراجعة.")
        from cepa.economics import comparison_sources
        return Plan("screen_only", "\n".join(en), "\n".join(ar), gate, extra={
            "tariff":n.get("link"), "sources":comparison_sources(v["evidence"], rules=2, limit=5),
            **({"invoice_review":True} if _invoice_step(c) else {}),
            "comparison_basis":economics["comparison_basis"]})
    if state == "ESCALATED" and (record := c["verdict"]["evidence"].get("national", {}).get("process_check")) and record["required"]:
        en, ar = record["note"]
        if record["question"]:
            en += " Open the shipment desk to check the production record."
            ar += " افتح مكتب الشحنة للتحقق من سجل الإنتاج."
        return Plan("check_documents", en, ar, extra={"sources": [
            {"label": f"Rule 7 · p. {x['page']}", "url": x["url"], "kind":"rule"} for x in record["sources"]
        ]})
    if state == "ESCALATED" and (note := c["verdict"]["evidence"].get("indonesia_advisory")):
        from cepa.indonesia_advisory import message
        return Plan("indonesia_check", *message(note), extra={
            "sources":note["sources"], "tariff":c["verdict"]["evidence"]["national"].get("link"),
            "comparison_basis":"review"})
    if (state == "ESCALATED" and c["verdict"].get("status") == "HOLD_MISSING_ORIGIN_FACTS"
            and c["verdict"].get("blocking_questions")):
        q = c["verdict"]["blocking_questions"][0]
        return Plan("escalate", q["question_en"] + " I stopped for review. No request is authorised.",
                    q["question_ar"] + " توقفت للمراجعة. لم يُعتمد أي طلب جديد.")
    if not c["selected_supplier"] and c["candidate_suppliers"]:
        en, ar, stats = recovery.search(c)
        return Plan(
            "escalate",
            "I stopped before making another request. " + en,
            "توقفت قبل تقديم طلب آخر. " + ar,
            extra={"plans_checked": stats["plans_checked"]},
        )
    return Plan(
        "escalate",
        c["next_action"] + " I stopped for review. No request is authorised.",
        "تحتاج الشحنة إلى مراجعة المعلومات والأدلة. لم يُعتمد أي طلب جديد.",
    )


def quote_turn(c, q):
    s = supplier_label(q["supplier_id"])
    if q.get("supplier_ids"):
        s = " + ".join(supplier_label(sid) for sid in q["supplier_ids"])
    source = q["source"]
    label, label_ar = (
        ("Sample offer", "عرض تجريبي") if source == "sample_pdf" or q.get("negotiated", {}).get("simulated")
        else ("Received offer", "عرض مستلم")
    )
    if not q["issues"]:
        price = number(q["quoted_price_aed"])
        days = q["lead_time_days"] or "—"
        en = f"{label} {s} · AED {price} · {days_en(days)} to deliver"
        ar = f"{label_ar} {s} · {price} درهم · التسليم خلال {days_ar(days, oblique=True)}"
    else:
        en = f"{label} {s} · terms need clarification"
        ar = f"{label_ar} {s} · الشروط بحاجة إلى توضيح"
    return {
        "en": en,
        "ar": ar,
        "quote": q["index"],
        "tool": "read_quote",
        "simulated": source == "sample_pdf" or bool(q.get("negotiated", {}).get("simulated")),
    }
