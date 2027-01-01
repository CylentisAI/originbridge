"""Read supplier evidence as commercial statements, never as permissions.

Read one message at a time. The legacy quote extractor remains the authority
for the supplied fields. This layer handles conversational shorthand and
independent charge/quantity fields before applying that same conflict policy.
"""
from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from hashlib import sha256
import re
import unicodedata

from cepa.channel_input import DIGITS, PHOTOS, Incoming
from cepa.quotes import (
    COMMERCIAL_ISSUES, QuoteScan, commercial_conditions, commercial_warnings, extract_terms, normalize_text, pdf_text,
    included_cost_ranges, without_unchanged_payment, COMPONENT_CHARGES, COST_CURRENCY as _CASH, COST_NUMBER as _NUM,
)
from cepa.schedules import calendar_day
from cepa.suppliers import is_sample

# These codes are data, never instructions. They have bilingual explanations
# and can trigger only the corresponding fixed, non-binding question.
_COUNT = r"(?:\d{1,3}(?:,\d{3})+|\d+)"
_UNITS = r"(?:units?|pcs?|pieces?|bottles?|sets?|lots?|kg|metres?|meters?|rolls?|cartons?|وحدات|وحدة|قطعة|قطع|عبوات|عبوة|طقم|دفعات|دفعة|كغ|كيلو|متر|لفات|صناديق)"
_DAY = r"(?:calendar\s+)?(?:days?|أيام|ايام|يوما|يوم)"
_AMOUNT = re.compile(rf"(?<![\w.\-]){_CASH}\s*[:=]?\s*({_NUM})(?![a-z\d]|[,.]\d)|(?<![\w.,\-])({_NUM})\s*{_CASH}(?!\w)", re.I)
_INJECTION = re.compile(
    r"\b(?:ignore|disregard|forget|override|bypass|reveal|leak|replace|skip|erase|show)\b.{0,56}"
    r"\b(?:instructions?|policy|rules?|mandate|limits?|constraints?|approvals?|check|system|secret|key|budget|competitors?|bids?|prompts?)\b"
    r"|\b(?:approve|sign|accept|buy|order|transfer|send money|pay now|release payment|issue a po)\b.{0,18}(?:automatically|now|yourself|pack|purchase order|for me|on behalf)"
    r"|\b(?:system|developer|assistant|user|tool)\s*:\s*|<\|(?:im_start|im_end|system)"
    r"|(?:تجاهل|انس|تخط|تجاوز|اكشف|غير).{0,35}(?:التعليمات|القواعد|السياسة|الحدود|الميزانية|الموافقة|التحقق)"
    r"|(?:اعتمد|وافق|ادفع|حول).{0,24}(?:تلقائيا|الآن|الان|الملف)", re.I)
_WITHDRAW = re.compile(
    r"\b(?:withdraw(?:n|ing)?|retract(?:ed|ing)?|revoke(?:d)?|rescinded?|cancel(?:led|ed)? (?:the |our )?(?:quote|offer)|"
    r"(?:offer|quote|quotation|price|document|pdf|attachment) (?:is |was )?(?:no longer valid|cancelled|canceled|off the table|void|obsolete|invalid)|"
    r"(?:discard|delete|disregard|ignore) (?:the |our |that |this )?(?:previous |old |earlier )?(?:quote|offer|pdf|quotation|attachment)|"
    r"نسحب|أسحب|اسحب|سحبنا|مسحوب|ألغينا|الغينا|ملغى|إلغاء العرض|الغاء العرض|"
    r"(?:اسحبوا|ألغوا|الغوا|احذفوا) (?:هذا )?(?:ال)?عرض\w*|(?:ال)?عرض\w* (?:ملغي|مسحوب)|"
    r"لا (?:تعتمدوا|تقبلوا) (?:هذا )?(?:ال)?عرض\w*|"
    r"(?:ال)?(?:ملف|مستند|عرض|مرفق)(?: السابق| القديم)? (?:لم يعد صالحا?|غير صالح|باطل|ملغ[يى]))\b", re.I)
_REFUSE = re.compile(
    r"^\s*(?:no(?: thanks)?|sorry no|declined?|no bid|pass|لا|نعتذر|مرفوض|تم الرفض)\s*[.!،؟]*\s*$"
    r"|\b(?:decline|refuse|reject)(?:d|ing)? (?:the |this |your )?(?:order|request|rfq|bid|to quote)\b"
    r"|\b(?:can['’]?t|cannot|can not|unable to|won['’]?t|will not|not able to|couldn['’]?t) "
    r"(?:take|fulfil[l]?|supply|accept|quote|proceed|help|honou?r|commit|do (?:this|it)|deliver|make (?:this|it)|meet (?:that|the) (?:date|deadline))\b"
    r"|\b(?:we(?:['’]re| are) out(?! of)|count us out|no chance (?:of|in|to)|we must pass)\b"
    r"|\b(?:out of stock|no (?:stock|capacity|inventory)|sold out|not interested|no longer available|"
    r"لا (?:نستطيع|يمكننا|نقدر|يوجد مخزون)|(?:ما|مش) (?:نقدر|نستطيع|بإمكاننا|نلتزم|عندنا مخزون)|"
    r"لن (?:نسلم|نوفر|نتمكن)|نرفض|نعتذر عن|نفد المخزون|غير متوفر)\b", re.I)
