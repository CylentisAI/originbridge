"""A conflicting statement anywhere in the supplied text blocks reliance.

Scanning is a conservative warning, never an authentication of an issuer.
These rules can withhold amounts. They cannot assert a positive fact, infer
a refund, post an adjustment or grant a certificate.
"""
from __future__ import annotations

import re
import unicodedata
from bisect import bisect_right

_LIABILITY = {
    "projection": (
        "This appears to be a scenario or forecast. Obtain final transaction records and an entry-specific comparison.",
        "يبدو المستند سيناريو أو توقعًا. اطلب سجلات المعاملة النهائية ومقارنة تخص قيد الاستيراد.",
    ),
    "authenticity": (
        "The statement questions the authenticity or validity of the record. Resolve this with the issuer.",
        "يشير النص إلى مشكلة في صحة المستند أو صلاحيته. تحقّق منها مع الجهة المصدرة.",
    ),
    "withdrawn": (
        "The source indicates cancellation, withdrawal or invalidity. Obtain the operative record.",
        "يشير المستند إلى إلغاء أو سحب أو بطلان. اطلب المستند الساري.",
    ),
    "unfinished": (
        "The source appears provisional or unsigned. Obtain a final statement before confirming any amount.",
        "يبدو المستند مبدئيًا أو غير موقّع. اطلب مستندًا نهائيًا قبل تأكيد أي مبلغ.",
    ),
    "settlement": (
        "Payment is unresolved or reversed. Obtain final proof of net settlement or a zero-duty release.",
        "السداد معلّق أو معكوس. اطلب إثباتًا نهائيًا لصافي التسوية أو إفراجًا برسم صفري.",
    ),
    "credit": (
        "A refund or credit could change the total. Confirm the corrected assessment and final net payment.",
        "قد يغيّر رد المبلغ أو الإشعار الدائن الإجمالي. تحقّق من التقييم المصحح وصافي السداد النهائي.",
    ),
    "certificate": (
        "This source does not establish issuance. Check the issuer’s final decision.",
        "لا يثبت هذا المستند صدور الشهادة. تحقّق من القرار النهائي للجهة المصدرة.",
    ),
    "delivery": (
        "The source questions dispatch or delivery. Obtain the final record for this lot.",
        "هناك تعارض بشأن الشحن أو التسليم. اطلب السجل النهائي لهذه الدفعة.",
    ),
    "decision": (
        "The source conflicts with the preference decision. Check the latest assessment or refusal.",
        "يتعارض المستند مع قرار التفضيل. راجع أحدث تقييم أو قرار رفض.",
    ),
    "claim": (
        "This record contradicts the reported preference claim. Obtain a consistent import declaration.",
        "يتعارض هذا المستند مع حالة طلب التفضيل. اطلب بيان استيراد متّسقًا.",
    ),
    "scope": (
        "The record disputes the shipment or the scope of the reported figures. Obtain a corrected record.",
        "هناك اعتراض على الشحنة أو نطاق الأرقام المصرّح بها. اطلب مستندًا مصححًا.",
    ),
}
_MARKS = re.compile(r"[\u0640\u064b-\u065f\u0670\u200b-\u200f\u202a-\u202e\u2060-\u2069\ufeff]")
_VARIANTS = str.maketrans("أآإٱى’", "ااااي'")


# A fact can be split over two lines or a page break. Preserve the original
# page/line coordinates for inspection. No content is returned to a third party.
def _normalise(line):
    value = unicodedata.normalize("NFKC", line).casefold().translate(_VARIANTS)
    value = _MARKS.sub("", value).replace("n't", " not")
    return " ".join(re.sub(r"[^\w]+", " ", value).split())


def _rule(pattern):
    return re.compile(r"(?<!\w)(?:" + pattern + r")(?!\w)")


