"""An exporter catching up after an interruption. No decisions or scheduling."""
from __future__ import annotations

import re

from cepa.duration_text import days_ar, days_en
from cepa import channel_store
from cepa.case_store import _fetch, transaction
from cepa.channel_policy import ref
from cepa.intent import normalize
from cepa.negotiation_policy import days_left, delivery_confirmed, elapsed
from cepa.negotiation_words import LABELS, dispatch
from cepa.schedules import as_of_today
from cepa.suppliers import short_id, supplier_label


# Only an entire catch-up question is accepted. A condition, approval, change
# or unrelated referent must stay in the ordinary permission / question path.
_GREETING = re.compile(
    r"^(?:(?:hi|hey|hello|sorry|please|مرحبا|السلام عليكم|لو سمحت) )?"
    r"(?:(?:(?:i m|im|i am|we re|we are) (?:back|back online)|back (?:now|online)|"
    r"(?:i )?just (?:landed|got back|got off (?:a|the|my) (?:flight|plane))|"
    r"(?:i |we )?(?:got |was |were )?(?:disconnected|cut off)|"
    r"(?:(?:الحين|توي|انا) )?(?:رجعت|عدت|رجعنا|وصلت)|انقطع الاتصال)(?: now)?(?: |$))?"
)
_PROGRESS = re.compile(
    r"(?:where (?:are we(?: (?:up to|at))?|do we stand|did we (?:get to|leave (?:off|it)))"
    r"(?: (?:on|with) (?:this|the|my|our) (?:shipment|negotiation|case|order))?|"
    r"(?:(?:can|could) (?:we|you) )?(?:pick up|continue) (?:from )?where we left off|"
    r"(?:any|what s the|what are the|give me the) (?:latest )?(?:news|updates?|latest)"
    r"(?: (?:on|from) (?:our |the |my |this )?(?:shipment|suppliers?|negotiations?|case))?|"
    r"(?:what (?:did i miss|happened|has happened|has changed)|remind me what you did|catch me up|"
    r"bring me up to speed|what s changed|what s been happening|what have i missed)"
    r"(?: while i was (?:away|out|offline))?|"
    r"(?:what(?: is| s)? (?:holding (?:us|this|things) up|next(?: for me)?|the next (?:step|thing i (?:have|need) to do))|"
    r"(?:what|which (?:steps?|decision)) (?:do i (?:need to|have to) do|needs? my (?:approval|attention))|"
    r"do (?:we|i) (?:still )?need (?:to do (?:anything|something)|delivery confirmation)|"
    r"are we (?:stuck|blocked|still (?:talking to|negotiating with|waiting (?:for|on)) (?:the |our )?suppliers?)|"
    r"are (?:the |our |my )?(?:talks|negotiations) (?:still )?(?:active|paused|running|stopped)|"
    r"(?:which|what) (?:quote|offer|supplier|price) (?:did i (?:approve|choose|select)|have i (?:approved|signed off on))|"
    r"have (?:i|we) (?:already )?(?:ordered anything|committed to anything|placed an order))|"
    r"(?:who(?:m)?(?: s| is| are (?:we|you))?|what are we) (?:still )?(?:waiting(?: for| on)?|yet to (?:reply|respond))"
    r"(?: (?:us|(?:supplier |المورد )?[a-zء-ي])(?: (?:or|ولا) (?:supplier |المورد )?[a-zء-ي])?)?|"
    r"(?:which (?:supplier|vendor)s?|who|has (?:anyone|anybody|any supplier)|have (?:the |any )?suppliers)"
    r"(?: (?:has|have|hasn t|haven t|still hasn t|didn t))? "
    r"(?:got(?:ten)? back(?: to (?:us|you|me))?|responded|answered(?: us)?|replied|withdrawn|pulled out|dropped out)|"
    r"(?:did we hear|have we heard)(?: back)?(?: from (?:anyone|any of them|the suppliers))?|"
    r"(?:which (?:supplier|vendor)s?|who) (?:is|are) (?:still )?(?:outstanding|unresponsive|left to respond)|"
    r"(?:is (?:anyone|a supplier|any supplier) (?:about|due) to (?:get|receive) a reminder|"
    r"when (?:is|s) (?:the |our |my )?next (?:check|follow up|reminder)|"
    r"(?:who|which suppliers?) (?:is|are) (?:due|getting) (?:a |the )?reminders?)|"
    r"(?:وين|لوين|الي وين|لاين) (?:وصلنا|وقفنا)|(?:شو|ايش|وش|شنو|ماذا) (?:صار|حدث)(?: وانا (?:غايب|غائب))?|"
    r"(?:شو|وش|ايش|شنو|ما) (?:باقي علي|المطلوب مني|الخطوة (?:الجاية|التالية)|اخر (?:الاخبار|التطورات|المستجدات))|"
    r"(?:عطني|اعطيني|اعرض|وريني) (?:ملخص|اخر) (?:الوضع|الشحنة|التفاوض|المستجدات)|"
    r"(?:مين|من) (?:اللي )?(?:ناطرين|ننتظر|رد|انسحب|ما رد|لم يرد|باقي)(?: يرد)?(?: علينا)?|"
    r"(?:هل )?(?:حد|احد|اي مورد) رد(?: علينا)?(?: من الموردين)?|كم مورد (?:باقي )?(?:ما رد|لم يرد)|"
    r"متي (?:موعد )?(?:التذكير|المتابعة|المراجعة) (?:التالي|القادم|التالية|القادمة)|"
    r"(?:هل )?(?:في شي لازم اوافق عليه|التزمنا بشي|قدمنا طلب|التفاوض (?:موقوف|شغال|مستمر))|"
    r"علقنا التفاوض ولا للحين نراسلهم)"
    r"(?: right now| now| yet| today| so far| since i (?:left|dropped off)| please| الحين| الان| للحين)?"
)


