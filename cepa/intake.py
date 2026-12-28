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
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from openpyxl import load_workbook

from cepa.models import BomLine, ShipmentInput
from cepa.workbook_input import read_template
from cepa.schedules import FX_TO_AED, convert_to_aed

# Load local project .env if present (optional; only used for messy text / invoice photo OCR)
load_dotenv(Path(__file__).resolve().parent.parent / ".env")

COUNTRY_ALIASES: dict[str, str] = {
    "uae": "AE",
    "u.a.e": "AE",
    "u.a.e.": "AE",
    "united arab emirates": "AE",
    "dubai": "AE",
    "abu dhabi": "AE",
    "sharjah": "AE",
    "ajman": "AE",
    "ras al khaimah": "AE",
    "jafza": "AE",
    "jebel ali": "AE",
    "dip": "AE",
    "kezad": "AE",
    "kizad": "AE",
    "ae": "AE",
    "الإمارات": "AE",
    "الامارات": "AE",
    "دبي": "AE",
    "أبوظبي": "AE",
    "جبل علي": "AE",
    "india": "IN",
    "in": "IN",
    "mumbai": "IN",
    "nhava sheva": "IN",
    "gujarat": "IN",
    "ahmedabad": "IN",
    "chennai": "IN",
    "delhi": "IN",
    "الهند": "IN",
    "مومباي": "IN",
    "australia": "AU",
    "au": "AU",
    "sydney": "AU",
    "melbourne": "AU",
    "brisbane": "AU",
    "أستراليا": "AU",
    "استراليا": "AU",
    "china": "CN",
    "p.r.c": "CN",
    "p.r.c.": "CN",
    "prc": "CN",
    "cn": "CN",
    "shenzhen": "CN",
    "guangzhou": "CN",
    "ningbo": "CN",
    "shanghai": "CN",
    "yiwu": "CN",
    "الصين": "CN",
    "germany": "DE",
    "de": "DE",
    "ألمانيا": "DE",
    "italy": "IT",
    "it": "IT",
    "إيطاليا": "IT",
    "france": "FR",
    "fr": "FR",
    "فرنسا": "FR",
    "usa": "US",
    "u.s.a": "US",
    "us": "US",
    "united states": "US",
    "أمريكا": "US",
    "uk": "GB",
    "u.k": "GB",
    "gb": "GB",
    "united kingdom": "GB",
    "britain": "GB",
    "turkey": "TR",
    "turkiye": "TR",
    "türkiye": "TR",
    "istanbul": "TR",
    "tr": "TR",
    "تركيا": "TR",
    "indonesia": "ID",
    "jakarta": "ID",
    "id": "ID",
    "إندونيسيا": "ID",
    "belgium": "BE",
    "be": "BE",
    "switzerland": "CH",
    "ch": "CH",
    "spain": "ES",
    "es": "ES",
    "netherlands": "NL",
    "nl": "NL",
    "south korea": "KR",
    "korea": "KR",
    "seoul": "KR",
    "busan": "KR",
    "kr": "KR",
    "كوريا": "KR",
    "japan": "JP",
    "tokyo": "JP",
    "jp": "JP",
    "اليابان": "JP",
    "vietnam": "VN",
    "viet nam": "VN",
    "ho chi minh": "VN",
    "hanoi": "VN",
    "vn": "VN",
    "فيتنام": "VN",
    "taiwan": "TW",
    "tw": "TW",
    "malaysia": "MY",
    "kuala lumpur": "MY",
    "port klang": "MY",
    "my": "MY",
    "ماليزيا": "MY",
    "chile": "CL",
    "santiago": "CL",
    "valparaiso": "CL",
    "cl": "CL",
    "تشيلي": "CL",
    "new zealand": "NZ",
    "auckland": "NZ",
    "nz": "NZ",
    "نيوزيلندا": "NZ",
    "jordan": "JO",
    "amman": "JO",
    "aqaba": "JO",
    "jo": "JO",
    "الأردن": "JO",
    "الاردن": "JO",
    "serbia": "RS",
    "belgrade": "RS",
    "rs": "RS",
    "mauritius": "MU",
    "port louis": "MU",
    "mu": "MU",
    "costa rica": "CR",
    "san jose": "CR",
    "cr": "CR",
    "georgia": "GE",
    "tbilisi": "GE",
    "ge": "GE",
    "cambodia": "KH",
    "phnom penh": "KH",
    "kh": "KH",
    "azerbaijan": "AZ",
    "baku": "AZ",
    "az": "AZ",
    "ukraine": "UA",
    "kyiv": "UA",
    "odesa": "UA",
    "ua": "UA",
    "israel": "IL",
    "haifa": "IL",
    "tel aviv": "IL",
    "il": "IL",
    "kazakhstan": "KZ",
    "almaty": "KZ",
    "armenia": "AM",
    "belarus": "BY",
    "kyrgyzstan": "KG",
    "russia": "RU",
    "moscow": "RU",
    "dr congo": "CD",
    "drc": "CD",
    "congo": "CD",
    "kinshasa": "CD",
    "kenya": "KE",
    "mombasa": "KE",
    "nairobi": "KE",
    "philippines": "PH",
    "manila": "PH",
    "nigeria": "NG",
    "lagos": "NG",
    "gabon": "GA",
    "sierra leone": "SL",
    "central african republic": "CF",
    "thailand": "TH",
    "pakistan": "PK",
    "bangladesh": "BD",
    "saudi arabia": "SA",
    "singapore": "SG",
}

