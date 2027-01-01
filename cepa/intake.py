"""Universal real-world intake parser for Dubai exporters & freight forwarders.

Handles the messy formats businesses actually send:
- Multi-tab Excel workbooks (.xlsx / .xlsm) with logo banners on rows 1-10,
  English + Arabic headers, Qty x Unit Price, mixed currencies, and Subtotal rows
- CSV / TSV spreadsheets (.csv / .tsv)
- Supplier & costing PDFs (.pdf) via pypdf (flags scanned image-only PDFs honestly)
- Word spec sheets & tables (.docx) via python-docx
- WhatsApp chat exports, forwarded emails & pasted English/Arabic notes (.txt / .eml / raw text)
  with inline currency conversion ($32k, EUR 42,000, CNY 210,000, AED 54k, etc.)
- Accounting / shipping JSON exports (.json)
- Phone photos of paper invoices (.jpg / .jpeg / .png / .webp) via Vision AI when configured,
  failing closed cleanly offline without fabricating lines

CRITICAL SAFETY INVARIANT ACROSS EVERY FORMAT:
Missing countries of origin are NEVER guessed or invented. Blank or unverified origins
stay null / origin_verified=False so the deterministic engine halts and asks a human.
"""
from __future__ import annotations

from zipfile import ZipFile
import hashlib
import unicodedata

import base64
import csv
import io
import json
import os
import re
from itertools import pairwise
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from openpyxl import load_workbook

from cepa.models import BomLine, ShipmentInput
from cepa.workbook_input import read_template
from cepa.origins import normalize_country
from cepa.material_columns import find_columns, may_replace
from cepa.material_values import (
    CURRENCY_SYMBOL_MAP,
    header_currency,
    inline_money as _extract_inline_money,
    money_cell as _parse_money_cell,
    material_price,
)

# Load local project .env if present (optional; only used for messy text / invoice photo OCR)
load_dotenv(Path(__file__).resolve().parent.parent / ".env")

# Routing hints only. Treaty and tariff availability are evaluated separately.
CORRIDOR_DEST_KEYWORDS: list[tuple[str, tuple[str, ...]]] = [
    ("UAE-AU", ("australia", "sydney", "melbourne", "brisbane", "port botany", "أستراليا", "استراليا", "سيدني", "ملبورن")),
    ("UAE-TR", ("türkiye", "turkiye", "turkey", "istanbul", "ambarli", "تركيا", "إسطنبول", "اسطنبول")),
    ("UAE-ID", ("indonesia", "jakarta", "tanjung priok", "إندونيسيا", "اندونيسيا", "جاكرتا")),
    ("UAE-MY", ("malaysia", "port klang", "kuala lumpur", "ماليزيا", "كلانغ", "كوالالمبور")),
    ("UAE-VN", ("vietnam", "viet nam", "ho chi minh", "hanoi", "cat lai", "فيتنام", "هو تشي منه", "هانوي")),
    ("UAE-CL", ("chile", "valparaiso", "valparaíso", "santiago", "تشيلي", "فالبارايسو", "سانتياغو")),
    ("UAE-KR", ("south korea", "korea", "busan", "incheon", "seoul", "كوريا", "بوسان", "إنتشون", "سيول")),
    ("UAE-NZ", ("new zealand", "auckland", "نيوزيلندا", "أوكلاند")),
    ("UAE-JO", ("jordan", "aqaba", "amman", "الأردن", "الاردن", "العقبة", "عمّان")),
    ("UAE-RS", ("serbia", "belgrade", "صربيا", "بلغراد")),
    ("UAE-MU", ("mauritius", "port louis", "موريشيوس", "بورت لويس")),
    ("UAE-CR", ("costa rica", "puerto limon", "puerto limón", "كوستاريكا", "كوستا ريكا", "بويرتو ليمون")),
    ("UAE-GE", ("georgia", "tbilisi", "poti", "جورجيا", "تبليسي", "بوتي")),
    ("UAE-KH", ("cambodia", "sihanoukville", "phnom penh", "كمبوديا", "سيهانوكفيل", "بنوم بنه")),
    ("UAE-AZ", ("azerbaijan", "baku", "أذربيجان", "باكو")),
    ("UAE-UA", ("ukraine", "odesa", "kyiv", "أوكرانيا", "أوديسا", "كييف")),
    ("UAE-IL", ("israel", "haifa", "ashdod", "tel aviv", "إسرائيل", "حيفا", "أسدود", "تل أبيب")),
    ("UAE-EAEU", ("eaeu", "eurasian", "kazakhstan", "almaty", "armenia", "yerevan", "belarus", "minsk", "kyrgyzstan", "russia", "الاتحاد الاقتصادي الأوراسي", "كازاخستان", "ألماتي", "أرمينيا", "يريفان", "بيلاروسيا", "مينسك", "قيرغيزستان", "روسيا")),
    ("UAE-CD", ("dr congo", "democratic republic of the congo", "kinshasa", "matadi", "جمهورية الكونغو الديمقراطية", "الكونغو الديمقراطية", "كينشاسا", "ماتادي")),
    ("UAE-KE", ("kenya", "mombasa", "nairobi", "كينيا", "مومباسا", "نيروبي")),
    ("UAE-PH", ("philippines", "manila", "الفلبين", "مانيلا")),
    ("UAE-NG", ("nigeria", "lagos", "apapa", "نيجيريا", "لاغوس")),
    ("UAE-GA", ("gabon", "libreville", "الغابون", "الجابون", "ليبرفيل")),
    ("UAE-SL", ("sierra leone", "freetown", "سيراليون", "فريتاون")),
    ("UAE-CF", ("central african republic", "bangui", "جمهورية أفريقيا الوسطى", "جمهورية إفريقيا الوسطى", "بانغي")),
    ("UAE-IN", ("india", "mumbai", "nhava sheva", "chennai", "delhi", "gujarat", "الهند", "مومباي", "نهافا شيفا", "تشيناي", "دلهي")),
]

SUMMARY_ROW_RE = re.compile(
    r"^\s*(?:sub[\s\-]?total|grand\s+total|total(?:\s+(?:cost|value|materials|amount|bom|fob|exw|ex-works|invoice|cif|parts))?|net\s+total|vat\b|tax\b|freight\b|shipping\b|insurance\b|profit\b|margin\b|fob\s+value|ex[\-\s]?works|notes?:|prepared\s+by|الإجمالي|المجموع|ضريبة)\b",
    re.IGNORECASE,
)


_DESTINATIONS = {
    cid: re.compile(r"(?<!\w)(?:" + "|".join(map(re.escape, names)) + r")(?!\w)", re.I)
    for cid, names in CORRIDOR_DEST_KEYWORDS
}
_DESTINATION = re.compile(
    r"(?<!\w)(?:to|destination|corridor|إلى|الى|(?:ال)?وجهة(?: الشحنة)?|بلد المقصد)"
    r"(?!\w)\s*[:\-]?\s*([^\n.;,،؛]{2,60})",
    re.I,
)


