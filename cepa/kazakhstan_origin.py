"""Separate the UAE–EAEU production rule from two Kazakhstan duty questions.

Article 3.5 and Annex 3A can be applied to a complete, unchanged classification
before resolving a mixed charge or an Article 2.5(3) preference. No declaration,
member election, unit conversion, destination extension or amount follows.
"""
from __future__ import annotations

from datetime import date

from cepa import eaeu, national_data, origin_math


def _rule(row, *, projected=False):
    """Recover a single full-scope rule from the authenticated publication set."""
    v = row.get("eaeu") or {}
    code = row.get("code")
    if (row.get("country") != "EAEU" or row.get("corridor") != "UAE-EAEU"
            or row.get("direction") != "AE exports" or not isinstance(code, str)
            or len(code) != 10 or not code.isascii() or not code.isdigit() or code != row.get("display_code")
            or row.get("state") != "conditions" or row.get("version") != national_data.version("EAEU")
            or row.get("payload_sha256") != national_data.MANIFEST["markets"]["EAEU"]["sha256"]
            or not all(row.get(k) is True for k in ("exact", "line_verified", "rule_verified", "staging_verified"))
            or row.get("check_digit_confirmed") is False
            or any(row.get(k) for k in ("quota", "trace_required", "caution", "collisions",
                                        "calculation_supported", "general_comparison_supported", "comparison_supported"))
            or any(row.get(k) is not None for k in ("general_pct", "preference_pct", "comparison",
                                                    "shipment_ordinary_pct", "shipment_preference_pct"))
            or v.get("code") != code or v.get("on") != row.get("as_of")
            or v.get("status") != "conditions" or v.get("issue") not in {"mixed", "margin"}
            or v.get("pair") or v.get("conditions") or v.get("pool") or v.get("wood_wording")
            or not v.get("cross_checked") or not v.get("structured") or v.get("trace_required")):
        return None
    try:
        day = date.fromisoformat(v["on"])
    except (KeyError, ValueError, TypeError):
        return None
    if projected:
        from cepa.partner_projection import END
        if not eaeu.LAST < day <= date.fromisoformat(END) or v["issue"] != "mixed":
            return None
    elif not eaeu.KZ_START <= day <= eaeu.LAST:
        return None
    lines, total = national_data.search("EAEU", code, 0, 1)
    if total != 1 or national_data.digest(lines[0]) != row.get("line_sha256"):
        return None
    _, page, _, category, _, flag = lines[0]
    locator = national_data.locate("EAEU", page)
    if (any(row.get(k) != val for k, val in locator.items()) or row.get("review") != flag
            or category not in ("E-5", "E-7") or category != row.get("category")
            or v != eaeu.detail(code, day)):
        return None
    board = v["implementation"]
    if (len(v["offers"]) != 1 or board["default"] or board["special"] or board["part"]
            or not board["selected"] or v["category"] != category or v["statutory"]["changed"]
            or len(board["periods"]) != 8 or v["date_in_scope"] == projected):
        return None
    offer = v["offers"][0]
    if offer["page"] != page or offer["part"] or len(offer["periods"]) != len(board["periods"]):
        return None
    # Annex 3A headnotes 3–4. An 'ex' entry requires its own descriptive
    # evidence. A second candidate or a review condition also stops this path.
    rule = v["psr"]
    candidates = rule["candidates"]
    if rule["kind"] == "general" and not candidates and rule["key"] == "Art. 3.5":
        return rule
    if rule["kind"] == "specific" and len(candidates) == 1:
        item = candidates[0]
        if (not item["part"] and not item["review"]
                and any(code.startswith(prefix) for prefix in item["scopes"])):
            return rule
    return None


def shipment_terms(row):
    """Use a verified origin menu. Never promote a mixed charge into a price."""
    plan = row.get("shipment_outlook")
    rule = _rule(row, projected=bool(plan))
    if not rule:
        return None
    menu = origin_math._published_menu("EAEU", rule, row["version"])
    if plan:
        from cepa.partner_projection import edition
        if (not plan.get("kz_mixed") or plan.get("edition") != edition("EAEU")
                or plan.get("route") != "origin" or not plan.get("recheck_required")
                or plan.get("statutory") is not False
                or plan.get("date") != eaeu.LAST.isoformat() or not plan.get("origin_assumed")
                or plan.get("source_line") != row["line_sha256"] or plan.get("origin_terms") != menu
                or plan.get("origin_hash") != national_data.digest(menu)
                or plan.get("comparison_pct") is not None or plan.get("preference_pct") is not None):
            return None
    return menu


def same_mixed_rule(row, prior):
    """The future board cell may differ. The originating goods and rule cannot."""
    if (prior.get("as_of") != eaeu.LAST.isoformat() or prior.get("shipment_scope") != "origin_only"
            or (prior.get("eaeu") or {}).get("issue") != "mixed"):
        return False
    current = _rule(row, projected=True)
    return bool(current and current == prior["eaeu"]["psr"] and row["eaeu"]["offers"] == prior["eaeu"]["offers"])


def notice(issue, control=None):
    en, ar = eaeu.ADVICE[issue]
    if control:
        return (f"Origin illustration using the rule checked on {control}. {en}",
                f"مثال للمنشأ وفق القاعدة المراجعة في {control}. {ar}")
    return "Origin test only. " + en, "فحص المنشأ فقط. " + ar