# Routing hints only. Treaty and tariff availability are evaluated separately.
CORRIDOR_DEST_KEYWORDS: list[tuple[str, tuple[str, ...]]] = [
    ("UAE-AU", ("australia", "sydney", "melbourne", "brisbane", "port botany", "أستراليا", "استراليا")),
    ("UAE-TR", ("türkiye", "turkiye", "turkey", "istanbul", "ambarli", "تركيا")),
    ("UAE-ID", ("indonesia", "jakarta", "tanjung priok", "إندونيسيا")),
    ("UAE-MY", ("malaysia", "port klang", "kuala lumpur", "ماليزيا")),
    ("UAE-VN", ("vietnam", "viet nam", "ho chi minh", "hanoi", "cat lai", "فيتنام")),
    ("UAE-CL", ("chile", "valparaiso", "valparaíso", "santiago", "تشيلي")),
    ("UAE-KR", ("south korea", "korea", "busan", "incheon", "seoul", "كوريا")),
    ("UAE-NZ", ("new zealand", "auckland", "نيوزيلندا")),
    ("UAE-JO", ("jordan", "aqaba", "amman", "الأردن", "الاردن")),
    ("UAE-RS", ("serbia", "belgrade", "صربيا")),
    ("UAE-MU", ("mauritius", "port louis")),
    ("UAE-CR", ("costa rica", "puerto limon", "puerto limón")),
    ("UAE-GE", ("georgia", "tbilisi", "poti")),
    ("UAE-KH", ("cambodia", "sihanoukville", "phnom penh")),
    ("UAE-AZ", ("azerbaijan", "baku")),
    ("UAE-UA", ("ukraine", "odesa", "kyiv")),
    ("UAE-IL", ("israel", "haifa", "ashdod", "tel aviv")),
    ("UAE-EAEU", ("eaeu", "eurasian", "kazakhstan", "almaty", "armenia", "yerevan", "belarus", "minsk", "kyrgyzstan", "russia")),
    ("UAE-CD", ("dr congo", "democratic republic of the congo", "kinshasa", "matadi")),
    ("UAE-KE", ("kenya", "mombasa", "nairobi")),
    ("UAE-PH", ("philippines", "manila")),
    ("UAE-NG", ("nigeria", "lagos", "apapa")),
    ("UAE-GA", ("gabon", "libreville")),
    ("UAE-SL", ("sierra leone", "freetown")),
    ("UAE-CF", ("central african republic", "bangui")),
    ("UAE-IN", ("india", "mumbai", "nhava sheva", "chennai", "delhi", "gujarat", "الهند", "مومباي")),
]