def detect_corridor(text: str, default: str = "UAE-UNSET") -> str:
    """Read a single buyer destination. Never fall back to a supplier in the same message."""
    snippets = _DESTINATION.findall(text)
    if not snippets:
        first = text.splitlines()[0] if text else ""
        if not re.search(r"export|shipment|destination|corridor|شحنة|تصدير", first, re.I):
            return default
        if re.search(r"\b(?:from|origin|من|منشأ|المنشأ)\b", first, re.I):
            return default
        snippets = [first]

    matches = set()
    for phrase in snippets:
        destination = re.split(r"\b(?:from|origin|من|منشأ|المنشأ)\b", phrase, 1, re.I)[0]
        if re.search(r"\b(?:north korea|كوريا الشمالية|unknown|tbd|غير محدد[ة]?)\b", destination, re.I):
            return default
        matches.update(cid for cid, pattern in _DESTINATIONS.items() if pattern.search(destination))
    return next(iter(matches)) if len(matches) == 1 else default


def infer_category(description: str, hs_code: str) -> str:
    txt = f"{description} {hs_code}".lower()
    hs4 = "".join(c for c in hs_code if c.isdigit())[:4]
    if any(k in txt for k in ("pump", "bottle", "jar", "cap", "closure", "dropper", "tube", "cosmetic", "عبوة", "زجاجة")) or hs4 == "3923":
        if any(k in txt for k in ("pouch", "film", "foil", "chocolate", "coffee", "food")):
            return "food_packaging"
        return "cosmetic_packaging"
    if any(k in txt for k in ("pouch", "laminate", "foil", "wrapper", "carton", "box", "كرتون")) or hs4 in ("3920", "3921", "4819"):
        return "food_packaging"
    if any(k in txt for k in ("fragrance", "essential oil", "botanical", "serum", "extract", "active", "perfume", "عود", "عطر")) or hs4 in ("3301", "3302", "3304"):
        return "fragrance_oils_actives"
    if any(k in txt for k in ("alumin", "extrusion", "profile", "billet", "frame", "ألمنيوم")) or hs4 in ("7604", "7608", "7610"):
        return "aluminum_extrusions"
    if any(k in txt for k in ("copper", "cable", "winding", "wire", "conductor", "نحاس")) or hs4 in ("7408", "7413", "8544"):
        return "copper_windings_cable"
    if any(k in txt for k in ("valve", "manifold", "casting", "brass", "flange", "actuator", "صمام")) or hs4 in ("8481", "7325", "7419"):
        return "valve_assemblies"
    if any(k in txt for k in ("coil", "hvac", "condenser", "damper", "duct", "compressor", "تكييف")) or hs4 in ("8415", "8419"):
        return "hvac_components"
    return "general_industrial"


def _rows_to_bom_lines(
    raw_table: list[list[Any]],
    source_label: str,
) -> tuple[list[BomLine], dict[str, Any]]:
    """Convert any raw 2D table (Excel sheet, CSV, Word table) into BomLines + extracted metadata."""
    meta: dict[str, Any] = {"header_row": 1, "skipped_summary_rows": 0, "currencies_seen": set()}
    if not raw_table:
        return [], meta

    found = find_columns(raw_table)
    if found is None:
        return [], meta
    best_idx, columns = found
    meta["header_row"] = best_idx + 1

    # Scan banner rows above header for FOB / destination / exporter hints
    banner_text = "\n".join(
        " ".join(str(c) for c in row if c is not None and str(c).strip())
        for row in raw_table[:best_idx]
    )
    if banner_text.strip():
        meta["banner_text"] = banner_text

    headers = [str(h or "").strip() for h in raw_table[best_idx]]
    col_desc, col_hs = columns.get("description"), columns.get("hs")
    col_origin, col_verified = columns.get("origin"), columns.get("proof")
    col_supplier, col_line_id = columns.get("supplier"), columns.get("line")
    col_currency, col_qty = columns.get("currency"), columns.get("qty")
    col_unit_price, col_cost = columns.get("unit"), columns.get("total")
    cost_header_ccy = header_currency(headers[col_cost]) if col_cost is not None else None
    unit_header_ccy = header_currency(headers[col_unit_price]) if col_unit_price is not None else None

    lines: list[BomLine] = []
    for r_offset, vals in enumerate(raw_table[best_idx + 1 :], start=best_idx + 2):
        row_list = list(vals)
        if any(v is not None and str(v).strip() for v in row_list[len(headers):]):
            raise ValueError(f"Unexpected columns in row {r_offset}. Quote amounts containing commas.")
        if not any(v is not None and str(v).strip() != "" for v in row_list):
            continue

        def get(c_idx: int | None) -> Any:
            if c_idx is None or c_idx >= len(row_list):
                return None
            v = row_list[c_idx]
            return v if v is not None and str(v).strip() != "" else None

        joined_first_cells = " ".join(str(x or "").strip() for x in row_list[:3]).strip()
        desc_raw = get(col_desc)
        desc = str(desc_raw or "").strip()

        # Skip Subtotal / Grand Total / VAT / Notes rows cleanly so nothing double-counts!
        if SUMMARY_ROW_RE.match(desc) or SUMMARY_ROW_RE.match(joined_first_cells):
            meta["skipped_summary_rows"] += 1
            continue
        if not desc and get(col_cost) is None and get(col_unit_price) is None:
            continue

        cost_aed, final_ccy, cost_foreign = material_price(
            total=get(col_cost), unit=get(col_unit_price), quantity=get(col_qty),
            row_currency=get(col_currency), total_currency=cost_header_ccy,
            unit_currency=unit_header_ccy, row=r_offset,
        )

        # Skip rows that have neither a description nor any cost
        if not desc and cost_aed <= 0.0:
            continue
        if cost_aed <= 0.0 and not get(col_hs) and not get(col_origin):
            # Likely a section divider or comment line
            continue

        hs_raw = str(get(col_hs) or "").strip()
        # Extract HS code from description if column missing
        if not hs_raw:
            hsm = re.search(r"\b(\d{4}\.\d{2}(?:\.\d{2})?)\b", desc)
            if hsm:
                hs_raw = hsm.group(1)

        raw_origin = get(col_origin)
        cc = normalize_country(str(raw_origin) if raw_origin is not None else None, places=True)
        sup = str(get(col_supplier) or "").strip()
        if sup.casefold() in {"yes", "no", "true", "false", "نعم", "لا"}:
            sup = ""
        verified_raw = get(col_verified)
        if verified_raw is None:
            origin_verified = False
        else:
            origin_verified = str(verified_raw).strip().lower() in ("true", "yes", "1", "y", "verified", "confirmed", "نعم")

        # A place name alone is a hint, never evidence of origin.
        if not cc or normalize_country(str(raw_origin)) != cc:
            origin_verified = False

        meta["currencies_seen"].add(final_ccy)
        line_num = len(lines) + 1
        line_id = str(get(col_line_id) or f"BOM-{line_num:02d}").strip()
        # Keep line_id clean if someone used "1", "2" as serial number
        if line_id.isdigit():
            line_id = f"BOM-{int(line_id):02d}"

        lines.append(
            BomLine(
                line_id=line_id,
                description=desc or f"Component {line_num}",
                hs_code=hs_raw,
                category=infer_category(desc, hs_raw),
                origin_country=cc,
                supplier_name=sup,
                cost_aed=cost_aed,
                currency=final_ccy,
                cost_foreign=cost_foreign,
                origin_verified=origin_verified,
                source_reference=f"{source_label} Row {r_offset}",
                swappable=may_replace(get(columns.get("replace")), get(columns.get("locked")), r_offset),
            )
        )

    return lines, meta


