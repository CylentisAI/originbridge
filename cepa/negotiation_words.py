"""Fixed, non-binding supplier questions and bilingual explanations for the exporter."""
from __future__ import annotations

from cepa.duration_text import days_ar, days_en
from cepa.channel_policy import number
from cepa.import_duty import basis_text
from cepa.negotiation_policy import TERMINAL, WITHHELD_TOTAL, days_left, public_line, target_day

LABELS = {
    "unsafe": ("Instruction-like or unreadable control text. Supply a clean quote.", "تعليمات أو رموز غير آمنة. نحتاج إلى عرض واضح."),
    "identity": ("The offer names a different request, component or supplier.", "العرض يشير إلى طلب أو مكوّن أو مورد آخر."),
    "origin_conflict": ("Possible conflict with UAE manufacture. Confirm origin.", "تعارض محتمل مع التصنيع الإماراتي. تحقق من المنشأ."),
    "spec": ("Different specification, facility or an unresolved fit condition.", "اختلاف في المواصفات أو المصنع أو شرط المطابقة."),
    "payment": ("Payment terms require separate human review.", "شروط الدفع تحتاج إلى مراجعة بشرية مستقلة."),
    "uncertain": ("The offer is qualified or incomplete.", "العرض مشروط أو غير مكتمل."),
    "quantity_unit": ("The unit differs from this request.", "وحدة القياس مختلفة عن المطلوب."),
    "quantity_conflict": ("The offered quantities conflict.", "الكميات المعروضة متعارضة."),
    "partial_unknown": ("Partial quantity is unclear.", "الكمية الجزئية غير محددة."),
    "moq_conflict": ("Conflicting minimum quantities.", "تعارض في الحد الأدنى للطلب."),
    "price": ("Need one firm delivered total in AED.", "يلزم سعر إجمالي ثابت بالدرهم شاملا التسليم."),
    "timing": ("Need one firm calendar delivery commitment.", "يلزم موعد تسليم مؤكد بالأيام التقويمية."),
    "validity": ("The validity dates are unclear.", "تواريخ الصلاحية غير واضحة."),
    "charges": ("Charges are missing, excluded or inconsistent.", "الرسوم ناقصة أو مستبعدة أو متعارضة."),
    "rider": ("Additional conditions are unresolved.", "شروط إضافية تحتاج إلى توضيح."),
    "pending_evidence": ("On hold until the new supplier file has been checked.",
                         "معلّق حتى فحص ملف المورد الجديد."),
    "intake_limit": ("On hold. A new reply exceeded the evidence limit. Start a fresh assessment before relying on this supplier.",
                     "معلّق. تجاوز رد جديد حد الأدلة. ابدأ تقييماً جديداً قبل الاعتماد على هذا المورد."),
    "expedite_unknown": ("Confirm the included rush fee.", "أكد رسوم التعجيل المشمولة."),
    "tooling_unknown": ("Confirm the included tooling charge.", "أكد تكلفة القوالب المشمولة."),
    "withdrawn": ("Supplier withdrew the offer.", "سحب المورد عرضه."),
    "refused": ("Supplier declined the request.", "رفض المورد الطلب."),
    "refusal_unclear": ("Supplier cannot confirm the scope.", "لم يؤكد المورد نطاق الطلب."),
    "document_conflict": ("Conflicting sources. Require an explicit, complete correction.", "تعارض بين المصادر. نحتاج إلى تصحيح صريح وكامل."),
    "unreadable": ("Could not read this reply safely.", "تعذرت قراءة الرد بأمان."),
    "voice": ("Voice transcription needs written confirmation.", "يتطلب التفريغ الصوتي تأكيدا كتابيا."),
    "restatement": ("Confirm all terms together.", "أكد جميع الشروط معا."),
    "quantity": ("Quantity is missing or outside the mandate.", "الكمية ناقصة أو تتجاوز التفويض."),
    "moq": ("Minimum order exceeds the permitted lot.", "الحد الأدنى للطلب يتجاوز الكمية المسموحة."),
    "moq_unknown": ("Confirm the minimum order.", "أكد الحد الأدنى للطلب."),
    "late": ("The delivery promise misses the available window.", "التسليم يتجاوز الفترة المتاحة."),
    "quote_expired": ("The quote has expired.", "انتهت صلاحية العرض."),
    "declaration": ("Need a signed origin declaration and its expiry.", "يلزم إقرار منشأ موقع وتاريخ انتهاء صلاحيته."),
    "expired": ("Declaration does not cover shipment.", "الإقرار لا يغطي تاريخ الشحن."),
    "uae": ("UAE manufacture is unconfirmed.", "التصنيع الإماراتي غير مؤكد."),
    "document": ("The mandate requires the actual document.", "التفويض يتطلب المستند نفسه."),
    "expedite": ("Expedited delivery exceeds the permitted fee.", "رسوم التعجيل تتجاوز الحد المسموح."),
    "tooling": ("Tooling exceeds its limit.", "تكلفة القوالب تتجاوز الحد."),
    "expired_mandate": ("No authority or delivery time remains.", "انتهى التفويض أو وقت التسليم."),
    "excluded": ("Supplier outside current authority.", "المورد خارج نطاق التفويض الحالي."),
    "shortfall": ("Insufficient quantity on its own.", "الكمية وحدها لا تكفي."),
    "split": ("Split sourcing is not authorised.", "لم يؤذن بتقسيم التوريد."),
    "investigation": ("Research only. A new mandate is needed to select.", "للبحث فقط. يلزم تفويض جديد للاختيار."),
    "budget": ("Additional cost exceeds the authorised amount.", "التكلفة الإضافية تتجاوز المبلغ المصرح به."),
    "screen": ("Revised order fails the origin or document screen.", "لم يجتز التعديل فحص المنشأ أو المستندات."),
    "tariff": ("No supported duty comparison for this line.", "لا تتوفر مقارنة رسوم مدعومة لهذا البند."),
    "terms": ("Saved commercial terms cannot support this option.", "الشروط التجارية المحفوظة لا تدعم هذا الخيار."),
    "benefit": ("Combined benefit is insufficient.", "المنفعة المشتركة غير كافية."),
    "exporter_floor": ("Exporter return is below the floor.", "عائد المصدّر أدنى من الحد المطلوب."),
    "optout": ("Supplier opted out. No further messages.", "ألغى المورد الاشتراك. لن تُرسل رسائل أخرى."),
    "claim_only": ("Declaration claimed. Original still to inspect.", "ذُكر إقرار ويجب فحص الأصل."),
    "ocr": ("Machine-read copy. Check every figure against the original.", "قراءة آلية للنسخة. راجع كل رقم مع الأصل."),
    "thin_window": ("At most one day of contingency.", "يوم احتياطي واحد على الأكثر."),
    "coordination": ("Multiple deliveries require coordination.", "يلزم تنسيق عمليات التسليم المتعددة."),
    "past_delay": ("A prior shipment had a documented delay.", "تأخير موثق في شحنة سابقة."),
    "past_gap": ("A prior shipment had missing documents.", "مستندات ناقصة في شحنة سابقة."),
    "no_validity": ("Confirm how long the price holds.", "أكد مدة ثبات السعر."),
    "check_moq": ("Confirm minimum order during the fit check.", "أكد الحد الأدنى للطلب عند فحص المطابقة."),
    "shipping_docs": ("Shipping documents remain outstanding.", "مستندات الشحن لا تزال مطلوبة."),
    "delivery_failed": ("Delivery failed. Check consent or the recipient.", "فشل التسليم. تحقق من الموافقة أو المستلم."),
    "delivery_unknown": ("Delivery uncertain. No automatic resend.", "التسليم غير مؤكد. لا إعادة إرسال تلقائية."),
    "rounds": ("Authorised rounds exhausted.", "نفدت جولات التفاوض المصرح بها."),
    "awaiting": ("Waiting for a response.", "بانتظار الرد."),
    "no_response": ("No response after permitted follow-ups.", "لا رد بعد المتابعات المأذونة."),
    "ready": ("Candidate for conditional review.", "مرشح للمراجعة المشروطة."),
}
UNITS = {"lots": "دفعات", "units": "وحدات", "sets": "أطقم", "kg": "كغ", "metres": "أمتار",
         "rolls": "لفات", "cartons": "صناديق"}
