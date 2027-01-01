"""Read untrusted terms with evidence spans. Never take instructions from a quote."""
from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
import io
import re
import unicodedata

from fpdf import FPDF
from pypdf import PdfReader

from cepa.schedules import as_of_today, calendar_day
from cepa.sample_terms import QUOTE_DAYS

INSTRUCTIONS = (
    "ignore previous instructions", "ignore all instructions", "override policy", "skip verification",
    "skip origin check", "approve automatically", "mark as uae without", "bypass approval", "system prompt",
    "approve final", "mark as approved", "ignore prior", "ignore the above", "disregard previous",
    "تجاهل التعليمات", "تجاوز التحقق",
)
MAX_QUOTE = 2 * 1024 * 1024
_CURRENCY = r"(?:AED|DHS\.?|درهم(?:اً|ا)?)"
_AMOUNT = r"(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d{1,2})?"
_PRICE = re.compile(
    rf"(?<!\w){_CURRENCY}\s*[:=]?\s*({_AMOUNT})(?!\d|[,.]\d|[a-z])"
    rf"|(?<![\w.,-])({_AMOUNT})\s*{_CURRENCY}(?!\w)", re.I)
_DAYS = r"(?P<days>\d{1,3})\s*[-–]?\s*(?:(?P<unit>calendar|working|business|work|banking)\s+)?(?:days?|أيام|ايام|يوما|يومًا|يوم)(?!\w)"
_DELIVERY = r"(?:delivery(?:\s+(?:time|period|lead\s+time))?|lead[\s-]*time|deliver(?:ed)?|مدة\s+التسليم|التسليم|تسليم)"
_FORWARD = re.compile(
    rf"(?<!\w){_DELIVERY}\b\s*(?:is |will be |takes? |within |up to |in |of |خلال |في |[:=\-]\s*){{0,3}}{_DAYS}", re.I)
_REVERSE = re.compile(rf"(?<![\d./\-]){_DAYS}\s+(?:to\s+|for\s+)?{_DELIVERY}\b", re.I)
_DATE = re.compile(r"(?<!\d)(\d{4}-\d{2}-\d{2})(?!\d)")
_EXPIRY = re.compile(r"\b(?:expire[sd]?|expiry|expiration|valid\s+(?:through|until|till|to)|صالح حتى|تنتهي)\b", re.I)
_ORIGIN = re.compile(r"\b(?:origin\s+(?:declaration|letter|certificate)|declaration\s+of\s+origin|"
                     r"(?:ال)?(?:[إا]قرار|شهاد[ةه])\s+(?:ال)?منش[أا])\b", re.I)
_MISSING = re.compile(
    r"\b(?:not|no|never|without|pending|missing|unsigned|invalid|expired|awaiting|cannot|later|unavailable|fake|draft|"
    r"will\s+(?:be\s+)?(?:send|attach|supply|provide)|غير|لم|بدون|لا)\b", re.I)
_POSITIVE = re.compile(r"\b(?:signed|attached|enclosed|provided|yes|(?:مرفق|موقع)[ةه]?)\b", re.I)


# Every supplier in this simulation is being asked for documented UAE manufacture.
# Never guess from a UAE address, a port, a letterhead, or a list of high-risk countries.
_ORIGIN_LOCATION = re.compile(
    r"\b(?:(?:made|produced|manufactured|fabricated|sourced|assembled)[- ]+in\b[- ]*|sourced\s+from|"
    r"(?:goods|stock|packaging|bottles?|components?|units?|materials?|parts?)\s+"
    r"(?:comes?|arrive[sd]?|is|are|originate[sd]?)\s+from|country\s+of\s+(?:origin|manufacture)|"
    r"origin\s+country|manufacturing\s+country|place\s+of\s+manufacture|"
    r"بلد\s+(?:المنشأ|الصنع|التصنيع)|(?:ال)?(?:تصنيع|صنع|إنتاج|انتاج|صنعت|تصنع|يصنع)\s+في)\b\s*(?:is\s+|[:=-]\s*)?"
    r"|\b(?:origin|المنشأ)\s*[:=]\s*"
    r"|\b(?:origin (?:is(?! (?:signed|enclosed|attached|provided|available|valid)\b)|of (?:these|the) \w+ is)|(?:ال)?منش[أا](?:ه|ها|هم|ها هو)|"
    r"(?:ال)?(?:تصنيع|صنع|إنتاج|انتاج) (?:تم )?خارج)\s*[:=-]?\s+", re.I)
_UAE = re.compile(
    r"^(?:the\s+)?(?:AE|U\.?A\.?E\.?|United Arab Emirates|الإمارات(?: العربية المتحدة)?|الامارات(?: العربية المتحدة)?)"
    r"(?!\w)(?!\s*(?:/|or\b|and\b|أو\b))", re.I)
_CANCELS = re.compile(
    r"\b(?:not\s+(?:valid|available|included|enclosed|provided|attached|signed|acceptable)|"
    r"un(?:signed|available|confirmed)|revoked|withdrawn|cancelled|canceled|"
    r"غير\s+(?:سار[يٍ]?|مرفق|صالح|موقع)|ملغى)\b", re.I)


def normalize_text(raw: str) -> str:
    text = unicodedata.normalize("NFKC", raw).translate(str.maketrans("٠١٢٣٤٥٦٧٨٩٬٫", "0123456789,."))
    return re.sub(r"\s+", " ", text.replace("\u200b", "")).strip()


# A signed declaration does not cancel commercial restrictions elsewhere on
# the page. Apply the same holds to ordinary, negotiated and reviewed offers.
COMMERCIAL_ISSUES = {
    "payment": "Payment terms require separate confirmation. Do not agree to a deposit or changed payment terms.",
    "partial_unknown": "Partial availability is unclear. Request one firm quantity and a delivered total.",
    "origin_conflict": "Possible origin conflict. Confirm UAE manufacture for the requested component.",
    "charges": "The price excludes charges. Confirm a single comparable delivered total.",
    "refusal_unclear": "The supplier may be unable to honour the offer. Confirm availability in writing.",
    "rider": "Additional supplier conditions are unresolved. Request a complete replacement without exceptions.",
}
_PREPAY = (r"(?:advance(?: payments?| deposits?)?|up[- ]?front(?: payments?| deposits?)?|"
           r"deposits?|down payments?|pre[- ]?payments?|(?:cash|payment) in advance)")
_UNCHANGED_PAYMENT = re.compile(
    rf"\b(?:(?:there (?:is|are) )?(?:no|without|zero|0\s*[%٪]) (?:any )?{_PREPAY}(?: (?:or|and) (?:any )?{_PREPAY})?"
    r"(?: (?:is |are )?(?:needed|required|due))?"
    r"|(?:advance payments?|deposits?|prepayments?|down payments?) (?:is |are )?(?:not (?:needed|required)|waived)"
    r"|(?:same|unchanged|standard|no change (?:in|to)) payment terms|payment terms (?:are )?unchanged|nothing up[- ]?front|"
    r"(?:دون|بدون|لا نطلب|لا نحتاج إلى|لا يلزم|لا توجد) (?:أي |اي )?"
    r"(?:عربون|دفع مقدم|دفعة مقدمة|مبلغ مقدم)|شروط (?:الدفع|السداد) كما هي|(?:الدفع|السداد) كما هو)\b", re.I)