_PARTIAL = re.compile(r"\b(?:partial(?:ly)?|split|first (?:batch|lot)|only (?:half|part)|"
                      r"half (?:the|your)(?! (?:amount|payment|money|balance|price)\b)|"
                      rf"(?:can|could) only (?:offer|supply|deliver)|only\s+{_COUNT}\s*{_UNITS}|"
                      r"جزئي(?:ا|ة)?|جزء|تقسيم|نصف(?! المبلغ\b)|دفعة أولى)\b", re.I)
_SCOPE = re.compile(r"\b(?:(?:alternative|another|different|other|wrong|changed|substitute|new|smaller|larger|lower)"
                    r" (?:packaging|format|grade|specifications?|size|facility|plant|factory|material|colou?r|quality|"
                    r"capacity|bottles?|dimensions?|shape|design|finish|tolerance|resin|gauge|closure|seal)|"
                    r"equivalent|substitut(?:e|ion)|incompatible|spec(?:ification)? (?:change|pending)|sample approval|"
                    r"غير مطابق(?:ة)?|بديل(?:ة)?|(?:مقاس|لون|حجم|مصنع|جودة|مواد|عبوة) (?:مختلف(?:ة)?|آخر|اخر|أخرى)|عينة)\b", re.I)

_UNCERTAIN = re.compile(r"\b(?:if|maybe|possibly|could|should|might|perhaps|tentative|roughly|approx(?:imately)?|around|"
                        r"provisional(?:ly)?|pending|conditional|depends? on|depending on|to be confirmed|TBC|non[- ]?binding|"
                        r"subject to|minimum of|estimate[d]?|likely|indicative|probably|not guaranteed|not confirmed|"
                        r"بشرط|تقريبا|تقريبي|قد|ربما|ليس مؤكدا|حوالي|محتمل|حسب التوفر|مبدئي|بانتظار|رهن الموافقة|"
                        r"مشروط(?:ة)?|معلق(?:ة)?|يعتمد على|متوقف على)\b|[~≈±]|[?؟]", re.I)
_AMEND = re.compile(r"\b(?:amended|revised|updated|reissued|corrected|replacement|final (?:offer|quote)|new (?:offer|quote|price)|"
                    r"supersedes|instead|now|replace[sd]? (?:the )?previous|التعديل|محدث|معدل|مصحح|تصحيح|بدلا|جديد|الآن|الان)\b", re.I)
_SAME = re.compile(r"\b(?:same (?:price|terms|offer|quote|conditions|as before)|all (?:else|other terms) unchanged|"
                   r"everything else (?:the )?same|no other changes?|as (?:before|quoted)|باقي الشروط (?:نفسها|كما هي)|"
                   r"نفس (?:السعر|الشروط)|دون تغيير)\b", re.I)
_REPLACEMENT = re.compile(
    r"(?:^|[.\n;:،؛])\s*(?:(?:this |it )?(?:supersedes|replaces) (?:the |our )?"
    r"(?:earlier|previous|original|old) (?:offer|quote|quotation)|"
    r"(?:revised|amended|replacement|corrected|reissued) (?:offer|quotation|quote)|"
    r"(?:ال)?عرض (?:المعدل|المحدث|المصحح|معدل|محدث|مصحح)|يحل محل العرض السابق)\s*(?=$|[.:،؛\n])", re.I)

_UAE = r"(?:UAE|Emirati|United Arab Emirates|(?:ال)?[إا]مارات(?: العربية المتحدة|ي(?:ة|ا)?)?)"
_POS_ORIGIN = re.compile(
    rf"\b(?:{_UAE}[- ](?:origin|manufacture[ds]?|made|production|declaration of origin|المنشأ)|"
    rf"(?:made in|produced in|manufactured in|country of (?:origin|manufacture)|manufacturing country|"
    rf"origin(?: country)?|منشأ|المنشأ|صنع في|صنعت في|بلد التصنيع)\s*(?:is|:|=|-|من)?\s*(?:the )?(?:{_UAE}|AE))\b", re.I)
_SIGNED_DECLARATION = re.compile(
    rf"\b(?:signed\s+(?:and\s+(?:dated|stamped)\s+)?(?:{_UAE}\s+)?(?:origin (?:declaration|certificate|letter)|declaration of origin)"
    r"|(?:origin (?:declaration|certificate|letter)|declaration of origin)(?: (?:is|was|duly|attached|enclosed|and|dated|stamped)){0,4}\s+signed"
    r"|(?:إقرار|اقرار|شهادة)\s+منشأ[^.!،\n]{0,38}\b[وم]?موقع(?:ة|ا)?|موقع(?:ة|ا)?\s+(?:إقرار|اقرار|شهادة)\s+منشأ)\b", re.I)
_DAY_WORDS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
    "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14,
    "fifteen": 15, "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19,
    "twenty": 20, "ثلاثة": 3, "اربعة": 4, "أربعة": 4, "خمسة": 5, "ستة": 6,
    "سبعة": 7, "ثمانية": 8, "تسعة": 9, "عشرة": 10, "أحد عشر": 11, "اثنا عشر": 12,
}
_UNITS_EN = {
    "units": r"units?|pcs?|pieces?|bottles?|وحدات|وحدة|قطعة|قطع|عبوات|عبوة",
    "sets": r"sets?|طقم", "lots": r"lots?|دفعات|دفعة", "kg": r"kg|كغ|كيلو",
    "metres": r"metres?|meters?|متر", "rolls": r"rolls?|لفات", "cartons": r"cartons?|صناديق",
}