SINGULAR = {"lots": "دفعة", "units": "وحدة", "sets": "طقم", "kg": "كغ", "metres": "متر",
            "rolls": "لفة", "cartons": "صندوق"}


DISPATCH = {
    "ready": ("queued", "في الانتظار"),
    "busy": ("processing", "قيد المعالجة"),
    "retired": ("cancelled before dispatch", "أُلغي قبل الإرسال"),
    "held": ("held for quality review", "معلق لمراجعة الجودة"),
    "provider_paused": ("paused by WhatsApp", "معلق لدى واتساب"),
    "retry_wait": ("provider throttled, retry scheduled", "قيّد المزوّد الإرسال، أُدرجت إعادة محاولة"),
    "accepted": ("accepted, delivery unconfirmed", "مقبول، التسليم غير مؤكد"),
    "sent": ("sent, delivery unconfirmed", "مرسل، التسليم غير مؤكد"),
    "delivered": ("delivered", "تم التسليم"),
    "read": ("read", "تمت القراءة"),
    "failed": ("failed", "فشل"),
    "uncertain": ("unconfirmed, no retry", "غير مؤكد، لم أعد المحاولة"),
    "queued": ("queued", "في الانتظار"),
    "draft": ("unsent draft", "مسودة غير مرسلة"),
    "local": ("local simulation", "محاكاة محلية"),
}


