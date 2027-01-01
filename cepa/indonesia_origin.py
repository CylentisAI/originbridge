"""Dated Indonesian origin authority for a specific BTKI import item.

Form IUAE criterion PE comes from a different subparagraph of article 4 to
the general CTH and QVC routes. A preference table alone never proves that
a foreign-input product is outside the special list in article 4(3).
"""
from __future__ import annotations

from copy import deepcopy
from datetime import date

from cepa import indonesia_customs, indonesia_market, indonesia_periods, national_data
from cepa.partner_east import POLICIES


def pins():
    pmk = national_data.ID_STAGING["sources"]["pmk88"]
    citation = POLICIES["ID"]["sources"][0]
    if (citation["sha256"] != pmk["sha256"] or citation["url"].partition("#")[0] != pmk["url"]):
        raise RuntimeError("The Indonesian PE criterion and customs source are from different editions.")
    return {**indonesia_customs.pins(), **indonesia_periods.pins(),
            "IUAE-CEPA": POLICIES["ID"]["sources"][1]["sha256"], "PMK-88": pmk["sha256"]}


def _disposition(item):
    if item["phase"] != "ordinary":
        return item["phase"]
    found = item["periods"]
    law = item["law"]
    if not found["confirmed"] or found["unresolved"] or not found["observed"]:
        return "unconfirmed_period"
    if found["observed"] == "MFN":
        return "mfn_only"
    if law["classification"]["customs_match"] not in ("text", "scan"):
        return "classification"
    ordinary = law["ordinary"]
    if ordinary["alternatives"] or ordinary["measures"] or ordinary["checks"]:
        return "separate_measure"
    if any(check["id"] in ("anti_dumping", "ordinary_recheck") for check in item["checks"]):
        return "separate_measure"
    comparison = law["comparison"]
    if comparison["status"] == "outside_edition":
        # The treaty route can be shown for a planning date. The earlier
        # ordinary duty is never carried forward as an entry-day price.
        return "exclusive_only" if comparison["preference"] is not None else "outside_edition"
    return "exclusive_only" if comparison["available"] else comparison["status"]


def lookup(code: str, on: date):
    """Read a national item without guessing a suffix or a shipment fact.

    supported means a test of exclusively originating production is possible.
    The caller must test every input and the common chapter conditions before
    using even the conditional basic-duty comparison. Do not dispatch this
    criterion to the numeric product-rule calculator.
    """
    if type(on) is not date:
        raise ValueError("Provide the date of the Indonesian import registration.")
    policy = POLICIES["ID"]
    out = {
        "code": code if isinstance(code, str) else "", "on": on.isoformat(),
        "supported": False, "status": "classification", "comparison": None,
        "rule": policy["exclusive"], "criterion": "PE", "product_rule": None,
        "foreign_input_supported": False, "sources": deepcopy(policy["sources"]),
    }
    if not isinstance(code, str) or len(code) != 8 or not code.isascii() or not code.isdigit():
        return out
    item = indonesia_customs.detail(code, on)
    if not item:
        return out
    indonesia_market.attach(item, on)
    status = _disposition(item)
    law = item["law"]
    comparison = law["comparison"]
    checked = law["checked"]
    out.update(status=status, supported=status == "exclusive_only", checked=checked,
               period=item["period"], serial=item["serial"], published=item["periods"]["observed"],
               planning=on > date.fromisoformat(checked), control=law["control"],
               origin_sha256=national_data.digest(["PE-1", policy["exclusive"], pins()]))
    for ref in (item["sources"][0], law["ordinary"]["source"], *law["classification"]["sources"],
                *[ref for check in item["checks"] + law["ordinary"]["checks"] for ref in check["sources"]]):
        if not any(row["url"] == ref["url"] for row in out["sources"]):
            out["sources"].append({**ref, "label": ref["title"]})
    if out["supported"] and comparison["available"]:
        out["comparison"] = {
            "normal": comparison["normal"], "preference": comparison["lower"],
            "published": comparison["preference"], "basis": "dated",
        }
    return out
