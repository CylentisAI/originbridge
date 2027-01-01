"""Translate a single explicit reviewer assumption to the structured trial contract.

No origin result is computed here. Values are taken only from the authorised
working copy and literal user input. The same Change validator and evaluator
handle both the form and conversation.
"""
from __future__ import annotations

from decimal import Decimal
import re

from cepa.origins import normalize_country
from cepa.review_entities import Reference


DECLARATION = re.compile(
    r"(?:declaration|affidavit|certificate|supplier proof|supporting proof|اقرار|تصريح|شهاد)"
)
EXPIRY = re.compile(
    r"(?:expir|validity|still valid|valid (?:to|through|until)|out of date|صلاحي|صالح[اةه]?\b|ساري|منتهي|انته|[يت]نتهي|انقض)"
)
INVOICE = re.compile(r"(?:invoice|فاتور)")
MATERIAL = re.compile(r"\b(?:component|material|input|ingredient|item|line)\b|ماد[ةه]|مكون|مدخل|بند")
_ALTERNATE = re.compile(
    r"\b(?:if|suppos\w*|assuming|assume|instead|re-?run|recalculat\w*|recompute|test|reclassif\w*|"
    r"substitute|change (?:the|this|that)|changing|use|using|model|switch to|replace|"
    r"(?:can|could) (?:we|you|i) (?:increase|decrease|raise|lower|reduce)|would losing|"
    r"would (?:the |this |it )?.{0,24}(?:qualify|pass)|impact of|effect of)\b|"
    r"\b(?:لو|اذا|افترض|نفترض|اعد|احسب|اختبر|عدل|تعديل|تغيير|بدلا|بناء علي|اعادة حساب|ما اثر|ما تاثير)\b"
)
_INDIRECT = re.compile(
    r"\b(?:(?:tell me|tell us|know|check|confirm|see|explain) if|"
    r"(?:may|can|could) (?:we|i) (?:still )?use (?=(?:this|the) (?:supplier(?:'s)? )?"
    r"(?:declaration|certificate) (?:up to|until|through|on|at)\b)|"
    r"(?:تقولي|تخبرني|توضح|قولي|اعرف|اريد معرفة|تاكد) اذا)\b"
)
_EXCLUDE = re.compile(
    r"\b(?:skip|exclude[ds]?|excluding|removed?|removing|omit|without|ignore|withdrawn|missing|lost|"
    r"disregard|disregarding|unavailable|losing|no (?:valid |supplier )?declaration)\b|"
    r"استبع|نستبعد|تجاهلنا|بدون|حذفنا|لا يوجد|لا نملك|من دون|سحبنا|غياب"
)
_REJECT = re.compile(
    r"\b(?:reject(?:ed|ing|s|ion)?|disallow(?:ed|ing)?|dismiss(?:ed|ing)?|invalidate|dispute[ds]?|"
    r"revoke|challenge|denied|deny|unverified|refuse|discount|decline|non[- ]?originating|"
    r"(?:not|no longer) (?:considered |counted as )?(?:originating|local|emirati)|"
    r"(?:doesn't|don't|didn't|does not|did not|do not|no longer) count as (?:local|originating))\b|"
    r"رفض|غير منشا|غير ذي منشا|لا نقبل|غير محلي|لم (?:تكن|يكن) محلي|لا (?:نحتسب|نعتمد)"
)
_DIRECT = re.compile(
    r"^(?:please )?(?:exclude|disallow|remove|reject|discount|ignore|disregard|omit|invalidate|"
    r"ارفض|استبعد|تجاهل|احذف)\b|"
    r"^(?:without|excluding|rejecting|بدون|من دون)\b"
)
_DOUBLE_NEGATION = re.compile(
    r"\b(?:not|never|don't|doesn't|didn't|won't|can't|no need to|no longer)\s+(?:be |to )?"
    r"(?:reject|remove|exclude|disregard|ignore|dispute|refuse|deny|withdraw|disallow|revoke|invalidate|"
    r"change|use|recalculate|reclassify|assume|non[- ]?originating)|"
    r"\b(?:refus\w*|reject\w*|dismiss\w*|disput\w*|den(?:y|ying|ied)|declin\w*|"
    r"(?:do not|don't|never) (?:consider|count|treat|classify))\b[^?؟]*\bnon[- ]?originating\b|"
    r"\b(?:لا|لم|لن|ما|عدم) (?:يتم |يحدث |نقم ب)?(?:[نيتا](?:رفض|ستبعد|غير|عدل|حتسب|سحب|لغ|تجاهل)|"
    r"رفض|استبعاد|سحب|الغاء|تغيير|تجاهل)|"
    r"(?:رفض|لا نعتمد|لا نحتسب|لا نقبل)[^?؟]*غير (?:محلي|(?:ذي )?منشا)"
)
# The authorised invoice variation uses one recorded FOB fact. An Incoterm
# conversion, a currency conversion or a replacement valuation needs the
# missing commercial terms, even if the question also mentions FOB.
_OTHER_BASIS = re.compile(
    r"\b(?:cif|cip|cpt|cfr|cnf|fas|fca|dap|ddp|dpu|ddu|dat|c\s*&\s*f|"
    r"freight|insurance|landed cost|delivered duty|سيف|تكلف[ةه] الشحن|الشحن والتامين|التامين)\b"
)
_FOREIGN_MONEY = re.compile(
    r"[$€£¥₹]|\b(?:usd|eur|gbp|inr|sar|jod|omr|qar|cad|aud|rmb|cny|jpy|"
    r"dollars?|euros?|pounds?|rupees?|riyals?|yen|yuan|دولار|يورو|ريال|دينار|جنيه|روبي[ةه])\b"
)
_OTHER_FILE = re.compile(
    r"letter of credit|packing list|bill of lading|manufacturer'?s draft|قائمه التعبئه|بوليص"
)
_MIXED = re.compile(
    r"\b(?:alternatively|either|or|also|as well as|plus|and then|او|ايضا)\b|"
    r"['“”«»\"](?:re-?run|assume|if|لو|اذا)\b|"
    r"\b(?:and|then|but)\s+(?:(?:we|i|it|they|the|its|also)\s+)?(?:"
    r"(?:is|are|was|were) from|alter\w*|adjust\w*|chang\w*|increas\w*|decreas\w*|reduc\w*|"
    r"reclassif\w*|mov\w*|replac\w*|assum\w*|ignor\w*|exclud\w*|reject\w*|withdraw\w*|"
    r"remove\w*|charg\w*|delay\w*|ship\w*|pay|hs|fob|exw|quantity|price|cost|origin)\b|"
    r"\bو(?:نغير|غير|نعدل|عدل|نرفع|نخفض|نستبدل|نستبعد|نرفض|نستورد|نعيد تصنيف|نؤجل)"
)
ISO_DAY = re.compile(r"(?<!\w)\d{4}-\d\d-\d\d(?!\w)")
_HS = re.compile(r"(?<![\w.,/-])\d{4}(?:\.?\d{2}){1,4}(?![\w/-]|\.\d|,\d)")
_TARIFF = re.compile(r"\bhs\b|tariff|commodity code|classif|تصنيف|البند الجمركي|الرمز")
_PRODUCT = re.compile(r"\b(?:finished good|product|exported item)\b|المنتج (?:النهائي|التام)")
_COUNTRY = re.compile(
    r"\b(?:originat(?:es?|ing|ed) (?:from|in)|(?:made|produced|manufactured) in|"
    r"came from|comes? from|imported from|[a-z.]+-origin|origin (?:is|were|was|to|becomes)|"
    r"chinese|french|german)\b|(?:صنع|صنعت|مصنوع[ةه]?|مصنع[ةه]?|انتجت|انتاجه) في|"
    r"(?:مستورد[ةه]?|استوردناها|استوردناه) من|منشا(?:ه|ها)? (?:من|هو|الصين|الهند)|صيني[ةه]?"
)
_ADJECTIVES = {"chinese": "china", "french": "france", "german": "germany", "صيني": "الصين", "صينية": "الصين"}
_LOGISTICS = re.compile(
    r"\b(?:invoice[ds]?|office|signed|certified|seller|supplier|warehouse|depot|port|routed|"
    r"dispatch\w*|ship(?:ped|ping|s)|transit|sold|loaded|sourced|delivered|packaged)\b|"
    r"شحن|توقيع|ميناء|مخزن|تخزين|مور[دّ]|مستودع"
)
_CURRENCY = r"(?:aed|dirhams?|درهم|دراهم|د\.ا\.?)"
_NUMBER = r"(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d{1,2})?"
_AMOUNT = re.compile(
    rf"(?<![\w.,+-])(?:{_CURRENCY}\s*({_NUMBER})|({_NUMBER})\s*{_CURRENCY})(?![\w/-]|[.,]\d)"
)
_PCT = re.compile(r"(?<![\w.,+-])(\d{1,3}(?:\.\d{1,2})?)\s*(?:%|٪|percent\b|بالمئة|بالمائة)")
_BASES = {
    "fob_value": re.compile(r"\bfob\b|فوب|تسليم ظهر السفين[هة]"),
    "customs_value": re.compile(r"\bcustoms (?:value|basis|amount|valuation)|القيم[هة] الجمركي[هة]"),
    "ex_works_value": re.compile(r"ex[ -]?works|\bexw\b|باب المصنع|ارض المصنع"),
}
_UP = re.compile(
    r"\b(?:higher|more|extra|raise[ds]?|add|up|increas\w*|ris(?:e|es|ing)|rose|goes up)\b|زاد|ارتفع|زيادة|اعلي|غلي"
)
_DOWN = re.compile(
    r"\b(?:lower|less|cheaper|reduce[ds]?|decreas\w*|subtract|down|fall\w*|fell|drop\w*)\b|خفض|انخفض|نقص|اقل|ارخص"
)
_BY = re.compile(r"\b(?:by|add|subtract|extra|more|less|higher|lower|cheaper)\b|بمقدار|بنسبة|زياد[هة] قدرها")
_TO = re.compile(r"\b(?:to|at|الي)\s*$")