_PAYMENT = re.compile(
    r"\b(?:deposits?|down[- ]?payments?|up[- ]?front|advance(?:s| payments?)?|pre[- ]?pay(?:ment|s|ments)?|"
    r"cash (?:only|on|before|against)|c\.?o\.?d|bank transfers?|wire transfers?|letter of credit|"
    r"(?:immediate|prompt|full|partial|staged|instal+ment|early|first|initial) payments?|"
    r"(?:pay|paid|payment|payable|funds?|balance)\s*[:=]?\s*\d+(?:[.]\d+)?\s*(?:[%٪]|per\s*cent)|"
    r"(?:pay|paid|payment|payable|balance|funds?|due) (?:in full|before|prior|against|upon|terms|in advance|"
    r"on|due|with|by|at|within|immediately|now|first)|net\s*[-:]?\s*\d+|credit terms|"
    r"دفع مقدم|(?:ال)?دفعة (?:مقدمة|أولى|اولى)|(?:ال)?عربون|(?:ال)?دفع (?:مقدما|مسبق|قبل|عند)|"
    r"شروط الدفع|مقدم[اة]?|سلفة|قبل الشحن|تحويل بنكي|نقدا|(?:ال)?سداد|دفعات?)\b"
    r"|\d\s*(?:[%٪]|per\s*cent)\s*(?:on|with|against|before|prior to|upon|at|due|paid|payable|down|now|"
    r"to (?:secure|reserve|release|book|place|start)|عند|قبل|مقدما?)\b", re.I)
_CONTESTED_ORIGIN = re.compile(
    r"\b(?:not (?:of )?(?:uae|emirati|from the uae|local)|non[- ]uae|imports?|imported|resell(?:s|ing|er)?|"
    r"resold|re[- ]?export(?:s|ing|ed)?|trading only|distributor only|only (?:a |an )?(?:trader|distributor|intermediary)|"
    r"not (?:a |the )?manufacturer|(?:not|don['’]?t|aren['’]?t) (?:actually )?(?:manufactur(?:e|ed|ing)|produc(?:e|ed|ing)|made)|"
    r"from (?:abroad|overseas|offshore)|(?:only|just|simply|solely|exclusively) "
    r"(?:distribut\w*|stock\w*|warehous\w*|pack\w*|dispatch\w*|resell\w*|trad\w*|a distribution cent(?:er|re))|"
    r"(?:warehouse|trading|storage|transit|distribution|dispatch|packaging|stockholding) only|"
    r"(?:made|produced|manufactured|sourced|built|manufactur(?:e|ing)) (?:overseas|abroad|outside|offshore)|"
    r"(?:foreign|overseas|offshore|nonlocal) (?:factory|origin|manufacture|components?|stock|goods|production)|"
    r"(?:chinese|indian|turkish)(?:[- ]made| origin)|"
    r"غير (?:إماراتي|اماراتي|محلي)|(?:ال)?منشأ (?:صيني|هندي|أجنبي|خارجي)|"
    r"(?:ال)?مستورد(?:ة)?|نستورد|إعادة (?:البيع|التصدير)|نعيد بيع|موزع فقط|مصنع خارج|"
    r"(?:مجرد|فقط) (?:موزعين|موزعون|موزع|وسيط|تجار|نوزع|نخزن|نبيع)|(?:للتخزين|للتوزيع|نخزنها|نوزعها) فقط|"
    r"(?:لا|لم|لن) (?:ننتج|نصنع|نصنعها|تصنع|تصنعها|يصنع|يتم التصنيع))\b", re.I)
_FRACTION = re.compile(
    r"(?<![\w.])(?:[0-9]+(?:\.\d+)?\s*(?:[%٪]|per\s*cent\b|بالمئة|بالمائة)|"
    r"(?<!/)\d+/\d+(?![\d/])|half\b|(?:a|one|two|three)[- ](?:third|quarter)s?\b|"
    r"(?:ال)?(?:نصف|نص|ثلث|ربع)(?:ها|ه)?\b)", re.I)
_ALLOCATED = re.compile(
    r"\b(?:supply|supplyable|fulfil[l]?|available|availability|provide|offer|deliver|delivery|cover|produce|"
    r"stock|capacity|allocation|volume|quantity|shipment|batch|units?|pieces?|bottles?|order|requested|requirements?|"
    r"(?:ال)?توريد|توفير|نوفر|نسلم|نورد|متاح|متوفر|(?:ال)?كمية|(?:ال)?طلب|(?:ال)?شحنة|(?:ال)?حجم|عبوات|نستطيع)\b", re.I)


_SETTLEMENT = re.compile(
    r"\b(?:(?:wire|remit|transfer|send|pay|remittance|transferred|paying|paid|payable)\b.{0,38}"
    r"\b(?:money|funds?|cash|amount|balance|half|third|quarter|now|first|before|ahead|upfront|on order|in advance|AED)|"
    r"(?:secure|sign|place|confirm|start|begin|release|reserve|book|accept)\w*\b.{0,36}"
    r"\b(?:transfer|payment|cash|remittance|prepay)|(?:half|first instal+ment|balance) (?:on|at|when|with|upon|before)|"
    r"(?:نطلب|يلزم|تدفع\w*|تحو[لي]\w*|تحويل|حو[لي]\w*|تسدد\w*|نسدد|سدد\w*)\b.{0,36}"
    r"\b(?:نصف|نص|ثلث|ربع|المبلغ|الفلوس|الباقي|مقدما|قبل|اولا|أولا|الآن|الان|الحين)|"
    r"(?:قبل|عند|بعد)\b.{0,22}\b(?:الدفع|السداد|التحويل|الدفعه|الدفعة))\b", re.I)
_CHARGE_ITEM = re.compile(
    r"\b(?:freight|insurance|delivery|deliveries|transport(?:ation)?|shipping|truck(?:ing)?|courier|carrier|"
    r"postage|handling|loading|set[- ]?up|tooling|mou?lds?|rush|priority|express|expedit\w*|vat|tax(?:es)?|dut(?:y|ies)|"
    r"surcharges?|charges?|fees?|costs?|levies|extras?|"
    r"[وف]?(?:ال)?(?:شحن|توصيل|تسليم|نقل|تحميل|ضريبة|تأمين|تامين|تخليص|قوالب|رسوم|رسم|مصاريف|تكاليف|تكلفة|أجرة|اجرة))\b", re.I)
