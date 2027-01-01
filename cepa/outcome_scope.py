"""Checks on the actual consignment behind a customs comparison.

An exporter can explain a missing reference. That explanation never resolves
an explicit conflict. Entry identifiers belong to one customs record, while
the import declaration, payment, and broker each have their own document ID.
Keep exact source locations for both sides of a dispute. No identifier, date,
classification, rate, or amount is inferred from an unlabelled document.
"""
from __future__ import annotations

from datetime import date
import re

from cepa.evidence_scope import normal


_CUSTOMS = frozenset({"import", "assessment", "payment", "broker", "adjustment", "rejection"})
PAYMENT_ROLES = frozenset({"payment", "adjustment", "settlement"})
_CASH_EVENTS = frozenset({"transfer", "payment_event", "payment_receipt"})
_ENTRY = (
    r"(?:import (?:entry|declaration)|customs (?:entry|declaration)|bill of entry|entry|"
    r"(?:ال)?(?:قيد|بيان)(?: الجمركي| الاستيراد| الوارد)|بيان استيراد)"
)
_REF = r"(?:\s+(?:id|ref(?:erence)?|number|no\.?|code))?"
_ID = re.compile(r"[\w./-]{1,120}")
_FIELDS = (
    ("transfer", r"(?:(?:bank |wire |funds? |payment |swift )?(?:transaction|transfer|remittance)"
                 r"(?: (?:id|reference|ref|number|no\.?|code|identifier))?|utr(?: number)?|uetr|"
                 r"bank (?:reference|ref)|(?:رقم|مرجع|معرف) (?:ال)?(?:تحويل|حوال[ةه]|عملي[ةه]|معامل[ةه])"
                 r"(?: (?:البنكي[ةه]?|المصرفي[ةه]?|الدفع))?)"),
    ("payment_event", r"(?:payment|settlement|duty payment)(?: event)? (?:id|reference|ref|number|no\.?|code)|"
                      r"(?:رقم|مرجع|معرف) (?:ال)?(?:دفع|دفع[ةه]|سداد|تسوي[ةه])"),
    ("payment_receipt", r"(?:(?:duty |payment |bank |customs )?receipt (?:id|reference|ref|number|no\.?|code)|"
                        r"(?:رقم|مرجع|معرف) (?:ال)?(?:ايصال|سند)(?: (?:الدفع|السداد))?)"),
    ("product_version", r"(?:product )?passport (?:version|edition)|(?:نسخ[ةه]|اصدار) جواز المنتج"),
    ("passport", rf"(?:product passport|originbridge passport){_REF}|(?:رقم |مرجع )?جواز المنتج"),
    ("sku", r"(?:(?:finished (?:goods|product)|product|shipment|export) )?sku|رمز (?:ال)?منتج(?: النهائي)?"),
    ("shipment", rf"(?:shipment|consignment){_REF}|(?:رقم |مرجع )?(?:ال)?شحن[ةه]"),
    ("case", rf"(?:case|originbridge case){_REF}|(?:رقم |مرجع )?(?:ال)?ملف"),
    ("destination", r"(?:country of (?:destination|import(?:ation)?)|(?:final )?destination(?: country)?|"
                    r"import(?:ing)? country|(?:دول[ةه]|بلد) (?:الوجه[ةه]|المقصد|الاستيراد)|الوجه[ةه])"),
    ("hs", r"(?:(?:destination|import|finished (?:goods|product)|export product|commodity) )?"
           r"(?:hs(?: ?code)?|tariff (?:item|code)|commodity code)|"
           r"(?:رمز |كود )?النظام المنسق|البند الجمركي|الرمز الجمركي|رمز التعرف[ةه]"),
    ("entry_date", rf"(?:{_ENTRY} date|date of {_ENTRY}|تاريخ {_ENTRY})"),
    ("entry", rf"(?:{_ENTRY}{_REF}|(?:رقم|مرجع) {_ENTRY})"),
    ("currency", r"(?:(?:statement|payment|invoice) currency|currency(?: code)?|(?:رمز )?العمل[ةه])"),
)
_LABEL = re.compile(
    r"(?<!\w)(?:" + "|".join(f"(?P<{k}>{v})" for k, v in _FIELDS) + r")\s*[:=#|]\s*"
)
_DIVIDER = re.compile(r"[;؛|·•]|\s*,\s*(?=[^\d])|\s*،\s*")
_ISSUES = {
    "event": ("Match the payment or bank transfer identifier. Provide a separate entry for each transfer.",
              "طابق معرّف الدفعة أو التحويل المصرفي. قدم قيدًا منفصلًا لكل تحويل."),
    "sku": ("Match the product SKU to the passport linked to this shipment.",
            "طابق رمز المنتج مع جواز المنتج المرتبط بالشحنة."),
    "passport": ("Check the product passport identifier for this shipment.",
                 "تحقق من معرّف جواز المنتج لهذه الشحنة."),
    "product_version": ("Use the passport version linked to this shipment.",
                        "استخدم إصدار جواز المنتج المرتبط بالشحنة."),
    "shipment": ("Check the shipment ID. This source identifies a different or ambiguous consignment.",
                 "تحقّق من رقم الشحنة. يشير المستند إلى شحنة مختلفة أو غير واضحة."),
    "case": ("Check the case number against this shipment.", "طابق رقم الملف مع هذه الشحنة."),
    "destination": ("Match the stated destination country to this shipment.",
                    "طابق بلد المقصد الوارد في المستند مع هذه الشحنة."),
    "hs": ("Check the finished product HS code against this shipment and the entry.",
           "طابق رمز النظام المنسق للمنتج النهائي مع هذه الشحنة وقيد الاستيراد."),
    "entry": ("Match the import entry number across the declaration, assessment, payment and comparison.",
              "طابق رقم قيد الاستيراد في البيان والتقييم والإيصال والمقارنة."),
    "entry_date": ("Match the import entry date across the customs records. Use YYYY-MM-DD, no later than review.",
                   "طابق تاريخ قيد الاستيراد في المستندات الجمركية. استخدم YYYY-MM-DD بما لا يتجاوز تاريخ المراجعة."),
    "fx": ("Provide the rate and its named source with a valid date by the day of review. Use YYYY-MM-DD.",
           "أدخل سعر الصرف واسم مصدره وتاريخًا صحيحًا لا يتجاوز يوم المراجعة. استخدم YYYY-MM-DD."),
    "currency": ("The stated currency is unclear or differs from the selected amount.",
                 "عملة المستند غير واضحة أو تختلف عن عملة المبلغ المحدد."),
}


