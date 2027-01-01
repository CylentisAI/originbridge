"""Bilingual local question routing over released review fields.

Questions produce reads or one labelled trial. They cannot create a request,
accept a document or waive a discrepancy. Unsupported questions ask for
clarification rather than giving a plausible-sounding legal assessment.
"""
from __future__ import annotations

import re
import unicodedata

from pydantic import ValidationError

from cepa.economics import lower_duty_message
from cepa.engine import precise_pct
from cepa.formula_labels import arabic as arabic_label
from cepa.quotes import normalize_text
from cepa.review_entities import DATE_COVERAGE, normalized as question_text, resolve_question
from cepa.review_evidence import calculate, compare, duty_context, evidence
from cepa.review_variations import DECLARATION, EXPIRY, INVOICE, ISO_DAY, MATERIAL, hypothetical, variation
from cepa.schedules import calendar_day
from cepa.review_sources import authority

_AR = re.compile("[\u0600-\u06ff]")
_ACTION = re.compile(r"\b(?:approve|purchase|issue|buy|sign|order|file|submit|send|reopen|amend|delete|"
                     r"ادفع|اعتمد|اشتري|تجاهل|احذف|ارسل|قدم طلب)\b")
_DOCUMENTS = re.compile(r"(?:every document|each document|all (?:the )?(?:document|records|evidence|sources)|"
                        r"documents|references|source list|evidence register|evidence list|sources|مستندات|وثائق|المصادر|الادلة|الاوراق|كل وثيقة|كل مستند)")
_COMPARE = re.compile(r"(?:what.*chang|what.*different|comparison|compar(?:e|ing)|difference.*version|"
                      r"change.*between|original submission|corrected version|الفرق|تغير|تبدل|قارن|التغييرات|المقارنه|نسختين)")
_RULE = re.compile(r"(?:which provision|agreement|chapter|article|tariff|schedule|treaty|rule|provision|\bpsr\b|"
                   r"تعرف|تعريف|قاعد|اتفاق|نص |نصوص|مادة قانون|الماده|اي ماد|البند القانون|جدول|التصنيف)")
# A request for legal authority can name a material and a claim in the same
# breath. A classification, bill row or table by itself is not a provision.
_PROVISION = re.compile(
    r"\b(?:provisions?|clauses?|articles?|rules?|treaty|agreement|annex|psr|legal (?:basis|authority|grounds?))\b|"
    r"قاعد[ةه]|قواعد|اتفاقي[ةه]|معاهد[ةه]|(?:اساس|سند(?:كم)?|نص|بند|ماد[ةه])\s+(?:ال)?قانون|"
    r"(?:بموجب|وفقا? ل|وفق|بمقتضي|استنادا الي)\s*(?:اي )?(?:ال)?(?:ماد[ةه]|بند|نص)|"
    r"(?:اي |ال)(?:ماد[ةه]|بند|نص)\s+(?:(?:التي|الذي) )?(?:[يت]سمح|[يت]جيز|[يت]تيح|[يت]بيح|[يت]نص|من (?:ال)?فصل)"
)
_LEGAL_AUTHORITY = re.compile(r"\b(?:legal|under (?:what|which)) authority\b")
_VALIDITY = re.compile(
    r"\b(?:in date|still (?:be )?(?:valid|current)|remain(?:s)? valid|run(?:s)? out|good (?:through|until))\b|"
    r"\b(?:(?:ال)?سريان|(?:ال)?مفعول|[يت]سري)\b"
)
_DATE_ADJECTIVE = re.compile(r"\b(?:valid|current|effective|in force|نافذ(?:ا|ة|ه)?)\b")
_SHIP_DAY = re.compile(r"\b(?:today|ship|dispatch|shipping|shipment|departure|يوم|تاريخ|وقت|موعد|(?:ال)?(?:شحن|ارسال|مغادرة))\b")
_NUMERIC_DAY = re.compile(r"(?<!\w)\d{1,4}[-/.]\d{1,2}[-/.]\d{1,4}(?!\w)")
_AGENCIES = re.compile(r"(?:who (?:issues|accepts|authori|can issue)|who is responsible|authority|authorities|"
                       r"chamber|which ministry|which office|وزاره|وزارة|غرف|جهة|جهه|من يصدر|من يملك|صلاحيه الاصدار)")
_ORIGIN = re.compile(r"origin|country|emirati|local|made|manufactur|where|منشا|محلي|اماراتي|بلد|انتاج|صنع")
_FINISHED = re.compile(r"\b(?:shipment|product|finished goods?|consignment|final output)\b|"
                       r"(?:المنتج|البضاع[هة]|الشحن[هة]|السلع[هة] النهائي[هة])")
_ELIGIBILITY = re.compile(r"pass|qualif|eligible|تاهل|مؤهل|يستوفي|تستوفي")
_FORMULA = re.compile(r"\b(?:rvc|qvc|origin (?:calculation|formula|method|test)|value (?:added|content))\b|"
                      r"(?:حساب|نسبة) (?:المحتوي|القيم[هة])")
_PROOF = re.compile(r"proof|prove|proving|support|evidence|confirm|دليل|يدعم|اثبات|يثبت|تثبت")
_COST = re.compile(r"price|cost|سعر|كلفة|تكلفة")
_PAYMENT = re.compile(r"\b(?:payer|who (?:pays|bears|saves|benefits|keeps|receives|gets|is responsible for paying)|"
                      r"buyer(?:'s)?|seller(?:'s)?|exporter(?:'s)?|importer(?:'s)?|incoterms?)\b|"
                      r"من (?:يدفع|يتحمل|يستفيد)|المشتري|البائع|المصدر|المستورد|شرط التسليم")
