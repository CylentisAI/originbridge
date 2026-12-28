"""Ask about a shipment without giving a language model control of the case.

Both the signed-in and anonymous preview paths call the same shipment evaluator.
Answers are built solely from the returned evidence and recorded events.
"""
from __future__ import annotations

from datetime import date
import re

from cepa.controls import review_documents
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
    docs = review_documents(target, v.contradictions)
    result = {"days": days, "available_days": available, "through": window.deliver_by.isoformat(), **window.fields(),
              "screen": v.status, "documents": docs["overall_status"], "release_ready": docs["release_ready"], "rows": [], "pick": None}
    if (v.status != "DOES_NOT_QUALIFY" or not v.swap_plans or len(v.swap_plans[0].swaps) != 1
            or not docs["planning_allowed"]):
        result["hold"] = v.headline if not v.swap_plans else "Check the document set and scope of the change."
        return result
    swap = v.swap_plans[0].swaps[0]
    quotes = case.get("quotes", []) if use_quotes and case.get("target_line_id") == swap.line_id else []
    options = rank_candidates(swap, v.duty_at_stake_per_shipment_aed, available, quotes=quotes,
                              on=today, through=window.ship_by)
    result["rows"] = [{k: row[k] for k in ("name", "basis", "lead_days", "eligible", "exclusions",
                                           "estimated_extra_aed", "estimated_joint_aed")} for row in options]
    result["target_line_id"] = swap.line_id
    result["pick"] = next((row for row in result["rows"] if row["eligible"]), None)
    return result