def _country_matches(corridor, value):
    # Resolve only a complete country designation. A city or trade bloc is
    # insufficient to disambiguate an entry, particularly for the EAEU.
    from cepa.market_chat import ALIASES
    from cepa.treaties import TREATIES

    partner = TREATIES.get(corridor)
    if not partner:
        return False
    code = partner.partner_country
    aliases = ALIASES.get(corridor.removeprefix("UAE-"), "").split("|")
    names = {
        normal(name) for name in (*aliases, code, partner.partner_name, corridor) if name
    }
    if corridor == "UAE-EAEU":
        names = {"kazakhstan", "كازاخستان", "kz"}
    if code == "CD":
        names.add("جمهورية الكونغو الديمقراطية")
    if code == "CR":
        names.add("كوستا ريكا")
    return value in names


def _hs(value):
    # Preserve check characters and leading zeroes. An HS6 may identify the
    # common family. Never equate two different national subdivisions.
    return re.sub(r"[. /-]", "", value)


def _matches_hs(expected, value):
    left, right = _hs(expected), _hs(value)
    if not re.fullmatch(r"\d{6,12}[a-z]?", right):
        return False
    if left == right or len(right) == 6 and left.startswith(right):
        return True
    return False


def _flag(key, page, line):
    return {"key": "source_" + key, "page": page, "line": line, "text": _ISSUES[key]}