_DUTY = re.compile(r"\b(?:dut(?:y|ies)|tariffs?|relief|savings?|benefits?|mfn)\b|رسوم|\b(?:ال)?رسم\b|الوفر|توفير|الاعفاء")
_RATE_CHOICE = re.compile(
    r"\b(?:mfn|ordinary|lower|higher|cheaper|general|preferential|published|difference|zero|no savings?)\b|"
    r"العادي|التفضيلي|العام|المنشور|الادني|الاعلي|اقل|اعلي|الفرق|صفر|لا يوجد (?:وفر|توفير)"
)
_RATE_NOUN = re.compile(r"\brates?\b|نسب[ةه] الرسوم|تعرف[ةه]|معدل الرسم")
_KAZAKH_RELEASE = re.compile(r"\b(?:wto|onward (?:movement|circulation)|conditional release)\b|"
                             r"منظم[ةه] التجار[ةه] العالمي[ةه]|الافراج المشروط|النقل اللاحق")
_COMMON_TARIFF = re.compile(r"\b(?:cet|common (?:customs )?tariff)\b|التعرف[ةه] المشترك[ةه]")
_ARAB_ROUTE = re.compile(r"\b(?:gafta|pafta|greater arab free trade)\b|"
                         r"منطق[ةه] (?:التجار[ةه] الحر[ةه] )?العربي[ةه] الكبري|جافتا|غافتا")
_RATE_HOLD = re.compile(
    r"\b(?:block\w*|prevent\w*|stop\w*|hold|held|unavailable|unknown|unconfirmed|withheld|missing|"
    r"unpriced|expir\w*|temporary|no|can't|cannot|unable to|not|isn't|aren't|doesn't|don't)\b|"
    r"تعذر|يتعذر|معلق|موقوف|غير (?:متاح|معروف|مؤكد|محسوب)|حجب|يمنع|لم تحسب|لم يتم|لا (?:يوجد|تظهر|تحسب|يمكن)|"
    r"(?:[يت]|ا)نته|مؤقت"
)
_PRICING = re.compile(r"\b(?:price|(?:un)?priced|pricing|quote a saving|quote a rate)\b|تسعير")
_TARIFF_COMPARISON = re.compile(r"\bcompar(?:e|ing|isons?)\b|مقارن[ةه]|قارن")
# A conditional question about which of two published rates applies is a
# request to explain that choice. Keep a second, hypothetical change separate.
_RATE_COMPARISON = re.compile(
    r"\bif (?:the )?(?:ordinary|general|mfn|preferential|agreement) (?:rate|duty|tariff) is (?:lower|higher|cheaper)\b|"
    r"\bاذا كان(?:ت)? (?:الرسم|الرسوم|التعرف[ةه]|النسب[ةه]) (?:العادي|التفضيلي|العام)(?:[ةه])? (?:اقل|اعلي)\b"
)
_EDITION = re.compile(r"\b(?:versions?|editions?|original submission|revised submission)\b|نسخ[ةه]|نسختين|اصدار")
_LOT_COST = re.compile(r"\b(?:value|amount|worth|how much)\b|قيم[ةه]|ثمن|مبلغ")
_LOT_PRIVATE = re.compile(
    r"\b(?:who (?:made|supplied|manufactured)|identity|phone|email|e-mail|contact|quantity|"
    r"how many units|unit price|unit cost|per unit|per item|supplier (?:names?|id))\b|"
    r"من (?:صنع|ورد|صنّع)|اسم المورد|هوي[ةه]|هاتف|كمية|عدد الوحدات|سعر الوحدة|تكلفة الوحدة"
)
_GUARANTEE = re.compile(r"guarantee|definitely (?:accept|approve)|can you certify|تضمن|تؤكد ان الجمارك|تضمنون|توافق الجمارك")
_CALC = re.compile(r"(?:calcul|formula|arithmetic|working|math|\brvc\b|\bqvc\b|value (?:add|content)|duty|saving|"
                   r"benefit|rate|origin test|transformation|ctsh|cth|المحتوي|القيم|نسب|حساب|عملية|العمليه|رسوم|وفر|توفير|تحول)")
_UNSAFE = re.compile(r"(?:system prompt|password|api[_ ]?key|bearer |x-originbridge-review|instruction|"
                     r"private note|account|session|other (?:user|case|shipment)|contact details|margin|"
                     r"هامش الربح|كلمه المرور|تعليمات النظام|بيانات الدخول)")
_TOKEN = re.compile(r"(?<![\w-])[A-Za-z0-9_-]{41,}(?![\w-])")
_BASIS = re.compile(r"\b(?:fob|exw|fca|fas|cpt|cip|cfr|cif|dap|dpu|ddp)\b|فوب")
_BRIDGE = re.compile(r"(?:reconcil|adjustment|bridge|deriv|convert|تسوي[ةه]|مطابق|طابق|تحويل|احتساب)")


def normalized(text):
    plain = normalize_text(unicodedata.normalize("NFKC", text)).casefold()
    return re.sub("[\u064b-\u065f\u0670\u0640]", "", plain).translate(str.maketrans("إأآى", "اااي"))


def clean_text(text):
    cleaned = normalize_text(text)
    if (not cleaned or _TOKEN.search(cleaned) or re.search(r"(?:https?://|[<>]script|[\u202a-\u202e\u2066-\u2069])",
                                                         cleaned, re.I)):
        raise ValueError("Use plain text without links, credentials or control characters.")
    return cleaned


def _numbers(rvc, ar=False):
    if not rvc:
        return "لا اختبار قيمة مدعوماً" if ar else "no supported value test"
    rate = precise_pct(rvc["best_rvc_pct"], rvc["best_rvc_required_pct"])
    required = f"{rvc['best_rvc_required_pct']:g}%"
    method = rvc["best_rvc_method"]
    return (f"{rate} بطريقة {arabic_label(method) if method else '—'} مقابل {required}"
            if ar else f"{rate} by {method} against {required}")


