"""Bilingual routing for post-shipment questions and unconfirmed attachments.

The caption only selects a queue. It cannot grant authority or supply a value.
Answers use a fresh, verified reconciliation in this private conversation.
"""
from __future__ import annotations

import re

from cepa.duration_text import days_ar, days_en
from cepa import outcome_calc as calc, outcome_evidence as ev
from cepa.commerce_questions import folded

_CAPTIONS = {
    "assessment": (
        r"\b(?:duty|import duty|customs|customs duty) (?:assessment|assessments|decision|determination)\b"
        r"|\b(?:customs|authority) (?:has |have )?assessed (?:the )?(?:import |customs )?dut(?:y|ies)\b"
        r"|\b(?:assessed duty|dut(?:y|ies) assessed|customs assessed value)\b"
        r"|تقييم (?:الرسوم|الجمارك|الرسم)|التقييم الجمركي|قرار الجمارك|الرسوم المقدرة"
    ),
    "payment": (
        r"\b(?:duty|duties|customs|duty payment|customs payment|customs duty payment) (?:paid|payment|receipt|release|remittance)\b"
        r"|\b(?:proof of (?:duty )?payment|payment receipt|paid (?:the )?(?:import |customs )?dut(?:y|ies)|"
        r"payment of (?:the )?(?:import |customs )?dut(?:y|ies)|zero[- ]duty release)\b"
        r"|ايصال (?:دفع |سداد )?(?:الرسم|الرسوم|الجمارك|الدفع|السداد)|(?:سداد|دفع) (?:الرسم|الرسوم) الجمركي"
        r"|اثبات (?:دفع|سداد) الرسوم|الافراج (?:الجمركي )?دون رسوم"
    ),
    "adjustment": (
        r"\b(?:corrected|final revised|revised|amended) (?:customs |duty )?assessment\b"
        r"|تصحيح جمركي|التقييم (?:الجمركي )?(?:المصحح|المعدل)"
    ),
    "rejection": r"\brejection notice\b|\b(?:preference|tariff claim) (?:rejected|refused|denied)\b|اشعار الرفض|رفض التفضيل",
    "invoice": r"\b(?:commercial|final export|export|sales?) invoice\b|الفاتورة التجارية|فاتورة التصدير",
    "supplier": r"\b(?:supplier|vendor)(?:'s)? (?:final )?invoice\b|\bfinal supplier invoice\b|فاتورة المورد",
    "freight": r"\b(?:transport|freight|insurance|shipping|logistics) (?:invoice|statement|receipt)\b|فاتورة الشحن|تكاليف الشحن",
    "import": r"\b(?:import|entry) declaration\b|بيان الاستيراد|التصريح بالاستيراد",
    "export": r"\b(?:export|dispatch) declaration\b|بيان التصدير|اقرار التصدير",
    "broker": r"\b(?:broker(?:'s)? (?:statement|comparison)|comparable (?:ordinary|standard) duty)\b|بيان المخلص",
    "certificate": r"\b(?:issued |final )(?:certificate of origin|origin certificate)\b|شهادة المنشا الصادرة",
    "production": r"\b(?:production|manufacturing) (?:cost )?(?:ledger|statement)\b|دفتر تكاليف التصنيع",
    "settlement": r"\b(?:commercial settlement|final settlement|settlement statement)\b|التسوية التجارية النهائية",
    "buyer": r"\b(?:importer|buyer|customer)(?:'s)? confirmation\b|تاكيد المشتري",
    "baseline": r"\b(?:comparable |alternative )?commercial alternative\b|البديل التجاري",
}
_CAPTIONS = {kind: re.compile(pat) for kind, pat in _CAPTIONS.items()}
_UNSURE = re.compile(
    r"\b(?:or|not|isn't|don't|do not|never|unsure|uncertain|ignore|instead|wrong|unrelated|might be|maybe|"
    r"cancel|delete|revoke|send to|forward to|either|dispute|withdraw)\b|(?:ليس|لا |او |اشك|غير متاكد|احذف|اسحب|ارسل الي|تجاهل)"
)