def answer(question: str, *, shipment: ShipmentInput | None = None, case=None, days=12, language="auto"):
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
    validity = re.search(r"\b(?:valid|validity|expires?|expiry|expiration|صلاحيه|صلاحية|انتهاء|ينتهي)\b", norm)
    meaning = _window_meaning(norm)
    reserve = meaning == "reserve"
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
                    f"Inputs are due {c['deliver_by']}. {left} days remain to receive them. "
                    f"{shipment.post_delivery_days} days are reserved before shipment on {c['ship_by']}.",
                    f"تسليم المواد حتى {c['deliver_by']}. المتبقي {left} يومًا. حُجز {shipment.post_delivery_days} يومًا حتى الشحن في {c['ship_by']}."))
            return out("delivery_clock", t(f"Delivery is due by {c['deliver_by']}. There are {left} calendar days left. The case started with {c['bank_lc_max_lead_days']} days.",
                                           f"تاريخ التسليم {c['deliver_by']}. المتبقي {left} يوماً تقويمياً من أصل {c['bank_lc_max_lead_days']}."))
        if reserve and amounts:
            # A production allowance shortens the supplier window. Never bring
            # the shipment itself forward to make expiring evidence pass.
            if c:
                shipment = shipment.model_copy(update={"expected_shipment_date": c.get("ship_by", c["deliver_by"])})
            shipment = shipment.model_copy(update={"post_delivery_days": amounts[0]})
        projected = _planning(shipment, amounts[0] if amounts and not reserve else days, c, True)
        candidate = projected["pick"]
        count = projected["available_days"]
        sentence = t(f"The usable window is {count} days, through {projected['through']}. ",
                     f"المهلة المتاحة {count} يوماً حتى {projected['through']}. ")
        if shipment.post_delivery_days:
            sentence = t(f"Reserve {shipment.post_delivery_days} days after delivery. Inputs have {count} days, "
                         f"through {projected['through']}. Shipment by {projected['ship_by']}. ",
                         f"حُجز {shipment.post_delivery_days} يومًا بعد التسليم. مهلة التوريد {count} يومًا حتى {projected['through']}. "
                         f"الشحن في موعد أقصاه {projected['ship_by']}. ")
        if projected.get("hold"):
            sentence += t("Sourcing is on hold. " + projected["hold"], "التوريد متوقف. راجع نتيجة المنشأ والمستندات. ")
        elif not candidate:
            sentence += t("No option fits. Escalate to the buyer.", "لا يوجد خيار مناسب. راجع المشتري.")
        else:
            source = t("quote", "العرض") if candidate["basis"] == "quote" else t("estimate", "التقدير")
            sentence += t(f"{candidate['name']} leads on cost at {candidate['lead_days']} days ({source}). The modelled combined benefit is {_amt(candidate['estimated_joint_aed'])}.",
                          f"أقل تكلفة متاحة من {candidate['name']} خلال {candidate['lead_days']} يوماً حسب {source}. صافي المنفعة المشتركة {_amt(candidate['estimated_joint_aed'])}.")
        if candidate and not projected["release_ready"]:
            sentence += t(" Planning only. Complete the document checks before release.",
                          " للتخطيط فقط. أكمل فحص المستندات قبل إصدار السجل.")
        sentence += t(" This replays known terms and estimates from today. Your case is unchanged.",
                      " هذه محاكاة بالشروط المعروفة والتقديرات من اليوم. لم يتغير الملف.")
        return out("rank_candidates", sentence, projection=projected)
    if intent == "privacy":
        return out("retention_policy", t("Use redacted samples only. Server cases are scoped to a browser cookie. Access expires after 24 hours or earlier on restart or deletion. Expired rows are purged on a later write. The sandbox database is not application-encrypted. The public seal check hides shipment details.",
                                         "استخدم بيانات تجريبية منقحة فقط. ترتبط الملفات بملف تعريف الارتباط وتتاح لمدة 24 ساعة كحد أقصى. تُزال السجلات المنتهية عند عملية كتابة لاحقة. لا يشفّر التطبيق قاعدة البيانات. التحقق العام لا يعرض تفاصيل الشحنة."))
    if intent == "control":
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
        terms = f"{_amt(q['quoted_price_aed'])} · {lead}"
        expiry = q["origin_declaration_valid_until"] or "—"
        validity = q.get("quote_valid_until") or t("unconfirmed", "غير محدد")
        return out("quote_terms", t(f"{terms} calendar days to deliver. Quote expiry {validity}. Declaration expiry {expiry}. "
                                    + (q["hold_reasons"][0] if q["hold_reasons"] else "No independent issuer verification."),
                                    f"{terms} يوماً تقويمياً للتسليم. انتهاء العرض {validity}. انتهاء الإقرار {expiry}. لم يتم التحقق لدى الجهة المصدرة."),
                   evidence=q["evidence_spans"][:4])
    if intent == "sources":
        return out("schedule_evidence", t(f"{current['treaty_name']} · HS {current['product_hs_code']} · {info['as_of']}. Follow the linked sources. Confirm classification and amendments with a broker." if refs else "No verified source for this selection.",
                                          f"{current['treaty_name']} · HS {current['product_hs_code']} · {info['as_of']}. راجع المراجع وتحقق من التصنيف والتعديلات مع وسيط جمركي." if refs else "لا يوجد مصدر مؤكد لهذا الاختيار."), sources=refs)
    if intent == "origin":
        best = next((x for x in current["rvc_checks"] if x["method"] == current["best_rvc_method"]), None)
        if not best or current["status"] not in ("QUALIFIES", "DOES_NOT_QUALIFY"):
            return out("evaluate_shipment", t(current["headline"] + ". " + current["plain_english_summary"],
                                              "راجع حالة فحص المنشأ والمستندات والأسئلة المفتوحة. لا يمكن اعتماد النسبة وحدها."), sources=refs[:1])
        math = f"{best['method']} · {best['explanation']}"
        rule = current["psr_rule_code"] + "."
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
                                          f"{result}. {math} {rule} فجوة القيمة {_amt(gap)}."), sources=refs[:2])
    if intent == "duty":
        e = current["economics"]
        if not e or not e["available"]:
            return out("estimate", t("No supported duty comparison. " + current["headline"],
                                     "لا تتوفر مقارنة للرسوم. راجع نطاق الفحص والأدلة."), sources=refs[:1])
        math = (f"{_amt(e['basis_aed'])} × ({e['comparison_pct']:g}% − {e['preference_pct']:g}%) × "
                f"{1+e['assumed_surcharge_pct']/100:g} = {_amt(e['buyer_gross_aed'])}.")
        return out("estimate", t(f"{math} This is conditional importer relief. The customs value and {e['assumed_surcharge_pct']:g}% surcharge on duty are assumptions. No claim has been made.",
                                 f"{math} فرق مشروط لصالح المستورد. القيمة الجمركية والرسم الإضافي البالغ {e['assumed_surcharge_pct']:g}% على الرسوم افتراضات. لم يقدم طلب."),
                   sources=[x for x in refs if x["kind"] in ("schedule", "notification", "surcharge")])
    if intent == "split":
        deal = c.get("deal")
        buyer = original.get("duty_at_stake_per_shipment_aed")
        supplier = c.get("selected_supplier")
        if deal:
            cost, net = deal["switch_cost_aed"], deal["combined_net_aed"]
            label = t("Reviewed quote", "عرض قيد المراجعة")
            if c.get("has_pack"):
                return out("deal", t(f"The record assumes a buyer contribution of {_amt(deal['assumed_transfer_aed'])}. "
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
        return out("deal", t(f"{label}. The buyer could save {_amt(buyer)}. The exporter’s cost changes by {_amt(cost)}. Combined upside is {_amt(net)}. A transfer of {_amt(max(cost,0))} would cover any extra cost at fixed values. Recheck revised terms.",
                             f"{label}. وفر المشتري المحتمل {_amt(buyer)}. تغير تكلفة المصدر {_amt(cost)}. الصافي المشترك {_amt(net)}. يغطي تحويل {_amt(max(cost,0))} أي زيادة عند ثبات القيم. أعد التقييم عند تغيير الشروط."))
    if intent == "supplier":
        if not c:
            if not plans:
                return out("find_swaps", t("No supported switch. " + current["headline"], "لا يتوفر بديل مدعوم. راجع حالة فحص المنشأ."))
            swap = plans[0]["swaps"][0]
            return out("find_swaps", t(f"Test {swap['line_id']} · {swap['description']}. It is marked replaceable. Its {_amt(swap['current_cost_aed'])} counts as non-originating. The plan needs evidence of origin and a confirmed quote.",
                                       f"اختبر {swap['line_id']} وهو قابل للاستبدال. قيمته {_amt(swap['current_cost_aed'])} ضمن المدخلات غير المستوفية للمنشأ. يلزم عرض مؤكد وإثبات منشأ."))
        conflicts = [e["summary"] for e in c["events"] if e["event_type"] == "CONFLICT_DETECTED_REPLANNING"]
        s = c.get("selected_supplier")
        if not s or c["state"] == "ESCALATED":
            return out("rank_candidates", t(c["next_action"], "تتطلب الشحنة مراجعة بشرية. لم يتم اعتماد بديل."))
        return out("rank_candidates", t(" ".join(conflicts[-1:] + [
            f"{s['name']} had the lowest estimated extra cost among the untried suppliers within the window. Each supplier needs a separate approval."]),
            f"اختير {s['name']} لأقل تكلفة إضافية مقدرة بين الموردين المتاحين ضمن المهلة. يحتاج كل بديل لموافقة مستقلة."))
    return out("clarify", t("I couldn’t match that to one shipment check. Try “Who pays for the switch?” or “What if we had 9 days?”",
                            "لم أتمكن من ربط سؤالك بفحص محدد. جرّب «من يتحمل التكلفة؟» أو «ماذا لو كان لدينا 9 أيام؟»"))