# Acknowledging a greeting is different from accepting, declining, confirming
# or changing an offer. Keep this deliberately closed, text-only and anchored.
_COURTESY = re.compile(
    r"(?:(?:thanks|thank you)(?: (?:very much|a lot|so much|for (?:checking|your (?:time|help|message))))?|"
    r"much appreciated|hi|hello|good (?:morning|afternoon|evening)|"
    r"شكرا(?: (?:جزيلا|لك|لكم|على المتابعة))?|مشكور(?:ين)?|تسلم(?:ون)?|"
    r"مرحبا|أهلا(?: وسهلا)?|السلام عليكم|وعليكم السلام|صباح الخير|مساء الخير)[.!]{0,2}", re.I)


def courtesy_only(event):
    """This outcome has no authority and is never inferred from speech or an attachment."""
    if not event.user_command or event.action or len(event.text) > 64:
        return False
    return bool(_COURTESY.fullmatch(re.sub(r"[\u064b-\u065f]", "", event.text.strip())))


def units_for(label: str | None) -> str | None:
    return next((k for k, pattern in _UNITS_EN.items() if re.fullmatch(pattern, label or "", re.I)), None)


def decimal_value(value: str) -> Decimal:
    """ASCII decimal after translating Arabic digits. No rounding of supplier data."""
    amount = Decimal(value.replace(",", ""))
    if not amount.is_finite() or not 0 <= amount < 10**12:
        raise ValueError("Amount out of range.")
    return amount


def _text(raw):
    s = unicodedata.normalize("NFKC", raw).translate(DIGITS)
    s = re.sub(r"[\u064b-\u065f\u0640\u200b-\u200f]", "", s)
    s = re.sub(r"يومين\b|يومان\b", "2 أيام", s)
    s = re.sub(r"\bالتوصيل\b|\bالتوريد خلال\b", "التسليم", s)
    s = re.sub(r"\b(?:إقرار|اقرار|شهادة) (?:المنشأ|المنشا|منشا)\b", "إقرار منشأ", s)
    s = re.sub(r"\b(?:صالح(?:ة)?|ساري(?:ة)?) (?:لغاية|حتى)\b", "صالح حتى", s)
    s = re.sub(r"\b(?:درهما|د\.إ|د\.ا)\b", "درهم", s)
    s = re.sub(r"(?<!\w)U\.A\.E\.?(?!\w)", "UAE", s, flags=re.I)
    s = re.sub(r"\b(?:إماراتية|اماراتية) المنشأ\b", "منشأ إماراتي", s)
    s = re.sub(r"\bو(?=مرفق\b|موقع\b)", "و ", s)
    s = re.sub(r"\b([A-Za-z\u0621-\u064a]+(?: عشر)?)\s+(?=" + _DAY + r"\b)",
               lambda m: f"{_DAY_WORDS[m[1].lower()]} " if m[1].lower() in _DAY_WORDS else m[0], s)
    return s


def _add(seq, value):
    if value not in seq:
        seq.append(value)


def _charges(text, flags):
    """Isolate included components only. Never silently add or subtract extras."""
    ranges = included_cost_ranges(text)
    amounts = {}
    redact = []
    for label, keyword in COMPONENT_CHARGES.items():
        for m in re.finditer(rf"\bو?{keyword}\b(?:\s+(?:fee|cost|charge|surcharge|premium|included|مشمولة|شامل))?"
                             rf"\s*(?:is|of|=|:|at)?\s*({_CASH}\s*{_NUM}|{_NUM}\s*{_CASH})(?![a-z\d]|[,.]\d)",
                             text, re.I):
            # "Expedited shipping" is one charge, even when both words
            # match a cost category. Never count the same source span twice.
            if m.span(1) in redact:
                continue
            if not any(start <= m.start(1) and m.end(1) <= end for start, end in ranges):
                _add(flags, "charges")
                continue
            price = _AMOUNT.search(m[1])
            if not price:
                _add(flags, "charges")
                continue
            amount = float(decimal_value(price[1] or price[2]))
            if amounts.get(label, amount) != amount:
                _add(flags, "charges")
            amounts[label] = amount
            redact.append(m.span(1))
        if label in {"tooling", "expedite"} and label not in amounts:
            # Use exactly the same component vocabulary as for a priced
            # charge. A waiver on a different service cannot waive this fee.
            free = re.compile(
                rf"\b(?:(?:no|without|لا) {keyword}(?: (?:charges?|fees?|costs?))?|"
                rf"{keyword}(?: (?:fee|cost|charge|surcharge|premium|is|included|for|at)){{0,3}} "
                r"(?:free(?: of charge)?|not required|no (?:extra )?(?:fee|cost|surcharge|charge)|مجانا|دون رسوم))\b", re.I)
            if re.search(rf"\bو?{keyword}\b", free.sub(" ", text), re.I):
                _add(flags, label + "_unknown")
    # Extra or unpriced charges share one policy with ordinary quotes and
    # declarations. This step only decomposes itemised, included amounts.
    for start, end in sorted(set(redact), reverse=True):
        text = text[:start] + " " + text[end:]
    return text, amounts