def parse_bom_csv_or_xlsx(file_bytes: bytes, filename: str) -> list[BomLine]:
    """Deterministically parse messy SME CSV, TSV, or multi-tab XLSX files without guessing missing origins."""
    lines, _ = _parse_spreadsheet_with_meta(file_bytes, filename)
    return lines


def _parse_spreadsheet_with_meta(file_bytes: bytes, filename: str) -> tuple[list[BomLine], dict[str, Any]]:
    lower = filename.lower()
    all_lines: list[BomLine] = []
    sheets_read: list[str] = []
    skipped_summary = 0
    currencies: set[str] = set()
    banners: list[str] = []

    if lower.endswith(".xlsx") or lower.endswith(".xlsm"):
        wb = load_workbook(io.BytesIO(file_bytes), data_only=False, read_only=True, keep_links=False)
        try:
            if len(wb.sheetnames) > 20:
                raise ValueError("Use a workbook with at most 20 sheets.")
            for ws in wb:
                if not ws.max_row or not ws.max_column or ws.max_row > 2000 or ws.max_column > 120:
                    raise ValueError("Limit each worksheet to 2,000 rows and 120 columns.")
                raw_table = []
                for cells in ws.iter_rows():
                    if any(c.data_type in {"f","e"} for c in cells):
                        raise ValueError("Provide a values-only workbook. Check formulas and errors before upload.")
                    raw_table.append([c.value for c in cells])
                s_lines, s_meta = _rows_to_bom_lines(raw_table, f"{filename} [{ws.title}]")
                if s_meta.get("banner_text"):
                    banners.append(str(s_meta["banner_text"]))
                if s_lines:
                    sheets_read.append(ws.title)
                    skipped_summary += s_meta["skipped_summary_rows"]
                    currencies.update(s_meta["currencies_seen"])
                    all_lines.extend(s_lines)
        finally:
            wb.close()
        # Re-number duplicate line_ids across multiple tabs cleanly
        seen_ids: set[str] = set()
        for idx, ln in enumerate(all_lines, start=1):
            if ln.line_id in seen_ids:
                duplicate = f"BOM-{idx:02d}"
                while duplicate in seen_ids:
                    duplicate += "-2"
                ln.line_id = duplicate
            seen_ids.add(ln.line_id)
    else:
        text = file_bytes.decode("utf-8-sig", errors="replace")
        # Auto-detect delimiter (comma, semicolon, or tab)
        first_chunk = text[:2048]
        delim = "\t" if lower.endswith(".tsv") or first_chunk.count("\t") > first_chunk.count(",") else (
            ";" if first_chunk.count(";") > first_chunk.count(",") else ","
        )
        raw_table = list(csv.reader(io.StringIO(text), delimiter=delim))
        s_lines, s_meta = _rows_to_bom_lines(raw_table, filename)
        if s_meta.get("banner_text"):
            banners.append(str(s_meta["banner_text"]))
        all_lines = s_lines
        skipped_summary = int(s_meta.get("skipped_summary_rows", 0))
        currencies.update(s_meta.get("currencies_seen") or set())
        sheets_read = [filename]

    meta = {
        "detected_format": "excel_workbook" if lower.endswith((".xlsx", ".xlsm")) else "csv_spreadsheet",
        "sheets_read": sheets_read,
        "skipped_summary_rows": skipped_summary,
        "currencies_converted": sorted(currencies),
        "banner_text": "\n".join(banners),
    }
    return all_lines, meta


def _strip_whatsapp_prefix(line: str) -> str:
    """Strip common WhatsApp chat export prefixes like '[26/12/2026, 14:22] Ahmed: '."""
    s = re.sub(r"^\[?\d{1,2}[/\-.]\d{1,2}[/\-.]\d{2,4},?\s+\d{1,2}:\d{2}(?::\d{2})?(?:\s*(?:[APap][Mm]|[صم]))?\]?\s*[-–]?\s*", "", line)
    # Preserve field names and prices. Only strip a sender on a timestamped chat line.
    if s != line and not any(marker.match(s) for marker in (_NOTE_FIELDS, _NOTE_FOB, _NOTE_EXW, _NOTE_SUMMARY, _DESTINATION)):
        s = re.sub(r"^[A-Za-z\u0600-\u06FF\s]{2,28}:\s+", "", s)
    return s.strip()