# Currency symbols & ISO codes for multi-currency extraction
CURRENCY_SYMBOL_MAP: dict[str, str] = {
    "$": "USD",
    "us$": "USD",
    "usd": "USD",
    "€": "EUR",
    "eur": "EUR",
    "£": "GBP",
    "gbp": "GBP",
    "¥": "CNY",
    "cny": "CNY",
    "rmb": "CNY",
    "₹": "INR",
    "inr": "INR",
    "rs": "INR",
    "rs.": "INR",
    "aed": "AED",
    "dhs": "AED",
    "dh": "AED",
    "درهم": "AED",
    "aud": "AUD",
    "a$": "AUD",
    "jpy": "JPY",
    "chf": "CHF",
    "krw": "KRW",
    "try": "TRY",
    "idr": "IDR",
    "myr": "MYR",
    "vnd": "VND",
    "clp": "CLP",
    "nzd": "NZD",
    "jod": "JOD",
    "sgd": "SGD",
    "sar": "SAR",
    "kzt": "KZT",
}

# English + Arabic header keywords for auto-detecting the real table row in messy spreadsheets
HEADER_GROUPS: dict[str, tuple[str, ...]] = {
    "desc": ("description", "desc", "item", "material", "component", "part", "product", "ingredient", "particulars", "name", "الوصف", "الصنف", "المادة", "البند", "المنتج"),
    "hs": ("hs", "hsn", "tariff", "commodity", "harmonized", "code", "الرمز الجمركي", "الرمز"),
    "origin": ("origin", "country", "made in", "coo", "source", "المنشأ", "بلد المنشأ", "الدولة"),
    "cost": ("cost", "value", "amount", "total", "ext", "extended", "aed", "usd", "eur", "التكلفة", "القيمة", "المبلغ", "الإجمالي"),
    "unit_price": ("unit price", "unit cost", "rate", "price/unit", "unit_price", "unit_cost", "سعر الوحدة", "السعر"),
    "qty": ("qty", "quantity", "units", "pcs", "weight", "الكمية", "العدد"),
    "currency": ("currency", "curr", "ccy", "العملة"),
    "supplier": ("supplier", "vendor", "manufacturer", "maker", "factory", "المورد", "المصنع"),
    "verified": ("verified", "declaration", "proof", "doc", "certificate", "شهادة", "إقرار"),
    "line_id": ("line", "id", "sku", "part no", "item no", "sr", "sl", "no.", "رقم"),
}

SUMMARY_ROW_RE = re.compile(
    r"^\s*(?:sub[\s\-]?total|grand\s+total|total(?:\s+(?:cost|value|materials|amount|bom|fob|exw|ex-works|invoice|cif|parts))?|net\s+total|vat\b|tax\b|freight\b|shipping\b|insurance\b|profit\b|margin\b|fob\s+value|ex[\-\s]?works|notes?:|prepared\s+by|الإجمالي|المجموع|ضريبة)\b",
    re.IGNORECASE,
)


def normalize_country(raw: str | None, *, free_text: bool = False) -> str | None:
    if not raw:
        return None
    s = raw.strip().lower()
    if s in ("", "unknown", "tbd", "n/a", "na", "none", "?", "unverified", "missing", "-", "--", "غير محدد", "غير معروف"):
        return None
    if not free_text:
        if s in COUNTRY_ALIASES:
            return COUNTRY_ALIASES[s]
        if len(s) == 2 and s.isalpha():
            return s.upper()
    for alias, code in sorted(COUNTRY_ALIASES.items(), key=lambda kv: len(kv[0]), reverse=True):
        if free_text and len(alias) <= 2 and alias.isascii():
            continue
        if re.search(rf"(?<!\w){re.escape(alias)}(?!\w)", s):
            return code
    return None


def detect_corridor(text: str, default: str = "UAE-UNSET") -> str:
    low = text.lower()
    # Prefer explicit "to <country>" / "destination: <country>" / "ship to <country>" phrasing
    dest_match = re.search(
        r"(?:to|destination|export(?:ing)?\s+to|ship(?:ping)?\s+to|corridor|إلى|الى)\s*[:\-]?\s*([^\n.;,]{2,45})",
        low,
    )
    if dest_match:
        snippet = dest_match.group(1)
        for cid, kws in CORRIDOR_DEST_KEYWORDS:
            if any(re.search(rf"(?<!\w){re.escape(k)}(?!\w)", snippet) for k in kws):
                return cid
    # Do not treat a supplier's country of manufacture as the buyer destination.
    first = low.splitlines()[0] if low else ""
    if re.search(r"(?:export|shipment|destination|corridor|شحنة)", first):
        for cid, kws in CORRIDOR_DEST_KEYWORDS:
            if any(re.search(rf"(?<!\w){re.escape(k)}(?!\w)", first) for k in kws):
                return cid
    return default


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