def dispatch(state):
    return DISPATCH.get(state, ("unconfirmed", "غير مؤكد"))


def unit_label(qty, unit, *, arabic=False):
    if arabic:
        return (UNITS if 3 <= qty <= 10 else SINGULAR)[unit]
    return unit.removesuffix("s") if qty == 1 else unit


def pair(en, ar):
    return {"en": en, "ar": ar}


_TOPIC = {
    "payment": pair("Payment", "الدفع"), "charges": pair("Included costs", "التكاليف المشمولة"),
    "origin_conflict": pair("Manufacture", "التصنيع"), "quantity": pair("Quantity", "الكمية"),
    "partial_unknown": pair("Availability", "الكمية المتاحة"), "rider": pair("Other conditions", "شروط أخرى"),
    "refusal_unclear": pair("Availability", "إمكانية التوريد"),
}
_DISPOSITION = {
    "verified": pair("Verified wording", "نص مطابق"),
    "contradicted": pair("Contradicted", "متعارض"),
    "incomplete": pair("Incomplete", "غير مكتمل"),
}


def commercial_review(peer):
    """Exporter only. Cite the actual source of each statement and any earlier hold."""
    offer = peer.get("latest") or {}
    findings = []
    current = {offer.get("sha256"), offer.get("cover_sha256")}
    for earlier, key in ((True, "condition_holds"), (False, "conditions")):
        for row in offer.get(key, []):
            cover = row.get("source") == "cover"
            if earlier:
                sha = row["evidence_sha256"]
                if sha in current:
                    continue
                source = pair("Earlier cover note", "نص مرافق سابق") if cover else pair("Earlier offer", "عرض سابق")
            else:
                sha = offer.get("cover_sha256" if cover else "sha256")
                if not sha:
                    continue
                source = pair("Cover note", "النص المرافق") if cover else {
                    "pdf": pair("Quote PDF", "ملف عرض السعر"),
                    "voice": pair("Voice transcript", "تفريغ صوتي"),
                    "photo": pair("Photo", "صورة"),
                }.get(offer.get("source"), pair("Supplier reply", "رد المورد"))
            state = row["disposition"]
            if state == "verified" and (offer.get("ocr") or offer.get("source") == "voice"):
                state = "incomplete"
            findings.append({"status": state, "state": _DISPOSITION[state],
                             "topic": _TOPIC.get(row["topic"], _TOPIC["rider"]),
                             "source": source, "sha256": sha, "cover": cover,
                             "earlier": earlier, "text": row["text"]})
    # Surface conflicting exceptions before any positive statement, with
    # earlier unresolved conditions first among otherwise equal concerns.
    return sorted(findings, key=lambda row: (row["status"] == "verified", not row["earlier"]))


def _common(c, m):
    quantity, unit = m["quantity"], m["unit"]
    line = public_line(c)
    ref = f" · {line}" if line else ""
    return (
        f"{m['quality']} · {quantity:,} {unit_label(quantity, unit)}{ref}",
        f"{m['quality']} · {quantity:,} {unit_label(quantity, unit, arabic=True)}{ref}",
    )


