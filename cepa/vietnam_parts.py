"""Conditional shifts in Viet Nam Annex 3A, distinct from a tariff comparison.

An explicit good/parts relationship selects the level for *all* non-originating
materials. It is not an inference from a particular input's HS number. Column
4 is an independent option. The four pinned texts agree on these five chapters.
"""

from datetime import date

from cepa import national_data, vietnam

_CHAPTERS = {"84", "85", "87", "90", "94"}
_WITNESSES = {"U-VN", "fta3a", "gaz24", "gaz49"}
_TERMS = ("status", "signed", "decree_start", "decree_end", "decree_year", "category", "term",
          "commencement_review", "path", "gazette", "treaty", "agrees_with_treaty", "edition_sha256")


def _rule(code, on, detail):
    if (not isinstance(code, str) or code[:2] not in _CHAPTERS or code not in vietnam._index()
            or not vietnam.SIGNED <= on <= vietnam.LAST or detail.get("status") != "published"):
        return None
    # Re-read from the locally pinned series. A neighbouring HS8 with identical
    # prose, a superseded tariff path or a different control year cannot stand in.
    line = vietnam._terms(code, on)
    if any(detail.get(key) != line[key] for key in _TERMS):
        return None
    origin = detail.get("origin")
    if (not origin or origin != vietnam.origin(code) or origin["mode"] != "parts_check"
            or set(origin["flags"]) not in ({"parts_relation"}, {"parts_relation", "base_frozen"})
            or len(origin["candidates"]) != 1):
        return None
    rule = origin["candidates"][0]
    if (rule["id"] != "ch" + code[:2] or rule["chapter"] != code[:2] or rule["scope"] != "chapter"
            or rule["kind"] != "parts_check" or rule["column4"] != "QVC 35%" or rule["qvc_pct"] != "35"
            or rule["shift"] != "CTH" or rule["same_heading_parts_shift"] != "CTSH"
            or {s["id"] for s in rule["sources"]} != _WITNESSES):
        return None
    return rule


def guidance(code, on, detail):
    if _rule(code, on, detail):
        yield (
            "Annex 3A offers 35% qualifying value content at ex works. For a tariff shift instead, "
            "confirm whether the good and its parts or accessories share an HS heading. "
            "Use six digits if they do, four otherwise. Verify the import rate separately.",
            "يتيح الملحق 3أ محتوى قيمة مؤهلة بنسبة 35٪ من سعر تسليم المصنع. لاختبار التغير الجمركي "
            "بدلاً منه، تحقق من اشتراك السلعة وأجزائها أو ملحقاتها في البند نفسه. "
            "استخدم ست خانات عند الاشتراك وأربعاً عند الاختلاف. تحقق من رسم الاستيراد بشكل منفصل."
        )


def menu(reading):
    """Return the general material-trial contract, without any rate or claim."""
    if (reading.get("country") != "VN" or reading.get("corridor") != "UAE-VN"
            or not reading.get("exact") or not reading.get("line_sha256")):
        return None
    try:
        on = date.fromisoformat(reading["as_of"])
    except (TypeError, KeyError, ValueError):
        return None
    rule = _rule(reading.get("code"), on, reading.get("vietnam") or {})
    if not rule:
        return None
    rows, count = national_data.search("VN", reading["code"], 0, 1)
    if count != 1 or reading["line_sha256"] != national_data.digest(rows[0]):
        return None
    clauses = vietnam.clauses()
    return {
        "method": "QVC", "basis": {"EXW": int(rule["qvc_pct"])}, "key": rule["id"],
        "shift": None, "digits": None, "tolerance": 20, "tolerance_basis": "EXW",
        "shift_options": {"same_heading": rule["same_heading_parts_shift"], "otherwise": rule["shift"]},
        "sources": [*rule["sources"], *(clauses[k]["sources"][0] for k in ("annex", "valuation", "tolerance"))],
        "control": reading["version"],
    }