# Recognise fields first, then pass amounts to the common currency parser.
# A product heading, shipment price or materials subtotal cannot be a cost line.
_NOTE_NUMBER = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹٬٫؛،", "01234567890123456789,.;,")
_NOTE_FIELDS = re.compile(
    r"(?<!\w)(?:hs(?:\s*code)?|code|(?:ال)?(?:رمز|كود)\s+"
    r"(?:المنتج(?: النهائي)?|النظام المنسق|(?:البند|التعرفة|التعريفة)(?: الجمركية?)?|الجمركي)"
    r"(?: للمنتج(?: النهائي)?)?|(?:ال)?بند الجمركي)"
    r"\s*(?:هو|is)?\s*[:=#\-]?\s*"
    r"(?P<hs>\d{4}(?:\.\d{2}){1,3}(?:\.\d{1,2})?|\d{6,12})"
    r"(?P<control>[A-Za-z]|/\d)?(?!\w|[.,/]\d)",
    re.I,
)
_PRODUCT_PREFIX = re.compile(
    r"(?<!\w)(?:export(?:ing)?|product|finished|shipment|shipping|(?:ال)?شحنة|(?:ال)?منتج"
    r"|تصدير|نصدّر|نصدر|نقوم بتصدير|للتصدير)\b[^\n\d.,;|]{0,75},?\s*$",
    re.I,
)
_NOTE_FOB = re.compile(
    r"(?<!\w)(?:fob|export value|total export|invoice value|selling price|total shipment"
    r"|total invoice|shipment value|(?:invoice|shipment|export) total|و?(?:فوب|قيمة (?:التصدير|الشحنة|الفاتورة|فوب)"
    r"|[إا]جمالي (?:التصدير|الشحنة|الفاتورة)|سعر (?:التصدير|البيع)))(?!\w)"
    r"|(?:ال)?شحنة\b[^,.;|\n]{0,100}(?:,\s*)?\b(?:و?قيمتها|بقيمة|بمبلغ)\b",
    re.I,
)
_NOTE_EXW = re.compile(r"(?<!\w)(?:ex[\s-]?works|exw|و?(?:سعر|قيمة) (?:باب )?المصنع)(?!\w)", re.I)
_NOTE_SUMMARY = re.compile(
    r"^(?:و?(?:ال)?(?:[إا]جمالي(?:ة)?|مجموع|ضريبة|شحن|تأمين|نقل|توصيل|ربح|هامش|قيمة الجمركية)"
    r"|(?:ال)?(?:قيمة|تكلفة|تكاليف|مصاريف|رسوم|نفقات|أجور)(?: ال[إا]جمالية)? "
    r"(?:ال|لل)(?:مواد|مكونات|مدخلات|شحن|تأمين|نقل|توصيل|تخليص|جمارك|قطع)"
    r"|customs value|transport charges|(?:materials?|parts|bom)\s+(?:sub[\s-]?)?total)\b",
    re.I,
)
_NOTE_CURRENCY = re.compile(
    r"(?<![A-Za-z])(?:" + "|".join(map(re.escape, CURRENCY_SYMBOL_MAP)) + r")(?![A-Za-z])", re.I
)


def _note_text(raw: str) -> str:
    text = unicodedata.normalize("NFKC", raw).translate(_NOTE_NUMBER)
    text = re.sub(r"[\u061c\u200b-\u200f\u202a-\u202e\u2066-\u2069]", "", text)
    text = re.sub(r"(?<!\w)د\s*\.\s*[إا]\.?(?![ء-ي])", "درهم", text)
    text = re.sub(r"درهم[ًا]*\b(?:\s+إماراتي[ًا]*\b)?", "درهم", text)
    text = re.sub(r"(?<=\d)[ \t]+[أا]لف\b", "k", text)
    return re.sub(r"(?<=\d)[ \t]+مليون\b", "m", text)


def _note_statements(text: str):
    """One currency amount per statement. Preserve decimal and grouping punctuation."""
    for raw in text.splitlines():
        for statement in _strip_whatsapp_prefix(raw.strip()).split(";"):
            # Split a comma-separated list only after a complete item. Keep
            # “Dubai, UAE” and the description before its price on the same line.
            start = 0
            for left, right in pairwise(_NOTE_CURRENCY.finditer(statement)):
                between = statement[left.end():right.start()]
                boundary = re.search(r"[,.](?=\s*[A-Za-zء-ي])", between)
                if boundary:
                    end = left.end() + boundary.start()
                    yield statement[start:end].strip()
                    start = end + 1
            if item := statement[start:].strip():
                yield item


def _shipment_price(line: str) -> str | None:
    """Bind a price to its own label, never to a neighbouring component's amount."""
    fob, exw = _NOTE_FOB.search(line), _NOTE_EXW.search(line)
    if fob and exw:
        raise ValueError("Separate FOB and ex-works on different lines, with one amount each.")
    label = fob or exw
    if not label:
        return None
    currency = _NOTE_CURRENCY.search(line)
    if currency:
        if currency.start() < label.start():
            # A trailing label is fine (“AED 500 FOB”). Two clauses are not.
            ambiguous = re.search(r"\d", line[label.end():]) or re.search(r"[,;]\s*[A-Za-zء-ي]", line[currency.end():label.start() + 1])
        else:
            before = line[label.end():currency.start()]
            # Both “FOB AED 500” and “FOB 500 AED” are unambiguous. A
            # missing currency on the header cannot borrow one from a part.
            amounts = re.findall(r"\d[\d.,]*", before)
            ambiguous = len(amounts) > 1 or (amounts and re.match(r"\s*\d", line[currency.end():]))
            ambiguous = ambiguous or re.search(r"(?:[,.]\s*|[|]\s*)[A-Za-zء-ي]", before)
        if ambiguous:
            raise ValueError("Specify one FOB or EXW value with currency, on its own line.")
    return "fob" if fob else "exw"


def _note_hs(item: str) -> tuple[str, bool]:
    fields = _NOTE_FIELDS.finditer(item)
    match = next(fields, None)
    if not match:
        return "", False
    if next(fields, None):
        raise ValueError("Separate the finished product and each material. Use one HS code per item.")
    product = "منتج" in match[0] or bool(_PRODUCT_PREFIX.search(item[:match.start()]))
    control = match["control"]
    if control and (not product or len(match["hs"].replace(".", "")) != 10):
        raise ValueError("Check the destination code and keep the printed control with the finished product.")
    return match["hs"] + (control or "").upper(), product


def _material_hs(item: str, code: str) -> str:
    if not code:
        # Legacy unlabelled dotted HS notation. Exclude prices such as AED 1234.56.
        for dotted in re.finditer(r"(?<![\w.,])\d{4}\.\d{2}(?:\.\d{2})?(?!\w|[.,]\d)", item):
            left, right = item[:dotted.start()].rstrip(), item[dotted.end():].lstrip()
            if any(mark.end() == len(left) for mark in _NOTE_CURRENCY.finditer(left)):
                continue
            if not _NOTE_CURRENCY.match(right) or re.match(r"\D+\d", right):
                return dotted[0]
        return ""
    digits = code.replace(".", "")
    return ".".join([digits[:4], *(digits[i:i + 2] for i in range(4, len(digits), 2))])