def caption(text):
    """One intent without instructions or a conflict. Do not consult document contents."""
    raw = folded(text)
    hits = {key for key, pat in _CAPTIONS.items() if pat.search(raw)}
    if "adjustment" in hits:
        hits.discard("assessment")
    if not hits:
        return None
    if len(hits) != 1 or _UNSURE.search(raw):
        return "unclear"
    return next(iter(hits))


def clarify(conv):
    conv.say(
        "I can’t assign that file to one document type. Attach one item with a clear caption such as "
        "“Outcome payment” or “Outcome assessment”. I haven’t filed or credited anything.",
        "لم أستطع تحديد نوع واحد للمستند. أرفق مستندًا واحدًا مع وصف واضح مثل «النتيجة إيصال الرسم» أو "
        "«النتيجة التقييم الجمركي». لم أسجل الملف أو أحتسب أي مبلغ.",
        tool="collect_actuals",
        read_only=True,
    )


# Arithmetic inputs used for a value. Additional evidence gates and
# cross-checks stay in outcome_calc. Both chat and the detail view cite
# these same original statement lines using the current book's bindings.
_DUTY = ("ordinary_aed", "paid_aed", "granted", "assessed_aed", "assessed_value_aed", "comparison_value_aed")
_COMMERCIAL = ("alt_duty_aed", "paid_aed", "alt_value_aed")
_MARGIN = ("settled_aed", "production_aed", "seller_other_aed", "seller_transport_aed", "seller_duty_aed")
_ALT = ("alt_price_aed", "alt_seller_cost_aed", "alt_seller_duty_aed")
_LANDED = (
    "settled_aed",
    "freight_aed",
    "insurance_aed",
    "seller_transport_aed",
    "buyer_other_aed",
    "paid_aed",
    "seller_duty_aed",
)
_BUYER = _LANDED + ("alt_price_aed", "alt_buyer_cost_aed", "alt_duty_aed", "alt_seller_duty_aed")
_COMBINED = tuple(dict.fromkeys(_MARGIN + _ALT + _BUYER))
INPUTS = {
    "documented_duty_reduction_aed": _DUTY,
    "commercial_duty_difference_aed": _COMMERCIAL,
    "actual_exporter_margin_aed": _MARGIN,
    "alternative_margin_aed": _ALT,
    "exporter_delta_aed": _MARGIN + _ALT,
    "buyer_landed_aed": _LANDED,
    "importer_delta_aed": _BUYER,
    "net_combined_aed": _COMBINED,
    "additional_sourcing_aed": ("supplier_aed", "alt_sourcing_aed"),
    "additional_uae_procurement_aed": ("uae_spend_aed", "alt_uae_spend_aed"),
    "duty_variance_aed": _DUTY,
    "revision_variance_aed": _COMMERCIAL,
    "net_variance_aed": _COMBINED,
}
_FORECAST = {
    "duty_variance_aed": ("original", "gross_aed"),
    "revision_variance_aed": ("revised", "gross_aed"),
    "net_variance_aed": ("revised", "combined_delta_aed"),
}


def _inputs(book, key):
    if book.get("materials_scope"):
        if key == "additional_sourcing_aed":
            return ("materials_aed", "alt_materials_aed")
        if key == "additional_uae_procurement_aed":
            return ("uae_materials_aed", "alt_uae_materials_aed")
    return INPUTS.get(key, (key,))


def sources(book, key):
    if not book or book["issues"] or book["pending"] or book["metrics"].get(key) is None:
        return []
    parts = []
    for field in _inputs(book, key):
        for item in book["links"].get(field, []):
            labels = ev.key_label(field)
            if item.get("line_id"):
                labels = tuple(label + " · " + item["line_id"] for label in labels)
            parts.append({"field": field, "label": labels, **item})
    return parts


def provenance(book, forecast):
    """Private render data, never written into or substituted for a signed edition."""
    data = {}
    for key in calc.LABELS:
        if not (parts := sources(book, key)):
            continue
        data[key] = {"parts": parts}
        if key in _FORECAST:
            base, field = _FORECAST[key]
            value = (forecast.get(base) or {}).get(field)
            if value is not None:
                data[key]["projection"] = {"value": value, "basis": base, "digest": forecast["digest"]}
    return data


