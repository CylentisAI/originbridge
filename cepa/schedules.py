"""Versioned tariff snapshots. Agreement rates are never live tax advice."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
from datetime import date, datetime, timedelta, timezone
import gzip
import hashlib
import json
from pathlib import Path
import re

_DATA = Path(__file__).with_name("data")
MANIFEST = json.loads((_DATA / "manifest.json").read_text(encoding="utf-8"))


def _read_payload():
    raw = gzip.decompress((_DATA / "agreements.json.gz").read_bytes())
    if hashlib.sha256(raw).hexdigest() != MANIFEST["payload_sha256"]:
        raise RuntimeError("Schedule payload does not match the reviewed manifest")
    rows = json.loads(raw)
    if {k: len(v) for k, v in rows.items()} != MANIFEST["counts"]:
        raise RuntimeError("Unexpected source row count")
    return rows


TABLES = _read_payload()
# Classification sanity only. The published India schedule and Australian
# Annex 3A cover different HS editions. A recognised family cannot establish
# the correct description, tariff year or destination-specific suffix.
_COMPONENT_FAMILIES=frozenset(k[:6] for name in ("IN","AU_rules") for k in TABLES[name])


def known_component(raw: str) -> bool:
    code=hs_digits(raw)
    return len(code) in (6,8) and code[:6] in _COMPONENT_FAMILIES and not code.startswith(("00","98","99"))



DFAT = "https://www.dfat.gov.au/trade/agreements/in-force/australia-uae-comprehensive-economic-partnership-agreement-cepa/australia-uae-cepa-official-text"
INDIA_OFFER = MANIFEST["sources"]["annex2a.pdf"]["url"]
INDIA_RULES = MANIFEST["sources"]["annex3b.pdf"]["url"]
INDIA_CHAPTER = MANIFEST["sources"]["india3.pdf"]["url"]
AUSTRALIA_OFFER = next(v["url"] for k, v in MANIFEST["sources"].items() if k.endswith(".xlsx"))
AUSTRALIA_RULES = DFAT + "/chapter-3-rules-origin/annex-3a-product-specific-rules"
AUSTRALIA_CHAPTER = DFAT + "/chapter-3-rules-origin"
AUSTRALIA_IMPORT_SOURCES = (
    ("Customs Act 1901 s 153ZSE(4)–(6)",
     "https://www.legislation.gov.au/C1901A00006/2026-10-27/2026-10-27/text/original/epub/OEBPS/document_2/document_2.html"),
    ("Customs (United Arab Emirates Rules of Origin) Regulations 2025 ss 6–7",
     "https://www.legislation.gov.au/F2025L00957/asmade/2025-08-22/text/1/epub/OEBPS/document_1/document_1.html"),
    ("Australian Border Force · calculation methods and tolerances · pp. 20, 32–33, 45",
     "https://www.abf.gov.au/fta/Documents/CEPA-rules-of-origin.pdf#page=32"),
)
AUSTRALIA_STAGING = DFAT + "/chapter-2-trade-goods/annex-2a-schedules-tariff-commitments"
INDIA_NOTIFICATION = "https://egazette.gov.in/WriteReadData/2026/271472.pdf"
INDIA_WEIGHT_SOURCES = (
    ("India CEPA · Article 3.4(1)(b) · p. 5", INDIA_CHAPTER+"#page=5"),
    ("India 39/2022-Customs (NT) · Rule 5(1)(b) · p. 31",
     "https://egazette.gov.in/WriteReadData/2022/235479.pdf#page=31"),
)
INDIA_SURCHARGE = "https://www.cbic.gov.in/resources/htdocs-cbec/social_welfare_surcharge_levy.pdf"
ENTRY = {"UAE-IN": date(2022, 5, 1), "UAE-AU": date(2025, 10, 1)}


# Illustrative conversion table for intake. Reconcile to transaction records before use.
FX_TO_AED: dict[str, float] = {
    "AED": 1.0,
    "USD": 3.6725,
    "EUR": 4.02,
    "CNY": 0.51,
    "RMB": 0.51,
    "INR": 0.044,
    "GBP": 4.68,
    "AUD": 2.42,
    "JPY": 0.0245,
    "CHF": 4.18,
    "KRW": 0.0027,
    "TRY": 0.105,
    "IDR": 0.00023,
    "MYR": 0.83,
    "VND": 0.000145,
    "CLP": 0.0038,
    "NZD": 2.15,
    "JOD": 5.18,
    "SGD": 2.74,
    "SAR": 0.98,
    "KZT": 0.0074,
}


def convert_to_aed(amount: float | Decimal, currency: str) -> float:
    code = (currency or "AED").strip().upper()
    rate = FX_TO_AED.get(code)
    if rate is None:
        raise ValueError(f"Unsupported currency '{currency}'. Supported: {sorted(FX_TO_AED)}")
    source = Decimal(str(amount))
    if not source.is_finite() or not 0 <= source <= 10**15:
        raise ValueError("Material value is outside the supported range.")
    return float((source * Decimal(str(rate))).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


DUBAI = timezone(timedelta(hours=4), name="GST")


def as_of_today() -> date:
    """Business cutoffs follow the exporter in Dubai. Audit instants use UTC."""
    from cepa.business_clock import now
    return now().astimezone(DUBAI).date()


def calendar_day(value: str) -> date:
    """Read one unambiguous calendar date across materials, quotes and documents."""
    try:
        day = date.fromisoformat(value)
        if day.isoformat() == value:
            return day
    except (TypeError, ValueError):
        pass
    raise ValueError("Enter a calendar date as YYYY-MM-DD.")


def hs_digits(code: str) -> str:
    text = str(code).strip()
    if not re.fullmatch(r"[0-9]+(?:[ .-][0-9]+)*", text):
        return ""
    return re.sub(r"[^0-9]", "", text)


@dataclass(frozen=True)
class TariffLine8:
    corridor: str
    hs8: str
    mfn_bcd_pct: float | None
    preferential_pct: float | None
    treatment: str
    staging_label: str
    source_citation: str
    source_url: str
    staging_url: str
    modality: str
    year: int
    serial: int
    page: int | None
    series: tuple[float, ...]
    annex_base_pct: float | None
    import_note: dict

    @property
    def priced(self) -> bool:
        return not self.import_note['issue'] and self.mfn_bcd_pct is not None and self.preferential_pct is not None


def stage_year(corridor: str, on: date) -> int:
    if corridor not in ENTRY or on < ENTRY[corridor]:
        return 0
    if corridor == "UAE-IN":
        # May 2022 entry, then fiscal-year tranches. Future years are scenarios.
        return on.year - 2021 - int(on.month < 4)
    # Australia Annex 2A Part A, para 2: a short first year, then 1 January.
    return on.year - 2024


def active_row(iso: str, code: str):
    """Keep the original downloaded payload intact, with reviewed corrections alongside it."""
    row = TABLES[iso].get(code)
    if iso == "IN":
        from cepa.import_duty import corrected
        return corrected(code, row)
    return row


def lookup_tariff_8digit(corridor: str, product_hs_code: str, on: date | None = None) -> TariffLine8 | None:
    hs = hs_digits(product_hs_code)
    if corridor not in ENTRY or len(hs) != 8:
        return None
    from cepa import import_duty
    row = active_row(corridor[-2:], hs)
    if row is None:
        return None
    serial, page, mode, base, years = row
    when = on or as_of_today()
    year = stage_year(corridor, when)
    if corridor == "UAE-IN":
        source = f"India Annex 2A · p. {page} · line {serial} · HS {hs}"
        link, staging = f"{INDIA_OFFER}#page={page}", INDIA_NOTIFICATION
    else:
        source = f"Australia Annex 2A Part B · sheet row {serial} · HS {hs}"
        link, staging = AUSTRALIA_OFFER, AUSTRALIA_STAGING
    treatment = {"EXC": "EXCLUDED", "QUOTA": "TRQ_REQUIRED", "CHECK": "REVIEW",
                 "TEI": "IMMEDIATE", "TEP": "PHASED", "TR": "REDUCED"}[mode]
    if not year or (corridor == "UAE-IN" and year > 10):
        treatment = "OUTSIDE_SCHEDULE"
    priced = treatment in {"IMMEDIATE", "PHASED", "REDUCED"}
    pref = years[min(year, len(years))-1] if priced else None
    label = f"{mode} · year {year} · {pref:g}%" if priced else treatment.replace("_", " ").title()
    inspect = import_duty.india if corridor == "UAE-IN" else import_duty.australia
    note = inspect(hs, when, row, pref)
    comparison = note["comparison_pct"] if priced else None
    return TariffLine8(corridor, hs, comparison, pref, treatment, label,
                       source, link, staging, mode, year, serial, page, tuple(years), base, note)


def lookup_tariff(corridor: str, product_hs_code: str, on: date | None = None) -> TariffLine8 | None:
    """A dated entry for a submitted national code, preserving the printed identifier.

    The historical API above retains its eight-digit contract. This entry point
    accepts each destination's own code and never derives its suffix from HS6.
    Do not call this from a national source reader.
    """
    if corridor in ENTRY:
        return lookup_tariff_8digit(corridor, product_hs_code, on)
    from cepa.partner_screen import screen

    return screen(corridor, product_hs_code, on or as_of_today()).line