_WITHDRAWN = _rule(
    r"void(?:ed)?|invalid(?:ated)?|not valid|revoked|cancelled|canceled|rescinded|withdrawn|annulled|"
    r"superseded|obsolete|ineffective|no longer (?:valid|current|in force)|disregard (?:this|the) (?:receipt|record|assessment)|"
    r"(?:cancel|revoke|withdraw) (?:this|the) (?:invoice|certificate|assessment|receipt)|"
    r"ملغ[اةي]|ملغاه|باطل[ة]?|غير صالح[ة]?|مسحوب[ة]?|ابطال|(?:تم |جر[ي] )?(?:الغاء|سحب|الغي|الغيت|سحبت|ابطلت)"
)
_FORECAST = _rule(
    r"non ?binding|no legal effect|what if|hypothetical (?:only|example|scenario|projection|payment|amounts?)|"
    r"(?:modelled|modeled|illustrative|forecast|projected|estimated|indicative|assumed) "
    r"(?:net |actual )?(?:amounts?|figures?|payment|settlement|assessment|invoice|duty paid|cash flow)|"
    r"(?:scenario|forecast|projection|illustration|estimate|example|simulation|training|planning|sample|proposal)"
    r"(?: purposes?| use)? only|not (?:an? )?(?:actual|receipt|evidence of (?:payment|receipt)|proof of payment)|"
    r"غير ملزم[ةه]?|بلا اثر قانوني|ل(?:لتدريب|لتوضيح|لتخطيط|لمثال) فقط|"
    r"(?:ال)?(?:توقع|تقدير|افتراض|محاكا[ةه]|سيناريو|مثال|تقديري[ةه]?|افتراضي[ةه]?) فقط|"
    r"(?:ال)?(?:مبلغ|ارقام|مبالغ|قيم[ةه]|دفع[ةه]|فاتور[ةه]) (?:ال)?(?:تقديري|افتراضي|متوقع)[ةه]?|"
    r"(?:ليس|ليست) (?:اثباتا? (?:للدفع|للسداد)|ايصالا?|دفع[ةه]? فعلي[ةه]?)"
)
_SIMULATED = _rule(
    r"demonstration data|fictional (?:activity|evidence|data|record|document|invoice|payment)|"
    r"(?:simulated|synthetic|fictitious|mock|test) (?:entry|evidence|transaction|payment|receipt|assessment)|"
    r"training example|بيانات (?:افتراضي[ةه]|تجريبي[ةه])|مستند تجريبي|محاكا[ةه]"
)
_PROVISIONAL = _rule(
    r"draft|preliminary|pro forma|proforma|provisional|unconfirmed|not (?:a |the )?final|"
    r"pending (?:bank |final |issuer |further |official |customs )?(?:review|clearance|payment|approval|"
    r"validation|verification|confirmation|signature|issuance|processing)|"
    r"(?:signature|authorisation|authorization|approval|assessment|clearance) (?:pending|missing|required|outstanding)|"
    r"status (?:pending|on hold|provisional|incomplete)|unsigned|not (?:yet )?(?:signed|approved|confirmed|authori[sz]ed)|subject to (?:a |further |final )?"
    r"(?:assessment|approval|verification|review|confirmation)|for (?:review|discussion|information) only|"
    r"awaiting (?:clearance|approval|signature|verification)|(?:not|never) (?:been )?finali[sz]ed|"
    r"مسود[ةه]|غير (?:معتمد[ة]?|نهائي[ة]?|موقع[ة]?|مؤكد[ة]?|موكد[ة]?)|مبدئي[ة]?|اولية|"
    r"بانتظار (?:الموافقة|الاعتماد|التوقيع|التصديق)|قيد (?:المراجعة|التدقيق|الاعتماد)|"
    r"(?:لم يتم|لم يجر) (?:التوقيع|الاعتماد|التصديق)"
)
_UNSETTLED = _rule(
    r"not (?:been |yet )?(?:debited|credited)|unpaid|unsettled|reversed|chargeback|bounced|dishonou?red|not (?:yet |been |fully )?(?:paid|settled|collected|received|remitted)|"
    r"(?:payment|transfer|settlement|deposit|refund|collection|remittance|release|transaction|funds|debit|duty|receipt|cheque) "
    r"(?:(?:has|is|was|are|were|been|still|being|currently|later|subsequently|partially|now|bank|status|in|on) ){0,5}"
    r"(?:not received|unsuccessful|failed|returned|refused|declined|disputed|rejected|pending|reversed|reversal|"
    r"incomplete|outstanding|process|progress|on hold|hold|awaiting|blocked|withheld|due|under review)|"
    r"(?:partial|failed|unsuccessful|declined|pending|rejected|disputed|reversed|returned) (?:payment|transfer|transaction|settlement)|"
    r"(?:no|without) (?:final |actual )?(?:payment|funds|money|transfer)(?: (?:has |have |was |were |been ){0,3}(?:made|received|recorded))?|"
    r"no (?:duty |tax )?(?:was |has been )?(?:paid|received|collected)|payment (?:did not|never) (?:clear|go through)|"
    r"(?:payment|duty|funds) (?:has|have) (?:not|never) (?:yet )?(?:been )?(?:received|settled|cleared|debited|paid)|"
    r"awaiting (?:payment|settlement|(?:bank )?confirmation)|(?:balance|amount|sum) (?:still )?(?:outstanding|unpaid|overdue)|"
    r"غير (?:مدفوع|مسدد|محصل)[ة]?|(?:لم يتم|لم يجر|لم نستلم|لم نسدد|لم نسدد بعد) (?:السداد|الدفع|التحويل|استلام|دفع|سداد|المبلغ|الرسم)|"
    r"(?:فشل|رفض|عكس|تعليق|ارتجاع) (?:عملية )?(?:الدفع|السداد|التحويل|القيد|الشيك|المبلغ)|"
    r"(?:عملية )?(?:الدفع|السداد|التحويل|الشيك|الدفعة) (?:غير نهائي|فشل|فشلت|فاشل|مرفوض|معلق|معلق[ة]?|مرتجع|قيد|معكوس)[ة]?"
)
_CREDIT = _rule(
    r"refund(?:ed|ing|s)?|credit (?:memo|note)|reimbursed|money (?:returned|back)|"
    r"(?:و?استرداد|استرد|استرجاع|استعيد|ارجاع|اعادة|رد) (?:كامل |جزء من )?(?:الرسم|الرسوم|الدفعة|المبلغ|المبالغ)|"
    r"اشعار (?:دائن|خصم)"
)
_CERTIFICATE = _rule(
    r"refused|denied|declined|rejected|non issuance|never (?:been )?issued|not (?:yet )?(?:been )?(?:issued|granted)|no certificate|"
    r"(?:certificate|issuance|application) (?:pending|failed|unsuccessful|on hold)|"
    r"رفض(?:ت)? (?:اصدار |طلب )?(?:الشهادة|شهادة|الطلب)|لم (?:تصدر|تمنح|يصدر|يتم اصدار)|"
    r"(?:شهادة|الشهادة|الطلب) (?:مرفوض[ة]?|قيد|غير صادر[ة]?)"
)
_DELIVERY = _rule(
    r"(?:not |never )(?:yet |been |fully )?(?:delivered|shipped|dispatched|sent|exported|received)|"
    r"(?:delivery|shipment|dispatch|export|order) (?:was |is |has been )?(?:pending|refused|rejected|failed|incomplete|returned|on hold)|"
    r"(?:did not|failed to|unable to|yet to) (?:dispatch|ship|deliver)|not (?:yet )?arrived|"
    r"undelivered|returned to sender|did not arrive|partial (?:delivery|dispatch)|"
    r"لم (?:يتم |يكتمل )?(?:التسليم|التصدير|الشحن|تسليم|شحن|ترسل|تصل|تشحن)|لم نستلم (?:الشحنة|البضاعة)|"
    r"(?:تعذر|فشل) (?:الشحن|التسليم)|غير (?:مشحون|مسلم)[ة]?"
)
_REFUSAL = _rule(
    r"(?:preference|preferential treatment|claim|application|relief|request|preferential status|tariff claim)"
    r" (?:was |has been |is |now |subsequently )?(?:rejected|declined|refused|denied|disallowed|not granted|not accepted|failed)|"
    r"(?:rejected|denied|refused|declined|disallowed|rejection of|denial of|refusal of|failed to grant) "
    r"(?:(?:this|the|our|any|requested|cepa|tariff|preferential|trade|application for|claim for) ){0,4}"
    r"(?:preference|treatment|relief|tariff claim|preference claim|origin claim)|"
    r"(?:preference|claim|preferential treatment) (?:has |was |is )?(?:not|never) (?:been )?(?:granted|approved|accepted|applied)|"
    r"(?:no|without any) preference (?:was |has been )?(?:granted|accepted|applied)|"
    r"(?:رفض|رفضت|عدم قبول|لم يمنح|لم يتم منح|لم يقبل) (?:طلب )?(?:التفضيل|المعاملة التفضيلية|الطلب)|"
    r"(?:التفضيل|الطلب) (?:مرفوض|غير ممنوح)"
)
_ACCEPTED = _rule(
    r"(?:preference|preferential treatment|claim|relief) (?:was |is |has been |now )?(?:granted|accepted|approved)|"
    r"(?:granted|accepted|approved) (?:this |our |the |cepa ){0,3}(?:preference|preferential treatment)|"
    r"(?:منح|قبول|تم قبول) (?:طلب )?التفضيل"
)
_UNCLAIMED = _rule(
    r"no (?:tariff )?preference (?:was |has been )?(?:claimed|requested|sought)|"
    r"(?:never|did not) (?:claim|request) (?:a |the |tariff )?preference|"
    r"preference (?:was |has )?not (?:been )?(?:claimed|requested)|"
    r"لم (?:يتم |يجر )?(?:طلب|نطلب) (?:التفضيل|المعاملة التفضيلية)"
)
_CLAIMED = _rule(
    r"(?:we |they |importer |buyer )(?:have |has )?(?:claimed|requested) (?:a |the |tariff )?preference|"
    r"preference (?:was|has been|is) (?:claimed|requested)|(?:قدمنا|قدم المستورد|جري|تم) طلب التفضيل"
)
_DISPUTE = _rule(
    r"in dispute|disputed|under investigation|different shipment|wrong (?:entry|shipment|lot|consignment)|"
    r"not (?:for |the )?(?:this |same )?(?:shipment|lot|consignment|entry)|"
    r"(?:شحنة|دفعة) (?:مختلفة|اخري)|محل (?:اعتراض|نزاع)|متنازع عليه[ا]?"
)
_ALLOW = re.compile(
    r"\b(?:no (?:refund|credit note|chargeback) (?:is |was |has been )?(?:issued|required|due|pending|made|given)|"
    r"non refundable|no (?:payment|funds) (?:due|required)|(?:no|without) (?:any )?outstanding balance|"
    r"لا يوجد استرداد)\b"
)
_NEGATIVE_LABEL = re.compile(
    r"(?:preference (?:rejected|granted|accepted) (?:no|false)|claim refused (?:no|false)|"
    r"(?:رفض|منح) التفضيل لا)"
)