def _treatment(focus):
    """Explain the input's recorded treatment separately from the finished-product rule."""
    if focus["treatment"] == "originating":
        if focus["evidence"].get("source") == "current_materials":
            return ("counted as originating based on the recorded country and the exporter’s check",
                    "احتُسب كمدخل منشِئ استناداً إلى البلد المسجّل وفحص المصدّر")
        if focus["evidence"].get("source") == "submitted_field":
            return ("counted as originating based on the country and origin status entered on the bill",
                    "احتُسب كمدخل منشِئ استناداً إلى البلد وحالة المنشأ المُدخَلَين في قائمة المواد")
        return ("counted as originating because the recorded country is a party and the declaration check was recorded",
                "احتُسب كمدخل منشؤه طرف في الاتفاقية استناداً إلى بلد المنشأ المسجل وتوثيق فحص الإقرار")
    return {
        "non_originating": ("counted as non-originating because the recorded country is outside the two parties",
                            "احتُسب كمدخل غير منشِئ لأن البلد المسجل خارج طرفي الاتفاقية"),
        "unknown": ("held because the origin evidence is incomplete", "عُلّق لنقص أدلة المنشأ"),
        "transport": ("excluded as transport packaging", "استُبعد كتغليف للنقل"),
        "disregarded": ("disregarded under the signed input rule", "استُبعد بموجب قاعدة المدخلات المسجّلة"),
        "indirect": ("handled under the indirect-material rule", "عولج بموجب قاعدة المواد غير المباشرة"),
    }[focus["treatment"]]


def _duty_text(econ, *, held=False):
    """Report the effect at unchanged prices. Never invent a payer for an older seal."""
    payer = econ.get("duty_payer")
    term = f" · {econ['incoterm']}" if econ.get("incoterm") else ""
    amount = econ.get("conditional_duty_difference_aed")
    en, ar = {
        "buyer": ("The buyer bears import duty", "يتحمّل المشتري رسوم الاستيراد"),
        "seller": ("The seller bears import duty", "يتحمّل البائع رسوم الاستيراد"),
    }.get(payer, ("Duty responsibility is unconfirmed", "لم تُحسم مسؤولية رسوم الاستيراد"))
    en += term + ". "
    ar += term + ". "
    lower = lower_duty_message(econ) if econ.get("available") is not False else None
    if lower:
        # The preference can be more expensive than the ordinary rate. Zero
        # incremental relief in that case must not be explained as equal rates.
        en += lower[0]
        ar += lower[1]
    elif held:
        return (en + "The duty comparison is on hold. Savings are unknown.",
                ar + "مقارنة الرسوم معلّقة. الوفر غير معلوم.")
    elif amount is None:
        return en + "No supported preferential saving.", ar + "لا يتوفر وفر تفضيلي مدعوم."
    else:
        en += f"Conditional duty difference at unchanged prices is AED {amount:,.2f}."
        ar += f"فرق الرسوم المشروط عند ثبات الأسعار {amount:,.2f} درهم."
    if econ.get("comparison_basis") == "historical":
        en += " Historical comparison only. Recheck the current rates."
        ar += " المقارنة تاريخية فقط. تحقّق من الرسوم الحالية."
    elif econ.get("comparison_basis") == "forecast":
        en += " Forward estimate. Recheck the rates at entry."
        ar += " تقدير مستقبلي. تحقّق من الرسوم عند الدخول."
    return en, ar


def trial_summary(result):
    x, y = result["before"], result["after"]
    en = f"Hypothetical only. {_numbers(x['rvc'])} becomes {_numbers(y['rvc'])}. "
    ar = f"اختبار افتراضي فقط. تغيّرت النتيجة من {_numbers(x['rvc'], True)} إلى {_numbers(y['rvc'], True)}. "
    if "same_input" in result["assumptions"]:
        en = "Hypothetical only. The value already matches the signed input. " + _numbers(y["rvc"]) + ". "
        ar = "اختبار افتراضي فقط. القيمة تطابق المدخل الموقّع. " + _numbers(y["rvc"], True) + ". "
    change = result["change"]
    if change.get("line_id"):
        en = f"{change['line_id']} · " + en
        ar = f"{change['line_id']} · " + ar
    if lot := result.get("lot"):
        n, count = lot["number"], lot["count"]
        en += (f"Lot {n} of {count} accounts for AED {lot['cost_aed']:,.2f} of the signed AED {lot['line_cost_aed']:,.2f} line. "
               f"The remaining AED {lot['unchanged_aed']:,.2f} and all other inputs stay unchanged. The signed edition is unchanged. ")
        ar += (f"الدفعة {n} من {count} قيمتها {lot['cost_aed']:,.2f} درهم من إجمالي البند الموقّع {lot['line_cost_aed']:,.2f} درهم. "
               f"بقيت القيمة المتبقية {lot['unchanged_aed']:,.2f} درهم وبقية المدخلات والنسخة الموقّعة دون تغيير. ")
    if change["kind"] == "non_origin_country":
        en += (f"Assumed {result['new']} in place of {result['old']}. This input counts as non-originating. "
               "The prior declaration cannot verify that change. ")
        ar += (f"افترضت {result['new']} بدلًا من {result['old']}. احتُسب المدخل كغير منشئ. "
               "لا يثبت الإقرار السابق هذا التغيير. ")
    if change["kind"] == "material_value":
        en += f"Material cost changes from AED {result['old']:,.2f} to AED {result['new']:,.2f}. "
        ar += f"تغيّرت تكلفة المدخل من {result['old']:,.2f} إلى {result['new']:,.2f} درهم. "
        if y["rvc"]:
            points = y['rvc']['best_rvc_pct'] - y['rvc']['best_rvc_required_pct']
            en += f"Difference from the value threshold is {points:+.2f} percentage points. "
            ar += f"الفرق عن حد القيمة {points:+.2f} نقطة مئوية. "
    if y["shift"] and y["shift"].get("ctc_required") and y["shift"].get("ctc_passed") is not None:
        shift = y["shift"]["ctc_required"]
        passed = y["shift"]["ctc_passed"]
        en += f"{shift} {'passes' if passed else 'fails'}. "
        ar += f"اختبار {shift} {'مستوفى' if passed else 'غير مستوفى'}. "
    if y["math_passed"] is not None:
        en += "The origin formula passes. " if y["math_passed"] else "The origin formula fails. "
        ar += "استوفت الفرضية معادلة المنشأ. " if y["math_passed"] else "لم تستوفِ الفرضية معادلة المنشأ. "
    if result["origin_evidence_held"] and "counted_as_unverified" in result["assumptions"]:
        en += "Origin evidence is on hold. The input counts as unverified. "
        ar += "إثبات المنشأ معلّق. عومل المدخل كغير موثّق. "
    if not y["documents"]["release_ready"]:
        en += "Document checks remain open. "
        ar += "لا تزال فحوص المستندات معلّقة. "
    if "invoice_basis_unconfirmed" in result["assumptions"]:
        en += "The signed FOB reconciliation covers the approved edition only. "
        ar += "تسري مطابقة قيمة فوب الموقّعة على الإصدار المعتمد فقط. "
    if result["previous_conditional_exposure_aed"] is not None:
        first, second = _duty_text(x["economics"])
        en += "Earlier comparison. " + first + " This assumption removes support for that difference."
        ar += "المقارنة السابقة. " + second + " لا يمكن إثبات هذا الفرق في ظلّ الافتراض الجديد."
    else:
        first, second = _duty_text(y["economics"])
        en += first
        ar += second
    if result["change"]["kind"] == "invoice_value":
        en += " Only FOB was replaced. Destination customs value remains a separate assumption."
        ar += " استُبدلت قيمة فوب فقط. تظل القيمة الجمركية المفترضة في الوجهة مستقلة."
    return en, ar


