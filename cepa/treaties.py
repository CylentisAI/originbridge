"""Product-specific screens with explicit unsupported branches and source locators."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import date
import hashlib
import json

from cepa.planning.treaties import SIGNED_PENDING_CEPAS, TREATIES
from cepa.schedules import (
    AUSTRALIA_RULES, ENTRY, INDIA_RULES, MANIFEST, TABLES, hs_digits,
)


@dataclass(frozen=True)
class PsrRule:
    hs_heading: str
    label: str
    rule_code: str
    logic: str
    ctc_level: str
    rvc_fob_build_down_pct: float
    rvc_exw_or_buildup_pct: float
    citation: str
    url: str
    supported: bool = True


@dataclass(frozen=True)
class TreatySpec:
    corridor: str
    partner_country: str
    partner_name: str
    region: str
    dest_city: str
    dest_code: str
    in_force_date: str = ""
    chapter_citation: str = "Source review required"
    cumulation_article: str = ""
    de_minimis_article: str = ""
    de_minimis_fob_pct: float = 0.0
    de_minimis_exw_pct: float = 0.0
    insufficient_ops_article: str = ""
    free_zone_article: str = "Confirm territorial scope and production with the issuing authority."
    free_zone_eligible: bool | None = None
    coo_authority: str = "Confirm with issuing authority"
    customs_codes: dict[str, str] = field(default_factory=dict)
    coverage_tier: str = "RESEARCH_ONLY"
    coo_validity_months: int = 12
    allows_self_certification: bool = False
    valuation_basis: str = "FOB_OR_EXW"
    official_coo_form: str = "Confirm proof requirements with the issuing authority"

    @property
    def name(self):
        return f"UAE–{self.partner_name} CEPA" if self.corridor in ENTRY else f"UAE → {self.partner_name}"

    @property
    def in_force(self):
        return self.corridor in SCREENED

    @property
    def allowed_origin_countries(self) -> set[str]:
        if self.corridor in PARTNER_SCREENS:
            from cepa.partner_screen import policies
            policy = policies()[self.corridor[4:]]
            return {"AE", policy["country"]} if policy["bilateral"] else {"AE"}
        return {"AE", self.partner_country}


INSUFFICIENT_OPERATIONS: dict[str, str] = {
    "simple_repackaging_labeling": (
        "Simple packaging, repacking, bottling, placing in cases/boxes, or affixing marks/labels/logos "
        "does not confer originating status regardless of value-addition percentage."
    ),
    "simple_dilution_mixing": (
        "Simple dilution with water or another substance, or simple mixing that does not materially alter "
        "the essential characteristics of the product, does not confer originating status."
    ),
    "simple_sorting_washing": (
        "Simple dusting, sifting, sorting, classifying, matching, washing, or cleaning operations "
        "do not confer originating status."
    ),
    "simple_preservation_freezing_drying": (
        "Operations solely to preserve goods in good condition during transport and storage (drying, freezing, "
        "chilling, ventilation, salting, or removing damaged parts) do not confer originating status."
    ),
    "simple_assembly_disassembly": (
        "Simple assembly of parts to constitute a complete article (e.g., basic CKD screwdriver assembly) "
        "or disassembly of products into parts does not confer originating status."
    ),
    "simple_cutting_slicing_peeling": (
        "Simple cutting up, slicing, peeling, stoning, shelling, husking, or grinding does not confer originating status."
    ),
    "simple_painting_polishing_ironing": (
        "Simple painting, polishing, ironing, pressing of textiles, or affixing distinguishing signs "
        "does not confer originating status."
    ),
    "simple_slaughter_of_animals": (
        "Mere slaughter of animals does not confer originating status under Article 3.5."
    ),
    "simple_combining_sets": (
        "Breaking up and assembly of consignments or combining non-originating articles into retail gift sets "
        "does not confer originating status."
    ),
}


FOUNDING_SCREENS = {
    "UAE-IN": TreatySpec(
        "UAE-IN", "IN", "India", "South Asia", "Mumbai", "BOM", ENTRY["UAE-IN"].isoformat(),
        "India–UAE CEPA · Ch. 3 and Annex 3B", "Art. 3.7", "Art. 3.4", 10, 10,
        "Arts. 3.5–3.6", coverage_tier="SCHEDULE_SCREEN",
        official_coo_form="Preferential certificate of origin · check India–UAE CEPA Ch. 3",
    ),
    "UAE-AU": TreatySpec(
        "UAE-AU", "AU", "Australia", "Oceania", "Sydney", "SYD", ENTRY["UAE-AU"].isoformat(),
        "Australia–UAE CEPA · Ch. 3 and Annex 3A", "Art. 3.5", "Art. 3.6", 10, 15,
        "Art. 3.7 (QVC-only claims)", coverage_tier="SCHEDULE_SCREEN", allows_self_certification=True,
        official_coo_form="Certificate or declaration · confirm eligibility under Australia–UAE CEPA",
    ),
}

# One market registry. A planning model is never evidence for a national rate.
PARTNER_SCREENS = {
    key: TreatySpec(key, t.partner_country, t.partner_name, t.region, t.dest_city, t.dest_code,
                    coverage_tier="NATIONAL_REVIEW")
    for key, t in TREATIES.items() if key not in FOUNDING_SCREENS
}
SCREENED = {**FOUNDING_SCREENS, **PARTNER_SCREENS}
# Retain imports for clients of the earlier register. Each live market now
# has a national path in addition to its own preserved planning model.
PLANNING_ONLY = {k: t for k, t in TREATIES.items() if k not in SCREENED}
RESEARCH_ONLY = {**PLANNING_ONLY, **SIGNED_PENDING_CEPAS}
ALL_CORRIDORS = {
    **SCREENED,
    **{key: TreatySpec(key, t.partner_country, t.partner_name, t.region, t.dest_city, t.dest_code,
                      coverage_tier="PENDING_REVIEW") for key, t in RESEARCH_ONLY.items()},
    "UAE-UNSET": TreatySpec("UAE-UNSET", "", "Select a market", "", "", ""),
}


def normalize_hs(hs_code: str) -> str:
    return hs_digits(hs_code)[:6]


# India Annex 3B, Table 1. Page is the PDF sheet, starting at 1. The most
# specific prefix wins. A different process, an 'ex' heading or a WO proof
# needs evidence beyond a purchased-materials list. Never approximate these.
_IN = {}


def _rows(page: int, op: str, prefixes: str, pct: int = 40):
    for prefix in prefixes.split():
        if prefix in _IN:
            raise ValueError(f"Duplicate Annex 3B entry {prefix}")
        _IN[prefix] = (op, pct, page)


_rows(1, "WO", "01 02")
_rows(2, "WO", "03 04 05 06 07 08 10 12 13 14 17")
_rows(2, "CTSH", "080132", 0)
_rows(2, "CTSH", "09 15")
_rows(2, "CTH", "11 1302 16")
_rows(3, "WO", "18 22 24")
_rows(3, "CTSH", "1701 1702 1806 25 26 27")
_rows(3, "CTH", "1704 1803 1804 1805 19 2007 2008 2009 21 2201 2202 2209 2308 2309")
_rows(3, "CC", "20 23")
_rows(3, "CHECK", "2206 2207 2208")
_rows(4, "CTSH", "28 29 30 31 32 33 34 35 36 37 38 39 40")
_rows(4, "WO", "400110 400121 400122")
_rows(5, "WO", "400129 5201 5202 5203 5204")
_rows(5, "CTSH", "41 44 46 47 48 49 50 51 52")
_rows(5, "CTH", "42 43 45")
_rows(6, "CTSH", "53 54 55 66 67 68 69 70")
_rows(6, "CTH", "56 57 58 59 60 61 62 63 64 65")
_rows(7, "CHECK", "71 " + " ".join(str(n) for n in range(7206, 7230)))
_rows(7, "CTSH", "72 73")
_rows(8, "CTSH", "74 75 78 79 80 81 82 83 86 8716 88 89")
_rows(8, "CHECK", "740710 740811 740819")
_rows(8, "CTSH", "76", 45)
_rows(8, "CTH", "84 85")
_rows(8, "CTH", "87", 45)
_rows(9, "CTSH", "90 91 96 97")
_rows(9, "CTH", "92 93 94 95")


def lookup_psr(corridor: str, product_hs_code: str, on: date | None = None) -> tuple[TreatySpec, PsrRule]:
    if corridor in PARTNER_SCREENS:
        from cepa.partner_screen import screen
        from cepa.schedules import as_of_today
        item = screen(corridor, product_hs_code, on or as_of_today())
        return item.treaty, item.psr
    if corridor not in ALL_CORRIDORS:
        raise ValueError(f"Unsupported destination {corridor!r}. Choose a listed destination.")
    treaty = ALL_CORRIDORS[corridor]
    hs = normalize_hs(product_hs_code)
    prefix = hs
    op, exw, fob = "CHECK", 0, 0
    logic, citation, url = "AND", "No product-specific rule loaded", ""
    if len(hs) == 6 and corridor == "UAE-IN":
        prefix = next((hs[:n] for n in (6, 4, 2) if hs[:n] in _IN), "")
        if prefix:
            op, fob, page = _IN[prefix]
            exw = max(0, fob - 5)
            citation = f"India Annex 3B · p. {page} · HS {prefix} · Rule 1"
            url = f"{INDIA_RULES}#page={page}"
    elif len(hs) == 6 and corridor == "UAE-AU":
        op, exw, fob = TABLES["AU_rules"].get(hs, ["CHECK", 0, 0])
        logic = "OR" if fob else "AND"
        citation, url = f"Australia Annex 3A · HS {hs[:4]}.{hs[4:]}", AUSTRALIA_RULES
    if op in ("CHECK", "WO"):
        why = ("Wholly obtained evidence required" if op == "WO"
               else "A specialist must resolve this product rule")
        return treaty, PsrRule(prefix, why, why, logic, op, 0, 0, citation, url, False)
    code = op
    if fob:
        connector = "+" if logic == "AND" else "or"
        code += f" {connector} {'VA' if logic == 'AND' else 'QVC'} {fob}% FOB / {exw}% EXW"
    return treaty, PsrRule(prefix, f"HS {prefix}", code, logic, op, fob or 0, exw or 0, citation, url)


def rulebook_hash(corridor: str, product_hs_code: str) -> str:
    if corridor in PARTNER_SCREENS:
        # The rulebook pins the entire edition. The signed input separately
        # binds the import date and the exact printed code including controls.
        from cepa.national import destination_key
        from cepa.national_data import digest, version
        from cepa.partner_screen import policy_digest
        iso = corridor[4:]
        return digest([corridor, destination_key(corridor, product_hs_code), version(iso),
                       policy_digest(iso)])
    treaty, psr = lookup_psr(corridor, product_hs_code)
    payload = {"regime": asdict(treaty), "rule": asdict(psr), "source_manifest": MANIFEST,
               "hs": hs_digits(product_hs_code), "screen": "v3.2-decimal-inputs"}
    if corridor == "UAE-IN":
        from cepa.schedules import INDIA_WEIGHT_SOURCES
        payload["textile_weights"] = INDIA_WEIGHT_SOURCES
    if corridor == "UAE-AU":
        from cepa.schedules import AUSTRALIA_IMPORT_SOURCES
        payload["import_screen"] = AUSTRALIA_IMPORT_SOURCES
    if corridor in TREATIES:
        from cepa.national_data import version
        payload["destination_schedule"] = version(corridor[4:])
    return hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
