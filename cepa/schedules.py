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
DFAT = "https://www.dfat.gov.au/trade/agreements/in-force/australia-uae-comprehensive-economic-partnership-agreement-cepa/australia-uae-cepa-official-text"
INDIA_OFFER = MANIFEST["sources"]["annex2a.pdf"]["url"]
INDIA_RULES = MANIFEST["sources"]["annex3b.pdf"]["url"]
INDIA_CHAPTER = MANIFEST["sources"]["india3.pdf"]["url"]
AUSTRALIA_OFFER = next(v["url"] for k, v in MANIFEST["sources"].items() if k.endswith(".xlsx"))
AUSTRALIA_RULES = DFAT + "/chapter-3-rules-origin/annex-3a-product-specific-rules"
AUSTRALIA_CHAPTER = DFAT + "/chapter-3-rules-origin"
AUSTRALIA_STAGING = DFAT + "/chapter-2-trade-goods/annex-2a-schedules-tariff-commitments"
INDIA_NOTIFICATION = "https://egazette.gov.in/WriteReadData/2026/271472.pdf"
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
    return datetime.now(DUBAI).date()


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

    @property
    def priced(self) -> bool:
        return self.mfn_bcd_pct is not None and self.preferential_pct is not None


def stage_year(corridor: str, on: date) -> int:
    if corridor not in ENTRY or on < ENTRY[corridor]:
        return 0
    if corridor == "UAE-IN":
        # May 2022 entry, then fiscal-year tranches. Future years are scenarios.
        return on.year - 2021 - int(on.month < 4)
    # Australia Annex 2A Part A, para 2: a short first year, then 1 January.
    return on.year - 2024


def lookup_tariff_8digit(corridor: str, product_hs_code: str, on: date | None = None) -> TariffLine8 | None:
    hs = hs_digits(product_hs_code)
    if corridor not in ENTRY or len(hs) != 8:
        return None
    row = TABLES[corridor[-2:]].get(hs)
    if row is None:
        return None
    serial, page, mode, base, years = row
    year = stage_year(corridor, on or as_of_today())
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
    return TariffLine8(corridor, hs, base if priced else None, pref, treatment, label,
                       source, link, staging, mode, year, serial, page, tuple(years))