def _parse_money_cell(raw_val: Any, default_currency: str = "AED") -> tuple[float, str, float | None]:
    """Parse a cell like 'USD 32,000', '$32k', '€18,500', '118000', or 'AED 54,000'.

    Returns (cost_aed, currency_code, cost_foreign_or_none).
    """
    if default_currency.upper() not in FX_TO_AED:
        raise ValueError("Currency needs an explicit AED conversion.")
    if raw_val is None:
        return 0.0, default_currency, None
    if isinstance(raw_val, (int, float)):
        val = float(raw_val)
        if val < 0:
            raise ValueError("A material cost cannot be negative.")
        ccy = default_currency.upper() if default_currency.upper() in FX_TO_AED else "AED"
        if ccy != "AED":
            return convert_to_aed(val, ccy), ccy, round(val, 2)
        return round(val, 2), "AED", None

    s = str(raw_val).strip()
    if not s:
        return 0.0, default_currency, None

    ccy = default_currency.upper() if default_currency.upper() in FX_TO_AED else "AED"
    low = s.lower()
    if re.search(r"[-−]\s*\d|\(\s*\d[\d,.]*\s*\)", low):
        raise ValueError("A material cost cannot be negative.")
    # Check currency prefixes/symbols
    for sym, code in sorted(CURRENCY_SYMBOL_MAP.items(), key=lambda kv: len(kv[0]), reverse=True):
        if sym in ("$", "€", "£", "¥", "₹"):
            if sym in low:
                ccy = code
                break
        elif re.search(rf"(?<!\w){re.escape(sym)}(?!\w)", low):
            ccy = code
            break

    # Support shorthand like $32k or AED 54.5k
    k_mult = 1000.0 if re.search(r"\d\s*k\b", low) else (1_000_000.0 if re.search(r"\d\s*m\b", low) else 1.0)
    num_match = re.search(r"([0-9][0-9,]*(?:\.[0-9]+)?)", s)
    if not num_match:
        return 0.0, ccy, None
    val = float(num_match.group(1).replace(",", "")) * k_mult
    if ccy != "AED":
        return convert_to_aed(val, ccy), ccy, round(val, 2)
    return round(val, 2), "AED", None


def _detect_currency_from_header(header_text: str) -> str:
    low = header_text.lower()
    for sym, code in sorted(CURRENCY_SYMBOL_MAP.items(), key=lambda kv: len(kv[0]), reverse=True):
        if sym in ("$", "€", "£", "¥", "₹"):
            if sym in low:
                return code
        elif re.search(rf"(?<!\w){re.escape(sym)}(?!\w)", low):
            return code
    return "AED"


def _score_header_row(cells: list[Any]) -> int:
    """Score how likely a spreadsheet/table row is to be the real column header row."""
    score = 0
    matched_groups: set[str] = set()
    non_empty = [str(c or "").strip().lower() for c in cells if c is not None and str(c).strip() != ""]
    if len(non_empty) < 2:
        return 0
    for txt in non_empty:
        # Pure numbers are data rows, not header rows
        if re.fullmatch(r"[0-9,.\-%$€£¥₹\s]+", txt):
            continue
        for grp, kws in HEADER_GROUPS.items():
            if grp not in matched_groups and any(kw in txt for kw in kws):
                matched_groups.add(grp)
                score += 2 if grp in ("desc", "cost", "origin", "unit_price") else 1
                break
    return score