def _offline_parse_messy_text(raw_text: str) -> dict[str, Any]:
    """Deterministic parser for WhatsApp chats, forwarded emails, PDFs & mixed-currency notes."""
    raw_text = _note_text(raw_text)
    lines: list[dict[str, Any]] = []
    fob_val = exw_val = None
    prod_hs = ""
    incomplete_material = False

    for item in _note_statements(raw_text):
        clean_desc = re.sub(r"^(?:[-*•]\s*|\d+[.)]\s+)", "", item).strip()
        hs, product = _note_hs(item)
        priced = _NOTE_FIELDS.sub(" HS ", item)
        role = _shipment_price(priced)
        if product:
            if prod_hs and hs.replace(".", "") != prod_hs.replace(".", ""):
                raise ValueError("Multiple finished product HS codes. Confirm one product code.")
            prod_hs = hs
        if not role and (SUMMARY_ROW_RE.match(clean_desc) or _NOTE_SUMMARY.match(clean_desc)):
            continue

        # Never read a tariff code as the price preceding a currency sign.
        money = _extract_inline_money(priced)
        if not money:
            if not product and (hs or re.search(r"\d", priced)) and _NOTE_CURRENCY.search(priced):
                raise ValueError("Give one explicit cost and currency for every material.")
            incomplete_material |= bool(hs and not product and not role)
            continue
        if re.search(
            r"(?:\d\s*(?:إلى|الى|حتى|أو)\s*\d|(?:حوالي|قرابة|تقريب[ًا]*|بين)\s*"
            r"(?:[A-Za-z]{3}|درهم)?\s*\d|تقريب[ًا]*|(?:للقطعة|للوحدة|لكل\s+(?:قطعة|وحدة|كيلو))\b)",
            priced,
        ):
            raise ValueError("Confirm a single total amount, including currency, for each item.")
        # Currency conversion has already rounded to the nearest fils.
        cost_aed, ccy, cost_foreign = money
        if hs and not product and role:
            raise ValueError("Separate shipment values from material costs and their HS codes.")
        if role == "exw":
            if exw_val is not None and exw_val != cost_aed:
                raise ValueError("Multiple ex-works values. Confirm one amount.")
            exw_val = cost_aed
            continue
        if role == "fob":
            if fob_val is not None and fob_val != cost_aed:
                raise ValueError("Multiple FOB values. Confirm a single export value.")
            fob_val = cost_aed
            continue
        shipment = re.search(r"(?<!\w)(?:shipment|(?:ال)?شحنة)(?!\w)", item, re.I)
        name = re.sub(r"(?<=\d)\s*[km]\b", "", _NOTE_CURRENCY.sub("", priced), flags=re.I)
        if product or shipment or not re.search(r"[A-Za-zء-ي]", name):
            raise ValueError("Label shipment values as FOB or EXW and name each material separately.")

        hs = _material_hs(item, hs)
        cc = normalize_country(item, free_text=True)
        if re.search(r"(?:origin (?:is )?unknown|unknown origin|not sure|tbd|غير مؤكد|غير محدد|غير معروف)", item, re.I):
            cc = None
        item_idx = len(lines) + 1
        lines.append(
            {
                "line_id": f"BOM-{item_idx:02d}",
                "description": re.sub(r"\s+", " ", clean_desc)[:90],
                "hs_code": hs,
                "category": infer_category(clean_desc, hs),
                "origin_country": cc,
                "supplier_name": "",
                "cost_aed": cost_aed,
                "currency": ccy,
                "cost_foreign": cost_foreign,
                "origin_verified": False,
                "source_reference": f"Text line {item_idx}",
                "swappable": False,
            }
        )

    if lines and incomplete_material:
        raise ValueError("A material HS code has no cost. Confirm every item with an amount and currency.")
    corridor = detect_corridor(raw_text)
    entry_dates = set(re.findall(
        r"(?:expected (?:import|entry)|import|customs entry|تاريخ (?:الاستيراد|التخليص))"
        r"(?: date)?\s*[:：]?\s*(\d{4}-\d{2}-\d{2})(?!\d)", raw_text, re.I))
    if len(entry_dates) > 1:
        raise ValueError("Confirm one import date for the shipment.")
    if prod_hs and ("/" in prod_hs or prod_hs[-1].isalpha()) and corridor != "UAE-UNSET":
        from cepa.national import destination_key
        if not destination_key(corridor, prod_hs)[1]:
            raise ValueError("Check the printed suffix for the selected market.")
    return {
        "exporter_name": "Dubai Exporter (Imported Note)",
        "exporter_zone": "Unconfirmed",
        "destination_corridor": corridor,
        "product_name": "Imported Export Shipment",
        "product_hs_code": prod_hs,
        "expected_import_date": next(iter(entry_dates), None),
        "fob_value_aed": round(fob_val, 2) if fob_val else None,
        "ex_works_value_aed": exw_val,
        "direct_labor_aed": 0.0,
        "direct_overhead_aed": 0.0,
        "manufacturing_operation": (
            "simple_repackaging_labeling"
            if any(k in raw_text.lower() for k in ("repack", "relabel", "just bottling", "only packaging", "إعادة تعبئة"))
            else "unconfirmed"
        ),
        "bom_lines": lines,
    }


def _parse_pdf_bytes(file_bytes: bytes, filename: str) -> tuple[list[BomLine], dict[str, Any]]:
    """Extract parts/costing lines from a text-based PDF invoice or costing sheet."""
    from pypdf import PdfReader
    from cepa.pdf_script import page_text

    reader = PdfReader(io.BytesIO(file_bytes))
    if reader.is_encrypted or len(reader.pages) > 20:
        raise ValueError("Upload up to 20 searchable, unencrypted PDF pages.")
    page_texts: list[str] = []
    for page in reader.pages:
        txt = page_text(page)
        if not txt.strip():
            raise ValueError("A scanned image or blank PDF page cannot be verified. Supply searchable pages.")
        if len(txt) > 32000:
            raise ValueError("PDF page text exceeds the intake limit.")
        page_texts.append(txt)
    full_text = "\n".join(page_texts).strip()
    meta: dict[str, Any] = {
        "detected_format": "pdf_document",
        "pages": len(reader.pages),
        "filename": filename,
    }
    if len(full_text) < 25:
        meta["scanned_image_pdf"] = True
        meta["warning"] = (
            f"'{filename}' appears to be a scanned image-only PDF with no selectable text. "
            "Upload the original Excel/CSV sheet, paste the line items, or connect a live vision OCR key in self-hosted mode — OriginBridge never guesses unreadable scans."
        )
        return [], meta

    # Try structured whitespace/pipe table extraction first, then line-item money extraction
    table_rows: list[list[Any]] = []
    for ln in full_text.splitlines():
        if "|" in ln:
            parts = [p.strip() for p in ln.strip("|").split("|")]
            if len(parts) >= 3:
                table_rows.append(parts)
        elif re.search(r"\s{2,}|\t", ln):
            parts = [p.strip() for p in re.split(r"\s{2,}|\t", ln.strip()) if p.strip()]
            if len(parts) >= 3:
                table_rows.append(parts)

    lines: list[BomLine] = []
    if len(table_rows) >= 2:
        t_lines, t_meta = _rows_to_bom_lines(table_rows, filename)
        if t_lines:
            lines = t_lines
            meta["skipped_summary_rows"] = t_meta.get("skipped_summary_rows", 0)
            meta["currencies_converted"] = sorted(t_meta.get("currencies_seen") or set())

    if not lines:
        parsed_dict = _offline_parse_messy_text(full_text)
        lines = [BomLine(**item) for item in parsed_dict.get("bom_lines", [])]
        meta["detected_corridor"] = parsed_dict.get("destination_corridor")
        meta["detected_fob_aed"] = parsed_dict.get("fob_value_aed")
        meta["currencies_converted"] = sorted({row.currency for row in lines})
    else:
        meta["detected_corridor"] = detect_corridor(full_text)
        meta["detected_fob_aed"] = _offline_parse_messy_text(full_text).get("fob_value_aed")
    meta["raw_excerpt"] = full_text[:600]
    return lines, meta


