"""New Zealand import evidence for UAE exports, kept separate from planning.

The tariff item is eight digits, followed by a two-digit statistical key.
The check letter is independent. Neither the HS family nor a description is
sufficient. A matching printed pair never manufactures an absent CusMod row.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from copy import deepcopy
from decimal import Decimal
from functools import lru_cache
import re

from cepa import national_data as data, national_rates as rates

FILES = ("nz-sources.json", "nz-checked.json.gz")
DAY = "2026-12-29"
DATES = ("2026-10-20", "2027-01-01")
# End of the displayed scenario horizon, not a statutory expiration date.
HORIZON = "2027-12-31"
OZONE = ("8543700000", "8543707000")
SOURCES = data.SOURCES["NZ"]["sources"]
REGISTER = data.checked(FILES[0], data.MANIFEST["checks"][FILES[0]])
if (REGISTER["partner"], REGISTER["direction"], tuple(REGISTER["tariffs"])) != ("NZ", "AE exports", DATES):
    raise RuntimeError("NZ working tariff edition mismatch")


def _source(x, page, label=None):
    url = x["url"] + ("#page=" + str(page) if page else "")
    return {"url": url, "title": label or x["title"], "page": page, "sha256": x["sha256"]}


def _rule(row):
    """Recognise complete alternatives, never a substring of a limiting phrase."""
    text = row["rule"].replace(";", "")
    parts = text.split(" or ")
    ctc = None
    rvc = None
    process = []
    for term in parts:
        if term in ("CC", "CTH", "CTSH"):
            ctc = term
        elif m := re.fullmatch(r"RVC \((25|30|40)\)", term):
            rvc = int(m[1])
        elif term.lower() in ("process rule", "crushing/grinding", "glazing", "refining",
                              "blending", "change from the wet state", "made into powder",
                              "refining of raw sugar", "cell manufacture", "cell activation"):
            process.append(term)
        else:
            return {**row, "structured": False}
    return {**row, "structured": bool(ctc or rvc), "ctc": ctc, "process": process,
            "fob": rvc, "exw": rvc - 5 if rvc else None, "tolerance": 15 if ctc else None}


def _problem(k, item, wtd):
    if k in OZONE:
        return "code"
    if not item or not wtd:
        return "special"
    if wtd.get("part") == "A":
        return "domestic"
    if wtd.get("section_conflict"):
        return "section"
    if wtd["letter"] != item["letter"]:
        return "letter"
    return None


def _match(table, code):
    found = [term for i in (2, 4, 6) for term in table.get(code[:i], ())]
    if len(found) != 1:
        return None
    return found[0]


def _clear(row, item, wtd):
    """Exact pair across the two printed editions and two Customs groups."""
    code, _, base, mode, periods, flag = row
    if _problem(code, item, wtd) or flag or wtd.get("part_b") or mode != "UAE-1":
        return False
    normal = item["NML"]
    uae = item.get("UAE")
    if not uae or uae["formula"] != "1" or uae["factor"] or any(uae["other"]) or any(normal["other"]):
        return False
    if not (list(periods) == ["0"] and base in ("0", "5", "10")
            and wtd["pair"] == ["Free" if base == "0" else base, "Free"]):
        return False
    if normal["formula"] == "1":
        return base == "0" and not normal["factor"]
    return normal["formula"] == "3" and Decimal(normal["factor"]) == Decimal(base)


@lru_cache(maxsize=1)
def _book():
    raw = data.checked(FILES[1], data.MANIFEST["checks"][FILES[1]])
    if (raw["direction"] != "AE exports" or tuple(raw["dates"]) != DATES
            or raw["stamp"] != DAY + "T04:00:01+13:00"):
        raise RuntimeError("Invalid New Zealand source")
    table = defaultdict(list)
    for r in raw["rules"]:
        table[r["key"]].append(_rule(r))
    index, wtd = raw["index"], raw["working"]
    counts = Counter(items=len(index), rules=len(raw["rules"]), distinct_rules=len(table))
    approved = set()
    catalog = data._rows("NZ")
    if len(index) != len(catalog):
        raise RuntimeError("New Zealand index mismatch")
    for row in catalog:
        k, loc = row[:2]
        t, w = index[k], wtd.get(k)
        pos = f"D{t['detail']}-{t['letter']} N{t['NML']['row']}"
        if "UAE" in t:
            pos += f" U{t['UAE']['row']}"
        if pos != loc:
            raise RuntimeError("New Zealand locator mismatch")
        issue = _problem(k, t, w)
        counts[issue or "consistent"] += 1
        counts["levies"] += int(bool(t.get("levies")))
        counts["excise_references"] += int(bool(w and w.get("part_b")))
        term = _match(table, k) if k != "3800000000" else None
        if not issue and term:
            counts["matched_rule"] += 1
            counts["structured"] += int(term["structured"])
        if _clear(row, t, w):
            counts["simple_pair"] += 1
            if term and term["structured"]:
                approved.add(k)
                counts["paired_rule"] += 1
                counts["positive_pair"] += int(row[2] != "0")
            else:
                counts["special_rule" if term else "missing_rule"] += 1
        if (k, loc) in data.CHECKS["NZ"] and k not in approved:
            raise RuntimeError("New Zealand control drift")
    return index, wtd, dict(table), frozenset(approved), dict(counts)


def coverage():
    return dict(_book()[4])


def item(code):
    index, _, _, paired, _ = _book()
    x = index[code]
    return {"label": x["label"], "letter": x["letter"], "pair_cross_checked": code in paired}


def _origin(term):
    if not term:
        return None
    p = term["page"]
    return {**deepcopy(term), "sources": [
        _source(SOURCES[0], p, "MFAT · Annex 3-A"),
        _source(REGISTER["agreements"]["mfat"], p - 264),
        _source(REGISTER["agreements"]["moet"], p - 220),
    ]}


def references():
    docs = [*REGISTER["agreements"].values(),
            *(ed[k] for ed in REGISTER["tariffs"].values() for k in ("introduction", "excise"))]
    return [{**x, "pages": [1, x["pages"]]} for x in docs]


def detail(code, when, provided=None):
    index, wtd, table, approved, _ = _book()
    # One printed and one electronic code for ozone equipment. Keep both
    # locators as evidence of the disagreement, without substituting either.
    if code not in index and code not in wtd:
        return None
    electronic = OZONE[1] if code in OZONE else code
    printed = OZONE[0] if code in OZONE else code
    x = index[electronic]
    w = wtd.get(printed)
    issue = _problem(code, x, w)
    if not issue and provided and provided != x["letter"]:
        issue = "supplied_letter"
    stamp = when.isoformat()
    edition = DATES[int(stamp >= DATES[1])]
    pub = REGISTER["tariffs"][edition]
    in_window = DATES[0] <= stamp <= HORIZON
    matched = not issue and code in approved
    term = _match(table, code) if not issue else None
    structured = bool(term and term["structured"])
    published = bool(in_window and matched)
    pair = None
    if published:
        pair = {"normal": 0 if w["pair"][0] == "Free" else int(w["pair"][0]),
                "preference": 0, "edition": edition, "on": stamp}
    sources = []
    if w:
        section = w["section"]
        file = pub[section]
        title = "WTD · " + ("Excise A" if section == "excise" else "§ " + section[8:].upper())
        sources.append(_source(file, w["item_page"], title + " · " + edition))
        if w.get("key_page", w["item_page"]) != w["item_page"]:
            sources.append(_source(file, w["key_page"], title + " · statistical key"))
        for page in w.get("part_b", ()):
            sources.append(_source(pub["excise"], page, "WTD · Excise B · " + str(page)))
    sources += [_source(SOURCES[1], None), _source(SOURCES[0], 24, "MFAT · Annex 2A-a"),
                _source(SOURCES[2], 3), _source(pub["introduction"], 5, "WTD · Introduction"),
                _source(SOURCES[0], 244, "Art. 3.4 · VNM / RVC"),
                _source(SOURCES[0], 245, "Art. 3.6–7 · 15%"),
                _source(SOURCES[0], 246, "Art. 3.8 · processing"),
                _source(SOURCES[0], 251, "Art. 3.17–20 · transit / zones / proof"),
                _source(SOURCES[0], 253, "Art. 3.20–23 · proof"),
                _source(SOURCES[0], 257, "Art. 3.30 · filing"),
                _source(SOURCES[0], 261, "Art. 3.33 · records"),
                _source(SOURCES[0], 266, "Annex 3-A § A"),
                _source(SOURCES[3], 4)]
    return {"item": deepcopy(x), "printed": deepcopy(w), "issue": issue, "supplied": provided,
            "customs_code": electronic, "printed_code": printed if w else None,
            "snapshot": DAY, "date_in_scope": in_window, "edition": edition,
            "psr": _origin(term), "structured": structured,
            "status": "held" if issue else "outside" if not in_window else
                "special" if x["NML"]["formula"] not in ("1", "3") or w.get("part_b")
                or x["NML"]["formula"] == "1" and x["NML"]["factor"] else
                "normal" if "UAE" not in x else "review" if not matched else
                "snapshot" if stamp == DAY else "published",
            "cross_checked": matched, "pair": pair, "sources": sources}


def check(terms):
    """Supplement, never overwrite, the manually inspected control sample."""
    if not terms["cross_checked"]:
        return None
    rule = terms["psr"]
    return {"label": terms["item"]["label"], "rule_verified": True, "staging_verified": True,
            "stage_note": "Annex 2A-a p. 24. NML and explicit UAE formulas at 29 Dec 2026 "
                          "cross-checked against two WTD editions. Other charges excluded.",
            "rule_note": f"HS 2022 · Annex 3-A p. {rule['page']} · {rule['key']} · {rule['rule']}",
            "method": "NZ Customs and printed tariff · joint treaty cross-check",
            "edition": data.version("NZ"), "code": terms["customs_code"]}


def illustration(terms, value):
    """Explicit comparison on the research screen only, outside the point-in-time extract."""
    if not value or terms["status"] != "published" or not terms["pair"]:
        return None
    pair = terms["pair"]
    return rates.comparison(value, Decimal(pair["normal"]), Decimal(pair["preference"]))


def guidance(terms):
    problem = terms["issue"]
    if problem == "supplied_letter":
        return ["The supplied check letter differs. Reconfirm it with the importer before using the code.",
                "يختلف حرف التحقق الذي أرسلته. راجعه مع المستورد قبل استخدام الرمز."]
    if problem in ("letter", "code", "section"):
        return ["The printed and electronic tariff records disagree. Ask NZ Customs to confirm the item and key.",
                "يختلف سجل التعرفة المطبوع عن الإلكتروني. اطلب من جمارك نيوزيلندا تأكيد البند والمفتاح."]
    if problem in ("special", "domestic"):
        return ["This special statistical or domestic item cannot be used for an import comparison.",
                "لا يصلح هذا البند الإحصائي أو المحلي الخاص لمقارنة رسوم الاستيراد."]
    state = terms["status"]
    if state == "outside":
        return ["The date is outside the checked editions. Use the references for research only.",
                "يقع التاريخ خارج الإصدارات المراجعة. استخدم المراجع للبحث فقط."]
    if state == "special":
        return ["Check excise, units and formula terms. No simple percentage comparison.",
                "تحقق من الضريبة الانتقائية والوحدات وصيغة الرسوم. لا تكفي النسبة المئوية وحدها."]
    if state == "normal":
        return ["Only the normal Customs record is present. No separate UAE rate or saving assumed.",
                "تتوفر المعاملة العادية فقط في السجل. لم نفترض رسماً منفصلاً للإمارات أو وفراً."]
    if state == "review":
        return ["The rate record needs a separate rule or conditions review before comparison.",
                "يحتاج سجل التعرفة إلى مراجعة مستقلة للقاعدة أو الشروط قبل المقارنة."]
    if state == "published":
        pair = terms["pair"]
        return [f"Printed schedule scenario only. Normal {pair['normal']}%, qualifying UAE goods 0%. "
                "Confirm the import-day record, origin and other charges.",
                f"سيناريو الجدول المنشور فقط. العادي {pair['normal']}٪ وللسلع الإماراتية المؤهلة 0٪. "
                "تحقق من السجل في يوم الاستيراد والمنشأ والرسوم الأخرى."]
    return ["Customs snapshot matched to both printed editions. Verify origin, processing, transit and other charges.",
            "طابقنا سجل الجمارك بالإصدارين المطبوعين. تحقق من المنشأ والتصنيع والعبور والرسوم الأخرى."]