def _rows_to_bom_lines(
    raw_table: list[list[Any]],
    source_label: str,
) -> tuple[list[BomLine], dict[str, Any]]:
    """Convert any raw 2D table (Excel sheet, CSV, Word table) into BomLines + extracted metadata."""
    meta: dict[str, Any] = {"header_row": 1, "skipped_summary_rows": 0, "currencies_seen": set()}
    if not raw_table:
        return [], meta

    # Find best header row in first 20 rows (handles logo/title banners on rows 1-10!)
    best_idx = 0
    best_score = -1
    for i, row in enumerate(raw_table[:20]):
        sc = _score_header_row(list(row))
        if sc > best_score:
            best_score = sc
            best_idx = i

    if best_score < 2:
        # Not a recognizable cost/parts table
        return [], meta

    meta["header_row"] = best_idx + 1

    # Scan banner rows above header for FOB / destination / exporter hints
    banner_text = "\n".join(
        " ".join(str(c) for c in row if c is not None and str(c).strip())
        for row in raw_table[:best_idx]
    )
    if banner_text.strip():
        meta["banner_text"] = banner_text

    headers = [str(h or "").strip() for h in raw_table[best_idx]]
    headers_low = [h.lower() for h in headers]

    def find_col(group: str, exclude: set[int] | None = None) -> int | None:
        exc = exclude or set()
        for kw in HEADER_GROUPS[group]:
            for idx, h in enumerate(headers_low):
                if idx in exc:
                    continue
                if kw in h:
                    return idx
        return None

    col_desc = find_col("desc")
    col_hs = find_col("hs")
    col_origin = find_col("origin")
    col_currency = find_col("currency")
    col_unit_price = find_col("unit_price")
    col_qty = find_col("qty")
    col_cost = find_col("cost", exclude={c for c in (col_unit_price,) if c is not None})
    # If there is no separate cost column but a generic "price" column exists, use it
    if col_cost is None and col_unit_price is not None and col_qty is None:
        col_cost = col_unit_price
        col_unit_price = None
    col_supplier = find_col("supplier")
    col_verified = find_col("verified")
    col_line_id = find_col("line_id", exclude={c for c in (col_hs,) if c is not None})

    cost_header_ccy = _detect_currency_from_header(headers[col_cost]) if col_cost is not None else "AED"
    unit_header_ccy = _detect_currency_from_header(headers[col_unit_price]) if col_unit_price is not None else cost_header_ccy

    lines: list[BomLine] = []
    for r_offset, vals in enumerate(raw_table[best_idx + 1 :], start=best_idx + 2):
        row_list = list(vals)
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

        # Determine row currency (Currency column overrides header default)
        row_ccy = cost_header_ccy
        raw_ccy_cell = get(col_currency)
        if raw_ccy_cell is not None:
            c_txt = str(raw_ccy_cell).strip().upper()
            if c_txt in FX_TO_AED:
                row_ccy = c_txt
            elif c_txt.lower() in CURRENCY_SYMBOL_MAP:
                row_ccy = CURRENCY_SYMBOL_MAP[c_txt.lower()]
            else:
                raise ValueError(f"Check currency at row {r_offset}. Enter the converted AED cost for unsupported currencies.")

        # Parse cost: prefer total cost column, or fall back to Qty x Unit Price!
        raw_cost_cell = get(col_cost)
        cost_aed, final_ccy, cost_foreign = _parse_money_cell(raw_cost_cell, default_currency=row_ccy)

        if cost_aed <= 0.0 and col_unit_price is not None:
            u_raw = get(col_unit_price)
            q_raw = get(col_qty)
            u_aed, u_ccy, u_foreign = _parse_money_cell(u_raw, default_currency=row_ccy if raw_ccy_cell else unit_header_ccy)
            qty_num = 1.0
            if q_raw is None and col_qty is not None and u_aed > 0:
                raise ValueError(f"Quantity missing in row {r_offset}.")
            if q_raw is not None:
                if re.search(r"[-−]", str(q_raw)):
                    raise ValueError(f"Invalid quantity in row {r_offset}.")
                qm = re.search(r"([0-9][0-9,]*(?:\.[0-9]+)?)", str(q_raw))
                if qm:
                    qty_num = float(qm.group(1).replace(",", ""))
                elif u_aed > 0:
                    raise ValueError(f"Check quantity at row {r_offset}.")
            if u_aed > 0.0:
                cost_aed = round(u_aed * qty_num, 2)
                final_ccy = u_ccy
                cost_foreign = round(u_foreign * qty_num, 2) if u_foreign is not None else None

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
        cc = normalize_country(str(raw_origin) if raw_origin is not None else None)
        sup = str(get(col_supplier) or "").strip()
        verified_raw = get(col_verified)
        if verified_raw is None:
            origin_verified = False
        else:
            origin_verified = str(verified_raw).strip().lower() in ("true", "yes", "1", "y", "verified", "confirmed", "نعم")

        # Never mark verified if country is missing
        if not cc:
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
                cost_aed=max(0.0, cost_aed),
                currency=final_ccy,
                cost_foreign=cost_foreign,
                origin_verified=origin_verified,
                source_reference=f"{source_label} Row {r_offset}",
                swappable=True,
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
        wb = load_workbook(io.BytesIO(file_bytes), data_only=True, read_only=True, keep_links=False)
        for sheet_name in wb.sheetnames:
            ws = wb[sheet_name]
            if not ws.max_row or not ws.max_column or ws.max_row > 2000 or ws.max_column > 120:
                raise ValueError("Limit each worksheet to 2,000 rows and 120 columns.")
            raw_table = [list(row) for row in ws.iter_rows(values_only=True)]
            if len(wb.sheetnames) > 20:
                raise ValueError("Use a workbook with at most 20 sheets.")
            s_lines, s_meta = _rows_to_bom_lines(raw_table, f"{filename} [{sheet_name}]")
            if s_meta.get("banner_text"):
                banners.append(str(s_meta["banner_text"]))
            if s_lines:
                sheets_read.append(sheet_name)
                skipped_summary += int(s_meta.get("skipped_summary_rows", 0))
                currencies.update(s_meta.get("currencies_seen") or set())
                all_lines.extend(s_lines)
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