def _parse_docx_bytes(file_bytes: bytes, filename: str) -> tuple[list[BomLine], dict[str, Any]]:
    """Extract parts/costing lines from Word (.docx) tables and paragraphs."""
    import docx

    document = docx.Document(io.BytesIO(file_bytes))
    all_lines: list[BomLine] = []
    skipped_summary = 0
    currencies: set[str] = set()

    for t_idx, table in enumerate(document.tables, start=1):
        raw_table = [[cell.text.strip() for cell in row.cells] for row in table.rows]
        t_lines, t_meta = _rows_to_bom_lines(raw_table, f"{filename} [Table {t_idx}]")
        if t_lines:
            all_lines.extend(t_lines)
            skipped_summary += int(t_meta.get("skipped_summary_rows", 0))
            currencies.update(t_meta.get("currencies_seen") or set())

    para_text = "\n".join(p.text.strip() for p in document.paragraphs if p.text.strip())
    meta: dict[str, Any] = {
        "detected_format": "word_document",
        "tables_scanned": len(document.tables),
        "skipped_summary_rows": skipped_summary,
        "currencies_converted": sorted(currencies),
        "filename": filename,
    }
    if not all_lines and para_text:
        parsed_dict = _offline_parse_messy_text(para_text)
        all_lines = [BomLine(**item) for item in parsed_dict.get("bom_lines", [])]
        meta["currencies_converted"] = sorted({row.currency for row in all_lines})
        meta["detected_corridor"] = parsed_dict.get("destination_corridor")
        meta["detected_fob_aed"] = parsed_dict.get("fob_value_aed")
    elif para_text:
        meta["detected_corridor"] = detect_corridor(para_text)
        parsed_meta = _offline_parse_messy_text(para_text)
        if re.search(r"(?:fob|export value|total invoice)", para_text, re.IGNORECASE):
            meta["detected_fob_aed"] = parsed_meta.get("fob_value_aed")

    return all_lines, meta


def _parse_json_bytes(file_bytes: bytes, filename: str) -> tuple[ShipmentInput | None, list[BomLine], dict[str, Any]]:
    """Parse structured ERP/CargoWise/Odoo JSON export (either full ShipmentInput or list of parts)."""
    data = json.loads(file_bytes.decode("utf-8-sig"))
    meta = {"detected_format": "json_export", "filename": filename}
    if isinstance(data, dict) and "shipment" in data and isinstance(data["shipment"], dict):
        data = data["shipment"]
    if isinstance(data, dict) and "bom_lines" in data and "fob_value_aed" in data:
        # A supplier or forwarded export may carry the digest and page of
        # an earlier check. A file cannot speak for this shipment's owner.
        if "process_record" in data:
            data = dict(data)
            data.pop("process_record")
            meta["production_review_required"] = True
        ship = ShipmentInput(**data)
        return ship, ship.bom_lines, meta
    raw_items = data.get("bom_lines") if isinstance(data, dict) else (data if isinstance(data, list) else [])
    lines: list[BomLine] = []
    if not isinstance(raw_items, list):
        raise ValueError("Supply a list of material rows.")
    for idx, item in enumerate(raw_items, start=1):
        if not isinstance(item, dict):
            raise ValueError(f"Expected material fields at row {idx}.")
        origins = {normalize_country(item[k]) for k in ("origin_country","origin","country") if item.get(k) is not None}
        if len(origins)>1:
            raise ValueError(f"Conflicting countries at row {idx}.")
        cc = next(iter(origins), None)
        desc = str(item.get("description") or item.get("item") or item.get("name") or f"Component {idx}")
        hs = str(item.get("hs_code") or item.get("hs") or "0000.00")
        ccy = item.get("currency")
        cost_foreign = item.get("cost_foreign")
        aliases = [item[k] for k in ("cost", "amount", "value") if item.get(k) is not None]
        if len(aliases)>1 or (aliases and item.get("cost_aed") is not None):
            raise ValueError(f"Supply just one cost per row. Review row {idx}.")
        if cost_foreign is not None and not ccy:
            raise ValueError(f"Original material value needs a currency at row {idx}.")
        if item.get("cost_aed") is not None:
            cost_aed, _, _ = _parse_money_cell(item["cost_aed"], default_currency="AED")
            ccy = ccy or "AED"
        else:
            raw_c = aliases[0] if aliases else None
            cost_aed, ccy, original = _parse_money_cell(raw_c, default_currency=ccy)
            if cost_foreign is None:
                cost_foreign = original
        lines.append(
            BomLine(
                line_id=str(item.get("line_id") or f"BOM-{idx:02d}"),
                description=desc,
                hs_code=hs,
                category=str(item.get("category") or infer_category(desc, hs)),
                origin_country=cc,
                supplier_name=str(item.get("supplier_name") or item.get("supplier") or ""),
                cost_aed=cost_aed,
                currency=ccy,
                cost_foreign=cost_foreign,
                origin_verified=item.get("origin_verified") is True and bool(cc),
                source_reference=f"{filename} item {idx}",
                swappable=may_replace(item.get("swappable"), item.get("locked"), idx, typed=True),
            )
        )
    return None, lines, meta