_DIFFERENCE = re.compile(
    r"\b(?:how far off|deviat\w*|variance|versus|compared? (?:with|to)|miss(?:ed)?|off by|difference|"
    r"compare|accuracy|accurate|how close|how wrong)\b.{0,65}\b(?:estimate|projection|forecast|prediction)s?\b"
    r"|\b(?:estimate|forecast|projection|prediction)s?\b.{0,44}\b(?:variance|difference|off|actuals?|accuracy|wrong|miss)\b"
    r"|(?:الفرق|فرق|مقارنة|الفارق|دقة|اخطا|انحراف).{0,40}(?:التوقع|التقدير|توقعنا)"
)
_ORDINARY = re.compile(
    r"\b(?:without (?:the |any |a )?(?:preference|preferential (?:treatment|rate)|cepa)|"
    r"(?:ordinary|normal|standard|non[- ]preferential|mfn) dut(?:y|ies)|without (?:this|the) agreement)\b"
    r"|(?:بدون|دون) (?:التفضيل|المعاملة التفضيلية|الاتفاقية)|الرسم (?:العادي|غير التفضيلي)"
)
_EXACT_ENTRY = re.compile(
    r"\b(?:same|identical|exact|that) (?:entry|filing|shipment|consignment|customs value)\b|"
    r"\b(?:this|our) (?:entry|import|filing)\b|would .{0,10}have (?:paid|owed)|"
    r"نفس (?:القيد|الشحنة|التصريح)|لهذا القيد|كنا سندفع"
)
# A first-person report of earnings means the exporter's realised margin.
# A saving or an improvement still needs the relevant counterfactual.
_EARNINGS = re.compile(
    r"\b(?:did (?:i|we) (?:actually |really |end up |finally )?(?:make|earn|clear|net|pocket|take home)|"
    r"(?:i|we) (?:have |had )?(?:actually |really |finally )?(?:made|earned|cleared|netted|took home)|"
    r"(?:my|our) (?:actual |realized |realised )?(?:earnings|profit))\b|"
    r"(?:كم|ايش|شو|ماذا) (?:كان )?(?:صافي )?(?:ربحت|ربحنا|ربحي|كسبت|كسبنا|ارباحنا|ارباحي)|"
    r"(?:حققنا|حققت) (?:فعلا )?من (?:ربح|ارباح)"
)
_RELATIVE = re.compile(
    r"\b(?:last|previous|latest|most recent) (?:shipment|consignment|order|delivery)\b|"
    r"(?:اخر (?:شحنة|طلب)|الشحنة (?:السابقة|الاخيرة|الماضية))"
)


def relative(text):
    return bool(_RELATIVE.search(folded(text)))