def hypothetical(text: str) -> bool:
    return bool(_ALTERNATE.search(_INDIRECT.sub("", text)) or _DIRECT.search(text))


def _money(text: str, target: Reference, data: dict):
    amounts = list(_AMOUNT.finditer(text))
    percent = list(_PCT.finditer(text))
    if len(amounts) + len(percent) != 1:
        return {"clarify": "amount"}
    matched = (amounts or percent)[0]
    prefix = text[: matched.start()]
    if (
        re.search(r"\d|[%٪]", prefix + text[matched.end() :])
        or re.search(r"[+-]\s*$", prefix)
        or re.search(
            r"\b(?:at (?:least|most)|under|over|around|approximately|between|حوالي|علي الاقل)\b", prefix
        )
        or re.match(r"\s*(?:k|m|million|thousand|per|each|الف|مليون|للوحدة)\b", text[matched.end() :])
    ):
        return {"clarify": "amount"}
    targets = [key for key, marker in _BASES.items() if marker.search(text)]
    if targets and (len(targets) > 1 or target.explicit):
        return {"clarify": "amount"}
    if targets:
        change = {"kind": targets[0]}
        old = data["calculation"]["costs"].get(targets[0] + "_aed")
    elif target.row and (target.explicit or MATERIAL.search(text)):
        if target.unidentified:
            return {"clarify": "material"}
        change = {"kind": "material_value", "line_id": target.row["line_id"]}
        old = (target.lot or target.row)["cost_aed"]
    else:
        return {"clarify": "amount"}
    value = Decimal(next(v for v in matched.groups() if v).replace(",", ""))
    up, down = bool(_UP.search(text)), bool(_DOWN.search(text))
    to = bool(_TO.search(prefix))
    if (percent or up or down) and not to:
        if up == down or old is None or (not percent and not _BY.search(text)):
            return {"clarify": "amount"}
        prior = Decimal(str(old))
        if percent:
            value = prior * value / 100
        value = prior + value if up else prior - value
    else:
        if percent or (up and down):
            return {"clarify": "amount"}
        if old is not None:
            signed = Decimal(str(old))
            if (up and value <= signed) or (down and value >= signed):
                return {"clarify": "amount"}
    if not Decimal("0.01") <= value <= Decimal("10000000000000") or value != value.quantize(Decimal(".01")):
        return {"clarify": "amount"}
    return {**change, "value_aed": float(value)}