def catch_up(text):
    if not text or len(text) > 225:
        return False
    phrase = normalize(text)
    rest = _GREETING.sub("", phrase, count=1)
    return bool(_PROGRESS.fullmatch(rest) or (not rest and re.search(r"\b(?:back|رجعت|رجعنا|عدت)\b", phrase)))


def _steps(c, spec, stage):
    if spec.get("selection_held"):
        return spec["headline"]["en"], spec["headline"]["ar"]
    if stage == "shipment_paused":
        return ("Shipment paused. Send “Resume” to recheck it. Supplier contact needs separate permission.",
                "الشحنة متوقفة. أرسل «استئناف» لمراجعتها. التواصل مع الموردين يحتاج إذنا منفصلا.")
    if stage in {"expired", "stale", "revoked", "superseded"}:
        return ("Authority is no longer current. Review the timing and issue a fresh mandate before contact.",
                "لم يعد التفويض ساريا. راجع المهلة وأصدر تفويضا جديدا قبل التواصل.")
    if stage == "paused":
        return ("Negotiation paused. Review and explicitly approve resuming the mandate before any further requests.",
                "التفاوض متوقف. راجع التفويض واعتمد استئنافه صراحة قبل أي طلب آخر.")
    if stage == "draft":
        return ("Draft only. Review recipients and limits before approving a request.",
                "مسودة فقط. راجع المستلمين والحدود قبل اعتماد الطلب.")
    choice = next((o for o in spec["options"] if o["option_id"] == spec.get("selected")), None)
    if stage == "sealed":
        return ("Review copy sealed. Check its verification receipt and supporting evidence.",
                "خُتمت نسخة المراجعة. تحقق من إيصال التوثيق والأدلة.")
    if stage == "selected" and choice:
        names = " + ".join(choice["names"])
        if c["state"] == "AWAITING_FINAL_APPROVAL":
            return (f"{names} selected. Review costs and the final record before sealing.",
                    f"تم اختيار {names}. راجع التكلفة والسجل النهائي قبل الختم.")
        return (f"{names} selected for inspection. Check the original declaration, quantity, specification and dates.",
                f"تم اختيار {names} للفحص. تحقق من أصل الإقرار والكمية والمواصفات والتواريخ.")
    if spec.get("recheck"):
        return ("The comparison changed. Send “Reassess offers” before selecting.",
                "تغيرت المقارنة. أرسل «أعد تقييم العروض» قبل الاختيار.")
    best = next((o for o in spec["options"] if o["option_id"] == spec.get("preferred") and o["eligible"]), None)
    if best:
        refs = " + ".join(short_id(line["supplier_id"]) for line in best["lines"])
        return (f"No supplier selected. For the leading offer, send “Review offer {refs}”.",
                f"لم تحدد موردا. لفحص العرض المتصدر أرسل «راجع عرض {refs}».")
    if spec.get("pending_suppliers"):
        return spec["headline"]["en"], spec["headline"]["ar"]
    if any(peer["state"] == "awaiting" for peer in spec["peers"].values()):
        return ("No eligible offer yet. Awaiting supplier information.",
                "لا عرض مؤهلا بعد. ننتظر معلومات الموردين.")
    return ("No eligible offer and no further request pending. Revisit the limits or seek new evidence.",
            "لا عرض مؤهلا ولا طلب آخر معلق. راجع الحدود أو اطلب أدلة جديدة.")