def _extract_inline_money(line: str) -> tuple[float, str, float | None] | None:
    """Find any multi-currency price in a raw text line (WhatsApp, PDF, email).

    Handles: AED 54,000, AED 54k, Dhs 118,000, $32,000, $32k, USD 45,000, €42k,
    EUR 18,500, CNY 210,000, RMB 150k, £12,000, ₹850,000, 118,000 AED, etc.
    """
    # Pattern 1: Currency code or symbol BEFORE number
    m = re.search(
        r"(US\$|A\$|AED|Dhs?\.?|USD|EUR|CNY|RMB|GBP|INR|Rs\.?|AUD|JPY|CHF|KRW|TRY|IDR|MYR|VND|CLP|NZD|JOD|SGD|SAR|KZT|درهم|[\$€£¥₹])\s*([0-9][0-9,]*(?:\.[0-9]+)?)\s*([kKmM])?(?!\w)",
        line,
        re.IGNORECASE,
    )
    if m:
        sym = m.group(1).strip().lower().rstrip(".")
        ccy = CURRENCY_SYMBOL_MAP.get(sym, CURRENCY_SYMBOL_MAP.get(m.group(1).strip().lower(), "AED"))
        val = float(m.group(2).replace(",", ""))
        suffix = (m.group(3) or "").lower()
        if suffix == "k":
            val *= 1000.0
        elif suffix == "m":
            val *= 1_000_000.0
        if ccy != "AED":
            return convert_to_aed(val, ccy), ccy, round(val, 2)
        return round(val, 2), "AED", None

    # Pattern 2: Number BEFORE currency code (e.g., "118,000 AED" or "32,000 USD" or "54k AED")
    m2 = re.search(
        r"\b([0-9][0-9,]*(?:\.[0-9]+)?)\s*([kKmM])?\s*(AED|Dhs?\.?|USD|EUR|CNY|RMB|GBP|INR|AUD|JPY|CHF|SAR|MYR|SGD|درهم)\b",
        line,
        re.IGNORECASE,
    )
    if m2:
        val = float(m2.group(1).replace(",", ""))
        suffix = (m2.group(2) or "").lower()
        if suffix == "k":
            val *= 1000.0
        elif suffix == "m":
            val *= 1_000_000.0
        sym = m2.group(3).strip().lower().rstrip(".")
        ccy = CURRENCY_SYMBOL_MAP.get(sym, "AED")
        if ccy != "AED":
            return convert_to_aed(val, ccy), ccy, round(val, 2)
        return round(val, 2), "AED", None

    return None