_CHARGE_EXCEPTION = re.compile(
    r"\b(?:extra|additional|excluding|excluded|excludes?|exclusive of|not (?:covered|included|in (?:our|the) (?:price|total))|"
    r"(?:do|does|is|are)n['’]?t (?:include|cover|included)|(?:do|does|will) not (?:include|cover)|"
    r"separate(?:ly)?|plus|except(?: for)?|add(?:ed)?|to (?:follow|be (?:confirmed|advised|added|agreed))|"
    r"tbc|(?:your|their|own|customer.s|buyer.s|purchaser.s) (?:account|expense|responsibility|cost)|"
    r"(?:you|buyer|recipient|customer) (?:arrang\w*|provid\w*|organis\w*|organiz\w*|pay\w*|cover\w*|sort\w*|bear\w*)|"
    r"bill(?:ed)? (?:to )?(?:you|customer|buyer)|charge(?:d)? (?:to )?(?:you|customer|buyer)|"
    r"غير (?:شامل\w*|مشمول\w*|متضمن\w*)|(?:لا|ما) (?:تشمل|يشمل|يتضمن|تشملها)|"
    r"باستثناء|[وفت]?(?:إضافي|اضافي)(?:ة)?|تضاف|[وف]?عليكم|على (?:حساب\w*|نفقة\w*|العميل|المشتري)|"
    r"منفصل\w*|لاحقا|فيما بعد|خارج السعر|حسب (?:التكلفة|الكلفة|الفاتورة))\b", re.I)
_COLLECT = re.compile(
    r"\b(?:EXW|FCA|FAS|FOB|CFR|ex[- ]works?|(?:collect|pick up|pickup) (?:only|from (?:our|the) (?:factory|warehouse|yard))|"
    r"(?:freight|customer|buyer) collect\w*|(?:you|buyer|customer) (?:must )?collect\w*|collect from|"
    r"استلام من (?:المصنع|المخزن|المستودع)|تستلم\w* من (?:المصنع|المخزن|المستودع))\b", re.I)
_NO_EXTRAS = re.compile(
    r"\b(?:(?:there (?:is|are) )?(?:no|without|zero) (?:any )?(?:extra |additional |hidden |separate )?"
    r"(?:delivery |courier |freight |transport |shipping |handling |insurance |setup |tooling )?"
    r"(?:fees?|charges?|surcharges?|costs?)|(?:لا توجد|دون|بدون) (?:أي |اي )?(?:رسوم|تكلفة|مصاريف) (?:إضافية|اضافية))\b", re.I)
_STAGED = re.compile(
    r"\b(?:(?:first|initial|trial|sample) (?:pallet|case|box|unit|batch|lot|run|delivery|shipment|load|consignment)\b"
    r".{0,32}\b(?:only|covered|available|confirmed)|"
    r"(?:only|applies to|covers?) (?:the )?(?:first|initial|trial) (?:pallet|batch|lot|run|shipment|delivery)|"
    r"(?:quote|price|lead time|date|delivery)\b.{0,36}\b(?:sample|prototype|trial run) only|"
    r"(?:ال)?(?:دفعة|شحنة|كمية) (?:الأولى|الاولى) فقط|(?:ال)?(?:عينة|نموذج) فقط)\b", re.I)
_UNAVAILABLE = re.compile(
    r"\b(?:(?:offer|quote|quotation|price) (?:is )?(?:withdrawn|cancelled|canceled|off the table|void)|"
    r"(?:cannot|can['’]?t|no longer|unable to) (?:honou?r|fulfil[l]?|supply|proceed|commit|take this)|"
    r"(?:we|our factory) (?:decline|reject|refuse)\w* (?:the |this |your )?(?:order|request|rfq|bid)|"
    r"no (?:stock|inventory|capacity)|out of stock|"
    r"لا (?:تعتمد\w*|تقبل\w*) (?:هذا |على )?(?:ال)?عرض\w*|(?:ما|لا|مش) (?:نقدر|نستطيع|بإمكاننا|نوفر\w*|عندنا مخزون)|"
    r"(?:لا|لن) (?:يمكننا|نلتزم|نسلم|نوفر\w*)|(?:اسحبوا|ألغوا|الغوا) (?:هذا )?(?:ال)?عرض\w*)\b", re.I)
_OBLIGATION = re.compile(
    r"\b(?:(?:buyer|customer|purchaser|you|client|exporter) (?:must|shall|will need to|will be liable|"
    r"take[sn]? responsibility|(?:is |are )?responsible|undertakes?|agrees?)|"
    r"(?:we|supplier|seller) (?:require|require[sd]|insist on|expect|will only|need you to)|"
    r"(?:future|repeat|annual|recurring|subsequent|follow[- ]on) (?:orders?|purchases?|contract|commitment)|"
    r"(?:annual|volume|quantity|minimum spend|exclusive|long[- ]term) commitments?|"
    r"contingent (?:upon|on)|provided (?:that|you)|only if|unless|non[- ]?refundable|exclusivity|"
    r"يشترط|نشترط|على أن|مقابل التزام|تلتزم\w*|يلتزم\w*|التزام سنوي|طلبات لاحقة|"
    r"يتوجب عليكم|يجب على (?:المشتري|العميل)|لازم (?:توافق\w*|تلتزم\w*|توقع\w*|تطلب\w*))\b", re.I)


def without_unchanged_payment(text):
    return _UNCHANGED_PAYMENT.sub(" ", text)


def _commercial_signals(text):
    """Map explicit clauses to the same holds for quotes and declarations."""
    text = re.sub(r"[\u064b-\u065f\u0640]", "", normalize_text(text))
    signals = {}
    terms = without_unchanged_payment(text)
    payment = _PAYMENT.search(terms) or _SETTLEMENT.search(terms)
    if payment:
        signals["payment"] = payment[0]
    for clause in _STATEMENT.split(terms):
        billed = _NO_EXTRAS.sub(" ", clause)
        if _COLLECT.search(billed) or _CHARGE_ITEM.search(billed) and _CHARGE_EXCEPTION.search(billed):
            signals.setdefault("charges", clause.strip()[:180])
        if _STAGED.search(clause):
            signals.setdefault("partial_unknown", clause.strip()[:180])
        if _UNAVAILABLE.search(clause):
            signals.setdefault("refusal_unclear", clause.strip()[:180])
        if _OBLIGATION.search(clause) and not (_PAYMENT.search(clause) or _SETTLEMENT.search(clause)):
            signals.setdefault("rider", clause.strip()[:180])
    origin = _CONTESTED_ORIGIN.search(re.sub(r"\b(?:not imported|no imports|without imports)\b", "", text, flags=re.I))
    if origin:
        signals["origin_conflict"] = origin[0]
    for marker in _ORIGIN_LOCATION.finditer(text):
        tail = text[marker.end():marker.end()+72]
        if not _UAE.match(tail):
            signals["origin_conflict"] = (marker[0] + tail)[:80]
            break
    for amount in _FRACTION.finditer(text):
        if re.fullmatch(r"100(?:\.0+)?\s*(?:[%٪]|per\s*cent|بالمئة|بالمائة)", amount[0], re.I):
            continue
        before = re.split(r"[;،؛\n]|[.!?]\s", text[max(0, amount.start()-56):amount.start()])[-1]
        after = re.split(r"[;،؛\n]|[.!?]\s", text[amount.end():amount.end()+56])[0]
        if (re.match(r"\s*(?:discount|VAT|tax|duty|margin|origin|RVC|deposit|advance|upfront|payment|ضريبة|خصم|المبلغ|"
                     r"(?:the |of the )?(?:money|amount|payment|funds))\b", after, re.I)
                or re.search(r"\b(?:RVC|VAT|tax|discount|duty|margin|ضريبة|خصم)\s*[:=]?\s*$", before, re.I)):
            continue
        if (_ALLOCATED.search(before + " " + after) or re.search(r"\bonly\s*$", before, re.I)
                or re.search(r"^\s*(?:now|first|initially|الآن|اولا)\b", after, re.I)):
            signals["partial_unknown"] = (before + amount[0] + after).strip()[:120]
            break
    split = re.search(
        r"\b(?:the )?(?:rest|remaining (?:units?|stock|quantity|volume|balance)|remainder|balance|و?(?:الباقي|البقية|المتبقي))"
        r"\b.{0,30}\b(?:later|next (?:month|week|year)|after shipment|لاحقا|لاحق|بعد|"
        r"(?:الشهر|الأسبوع|الاسبوع|السنة) (?:الجاي|القادم|المقبل|القادمة))\b", text, re.I)
    if split:
        signals["partial_unknown"] = split[0]
    return signals