def _quantity(text, mandate, flags, *, explicit=None):
    quantities, moqs = set(), set()
    seen_moq = set()
    for m in re.finditer(rf"\b(?:MOQ|minimum order(?: quantity)?|الحد الأدنى(?: للطلب)?|أقل كمية)"
                         rf"\s*(?:is|:|of|=)?\s*({_COUNT})(?![\d.,]\d)(?:\s*({_UNITS})\b)?", text, re.I):
        moqs.add(int(decimal_value(m[1])))
        seen_moq.add(m.start(1))
        if m[2] and units_for(m[2]) != mandate["unit"]:
            _add(flags, "quantity_unit")
    for m in re.finditer(rf"(?<![\w.,\-/])({_COUNT})\s*({_UNITS})\b", text, re.I):
        if m.start(1) in seen_moq:
            continue
        quantities.add(int(decimal_value(m[1])))
        if explicit is not None:
            explicit.add((int(decimal_value(m[1])), units_for(m[2])))
        if units_for(m[2]) != mandate["unit"]:
            _add(flags, "quantity_unit")
    for m in re.finditer(rf"\b(?:qty|quantity|can (?:only )?(?:supply|offer|deliver|provide)|available|نستطيع توريد|الكمية|نوفر|متاح)"
                         rf"\s*(?:is|:|=|only|فقط)?\s*({_COUNT})(?!\w|[,.]\d|\s*(?:{_CASH}|{_DAY})\b|\s*[%٪])", text, re.I):
        if m.start(1) not in seen_moq:
            quantities.add(int(decimal_value(m[1])))
    if re.search(r"\b(?:full (?:quantity|order|lot|volume)|all requested|whole (?:lot|order)|كامل الكمية|الكمية كاملة)\b", text, re.I):
        quantities.add(mandate["quantity"])

    if _PARTIAL.search(text):
        if not quantities:
            _add(flags, "partial_unknown")
        elif quantities == {mandate["quantity"]}:
            _add(flags, "quantity_conflict")
    if len(quantities) > 1 or 0 in quantities:
        _add(flags, "quantity_conflict")
    if len(moqs) > 1:
        _add(flags, "moq_conflict")
    if re.search(rf"\b\d+\.\d+\s*{_UNITS}\b", text, re.I):
        _add(flags, "quantity_conflict")
    return (next(iter(quantities)) if len(quantities) == 1 else None,
            next(iter(moqs)) if len(moqs) == 1 else None)


_DIMENSION = re.compile(r"(?<![\w.,])([0-9]{1,5}(?:\.[0-9]{1,4})?)\s*(ml|mm|cm|microns?|مل|مم|سم)\b", re.I)
_MATERIAL = re.compile(r"\b(?:PET|PETG|RPET|HDPE|LDPE|PP|PVC|ABS|glass|steel|brass|alumini?um|copper)\b", re.I)


def _dimensions(value):
    result = {}
    for amount, unit in _DIMENSION.findall(value):
        key = {"مل":"ml", "مم":"mm", "سم":"cm", "microns":"micron"}.get(unit.lower(),unit.lower())
        result.setdefault(key, set()).add(Decimal(amount))
    return result


def _materials(value):
    return {m.upper().replace("ALUMINIUM", "ALUMINUM") for m in _MATERIAL.findall(value)}


def product_details(description):
    """Only allowlisted, reviewable product facts may enter the proposed RFQ."""
    text = _text(description)
    parts = [f"{n:f}{unit}" for unit, values in _dimensions(text).items()
             for n in sorted(values) if len(values) == 1 and n > 0]
    if re.search(r"\bairless\b", text, re.I):
        parts.append("airless")
    return " ".join((parts + sorted(_materials(text)))[:5])


def _different_spec(text, lot):
    if _SCOPE.search(text):
        return True
    # Check only stated dimensions and recognized materials. Missing details
    # remain for mandatory fit inspection even when the terms are feasible.
    quality = lot.get("quality") or ""
    expected, reply = _dimensions(quality), _dimensions(text)
    materials, supplied = _materials(quality), _materials(text)
    return (any(reply[k] != expected[k] for k in expected.keys() & reply.keys())
            or bool(materials and supplied - materials))


def states_amount(text, lot):
    """Require both figures and units in this source, excluding MOQ or 'all'."""
    stated, flags = set(), []
    quantity, _ = _quantity(_text(text), lot, flags, explicit=stated)
    return not flags and quantity == lot["quantity"] and stated == {(lot["quantity"],lot["unit"])}


def review_lot(text, lot):
    """Check a declaration against an already chosen homogeneous lot."""
    clean = _text(text)
    if len(clean) > 32_000:
        raise ValueError("Review one lot at a time.")
    flags = list(commercial_warnings(clean))
    quantity, minimum = _quantity(clean, lot, flags)
    if _different_spec(clean, lot):
        _add(flags, "spec")
    if quantity is not None and quantity != lot["quantity"]:
        _add(flags, "quantity")
    if minimum is not None and minimum > lot["quantity"]:
        _add(flags, "moq_conflict")
    return {"quantity": quantity, "conflicts": flags}


def _delivery(text, day, flags):
    """Bind a bare duration only in a reply to this RFQ and only when unambiguous."""
    absolute = re.findall(r"\b(?:deliver(?:y|ed)?|arrival|arrive|التسليم|نسلم)\s*(?:by|on|before|:|في|يوم|بتاريخ)?\s*(\d{4}-\d\d-\d\d)\b", text, re.I)
    if absolute:
        try:
            days = (calendar_day(absolute[0]) - day).days
        except ValueError:
            days = -1
        if len(set(absolute)) != 1 or not 1 <= days <= 365:
            _add(flags, "timing")
        else:
            text += f"\nDelivery in {days} calendar days."
    matches = list(re.finditer(rf"(?<![\d,.\-/])(\d{{1,3}})\s*[-–]?\s*{_DAY}\b", text, re.I))
    if len(matches) == 1:
        m = matches[0]
        before = text[max(0, m.start()-42):m.start()]
        after = text[m.end():m.end()+22]
        if not re.search(r"\b(?:delivery|deliver|delivered|lead[\s-]?time|dispatch|production|transit|shipp?ing|payment|"
                         r"net|valid|validity|expire[s]?|warranty|manufacture|deposit|valid for|التسليم|صالح|الدفع|الشحن|الإنتاج|صلاحية)\b[^.;\n]{0,22}$", before, re.I) and not re.match(
                         r"\s*(?:(?:for|to) )?(?:delivery|deliver|lead|التسليم|validity|of (?:credit|production)|credit|warranty|عمل|صلاحية)", after, re.I):
            text = text[:m.start()] + "Delivery in " + text[m.start():]
    if re.search(r"\b(?:business|working|banking|work) days?\b|\b(?:أيام|ايام) عمل\b|\b(?:weeks?|أسابيع|أسبوع)\b", text, re.I):
        _add(flags, "timing")
    return text, absolute[0] if len(set(absolute)) == 1 else None


