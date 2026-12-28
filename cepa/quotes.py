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

from cepa.schedules import as_of_today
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
    if re.search(r"[\u202a-\u202e\u2066-\u2069]", text):
        issues.append("Directional control characters make the quote ambiguous.")
    for marker in _ORIGIN_LOCATION.finditer(text):
        tail = text[marker.end():marker.end()+72]
        if not _UAE.match(tail):
            issues.append("Possible origin conflict. Confirm UAE manufacture for the requested component.")
        spans.append({"field": "manufacturing_origin", "text": (marker[0]+tail).split("\n")[0][:80]})
    if re.search(r"\b(?:freight|transport|delivery|shipping|vat|tax|dut(?:y|ies))\s+(?:(?:is|are)\s+)?"
                 r"(?:extra|additional|excluded|not included|separate|payable separately)|"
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
    days = set()
    for pattern in (_FORWARD, _REVERSE):
        for match in pattern.finditer(text):
            unit = (match["unit"] or "calendar").lower()
            prefix = low[max(0, match.start() - 36):match.start()]
            suffix = low[match.end():match.end()+30]
            if unit != "calendar" or re.match(r"\s*(?:business|working|عمل)\b", suffix):
                issues.append("Supply a calendar-day delivery commitment. Working days need a dated calendar.")
            if (re.search(r"(?:\d\s*(?:[-–—/]|to|or)|not|no|cannot|can't|unable to|estimated|approx\.?|at least|more than|after)\s*$", prefix)
                    or re.search(r"^\s*(?:[-–—/]|or\s+\d|to\s+\d|after\s+(?!order)|from\s+(?:payment|deposit)|minimum|estimated|subject\s+to)", suffix)):
                issues.append("Conditional, negated or ranged delivery. Confirm one calendar lead time.")
            val = int(match["days"])
            if not 1 <= val <= 365:
                issues.append("Delivery days must be between 1 and 365.")
            days.add(val)
            spans.append({"field": "delivery_days", "text": match[0]})
    if len(days) > 1 or re.search(r"\d+\s*(?:[-–—/]|to|or)\s*\d+\s*(?:(?:calendar|working|business)\s+)?days?\b", low):
        issues.append("Multiple or ranged delivery promises. Confirm a single day count.")
    if re.search(r"\b(?:can(?:not|'t)|won't|no longer|not able to|unable to|not)\s+(?:be\s+)?(?:deliver|meet|guarantee|commit)|\b(?:delivery|lead time)\s+(?:not|uncertain|unknown|tbc|delayed)\b", low):
        issues.append("The delivery promise is uncertain or negated.")
    # Claimed attachment is metadata only. A human must look at a real document.
    # A signed test fixture is accepted only from the local scenario generator.
    positive, negative = False, bool(_CANCELS.search(text))
    quote_expires, origin_expires = set(), set()
    last_subject = ""
    statements = [v.strip() for v in re.split(r"(?:[.;!?؟]\s+|[\r\n]+|[。؛])", raw) if v.strip()]
    for sent in statements:
        statement = normalize_text(sent)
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
                parsed = date.fromisoformat(dates[0]).isoformat()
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
    if re.search(r"\b(?:delivery|lead time|dispatch).{0,60}\b(?:could take|can take|not guaranteed|"
                 r"not confirmed|if available|subject to|after receipt of|after deposit)\b", low):
        issues.append("Delivery is conditional. Request one firm lead time from order approval.")
    if re.search(r"\b(?:not|never|cannot|can't)\s+(?:made|produced|manufactured)\s+in\b", low):
        issues.append("The origin statement is negated. Obtain an unambiguous declaration.")
    case_refs = re.findall(r"\bOB-[A-F0-9]{12,40}\b", text, re.I)
    supplier_refs = re.findall(r"\b[A-Z]{2}-SAMPLE-[A-Z]\b", text, re.I)
    return {
        "quoted_price_aed": next(iter(prices)) if len(prices) == 1 else None,
        "lead_time_days": next(iter(days)) if len(days) == 1 else None,
        "origin_declaration_attached": bool(positive and not negative),
        "origin_denied": negative,
        "origin_declaration_valid_until": next(iter(origin_expires)) if len(origin_expires) == 1 else None,
        "quote_valid_until": next(iter(quote_expires)) if len(quote_expires) == 1 else None,
        "issues": list(dict.fromkeys(issues)), "prompt_injection_flags": flags, "evidence_spans": spans[:24],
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