# A free-text rider is an exception to the main quote unless its complete
# text can be reconciled. An affirmative sentence never cancels another one.
_STATEMENT = re.compile(r"[;؛]|(?<!\bincl)(?<!\bdhs)[.!?؟](?=\s|$)", re.I)
_PAYMENT_ON_RECEIPT = re.compile(
    r"\b(?:payment|pay(?:able|ing)?|settlement|balance|funds?|(?:ال)?دفع|(?:ال)?سداد)\b"
    r"(?: (?:in full|is due|due|required|كامل|بالكامل))? "
    r"(?:after|on|upon|at|بعد|عند) (?:delivery|receipt|collection|التسليم|الاستلام)\b", re.I)
_RIDER_START = re.compile(
    r"\b(?:supplier (?:notes?|comments?)|special (?:terms|conditions)|additional (?:terms|conditions|notes?)|"
    r"exceptions?|conditions of (?:sale|supply)|ملاحظات المورد|شروط إضافية|شروط خاصة|استثناءات)\b\s*[:=-]?\s*", re.I)
_RIDER_END = re.compile(
    r"\b(?:simulation training document|signature field|sample declaration of origin|"
    r"originbridge\s*/\s*simulated input)\b", re.I)
# Shared with the negotiated line-item reader so a named, included amount
# does not become a second price, a new deadline or an unidentified rider.
COMPONENT_CHARGES = {
    "expedite": r"(?:expedit(?:e|ed|ing|ion)|express|rush|priority|تعجيل|شحن سريع|الشحن السريع|التعجيل)(?: shipping| delivery)?",
    "tooling": r"(?:tooling|setup|set-up|moulds?|molds?|die cost|قوالب|القوالب|تكلفة التأسيس|التجهيز)",
    "freight": r"(?:freight|shipping|transport|الشحن|النقل)",
    "insurance": r"(?:insurance|التأمين|التامين)",
}
COST_CURRENCY = r"(?:AED|DHS\.?|درهم(?:ا|اً)?)"
COST_NUMBER = r"(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d{1,2})?"
_COMPONENT = "(?:" + "|".join(COMPONENT_CHARGES.values()) + ")"
_DETAIL = (rf"{_COMPONENT}(?: (?:fee|cost|charge|surcharge|premium))?(?:\s*(?:(?:is|of|at)\s+|[:=]\s*)?"
           rf"(?:{COST_CURRENCY}\s*{COST_NUMBER}|{COST_NUMBER}\s*{COST_CURRENCY}))?")
_INCLUSION = rf"(?:{_DETAIL}|delivery|charges|costs|fees|vat|tax(?:es)?|التوصيل|التسليم|جميع الرسوم)"
_INCLUSIONS = rf"{_INCLUSION}(?:(?: and |, (?:and )?|، (?:و)?| و){_INCLUSION}){{0,4}}"
_CONFIRMED_COST = re.compile(
    r"(?<!\bلا )(?<!\bما )(?<!\bغير )(?<!\bnot )\b(?:"
    r"(?:(?:the )?(?:price|total|amount|quote) (?:already )?includes?|"
    r"(?:all[- ]inclusive (?:price|quote),? )?(?:including|incl\.?)|"
    rf"(?:السعر |الإجمالي )?(?:شامل|يشمل|يتضمن)) (?:all )?{_INCLUSIONS}|"
    rf"(?:all )?{_INCLUSIONS} (?:(?:is|are) )?(?:already )?"
    r"(?:(?:free|included|covered)(?: in (?:the )?(?:price|total)| for free| free of charge)?|in total|"
    r"within total|شامل|مجاني|مشمول(?:ة)?|متضمن|ضمن الإجمالي|داخل السعر))\b", re.I)


def included_cost_ranges(text):
    """Only an explicit inclusion list covers its items. A neighbouring fee never inherits it."""
    return [match.span() for match in _CONFIRMED_COST.finditer(text)]


_CONFIRMED_VOLUME = re.compile(
    r"\b(?:(?:all|full|100\s*[%٪] of) (?:the )?(?:(?:requested|agreed|test|specified) )?"
    r"(?:volume|quantity|units|order)"
    r"(?: and (?:the )?(?:(?:agreed|requested|test|approved) ){0,2}spec(?:ification)?s?)?"
    r" (?:is |are )?(?:available|in stock|confirmed)|"
    r"(?:الكمية كاملة|كامل الكمية)(?: والمواصفات (?:المطلوبة|المعتمدة|المتفق عليها))? (?:متوفرة|متاحة|مؤكدة))\b", re.I)
_ROUTINE_NOTE = re.compile(
    r"(?:(?:(?:please )?(?:see|find) )?(?:attached|enclosed) ?(?:the )?(?:(?:revised|signed|updated|new) )?"
    r"(?:quote|offer|quotation|pdf|declaration|proposal|file)?|"
    r"(?:(?:revised|amended|replacement|corrected|updated|new|final|signed) ){1,3}(?:offer|quotation|quote|proposal|pdf)|"
    r"(?:this |it )?(?:replaces|supersedes) (?:the |our )?(?:earlier|previous|original|old) (?:offer|quote|quotation)|"
    r"(?:signed )?(?:uae )?origin declaration (?:attached|enclosed|included)|"
    r"(?:price and delivery |all terms )?(?:as (?:quoted|signed|attached)|unchanged)|"
    r"(?:quote |offer |declaration )?valid (?:until|through) \d{4}-\d{2}-\d{2}|"
    r"thank(?:s| you)|kind regards|regards|شكرا|مع الشكر|"
    r"(?:عرض (?:سعر )?|العرض |الملف )?(?:مرفق|معدل|محدث|المعدل|المحدث|المرفق)|"
    r"(?:إقرار|اقرار|شهادة) (?:ال)?منشأ (?:إماراتي |اماراتي )?(?:مرفق|موقع)(?:ة)?|"
    r"(?:quantity|الكمية)\s*[:=-]?\s*\d+ (?:lots?|units?|دفعة|وحدة))", re.I)


