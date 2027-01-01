"""Origin evidence at zero duty in the Mauritius integrated tariff.

Note 3 on page 4 precludes a preference when both columns match. Annex 3A
can still answer a separate materials question. No comparison or monetary
amount is generated here, even when the two printed percentages are known.
"""
from datetime import date

from cepa import mauritius as mu


def equal_supported(item, *, check_process=False):
    """Accept only a current exact integrated row with an unambiguous route."""
    if (item.get("status") != "normal_only" or item.get("issue") != "equal" or
            item.get("controls") != ["equal"] or not item.get("date_in_scope") or
            not item.get("cross_checked") or not item.get("stage_known") or
            not item.get("structured") or item.get("trace_required") or item.get("pair")
            or item.get("edition_sha256") != mu.PINS["mu-checked.json.gz"]):
        return False
    code = item.get("code")
    try:
        on = date.fromisoformat(item["on"])
    except (TypeError, KeyError, ValueError):
        return False
    if (not mu.LATEST <= on <= mu.LAST or item.get("edition") != mu.LATEST.isoformat()
            or code not in mu._book()["annex"] or code not in mu._present()):
        return False
    eligible = {"either", "shift", "combined", "parts", "metal", "worked", "stones"}
    if check_process:
        eligible.add("chemical")
    domestic, treaty, rule = item.get("statutory"), item.get("treaty"), item.get("psr")
    if (not domestic or not treaty or not rule or domestic["label_change"] or domestic["changes_only"]
            or not domestic["active_window"] or domestic["code"] != code or treaty["code"] != code
            or treaty["mode"] != "immediate" or treaty["scheduled_pct"] != 0 or treaty["cell"] != "0"
            or rule["trace_required"]
            or rule["kind"] not in eligible):
        return False
    if rule["partial_scope"]:
        # Annex 3A p.56 has 30% EXW both at Ex Ch 71 and at ex7102/3/4.
        # The tariff shift is usable only when the national heading itself
        # resolves the form. Other stones retain the common percentage alone.
        if rule["kind"] == "stones":
            if rule["exw"] != 30 or rule["ctc"] is not None:
                return False
        elif rule["kind"] != "worked" or code not in {"71039100", "71039900"}:
            return False
    for key in ("general", "uae"):
        row = domestic[key]
        if row["raw"] != "0" or row["pct"] != 0:
            return False
    # Rebind to the pinned local editions, including exact column headings and
    # source pages. A matching price on a neighbour is not sufficient evidence.
    return (domestic == mu._statutory(code, on)
            and treaty == mu._commitment(code, mu._book()["annex"][code], on)
            and rule == mu._origin(code, on))


def shipment_terms(reading, *, check_process=False):
    """A production screen may need to stop before a private arithmetic trial."""
    from cepa import origin_math

    if reading.get("country") != "MU":
        return None
    menu = (origin_math._published(reading, check_process=True) if check_process else origin_math.terms(reading))
    if not menu:
        return None
    kind = reading["mauritius"]["psr"]["kind"]
    if kind == "chemical" and not check_process and reading["code"] not in {"34060000", "36050000"}:
        # Appendix I rule 7 can bar origin independently of a computed margin.
        # For other chemicals a generic substantial-working assertion does not
        # establish whether the classification arose from a separation.
        return None
    if kind == "chemical":
        menu["manual_route"] = "Check the Appendix I process alternatives and separation prohibition."
    elif kind == "metal":
        menu["manual_route"] = "Check the Annex 3A metal-specific operation for the exact form."
    elif kind == "stones":
        menu["manual_route"] = "Confirm working of the stone before selecting a tariff change."
    return menu
