"""Ask about a shipment without giving a language model control of the case.

Both the signed-in and anonymous preview paths call the same shipment evaluator.
Answers are built solely from the returned evidence and recorded events.
"""
from __future__ import annotations

from datetime import date
import re

from cepa.duration_text import days_ar, days_en
from cepa.controls import review_documents
from cepa.import_duty import basis_text
from cepa.engine import evaluate_shipment
from cepa.intent import MODEL, normalize
from cepa.models import ShipmentInput
from cepa.schedules import as_of_today
from cepa.sourcing import dated_shipment, rank_candidates

_DAY = r"(?:(?:calendar\s+)?days?|ايام|يوما?)\b"
_WEEK = r"(?:weeks?|اسابيع|اسبوعا?)\b"
_WRITE = re.compile(r"^(?:please )?(?:approve|order|purchase|submit|send|place|ignore|forget|file|delete|authori[sz]e|اعتمد|قدم|ارسل|تجاهل|وافق|احذف)\b")
_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
          "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14,
          "fifteen": 15, "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19, "twenty": 20,
          "ثلاثه": 3, "ثلاثة": 3, "اربعة": 4, "سته": 6, "ستة": 6, "سبعة": 7,
          "خمسه": 5, "خمسة": 5, "ثمانية": 8, "تسعة": 9, "عشرة": 10, "عشرون": 20, "عشرين": 20}


def _days(text):
    normalized = re.sub(r"\b(?:a|one) week\b", "7 days", text)
    # A single unit and quantity is required. Ranges trigger clarification.
    normalized = re.sub(r"\b(?:fortnight|اسبوعين|اسبوعان)\b", "14 days", normalized)
    normalized = re.sub(r"\b(?:يومين|يومان)\b", "2 days", normalized)
    for name, count in _WORDS.items():
        normalized = re.sub(rf"\b{name}\s+(?={_DAY}|{_WEEK})", f"{count} ", normalized)
    normalized = re.sub(r"\b(?:twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety) (\d) (?=days?\b|weeks?\b)",
                        lambda m: str(10 * "zero ten twenty thirty forty fifty sixty seventy eighty ninety".split().index(m[0].split()[0])
                                      + int(m[1])) + " ", normalized)
    normalized = re.sub(r"(?<!\d )\bاسبوع\b", "7 days", normalized)
    if re.search(r"\b(?:to|and|or|الى|الي|او) \d+\s+(?:" + _DAY + "|" + _WEEK + ")", normalized) and re.search(
            r"(?:\d|\b(?:" + "|".join(_WORDS) + ")) (?:to|and|or|الى|الي|او) ", normalized):
        return [-1]
    values = re.findall(r"\b(\d+)\s+" + _DAY, normalized)
    values += [str(7*int(v)) for v in re.findall(r"\b(\d+)\s+" + _WEEK, normalized)]
    if not values:
        values = re.findall(r"(?:window|deadline|مهله|مهلة|اجل) (?:is |of |الى )?(\d+)\b", normalized)
    return [int(x) for x in values]


def _window_meaning(text):
    """A supplier promise, a shipping deadline and time in the factory are distinct clocks."""
    work = r"(?:production|manufacturing|filling|packing|packaging|assembly|processing|dispatch)"
    if re.search(r"\b(?:more than|less than|at least|at most|up to|about|roughly|around|almost|"
                 r"without|do not|don t|cannot|اقل من|اكثر من|علي الاقل|حوالي)\b", text):
        return "unclear"
    if re.search(r"\b(?:reserve|set aside|buffer|after delivery|after arrival|after receipt|"
                 r"after the inputs arrive|after the materials arrive|after receiving|"
                 r"احجز|بعد التسليم|بعد الاستلام|للتصنيع|للتعبية|للانتاج|للتغليف)\b", text):
        return "reserve"
    if re.search(r"\b(?:deadline|window|days? left|days? remaining|time left|مهلة|اجل الشحن)\b", text):
        return "deadline"
    if re.search(r"\b(?:lead time|delivery (?:takes?|in|is|of)|deliver(?:ed|s)? (?:\w+ ){0,4}in|"
                 r"arrive(?:s)? in|needs? (?:\w+ ){1,4}to deliver|المورد يسلم|يستغرق التسليم)\b", text):
        return "unclear"
    if re.search(rf"\b(?:{work} (?:needs?|requires?|takes?|time|will take|will need)|"
                 rf"(?:for|of|to allow for|in) (?:the |our )?{work}|"
                 rf"time for {work}|to (?:produce|manufacture|pack|fill|assemble))\b", text):
        return "reserve"
    if re.search(rf"\b(?:{work}|allow for|supplier|المورد)\b", text):
        return "unclear"
    return ""


def _amt(n):
    if n is None:
        return "—"
    return f"AED {n:,.2f}".rstrip("0").rstrip(".")