def _strip_whatsapp_prefix(line: str) -> str:
    """Strip common WhatsApp chat export prefixes like '[26/12/2026, 14:22] Ahmed: '."""
    s = re.sub(r"^\[?\d{1,2}[/\-.]\d{1,2}[/\-.]\d{2,4},?\s+\d{1,2}:\d{2}(?::\d{2})?(?:\s*[APap][Mm])?\]?\s*[-–]?\s*", "", line)
    # Preserve field names and prices. Only strip a sender on a timestamped chat line.
    if s != line:
        s = re.sub(r"^[A-Za-z\u0600-\u06FF\s]{2,28}:\s+", "", s)
    return s.strip()


def _offline_parse_messy_text(raw_text: str) -> dict[str, Any]:
    """Deterministic parser for WhatsApp chats, forwarded emails, PDFs & mixed-currency notes."""
    raw_text = unicodedata.normalize("NFKC", raw_text).translate(str.maketrans(
        "٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹٬٫؛", "01234567890123456789,.;"))
    raw_text = re.sub(r"[\u200b-\u200f\u202a-\u202e\u2066-\u2069]", "", raw_text)
    raw_text = re.sub(r"رمز\s*المنتج|الرمز الجمركي للمنتج", "Product HS", raw_text)
    raw_text = re.sub(r"الرمز الجمركي|رمز البند", "HS", raw_text)
    raw_text = re.sub(r"سعر المصنع", "EXW", raw_text)
    raw_text = re.sub(r"قيمة التصدير|قيمة الشحنة", "Export value", raw_text)
    lines: list[dict[str, Any]] = []
    # Split lines AND also split semicolon-separated WhatsApp sentences when there's only 1-2 lines
    raw_chunks: list[str] = []
    for raw_line in raw_text.splitlines():
        cleaned = _strip_whatsapp_prefix(raw_line.strip())
        if not cleaned:
            continue
        if ";" in cleaned:
            raw_chunks.extend(part.strip() for part in cleaned.split(";") if part.strip())
        elif cleaned.count(",") >= 2 and len(re.findall(r"(?:AED|USD|EUR|CNY|GBP|INR|[\$€£¥₹])", cleaned, re.IGNORECASE)) >= 2:
            # Handle inline comma-separated WhatsApp note like "bottles $32k from Ningbo, fragrance AED 54k from DIP, actives €42k from France"
            raw_chunks.extend(part.strip() for part in re.split(r",\s*(?=[A-Za-z\u0600-\u06FF])", cleaned) if part.strip())
        else:
            raw_chunks.append(cleaned)

    item_idx = 0
    fob_val: float | None = None
    exw_val = None

    for s in raw_chunks:
        if len(s) < 5:
            continue
        low = s.lower()
        money = _extract_inline_money(s)
        if not money:
            continue
        cost_aed, ccy, cost_foreign = money

        # Capture export / FOB / invoice total without adding it as a fake BOM component
        if any(k in low for k in ("ex-works", "exw")) and "fob" not in low:
            if exw_val is not None and abs(exw_val - cost_aed) > 0.01:
                raise ValueError("Multiple ex-works values. Confirm one amount.")
            exw_val = cost_aed
            continue
        if any(k in low for k in ("fob", "export value", "total export", "invoice value", "selling price", "ex-works", "exw", "total shipment")):
            if fob_val is not None and abs(fob_val - cost_aed) > 0.01:
                raise ValueError("Multiple FOB values. Confirm a single export value.")
            fob_val = cost_aed
            continue
        if SUMMARY_ROW_RE.match(s):
            continue

        item_idx += 1
        hs_match = re.search(r"(?:(?:HS|code)\s*[:=]?\s*(\d{6}(?:\d{2})?)\b|\b(\d{4}\.\d{2}(?:\.\d{2})?)\b)", s, re.I)
        hs = (hs_match[1] or hs_match[2]) if hs_match else ""
        if len(hs) >= 6 and "." not in hs:
            hs = f"{hs[:4]}.{hs[4:6]}" + (f".{hs[6:8]}" if len(hs) >= 8 else "")
        cc = normalize_country(s, free_text=True)
        if re.search(r"(?:origin (?:is )?unknown|unknown origin|not sure|tbd|غير مؤكد|غير محدد|غير معروف)", low):
            cc = None
        # Clean description by removing leading bullets/dashes
        clean_desc = re.sub(r"^[\-\*•\d.)\s]+", "", s).strip()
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
                "swappable": True,
            }
        )

    if fob_val is None:
        fob_match = re.search(
            r"(?:FOB|export value|total invoice|shipment value)\D{0,18}((?:US\$|AED|Dhs?\.?|USD|EUR|GBP|[\$€£])?\s*[0-9][0-9,]*(?:\.[0-9]+)?\s*[kKmM]?)",
            raw_text,
            re.IGNORECASE,
        )
        if fob_match:
            parsed_fob = _extract_inline_money(fob_match.group(1))
            if parsed_fob:
                fob_val = parsed_fob[0]
            else:
                num_only = re.search(r"([0-9][0-9,]*(?:\.[0-9]+)?)", fob_match.group(1))
                if num_only:
                    fob_val = float(num_only.group(1).replace(",", ""))

    corridor = detect_corridor(raw_text)
    prod_hs_match = re.search(r"(?:export(?:ing)?|product|finished|shipment)[^\n\d]{0,26}(?:hs\s*(?:code)?|code)\s*[:=]?\s*(\d{4}\.\d{2}(?:\.\d{2})?|\d{8}|\d{6})\b", raw_text, re.IGNORECASE)
    prod_hs = prod_hs_match.group(1) if prod_hs_match else ""

    return {
        "exporter_name": "Dubai Exporter (Imported Note)",
        "exporter_zone": "Unconfirmed",
        "destination_corridor": corridor,
        "product_name": "Imported Export Shipment",
        "product_hs_code": prod_hs,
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

    reader = PdfReader(io.BytesIO(file_bytes))
    if reader.is_encrypted or len(reader.pages) > 20:
        raise ValueError("Upload up to 20 searchable, unencrypted PDF pages.")
    page_texts: list[str] = []
    for page in reader.pages:
        txt = page.extract_text() or ""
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
        meta["currencies_converted"] = sorted({l.currency for l in lines})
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
        meta["currencies_converted"] = sorted({l.currency for l in all_lines})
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
        ship = ShipmentInput(**data)
        return ship, ship.bom_lines, meta
    raw_items = data.get("bom_lines") if isinstance(data, dict) else (data if isinstance(data, list) else [])
    lines: list[BomLine] = []
    for idx, item in enumerate(raw_items or [], start=1):
        if not isinstance(item, dict):
            continue
        cc = normalize_country(item.get("origin_country") or item.get("origin") or item.get("country"))
        desc = str(item.get("description") or item.get("item") or item.get("name") or f"Component {idx}")
        hs = str(item.get("hs_code") or item.get("hs") or "0000.00")
        ccy = str(item.get("currency") or "AED").upper()
        if item.get("cost_aed") is not None:
            cost_aed = float(item["cost_aed"])
            cost_foreign = item.get("cost_foreign")
        else:
            raw_c = item.get("cost") or item.get("amount") or item.get("value") or 0
            cost_aed, ccy, cost_foreign = _parse_money_cell(raw_c, default_currency=ccy)
        lines.append(
            BomLine(
                line_id=str(item.get("line_id") or f"BOM-{idx:02d}"),
                description=desc,
                hs_code=hs,
                category=str(item.get("category") or infer_category(desc, hs)),
                origin_country=cc,
                supplier_name=str(item.get("supplier_name") or item.get("supplier") or ""),
                cost_aed=max(0.0, cost_aed),
                currency=ccy,
                cost_foreign=cost_foreign,
                origin_verified=item.get("origin_verified") is True and bool(cc),
                source_reference=f"{filename} item {idx}",
                swappable=bool(item.get("swappable", True)),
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
        except Exception as exc:
            parsed = _offline_parse_messy_text(raw_text)
            return ShipmentInput(**parsed), {
                "mode": "offline_fallback",
                "fallback_reason": "Model extraction unavailable. Review the local parsing result.",
                "estimated_cost_usd": 0.0,
            }

    parsed = _offline_parse_messy_text(raw_text)
    return ShipmentInput(**parsed), {"mode": "offline_parser", "estimated_cost_usd": 0.0}
