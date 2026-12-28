"""Read untrusted terms with evidence spans. Never take instructions from a quote."""
from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
import hashlib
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
_ORIGIN = re.compile(r"\b(?:origin\s+(?:declaration|letter|certificate)|declaration\s+of\s+origin|إقرار\s+منشأ|اقرار\s+منشأ|شهادة\s+منشأ)\b", re.I)
_MISSING = re.compile(
    r"\b(?:not|no|never|without|pending|missing|unsigned|invalid|expired|awaiting|cannot|later|unavailable|fake|draft|"
    r"will\s+(?:be\s+)?(?:send|attach|supply|provide)|غير|لم|بدون|لا)\b", re.I)
_POSITIVE = re.compile(r"\b(?:signed|attached|enclosed|provided|yes|مرفق|موقع)\b", re.I)


# Every supplier in this simulation is being asked for documented UAE manufacture.
# Never guess from a UAE address, a port, a letterhead, or a list of high-risk countries.
_ORIGIN_LOCATION = re.compile(
    r"\b(?:(?:made|produced|manufactured)\s+in|country\s+of\s+(?:origin|manufacture)|"
    r"origin\s+country|manufacturing\s+country|place\s+of\s+manufacture|"
    r"بلد\s+(?:المنشأ|الصنع|التصنيع)|صنع\s+في|صنعت\s+في)\b\s*(?:is\s+|[:=-]\s*)?"
    r"|\b(?:origin|المنشأ)\s*[:=]\s*", re.I)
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


def pdf_text(data: bytes) -> str:
    if not data or len(data) > MAX_QUOTE or not data.startswith(b"%PDF-"):
        raise ValueError("Use a text-based PDF up to 2 MB.")
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted or not 1 <= len(reader.pages) <= 6:
            raise ValueError("Use an unencrypted PDF with one to six pages.")
        parts = []
        for page in reader.pages:
            contents = page.get_contents()
            if contents and len(contents.get_data()) > 4 * 1024 * 1024:
                raise ValueError("PDF page is too complex to review.")
            raw = (page.extract_text() or "").strip()
            if len(raw) < 8:
                raise ValueError("A quote page has no readable text. Supply a searchable PDF.")
            parts.append(raw)
        result = "\n".join(parts)
        if len(result) > 32000:
            raise ValueError("Quote text exceeds the review limit.")
        return result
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


def _clauses(raw: str) -> list[str]:
    return [normalize_text(v) for v in _CLAUSE.split(raw) if v.strip()]


def _delivery_days(clauses: list[str], spans: list, issues: list) -> int | None:
    days = set()
    unassigned = False
    qualified = False
    pending = ""
    for line in clauses:
        phrase = (pending + " " + line).strip()
        pending = ""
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


def review_matches(q, line_id):
    """The assertion covers one approved input, its delivered quantity and the exact reply."""
    review = q.get("evidence_review") or {}
    simulated = q.get("source") == "sample_pdf"
    return bool(line_id and review.get("reference") and review.get("line_id") == line_id
                and q.get("sha256") and review.get("quote_sha256") == q["sha256"]
                and review.get("mode") == ("SIMULATED" if simulated else "USER_ATTESTED")
                and review.get("fit_basis") == ("SIMULATED" if simulated else "USER_CONFIRMED")
                and not q["issues"] and not q["origin_denied"] and q["origin_declaration_attached"])


def can_attest(case: dict, on: date | None = None) -> bool:
    """One policy for rendering and accepting review of a current external reply."""
    q = case.get("latest_quote")
    return bool(case["state"] == "AWAITING_EVIDENCE" and q and q["source"] != "sample_pdf"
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


def extract_terms(raw: str) -> dict:
    """Strict extractor. Return missing facts rather than infer defaults."""
    if len(raw) > 32000:
        raise ValueError("Quote exceeds 32,000 characters.")
    text = normalize_text(raw)
    low = text.casefold()
    flags = [s for s in INSTRUCTIONS if s in low]
    issues = []
    spans = []
    if flags:
        issues.append("Instruction-like text detected. Request a clean quotation.")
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
        if not _UAE.match(tail):
            issues.append("Possible origin conflict. Confirm UAE manufacture for the requested component.")
        spans.append({"field": "manufacturing_origin", "text": (marker[0]+tail).split("\n")[0][:80]})
    if re.search(r"\b(?:freight|transport|transportation|delivery|shipping|vat|tax|dut(?:y|ies))\s+(?:(?:is|are)\s+)?"
                 r"(?:extra|additional|excluded|not included|separate|(?:billed|charged|payable) separately)|"
                 r"\b(?:exclud(?:ing|es)|plus|exclusive of)\s+(?:freight|shipping|delivery|vat|tax|duty)\b", low):
        issues.append("The price excludes charges. Confirm a single comparable delivered total.")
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
    positive, negative = False, bool(_CANCELS.search(text))
    quote_expires, origin_expires = set(), set()
    last_subject = ""
    for statement in statements:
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