def _checks(kind, facts):
    yield "withdrawn", _WITHDRAWN
    yield "unfinished", _PROVISIONAL
    yield "projection", _FORECAST
    yield "scope", _DISPUTE
    if kind in {"payment", "settlement", "adjustment", "buyer"}:
        yield "settlement", _UNSETTLED
    if kind in {"payment", "settlement", "supplier", "invoice", "buyer", "freight"}:
        yield "credit", _CREDIT
    if kind == "certificate":
        yield "certificate", _CERTIFICATE
    if kind in {"supplier", "export"}:
        yield "delivery", _DELIVERY
    if kind == "import":
        claimed = facts.get("claimed", {}).get("amount")
        yield "claim", _CLAIMED if claimed is False else _UNCLAIMED
    if kind in {"assessment", "adjustment", "rejection"}:
        decision = facts.get("granted", {}).get("amount")
        if decision is not False and kind != "rejection":
            yield "decision", _REFUSAL
        if decision is False or kind == "rejection":
            yield "decision", _ACCEPTED


def _passage(pages):
    chunks, indices, locations = [], [], []
    size = 0
    for page, content in enumerate(pages, 1):
        for number, original in enumerate(content.splitlines(), 1):
            line = _normalise(original)
            if not line or _NEGATIVE_LABEL.fullmatch(line):
                continue
            locations.append((page, number))
            indices.append(size)
            chunks.append(_ALLOW.sub(lambda m: " " * len(m[0]), line))
            size += len(line) + 1
    return chunks, indices, locations