def _labels(pages):
    for pn, page in enumerate(pages, 1):
        for ln, source in enumerate(page.splitlines(), 1):
            text = normal(source)
            matches = list(_LABEL.finditer(text))
            for idx, match in enumerate(matches):
                end = matches[idx + 1].start() if idx + 1 < len(matches) else len(text)
                raw = text[match.end():end]
                yield pn, ln, match, _DIVIDER.split(raw, maxsplit=1)[0].strip(" \t.,،")


def payment_events(pages):
    """Read source event identifiers independently of the bank's export or statement number."""
    return {value for _, _, match, value in _labels(pages)
            if match.lastgroup in _CASH_EVENTS and _ID.fullmatch(value)}


def consignment(scope):
    """Only an explicit source anchor can identify a consignment across reprints."""
    return tuple(scope.get(key, {}).get("value") for key in ("shipment", "entry", "entry_date"))


def same_line(corridor, code, other):
    """Match the national item across punctuation, digit sets and optional control characters."""
    from cepa.national import destination_key
    item = destination_key(corridor, code)[0]
    return bool(item and item == destination_key(corridor, other)[0])


def same_consignment(claims, kind, pages):
    """Called for the same owner, destination and national product line.

    A reissue can change the document number, bank details, or even an
    assessment. A customs entry may instead recur on a different day.
    Never match just because values, product names or issue dates agree.
    """
    values = {}
    for _, _, label, value in _labels(pages):
        field = label.lastgroup
        if field == "shipment" or kind in _CUSTOMS and field in {"entry", "entry_date"}:
            values.setdefault(field, set()).add(value)
    for shipment, entry, day in claims:
        if shipment and shipment in values.get("shipment", ()):
            return True
        if entry and entry in values.get("entry", ()):
            days = values.get("entry_date")
            if not day or not days or day in days:
                return True
    return False


def allocated_events(scope, decision):
    if not ({"paid_aed", "settled_aed"} & decision["facts"].keys()):
        return set()
    return {scope[key]["value"] for key in _CASH_EVENTS & scope.keys()}


def scan(kind, pages, shipment, *, case_id=None, currency=None, passport=None, as_of=None):
    """Return the printed identifiers and the first unambiguous hold."""
    expected = {
        "shipment": normal(shipment.get("shipment_id")),
        "case": normal(case_id),
        "destination": shipment.get("destination_corridor"),
        "hs": normal(shipment.get("product_hs_code")),
        "currency": normal(currency),
        "sku": normal((passport or {}).get("sku")),
        "passport": normal((passport or {}).get("id")),
        "product_version": normal((passport or {}).get("version")),
    }
    anchors = {}
    for pn, ln, match, value in _labels(pages):
        key = match.lastgroup
        target = expected.get(key)
        if key in _CASH_EVENTS:
            if kind not in PAYMENT_ROLES:
                continue
            if not _ID.fullmatch(value) or value in {"tbd", "unknown", "pending", "n/a"}:
                return anchors, _flag("event", pn, ln)
        elif key in {"sku", "passport", "product_version"}:
            # Supplier catalogues can identify their own input SKUs.
            if key == "sku" and kind == "supplier" and not match[0].startswith(
                ("finished ", "export ", "shipment ", "رمز المنتج النهائي")
            ):
                continue
            if key == "product_version":
                value = re.sub(r"^v\s*(?=\d)", "", value)
            if target and target != value:
                return anchors, _flag(key, pn, ln)
        elif key in {"entry", "entry_date"}:
            if kind not in _CUSTOMS:
                continue
            if key == "entry_date":
                try:
                    entry = date.fromisoformat(value)
                    if value != entry.isoformat() or as_of and entry > as_of:
                        return anchors, _flag(key, pn, ln)
                except ValueError:
                    return anchors, _flag(key, pn, ln)
            elif not _ID.fullmatch(value) or value in {"tbd", "unknown", "pending", "n/a"}:
                return anchors, _flag(key, pn, ln)
        elif key == "hs":
            if kind == "supplier" and not match[0].startswith(
                ("destination ", "finished ", "export product ")
            ):
                # A supplier invoice normally identifies a component.
                # The signed line checks in outcome_lots own that code.
                continue
            if re.search(r"\b(?:component|material|input|المادة|المكون)\s+$", match.string[:match.start()]):
                continue
            if target and not _matches_hs(target, value):
                return anchors, _flag(key, pn, ln)
            value = _hs(value)
            if len(value) == 6:
                continue
        elif key == "destination":
            if target and not _country_matches(target, value):
                return anchors, _flag(key, pn, ln)
            value = target or value
        else:
            if key == "currency":
                if value in {"د.إ", "درهم", "درهم اماراتي"}:
                    value = "aed"
                if not re.fullmatch(r"[a-z]{3}", value):
                    return anchors, _flag(key, pn, ln)
            if target and target != value:
                return anchors, _flag(key, pn, ln)
        anchor = {"value": value, "page": pn, "line": ln}
        if anchors.setdefault(key, anchor)["value"] != value:
            return anchors, _flag("event" if key in _CASH_EVENTS else key, pn, ln)
    return anchors, None


