"""Bind what a supplier actually says to the evidence request.

One set of constraints for quotations, correction evidence and product renewals.
An authenticated address authorises a response, not the claims inside it.
Explicit conflicting or unbound particulars require clarification. Missing
optional particulars never create evidence, and absence of a detected conflict
is not verification of a document, place or production lot.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
import re
import unicodedata

_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹إأآى‐‑–—：٫", "01234567890123456789اااي----:.")
_MARKS = re.compile(r"[\u064b-\u065f\u0670\u0640\u200b-\u200f\ufeff]")
_LABEL_END = r"(?:\s+(?:id|code|identifier|ref(?:erence)?|number|no\.?)\b)?\s*(?:[:=#]|\bis\b)\s*"
_ID = r"([\w./-]{1,160})"
_ID_TYPES = {
    "shipment": (
        r"(?:shipment|consignment|dispatch|shipping reference|(?:رقم |رمز |مرجع )?(?:ال)?شحن[ةه])",
        r"(?:shipment|consignment|شحن[ةه]|الشحن[ةه]|للشحن[ةه])",
    ),
    "sku": (
        r"(?:sku|product code|item code|رمز المنتج|كود المنتج|رمز الصنف|كود الصنف|رقم الصنف|الصنف)",
        r"(?:sku|رمز المنتج|رمز الصنف|كود المنتج|كود الصنف)",
    ),
    "lot": (
        r"(?:(?:production |manufacturing |material )?(?:lot|batch)|(?:رقم |رمز )?(?:ال)?(?:دفع[ةه]|تشغيل[ةه])(?: الانتاج)?)",
        r"(?:lot|batch|رقم الدفع[ةه]|رقم التشغيل[ةه]|الدفع[ةه]|التشغيل[ةه])",
    ),
    "case": (r"(?:case|(?:رقم |مرجع )?(?:ال)?ملف)", r"(?:case|رقم الملف)"),
    "material": (
        r"(?:material id|line(?: id)?|رقم البند|رمز الماد[ةه])",
        r"(?:material id|line id|رقم البند)",
    ),
}
# Label-free prose requires an identifier, not words like "shipment date" or "full lot".
_REFERENCES = {
    k: (
        re.compile(r"(?<!\w)" + explicit + r"(?!\w)" + _LABEL_END + _ID),
        re.compile(r"(?<!\w)" + plain + r"(?:\s+(?:id|number|no\.?|reference|ref|code))?\s+" + _ID),
    )
    for k, (explicit, plain) in _ID_TYPES.items()
}
_NAME = re.compile(
    r"(?<!\w)(?:(?:issuer|issuing (?:entity|company|party)|manufacturer|(?:supplier|vendor)(?: name| id)?|"
    r"declaring (?:supplier|company)|(?:الجه[ةه] المصدر[ةه]|جه[ةه] الاصدار|مصدر الاقرار|مصدر الشهاد[ةه]|(?:اسم )?(?:ال)?(?:مورد|مصنع|جه[ةه] المصدر)))"
    r"(?:\s+(?:is|هو|هي)\s+|\s*[:=#]\s*)|(?:issued by|signed on behalf of|declaration from|"
    r"supplied by|invoiced by|sold by|on behalf of|manufactured by|صادر[ةه]? (?:عن|من)|اصدره|اصدرتها|بواسط[ةه])\s*[:=#]?\s+)"
)
_EXERCISE = re.compile(r"(?<!\w)(?:(?:supplier|(?:ال)?مورد)(?:\s+|\s*[:#=-]\s*)|ae-sample-)([a-z])(?!\w)")
_SAMPLE_AR = re.compile(r"(?<!\w)(?:ال)?مورد(?:\s+|\s*[:#=-]\s*)([ابجدهوزحطيكلمنسعفصقر])(?!\w)")
_START = re.compile(
    r"(?<!\w)(?:effective(?: date)?|validity starts?|valid from|valid starting|valid as of|"
    r"(?:takes?|taking) effect|starts? on|in force from|issued on|(?:issue|issuance|signature|signing|production|manufacture) date|"
    r"date of (?:issue|manufacture|signature)|signed on(?! behalf)|(?:تاريخ )?(?:بدء |بداي[ةه] )?(?:ال)?(?:سريان|نفاذ|اصدار|توقيع|انتاج)|"
    r"(?:سار[ييةه]*|يسري|يبدا|تبدا|تسري|صالح[ةه]?|نافذ[ةه]?|بداي[ةه] الصلاحي[ةه]) (?:اعتبارا )?من|اعتبارا من)"
    r"(?!\w)\s*(?:(?:is|from|as of|on|في|من|اعتبارا من)\s*)?[:=#]?\s*"
)
_ISO = re.compile(r"(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})(?![\d/-])")
_HS = re.compile(
    r"(?<!\w)(?:hs(?: ?code)?|tariff (?:item|code)|البند الجمركي|الرمز الجمركي|رمز التعرف[ةه])"
    r"\s*[:=#]?\s*(\d(?:[. ]?\d){3,11})(?!\d)"
)
_GOODS = re.compile(
    r"(?<!\w)(?:covered goods|goods covered|declared goods|goods|covered (?:product|component)|"
    r"component description|(?:وصف )?(?:البضاع[ةه]|السلع|المنتجات|الاصناف)(?: المشمول[ةه])?)\s*(?:[:=#]|\bare\b|\bis\b)\s*"
)
_DELIMITER = re.compile(
    r"[،,؛;|\n!?؟]|\.(?=\s|$)|\s+(?:[·•—–]|(?:shipment|sku|lot|batch|material id|issued by)\s*[:#=])"
)
_NON_ID_WORDS = {
    "ml",
    "mm",
    "kg",
    "g",
    "pcs",
    "units",
    "pieces",
    "bottles",
    "days",
    "day",
    "calendar",
    "مل",
    "كغ",
    "ايام",
    "قطعه",
    "قطعة",
}
_VOCAB = (
    (r"(?:ال)?زجاج(?:يه|ية|ي|يات)?", "glass"),
    (r"(?:ال)?فولاذ(?:ي|ية|يه)?", "steel"),
    (r"(?:ال)?(?:الومنيوم|المنيوم)", "aluminum"),
    (r"(?:ال)?نحاس(?:ي|ية|يه)?", "copper"),
    (r"(?:ال)?(?:زجاجات|زجاجه|زجاجة|قوارير|عبوات)", "bottles"),
    (r"(?:ال)?(?:مضخات|مضخه|مضخة)", "pumps"),
    (r"(?:ال)?(?:اغطيه|اغطية|غطاء)", "closures"),
    (r"(?:ال)?(?:ملل|مللي|ملي)(?: لتر)?", "ml"),
    (r"(?:millilit(?:er|re)s?)", "ml"),
    (r"(?:millimet(?:er|re)s?)", "mm"),
)
_ALIASES = [(re.compile(r"(?<![^\W\d_])" + key + r"(?!\w)"), name) for key, name in _VOCAB]


def normal(raw):
    s = unicodedata.normalize("NFKC", str(raw or "")).translate(_DIGITS).casefold()
    return re.sub(r"[ \t\r\f\v]+", " ", _MARKS.sub("", s)).strip()


def canonical_key(value):
    return normal(value).strip(" .،,;؛")


# A statement may quote a genuine-looking declaration after cancelling it.
# Match the adverse context across pages and accompanying notes. These tests
# can withhold evidence, never establish that it is current or genuine.
_DOCUMENT_ISSUE = re.compile(
    r"\b(?:"
    r"(?:an? )?(?:example|sample|specimen|template|mock[- ]?up|illustration) (?:only|for|of)|"
    r"(?:training|illustrative|demonstration|educational|testing) (?:purposes?|example|document|only)|"
    r"hypothetical|fictitious|counterfeit|falsified|fabricated signature|"
    r"(?:(?:this|that|it) (?:is|was|has been) (?:forged|fraudulent|(?:a )?(?:fake|forgery))|"
    r"(?:هذا|هذه|انه|انها) (?:مزور[ةه]?|ملفق[ةه]?))(?=[.!?،,؛;؟:]|$)|"
    r"(?:sent|issued|signed|attached|provided|submitted|filed|included) (?:in error|by mistake|accidentally)|"
    r"(?:copied|traced|forged|fake|unauthori[sz]ed|invalid|withdrawn|disputed|missing) "
    r"(?:signature|certificate|declaration|document)|"
    r"(?:signature|seal|stamp|declaration|certificate|document|statement) "
    r"(?:(?:is|has been|was|remains|still|now) ){0,3}"
    r"(?:copied|traced|unauthori[sz]ed|invalid|revoked|inaccurate|incorrect|false|withdrawn|"
    r"cancelled|canceled|forged|(?:a )?(?:fake|forgery|fabrication)|fabricated|fraudulent|"
    r"void|disputed|unofficial|out of date|no longer valid)|"
    r"(?:quoted|copied|taken) from (?:the |an? )?(?:previous|earlier|old|superseded) "
    r"(?:agreement|contract|certificate|declaration|quote|offer|document|shipment)|"
    r"(?:مثال|نموذج|نص) (?:افتراضي|تجريبي|تدريبي|للتدريب|للتوضيح|للاختبار)|"
    r"لاغراض (?:التدريب|التوضيح|الاختبار)|"
    r"(?:صدر|صدرت|اصدرنا|ارسلنا|تم (?:الارسال|الاصدار)) (?:بالخطا|عن طريق الخطا)|"
    r"(?:و|ف)?(?:الغينا|الغيت|الغي|ابطلنا|ابطلت|سحبنا|سحبت|نزور|ملغ[يا]ة?|"
    r"(?:ال)?(?:مزور|باطل|مفبرك|منسوخ|منتهي|مسحوب|افتراضي)(?:ة|ه)?))\b"
)
# A supplier often shortens "UAE origin declaration" on the second mention.
# Bind a negative or unresolved status to its document on either side. Use
# bounded qualifiers instead of allowing negation to jump from a sentence
# about freight, payment or quantities to a later affirmative statement.
_PAPER = (
    r"(?:declarations?|certificates?|signatures?|letters? of origin|proof of origin|signed (?:copy|copies)|"
    r"origin (?:evidence|letter|proof|documents?|paperwork))"
)
_QUALIFIED_PAPER = (
    r"(?:(?:a|an|the|our|this|that|any|such|new|revised|original|current|replacement|proper|"
    r"final|valid|currently|official|genuine|complete|verified|authori[sz]ed|notari[sz]ed|"
    r"certified|duly|digitally|electronically|wet|ink|signed|dated|stamped|sealed|"
    r"and|of|copy|supplier(?:['’]?s)?|manufacturer(?:['’]?s)?|producer(?:['’]?s)?|"
    r"uae|origin|preferential|country of origin)(?:,? |-)){0,9}"
    + _PAPER
)
_DOC_ACTION = (
    r"(?:issue|issued|sign|signed|obtain|obtained|receive|received|submit|submitted|"
    r"get|got|hold|possess|have|attach|attached|include|included|send|sent|supply|supplied|"
    r"provide|provided|produce|produced|verify|verified|confirm|confirmed|authenticate|authenticated)"
)
_DOC_DENIAL = re.compile(
    rf"\b(?:no(?: longer)?|never|without|missing|unsigned|pending|unverified|expired|unavailable|"
    rf"awaiting|waiting for|lack(?:ing)?|cannot (?:find|locate)|"
    rf"there (?:(?:is|are|was|were)n['’]t|(?:will not|won['’]t|cannot) be)|"
    rf"(?:cannot|can not|unable to|not able to|not|never|no longer|"
    rf"(?:do|does|did|have|has|had|wo|ca|could|would|will)n['’]t)"
    rf"(?: (?:yet|currently|actually|still|ever|just|be able to)){{0,2}} {_DOC_ACTION})"
    rf" {_QUALIFIED_PAPER}\b|"
    rf"\b{_PAPER}(?: of (?:uae )?origin)?"
    r"(?: (?:for|covering|from) (?:the |this |our )?(?:lot|shipment|supplier|factory|manufacturer|product))?"
    r"\s*[:,-]?\s*(?:(?:is|are|was|were|has|have|been|being|will|be|may|might|could|can|to|"
    r"actually|still|currently|yet|now|here|only|also|unfortunately) ){0,6}"
    r"(?:unavailable|unsigned|missing|unconfirmed|unverified|uncertain|unclear|incomplete|unissued|"
    r"unobtainable|expired|pending|awaiting|to follow|follow later|a draft|no longer (?:available|valid)|"
    r"(?:not|never|cannot|(?:is|are|was|were|has|have|wo|ca)n['’]t) "
    r"(?:(?:be|been|yet|currently|actually|available|duly|officially|properly|really) ){0,4}"
    r"(?:available|ready|valid|received|issued|provided|signed|attached|supplied|included|enclosed|"
    r"verified|confirmed|authenticated|genuine|ours|exist|located|obtained|sent|on file|in hand|"
    r"in (?:my|our|their) possession))\b|"
    r"\b(?:not|never|haven['’]t|hasn['’]t) (?:yet )?(?:signed|issued|authenticated) (?:it|this|that)\b"
)
_PAPER_AR = (
    r"(?:ال)?(?:اقرار(?:ا|ات)?|شهاد[ةه]|توقيع|اثبات (?:ال)?منشا|وثيق[ةه] (?:ال)?منشا|"
    r"مستند (?:ال)?منشا)"
)
_DOC_DENIAL_AR = re.compile(
    rf"\b[وف]?(?:(?:لا|ما|لم|لن) (?:يوجد|توجد|يتوفر|تتوفر|يتوافر|تتوافر|عندنا|لدينا|معنا|"
    rf"نملك|نمتلك|نحمل|نرفق|نقدم|نوقع|نصدر|نستلم|نتسلم|نحصل علي|يزودنا|يصدر|ترفق|يرفق)|"
    rf"(?:لم|لن) (?:يتم|نتمكن من)|لا (?:يمكننا|نستطيع|نقدر)|تعذر|يتعذر|دون|بدون|"
    rf"ليس(?:ت)? (?:لدينا|عندنا|معنا)|لسنا متاكدين من|بانتظار|في انتظار)"
    rf"(?: (?:لدينا|عندنا|معنا|حاليا|الان|لنا|حتي الان|اي|اصل|اصدار|توقيع|تقديم|ارفاق|ارسال|"
    rf"توفير|الحصول علي|التوقيع علي|نسخ[ةه]|موقع[ةه]?|من|صالحي[ةه]|هذا|هذه)){{0,6}} [بل]?{_PAPER_AR}\b|"
    rf"\b[وف]?{_PAPER_AR}(?: (?:ال)?(?:منشا|اصل|مورد|اماراتي[ةه]?|موقع[ةه]?|اصلي[ةه]?|"
    rf"معتمد[ةه]?|رسمي[ةه]?|مطلوب[ةه]?)){{0,4}}\s*[:،,-]?\s*"
    r"(?:(?:ما زال|لا يزال|لا تزال|ما زالت|حاليا|للاسف|هو|هي|الان|بعد|ما) ){0,3}"
    r"(?:غير (?:متوفر|متوافر|متاح|موقع|معتمد|صالح|موجود|صحيح|مؤكد|موكد|مرفق|جاهز|صادر|موثق)[ةه]?|"
    r"ليس[ت]? (?:متوفر|متوافر|متاح|موقع|موجود|مرفق|جاهز)[ةه]?ا?|"
    r"لم (?:يتم|يوقع|توقع|يصدر|تصدر|يرفق|ترفق|يصل|تصل|نوقع|نصدر|نرفق|نستلم)\w*|"
    r"لا (?:يوجد|توجد|يتوفر|تتوفر|نملكه|نملكها|يمكن)|قيد (?:الاصدار|التوقيع|المراجعة)|"
    r"مفقود[ةه]?|ناقص[ةه]?|مسود[ةه]|بلا توقيع|بدون توقيع)\b"
)


_OTHER_LOT = re.compile(
    r"\b(?:(?:different|other|unrelated|wrong|incorrect|previous|earlier|another) "
    r"(?:production |manufacturing )?(?:lot|batch|consignment|shipment)|"
    r"(?:lot|batch|shipment|consignment) (?:is |was |has been )?(?:different|changed|incorrect|wrong|substituted)|"
    r"(?:ال)?(?:دفع|شحن|تشغيل)[ةه] (?:اخر[يى]|مختلف[ةه]|سابق[ةه]|خاطئ[ةه])|"
    r"(?:غيرنا|تغيرت|استبدلنا) (?:رقم )?(?:ال)?(?:دفع|شحن|تشغيل)[ةه])\b"
)
# Inspect what follows a claim of production location instead of listing
# foreign countries. An unfamiliar place cannot validate a UAE declaration.
_PRODUCTION_PLACE = re.compile(
    r"(?<!\w)(?:originat(?:e|es|ed|ing) (?:in|from)|"
    r"(?:final )?(?:manufactur(?:e|ing)|production|assembly|fabrication|processing)"
    r" (?:(?:took|takes) place|occurred|occurs|was|is|happened|carried out|completed|done|performed) in|"
    r"(?:country|place|location|site) of (?:production|manufacturing|assembly|fabrication)|"
    r"(?:manufacturing|production|assembly) (?:location|site|country)|"
    r"(?:country of origin|origin) (?:was|will be|actually is)|"
    r"(?:بلد|دول[ةه]|مكان|موقع) (?:الصناع[ةه]|الانتاج|التصنيع|المنشا|التجميع)|"
    r"(?:اصل|منشا) (?:البضاع[ةه]|المنتج|العبو[ةه]|السلع[ةه]|هذه الشحن[ةه]|الشحن[ةه])|"
    r"(?:التصنيع|الانتاج|التجميع) (?:النهائي )?(?:تم |كان )?في)"
    r"(?!\w)\s*(?:(?:is|in|at|was|هو|هي|من|في)\s+)?[:=-]?\s*"
)
_UAE_PLACE = re.compile(
    r"(?:the )?(?:united arab emirates|u\.?a\.?e\.?|ae|(?:دول[ةه] )?الامارات(?: العربي[ةه] المتحد[ةه])?)"
    r"(?!\w)(?!\s*(?:/|or\b|and\b|او\b))"
)


def declaration_conflicts(raw, *, simulated=False):
    """Return only conflict tags, never text or a positive origin finding.

    The location check is for a request for UAE manufacture. Callers handling
    other countries should use only the document and lot conflict tags.
    """
    text = " ".join(normal(raw).split())
    if len(text) > 96_000:
        raise ValueError("Review one supplier document at a time.")
    if simulated:
        # Only a caller with a known exercise supplier may enable this.
        # Retain adjacent and duplicate warnings, even in the practice flow.
        text = text.replace("training document. no manufacturer has issued this quote.", " ", 1)
    problems = set()
    if _DOCUMENT_ISSUE.search(text) or _DOC_DENIAL.search(text) or _DOC_DENIAL_AR.search(text):
        problems.add("denial_or_uncertainty")
    if _OTHER_LOT.search(text):
        problems.add("wrong_lot")
    if any(not _UAE_PLACE.match(text, loc.end()) for loc in _PRODUCTION_PLACE.finditer(text)):
        problems.add("origin_conflict")
    return problems


def description(raw):
    text = normal(raw)
    for m, value in _ALIASES:
        text = m.sub(value, text)
    return text


_DIMENSION = re.compile(
    r"(?<![\w.,])([0-9]{1,10}(?:\.[0-9]{1,6})?)\s*"
    r"(ml|cl|l|lit(?:er|re)s?|مم|مل|لتر|سم|mm|cm|microns?|μm|fl oz)\b"
)
_SCALE = {
    "l": 1000,
    "liter": 1000,
    "liters": 1000,
    "litre": 1000,
    "litres": 1000,
    "لتر": 1000,
    "cl": 10,
    "ml": 1,
    "مل": 1,
    "مم": 1000,
    "mm": 1000,
    "cm": 10000,
    "سم": 10000,
    "micron": 1,
    "microns": 1,
    "μm": 1,
}
_LENGTH = {"مم", "mm", "cm", "سم", "micron", "microns", "μm"}


def _sizes(raw):
    sizes = {}
    for amount, unit in _DIMENSION.findall(raw):
        category = "length" if unit in _LENGTH else "volume"
        # Fluid ounces are not unambiguous across issuing countries.
        value = Decimal(amount) * _SCALE[unit] if unit in _SCALE else None
        sizes.setdefault(category, set()).add(value)
    return sizes


def _observed(patterns, text):
    for index, pattern in enumerate(patterns):
        for m in pattern.finditer(text):
            key = canonical_key(m[1])
            if not key:
                continue
            if index and not re.search(r"[0-9]", key):
                continue
            tail = text[m.end() : m.end() + 50].lstrip()
            if key.isdigit() and tail and tail.split(None, 1)[0].strip(".,;") in _NON_ID_WORDS:
                continue
            yield key


def _field(text, start):
    return _DELIMITER.split(text[start : start + 220], maxsplit=1)[0].strip(" '\"[]()«»")


def _numbers(text):
    return re.sub(r"\D", "", text)


def _name_matches(value, expected):
    for alias in expected:
        if not alias:
            continue
        if value == alias or (
            value.startswith(alias)
            and re.match(
                r"^(?:\s+-\s+|\s*[.,;،؛|\n(]|\s+(?:for|on|issued|manufactured|made|certifies|hereby|signed|origin|valid|ref|page|shipment|sku|بتاريخ|للشحنة|يقر|اقرار|صنع)\b)",
                value[len(alias) :],
            )
        ):
            return True
    return False


def _observations(shipment, line):
    for doc in shipment.get("supporting_docs", []):
        if doc.get("evidence_status") == "draft":
            continue
        for row in doc.get("observations", []):
            if row.get("line_id") == line and row.get("value"):
                yield row["property"], row["value"]


@dataclass(frozen=True)
class Subject:
    supplier: str
    names: tuple[str, ...]
    case: str
    shipment: str
    sku: str
    line: str
    goods: str
    hs: str
    lots: tuple[str, ...]

    def fingerprint(self):
        from cepa.ops_store import digest

        return digest(
            [
                self.supplier,
                self.names,
                self.case,
                self.shipment,
                self.sku,
                self.line,
                self.goods,
                self.hs,
                self.lots,
            ]
        )

    def names_party(self, raw):
        """An identified granting device cannot substitute for a named original."""
        text = normal(raw)
        for match in _NAME.finditer(text):
            if _name_matches(text[match.end():match.end()+300].strip(" '\"[]()«»"), self.names):
                return True
        return any(
            "supplier " + m[1] in self.names for m in _EXERCISE.finditer(text)
        ) or any(
            "المورد " + m[1] in self.names for m in _SAMPLE_AR.finditer(text)
        )

    def conflicts(self, raw, day: date, *, quotation=False):
        from cepa.negotiation_terms import _different_spec
        from cepa.suppliers import is_sample

        text = normal(raw)
        if len(text) > 96_000:
            raise ValueError("Review one supplier document at a time.")
        if quotation:
            from cepa.quotes import quote_declaration_status

            _, problems = quote_declaration_status(raw, simulated=is_sample(self.supplier))
        else:
            problems = declaration_conflicts(raw, simulated=is_sample(self.supplier))
        allowed = {
            "shipment": {self.shipment},
            "sku": {self.sku},
            "lot": set(self.lots),
            "case": {self.case},
            "material": {self.line},
        }
        for field, patterns in _REFERENCES.items():
            for value in _observed(patterns, text):
                if value not in allowed[field]:
                    problems.add(
                        {
                            "shipment": "wrong_shipment",
                            "sku": "wrong_sku",
                            "lot": "wrong_lot",
                            "case": "wrong_case",
                            "material": "wrong_material",
                        }[field]
                    )
                    break
        if any(canonical_key(v) != self.line for v in re.findall(r"(?<!\w)bom-[\w.-]+", text)):
            problems.add("wrong_material")
        for match in _NAME.finditer(text):
            name = text[match.end() : match.end() + 300].strip(" '\"[]()«»")
            if not _name_matches(name, self.names):
                problems.add("wrong_supplier")
                break
        if any("supplier " + m[1] not in self.names for m in _EXERCISE.finditer(text)):
            problems.add("wrong_supplier")
        if any("المورد " + m[1] not in self.names for m in _SAMPLE_AR.finditer(text)):
            problems.add("wrong_supplier")
        starts = set()
        for match in _START.finditer(text):
            window = text[match.end() : match.end() + 40]
            m = _ISO.match(window)
            if not m:
                # Ambiguous date formats cannot establish present coverage.
                if re.match(
                    r"(?:\d|jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec|today|tomorrow|next|future|غدا|لاحقا)",
                    window,
                ):
                    problems.add("unreadable_start")
                continue
            try:
                started = date(*map(int, m.groups()))
                if started > day:
                    problems.add("future_start")
                if not re.search(
                    r"(?:issue|signed|signature|manufactur|production|اصدار|توقيع|انتاج)", match[0]
                ):
                    starts.add(started)
            except ValueError:
                problems.add("unreadable_start")
        if len(starts) > 1:
            problems.add("multiple_start")
        if self.hs and any(
            not (self.hs.startswith(n) or n.startswith(self.hs)) for n in map(_numbers, _HS.findall(text))
        ):
            problems.add("wrong_classification")
        if self.goods:
            words = description(text)
            actual, wanted = _sizes(words), _sizes(self.goods)
            if _different_spec(words, {"quality": self.goods}) or any(
                actual[k] != wanted[k] for k in wanted.keys() & actual.keys()
            ):
                problems.add("spec")
            tokens = set(re.findall(r"\w{3,}", self.goods)) - {"the", "and", "for", "with", "ml", "mm"}
            for match in _GOODS.finditer(words):
                value = _field(words, match.end())
                if not value or (
                    self.line not in value and not tokens.intersection(re.findall(r"\w{3,}", value))
                ):
                    problems.add("unmatched_goods")
        return sorted(problems)


def subject(*, shipment, line, supplier, case=None, name=None, sku=None):
    from cepa.suppliers import is_sample, DIRECTORY_BY_ID

    row = next((x for x in shipment.get("bom_lines", []) if x["line_id"] == line), {})
    signed = tuple(_observations(shipment, line))
    # An exporter may have already bound the supplier lot to this input via
    # reviewed supporting facts. A second lot ID is never inferred from prose.
    lots = tuple(sorted({canonical_key(v) for k, v in signed if k == "lot"}))
    aliases = {canonical_key(supplier)}
    if name:
        aliases.add(canonical_key(name))
    if is_sample(supplier):
        suffix = supplier[-1].lower()
        aliases.update({"supplier " + suffix, "المورد " + suffix, "مورد " + suffix})
        # Local sample labels also use the standard Abjad list numbering.
        position = ord(suffix) - ord("a")
        letters = "ابجدهوزحطيكلمنسعفصقر"
        if 0 <= position < len(letters):
            aliases.update({"المورد " + letters[position], "مورد " + letters[position]})
    elif supplier in DIRECTORY_BY_ID:
        aliases.add(canonical_key(DIRECTORY_BY_ID[supplier].name))
    if not lots and shipment.get("shipment_id"):
        lots = (canonical_key(shipment["shipment_id"]),)
    return Subject(
        supplier,
        tuple(sorted(aliases)),
        canonical_key(case),
        canonical_key(shipment.get("shipment_id")),
        canonical_key(sku),
        canonical_key(line),
        description(row.get("description")),
        _numbers(str(row.get("hs_code") or "")),
        lots,
    )


def for_case(case, sid, *, db=None, owner=None):
    sku = None
    if db is not None and owner is not None:
        linked = db.execute(
            """SELECT p.sku FROM ob_product_cases l JOIN ob_products p
             ON p.owner=l.owner AND p.id=l.product WHERE l.owner=? AND l.case_id=?""",
            (owner, case["case_id"]),
        ).fetchone()
        sku = linked[0] if linked else None
    approved = case.get("selected_supplier") or {}
    split = len((case.get("latest_quote") or {}).get("supplier_ids", [])) > 1
    name = approved.get("name") if not split and approved.get("supplier_id") == sid else None
    return subject(
        shipment=case.get("shipment", {}),
        line=case["target_line_id"],
        supplier=sid,
        case=case["case_id"],
        name=name,
        sku=sku,
    )


_REASON = {
    "origin_conflict": ("conflicting manufacturing locations", "تعارض مكان التصنيع"),
    "denial_or_uncertainty": ("document status or authenticity", "حالة المستند أو صحته"),
    "wrong_supplier": ("issuer or named supplier", "جهة الإصدار أو المورّد المذكور"),
    "wrong_shipment": ("shipment reference", "مرجع الشحنة"),
    "wrong_lot": ("production lot", "دفعة الإنتاج"),
    "wrong_sku": ("product code", "رمز المنتج"),
    "wrong_case": ("case reference", "مرجع الملف"),
    "wrong_material": ("material identifier", "رمز المادة"),
    "spec": ("material or dimensions", "المادة أو الأبعاد"),
    "wrong_classification": ("material classification", "تصنيف المادة"),
    "unmatched_goods": ("covered goods", "السلع المشمولة"),
    "future_start": ("future effective or issue date", "تاريخ سريان أو إصدار مستقبلي"),
    "unreadable_start": ("unclear start date", "تاريخ بدء غير واضح"),
    "multiple_start": ("different start dates", "عدة تواريخ بدء"),
}


def explanation(conflicts):
    why = [words for k, words in _REASON.items() if k in conflicts]
    if not why:
        return None
    return (
        "Evidence conflict. Check "
        + " · ".join(pair[0] for pair in why)
        + ". Send one corrected original for the requested material.",
        "تعارض في الأدلة. تحقّق من "
        + " · ".join(pair[1] for pair in why)
        + ". أرسل مستندًا أصليًا مصححًا للمادة المطلوبة.",
    )


def negotiation_issues(conflicts):
    tags = set()
    if "origin_conflict" in conflicts:
        tags.add("origin_conflict")
    if "denial_or_uncertainty" in conflicts:
        tags.add("document_conflict")
    if "wrong_supplier" in conflicts:
        tags.add("identity")
    if {"wrong_material", "wrong_classification", "spec", "unmatched_goods"} & set(conflicts):
        tags.add("spec")
    if {"future_start", "unreadable_start", "multiple_start"} & set(conflicts):
        tags.add("validity")
    if {"wrong_case", "wrong_sku", "wrong_shipment", "wrong_lot"} & set(conflicts):
        tags.add("document_conflict")
    return sorted(tags)