_POST = re.compile(
    r"\b(?:actuals?|realised|realized|actually (?:sav\w*|pay|paid|spend|make|gain|receive)|"
    r"dut(?:y|ies) paid|paid (?:in )?dut(?:y|ies)|customs outcome|reconcil\w*|duty receipt|post[- ]shipment|"
    r"what did we save|how much (?:customs |duty )?did (?:i|we) pay|"
    r"what (?:did|have) (?:we|i) (?:paid|pay|save|spent|spend|made|make)|"
    r"(?:went to|did .{0,16} (?:earn|save|keep|gain|receive|benefit|get))|"
    r"(?:additional |incremental )?(?:uae|local) (?:procurement|purchases?).{0,38}did|"
    r"did .{0,50}(?:generate|create|pay|purchase|procure)|(?:our records|documents?|receipt) (?:prove|show)|"
    r"(?:certificate|origin certificate) (?:was |has been |already )?issued|"
    r"preference (?:was |has been )?(?:granted|denied|rejected|accepted|claimed)|"
    r"how much (?:did|was|had)|have we (?:received|paid|been charged|claimed)|"
    r"(?:paid|saved|incurred|assessed) (?:at|by|to) customs)\b"
    r"|النتائج الفعلية|التسوية|وفرنا|كم وفر|نتيجة الشحنة|الرسوم المدفوعة|بعد الشحن|المطابقة المالية|الفعلي(?:ة)?|"
    r"دفعنا|سددنا|الرسم المدفوع|الرسوم المقدرة|صدرت الشهادة|تم اصدار الشهادة|مشترياتنا المحلية|منح التفضيل|"
    r"رفض التفضيل|كم (?:استفاد|دفع|ربح|ذهبت|بلغت)"
)
_CONTEXT = re.compile(
    r"\b(?:what about|where|how much|and|which|show me|our|my|the|who|which side|how did|"
    r"any|were|did|how was|what was|what were|was that|was|is there|actuals|buyer|importer|exporter|receipt)\b"
    r"|وكم|وماذا|كم|ومين|الفعلي|المورد|المشتري|التكاليف|الهامش|المصدر|الجمارك"
)
_PROSPECT = re.compile(
    r"\b(?:if|assuming|suppos(?:e|ing)|what[- ]if|would|could|will|prospective|projected|"
    r"forecast|estimate|current price|selling price|next shipment|next order|today's price|"
    r"maximum|negotiat\w*|invest\w*|quote|propos\w*|increase my|raise|can (?:i|we)|"
    r"اذا|لو|سوف|في حال|التوقع|توقعات|سعر البيع|مشروع|يمكنني)\b"
)
_COMMAND = re.compile(
    r"^(?:(?:please|kindly) )?(?:send|accept|approve|reject|pay|sign|submit|order|file|change|withdraw|"
    r"amend|correct|request|contact|hold|revoke|ادفع|ارسل|اعتمد|وافق|قدم|اسحب|تواصل)\b"
)


_STATEMENT = re.compile(
    r"\b(?:save[ds]?|savings?|paid|pay|duty|duties|customs|actuals?|realised|realized|"
    r"reconcil\w*|post[- ]shipment|settlement|shipment results?)\b"
    r"|النتائج الفعلية|التسوية|وفرنا|كم وفر|نتيجة الشحنة|المطابقة المالية|دفعنا|سددنا|بعد الشحن|الوفر الفعلي"
)
_DETAILS = re.compile(
    r"^(?:please )?(?:(?:show me|where is|where s|which|what is|what s|give me|cite|where are) )?"
    r"(?:(?:the|your|its|supporting) )?(?:proof|source|evidence|receipt|document|line)s?"
    r"(?: (?:is |was )?(?:for |of |supports? |behind |shows? )?(?:that|this|it|that figure|that number|that amount))?"
    r"$|^where did (?:you get (?:this|that)|(?:this|that)(?: figure| number)? come from)$|"
    r"^(?:(?:وين|من وين|اين|ما|ما هو|هات|ارني|اعطني) )?(?:المصدر|مصدرها|الدليل|الاثبات|المستند|الايصال)(?: (?:علي ذلك|لهذا))?$"
)