def simulation_marker(pages):
    chunks, indices, locations = _passage(pages)
    if match := _SIMULATED.search(" ".join(chunks)):
        page, line = locations[bisect_right(indices, match.start()) - 1]
        return {"key": "source_projection", "text": _LIABILITY["projection"], "page": page, "line": line}
    return None


def screen(kind, pages, facts=None):
    chunks, indices, locations = _passage(pages)
    body = " ".join(chunks)
    for code, rule in _checks(kind, facts or {}):
        # A refusal like “no preference was granted” contains the
        # affirmative phrase. Exclude just that negated span from this
        # test, retaining every later statement and the original offsets.
        negation = {_CLAIMED: _UNCLAIMED, _ACCEPTED: _REFUSAL}.get(rule)
        content = negation.sub(lambda m: " " * len(m[0]), body) if negation else body
        match = rule.search(content)
        if match:
            page, line = locations[bisect_right(indices, match.start()) - 1]
            return {"key": "source_" + code, "text": _LIABILITY[code], "page": page, "line": line}
    # Reuse the declaration reader for explicit authenticity and lot
    # problems only. A foreign supplier need not manufacture in the UAE.
    from cepa.evidence_scope import declaration_conflicts
    if len(body) > 96_000:
        return {"key": "source_scope", "text": _LIABILITY["scope"], "page": 1, "line": 1}
    flags = declaration_conflicts(body) & {"denial_or_uncertainty", "wrong_lot"}
    if flags:
        key = "scope" if "wrong_lot" in flags else "authenticity"
        point = 0
        for index, chunk in enumerate(chunks):
            if declaration_conflicts(chunk) & flags:
                point = index
                break
            if index and declaration_conflicts(chunks[index-1] + " " + chunk) & flags:
                point = index - 1
                break
        page, line = locations[point]
        return {"key": "source_" + key, "text": _LIABILITY[key], "page": page, "line": line}
    return None


def issue(doc):
    if flag := doc.get("source_conflict"):
        ref = doc["id"][-6:]
        page, line = flag["page"], flag["line"]
        return {
            "key": flag["key"],
            "text": [
                f"{ref} · p{page} line {line}. {flag['text'][0]}",
                f"{ref} · ص{page} سطر {line}. {flag['text'][1]}",
            ],
        }
    return None