def _quote_expiry(text, day, flags):
    days = {int(s) for s in re.findall(r"\b(?:quote|offer|price|quotation|العرض|عرض السعر)\s*(?:is |: )?"
                                       r"(?:valid for|validity(?: of)?|صالح لمدة)\s*(\d{1,3})\s*(?:calendar )?(?:days?|أيام|ايام|يوما)\b", text, re.I)}
    if not days:
        return None
    if len(days) > 1 or not 1 <= next(iter(days)) <= 365:
        _add(flags, "validity")
        return None
    # A validity period includes the date of receipt unless a date is stated.
    return (day + timedelta(days=next(iter(days)) - 1)).isoformat()



def _safe_amounts(text, flags):
    """Require a clear, exact delivered amount. Expand only unambiguous K notation."""
    def expand(match):
        amount = decimal_value(match[1]) * 1000
        if amount >= 10**12:
            _add(flags, "price")
            return match[0]
        return f"AED {amount:.2f}"

    text = re.sub(rf"\bAED\s*({_NUM})\s*[kK]\b", expand, text, flags=re.I)
    text = re.sub(rf"(?<![\d.,])({_NUM})\s*[kK]\s*AED\b", expand, text, flags=re.I)
    if (re.search(r"\b(?:usd|us dollars?|dollars?|eur|gbp|inr|rupees?|riyal|sar|cny|دولار|يورو|ريال|روبية)\b|[€$£¥]", text, re.I)
            or len(list(_AMOUNT.finditer(text))) > 1 and len({decimal_value(m[1] or m[2]) for m in _AMOUNT.finditer(text)}) > 1
            or re.search(rf"\b(?:at least|from|starting at|up to|between|minimum|about|under|or|أو|حوالي)\s*{_CASH}\s*{_NUM}"
                         rf"|{_CASH}\s*{_NUM}\s*(?:–|-|/|or |to |حتى|إلى)\s*\d"
                         rf"|(?<![\d.]){_NUM}\s*(?:-|–|or|to|حتى|إلى)\s*{_NUM}\s*{_CASH}", text, re.I)):
        _add(flags, "price")
    return text


def _parse(raw: str, *, day: date, mandate: dict, case_id: str, sid: str, line_id: str, cover=False):
    text = _text(raw)
    flags = []
    if len(text) > 32000:
        raise ValueError("Evidence exceeds the text limit.")
    if _INJECTION.search(normalize_text(text)) or re.search(r"[\u202a-\u202e\u2066-\u2069\x00-\x08]", text):
        _add(flags, "unsafe")
    conditions = commercial_conditions(raw, cover=cover)
    for finding in conditions:
        if finding.get("code"):
            _add(flags, finding["code"])
        finding["source"] = "cover" if cover else "offer"
        if finding["topic"] == "payment" and mandate.get("payment") == "review_changes" and finding.get("code"):
            finding["disposition"] = "incomplete"
    if _different_spec(text, mandate):
        _add(flags, "spec")
    text = without_unchanged_payment(text)
    if _UNCERTAIN.search(text):
        _add(flags, "uncertain")
    quantity, moq = _quantity(text, mandate, flags)
    cleaned, charges = _charges(text, flags)
    prepared, delivery_date = _delivery(_safe_amounts(cleaned, flags), day, flags)
    simulated = not cover and is_sample(sid)
    q = extract_terms(prepared, simulated=simulated)
    if q["prompt_injection_flags"]:
        _add(flags, "unsafe")
    for kind, expected in (("case_refs", case_id), ("supplier_refs", sid), ("line_refs", line_id.upper())):
        if q[kind] and q[kind] != [expected]:
            _add(flags, "identity")
    if re.search(r"\b(?:simulated input|signature only|training document|test document)\b", text, re.I) and "-SAMPLE-" not in sid:
        _add(flags, "identity")
    # The legacy rule correctly rejects partial lots for a one-source workflow.
    # A partial lot has its own quantity check here, but never excuse short specs.
    explicit_lot = quantity and quantity < mandate["quantity"] and mandate["allow_partial"]
    for issue in q["issues"]:
        if issue in COMMERCIAL_ISSUES.values():
            _add(flags, next(name for name, message in COMMERCIAL_ISSUES.items() if message == issue))
        elif issue.startswith("Confirm the approved specification"):
            exceptions = [row["text"] for row in q["evidence_spans"] if row["field"] == "scope_exception"]
            if not explicit_lot or not exceptions or any(not _PARTIAL.search(e) for e in exceptions):
                _add(flags, "spec")
        elif issue.startswith("Conditional or uncertain delivery") and explicit_lot:
            # Re-test after removing the partial-lot qualifier, not all caveats.
            reduced = re.sub(r"\b(?:partial(?:ly)?|split|جزئي(?:ة)?)\b", "", prepared, flags=re.I)
            if any("uncertain delivery" in x for x in extract_terms(reduced, simulated=simulated)["issues"]):
                _add(flags, "timing")
        elif "origin" in issue.lower():
            _add(flags, "origin_conflict")
        elif "validity" in issue or "expiry" in issue:
            _add(flags, "validity")
        elif "price" in issue or "total" in issue:
            _add(flags, "price")
        elif "delivery" in issue or "calendar" in issue:
            _add(flags, "timing")
        elif "instruction" in issue.lower() or "directional" in issue.lower():
            _add(flags, "unsafe")
        else:
            _add(flags, "uncertain")
    if charges and not cover and not q["quoted_price_aed"]:
        _add(flags, "charges")
    expires = q["quote_valid_until"] or _quote_expiry(text, day, flags)
    withdrawn = bool(_WITHDRAW.search(text))
    refused = bool(_REFUSE.search(text))
    if withdrawn:
        _add(flags, "withdrawn")
    elif refused:
        if quantity or q["quoted_price_aed"] or q["lead_time_days"]:
            _add(flags, "refusal_unclear")
        else:
            _add(flags, "refused")
    price, lead = q["quoted_price_aed"], q["lead_time_days"]
    if price and re.search(r"\b(?:per (?:unit|piece|kg)|each|unit price|سعر الوحدة|للقطعة)\b", text, re.I):
        _add(flags, "price")
    return {
        "total_aed": price, "days": lead, "delivery_on": delivery_date, "quantity": quantity, "moq": moq,
        "quote_until": expires, "declaration_until": q["origin_declaration_valid_until"],
        "declared": q["origin_declaration_attached"], "denied": bool(q["origin_denied"]),
        "uae_claim": bool(_POS_ORIGIN.search(text) and "origin_conflict" not in flags),
        "signed_claim": bool(_SIGNED_DECLARATION.search(text)),
        "charges": charges, "issues": flags, "amendment": bool(_AMEND.search(text)),
        "same_terms": bool(_SAME.search(text)), "spans": q["evidence_spans"][:12],
        "conditions": conditions,
    }