def opening(c, m):
    en, ar = _common(c, m)
    deadline = target_day(m)
    pdf = m["evidence"] == "document_required"
    terms = " No advance payments." if m["payment"] == "no_advance" else " Identify any payment changes."
    terms_ar = " دون دفعة مقدمة." if m["payment"] == "no_advance" else " اذكر أي تغيير في شروط الدفع."
    return pair(
        f"Please quote {en}. Deliver by {deadline}. "
        "State one total in AED including delivery, insurance, tooling and any rush fees. "
        f"Confirm stock, quantity, MOQ and calendar days from order approval.{terms} "
        f"Include a dated, signed UAE origin declaration{' in a PDF' if pdf else ''} for this lot valid through {c['ship_by']}.\n"
        "Quotation only. No order or purchase commitment. Reply STOP to opt out.",
        f"نطلب عرض سعر للمكوّن {ar}. التسليم بحلول {deadline}. "
        "اذكر إجمالي الدرهم شاملا التسليم والتأمين والقوالب وأي رسوم تعجيل. "
        f"أكد المخزون والكمية والحد الأدنى للطلب والأيام التقويمية من اعتماد الطلب.{terms_ar} "
        f"أرفق إقرار منشأ إماراتيا مؤرخا وموقعا{' بصيغة PDF' if pdf else ''} لهذه الدفعة وساريا حتى {c['ship_by']}.\n"
        "لطلب السعر فقط. لا التزام بالشراء. أرسل STOP للإلغاء.",
    )