def select(conv, text, requested):
    """Return an ordered list, [] for summary, or None for another conversation."""
    q = folded(text)
    if not q or _COMMAND.search(q):
        return None
    from cepa.invoice_actions import question as invoice_question
    if invoice_question(text):
        # An invoice-to-FOB check is a pre-signing evidence decision. A
        # genuine payment or post-entry reconciliation still belongs here.
        return None
    if _DIFFERENCE.search(q):
        if re.search(r"\b(?:if|would|might|will|new rate|proposal|assume|investment)\b|اذا|سوف|استثمار", q):
            return None
        if re.search(r"net|combined|joint|المشترك|الصافي", q):
            return ["net_variance_aed"]
        if re.search(r"original|اول|الاصلي", q):
            return ["duty_variance_aed"]
        return ["net_variance_aed", "duty_variance_aed", "revision_variance_aed"]
    if (
        _ORDINARY.search(q)
        and _EXACT_ENTRY.search(q)
        and not re.search(
            r"\b(?:future|next|will|change|new price|if we|estimate)\b|الشحنة القادمة|السعر الجديد", q
        )
    ):
        return ["ordinary_aed"]
    if _PROSPECT.search(q):
        return None
    from cepa.dialogue import previous

    if _DETAILS.fullmatch(q.strip(" .?,!؟،")):
        last, stale = previous(conv, recorded=True) or ({}, True)
        if stale or last.get("tool") != "outcome_summary":
            return None
        # Carry only the measure names, never the previous amount. Fresh
        # evidence can supersede it between these two turns.
        return [k for k in last.get("measures", []) if k in ev.FACTS or k in calc.LABELS]
    target = requested(q)
    if not target and not _STATEMENT.search(q):
        return None
    if not (_POST.search(q) or _EARNINGS.search(q) and (
        _RELATIVE.search(q) or re.search(r"\b(?:did|have|made|earned|actual|actually|netted)\b|فعلا|بالفعل|ربحنا|ربحت|كسبنا|كسبت", q)
    )):
        if not target or not _CONTEXT.search(q):
            return None
        last, stale = previous(conv, recorded=True) or ({}, True)
        if stale or last.get("tool") not in {
            "outcome_summary",
            "collect_actuals",
            "outcome_followup",
            "outcome_alert",
        }:
            return None
    return [target] if target else []


def milestones(text):
    if re.search(r"\bcertificate\b|الشهادة|شهادة المنشا", text) and re.search(
        r"\b(?:issued|issue|records|received|prove|issued by|evidence|status)\b|صدرت|اصدار|دليل|استلمنا|حالة",
        text,
    ):
        return "certificate_issued"
    if re.search(r"preferen|التفضيل", text):
        if re.search(r"rejected|refused|denied|رفض|مرفوض", text):
            return "rejected"
        if re.search(r"granted|accepted|approved|منح|قبول", text):
            return "granted"
        if re.search(r"claimed|طلب التفضيل", text):
            return "claimed"
    if re.search(r"\b(?:dispatched|shipped)\b|ارسلت الشحنة|تم شحن", text):
        return "dispatched"
    return None


def _measure(book, key):
    if book.get("materials_scope") and key in ("supplier_aed", "lead_days", "documents_complete"):
        return ("No supplier was selected. These records cover the existing bill. Check individual invoices in Actual results.",
                "لم يُختر مورد. تخص هذه السجلات قائمة المواد الحالية. راجع الفواتير المنفردة في النتائج الفعلية.")
    title = calc.LABELS[key] if key in calc.LABELS else ev.key_label(key)
    amount = book["metrics"].get(key)
    if amount is None:
        return (title[0] + " is still unconfirmed.", title[1] + " لم يتأكد بعد.")
    if key in ev.FACTS and ev.FACTS[key].field == "boolean":
        en = f"{title[0]} · {'Yes' if amount else 'No'} on the recorded evidence."
        ar = f"{title[1]} · {'نعم' if amount else 'لا'} وفق السجل."
        if key == "certificate_issued":
            en += " The exporter checked the record. Confirm authenticity with the issuer."
            ar += " راجع المصدّر السجل. تحقّق من الأصالة مع الجهة المصدرة."
    elif key in ev.FACTS and ev.FACTS[key].field == "days":
        en, ar = f"{title[0]} · {days_en(amount)}.", f"{title[1]} · {days_ar(amount)}."
    elif key in _FORECAST:
        change = "below" if amount < 0 else "above" if amount > 0 else "equal to"
        change_ar = "أقل من" if amount < 0 else "أعلى من" if amount > 0 else "مطابق لـ"
        en = f"{title[0]} · AED {abs(amount):,.2f} {change} the estimate."
        ar = f"{title[1]} · {change_ar} التقدير بمقدار {abs(amount):,.2f} درهم."
        if not amount:
            en, ar = title[0] + " · Matches the estimate.", title[1] + " · مطابق للتقدير."
    elif key == "ordinary_aed":
        en = f"Documented comparable duty without preference · AED {amount:,.2f}. Use only as a comparison for this entry."
        ar = f"الرسم المقارن الموثّق دون تفضيل · {amount:,.2f} درهم. للمقارنة فقط ولا يضاف إلى المدفوع."
    else:
        en, ar = f"{title[0]} AED {amount:,.2f}.", f"{title[1]} {amount:,.2f} درهم."
        if amount < 0 and key in ("importer_delta_aed", "exporter_delta_aed", "net_combined_aed"):
            labels = {
                "importer_delta_aed": ("Importer cost rose by", "ارتفعت تكلفة المستورد بمقدار"),
                "exporter_delta_aed": ("Exporter margin fell by", "انخفض هامش المصدّر بمقدار"),
                "net_combined_aed": ("Combined loss vs alternative", "الخسارة المشتركة مقارنة بالبديل"),
            }
            name = labels[key]
            en, ar = f"{name[0]} AED {abs(amount):,.2f}.", f"{name[1]} {abs(amount):,.2f} درهم."
    return en, ar