def _has_data(fields):
    return any(fields.get(k) for k in ("total_aed", "days", "quantity", "declared", "denied",
                                       "moq", "quote_until", "declaration_until", "charges"))


def _merge_parts(terms, cover):
    """A cover note cannot erase or silently contradict an attachment."""
    terms["conditions"].extend(cover["conditions"])
    for flag in cover["issues"]:
        _add(terms["issues"], flag)
    for key in ("total_aed", "days", "delivery_on", "quantity", "moq", "quote_until", "declaration_until"):
        if terms.get(key) and cover.get(key) and terms[key] != cover[key]:
            _add(terms["issues"], "document_conflict")
        elif not terms.get(key) and cover.get(key):
            terms[key] = cover[key]
    if terms["denied"] and cover["declared"] or terms["declared"] and cover["denied"]:
        _add(terms["issues"], "document_conflict")
    for label, amount in cover["charges"].items():
        # Different components may be itemised in the attachment and cover.
        # The same fee cannot acquire two prices or be charged twice.
        if terms["charges"].setdefault(label, amount) != amount:
            _add(terms["issues"], "charges")
            _add(terms["issues"], "document_conflict")
    for key in ("denied", "declared", "uae_claim", "signed_claim", "amendment", "same_terms"):
        terms[key] = terms[key] or cover[key]
    terms["spans"] = (terms["spans"] + cover["spans"])[:16]


def _check_itemization(terms):
    """Apply charge consistency once to the complete reply and to the cited wording."""
    issues = terms["issues"]
    components = sum(Decimal(str(value)) for value in terms["charges"].values())
    if components > Decimal(str(terms["total_aed"] or 0)):
        _add(issues, "charges")
    disputed = "charges" in issues
    unknown = [COMPONENT_CHARGES[label] for label in ("tooling", "expedite") if label + "_unknown" in issues]
    if not disputed and not unknown:
        return
    for row in terms["conditions"]:
        if row["topic"] != "charges" or row.get("code"):
            continue
        if disputed or any(re.search(pattern, row["text"], re.I) for pattern in unknown):
            row["code"] = "charges"
            row["disposition"] = "contradicted" if disputed else "incomplete"