def _parse_invoice_photo_bytes(
    file_bytes: bytes,
    filename: str,
    *,
    use_live_llm: bool = False,
) -> tuple[ShipmentInput | None, dict[str, Any]]:
    """Read a phone photo of a paper invoice or supplier sheet via Vision AI when configured; fail closed offline."""
    offline_only = os.getenv("CEPA_OFFLINE_ONLY", "0") == "1"
    api_key = os.getenv("OPENAI_API_KEY")
    if not (use_live_llm and not offline_only and api_key):
        return None, {
            "detected_format": "invoice_photo",
            "filename": filename,
            "vision_ocr_required": True,
            "warning": (
                f"Photo '{filename}' received. Live vision OCR is turned off on this free public demo server — "
                "self-host with an OpenAI API key to read paper invoice photos automatically, or drop the Excel / PDF / WhatsApp text instead. "
                "OriginBridge never guesses numbers or countries from an unread image."
            ),
        }

    ext = filename.lower().rsplit(".", 1)[-1]
    mime = "image/png" if ext == "png" else ("image/webp" if ext == "webp" else "image/jpeg")
    b64 = base64.b64encode(file_bytes).decode("ascii")
    try:
        from openai import OpenAI

        client = OpenAI(api_key=api_key, timeout=30.0)
        resp = client.chat.completions.create(
            model=os.getenv("CEPA_VISION_MODEL", "gpt-4o-mini"),
            temperature=0.0,
            response_format={"type": "json_object"},
            messages=[
                {
                    "role": "system",
                    "content": (
                        "Extract customs cost-sheet JSON from this invoice or parts-list photo. "
                        "STRICT RULE: NEVER guess a missing origin_country — set null and origin_verified=false if not visibly printed. "
                        "Convert any foreign currency amounts into AED (keep currency & cost_foreign). "
                        "Return JSON with exporter_name, destination_corridor, product_name, product_hs_code, fob_value_aed, bom_lines."
                    ),
                },
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": "Extract all line items, values, HS codes, and printed countries of origin from this photo."},
                        {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}},
                    ],
                },
            ],
        )
        data = json.loads(resp.choices[0].message.content or "{}")
        for idx, item in enumerate(data.get("bom_lines") or [], start=1):
            item["line_id"] = item.get("line_id") or f"BOM-{idx:02d}"
            item["origin_country"] = normalize_country(item.get("origin_country"))
            if not item["origin_country"]:
                item["origin_verified"] = False
            item["category"] = item.get("category") or infer_category(
                str(item.get("description", "")), str(item.get("hs_code", ""))
            )
            item["cost_aed"] = float(item.get("cost_aed") or 0.0)
        data.update(confirmed_final_manufacture_uae=None, scenario_kind="submitted", customs_value_aed=None)
        for item in data.get("bom_lines", []):
            item["origin_verified"] = False
            item["swappable"] = False
        return ShipmentInput(**data), {"detected_format": "invoice_photo_vision_ocr", "filename": filename}
    except Exception as exc:
        return None, {
            "detected_format": "invoice_photo",
            "filename": filename,
            "warning": f"Vision extraction failed ({str(exc)[:140]}). Please paste the text or upload Excel/PDF.",
        }


def parse_uploaded_file(
    file_bytes: bytes,
    filename: str,
    *,
    corridor: str = "UAE-UNSET",
    exporter_name: str = "Dubai Exporter",
    exporter_zone: str = "Unconfirmed",
    product_name: str = "Uploaded Export Product",
    product_hs_code: str = "",
    fob_value_aed: float | None = None,
    manufacturing_operation: str = "unconfirmed",
    use_live_llm: bool = False,
) -> tuple[ShipmentInput, dict[str, Any]]:
    """Universal file intake router supporting Excel, CSV/TSV, PDF, Word (.docx), WhatsApp/Email (.txt/.eml), JSON, and Invoice Photos."""
    lower = (filename or "upload.csv").lower()
    if not file_bytes or len(file_bytes) > 4 * 1024 * 1024:
        raise ValueError("Use a nonempty file up to 4 MB.")
    if not lower.endswith((".json", ".csv", ".tsv", ".xlsx", ".docx", ".pdf", ".txt", ".eml", ".md", ".png", ".jpg", ".jpeg", ".webp")):
        raise ValueError("Unsupported file type.")
    if lower.endswith((".xlsx", ".docx")):
        with ZipFile(io.BytesIO(file_bytes)) as container:
            entries = container.infolist()
            if (len(entries) > 500 or sum(i.file_size for i in entries) > 20 * 1024 * 1024 or
                    any(i.filename.endswith("vbaProject.bin") or i.flag_bits & 1 for i in entries)):
                raise ValueError("Use a small, unencrypted, macro-free Office document.")

    if lower.endswith(".xlsx"):
        structured = read_template(file_bytes, infer_category)
        if structured is not None:
            return structured

    if lower.endswith((".jpg", ".jpeg", ".png", ".webp")):
        from cepa.evidence_reader import extract, photo_enabled
        if photo_enabled() and not use_live_llm:
            pages = extract(file_bytes, filename)
            ship, meta = parse_messy_text_to_shipment("\n".join(pages), use_live_llm=False)
            lines = [item.model_copy(update={"origin_verified": False}) for item in ship.bom_lines]
            return ship.model_copy(update={"bom_lines":lines}), {
                **meta, "detected_format":"invoice_photo_local", "filename":filename,
                "sha256":hashlib.sha256(file_bytes).hexdigest(), "transcript":pages[0],
                "warning":"Local OCR. Check every quantity, value and country against the photograph before use."}
        ship, meta = _parse_invoice_photo_bytes(file_bytes, filename, use_live_llm=use_live_llm)
        if ship is None:
            raise ValueError(meta.get("warning") or "Could not extract data from image.")
        return ship, meta

    if lower.endswith(".json"):
        ship, lines, meta = _parse_json_bytes(file_bytes, filename)
        if ship is not None:
            return ship, meta
        if not lines:
            raise ValueError(f"No component rows found in JSON file '{filename}'.")
        return ShipmentInput(
            shipment_id=f"UPL-{hashlib.sha256(file_bytes).hexdigest()[:10]}",
            exporter_name=exporter_name,
            exporter_zone=exporter_zone,
            destination_corridor=corridor,  # type: ignore[arg-type]
            product_name=product_name,
            product_hs_code=product_hs_code,
            fob_value_aed=fob_value_aed,
            manufacturing_operation=manufacturing_operation,  # type: ignore[arg-type]
            bom_lines=lines,
        ), meta

    if lower.endswith((".txt", ".eml", ".md")):
        raw_text = file_bytes.decode("utf-8-sig", errors="replace")
        ship, meta = parse_messy_text_to_shipment(raw_text, use_live_llm=use_live_llm)
        meta["detected_format"] = "whatsapp_or_email_text"
        meta["filename"] = filename
        return ship, meta

    if lower.endswith(".pdf"):
        lines, meta = _parse_pdf_bytes(file_bytes, filename)
        if not lines:
            raise ValueError(meta.get("warning") or f"No cost line items detected in PDF '{filename}'.")
        eff_corridor = meta.get("detected_corridor") if meta.get("detected_corridor") not in ("UAE-UNSET", None) else corridor
        eff_fob = meta.get("detected_fob_aed") or fob_value_aed
        return ShipmentInput(
            shipment_id=f"PDF-{hashlib.sha256(file_bytes).hexdigest()[:10]}",
            exporter_name=exporter_name,
            exporter_zone=exporter_zone,
            destination_corridor=eff_corridor,  # type: ignore[arg-type]
            product_name=product_name,
            product_hs_code=product_hs_code,
            fob_value_aed=eff_fob,
            manufacturing_operation=manufacturing_operation,  # type: ignore[arg-type]
            bom_lines=lines,
        ), meta

    if lower.endswith(".docx"):
        lines, meta = _parse_docx_bytes(file_bytes, filename)
        if not lines:
            raise ValueError(f"No parts or cost rows detected in Word document '{filename}'.")
        eff_corridor = meta.get("detected_corridor") if meta.get("detected_corridor") not in ("UAE-UNSET", None) else corridor
        eff_fob = meta.get("detected_fob_aed") or fob_value_aed
        return ShipmentInput(
            shipment_id=f"DOC-{hashlib.sha256(file_bytes).hexdigest()[:10]}",
            exporter_name=exporter_name,
            exporter_zone=exporter_zone,
            destination_corridor=eff_corridor,  # type: ignore[arg-type]
            product_name=product_name,
            product_hs_code=product_hs_code,
            fob_value_aed=eff_fob,
            manufacturing_operation=manufacturing_operation,  # type: ignore[arg-type]
            bom_lines=lines,
        ), meta

    # Default: Excel (.xlsx / .xlsm) or CSV / TSV
    lines, meta = _parse_spreadsheet_with_meta(file_bytes, filename)
    if not lines:
        raise ValueError(f"No valid parts or cost rows detected in '{filename}'.")
    banner = str(meta.get("banner_text") or "")
    eff_corridor = detect_corridor(banner, default=corridor) if banner else corridor
    eff_fob = fob_value_aed
    if banner and re.search(r"(?:fob|export value|total invoice|shipment value)", banner, re.IGNORECASE):
        fob_parsed = _offline_parse_messy_text(banner).get("fob_value_aed")
        if fob_parsed and float(fob_parsed) > 0:
            eff_fob = float(fob_parsed)
    return ShipmentInput(
        shipment_id=f"UPL-{hashlib.sha256(file_bytes).hexdigest()[:10]}",
        exporter_name=exporter_name,
        exporter_zone=exporter_zone,
        destination_corridor=eff_corridor,  # type: ignore[arg-type]
        product_name=product_name,
        product_hs_code=product_hs_code,
        fob_value_aed=eff_fob,
        manufacturing_operation=manufacturing_operation,  # type: ignore[arg-type]
        bom_lines=lines,
    ), meta