def _focus(question, spec, stage):
    """Answer the requested operational fact before the general handoff."""
    text = normalize(question)
    held = spec.get("pending_suppliers", ())
    if re.search(r"\b(?:ordered|placed an order|committed|التزمنا|قدمنا طلب)\b", text):
        return ("No purchase or payment. Approvals here cover enquiries and a review record only.",
                "لا شراء ولا دفع. الموافقات هنا تخص الاستفسارات وسجل المراجعة فقط.")
    if re.search(r"\b(?:withdrawn|pulled out|dropped out|انسحب)\b", text):
        withdrawn = [supplier_label(k) for k, peer in spec["peers"].items() if peer["state"] == "withdrawn"]
        if withdrawn:
            return f"Withdrawn · {', '.join(withdrawn)}.", f"انسحب · {'، '.join(withdrawn)}."
        return "No current withdrawal recorded.", "لا يوجد انسحاب مسجل حالياً."
    if re.search(r"\b(?:reminders?|next (?:check|follow up)|التذكير|المتابعة|المراجعة)\b", text):
        terms = spec["terms"]
        due = sorted((peer["next_at"], supplier_label(sid)) for sid, peer in spec["peers"].items()
                     if stage == "active" and sid not in held and peer.get("next_at") and peer["state"] == "awaiting"
                     and delivery_confirmed(peer) and peer["reminders"] < terms["max_followups"]
                     and len(peer["rounds"]) < terms["max_rounds"] and not peer.get("stopped"))
        if not due:
            return ("No reminder due for a confirmed delivery.", "لا تذكير مستحق لتسليم مؤكد.")
        when = due[0][0][:16].replace("T", " ") + " UTC"
        names = ", ".join(name for stamp, name in due if stamp == due[0][0])
        return (f"Next possible reminder · {names} · {when}. Permission and timing are checked again.",
                f"التذكير المحتمل التالي · {names} · {when}. يعاد فحص الإذن والمهلة.")
    if stage == "active":
        if re.search(r"\b(?:paused|still talking|active|stopped|علقنا|موقوف|شغال|نراسلهم)\b", text):
            return "Negotiation is active.", "التفاوض نشط."
        if re.search(r"\b(?:wait\w*|yet to|left to|hasn t|haven t|didn t|unresponsive|outstanding|"
                     r"ما رد|لم يرد|ننتظر|ناطرين)\b", text):
            names = [supplier_label(k) for k, peer in spec["peers"].items()
                     if k not in held and peer["state"] == "awaiting" and delivery_confirmed(peer)]
            if names:
                return (f"Waiting on {', '.join(names)} · {len(names)}.",
                        f"بانتظار رد {'، '.join(names)} · {len(names)}.")
            return ("No required reply outstanding on confirmed deliveries.",
                    "لا رد مطلوب معلق على الطلبات التي تأكد تسليمها.")
        if re.search(r"\b(?:got(?:ten)? back|answered|replied|responded|hear|heard|رد)\b", text):
            names = [supplier_label(k) for k, peer in spec["peers"].items() if peer["reply_count"]]
            if names:
                return (f"Replies received from {', '.join(names)}.", f"وردت ردود من {'، '.join(names)}.")
            if held:
                return ("A file arrived. Its contents have not been checked yet.",
                        "وصل ملف ولم تتم مراجعة محتوياته بعد.")
            return "No reply recorded yet.", "لم يُسجل أي رد بعد."
    return None