def _invoice(text, data):
    docs = [d for d in data.get("documents", []) if d["doc_type"] == "commercial_invoice"]
    named = [
        d for d in docs if re.search(r"(?<![\w/-])" + re.escape(d["doc_id"].casefold()) + r"(?![\w/-])", text)
    ]
    if named:
        docs = named
    if len(docs) != 1:
        return {"clarify": "invoice"}
    remainder = text.replace(docs[0]["doc_id"].casefold(), " ")
    if _BASES["ex_works_value"].search(remainder) or _BASES["customs_value"].search(remainder):
        return {"clarify": "invoice"}
    if re.search(
        r"\d|[%٪]|\binv[-/]|(?:supplier(?:'s)?|draft|new|revised|other|unseen|unauthorised) invoice|"
        r"invoice (?:from [^?]+|#|of the supplier)|فاتورة المورد|مسودة|فاتورة جديدة|فاتورة معدلة",
        remainder,
    ):
        return {"clarify": "invoice"}
    return {"kind": "invoice_value", "doc_id": docs[0]["doc_id"]}


def variation(text: str, target: Reference, data: dict):
    if not hypothetical(text):
        return None
    prompt = target.remainder
    line = target.row["line_id"] if target.row else None
    if any(pattern.search(prompt) for pattern in (
        _MIXED, _DOUBLE_NEGATION, _OTHER_FILE, _OTHER_BASIS, _FOREIGN_MONEY
    )):
        return {"clarify": "variation"}
    expiry = EXPIRY.search(prompt)
    drop = _REJECT.search(prompt) or _EXCLUDE.search(prompt)
    invoice = INVOICE.search(prompt)
    place = re.sub(r"\b(?:" + "|".join(_ADJECTIVES) + r")\b", lambda m: _ADJECTIVES[m[0]], prompt)
    code = normalize_country(place.strip("?؟ ."), free_text=True)
    place_reference = _COUNTRY.search(prompt) or (code and re.search(r"\bمن\b|منشا", prompt))
    if place_reference and drop:
        return {"clarify": "variation"}
    country = place_reference and not re.search(r"\bnon[- ]origin", prompt) and (code or not drop)
    hs = _TARIFF.search(prompt) and _HS.search(prompt)
    amount = _AMOUNT.search(prompt) or _PCT.search(prompt)
    if sum(bool(x) for x in (expiry, drop, invoice, country, hs, amount)) > 1:
        return {"clarify": "variation"}
    if invoice:
        if target.explicit or DECLARATION.search(prompt):
            return {"clarify": "invoice"}
        return _invoice(prompt, data)
    if amount:
        return _money(prompt, target, data)
    if hs:
        if re.search(r"\d", prompt[: hs.start()] + prompt[hs.end() :]) or (
            _PRODUCT.search(prompt) and target.explicit
        ):
            return {"clarify": "variation"}
        if target.explicit or MATERIAL.search(prompt):
            return {"kind": "material_hs", "line_id": line, "hs": hs[0]}
        return {"kind": "product_hs", "hs": hs[0]}
    if not line:
        return {"clarify": "material"}
    if country:
        if (
            not code
            or _LOGISTICS.search(prompt)
            or re.search(r"\d", prompt)
            or (not target.explicit and (not MATERIAL.search(prompt) or target.unidentified))
        ):
            return {"clarify": "country"}
        return {"kind": "non_origin_country", "line_id": line, "country": code}
    if target.unidentified:
        return {"clarify": "material"}
    if expiry:
        dates = ISO_DAY.findall(prompt)
        if len(dates) == 1 and not re.search(r"\d", ISO_DAY.sub("", prompt)):
            return {"kind": "declaration_expiry", "line_id": line, "expires": dates[0]}
        return {"clarify": "date"}
    if drop and not re.search(r"\d|[%٪]", prompt):
        return {
            "kind": "exclude_declaration" if DECLARATION.search(prompt) else "reject_origin",
            "line_id": line,
        }
    return {"clarify": "variation"}