def parse_messy_text_to_shipment(
    raw_text: str,
    *,
    use_live_llm: bool = False,
    model: str | None = None,
) -> tuple[ShipmentInput, dict[str, Any]]:
    """Parse messy English/Arabic WhatsApp/email/invoice notes into a strict ShipmentInput.

    CRITICAL SAFETY INVARIANT: The LLM is strictly instructed NEVER to guess missing
    countries of origin; missing origin MUST be returned as null so the deterministic
    engine halts and asks the human exporter.
    """
    offline_only = os.getenv("CEPA_OFFLINE_ONLY", "0") == "1"
    api_key = os.getenv("OPENAI_API_KEY")
    chosen_model = model or os.getenv("CEPA_INTAKE_MODEL", "gpt-4o-mini")

    if use_live_llm and not offline_only and api_key:
        try:
            from openai import OpenAI

            client = OpenAI(api_key=api_key, timeout=25.0)
            system_prompt = (
                "You are a precision customs cost-sheet extraction engine for UAE trade-deal exports. "
                "Extract structured JSON from messy English or Arabic exporter WhatsApp notes, emails, or invoices. "
                "STRICT RULES:\n"
                "1. NEVER guess or invent a component's origin_country. If the text does not explicitly state "
                "where a component was manufactured, set origin_country to null and origin_verified to false.\n"
                "2. If a supplier claims UAE/partner origin but mentions 'no CoO', 'unverified', or "
                "'no declaration', keep origin_country as ISO-2 and set origin_verified to false.\n"
                "3. Detect if the text describes mere repackaging/relabeling/simple dilution -> set "
                "manufacturing_operation to 'simple_repackaging_labeling' or 'simple_dilution_mixing'. "
                "Otherwise use 'unconfirmed'.\n"
                "4. Convert any foreign currency (USD, EUR, CNY, GBP, INR, etc.) to AED and record currency + cost_foreign.\n"
                "5. destination_corridor must match the destination country (UAE-IN, UAE-AU, UAE-TR, UAE-ID, UAE-MY, "
                "UAE-VN, UAE-CL, UAE-KR, UAE-NZ, UAE-JO, UAE-RS, UAE-MU, UAE-CR, UAE-GE, UAE-KH, UAE-AZ, UAE-UA, UAE-IL, UAE-EAEU, UAE-CD).\n"
                "6. Return valid JSON matching keys: exporter_name, exporter_zone, destination_corridor, "
                "product_name, product_hs_code, fob_value_aed, ex_works_value_aed (or null), "
                "direct_labor_aed, direct_overhead_aed, manufacturing_operation, annual_shipments, "
                "bom_lines (array of {line_id, description, hs_code, category, origin_country, "
                "supplier_name, cost_aed, currency, cost_foreign, origin_verified, source_reference, swappable})."
            )
            resp = client.chat.completions.create(
                model=chosen_model,
                temperature=0.0,
                response_format={"type": "json_object"},
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": raw_text[:8000]},
                ],
            )
            data = json.loads(resp.choices[0].message.content or "{}")
            for idx, item in enumerate(data.get("bom_lines") or [], start=1):
                item["line_id"] = item.get("line_id") or f"BOM-{idx:02d}"
                item["origin_country"] = normalize_country(item.get("origin_country"))
                item["origin_verified"] = False
                item["swappable"] = False
                item["category"] = item.get("category") or infer_category(
                    str(item.get("description", "")), str(item.get("hs_code", ""))
                )
                item["cost_aed"] = float(item.get("cost_aed") or 0.0)
            data.update(confirmed_final_manufacture_uae=None, scenario_kind="submitted", customs_value_aed=None)
            shipment = ShipmentInput(**data)
            usage = getattr(resp, "usage", None)
            in_tok = getattr(usage, "prompt_tokens", 0) if usage else 0
            out_tok = getattr(usage, "completion_tokens", 0) if usage else 0
            est_cost = None  # Provider pricing may change. Report actual token usage only.
            return shipment, {
                "mode": "live_llm",
                "model": chosen_model,
                "prompt_tokens": in_tok,
                "completion_tokens": out_tok,
                "estimated_cost_usd": est_cost,
            }
        except Exception:
            parsed = _offline_parse_messy_text(raw_text)
            return ShipmentInput(**parsed), {
                "mode": "offline_fallback",
                "fallback_reason": "Model extraction unavailable. Review the local parsing result.",
                "estimated_cost_usd": 0.0,
            }

    parsed = _offline_parse_messy_text(raw_text)
    return ShipmentInput(**parsed), {"mode": "offline_parser", "estimated_cost_usd": 0.0}