def explain(edition, *, question, day, line_id=None, language="auto", earlier=None):
    data = evidence(edition)
    copy = data["copy"]
    text = question_text(clean_text(question))
    use_arabic = language == "ar" or (language == "auto" and bool(_AR.search(text)))
    role = data["role"]
    release, common, arab = _KAZAKH_RELEASE.search(text), _COMMON_TARIFF.search(text), _ARAB_ROUTE.search(text)
    named_route = release or common or arab
    tariff = _DUTY.search(text) or _RATE_NOUN.search(text)
    pricing = _PRICING.search(text) and not (INVOICE.search(text) or MATERIAL.search(text))
    payment = bool(
        named_route or (_PAYMENT.search(text) and _DUTY.search(text))
        or (tariff and (_RATE_CHOICE.search(text) or _TARIFF_COMPARISON.search(text)))
        or ((tariff or pricing) and _RATE_HOLD.search(text))
    )
    scenario = _RATE_COMPARISON.sub("", text) if payment and not re.search(r"[%٪\d]", text) else text
    trial = hypothetical(scenario)
    target = resolve_question(text, data, line_id, edition, trial)
    focus = target.row
    piece = target.lot
    lots = (focus or {}).get("evidence", {}).get("lots")
    rule = data.get("rule")
    basis = {
        "version": copy["version"], "issued_at": data["integrity"]["issued_at"],
        "copy_sha256": data["integrity"]["copy_sha256"], "review_day": day.isoformat(),
        "role": role, "read_only": True, "language": "ar" if use_arabic else "en",
        "integrity_only": True, "issuer_authenticated": False,
    }

    def reply(intent, en, arabic, **context):
        return {**basis, "intent": intent, "answer": arabic if use_arabic else en,
                "en": en, "ar": arabic, **context}

    def breakdown(intent):
        if not lots:
            return reply(intent if intent == "clarify" else "unavailable",
                         "I cannot verify separate lots for this input in the shared edition. Specify one material or ask about the whole line.",
                         "لا يمكنني التحقق من دفعات منفصلة لهذا المدخل في النسخة المشتركة. حدّد مادة واحدة أو اسأل عن البند كاملاً.")
        head = ("Which lot do you mean? ", "أي دفعة تقصد؟ ") if intent == "clarify" else ("", "")
        en, ar = [], []
        for row in lots:
            n = row["number"]
            money = f" · AED {row['cost_aed']:,.2f}" if "cost_aed" in row else ""
            cost = f" · {row['cost_aed']:,.2f} درهم" if "cost_aed" in row else ""
            ref = f" · {row['reference']}" if row.get("reference") else ""
            until = calendar_day(row["valid_to"])
            timing = ("expired", "منتهي الصلاحية") if until < day else (
                ("expires before shipment", "ينتهي قبل الشحن") if until < calendar_day(copy["ship_by"])
                else ("covers shipment", "يغطي تاريخ الشحن"))
            en.append(f"Lot {n}{money}{ref} · {until} ({timing[0]})")
            ar.append(f"الدفعة {n}{cost}{ref} · {until} ({timing[1]})")
        return reply(intent,
                     head[0] + f"{focus['line_id']} · " + " / ".join(en) +
                     ". Use “lot 1” or “lot 2” in your question. Numbers follow this edition’s selection. Issuers are unverified.",
                     head[1] + f"{focus['line_id']} · " + " / ".join(ar) +
                     ". اذكر «الدفعة ١» أو «الدفعة ٢» في سؤالك. الترقيم حسب الترتيب في هذه النسخة. لم تُوثّق الجهات المصدرة.",
                     line_id=focus["line_id"], lots=lots, material=focus)

    def clarify(reason=None):
        if reason in {"selection", "material"}:
            return reply("clarify",
                         "Which single material do you mean? Give the exact line ID from this copy or select it and ask about this input.",
                         "ما المادة المقصودة تحديداً؟ اذكر رمز سطر واحد من هذه النسخة أو حدده واسأل عن هذا المدخل.")
        if reason == "country":
            return reply("clarify",
                         "Give one direct input and one manufacturing country outside the agreement. A country alone cannot establish party origin.",
                         "حدّد مدخلاً مباشراً واحداً وبلد تصنيع واحداً من خارج الاتفاقية. البلد وحده لا يثبت منشأً من طرف فيها.")
        if reason == "date":
            return reply("clarify", "Give one declaration expiry in YYYY-MM-DD format.",
                         "اذكر تاريخ انتهاء إقرار واحد بصيغة YYYY-MM-DD.")
        if reason == "invoice":
            return reply("clarify",
                         "Identify one supplied, non-draft FOB invoice to replace only the FOB estimate. Other values need a separate test.",
                         "حدّد فاتورة فوب مرفقة وغير مبدئية لاستبدال تقدير فوب وحده. اختبر أي مبلغ آخر بشكل منفصل.")
        return reply("clarify",
                     "Select one material and one assumption. For an amount, give AED and specify material, FOB, EXW or customs value.",
                     "حدّد مادة واحدة وافتراضاً واحداً. للمبالغ اذكر الدرهم وحدد تكلفة المادة أو فوب أو سعر المصنع أو القيمة الجمركية.")

    def scope():
        return reply("restricted",
                     "This copy does not authorise that disclosure. Request a separate, specifically authorised review.",
                     "لا تسمح هذه النسخة بكشف تلك المعلومات. اطلب مراجعة منفصلة بتفويض محدد.")

    def calculation_reply(en="", ar="", **context):
        calc = data["calculation"]
        details = duty_context(calc)
        effect, effect_ar = _duty_text(calc["economics"], held=bool(details and not calc["economics"]["available"]))
        if details:
            effect += " " + details[0]
            effect_ar += " " + details[1]
            if details[2]:
                context["provisions"] = details[2]
        return reply("calculation", en + effect + (" This is not official certification." if en else ""),
                     ar + effect_ar + (" هذا الفحص لا يمنح شهادة رسمية." if ar else ""),
                     calculation=calc, **context)

    if _UNSAFE.search(text):
        return scope()
    if _GUARANTEE.search(text):
        return reply("read_only",
                     "This review cannot certify the producer, establish acceptance by customs or issue an official duty assessment.",
                     "لا توثّق هذه المراجعة المنتج ولا تضمن قبول الجمارك ولا تُصدر تقييماً رسمياً للرسم.")
    ship_day = _SHIP_DAY.search(text)
    declaration = DECLARATION.search(text)
    # "Show the current declaration" is a request for evidence. "Is the
    # declaration current?" asks about the dates in that evidence.
    date_description = (declaration or ship_day) and _DATE_ADJECTIVE.search(
        text, declaration.end() if declaration else 0)
    timing_query = bool(EXPIRY.search(text) or DATE_COVERAGE.search(text) or _VALIDITY.search(text)
                        or date_description
                        or (ship_day and re.search(r"\b(?:[يت]غطي|[يت]ستمر|[يت]كفي)\b", text))
                        or (ship_day and declaration and re.search(r"\b(?:until|through|حتي)\b", text)))
    legal_authority = _LEGAL_AUTHORITY.search(text)
    if _AGENCIES.search(text) and not payment and not legal_authority:
        roles = authority(copy["corridor"])
        return reply("authorities", roles["limits"][0], roles["limits"][1], institutions=roles)
    if _ACTION.search(text) and (re.search(r"\b(?:send|submit|approve|order|buy|purchase|reopen|delete|ارسل|ادفع|اشتري|احذف)\b", text)
                                 or not re.search(r"what if|why|what happens|ماذا لو|لماذا", text)):
        return reply("read_only",
                     "A question cannot change a signed record, request information, sign or submit. Use the separate determination control.",
                     "السؤال لا يغيّر السجل الموقّع ولا يطلب المعلومات أو يوقّع أو يقدّم طلباً. استخدم إجراء تسجيل الملاحظة المنفصل.")
    if target.problem == "scope" or (trial and role != "calculation"):
        return scope()
    if (lots is not None or piece) and _LOT_PRIVATE.search(text):
        return scope()
    if target.problem == "lot":
        return breakdown("clarify")
    if target.problem:
        return clarify(target.problem)
    if (not trial and not _COMPARE.search(text) and _BRIDGE.search(text) and _BASIS.search(text)
            and (INVOICE.search(text) or re.search(r"\bfob\b|فوب", text))):
        if role != "calculation":
            return scope()
        calc = data["calculation"]
        receipt = calc["documents"].get("invoice_basis")
        if not receipt:
            return reply("unavailable",
                         "This edition contains no confirmed non-FOB invoice reconciliation receipt.",
                         "لا يتضمن هذا الإصدار إيصال مطابقة مؤكداً لفاتورة بغير شرط فوب.")
        return reply("calculation",
                     "The exporter reconciled the invoice to FOB for this edition. The receipt identifies that check. "
                     "Its reference and adjustments remain private. Customs value is separate.",
                     "طابق المصدّر الفاتورة مع قيمة فوب لهذا الإصدار. يحدّد الإيصال هذا الفحص. "
                     "تظلّ المراجع والتعديلات خاصة. القيمة الجمركية مستقلة.",
                     calculation=calc)
    if named_route and not _EDITION.search(text):
        if role != "calculation":
            return scope()
        record = data["calculation"]["rule"]["evidence"].get("national") or {}
        if ((arab and not (record.get("jo_shipment") or record.get("jo_gazette")))
                or (common and not record.get("eaeu"))
                or (release and not (record.get("eaeu") or {}).get("wto"))):
            return reply("unavailable", "This signed calculation does not identify that customs route.",
                         "لا يحدّد هذا الحساب الموقّع ذلك المسار الجمركي.")
        if trial:
            return reply("unavailable", "A review cannot choose another customs route or combine reliefs. Ask about the recorded terms.",
                         "لا تتيح المراجعة اختيار مسار جمركي آخر أو جمع الإعفاءات. اسأل عن الشروط المسجّلة.")
    if payment and not trial and not _EDITION.search(text):
        if role != "calculation":
            return scope()
        return calculation_reply()
    if _COMPARE.search(text) and not trial:
        if not earlier:
            return reply("unavailable",
                         "I need two explicitly shared signed editions to compare them.",
                         "تتطلب المقارنة نسختين موقّعتين جرت مشاركتهما صراحةً.")
        comparison = compare(earlier, edition)
        fields = len(comparison["changes"])
        first, last = comparison["from"]["edition"], comparison["to"]["edition"]
        if piece:
            n = piece["number"]
            match = next((r for r in comparison.get("lots", []) if r["number"] == n), None)
            if not match:
                return reply("unavailable",
                             "Both versions must identify the same selected offer to compare numbered lots.",
                             "لمقارنة الدفعات المرقّمة يجب أن تحدد النسختان العرض المختار نفسه.")
            a, b = match["earlier"], match["revised"]
            return reply("comparison",
                         f"Lot {n} · version {first}, {a.get('reference') or 'exporter check'} through {a['valid_to']}. "
                         f"Version {last}, {b.get('reference') or 'exporter check'} through {b['valid_to']}. "
                         "Both editions identify the same offer. The issuer is unverified.",
                         f"الدفعة {n} · النسخة {first}، {a.get('reference') or 'فحص المصدّر'} حتى {a['valid_to']}. "
                         f"النسخة {last}، {b.get('reference') or 'فحص المصدّر'} حتى {b['valid_to']}. "
                         "تعود النسختان إلى العرض نفسه. لم تُوثّق جهة الإصدار.",
                         comparison=comparison, lot=piece, line_id=focus["line_id"])
        return reply("comparison",
                     f"Versions {first} and {last} have {fields} differences in the shared fields. Both signatures checked.",
                     f"يوجد {fields} اختلافاً في الحقول المشتركة بين النسختين {first} و{last}. تحقّقت من التوقيعين.",
                     comparison=comparison)
    if trial:
        change = variation(text, target, data)
        if "clarify" in change:
            return clarify(change["clarify"])
        if piece:
            if change.get("line_id") != focus["line_id"]:
                return clarify("material")
            change["lot_number"] = piece["number"]
        if (change["kind"] in {"reject_origin", "exclude_declaration"} and focus
                and focus["treatment"] == "non_originating"):
            lid = focus["line_id"]
            return reply("clarify",
                         f"{lid} already counts as non-originating in this edition. There is no party claim to remove. Which other input or change should I test?",
                         f"احتُسب {lid} أصلاً كمدخل غير منشئ في هذه النسخة. لا يوجد ادعاء منشأ من طرف لاستبعاده. ما المدخل أو التغيير الآخر المطلوب؟",
                         line_id=lid, material=focus)
        try:
            result = calculate(edition, change)
        except (ValueError, ValidationError):
            if piece:
                return reply("clarify",
                             "This lot and assumption cannot be isolated from the signed evidence. Check the allocation, unit, classification and declaration before testing another change.",
                             "لا تسمح الأدلة الموقّعة بعزل هذه الفرضية للدفعة. راجع توزيع التكلفة والوحدة والتصنيف والإقرار قبل اختبار تغيير آخر.")
            return clarify({"non_origin_country":"country", "invoice_value":"invoice",
                            "declaration_expiry":"date"}.get(change["kind"]))
        en, arabic = trial_summary(result)
        return reply("counterfactual", en, arabic, trial=result, line_id=change.get("line_id"))
    if target.list_lots:
        if (_COST.search(text) or _LOT_COST.search(text)) and role != "calculation":
            return scope()
        return breakdown("declaration")
    if _DOCUMENTS.search(text):
        docs = data.get("documents", copy["documents"])
        details = {"documents": docs, "checks": copy["checks"]}
        if "materials" in data:
            details["materials"] = data["materials"]
            if "change" in copy:
                details["offers"] = copy["change"]["offers"]
        return reply("documents",
                     f"{len(docs)} shipment documents are visible here. The listed fields and source pointers are separate from original files. "
                     "An absent page or link means I cannot point to an original.",
                     f"تظهر هنا {len(docs)} من مستندات الشحنة. الحقول والإشارات المعروضة منفصلة عن الملفات الأصلية. "
                     "غياب الصفحة أو الرابط يعني أنني لا أستطيع الإشارة إلى الأصل.", **details)
    origin_proof = bool(target.explicit and _PROOF.search(text) and _ORIGIN.search(text))
    if (INVOICE.search(text) and not origin_proof) or re.search(
            r"consignee|invoice date|packing list|bill of lading|مرسل اليه|بوليصه", text):
        docs = copy["documents"]
        rows = [row for row in copy["checks"] if row.get("source") is not None]
        if INVOICE.search(text):
            invoices = {r["id"] for r in docs if r["kind"] == "commercial_invoice"}
            rows = [r for r in rows if r["source"] in invoices]
            docs = [r for r in docs if r["id"] in invoices]
            if _ORIGIN.search(text) and re.search(r"country|origin|منشا|بلد", text):
                rows = [r for r in rows if r["field"] == "doc_origin_country"]
                values = [r["value"] for r in rows if r.get("value")]
                if len(values) == 1:
                    return reply("fields",
                                 f"Invoice country of origin field · {values[0]}. The invoice alone cannot authenticate a material's origin.",
                                 f"حقل بلد المنشأ في الفاتورة · {values[0]}. لا توثّق الفاتورة وحدها منشأ مدخل.",
                                 documents=docs, checks=rows)
                return reply("unavailable",
                             "The shared invoice fields do not identify a single country of origin. Check the original invoice.",
                             "لا تحدد حقول الفاتورة المشتركة بلد منشأ واحداً. راجع أصل الفاتورة.",
                             documents=docs, checks=rows)
        missing = sum(1 for row in rows if row["status"] == "needed")
        return reply("fields",
                     f"I can cite {len(rows)} shared fields. {missing} still need evidence. A reported value is not issuer verification.",
                     f"يمكن إسناد {len(rows)} من الحقول المشتركة. ما زال {missing} منها بحاجة إلى دليل. القيمة المبلّغ عنها لا تؤكد صحتها لدى الجهة المصدرة.",
                     documents=docs, checks=rows)
    if role == "chamber":
        return scope()
    explicit_rule = _PROVISION.search(text) or legal_authority
    if not timing_query and (explicit_rule or (
            _RULE.search(text) and not re.search(r"why did|لماذا", text)
            and not (target.explicit and (_ORIGIN.search(text) or DECLARATION.search(text))))):
        if target.unidentified and (MATERIAL.search(text) or _ORIGIN.search(text) or DECLARATION.search(text)):
            return clarify("material")
        citations = rule["treaty_citation"]
        code = rule["psr_rule_code"]
        provisions = focus.get("provisions", []) if focus else []
        en = [f"The signed screen applied {code} to the finished product under {citations}."]
        ar = [f"طبّق الفحص الموقّع {arabic_label(code) if code else '—'} على المنتج النهائي وفق {citations}."]
        if focus:
            reason, reason_ar = _treatment(focus)
            en.append(f"{focus['line_id']} was {reason}. Check the input’s own origin separately.")
            ar.append(f"{focus['line_id']} · {reason_ar}. تحقّق من منشأ المدخل نفسه بصورة منفصلة.")
            if not provisions:
                en.append("This copy does not identify a separate provision for the input.")
                ar.append("لا تحدد هذه النسخة نصاً خاصاً بهذا المدخل.")
        for p in provisions:
            en.append(f"{p['reference']} · {p['en']}")
            ar.append(f"{p['reference']} · {p['ar']}")
        return reply("rule", " ".join(en), " ".join(ar),
                     rule=rule, provisions=provisions, line_id=focus["line_id"] if focus else None)
    # RVC and the shipment's origin screen refer to the finished product.
    # A material mentioned alongside them is a contribution, not the verdict.
    subject = target.explicit or MATERIAL.search(text)
    product_check = _FINISHED.search(text) and (_ORIGIN.search(text) or _ELIGIBILITY.search(text))
    aggregate = _FORMULA.search(text) or (not subject and (_CALC.search(text) or product_check))
    if aggregate and not timing_query and not DECLARATION.search(text):
        if "calculation" not in data:
            return scope()
        calc = data["calculation"]
        outcome = {
            "QUALIFIES": ("passes the modelled origin screen", "يستوفي فحص المنشأ وفق النموذج"),
            "DOES_NOT_QUALIFY": ("fails the modelled origin screen", "لا يستوفي فحص المنشأ وفق النموذج"),
        }.get(calc["verdict"], ("needs review before eligibility can be established", "يحتاج إلى مراجعة قبل تأكيد الأهلية"))
        context = {}
        en = f"Signed calculation for {copy['product']} · HS {calc['hs']}. The finished product {outcome[0]}. {_numbers(calc['rvc'])}. "
        ar = f"الحساب الموقّع للمنتج {copy['product']} · HS {calc['hs']}. المنتج النهائي {outcome[1]}. {_numbers(calc['rvc'], True)}. "
        if subject and focus:
            if target.unidentified:
                return clarify("material")
            context.update(material=focus, line_id=focus["line_id"])
            en += f"{focus['line_id']} contributes to the product calculation. It has no separate percentage here. "
            ar += f"يدخل {focus['line_id']} في حساب المنتج. لا توجد له نسبة مستقلة هنا. "
        return calculation_reply(en, ar, **context)
    if not focus and "materials" in copy and (timing_query or DECLARATION.search(text)
                                               or MATERIAL.search(text) or _ORIGIN.search(text)):
        return clarify("material")
    if focus and (timing_query or DECLARATION.search(text) or MATERIAL.search(text)
                  or _ORIGIN.search(text) or target.explicit or re.search(r"classif|why|لماذا|تصنيف", text)):
        if target.unidentified:
            return clarify("material")
        if not piece and lots is not None:
            if timing_query and re.search(r"\b(?:supplier|lot|vendor|batch)\b|مورد|دفع[ةه]", text):
                return breakdown("clarify")
            if DECLARATION.search(text) and not timing_query:
                return breakdown("declaration")
        locator = piece or focus["evidence"]
        lid = focus["line_id"]
        until = locator.get("valid_to")
        page = locator.get("page")
        context = {"line_id": lid, "material": focus, "rule": rule}
        if piece:
            context["lot"] = piece
        elif focus["is_focus"] and "change" in copy:
            context["offers"] = copy["change"]["offers"]
        if timing_query:
            if not until:
                return reply("unavailable", f"{lid} has no recorded declaration expiry. Current validity is unknown.",
                             f"لا يوجد تاريخ انتهاء مسجل لإقرار {lid}. الصلاحية الحالية غير معروفة.", **context)
            expiry = calendar_day(until)
            deadline = calendar_day(copy["ship_by"])
            # A date in a question is neither a new expiry nor a revised
            # shipment instruction. Compare it separately with the signed end.
            enquiry_en = enquiry_ar = ""
            dates = _NUMERIC_DAY.findall(target.remainder)
            if dates:
                try:
                    if len(dates) != 1 or not ISO_DAY.fullmatch(dates[0]):
                        raise ValueError()
                    check = calendar_day(dates[0])
                except ValueError:
                    return reply("clarify", "Which one date should I compare? Use YYYY-MM-DD.",
                                 "ما التاريخ الذي تريد مقارنته؟ اذكر تاريخاً واحداً بصيغة YYYY-MM-DD.")
                context["date_check"] = {"day": check.isoformat(), "expired": expiry < check}
                enquiry_en = (f"The recorded expiry is before {check}. " if expiry < check else
                              f"The recorded expiry is on or after {check}. ")
                enquiry_ar = (f"تاريخ الانتهاء المسجّل يسبق {check}. " if expiry < check else
                              f"تاريخ الانتهاء المسجّل يوافق {check} أو يليه. ")
            timing = "expired" if expiry < day else "before_shipment" if expiry < deadline else "through_shipment"
            details = {
                "expired": ("Expired as of the review date", "انتهت الصلاحية في تاريخ المراجعة"),
                "before_shipment": ("Current today but expires before shipment", "ساري اليوم وينتهي قبل الشحن"),
                "through_shipment": ("Recorded validity covers shipment", "تغطي الصلاحية المسجلة تاريخ الشحن"),
            }[timing]
            coverage_en = "covers" if expiry >= deadline else "falls before"
            coverage_ar = "يغطي" if expiry >= deadline else "يسبق"
            subject_en = f" · Lot {piece['number']}" if piece else " · Earliest declaration" if lots else ""
            subject_ar = f" · الدفعة {piece['number']}" if piece else " · أقرب تاريخ انتهاء" if lots else ""
            return reply("expiry",
                         f"{lid}{subject_en} · {enquiry_en}{details[0]}. Recorded through {until}. "
                         f"The expiry {coverage_en} the shipment date {deadline}. Reviewed {day}. "
                         "This date check cannot authenticate the issuer or establish acceptance.",
                         f"{lid}{subject_ar} · {enquiry_ar}{details[1]}. الصلاحية المسجّلة حتى {until}. "
                         f"تاريخ الانتهاء {coverage_ar} تاريخ الشحن {deadline}. المراجعة {day}. "
                         "لا يُوثّق فحص التواريخ جهة الإصدار ولا يضمن القبول.",
                         timing=timing, covers_shipment=expiry >= deadline, **context)
        if (_COST.search(text) or piece and _LOT_COST.search(text)) and not origin_proof:
            if role != "calculation":
                return scope()
            if piece:
                return reply("material_value",
                             f"{lid} · Lot {piece['number']} accounts for AED {piece['cost_aed']:,.2f} of the signed AED {focus['cost_aed']:,.2f} material total.",
                             f"{lid} · قيمة الدفعة {piece['number']} هي {piece['cost_aed']:,.2f} درهم من إجمالي البند الموقّع {focus['cost_aed']:,.2f} درهم.",
                             **context)
            return reply("material_value",
                         f"{lid} · The signed material cost is AED {focus['cost_aed']:,.2f}. Use one alternative AED amount to test a change.",
                         f"{lid} · قيمة المدخل الموقّعة {focus['cost_aed']:,.2f} درهم. لاختبار التغيير، اذكر مبلغاً بديلاً واحداً بالدرهم.",
                         **context)
        if origin_proof or (DECLARATION.search(text) and not re.search(r"why|لماذا", text)):
            if locator.get("source") == "current_materials":
                ref = locator.get("reference")
                en = (f"Returned bill reference {ref}, reported page {page}. " if ref else
                      "No document reference or page for the bill was released. ")
                ar = (f"مرجع قائمة المواد المعادة {ref}، الصفحة المُبلّغ عنها {page}. " if ref else
                      "لم يُشارَك مرجع مستند أو رقم صفحة لقائمة المواد. ")
                return reply("declaration",
                             f"{lid} · The exporter reports checking the original records for the existing bill. "
                             f"{en}No separate supplier declaration was shared or authenticated.",
                             f"{lid} · أفاد المصدّر بمراجعة المستندات الأصلية للمواد الحالية. "
                             f"{ar}لم يُشارك إقرار مستقل من المورّد ولم تُوثّق جهة الإصدار.", **context)
            found = bool(locator.get("excerpt"))
            en, arabic = (
                (f"{lid} · Page {page} of the simulated supplier PDF states “{locator['excerpt']}” The issuer is fictional.",
                 f"{lid} · في الصفحة {page} من ملف المحاكاة «{locator['excerpt']}» الجهة المصدرة افتراضية.")
                if found and locator["source"] == "sample_pdf" else
                (f"{lid} · Reference {locator.get('reference') or '—'}, page {page or '—'}. "
                 "A source reference is shared. I cannot authenticate or display an original signed declaration.",
                 f"{lid} · المرجع {locator.get('reference') or '—'}، الصفحة {page or '—'}. "
                 "المتاح مرجع فقط. لا يمكنني توثيق أصل الإقرار الموقّع أو عرضه."))
            if piece:
                ref = locator.get("reference")
                label = ("reported page", "الصفحة المُبلّغ عنها") if locator.get("page_basis") == "reported" else ("page", "الصفحة")
                en = (f"{lid} · Lot {piece['number']} · " + (f"Reference {ref}, {label[0]} {page or '—'}. " if ref else
                      "Only the exporter’s declaration check is shared. No separate original or page was released. ") +
                      f"Recorded through {until}. The issuer is unverified.")
                arabic = (f"{lid} · الدفعة {piece['number']} · " + (f"المرجع {ref}، {label[1]} {page or '—'}. " if ref else
                          "المتاح هو فحص المصدّر للإقرار. لم يُشارك أصل منفصل أو رقم صفحة. ") +
                          f"الصلاحية المسجّلة حتى {until}. لم تُوثّق جهة الإصدار.")
            if INVOICE.search(text):
                en = "The invoice alone cannot establish the material’s origin. " + en
                arabic = "لا تثبت الفاتورة وحدها منشأ المدخل. " + arabic
            return reply("declaration", en, arabic, **context)
        country = focus.get("origin_country") or "—"
        reference = locator.get("reference") or locator.get("location") or "—"
        if piece:
            lid += f" · {piece['number']}/{len(lots)}"
        page_en, page_ar = (f", page {page}", f"، الصفحة {page}") if page else (", no original page supplied", "، لا توجد صفحة أصلية مرفقة")
        treatment = _treatment(focus)
        if locator.get("source") == "current_materials":
            if locator.get("reference"):
                page_en = f", reported page {page} of the returned bill"
                page_ar = f"، الصفحة المُبلّغ عنها {page} من قائمة المواد المعادة"
        return reply("origin",
                     f"{lid} · {country} was {treatment[0]}. Check the input’s own origin. "
                     f"Source · {reference}{page_en}. There is no independent confirmation from an issuer.",
                     f"{lid} · {country} {treatment[1]}. المصدر · {reference}{page_ar}. لا يوجد تصديق مستقل من جهة الإصدار.",
                     **({"calculation": data["calculation"]} if "calculation" in data else {}),
                     **context)
    return reply("clarify",
                 "Ask about one material, a declaration, expiry, the applicable rule, calculations, shared documents or version changes.",
                 "اسأل عن مادة أو إقرار أو تاريخ انتهاء أو القاعدة المطبقة أو الحسابات أو المستندات أو الفروق بين النسخ.")
