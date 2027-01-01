"""Shared presentation of the original market register and the schedule screens."""
from __future__ import annotations

from copy import deepcopy
from dataclasses import asdict
from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path

from cepa.planning.schedules import TARIFF_8DIGIT
from cepa.planning.treaties import SIGNED_PENDING_CEPAS, TREATIES, lookup_psr
from cepa.schedules import MANIFEST
from cepa import national, national_data
from cepa.treaties import SCREENED

NOTICE = (
    "Original OriginBridge planning models. Rates, dates and proof requirements are assumptions for comparison. "
    "All twenty corridors have a separate national screen. Coverage depends on the item, date, evidence and importing country. "
    "Recheck market access and classification with the responsible authority."
)


# The public catalogue is requested inside a consistent owner snapshot.
# Opening 20 independent books in that write transaction used to stall
# a cold request and block unrelated supplier replies. Only the directory
# and the rulepack overview use this compact, reproducible projection.
# Classification and a shipment always open the actual market reader.
_DIRECTORY = Path(__file__).with_name("data") / "directory.json"
_DIRECTORY_SHA256 = "cee880cc0ce5b5ba837c462b19554be7e07fccc8fda7ad0f6219ec8902e424ce"


@lru_cache(maxsize=1)
def _directory():
    try:
        data = _DIRECTORY.read_bytes()
    except OSError:
        return {}
    if sha256(data).hexdigest() != _DIRECTORY_SHA256:
        return {}
    return json.loads(data)


def directory_profile(corridor):
    row = _directory().get(corridor)
    if row:
        iso = national_data.territory(corridor)
        if (row.get("version") == national_data.version(iso)
                and row.get("shipment_controls", {}) == national_data.shipment_pins(iso)):
            return deepcopy(row)
    return national.profile(corridor)


def market_entry(t):
    key = t.corridor
    row = asdict(t)
    row["psrs"] = [asdict(rule) for rule in t.psrs.values()]
    row["model_coverage"] = row["coverage_tier"]
    row["coverage_tier"] = ("SCHEDULE_SCREEN" if key in SCREENED else
                            "PLANNING_MODEL" if key in TREATIES else "PENDING_REVIEW")
    row["national"] = directory_profile(key)
    row["lines"] = row["national"]["indexed"] or None
    row["allowed_origin_countries"] = sorted(t.allowed_origin_countries)
    return row


@lru_cache(maxsize=1)
def market_directory():
    return {"treaties": [market_entry(t) for t in TREATIES.values()],
            "signed_pending": [market_entry(t) for t in SIGNED_PENDING_CEPAS.values()],
            "research_only": {k: v.partner_name for k, v in SIGNED_PENDING_CEPAS.items()},
            "screened": list(SCREENED), "notice": NOTICE}


def planning_rule(corridor: str, code: str) -> dict:
    treaty, rule = lookup_psr(corridor, code)
    return {"rule": asdict(rule), "corridor": corridor, "model": treaty.name, "notice": NOTICE}


def model_payload() -> dict:
    return {**market_directory(), "tariff_rows": [asdict(t) for t in TARIFF_8DIGIT.values()]}


def explore_context(tab,case):
    """Only public directory data and the current owner's case are in scope."""
    if tab=="markets":
        return market_directory()
    from cepa.suppliers import SUPPLIER_CATALOG, RESEARCH_LEADS, DIRECTORY_NOTICE
    from cepa.schedules import hs_digits
    materials=(case or {}).get("shipment",{}).get("bom_lines",[])
    rows=[]
    for firm in SUPPLIER_CATALOG:
        related=[]
        for line in materials:
            code=hs_digits(line.get("hs_code",""))
            category=line.get("category") in firm.categories
            heading=any(code.startswith(p) for p in firm.hs_prefixes)
            if heading or category:
                related.append({"line":line["line_id"],"category":category,"heading":heading})
        rows.append({**firm.model_dump(),"related":related})
    return {"suppliers":rows,"notice":DIRECTORY_NOTICE,"research_leads":RESEARCH_LEADS}