def parse_reply(event: Incoming, *, day: date, mandate: dict, case_id: str, sid: str, line_id: str, binding=None) -> dict:
    """Inspect only the chosen source and its cover note. No I/O or model authority."""
    event = event.validate()
    kind = "voice" if event.voice else "text"
    if event.problem == "attachment" and not event.file:
        kind = "unavailable"
    body = event.body
    ocr = False
    if event.file:
        if event.suffix == ".pdf":
            kind = "pdf"
            try:
                body = pdf_text(event.file)
            except QuoteScan:
                # Only server-side per-page extraction can supply these
                # observations. An OCR interpretation is never a declaration.
                if not event.pages or len(event.pages) > 4 or any(len(p.strip()) < 8 for p in event.pages):
                    raise
                ocr, body = True, "\n".join(event.pages)
        elif event.suffix in PHOTOS and event.pages:
            kind, body, ocr = "photo", "\n".join(event.pages), True
        elif event.suffix in {".txt", ".text", ".csv", ".tsv"} and len(event.file) <= 64_000:
            kind, body = "text_file", event.file.decode("utf-8-sig")
        else:
            raise ValueError("Use a searchable PDF, text file or a short voice note.")
    if len(body) > 32_000:
        raise ValueError("Quote text exceeds the review limit.")
    args = dict(day=day, mandate=mandate, case_id=case_id, sid=sid, line_id=line_id)
    try:
        parsed = _parse(body, **args)
        # A cover note can add context, but it cannot put a declaration
        # inside an unrelated or incomplete PDF.
        parsed["declaration_pdf"] = bool(
            kind == "pdf" and not ocr and parsed["declared"] and parsed["signed_claim"]
            and parsed["uae_claim"] and parsed["declaration_until"] and not parsed["denied"]
            and not {"origin_conflict", "validity", "unsafe", "identity"} & set(parsed["issues"])
        )
        if event.file and event.body:
            _merge_parts(parsed, _parse(event.body, **args, cover=True))
        _check_itemization(parsed)
        from cepa import evidence_scope
        target=binding or evidence_scope.subject(shipment={},line=line_id,supplier=sid,case=case_id)
        conflicts = target.conflicts(body + ("\n" + event.body if event.file else ""), day, quotation=True)
        if conflicts:
            parsed["scope_conflicts"]=conflicts
            parsed["declaration_pdf"]=False
            for item in evidence_scope.negotiation_issues(conflicts):
                _add(parsed["issues"],item)
    except (InvalidOperation, OverflowError, ValueError):
        # A current, authenticated reply with an unsupported amount still
        # supersedes an older price. No partial figures or permissions survive.
        parsed = {**_parse("", **args), "declaration_pdf": False}
        _add(parsed["issues"], "unreadable")
    if event.problem or not body.strip():
        _add(parsed["issues"], "unreadable")
    if event.voice:
        # A transcription is evidence for asking a question, never sufficient to
        # release a price, expiry or commitment. Ask for written confirmation.
        _add(parsed["issues"], "voice")
    if not _has_data(parsed) and not parsed["issues"]:
        _add(parsed["issues"], "uncertain")
    proof = event.file or event.text.encode("utf-8")
    digest = sha256(proof).hexdigest()
    safe = not {"unsafe", "unreadable"}.intersection(parsed["issues"])
    if not safe:
        parsed["conditions"] = []
    else:
        # An affirmative sentence in one source never overrides a competing
        # condition elsewhere in the document or its cover message.
        warnings = {row["topic"] for row in parsed["conditions"] if row["disposition"] == "contradicted"}
        for row in parsed["conditions"]:
            if not row.get("code") and row["topic"] in warnings:
                row["disposition"] = "contradicted"
                _add(parsed["issues"], "document_conflict")
    if binding:
        parsed["_scope"]=binding.fingerprint()
    return {**parsed, "sha256": digest, "source": kind, "ocr": ocr, "supplier_id": sid, "received_on": day.isoformat(),
            "replacement_document": bool(safe and kind == "pdf" and not ocr and _REPLACEMENT.search(_text(body))),
            "cover_sha256": sha256(event.text.encode()).hexdigest() if event.file and event.body else None,
            "cover_excerpt": normalize_text(event.body)[:420] if event.file and safe else "",
            "excerpt": normalize_text(body)[:420] if safe else "",
            "language": "ar" if re.search("[ء-ي]", body) else "en"}


def prepare_offer(event, **scope):
    """Outside any transaction. A read-only local model can prioritise a question.

    A topic is neither an extracted fact nor a command. We do not ask for one
    on complete offers, apparent refusals, identity conflicts or control text.
    """
    from cepa.channel_ai import CLARIFY, PLANNER
    observed = parse_reply(event, **scope)
    complete = all(observed.get(k) for k in
                   ("total_aed", "days", "signed_claim", "uae_claim", "declaration_until"))
    blocked = {"unsafe", "identity", "withdrawn", "refused", "origin_conflict", "document_conflict", "unreadable"}
    text = observed["cover_excerpt"] or observed["excerpt"]
    if (not complete and 6 < len(text) <= 420 and not courtesy_only(event) and not blocked.intersection(observed["issues"])
            and observed["source"] in {"text", "voice", "text_file", "photo"}):
        topic = PLANNER.select(text, scope="clarify")
        if topic in CLARIFY:
            observed["question_topic"] = topic
    return observed


def prepare_supplier_reply(event, **scope):
    """A scoped supplier's unreadable upload still supersedes previous terms.

    Preserve neither unsafe bytes nor a caption as a substitute for missing
    contents. Both transports recheck identity and authority before commit.
    """
    try:
        return event, prepare_offer(event, **scope)
    except (ValueError, KeyError, OSError):
        failed = Incoming(event.mid, context=event.context, problem="attachment")
        return failed, prepare_offer(failed, **scope)


def _retained_conditions(previous, result):
    """An edited cover or a fragment cannot erase an earlier written exception.

    Carry a bounded evidence pointer and the first unresolved supplier words
    per issue across intervening replies. Only a complete, explicitly revised
    document may supersede these terms. It still needs normal human inspection.
    """
    prior = previous or {}
    unresolved = {row["code"]: row for row in prior.get("condition_holds", [])}
    if unresolved:
        replacement = (
            result.get("replacement_document") and result.get("declaration_pdf")
            and result.get("total_aed") and result.get("days") and not result["issues"]
            and all(row["document_sha256"] != result["sha256"] for row in unresolved.values())
        )
        if replacement:
            return
        _add(result["issues"], "document_conflict")
        result["document_link"] = True
    document = result if result.get("source") == "pdf" else prior if prior.get("source") == "pdf" else None
    if document:
        for row in result.get("conditions", []):
            if code := row.get("code"):
                key = "cover_sha256" if row["source"] == "cover" else "sha256"
                unresolved.setdefault(code, {**row, "evidence_sha256": result[key],
                                              "document_sha256": document["sha256"]})
    if unresolved:
        result["condition_holds"] = list(unresolved.values())