def counter(c, m, codes, day, *, remaining=None, reminder=False, topic=None, conflicts=()):
    """An allowlisted message. Never quote another supplier or reveal internal limits."""
    flags = set(codes)
    if flags & {"unsafe", "identity", "withdrawn", "refused", "expired_mandate", "excluded", "optout"}:
        return None
    paragraphs = []
    reasons = []
    available = days_left(c, m, day) - m["minimum_slack_days"]
    if available <= 0:
        return None

    def ask(reason, en, ar):
        reasons.append(reason)
        paragraphs.append((en, ar))

    if reminder:
        ask("reminder", "Following up on our quotation request. Can you confirm availability?",
            "نتابع طلب عرض السعر. هل يمكنكم تأكيد التوفر؟")
    from cepa.evidence_scope import explanation
    if correction:=explanation(conflicts):
        ask("correction",correction[0]+" State that it replaces the previous offer.",
            correction[1]+" وضح أن المستند يحل محل العرض السابق.")
    elif flags & {"document_conflict", "origin_conflict", "validity"}:
        ask("correction", "The sources disagree. Send a complete, corrected document explicitly replacing the previous offer.",
            "المصادر متعارضة. أرسل مستندا مصححا كاملا يذكر صراحة أنه يحل محل العرض السابق.")
    if "rider" in flags:
        ask("conditions", "An additional condition is unclear. Please restate the whole offer, including all charges, "
            "payment requirements, quantity and timing, in a corrected document that replaces the earlier offer.",
            "هناك شرط إضافي غير واضح. أرسل عرضا مصححا كاملا يحل محل السابق واذكر الرسوم وشروط الدفع والكمية والمدة.")
    if flags & {"late", "timing", "refusal_unclear", "thin_window"}:
        target = max(1, available - 2) if "thin_window" in flags and "late" not in flags else available
        ask("delivery", f"Can you meet {days_en(target, 'calendar')} from approval with existing inventory or a revised delivery arrangement?",
            f"هل يمكنكم التسليم خلال {days_ar(target, calendar=True, oblique=True)} من الاعتماد باستخدام المخزون أو ترتيبات تسليم أخرى؟")
        if m["allow_expedite"]:
            ask("expedite", "If faster production or express freight is possible, itemise its fee within the total.",
                "إن أمكن تعجيل الإنتاج أو الشحن فاذكر رسومه ضمن الإجمالي.")
    if flags & {"quantity", "quantity_unit", "quantity_conflict", "moq", "moq_unknown", "moq_conflict",
                "shortfall", "partial_unknown", "refusal_unclear"} or remaining:
        qty = remaining or m["quantity"]
        request = "a separate alternative for" if remaining else "the requested"
        ask("quantity", f"Can you quote {request} {qty:,} {unit_label(qty, m['unit'])} and confirm or lower your MOQ?",
            f"هل يمكنكم تقديم عرض {'بديل مستقل' if remaining else ''} لكمية {qty:,} {unit_label(qty, m['unit'], arabic=True)} وتأكيد أو خفض الحد الأدنى؟")
        if m["allow_partial"]:
            ask("partial", "If only part is available, quote its exact quantity and total separately.",
                "إن توفر جزء فقط فاذكر كميته وسعره الإجمالي بشكل منفصل.")
    if flags & {"budget", "benefit", "exporter_floor", "terms", "expedite", "tooling", "competitive"} and m["allow_price"]:
        ask("price", "Can you improve the delivered price for this volume or waive setup and rush fees?",
            "هل يمكنكم تحسين السعر لهذه الكمية شاملا التسليم أو إعفاء رسوم التجهيز والتعجيل؟")
        if m["allow_consolidation"]:
            ask("volume", "Show optional volume tiers for future consolidated orders separately. No volume commitment.",
                "وضح خصومات الكميات للطلبات المستقبلية المجمعة بشكل منفصل. لا التزام بالكمية.")
    if flags & {"spec", "late", "refusal_unclear", "moq"} and m["allow_alternatives"]:
        ask("alternative", "Identify any alternative UAE factory, equivalent specification or packaging format separately for review.",
            "اذكر أي مصنع إماراتي بديل أو مواصفات مكافئة أو شكل تعبئة بديل بشكل مستقل للمراجعة.")
    if "spec" in flags:
        ask("spec", f"Confirm the exact requested specification ({m['quality']}). Changes need separate approval.",
            f"أكد مطابقة المواصفات المطلوبة ({m['quality']}). أي تغيير يحتاج إلى موافقة منفصلة.")
    if "payment" in flags and m["payment"] == "no_advance":
        ask("payment", "Can you quote without a deposit or a change to payment terms? No payment is authorised.",
            "هل يمكنكم تقديم عرض دون عربون أو تغيير شروط الدفع؟ لا تفويض بالدفع.")
    if flags & {"expedite_unknown", "tooling_unknown", "charges", "price"}:
        ask("costs", "Provide one all-in delivered AED total. Identify included freight, insurance, tooling and rush fees.",
            "اذكر سعرا إجماليا بالدرهم شاملا التسليم وحدد رسوم الشحن والتأمين والقوالب والتعجيل المشمولة.")
    if flags & {"declaration", "expired", "document", "uae", "origin_conflict", "claim_only"}:
        ask("evidence", f"Please send the signed UAE declaration now with factory, lot and expiry covering {c['ship_by']}.",
            f"أرسل إقرار المنشأ الإماراتي الموقع الآن محددا المصنع والدفعة وتاريخ انتهاء يغطي {c['ship_by']}.")
    if flags & {"quote_expired", "no_validity"}:
        ask("validity", "Confirm a current quotation and its expiry date.", "أكد عرضا ساريا وتاريخ انتهاء صلاحيته.")
    if flags & {"uncertain", "restatement", "voice", "unreadable"}:
        ask("confirm", "Restate all terms in one firm written offer or a searchable PDF.",
            "أكد الشروط كاملة في عرض كتابي واحد واضح أو ملف PDF نصي.")
    if not paragraphs:
        return None
    # A model can prioritise an existing question, or focus an already
    # necessary clarification. It cannot trigger contact or change a fact.
    if topic and not reminder and not remaining and not {"document_conflict", "origin_conflict"} & flags:
        preferred = {"stock": "delivery", "timing": "delivery", "evidence": "evidence", "terms": "payment",
                     "price": "costs", "quantity": "quantity", "alternative": "alternative"}.get(topic)
        if topic == "stock" and "delivery" in reasons:
            paragraphs[reasons.index("delivery")] = (
                f"How many units are in stock now, and can you supply the full quantity within {days_en(available, 'calendar')}?",
                f"ما الكمية المتوفرة الآن، وهل تستطيعون توريد كامل الكمية خلال {days_ar(available, calendar=True, oblique=True)}؟")
        if topic == "alternative" and m["allow_alternatives"] and "alternative" not in reasons:
            ask("alternative", "Show any equivalent item separately with specification and factory for inspection.",
                "اذكر أي منتج مكافئ بشكل منفصل مع مواصفاته ومصنعه للفحص.")
        if topic == "quantity" and "quantity" not in reasons:
            ask("quantity", "Confirm the exact available quantity and your minimum order.",
                "أكد الكمية المتوفرة بالضبط والحد الأدنى للطلب.")
        if preferred in reasons:
            index = reasons.index(preferred)
            reasons.insert(0, reasons.pop(index))
            paragraphs.insert(0, paragraphs.pop(index))
    # Always make it clear that this is information gathering only.
    ask("scope", "Quote only. No order. Reply STOP to opt out.", "لطلب السعر فقط. لا شراء. أرسل STOP للإلغاء.")
    return {"reasons": reasons[:-1], **pair(*(" ".join(part[i] for part in paragraphs) for i in (0, 1)))}