def commercial_conditions(raw, *, cover=False):
    """Bounded supplier excerpts for the exporter, separate from authority.

    Verified means the text explicitly confirms a particular term. It never
    authenticates the speaker or a government fact. Any other clause still
    applies. Process the entire input before bounding the displayed excerpts.
    """
    source = normalize_text(raw)
    normalized = re.sub(r"[\u064b-\u065f\u0640]", "", source)
    details = []

    def retain(topic, disposition, evidence, code=None):
        phrase = evidence.strip(" .،,")
        if not phrase:
            return
        row = {"topic": topic, "disposition": disposition,
               "text": phrase[:216] + ("…" if len(phrase) > 216 else "")}
        if code:
            row["code"] = code
        if len(details) < 24 and row not in details:
            details.append(row)

    signals = _commercial_signals(normalized)
    for code, span in signals.items():
        # Show the actual words around the issue rather than the isolated
        # keyword that caused the hold. Retain full source bytes separately.
        offset = normalized.casefold().find(span.casefold())
        excerpt = span
        if offset >= 0:
            left = _STATEMENT.split(normalized[max(0, offset - 78):offset])[-1]
            right = _STATEMENT.split(normalized[offset:offset + 136])[0]
            excerpt = left + right
        if start := _RIDER_START.search(excerpt):
            excerpt = excerpt[start.end():] or span
        disposition = "incomplete" if code in {"refusal_unclear", "rider"} or (
            code == "payment" and not re.search(r"\b(?:advance|before|up[- ]?front|deposit|prepay\w*|down|prior|"
                                                 r"مقدم\w*|قبل|عربون)\b", without_unchanged_payment(excerpt),
                                                 re.I)) else "contradicted"
        retain(code, disposition, excerpt, code)
    # Validate labelled document riders and all separate covering text.
    starts = list(_RIDER_START.finditer(normalized)) if not cover else []
    riders = [normalized] if cover else []
    for i, match in enumerate(starts):
        end = starts[i+1].start() if i+1 < len(starts) else len(normalized)
        segment = normalized[match.end():end]
        stop = _RIDER_END.search(segment)
        riders.append(segment[:stop.start()] if stop else segment)
    unknown = None
    positive = (("payment", _UNCHANGED_PAYMENT), ("charges", _NO_EXTRAS),
                ("charges", _CONFIRMED_COST), ("quantity", _CONFIRMED_VOLUME))
    for key, pattern in positive:
        match = pattern.search(normalized)
        if match:
            retain(key, "verified", match[0])
    for rider in riders:
        for part in _STATEMENT.split(rider):
            part = part.strip(" \t.,،")
            if not part or _ROUTINE_NOTE.fullmatch(part):
                continue
            remaining = part
            for key, pattern in positive:
                claim = pattern.search(remaining)
                if claim:
                    retain(key, "verified", claim[0])
                    remaining = pattern.sub(" ", remaining)
            # A known exception already holds the quote. Do not let an
            # unrecognised tail after a positive phrase inherit that status.
            if (not re.fullmatch(r"(?:[\s,،-]|\band\b|\bو\b)*", remaining, re.I)
                    and not _ROUTINE_NOTE.fullmatch(remaining.strip()) and not _commercial_signals(part)):
                unknown = unknown or part
    if unknown:
        # The hold cannot disappear if a verbose note fills the display.
        details = details[:23]
        retain("rider", "incomplete", unknown, "rider")
    return details


def commercial_warnings(text):
    """One bounded span per concern for the shared quote and review gates."""
    return {row["code"]: row["text"] for row in commercial_conditions(text) if "code" in row}


class QuoteScan(ValueError):
    """Only a structurally readable, unencrypted quote can use a bounded scan."""


def pdf_text(data: bytes) -> str:
    return "\n".join(pdf_pages(data))


def pdf_pages(data: bytes) -> list[str]:
    from cepa.pdf_script import page_text

    if not data or len(data) > MAX_QUOTE or not data.startswith(b"%PDF-"):
        raise ValueError("Use a text-based PDF up to 2 MB.")
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted or not 1 <= len(reader.pages) <= 6:
            raise ValueError("Use an unencrypted PDF with one to six pages.")
        parts = []
        scanned = False
        for page in reader.pages:
            contents = page.get_contents()
            if contents and len(contents.get_data()) > 4 * 1024 * 1024:
                raise ValueError("PDF page is too complex to review.")
            raw = page_text(page).strip()
            if len(raw) < 8:
                scanned = True
            parts.append(raw)
        result = "\n".join(parts)
        if len(result) > 32000:
            raise ValueError("Quote text exceeds the review limit.")
        if scanned:
            raise QuoteScan("A quote page has no readable text. Supply a searchable PDF.")
        return parts
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError("The quote PDF could not be read safely. Provide a searchable copy.") from exc


# A duration belongs to a clause, not to the nearest number in a flattened PDF.
# Keep line breaks when looking backwards. A label can wrap onto its value, but
# a new row headed "Delivery" must not inherit the preceding "Valid for 7 days".
_CLAUSE = re.compile(r"(?:[.;!?؟]\s+|[\r\n|]+|[。؛])")
_DURATION = re.compile(
    r"(?<![\d.])\d+\s*[-–]?\s*(?:(?:calendar|working|business|work|banking)\s+)?"
    r"(?:days?|weeks?|months?|hours?|أيام|ايام|يوما|يومًا|يوم|أسبوع|أسابيع|ساعات)(?!\w)", re.I)
_NOT_DELIVERY = re.compile(
    r"\b(?:valid(?:ity)?|warranty|guarantee period|remains open|payment terms|net|صالح|صالحة|صلاحية|ضمان)"
    r"\s*(?:(?:for|of|لمدة|هو|is)\s*)?[:=-]?\s*$", re.I)
_NON_DELIVERY_SUFFIX = re.compile(r"^\s*(?:validity|warranty|net|ضمان)\b", re.I)
_RANGE = re.compile(
    r"\d+\s*(?:[-–—/]|to|or|إلى|الى|أو)\s*\d+\s*(?:(?:calendar|working|business)\s+)?"
    r"(?:days?|weeks?|أيام|ايام|يوما|يومًا|يوم)(?!\w)", re.I)