def answer(book, selected, *, simulation, forecast=None):
    prefix = ("Exercise · ", "محاكاة · ") if simulation else ("", "")
    en, ar = prefix
    if not book:
        en += "I can’t substantiate this result yet. Attach the records with a caption such as “Outcome assessment” or “Outcome payment”."
        ar += "لم يتأكد هذا الناتج بعد. أرفق المستندات مع وصف مثل «النتيجة التقييم الجمركي» أو «النتيجة إيصال الرسم»."
        return en, ar
    if book["issues"] or book["pending"]:
        issue = (
            book["issues"][0]["text"]
            if book["issues"]
            else ("Check the pending uploads.", "راجع المرفقات المعلقة.")
        )
        en += book["label"][0] + ". " + issue[0] + " Savings are on hold."
        ar += book["label"][1] + ". " + issue[1] + " احتساب الوفر معلّق."
        return en, ar
    en += book["label"][0] + ". "
    ar += book["label"][1] + ". "
    if book.get("materials_scope"):
        selected = ["uae_materials_aed" if k == "uae_spend_aed" else k for k in selected]
        if any(k in {"additional_sourcing_aed", "additional_uae_procurement_aed"} for k in selected):
            en += "Across the entire current bill. "
            ar += "لقائمة المواد الحالية كاملة. "
    if not selected:
        selected = [
            key
            for key in ("documented_duty_reduction_aed", "net_combined_aed")
            if book["metrics"].get(key) is not None
        ]
        if not selected:
            en += "I can’t substantiate savings yet."
            ar += "لا أستطيع إثبات الوفر حتى الآن."
    references = []
    qualifiers = set()
    for key in selected:
        a, b = _measure(book, key)
        en += a + " "
        ar += b + " "
        if key in _FORECAST and book["metrics"].get(key) is not None and forecast:
            from cepa.import_duty import basis_text
            projection = (forecast.get(_FORECAST[key][0]) or {})
            code = projection.get("comparison_basis", "review")
            if code not in qualifiers:
                qualifiers.add(code)
                basis_en, basis_ar = basis_text(code)
                en += f"Estimate basis · {basis_en}. "
                ar += f"أساس التقدير · {basis_ar}. "
        for link in sources(book, key):
            anchor = link["id"][-6:], link["page"], link["line"]
            if anchor not in references:
                references.append(anchor)
    if references:
        en += "Source " + ", ".join(f"{ref} p{page} line {line}" for ref, page, line in references[:3]) + "."
        ar += "المصدر " + "، ".join(f"{ref} ص{page} سطر {line}" for ref, page, line in references[:3]) + "."
        if len(references) > 3:
            en += f" All {len(references)} lines in Actual results."
            ar += f" الأسطر الـ{len(references)} في النتائج الفعلية."
    if book.get("digest"):
        en += f" Evidence v{book['version']} · {book['digest'][:10]}."
        ar += f" الأدلة v{book['version']} · {book['digest'][:10]}."
    if book.get("missing"):
        important = (f for k in selected for f in _inputs(book, k) if f in book["missing"])
        missing = next(important, book["missing"][0])
        en += " Next evidence · " + ev.key_label(missing)[0] + "."
        ar += " الإثبات التالي · " + ev.key_label(missing)[1] + "."
    return en, ar