def summary(spec):
    m = spec["terms"]
    routes = {"local": ("Offline supplier phones", "هواتف محاكاة محلية"),
              "draft": ("Unsent drafts only", "مسودات غير مرسلة فقط"),
              "paired": ("Consenting WhatsApp recipients", "مستلمون موافقون عبر واتساب")}[m["channel"]]
    labels = ", ".join(spec["peers"])
    money = number(m["max_extra_aed"])
    modes = {"balanced": ("Evidence and reliability first", "الأولوية للإثبات والموثوقية"),
             "lowest_cost": ("Lowest cost first", "الأولوية للتكلفة الأقل"),
             "fastest": ("Fastest first", "الأولوية للسرعة")}
    strategy = modes[m["strategy"]] if m["objective"] == "preference" else ("Research only", "للبحث فقط")
    permissions = [("clarify terms", "توضيح الشروط")]
    permissions += [(en, ar) for key, en, ar in [
        ("allow_price", "improve prices", "تحسين السعر"),
        ("allow_consolidation", "request future volume tiers", "طلب شرائح للكميات المقبلة"),
        ("allow_alternatives", "explore alternatives", "بحث البدائل"),
        ("allow_expedite", "ask about faster shipping", "طلب الشحن السريع"),
    ] if m[key]]
    optional = ("", "") if m["min_exporter_delta_aed"] is None else (
        f" My floor AED {number(m['min_exporter_delta_aed'])}.",
        f" الحد الأدنى لعائدي {number(m['min_exporter_delta_aed'])} درهم.")
    pdf = " PDF" if m["evidence"] == "document_required" else ""
    payment = ("No advance", "دون دفعة مقدمة") if m["payment"] == "no_advance" else (
        "Hold payment changes for review", "تعليق أي تغيير لشروط الدفع للمراجعة")
    return pair(
        f"{routes[0]} · {labels}\n{m['quality']} · {m['quantity']:,} {unit_label(m['quantity'], m['unit'])}. Delivery by {m['deliver_by']}, "
        f"reserve {m['minimum_slack_days']}d. Extra ≤ AED {money}. Joint benefit ≥ AED {number(m['min_combined_aed'])}.{optional[0]} "
        f"MOQ ≤ {m['max_moq']:,}. Partial {'yes' if m['allow_partial'] else 'no'}, split {'yes' if m['allow_split'] else 'no'}. "
        f"Rush ≤ {number(m['max_expedite_aed'])}, tooling ≤ {number(m['max_tooling_aed'])} AED. "
        f"Up to {m['max_rounds']} messages each incl. {m['max_followups']} follow-up(s) at {m['followup_hours']}h. "
        f"Expires {m['expires_on']} Dubai time or when delivery becomes infeasible. Require signed UAE{pdf} evidence. {payment[0]}.\n"
        f"{strategy[0]}. I can {', '.join(x[0] for x in permissions)}. No order, payment or filing.",
        f"{routes[1]} · {labels}\n{m['quality']} · {m['quantity']:,} {unit_label(m['quantity'], m['unit'], arabic=True)}. التسليم بحلول {m['deliver_by']}، "
        f"الوقت الاحتياطي {days_ar(m['minimum_slack_days'])}. الإضافة ≤ {money} درهم. المنفعة المشتركة ≥ {number(m['min_combined_aed'])} درهم.{optional[1]} "
        f"أدنى طلب ≤ {m['max_moq']:,}. جزئي {'نعم' if m['allow_partial'] else 'لا'}، تقسيم {'نعم' if m['allow_split'] else 'لا'}. "
        f"التعجيل ≤ {number(m['max_expedite_aed'])} والقوالب ≤ {number(m['max_tooling_aed'])} درهم. "
        f"حتى {m['max_rounds']} رسائل لكل مورد تشمل {m['max_followups']} متابعة كل {m['followup_hours']} ساعة. "
        f"ينتهي {m['expires_on']} بتوقيت دبي أو عند تعذر التسليم. يلزم إقرار إماراتي موقع{pdf}. {payment[1]}.\n"
        f"{strategy[1]}. صلاحياتي تشمل {'، '.join(x[1] for x in permissions)}. لا شراء أو دفع أو تقديم.",
    )