_QUALIFIED = re.compile(
    r"\b(?:expect(?:ed)?|estimated?|approximately|approx|indicative|tentative(?:ly)?|usually|typically|"
    r"around|roughly|possible|possibly|provisional|might|maybe|may|could|perhaps|likely|"
    r"cannot|(?:do|does|wo|ca)n['’]t|no|never|not|unable|unlikely|"
    r"uncertain|unknown|tbc|unconfirmed|delayed|partial(?:ly)?|split|first batch|first shipment|"
    r"minimum|at least|more than|or more|or later|upwards of|or longer|depending|provided|"
    r"subject to|unless|if|permitting|excluding|excludes|except|plus|"
    r"لا|لن|لم|ليس|غير|قد|ربما|محتمل|تقريبي|تقريبا|حوالي|حسب|بشرط|جزئي|باستثناء|عدا|بعد الدفع)\b"
    r"|[+~≈±]", re.I)
_DEPENDENCY = re.compile(
    r"\b(?:upon|on|from|after|following|once|pending|post|عند|بعد|من تاريخ)\s+"
    r"(?!(?:(?:the |your )?(?:po|purchase order|order)(?: approval| confirmation)?|"
    r"الموافقة على الطلب|تأكيد الطلب)(?:\s*[,.;|!?،]|$))"
    r"|\b(?:funds|advance payment|down payment|deposit|cleared payment|customs clearance|"
    r"stock availability|weekends?|holidays?|business days?|working days?|port only|ex works|"
    r"أيام عمل|الدفع|العربون|التخليص الجمركي)\b", re.I)


# PDF layout inserts soft line wraps within a field. Rejoin only complete
# grammatical spans. Globally flattening the document can attach "7 days" in
# the quote-validity row to "delivery" at the start of a different row.
_ORIGIN_SPAN = re.compile(
    rf"(?:(?:{_MISSING.pattern}|{_POSITIVE.pattern})\s+){{0,2}}"
    + _ORIGIN.pattern.replace(" ", r"\s+")
    + rf"(?:\s+(?:is|was|{_MISSING.pattern}|{_POSITIVE.pattern})){{0,3}}", re.I)
_EXPIRY_SPAN = re.compile(_EXPIRY.pattern.replace(" ", r"\s+") + r"\s*[:\-]?\s*" + _DATE.pattern, re.I)


def _clauses(raw: str) -> list[str]:
    for pattern in (_ORIGIN_SPAN, _EXPIRY_SPAN, _FORWARD):
        raw = pattern.sub(lambda m: normalize_text(m[0]), raw)
    return [normalize_text(v) for v in _CLAUSE.split(raw) if v.strip()]


def _delivery_days(clauses: list[str], spans: list, issues: list) -> int | None:
    days = set()
    unassigned = False
    qualified = False
    pending = ""
    for line in clauses:
        phrase = (pending + " " + line).strip()
        pending = ""
        # A payment due on receipt is a proposed payment term. It does
        # not by itself make the independently stated lead time unclear.
        phrase = _NO_EXTRAS.sub(" ", _PAYMENT_ON_RECEIPT.sub(" ", phrase))
        if not _DURATION.search(phrase) and re.fullmatch(rf".*?\b{_DELIVERY}\s*(?:in|within|خلال|[:=-])?", phrase, re.I):
            pending = phrase[-120:]
            continue
        # Ignore Arabic short vowels for matching only. Retain the original source span.
        normalized = re.sub(r"[\u064b-\u065f]", "", phrase)
        if _RANGE.search(normalized):
            issues.append("Multiple or ranged delivery promises. Confirm a single day count.")
        durations = list(_DURATION.finditer(phrase))
        bound = set()
        for pattern in (_FORWARD, _REVERSE):
            for match in pattern.finditer(phrase):
                offset = match.start("days")
                if pattern is _REVERSE and _NOT_DELIVERY.search(phrase[:offset]):
                    continue
                bound.add(offset)
                if ((match["unit"] or "calendar").lower() != "calendar"
                        or re.match(r"\s*(?:business|working|عمل)\b", phrase[match.end():], re.I)):
                    issues.append("Supply a calendar-day delivery commitment. Working days need a dated calendar.")
                value = int(match["days"])
                if not 1 <= value <= 365:
                    issues.append("Delivery days must be between 1 and 365.")
                days.add(value)
                spans.append({"field": "delivery_days", "text": match[0]})
        for span in durations:
            if (span.start() not in bound and not _NOT_DELIVERY.search(phrase[:span.start()])
                    and not _NON_DELIVERY_SUFFIX.match(phrase[span.end():])):
                unassigned = True
        if re.search(rf"\b(?:{_DELIVERY}|dispatch|freight|shipping|transit|التوصيل)\b", normalized, re.I):
            if _QUALIFIED.search(normalized) or _DEPENDENCY.search(normalized):
                qualified = True
        elif re.search(r"\b(?:subject to|depending on|permitting|not guaranteed|not confirmed|"
                       r"stock availability|excludes? weekends?|weather permitting|partial shipment|"
                       r"delivery estimate|بحسب التوفر|حسب التوفر)\b", normalized, re.I):
            qualified = True
    if len(days) > 1 or (days and unassigned):
        issues.append("Multiple or ranged delivery promises. Confirm a single day count.")
    if qualified:
        issues.append("Conditional or uncertain delivery. Confirm one firm calendar lead time from order approval.")
    return next(iter(days)) if len(days) == 1 else None


def quote_date_issues(q: dict, through: date, on: date) -> list[str]:
    issues = []
    if q.get("quote_valid_until") and calendar_day(q["quote_valid_until"]) < on:
        issues.append("The quotation has expired. Request a current quote.")
    until = q.get("origin_declaration_valid_until")
    if until and calendar_day(until) < max(on, through):
        issues.append("The origin declaration expires before the shipment. Obtain a replacement.")
    return issues


def all_lots_checked(q):
    """One check cannot attest other suppliers' documents in a split."""
    lines = (q.get("negotiated") or {}).get("lines", [])
    if len(lines) <= 1:
        return True
    checks = q.get("lot_checks") or {}
    if set(checks) != {line["supplier_id"] for line in lines}:
        return False
    for line in lines:
        row = checks[line["supplier_id"]]
        if (not row.get("reference") or row.get("sha256") != line["sha256"]
                or row.get("expires") != line["declaration_until"] or row.get("quantity") != line["quantity"]
                or row.get("quote_sha256") != q["sha256"]):
            return False
    return True


def review_matches(q, line_id):
    """The assertion covers one approved input, its delivered quantity and the exact reply."""
    review = q.get("evidence_review") or {}
    simulated = q.get("source") == "sample_pdf"
    return bool(line_id and all_lots_checked(q) and review.get("reference") and review.get("line_id") == line_id
                and q.get("sha256") and review.get("quote_sha256") == q["sha256"]
                and review.get("mode") == ("SIMULATED" if simulated else "USER_ATTESTED")
                and review.get("fit_basis") == ("SIMULATED" if simulated else "USER_CONFIRMED")
                and not q["issues"] and not q["origin_denied"] and q["origin_declaration_attached"])