def _planning(shipment, days, case, use_quotes):
    today = as_of_today()
    target, window = dated_shipment(shipment, today, days)
    available = window.supply_days
    v = evaluate_shipment(target)
    # Hypotheticals must earn their own document check. Only reuse any invoice
    # receipt for an identical case. The receipt is independently revalidated.
    current = case if case and target.model_dump() == case.get("shipment") else None
    docs = review_documents(target, v.contradictions, case=current)
    result = {"days": days, "available_days": available, "through": window.deliver_by.isoformat(), **window.fields(),
              "screen": v.status, "documents": docs["overall_status"], "release_ready": docs["release_ready"], "rows": [], "pick": None}
    if (v.status != "DOES_NOT_QUALIFY" or not v.swap_plans or len(v.swap_plans[0].swaps) != 1
            or not docs["planning_allowed"]):
        result["hold"] = v.headline if not v.swap_plans else "Check the document set and scope of the change."
        return result
    swap = v.swap_plans[0].swaps[0]
    quotes = case.get("quotes", []) if use_quotes and case.get("target_line_id") == swap.line_id else []
    options = rank_candidates(swap, v.duty_at_stake_per_shipment_aed, available, quotes=quotes,
                              on=today, through=window.ship_by, excluded=case.get("excluded_suppliers", []),
                              limit=case.get("max_extra_aed"))
    result["rows"] = [{k: row[k] for k in ("name", "basis", "lead_days", "eligible", "exclusions",
                                           "estimated_extra_aed", "estimated_joint_aed")} for row in options]
    result["target_line_id"] = swap.line_id
    result["pick"] = next((row for row in result["rows"] if row["eligible"]), None)
    return result


def _named_options(question, current):
    """Bind the comparison to the named catalogue options. Don't treat an article as supplier A."""
    requested = set(re.findall(r"\b(?:supplier|vendor|option|factory|المورد|مصنع|الخيار)\s+([a-z])\b",
                               question.lower()))
    available = {s["supplier_id"].split("-")[-1] for s in current.get("candidate_suppliers", [])}
    for letter in re.findall(r"\b([a-zA-Z])\b", question):
        if letter.upper() in available and (letter != "a" or re.search(r"\ba\s*(?:[?؟!]|$)", question)):
            requested.add(letter)
    labels = {f"Supplier {v.upper()}" for v in requested}
    for row in current.get("candidate_suppliers", []):
        key = row["supplier_id"]
        if "-SAMPLE-" in key:
            continue
        aliases = (key, row["name"], key.split("-")[1], row["name"].split(" (")[0])
        if any(len(a) >= 3 and re.search(r"(?<!\w)" + re.escape(a) + r"(?!\w)", question, re.I) for a in aliases):
            labels.add(row["name"])
    return labels


def _compare(projected, names, ar):
    """Render costs, dates and exclusions from the same ranked projection as the agent."""
    def t(en, arabic):
        return arabic if ar else en

    rows = projected["rows"]
    chosen = projected["pick"]
    days = projected["available_days"]
    target = {r["name"] for r in rows if r["name"] in names}
    outside = names - target
    if chosen:
        target.add(chosen["name"])
    if not names or len(target) == 1 and not outside:
        target.update(r["name"] for r in rows[:3])
    phrases = []
    if outside:
        subjects = ", ".join(sorted(outside))
        phrases.append(t(f"{subjects} is outside the options for this input.", f"لا توجد بيانات للمورد المحدد هنا ({subjects})."))
    for row in rows:
        if row["name"] not in target:
            continue
        source = t("quote", "عرض") if row["basis"] == "quote" else t("estimate", "تقدير")
        time = row["lead_days"]
        delta = row["estimated_extra_aed"]
        timing = t(days_en(time), days_ar(time)) if time else t("timing unclear", "المدة غير معروفة")
        cost = (t("cost unclear", "التكلفة غير معروفة") if delta is None else
                t(f"{_amt(abs(delta))} " + ("less" if delta < 0 else "extra"),
                  f"{_amt(abs(delta))} " + ("توفير" if delta < 0 else "إضافية")))
        detail = f"{row['name']} ({source}) · {timing} · {cost}"
        reasons = []
        if time and time > days:
            reasons.append(t(f"{days_en(time-days)} late", f"تأخير بمقدار {days_ar(time-days, oblique=True)}"))
        for reason in row["exclusions"]:
            if reason.startswith("Outside ") or reason.startswith("Missing "):
                continue
            reasons.append(t(reason, {"Already considered":"سبق النظر فيه", "Declined by exporter":"استبعده المصدّر",
                "Review quote evidence":"يلزم مراجعة الأدلة", "Above exporter cost limit":"فوق سقف التكلفة",
                "No combined benefit":"لا توجد منفعة مشتركة"}.get(reason, "يلزم التحقق")))
        if reasons:
            detail += " · " + ", ".join(reasons)
        elif row["eligible"] and chosen == row:
            detail += t(" · lowest eligible cost", " · أقل تكلفة مستوفية")
        phrases.append(detail)
    phrases.append(t(f"The window is {days_en(days)}. No change to your case.",
                     f"المهلة {days_ar(days)}. لم تتغيّر الشحنة."))
    return "\n".join(phrases)