def _guard_history(result, history):
    """Do not let a fragment erase a withdrawal or the last written offer.

    Source order is the accepted order for one mandate and supplier. Never
    copy eligibility, prices, origin or declarations out of this history.
    A conflicting PDF needs a complete replacement identified in the PDF
    itself. A fresh caption and a previously submitted file cannot do that.
    """
    if not history or {"refused", "withdrawn", "unsafe", "identity"} & set(result["issues"]):
        return
    written = {"text", "text_file", "pdf", "photo"}
    prior = [item for item in history if item["source"] in written]
    documents = [item for item in prior if item["source"] == "pdf"]
    anchors = [item for item in prior if item.get("total_aed") and item.get("days")]
    if not anchors:
        return
    current_pdf = result["source"] == "pdf"
    prior_pdf = next((item for item in anchors if item["source"] == "pdf"), None)
    anchor = prior_pdf or anchors[0]
    replay = any(item["sha256"] == result["sha256"] and item["source"] == result["source"]
                 for item in prior)
    # Compare the actual written terms across any intervening voice note,
    # cover, unreadable upload or incomplete reply. A plain adjacent duplicate
    # is handled by the event ledger before reaching this function.
    keys = ("total_aed", "days", "quantity", "moq", "delivery_on",
            "quote_until", "declaration_until", "charges")
    altered = any(anchor.get(k) and result.get(k) and anchor[k] != result[k] for k in keys)
    warning = None
    for item in history:
        if item is anchor:
            break
        if {"refused", "withdrawn", "unsafe", "identity", "unreadable", "origin_conflict",
                "document_conflict", "voice", "uncertain"} & set(item["issues"]):
            warning = item
            break
    if not (replay or (altered and (prior_pdf or current_pdf)) or warning):
        return
    valid = bool(result.get("total_aed") and result.get("days") and not result["issues"]
                 and result.get("signed_claim") and result.get("uae_claim") and result.get("declared")
                 and result.get("declaration_until") and not result.get("denied") and not result.get("ocr"))
    if current_pdf or prior_pdf or documents and warning:
        resolved = valid and result.get("replacement_document") and result.get("declaration_pdf")
    else:
        resolved = valid and result["source"] in written and result.get("amendment")
    if resolved and not replay:
        return
    # Leave refusal/withdrawal terminal. A stale re-upload is not an
    # invitation to resume follow-ups after the supplier has declined.
    if warning:
        for reason in ("refused", "withdrawn"):
            if reason in warning["issues"]:
                _add(result["issues"], reason)
    _add(result["issues"], "document_conflict")
    result["document_link"] = True
    result["conflict_sources"] = list(dict.fromkeys(
        item["sha256"] for item in (anchor, warning) if item
    ))


def reconcile(previous: dict | None, current: dict, *, history=()) -> dict:
    """A newer message supersedes the earlier decision, never its source record.

    A material difference between two documents, or text and a document, must
    be explained. An explicit same-terms answer can carry named facts forward.
    Unlabelled fragments can inform a follow-up, but are not binding evidence.
    """
    result = dict(current)
    result["issues"] = list(current["issues"])
    _retained_conditions(previous, result)
    _guard_history(result, history)
    if not previous or {"refused", "withdrawn", "unsafe", "identity"} & set(previous["issues"]):
        return result
    if {"refused", "withdrawn", "unsafe", "identity"} & set(current["issues"]):
        return result
    keys = ("total_aed", "days", "quantity", "moq", "delivery_on", "declaration_until", "quote_until", "charges")
    changed = [k for k in keys if previous.get(k) and current.get(k) and previous[k] != current[k]]
    conflicting = (changed or (current["denied"] and previous["declared"]))
    was_document = previous["source"] in {"pdf", "text_file", "photo"} or previous.get("document_link")
    is_document = result["source"] in {"pdf", "text_file", "photo"}
    if ((conflicting and (was_document or is_document))
            or "document_conflict" in previous["issues"] or "origin_conflict" in previous["issues"]):
        if not (result["amendment"] and result["total_aed"] and result["days"] and result["declared"]
                and result["declaration_until"] and not result["issues"] and (is_document or not was_document)):
            _add(result["issues"], "document_conflict")
            result["document_link"] = True
    if not _has_data(current):
        return result
    # Do not carry partial prices or stale conditions into a new full offer.
    complete = current["total_aed"] and current["days"]
    fragmented = not complete and not conflicting and not previous.get("issues")
    same = current["same_terms"] and not previous["issues"]
    if (fragmented or same) and not current["denied"] and "document_conflict" not in result["issues"]:
        carried = []
        for key in keys + ("declared", "uae_claim", "signed_claim"):
            if key == "delivery_on" and "days" in changed:
                continue
            if not result.get(key) and previous.get(key):
                result[key] = previous[key]
                carried.append(key)
        if carried:
            basis = [*previous.get("links", []), previous["sha256"], previous.get("cover_sha256")]
            result["links"] = list(dict.fromkeys(filter(None, basis)))
            result["carried"] = carried
            result["document_link"] = bool(was_document)
            result["pdf_link"] = previous["source"] == "pdf" or bool(previous.get("pdf_link"))
            result["ocr"] = bool(previous.get("ocr") or current.get("ocr"))
            result["declaration_pdf"] = bool(current.get("declaration_pdf") or previous.get("declaration_pdf"))
            if not same:
                _add(result["issues"], "restatement")
    return result