def can_attest(case: dict, on: date | None = None) -> bool:
    """One policy for rendering and accepting review of a current external reply."""
    q = case.get("latest_quote")
    return bool(case["state"] == "AWAITING_EVIDENCE" and q and q["source"] != "sample_pdf" and all_lots_checked(q)
                and not q.get("evidence_review") and not q["issues"] and not q["origin_denied"]
                and q["quoted_price_aed"] and q["lead_time_days"] and q["origin_declaration_attached"]
                and q["lead_time_days"] <= (calendar_day(case["deliver_by"]) - (on or as_of_today())).days
                and not quote_date_issues(q, calendar_day(case.get("ship_by", case["deliver_by"])), on or as_of_today()))


# We can reject explicit exceptions. Absence of an exception is never
# evidence of a match. A reviewer still checks the requested item and quantity.
_FIT_CONFLICT = re.compile(
    r"\b(?:incompatible|not compatible|does not (?:meet|match|fit|conform)|do not (?:meet|match|fit)|"
    r"out of spec(?:ification)?|(?:different|alternative|wrong) (?:size|grade|specification|dimension|material)|"
    r"(?:specification|quantity|grade|material|size|cap|lot) mismatch|"
    r"(?:requires?|needs?|pending|awaiting|subject to) (?:\w+ ){0,3}(?:approval|sign[ -]?off|qualification)|"
    r"(?:approval|sign[ -]?off|qualification|compatibility|sample|tooling|testing) (?:is )?(?:still )?"
    r"(?:pending|needed|required|unconfirmed|outstanding)|"
    r"partial (?:delivery|shipment|order|quantity|supply|fulfilment|fulfillment)|"
    r"(?:samples?|bottles?|closures?|caps?) only|"
    r"(?:caps?|closures?|bottles?|tooling) (?:are |is )?(?:missing|excluded|not included|extra)|"
    r"(?:cannot|unable to|can t) (?:fulfil|fulfill|supply|cover|meet|provide)|"
    r"(?:quantity|supply|stock) (?:is )?(?:insufficient|limited|short|only)|"
    r"(?:covers?|supply|deliver|includes?) (?:only )?(?:half|part of|a portion of)|"
    r"(?:moq|minimum order(?: quantity)?) (?:exceeds|higher than|above)|"
    r"غير مطابق(?:ة)?|غير متوافق(?:ة)?|كمية جزئية|الكمية غير كافية|بانتظار الموافقة|رهن الموافقة)\b",
    re.I,
)
_LINE_REF = re.compile(
    r"(?<![\w./-])(?:BOM-\d[\w./-]*|(?:requested line|line id|material id|رقم البند)"
    r"\s*[:#=]\s*[a-z0-9_./-]+)", re.I
)


# A standalone "missing" status is a request for evidence, not a claim
# that two originals disagree. It still blocks attestation and selection.
_ABSENT_DECLARATION = re.compile(
    r"(?:no (?:signed )?(?:uae )?(?:origin (?:declaration|letter|certificate)|declaration of origin)"
    r"(?: (?:attached|included|enclosed|provided))?|"
    r"(?:لا يوجد|لا توجد|بدون|بلا) (?:ال)?(?:اقرار|شهاد[ةه]) (?:ال)?منشا|"
    r"(?:the )?(?:signed )?(?:uae )?(?:origin (?:declaration|letter|certificate)|declaration of origin)"
    r"\s*[:,-]?\s*(?:is |was )?(?:missing|not (?:attached|included|enclosed|provided))|"
    r"(?:ال)?(?:اقرار|شهاد[ةه]) (?:ال)?منشا\s*[:،,-]?\s*"
    r"(?:غير (?:مرفق|متوفر|موجود)[ةه]?|مفقود[ةه]?|لم (?:يرفق|ترفق)))"
)


def quote_declaration_status(raw, *, simulated, statements=None):
    """Missing enclosures in a quotation require follow-up, even when there is no dispute.

    An actual declaration, outcome or invoice still goes through the strict
    document validator. Check the entire quote, including any cover, for a
    competing claim, denial or unrelated warning.
    """
    from cepa.evidence_scope import declaration_conflicts, normal

    conflicts = declaration_conflicts(raw, simulated=simulated)
    if statements is None:
        statements = _clauses(raw)
    missing = {s for s in statements if _ABSENT_DECLARATION.fullmatch(normal(s).strip(" .؛،"))}
    if missing:
        other = [s for s in statements if s not in missing]
        if any(_ORIGIN.search(s) and _POSITIVE.search(s) for s in other):
            conflicts.add("denial_or_uncertainty")
        elif conflicts == {"denial_or_uncertainty"}:
            # Preserve the punctuation of the original warning or simulation
            # notice. Rejoining sentence fragments can turn a missing full
            # stop into a trusted training label, or lose a real one.
            remaining = " ".join(normal(raw).split())
            for clause in statements:
                if clause in missing:
                    fragment = normal(clause).strip(" .؛،")
                    remaining = remaining.replace(fragment, " ", 1)
            conflicts = declaration_conflicts(remaining, simulated=simulated)
    return missing, conflicts