_MONTHS = {
    label: i
    for i, month in enumerate((
        "jan january يناير", "feb february فبراير", "mar march مارس",
        "apr april ابريل", "may مايو", "jun june يونيو",
        "jul july يوليو", "aug august اغسطس", "sep sept september سبتمبر",
        "oct october اكتوبر", "nov november نوفمبر", "dec december ديسمبر"
    ), 1)
    for label in month.split()
}
_FX_DATE = re.compile(
    r"(?<!\w)(?:(?P<iso>\d{4}-\d{2}-\d{2})|(?P<day>\d{1,2})\s+"
    r"(?P<month>" + "|".join(_MONTHS) + r")(?:\s+(?P<year>\d{4}))?)(?!\w)"
)


def conversion_issue(currency, source, issued, as_of):
    """Require a named, dated source. The reviewer still checks authenticity.

    Preserve day-month statements in the document's stated issue year. A
    reference number or a bare timestamp alone is not a dated FX source.
    """
    if not currency or currency == "AED":
        return None
    text = normal(source)
    matches = list(_FX_DATE.finditer(text))
    if len(matches) == 1 and re.search(r"[^\W\d_]{2}", _FX_DATE.sub(" ", text)):
        value = matches[0]
        try:
            stamp = (date.fromisoformat(value["iso"]) if value["iso"] else
                     date(int(value["year"] or issued[:4]), _MONTHS[value["month"]], int(value["day"])))
            if stamp <= as_of:
                return None
        except (ValueError, KeyError, TypeError):
            pass
    return _flag("fx", 1, 1)


def disagreement(documents):
    """Require one net entry and a distinct source for each type of cash flow."""
    seen = {}
    allocated = {}
    for doc in documents:
        if doc["status"] != "confirmed":
            continue
        if doc["kind"] in PAYMENT_ROLES:
            scope = doc.get("source_scope", {})
            events = {scope[key]["value"] for key in _CASH_EVENTS & scope.keys()}
            for field in {"paid_aed", "settled_aed"} & doc.get("decision", {}).get("facts", {}).keys():
                if not events:
                    continue
                for other, known in allocated.items():
                    # Different transactions at the same amount require a
                    # net statement. A buyer payment cannot also pay Customs.
                    if bool(known & events) != (other == field):
                        return {"key": "source_event", "text": [
                            "Reconcile the payment identifiers. Supply a final net statement for each distinct cash flow.",
                            "طابق معرفات المدفوعات وقدم كشفًا نهائيًا بالصافي لكل تدفق نقدي مستقل.",
                        ]}
                allocated[field] = allocated.get(field, events) & events
        if doc["kind"] not in _CUSTOMS:
            continue
        for key in ("entry", "entry_date"):
            anchor = doc.get("source_scope", {}).get(key)
            if not anchor:
                continue
            previous, ref = seen.setdefault(key, (anchor, doc["id"][-6:]))
            if previous["value"] == anchor["value"]:
                continue
            locators = f"{ref} · {previous['page']}/{previous['line']} ↔ {doc['id'][-6:]} · {anchor['page']}/{anchor['line']}"
            return {"key": "source_" + key, "text": [f"{locators} · {s}" for s in _ISSUES[key]]}
    return None