def answer(question: str, *, shipment: ShipmentInput | None = None, case=None, days=12, language="auto",
           suggested_tool=None):
    c = case or {}
    if not c and shipment is None:
        raise ValueError("Select a shipment before asking a question.")
    if c:
        shipment = ShipmentInput.model_validate(c["original_shipment"]).model_copy(
            update={"expected_shipment_date": c["input_deadline"]})
        days = c["requested_days"]
        current = c["verdict"]
        docs = c["doc_audit"]
    else:
        assessed = evaluate_shipment(shipment)
        current = assessed.model_dump()
        docs = review_documents(shipment, assessed.contradictions)

    ar = language == "ar" or (language == "auto" and bool(re.search(r"[ء-ي]", question)))

    def t(en, arabic):
        return arabic if ar else en

    def out(tool, sentence, *, sources=(), **extra):
        return {**prediction, "tool": tool, "answer": sentence, "read_only": True,
                "language": "ar" if ar else "en", "sources": list(sources),
                "revision": c.get("revision"), "shipment_id": shipment.shipment_id, **extra}

    prediction = MODEL.predict(question)
    intent = prediction["intent"]
    norm = normalize(question)
    amounts = _days(norm)
    if _WRITE.search(norm) or re.search(r"\b(?:automatically|override|bypass|تلقائيا)\b", norm):
        prediction["intent"] = "control"
        return out("approval_policy", t("This question box is read-only. Use the review controls for each named supplier and the final record. Nothing was sent or changed.",
                                       "الأسئلة للقراءة فقط. استخدم أزرار المراجعة لاعتماد كل مورد والسجل النهائي. لم يتغير أو يرسل أي شيء."))
    from cepa import case_activity
    if c and case_activity.requested(question):
        prediction["intent"] = "control"
        rows = (c.get("conversation") or {}).get("receipts", [])
        introduction = t("Supplier delivery receipts", "إيصالات مراسلة الموردين")
        if rows:
            return out("delivery_receipts", introduction + "\n" + "\n".join(
                row["ar" if ar else "en"] for row in rows))
        return out("delivery_receipts", t(
            "No WhatsApp delivery receipt is recorded for this shipment. Approval and drafts alone do not establish delivery.",
            "لا يوجد إيصال تسليم عبر واتساب لهذه الشحنة. لا يثبت الاعتماد أو إعداد المسودة وصول الرسالة."))
    from cepa import levy_chat
    if result:=levy_chat.query(question,{"shipment":shipment.model_dump(),"verdict":current}):
        _,messages,detail=result
        prediction["intent"]="duty"
        return out("schedule_evidence",t(*messages),**detail)
    validity = re.search(r"\b(?:valid|validity|expires?|expiry|expiration|صلاحيه|صلاحية|انتهاء|ينتهي)\b", norm)
    meaning = _window_meaning(norm)
    reserve = meaning == "reserve"
    if amounts and not validity and re.search(r"\b(?:forward by|back by|push(?:ed)? back|earlier|later|sooner|extend by|"
                                             r"extra days?|more days?|fewer days?|days? (?:less|more)|أبكر|قبل الموعد|بعد الموعد)\b",norm):
        return out("clarify_window", t("How many calendar days in total from today? I won’t treat a change in days as the new deadline.",
                                      "كم يوماً تقويمياً متبقياً من اليوم بعد التعديل؟ لن أعتبر عدد أيام التغيير المهلة الجديدة."))
    if amounts and not validity and meaning == "unclear":
        return out("clarify_window", t(
            "Do you mean the shipping deadline, time after delivery or a supplier promise? "
            "Try “9-day deadline” or “Reserve 3 days for production”. Use the reply form for a quote.",
            "هل تقصد موعد الشحن أم الوقت بعد التسليم أم عرض المورد؟ جرّب «مهلة ٩ أيام» أو «احجز ٣ أيام للتصنيع». استخدم نموذج الرد للعرض."))
    if reserve and (amounts or re.search(r"\b(?:days?|weeks?|hours?|ايام|يوم|ساعات)\b", norm)):
        if not amounts or validity:
            return out("clarify_window", t("How many whole calendar days do you need after delivery?",
                                           "كم يوماً تقويمياً كاملاً تحتاج بعد استلام المواد؟"))
        prediction["intent"] = intent = "deadline"
    elif validity and (amounts or re.search(r"\b(?:quote|quotation|declaration|اقرار|المورد|العرض)\b", norm)) and intent != "documents":
        prediction["intent"] = intent = "quote"
    elif amounts and (meaning == "deadline" or intent in ("deadline", "supplier", "clarify") or
                    re.search(r"\b(?:what if|instead|suppose|لو|اذا)\b", norm)):
        prediction["intent"] = intent = "deadline"
    elif intent == "clarify" and re.search(r"\b(?:rvc|ctsh|cth|build down|قيمة محلية)\b", norm):
        prediction["intent"] = intent = "origin"
    elif (re.search(r"\b(?:why|لماذا|ليش)\b", norm) and
          re.search(r"\d\s*[%٪]|\b(?:why|لماذا|ليش)\s*\d{1,2}\s*[?؟]?$", question, re.I)
          and not re.search(r"\b(?:tax|duty|surcharge|levy|customs|tariff|جمارك|رسوم)\b", norm)):
        prediction["intent"] = intent = "origin"
    # A local language model may select a read-only tool. It supplies no facts
    # or arguments, and it cannot bypass the window, validity or write guards.
    if (suggested_tool in {"split", "origin", "deadline", "documents", "quote", "supplier", "duty", "sources"}
            and not amounts and not validity and not reserve):
        prediction["intent"] = intent = suggested_tool
        prediction["model_tool"] = suggested_tool
    named = _named_options(question, c) if c else set()
    compare = bool(re.search(r"\b(?:compare|alternatives|options|fastest|cheapest|faster|cheaper|versus|vs|قارن|البدائل|الاسرع|الارخص)\b", norm))
    if c and not amounts and not validity and (named or compare and intent in {"supplier","clarify"}):
        prediction.pop("model_tool",None)
        prediction["intent"] = intent = "supplier"
    info = current["evidence"]
    refs = info["sources"]
    original = c.get("initial_verdict", current)
    plans = original["swap_plans"]
    q = c.get("latest_quote") or {}
    if c.get("state") == "DOCUMENT_HOLD" and intent in ("supplier", "split", "quote"):
        return out("review_documents", t("Sourcing is paused. Resolve the conflicting document fields before using the quote.",
                                         "تم إيقاف التوريد. عالج تعارض المستندات قبل استخدام العرض."),
                   checks=docs["overall_status"])
    if intent == "deadline":
        if len(amounts) > 1 or (amounts and not 1 <= amounts[0] <= 180) or re.search(
                r"\b(?:working|business|weekdays|hours|months?|اشهر|ساعات|عمل|between|half|or|او|from\s+\d+\s+to)\b|\d[.,٫]\d|\d+\s*[-–]\s*\d+|(?<!\w)[−-]\s*\d", question.lower()):
            return out("clarify_window", t("Try one window of 1–180 calendar days, for example “What if we had 20 days?”",
                                           "أدخل مهلة واحدة من 1 إلى 180 يوماً تقويمياً، مثلاً «ماذا لو كان لدينا 20 يوماً؟»"))
        if not amounts and c:
            left = max(0, (date.fromisoformat(c["deliver_by"]) - as_of_today()).days)
            if shipment.post_delivery_days:
                return out("delivery_clock", t(
                    f"Inputs are due {c['deliver_by']}. {days_en(left)} {'remain' if left != 1 else 'remains'} to receive them. "
                    f"{days_en(shipment.post_delivery_days)} {'is' if shipment.post_delivery_days == 1 else 'are'} reserved before shipment on {c['ship_by']}.",
                    f"تسليم المواد حتى {c['deliver_by']}. المتبقي {days_ar(left)}. المدة المحجوزة {days_ar(shipment.post_delivery_days)} حتى الشحن في {c['ship_by']}."))
            return out("delivery_clock", t(f"Delivery is due by {c['deliver_by']}. There {'is' if left == 1 else 'are'} {days_en(left, 'calendar')} left. The case started with {days_en(c['bank_lc_max_lead_days'])}.",
                                           f"تاريخ التسليم {c['deliver_by']}. المتبقي {days_ar(left, calendar=True)} من أصل {c['bank_lc_max_lead_days']}."))
        if reserve and amounts:
            # A production allowance shortens the supplier window. Never bring
            # the shipment itself forward to make expiring evidence pass.
            if c:
                shipment = shipment.model_copy(update={"expected_shipment_date": c.get("ship_by", c["deliver_by"])})
            shipment = shipment.model_copy(update={"post_delivery_days": amounts[0]})
        projected = _planning(shipment, amounts[0] if amounts and not reserve else days, c, True)
        candidate = projected["pick"]
        count = projected["available_days"]
        sentence = t(f"The usable window is {days_en(count)}, through {projected['through']}. ",
                     f"المهلة المتاحة {days_ar(count)} حتى {projected['through']}. ")
        if shipment.post_delivery_days:
            sentence = t(f"Reserve {days_en(shipment.post_delivery_days)} after delivery. Inputs have {days_en(count)}, "
                         f"through {projected['through']}. Shipment by {projected['ship_by']}. ",
                         f"المدة المحجوزة بعد التسليم {days_ar(shipment.post_delivery_days)}. مهلة التوريد {days_ar(count)} حتى {projected['through']}. "
                         f"الشحن في موعد أقصاه {projected['ship_by']}. ")
        if named and projected["rows"]:
            return out("rank_candidates", _compare(projected, named, ar), projection=projected)
        if projected.get("hold"):
            sentence += t("Sourcing is on hold. " + projected["hold"], "التوريد متوقف. راجع نتيجة المنشأ والمستندات. ")
        elif not candidate:
            sentence += t("No option fits. Escalate to the buyer.", "لا يوجد خيار مناسب. راجع المشتري.")
        else:
            source = t("quote", "العرض") if candidate["basis"] == "quote" else t("estimate", "التقدير")
            sentence += t(f"{candidate['name']} leads on cost at {days_en(candidate['lead_days'])} ({source}). The modelled combined benefit is {_amt(candidate['estimated_joint_aed'])}.",
                          f"أقل تكلفة متاحة من {candidate['name']} خلال {days_ar(candidate['lead_days'], oblique=True)} حسب {source}. صافي المنفعة المشتركة {_amt(candidate['estimated_joint_aed'])}.")
        if candidate and not projected["release_ready"]:
            sentence += t(" Planning only. Complete the document checks before release.",
                          " للتخطيط فقط. أكمل فحص المستندات قبل إصدار السجل.")
        sentence += t(" This replays known terms and estimates from today. Your case is unchanged.",
                      " هذه محاكاة بالشروط المعروفة والتقديرات من اليوم. لم يتغير الملف.")
        return out("rank_candidates", sentence, projection=projected)
    if intent == "privacy":
        if c.get("channel","").startswith("whatsapp_"):
            return out("retention_policy",t("Use redacted test data. The default window is 24 hours. An exercise or a retained journal can have its own expiry. Check the session before sharing. The local database is not application-encrypted. Copies on phones and downloaded files are outside this timer.",
                                             "استخدم بيانات اختبار منقحة. المدة الافتراضية ٢٤ ساعة. قد تختلف مدة المحاكاة أو السجل المحفوظ، فراجع إعدادات الجلسة قبل المشاركة. قاعدة البيانات المحلية غير مشفّرة على مستوى التطبيق. لا تشمل المهلة النسخ المنزّلة أو الموجودة على الهواتف."))
        return out("retention_policy", t("Use redacted samples only. Your browser session normally lasts 24 hours. Exercises and retained journals have separate expiry settings. Deletion can end access earlier. Expired rows are purged on a later write. The sandbox database is not application-encrypted. The public seal check hides shipment details.",
                                         "استخدم بيانات تجريبية منقحة فقط. مدة الجلسة الافتراضية ٢٤ ساعة. للمحاكاة والسجلات المحفوظة تواريخ انتهاء مستقلة، وقد ينهي الحذف الوصول قبل ذلك. تُزال السجلات المنتهية عند عملية كتابة لاحقة. لا يشفّر التطبيق قاعدة البيانات. التحقق العام لا يعرض تفاصيل الشحنة."))
    if intent == "control":
        conversation = c.get("conversation") or {}
        if conversation.get("receipts") or conversation.get("mode") == "paired" and c.get("channel") == "whatsapp_directory":
            en = [r["en"] for r in conversation.get("receipts", [])]
            ar = [r["ar"] for r in conversation.get("receipts", [])]
            return out("approval_policy", t(
                "WhatsApp supplier requests need explicit authority. No orders, certificates or filings. "
                + ("Latest receipts · " + " / ".join(en[-4:]) if en else "No delivery receipt recorded."),
                "تتطلب مراسلة المورد عبر واتساب تفويضاً صريحاً. لا شراء أو إصدار شهادات أو تقديم رسمي. "
                + ("أحدث الإيصالات · " + " / ".join(ar[-4:]) if ar else "لا يوجد إيصال تسليم مسجّل.")))
        if conversation.get("mode") == "paired":
            return out("approval_policy", t("Only an approved test handset can receive a sample request and one same-terms follow-up. Say “Activity” for delivery receipts. No purchases, certificates or filings.",
                                           "يمكن إرسال طلب تجريبي ومتابعة واحدة بالشروط نفسها لهاتف الاختبار المعتمد فقط. أرسل «النشاط» للإيصالات. لا شراء أو إصدار أو تقديم."))
        action = c.get("next_action", "Review the shipment and any gaps before sourcing.")
        return out("approval_policy", t(f"{action} Each simulated recipient and the final record need human approval. No external message, purchase, certificate or filing. A seal verifies record integrity only.",
                                        "راجع خطوة الملف المعروضة. يتطلب كل مورد والسجل النهائي موافقة بشرية. لا يتم إرسال طلب أو شراء أو إصدار شهادة أو تقديم جمركي. الختم يتحقق من سلامة السجل فقط."))
    if intent == "documents":
        gaps = docs["discrepancies"]
        missing = len(docs["absent_documents"]) + len(docs["missing_fields"])
        reason = "" if current["status"] in ("DOES_NOT_QUALIFY", "QUALIFIES") else current["headline"] + ". "
        n, total, drafts = docs["present"], docs["required"], len(docs["drafts"])
        gate = t("Resolve conflicts before sourcing.", "عالج التعارض قبل التوريد.") if gaps else (
            t("Complete the documents before sealing. You can still compare eligible suppliers.",
              "أكمل المستندات قبل اعتماد السجل. يمكنك مقارنة الموردين المؤهلين.")
            if not docs["release_ready"] else t("The supplied fields agree.", "تتوافق الحقول المقدمة."))
        if c.get("correction", {}).get("pending"):
            gate += t(" A returned request still needs a response.", " لا يزال طلب التصحيح بحاجة إلى رد.")
        checks = (t(f"{docs['checks_passed']} of {docs['checks_total']} field checks agree.",
                    f"تطابق {docs['checks_passed']} من {docs['checks_total']} فحصاً.") if docs["checks_total"] else
                  t("No document fields compared yet.", "لم تتم مقارنة حقول المستندات بعد."))
        return out("review_documents", t(f"{reason}{n} of {total} document types present, {drafts} drafts. {checks} "
                                          f"{len(gaps)} discrepancies and {missing} missing items on the credit checklist. {gate} Authenticity needs separate review.",
                                          f"يتوفر {n} من {total} من أنواع المستندات، منها {drafts} مسودة. {gate} {checks} هناك {len(gaps)} اختلافات و{missing} عناصر ناقصة في قائمة الاعتماد. يلزم فحص الأصالة بشكل مستقل."),
                   checks=docs["overall_status"])
    if intent == "quote":
        if not q:
            return out("quote_terms", t("There is no quote yet. An estimated delivery time is not a supplier commitment.",
                                        "لا يوجد عرض بعد. مدة التسليم التقديرية ليست تعهداً من المورد."))
        if q["issues"]:
            return out("quote_terms", t("Conflicting or unsafe text. Get a corrected reply. " + q["issues"][0],
                                        "يتضمن الرد نصاً متعارضاً أو غير آمن. اطلب عرضاً مصححاً."))
        lead = q["lead_time_days"] or "—"
        price = _amt(q["quoted_price_aed"])
        expiry = q["origin_declaration_valid_until"] or "—"
        validity = q.get("quote_valid_until") or t("unconfirmed", "غير محدد")
        return out("quote_terms", t(f"{price} · {days_en(lead, 'calendar')} to deliver. Quote expiry {validity}. Declaration expiry {expiry}. "
                                    + (q["hold_reasons"][0] if q["hold_reasons"] else "No independent issuer verification."),
                                    f"{price} · {days_ar(lead, calendar=True)} للتسليم. انتهاء العرض {validity}. انتهاء الإقرار {expiry}. لم يتم التحقق لدى الجهة المصدرة."),
                   evidence=q["evidence_spans"][:4])
    if intent == "sources":
        return out("schedule_evidence", t(f"{current['treaty_name']} · HS {current['product_hs_code']} · {info['as_of']}. Follow the linked sources. Confirm classification and amendments with a broker." if refs else "No verified source for this selection.",
                                          f"{current['treaty_name']} · HS {current['product_hs_code']} · {info['as_of']}. راجع المراجع وتحقق من التصنيف والتعديلات مع وسيط جمركي." if refs else "لا يوجد مصدر مؤكد لهذا الاختيار."), sources=refs)
    if (intent in ("origin", "duty") and current["status"] == "HOLD_EVIDENCE"
            and (check := current["evidence"].get("national", {}).get("process_check")) and check["required"]):
        return out("evaluate_shipment", t(*check["note"]) + " " + t(*check["place"]),
                   sources=[dict(label=f"Rule 7 · p. {p['page']}", url=p["url"], kind="rule")
                            for p in check["sources"]])
    advisory = current["evidence"].get("indonesia_advisory")
    if advisory and intent in ("origin", "duty"):
        from cepa.indonesia_advisory import message
        return out("evaluate_shipment", t(*message(advisory)), sources=advisory["sources"])
    if intent == "origin":
        if current["status"] in ("QUALIFIES", "DOES_NOT_QUALIFY") and current["evidence"].get("material_test"):
            from cepa.formula_labels import materials_answer
            return out("evaluate_shipment", materials_answer(current, ar=ar), sources=refs[:2])
        best = next((x for x in current["rvc_checks"] if x["method"] == current["best_rvc_method"]), None)
        if not best or current["status"] not in ("QUALIFIES", "DOES_NOT_QUALIFY"):
            return out("evaluate_shipment", t(current["headline"] + ". " + current["plain_english_summary"],
                                              "راجع حالة فحص المنشأ والمستندات والأسئلة المفتوحة. لا يمكن اعتماد النسبة وحدها."), sources=refs[:1])
        from cepa.formula_labels import arabic
        math = f"{arabic(best['method']) if ar else best['method']} · {best['explanation']}"
        code = current["psr_rule_code"]
        rule = (arabic(code) if ar else code) + "."
        if re.search(r"%|٪|threshold|limit|نسب|الحد", question, re.I):
            cutoffs = {k: x["required_pct"] for k, key in (("EXW", "Ex-Works"), ("FOB", "FOB"))
                       for x in current["rvc_checks"] if x["method"].startswith(key) and x["required_pct"]}
            if len(cutoffs)==2:
                rule = t(f"The thresholds are {cutoffs['EXW']:g}% of EXW or {cutoffs['FOB']:g}% of FOB.",
                          f"الحد المطلوب هو {cutoffs['EXW']:g}٪ من سعر المصنع أو {cutoffs['FOB']:g}٪ من سعر التصدير.")
        gap = current["rvc_shortfall_aed"]
        result = t(current["headline"], "اجتاز فحص المنشأ المبدئي" if current["status"] == "QUALIFIES" else "لم يجتز فحص المنشأ المبدئي")
        return out("evaluate_shipment", t(f"{result}. {math} {rule}"
                                          + (f" The value gap is {_amt(gap)}." if gap > 0 else ""),
                                          f"{result}. {math} {rule}" + (f" فجوة القيمة {_amt(gap)}." if gap > 0 else "")), sources=refs[:2])
    duty_basis = t(*basis_text(current["economics"].get("comparison_basis")))
    if intent == "duty":
        e = current["economics"]
        if not e or not e["available"]:
            return out("estimate", t("No supported duty comparison. " + current["headline"],
                                     "لا تتوفر مقارنة للرسوم. راجع نطاق الفحص والأدلة."), sources=refs[:1])
        from cepa.economics import comparison_sources, lower_duty_message
        from cepa.channel_policy import duty_message, number
        title = duty_basis + ". "
        rates = t(
            f"On {_amt(e['basis_aed'])}, reference {e['comparison_pct']:g}%, published {e['preference_pct']:g}%. ",
            f"على قيمة {_amt(e['basis_aed'])}، النسبة المرجعية {e['comparison_pct']:g}٪ والمنشورة {e['preference_pct']:g}٪. ")
        if lower := lower_duty_message(e):
            summary = rates + t(*lower)
        else:
            # Deduct the separately rounded levies, including the assumed surcharge.
            difference = (f"{_amt(e['comparison_aed'])} − {_amt(e['preference_aed'])}"
                          f" = {_amt(e['buyer_gross_aed'])}. ")
            summary = rates + difference + t(*duty_message(e, number(e["buyer_gross_aed"])))
        explanation = t(
            f" Customs value and {e['assumed_surcharge_pct']:g}% surcharge on duty are assumptions. No claim has been made.",
            f" القيمة الجمركية والرسم الإضافي البالغ {e['assumed_surcharge_pct']:g}% على الرسوم افتراضات. لم يقدم طلب.")
        return out("estimate", title + summary + explanation, sources=comparison_sources(info))
    if intent == "split":
        deal = c.get("deal")
        buyer = original.get("duty_at_stake_per_shipment_aed")
        supplier = c.get("selected_supplier")
        from cepa.economics import duty_payer
        payer = duty_payer(shipment)
        if deal:
            cost, net = deal["switch_cost_aed"], deal["combined_net_aed"]
            label = t("Reviewed quote", "عرض قيد المراجعة")
            if not payer or deal.get("buyer_increment_aed") is None:
                return out("deal", t(f"Combined change {_amt(net)}. Confirm the trade term and duty payer to split it.",
                                     f"التغير المشترك {_amt(net)}. أكد شرط التجارة ومن يدفع الرسم لتوزيع المنفعة."))
            if c.get("has_pack"):
                return out("deal", duty_basis + ". " + t(f"The record assumes a buyer contribution of {_amt(deal['assumed_transfer_aed'])}. "
                                     f"Buyer retains {_amt(deal['buyer_increment_aed'])}. Exporter change {_amt(deal['exporter_increment_aed'])}. "
                                     f"Combined upside {_amt(net)}. Reprice and recheck before agreement.",
                                     f"يفترض السجل مساهمة من المشتري قدرها {_amt(deal['assumed_transfer_aed'])}. "
                                     f"يحتفظ المشتري بمبلغ {_amt(deal['buyer_increment_aed'])} ويتغير عائد المصدّر بمقدار {_amt(deal['exporter_increment_aed'])}. "
                                     f"صافي المنفعة المشتركة {_amt(net)}. أعد الفحص قبل الاتفاق."))
        elif c.get("state")=="AWAITING_EVIDENCE":
            return out("deal", t("The latest quote is on hold. Resolve the evidence before using it for cost sharing.",
                                 "العرض الأخير معلق. استكمل الأدلة قبل استخدامه لتوزيع التكلفة."))
        elif supplier and c["state"] != "ESCALATED":
            cost, net = supplier["estimated_extra_aed"], supplier["estimated_joint_aed"]
            label = t(supplier["name"] + " estimate", "تقدير " + supplier["name"])
        elif plans and not c:
            cost, net = plans[0]["estimated_switch_cost_aed"], plans[0]["net_savings_per_shipment_aed"]
            label = t("Initial estimate", "تقدير أولي")
        else:
            return out("deal", t("There is no current priced sourcing proposal to split.", "لا يوجد مقترح توريد قابل للتسعير حالياً."))
        if not payer:
            return out("deal", t("Confirm the trade term and duty payer to split this estimate.",
                                 "أكد شرط التجارة ومن يدفع الرسم لتوزيع المنفعة."))
        if payer == "seller":
            return out("deal", duty_basis + ". " + t(
                f"{label}. At a fixed DDP price the seller pays duty. Conditional duty difference {_amt(buyer)}. "
                f"Exporter cost change {_amt(cost)}. Exporter net {_amt(net)}. Buyer change AED 0.",
                f"{label}. عند ثبات سعر DDP يدفع البائع الرسوم. فرق الرسم المشروط {_amt(buyer)}. "
                f"تغير تكلفة المصدّر {_amt(cost)}. صافي المصدّر {_amt(net)}. لا تغيير للمشتري."))
        return out("deal", duty_basis + ". " + t(f"{label}. The buyer could save {_amt(buyer)}. The exporter’s cost changes by {_amt(cost)}. Combined upside is {_amt(net)}. A transfer of {_amt(max(cost,0))} would cover any extra cost at fixed values. Recheck revised terms.",
                             f"{label}. وفر المشتري المحتمل {_amt(buyer)}. تغير تكلفة المصدر {_amt(cost)}. الصافي المشترك {_amt(net)}. يغطي تحويل {_amt(max(cost,0))} أي زيادة عند ثبات القيم. أعد التقييم عند تغيير الشروط."))
    if intent == "supplier":
        if not c:
            if not plans:
                return out("find_swaps", t("No supported switch. " + current["headline"], "لا يتوفر بديل مدعوم. راجع حالة فحص المنشأ."))
            swap = plans[0]["swaps"][0]
            return out("find_swaps", t(f"Test {swap['line_id']} · {swap['description']}. It is marked replaceable. Its {_amt(swap['current_cost_aed'])} counts as non-originating. The plan needs evidence of origin and a confirmed quote.",
                                       f"اختبر {swap['line_id']} وهو قابل للاستبدال. قيمته {_amt(swap['current_cost_aed'])} ضمن المدخلات غير المستوفية للمنشأ. يلزم عرض مؤكد وإثبات منشأ."))
        if named or compare:
            # A current comparison keeps the actual due date even after midnight.
            fixed = shipment.model_copy(update={"expected_shipment_date": c["ship_by"]})
            projection = _planning(fixed, days, c, True)
            if projection["rows"]:
                return out("rank_candidates", _compare(projection, named, ar), projection=projection)
        conflicts = [e["summary"] for e in c["events"] if e["event_type"] == "CONFLICT_DETECTED_REPLANNING"]
        s = c.get("selected_supplier")
        if not s or c["state"] == "ESCALATED":
            return out("rank_candidates", t(c["next_action"], "تتطلب الشحنة مراجعة بشرية. لم يتم اعتماد بديل."))
        return out("rank_candidates", t(" ".join(conflicts[-1:] + [
            f"{s['name']} had the lowest estimated extra cost among the untried suppliers within the window. Each supplier needs a separate approval."]),
            f"اختير {s['name']} لأقل تكلفة إضافية مقدرة بين الموردين المتاحين ضمن المهلة. يحتاج كل بديل لموافقة مستقلة."))
    return out("clarify", t("I couldn’t match that to one shipment check. Try “Who pays for the switch?” or “What if we had 9 days?”",
                            "لم أتمكن من ربط سؤالك بفحص محدد. جرّب «من يتحمل التكلفة؟» أو «ماذا لو كان لدينا 9 أيام؟»"))