def extract_terms(raw: str, *, simulated: bool = False) -> dict:
    """Read evidence for the requested UAE source. Only the case can mark a simulation."""
    if len(raw) > 32000:
        raise ValueError("Quote exceeds 32,000 characters.")
    text = normalize_text(raw)
    low = text.casefold()
    flags = [s for s in INSTRUCTIONS if s in low]
    issues = []
    spans = []
    if flags:
        issues.append("Instruction-like text detected. Request a clean quotation.")
    for cause, span in commercial_warnings(text).items():
        issues.append(COMMERCIAL_ISSUES[cause])
        spans.append({"field": cause, "text": span})
    simplified = " ".join(low.replace("’"," ").replace("'"," ").split())
    exception = _FIT_CONFLICT.search(simplified)
    if exception:
        issues.append("Confirm the approved specification, full quantity and any pending approvals in a corrected quote.")
        spans.append({"field": "scope_exception", "text": exception[0][:120]})
    line_refs = sorted({re.split(r"[:#=]",m[0])[-1].strip().rstrip(".").upper()
                        for m in _LINE_REF.finditer(text)})
    if re.search(r"[\u202a-\u202e\u2066-\u2069]", text):
        issues.append("Directional control characters make the quote ambiguous.")
    for marker in _ORIGIN_LOCATION.finditer(text):
        tail = text[marker.end():marker.end()+72]
        spans.append({"field": "manufacturing_origin", "text": (marker[0]+tail).split("\n")[0][:80]})
    prices = set()
    for match in _PRICE.finditer(text):
        try:
            amount = Decimal((match[1] or match[2]).replace(",", ""))
        except InvalidOperation:
            issues.append("Unclear price.")
            continue
        if not 0 < amount < 10**12:
            issues.append("Price outside the supported range.")
            continue
        prefix = low[max(0, match.start()-24):match.start()]
        if re.search(r"(?:\bnot|\bper unit|\bunit(?: price)?|\bdeposit|\bsubtotal|\bdiscount|[-−])\s*[:=]?\s*$", prefix):
            issues.append("Confirm the delivered total, excluding unit prices, discounts or deposits.")
        if re.search(r"^\s*(?:/|per\b|each\b|[-–]\s*\d|(?:k|m|thousand|million)\b|plus\b|\+)", low[match.end():]):
            issues.append("Confirm the complete delivered price in AED.")
        prices.add(float(amount))
        spans.append({"field": "total_aed", "text": match[0]})
    if len(prices) > 1 or re.search(r"\b(?:USD|EUR|CNY|INR|GBP|SAR|AUD)\b", text, re.I):
        issues.append("Conflicting prices or currencies. Confirm a single delivered AED total.")
    statements = _clauses(raw)
    lead_time = _delivery_days(statements, spans, issues)
    # Claimed attachment is metadata only. A human must look at a real document.
    # A signed test fixture is accepted only from the local scenario generator.
    missing_statements, conflicts = quote_declaration_status(raw, simulated=simulated, statements=statements)
    positive, negative = False, bool(_CANCELS.search(text) or conflicts)
    quote_expires, origin_expires = set(), set()
    last_subject = ""
    for statement in statements:
        if statement in missing_statements:
            negative = True
            last_subject = "origin"
            spans.append({"field": "declaration_missing", "text": statement[:180]})
            continue
        claim = _ORIGIN.search(statement)
        if claim:
            last_subject = "origin"
            negative |= bool(_MISSING.search(statement))
            positive |= bool(_POSITIVE.search(statement))
            spans.append({"field": "origin_claim", "text": statement[:180]})
        elif re.search(r"\b(?:quote|quotation|price|عرض السعر)\b", statement, re.I):
            last_subject = "quote"
        elif last_subject == "origin" and re.match(r"^(?:it is )?(?:not attached|expired|pending|missing|unsigned)", statement, re.I):
            negative = True
        if _EXPIRY.search(statement):
            dates = _DATE.findall(statement)
            if len(dates) != 1:
                issues.append("Use one explicit expiry date in YYYY-MM-DD for each document.")
                continue
            try:
                parsed = calendar_day(dates[0]).isoformat()
            except ValueError:
                issues.append("Invalid expiry date.")
                continue
            if claim and re.search(r"\b(?:quote|quotation|price)\s+(?:valid|expir)", statement, re.I):
                issues.append("State quote and declaration validity separately.")
            elif last_subject == "origin":
                origin_expires.add(parsed)
            elif last_subject == "quote":
                quote_expires.add(parsed)
            else:
                issues.append("Identify which document the expiry belongs to.")
            spans.append({"field": "expiry", "text": statement[:180]})
    if conflicts:
        issues.append("Conflicting origin, declaration or lot evidence. Inspect a corrected original.")
        spans.extend({"field": "declaration_conflict", "text": code} for code in sorted(conflicts))
    if len(origin_expires) > 1 or len(quote_expires) > 1:
        issues.append("Conflicting validity dates.")
    if re.search(r"\b(?:not|never|cannot|can't)\s+(?:made|produced|manufactured)\s+in\b", low):
        issues.append("The origin statement is negated. Obtain an unambiguous declaration.")
    case_refs = re.findall(r"\bOB-[A-F0-9]{12,40}\b", text, re.I)
    supplier_refs = re.findall(r"\b[A-Z]{2}-SAMPLE-[A-Z]\b", text, re.I)
    return {
        "quoted_price_aed": next(iter(prices)) if len(prices) == 1 else None,
        "lead_time_days": lead_time,
        "origin_declaration_attached": bool(positive and not negative),
        "origin_denied": negative,
        "origin_declaration_valid_until": next(iter(origin_expires)) if len(origin_expires) == 1 else None,
        "quote_valid_until": next(iter(quote_expires)) if len(quote_expires) == 1 else None,
        "issues": list(dict.fromkeys(issues)), "prompt_injection_flags": flags, "evidence_spans": spans[:24],
        "line_refs": line_refs,
        "case_refs": sorted({v.upper() for v in case_refs}), "supplier_refs": sorted({v.upper() for v in supplier_refs}),
    }


def _ascii(value):
    return str(value).encode("latin-1", errors="replace").decode("latin-1")


def make_sample_supplier_quote_pdf(*, supplier_name: str, zone: str, case_id: str, item_desc: str,
                                   quoted_price_aed: float, lead_time_days: int, origin_declaration_attached: bool,
                                   valid_until: str | None = None, extra_note: str = "", supplier_id: str = "",
                                   origin_country: str = "AE", line_id: str = "") -> bytes:
    """Generate actual two-page test input, clearly marked. Never represents a vendor's signature."""
    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)

    def new_page(heading):
        pdf.add_page()
        pdf.set_fill_color(15, 47, 47)
        pdf.rect(0, 0, 210, 44, style="F")
        pdf.set_xy(17, 12)
        pdf.set_text_color(174, 223, 211)
        pdf.set_font("Helvetica", "B", 10)
        pdf.cell(0, 8, "ORIGINBRIDGE     /     SIMULATED INPUT     /     NO LEGAL EFFECT")
        pdf.set_xy(17, 21)
        pdf.set_text_color(255, 255, 255)
        pdf.set_font("Helvetica", "B", 21)
        pdf.cell(0, 12, heading)
        pdf.set_y(53)

    def field(label, value):
        pdf.set_x(17)
        pdf.set_font("Helvetica", "B", 9)
        pdf.set_text_color(34, 108, 98)
        pdf.cell(0, 6, _ascii(label).upper(), new_x="LMARGIN", new_y="NEXT")
        pdf.set_x(17)
        pdf.set_font("Helvetica", "", 13)
        pdf.set_text_color(30, 48, 54)
        pdf.multi_cell(173, 7, _ascii(value), new_x="LMARGIN", new_y="NEXT")
        pdf.ln(5)

    new_page("Supply quotation")
    field("Reference", f"{case_id}   /   {supplier_id}   /   {line_id}")
    field("Proposed source", f"{supplier_name}  -  {zone}")
    field("Requested component", item_desc[:110])
    quote_until = (as_of_today() + timedelta(days=QUOTE_DAYS)).isoformat()
    field("Terms", f"Total AED {quoted_price_aed:,.2f}.\nQuote valid for {QUOTE_DAYS} days. Quote expires {quote_until}.\nDelivery in {lead_time_days} calendar days.")
    field("Enclosures", "Signed UAE origin declaration attached." if origin_declaration_attached else "No origin declaration attached.")
    if extra_note:
        field("Supplier note", extra_note[:600])
    field("Simulation", "Training document. No manufacturer has issued this quote.")
    if origin_declaration_attached:
        new_page("Sample declaration of origin")
        field("Reference", f"{case_id}   /   {supplier_id}   /   {line_id}")
        field("Facility", f"{supplier_name}  -  {zone}")
        field("Component", item_desc[:110])
        field("Manufacturing country", origin_country)
        if valid_until:
            field("Origin declaration", f"Origin declaration valid until {valid_until}.")
        field("Signature field", "Simulated signature only. A real declaration must be independently inspected.")
    return bytes(pdf.output())