def answer(owner, case, text):
    """Read only the active shipment, the current mandate and its own receipts."""
    if not owner or not case.get("negotiation") or not catch_up(text):
        return None
    from cepa.negotiation import assessment
    from cepa.negotiation_continuity import single_status
    with transaction() as db:
        c = _fetch(db, case["case_id"], owner)
        spec = c.get("_negotiation")
        if not spec:
            return None
        run = channel_store.run(db, owner, c["case_id"])
        if current := single_status(c, paused=bool(run and run["paused"])):
            return {"tool": "negotiation_progress", "revision": len(c["events"]), "read_only": True,
                    "router": "OriginBridge", "en": ref(c) + " · " + current[0], "ar": ref(c) + " · " + current[1]}
        stage = spec["status"]
        day, m = as_of_today(), spec["terms"]
        if stage != "sealed":
            if run and run["paused"]:
                stage = "shipment_paused"
            elif elapsed(c, m, day):
                stage = "expired"
            elif stage in {"active", "selected"}:
                spec = assessment(owner, c, spec)
        heading = ref(c)
        lines = [_steps(c, spec, stage)]
        if focus := _focus(text, spec, stage):
            lines.insert(0, focus)
        if stage in {"active", "draft", "selected", "paused"}:
            days = days_left(c, m, day)
            lines.append((f"{days_en(days, 'calendar')} to supplier deadline. Mandate expiry {m['expires_on']}.",
                          f"مهلة المورد {days_ar(days, calendar=True)}. تاريخ انتهاء التفويض {m['expires_on']}."))
        for sid, peer in spec["peers"].items():
            name = supplier_label(sid)
            n = peer["reply_count"]
            rounds = peer["rounds"]
            row = rounds[-1] if rounds else {}
            receipt = dispatch(row["status"]) if row else None
            state = peer["state"]
            reason = LABELS.get(state, ("Needs review.", "يحتاج مراجعة."))
            if sid in spec.get("pending_suppliers", ()):
                reason = LABELS["pending_evidence"]
            elif stage == "draft":
                reason = ("No request issued.", "لم يصدر طلب.")
            elif state == "awaiting" and stage != "active":
                reason = ("No active follow-up.", "لا متابعة نشطة.")
            elif state == "awaiting" and row.get("status") == "draft":
                reason = ("Unsent request for your review.", "طلب غير مرسل للمراجعة.")
            elif state == "awaiting" and not delivery_confirmed(peer):
                reason = ("Delivery not confirmed.", "لم يتأكد التسليم.")
            elif state == "awaiting" and n:
                reason = ("Awaiting clarification.", "بانتظار توضيح.")
            elif state == "awaiting":
                reason = ("Waiting for first reply.", "بانتظار الرد الأول.")
            elif (stage == "active" and state == "ready" and row.get("purpose") == "improve"
                  and len(rounds) > peer.get("answered_through", 0)):
                reason = ("Usable offer. Optional price improvement unanswered.",
                          "عرض قابل للمراجعة. لا رد بعد على طلب تحسين السعر الاختياري.")
            en = f"{name} · {n} {'reply' if n == 1 else 'replies'} · {reason[0]}"
            ar = f"{name} · الردود {n} · {reason[1]}"
            if receipt:
                en += f" Last request · {receipt[0]}."
                ar += f" آخر طلب · {receipt[1]}."
            due = peer.get("next_at")
            if due and stage == "active" and state == "awaiting" and sid not in spec.get("pending_suppliers", ()):
                when = due[:16].replace("T", " ") + " UTC"
                en += f" Next check {when}."
                ar += f" الفحص التالي {when}."
            lines.append((en, ar))
        lines.append(("No order placed.", "لم يُقدم طلب شراء."))
        return {"tool": "negotiation_progress", "revision": len(c["events"]), "read_only": True,
                "router": "OriginBridge", "en": heading + " · " + "\n".join(line[0] for line in lines),
                "ar": heading + " · " + "\n".join(line[1] for line in lines)}