def recommendation(spec):
    options = spec.get("options", [])
    best = next((o for o in options if o["eligible"]), None)
    lower = []
    for row in options:
        if (row["eligible"] or not row["total_aed"] or not row["blocks"]
                or row["quantity"] != spec["terms"]["quantity"] or WITHHELD_TOTAL.intersection(row["blocks"])):
            continue
        if best and row["total_aed"] >= best["total_aed"]:
            continue
        lower.append(row)
    comparison = min(lower, key=lambda row: row["total_aed"], default=None)
    en, ar = [], []
    if comparison:
        name = " + ".join(comparison["names"])
        cause = LABELS[comparison["blocks"][0]]
        en.append(f"{name} · AED {number(comparison['total_aed'])}. {cause[0]}")
        ar.append(f"{name} · {number(comparison['total_aed'])} درهم. {cause[1]}")
    if not best:
        ended = all(p.get("state") in TERMINAL | {"rounds", "no_response", "review"} for p in spec["peers"].values())
        en.append("No offer meets your mandate." if not ended else "I’ve exhausted the authorised options. No offer meets your mandate.")
        ar.append("لا عرض يفي بتفويضك." if not ended else "استنفدت الخيارات المسموحة. لا عرض يفي بتفويضك.")
    else:
        supplier = " + ".join(best["names"])
        lead, slack = best["lead_time_days"], best["slack_days"]
        net = number((best["margin"] or {}).get("combined_delta_aed", best["deal"]["combined_net_aed"]))
        qualification, qualification_ar = basis_text((best.get("origin") or {}).get("comparison_basis"))
        origin = best["origin"]
        rvc = f"{origin['rvc_after']:.2f}%" if origin["rvc_after"] is not None else "—"
        basis = "document available" if "claim_only" not in best["risks"] else "signed declaration claimed"
        basis_ar = "المستند متاح" if "claim_only" not in best["risks"] else "ذُكر إقرار موقع"
        if "ocr" in best["risks"]:
            basis += " from machine-read text"
            basis_ar += " من نص مقروء آليا"
        rivals = [o for o in options if o["eligible"] and o["option_id"] != best["option_id"]]
        cheaper = min((o for o in rivals if o["total_aed"] < best["total_aed"]),
                      key=lambda o: o["total_aed"], default=None)
        if cheaper:
            other = " + ".join(cheaper["names"])
            problem = [risk for risk in cheaper["risks"] if risk not in best["risks"]
                       and risk in {"claim_only", "past_delay", "past_gap", "thin_window", "coordination"}]
            if spec["terms"]["strategy"] == "fastest":
                cause = (f"Delivery takes {days_en(cheaper['lead_time_days'])}.", f"التسليم خلال {days_ar(cheaper['lead_time_days'], oblique=True)}.")
            else:
                cause = LABELS[problem[0]] if problem else ("Greater delivery risk.", "مخاطر التسليم أعلى.")
            en.append(f"{other} is cheaper by AED {number(best['total_aed'] - cheaper['total_aed'])}. {cause[0]}")
            ar.append(f"{other} أقل بمبلغ {number(best['total_aed'] - cheaper['total_aed'])} درهم. {cause[1]}")
        en.append(f"I recommend reviewing {supplier} at AED {number(best['total_aed'])}. "
                  f"{days_en(lead)} with {slack} spare, {basis}. Conditional RVC {rvc}. "
                  f"Exporter cost change AED {number(best['extra_aed'])}, combined benefit AED {net}. {qualification}. "
                  "Inspect the original and confirm fit before sealing.")
        ar.append(f"أوصي بمراجعة {supplier} بسعر {number(best['total_aed'])} درهم. "
                  f"التسليم خلال {days_ar(lead, oblique=True)} والوقت الاحتياطي {days_ar(slack)}. {basis_ar}. المحتوى الإقليمي المشروط {rvc}. "
                  f"تغير تكلفة المصدّر {number(best['extra_aed'])} درهم، المنفعة المشتركة {net} درهم. {qualification_ar}. "
                  "افحص الأصل والمطابقة قبل الختم.")
    selected = spec.get("selected")
    if selected and spec["status"] == "selected" and best and selected != best["option_id"]:
        en.append("Your earlier selection remains under review. To change it, send “Withdraw selection”.")
        ar.append("اختيارك السابق ما زال قيد المراجعة. لتغييره أرسل «اسحب الاختيار».")
    return pair("\n".join(en), "\n".join(ar))
