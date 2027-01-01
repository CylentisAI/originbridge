"""Korean publications for UAE goods. A dated basic-duty check, never a declaration.

The treaty uses HSK 2022. The implementing decree prints annual percentages
under a newer nomenclature. A third source, Korea Customs Service, publishes
the ordinary tariff. A row from one cannot fill a gap in another.
"""
from __future__ import annotations
from collections import Counter
from copy import deepcopy
from datetime import date, timedelta
from decimal import Decimal, ROUND_FLOOR
from functools import lru_cache
import re

from cepa import national_data as data, national_rates as rates

FIRST = date(2026, 5, 1)
LAST = date(2026, 12, 31)  # KCS annual workbook boundary, not treaty expiry
PINS = {
    "kr-sources.json": "fd4d26cb5ea2813024a27fa63f2d63a07b1345a40a687f29feb00c9309a8f9b8",
    "kr-checked.json.gz": "ab0adfab5d14cd63b93c9bb8b7a7fe39f6624c01d1748fecee442c8793ec4c52",
}
MANUAL = {code: row for (code, _), row in data.CHECKS["KR"].items()}
REGISTRY = data.checked("kr-sources.json", PINS["kr-sources.json"])
NUMBER = re.compile(r"[0-9]+(?:\.[0-9]+)?")
# The customs law editions for each published duty window.
LAW50 = (("2026-04-01", "KR-art50-May.txt"), ("2026-07-01", "KR-art50-July.txt"), ("2026-10-02", "KR-law-50"))


def _source(name, page=None, *, row=None, column=None, title=None):
    item = REGISTRY["sources"][name]
    src = {
        "title": title or item["title"],
        "url": item["url"] + (f"#page={page}" if page else ""),
        "sha256": item["sha256"],
        "page": page,
    }
    if row is not None:
        sheet = {"KR-HSK.xlsx": "Sheet 1", "KR-ordinary.xlsx": "2.12", "KR-fta-17-9.xlsx": "협정관세율"}[name]
        src.update(row=row, sheet=sheet, column=column)
        src["title"] += f" · {sheet} · {column or ''}{row}"
    if "credit" in item:
        src.update(credit=item["credit"], license=item["license"])
    return src


def references():
    return [
        {**item, "file": name, "pages": [1, item["pages"]] if item.get("pages") else None}
        for name, item in REGISTRY["sources"].items()
    ]


def _decimal(v):
    return Decimal(v) if isinstance(v, str) and NUMBER.fullmatch(v) else None


def _number(v):
    n = _decimal(v)
    return float(n) if n is not None else None


def _normalized(s):
    return re.sub("[^0-9a-z]", "", s.lower())


@lru_cache(maxsize=1)
def _book():
    if {k: v for k, v in data.MANIFEST["checks"].items() if k.startswith("kr-")} != PINS:
        raise RuntimeError("Korea evidence edition is not the pinned release")
    doc = data.checked("kr-checked.json.gz", PINS["kr-checked.json.gz"])
    legal = doc["legal"]
    annex = doc["annex"]
    if (
        any(row["schema"] != 1 or row["direction"] != "AE-KR" for row in [doc, REGISTRY])
        or len(legal) != 11326
        or len(annex) != 11293
        or len(REGISTRY["rules"]) != 72
        or legal.keys() != doc["hsk"].keys()
        or legal.keys() != doc["kcs"].keys()
        or len(legal.keys() & annex.keys()) != 11267
        or not MANUAL.keys() <= legal.keys() & annex.keys()
    ):
        raise RuntimeError("Korea publication coverage mismatch")
    doc["scope_review"] = {
        code
        for code in annex.keys() & legal.keys()
        if doc["hsk"][code][1] > "2022-12-31"
        or _normalized(doc["hsk"][code][-1]) != _normalized(annex[code][0][3])
    }
    return doc


def _label(code, doc):
    if code in MANUAL:
        return MANUAL[code]["label"]
    if code in doc["hsk"]:
        return doc["hsk"][code][-1]
    if code in doc["annex"]:
        return doc["annex"][code][0][3]
    return None


def label(code):
    return _label(code, _book())


def matches(prefix, on, limit=8):
    """Codes from the published Korean implementing schedule. No inferred current replacement."""
    if on < FIRST or not isinstance(prefix, str) or not re.fullmatch("[0-9]{0,10}", prefix):
        return [], 0
    codes = [code for code in _book()["legal"] if code.startswith(prefix)]
    return codes[: max(0, limit)], len(codes)


def _headings(code, doc):
    return [
        {"key": code[:n], "label": row[1], "source": _source("KR-fta-17-9.xlsx", row=row[0], column="B")}
        for n in range(4, 10)
        if (row := doc["headings"].get(code[:n]))
    ]


def _catalogue(code, doc):
    if not (entry := doc["hsk"].get(code)):
        return None
    row, start, through, ko, en = entry
    return {
        "start": start,
        "through": through,
        "ko": ko,
        "en": en,
        "source": _source("KR-HSK.xlsx", row=row, column="E"),
    }


def _rule_key(code):
    return next((code[:n] for n in (6, 4, 2) if code[:n] in REGISTRY["rules"]), None)


def _precious(code):
    # 7106.91 and 7108.12 expressly cover unwrought forms. Monetary gold
    # and several platinum-group lines do not resolve physical form alone.
    if code.startswith(("710691", "710812")):
        return "unwrought"
    if code.startswith(("710820", "711011", "711021", "711031", "711041")):
        return "review"
    return "other"


def _origin(code, doc):
    key = _rule_key(code)
    if key:
        kind, page, parallel, law = REGISTRY["rules"][key]
    else:
        kind, page, parallel, law = "general", 550, 4, 2
    src = [
        _source("KR.pdf", page, title="CEPA · Annex 3-A" if key else "CEPA · Article 3.4(1)"),
        _source("KR-origin-en.pdf", parallel),
        _source("KR-origin-law.pdf", law),
    ]
    if key == "94":
        src.append(_source("KR.pdf", 578))
    if key:
        src.extend([_source("KR.pdf", 570), _source("KR.pdf", 571), _source("KR-origin-law.pdf", 7)])
    # Unconditional routes only in ctc/fob/exw. Keep every printed exception in
    # conditions, even where a different, unconditional numerical route exists.
    shift = None
    threshold = None
    review = None
    conditions = {}
    shift_options = {}
    en = ar = ""
    if kind == "wo":
        en = "Wholly obtained under Article 3.3"
        ar = "الحصول على السلعة بالكامل وفق المادة 3.3"
        src.extend([_source("KR.pdf", 549), _source("KR.pdf", 550), _source("KR-origin-law.pdf", 1)])
    elif kind == "parts":
        threshold = 40
        shift_options = {"same_heading": "CTSH", "otherwise": "CTH"}
        conditions["parts_same_heading"] = True
        en = "CTSH when the good and its parts or accessories share a heading, otherwise CTH"
        ar = "تغيّر البند الفرعي عند اشتراك السلعة وأجزائها أو ملحقاتها في بند واحد، وإلا فتغيّر البند"
    elif kind == "cc_except_rice":
        shift = "CC"
        conditions["exclude_from_shift"] = ["1006"]
    elif kind in {"cth_except_ginseng", "cc_except_ginseng_or_qvc"}:
        shift = "CTH" if key == "13" else "CC"
        conditions["exclude_from_shift"] = ["121120"] if key == "13" else ["121120", "130219"]
        conditions["limited_to"] = "ginseng"
        if key != "13":
            threshold = 40
    elif kind == "milk_exception":
        shift, threshold = "CC", 40
        conditions.update(exclude_from_shift=["04"], exclude_from_qvc=["04"])
    elif kind == "laver_exception":
        shift = "CC"
        if code == "2008995010":
            conditions.update(product="laver", exclude_from_shift=["121221", "121229"])
        else:
            conditions["product"] = "other_than_laver"
            threshold = 40
        if code in doc["hsk"]:
            src.append(_catalogue(code, doc)["source"])
    elif kind == "precious":
        shift = "CTSH"
        scope = _precious(code)
        conditions["form"] = scope
        src.append(_source("KR.pdf", 854, title="Article 18.6 · authentic texts"))
        if scope == "unwrought":
            conditions["process_alternatives"] = [
                "electrolytic_thermal_or_chemical_separation",
                "fusion_or_alloying",
                "purification",
            ]
            en = "CTSH or specified separation, fusion or alloying, or purification of unwrought metal"
            ar = "تغيّر البند الفرعي أو الفصل أو الصهر أو تكوين سبيكة أو التنقية وفق شروط المعدن غير المشغول"
        elif scope == "review":
            en = "Confirm unwrought form before choosing the alternative to CTSH"
            ar = "تحقق مما إذا كان المعدن غير مشغول قبل اختيار بديل تغيّر البند الفرعي"
            review = "precious_scope"
        else:
            threshold = 40
        if code in doc["hsk"]:
            src.extend(
                [
                    _catalogue(code, doc)["source"],
                    *(h["source"] for h in _headings(code, doc) if len(h["key"]) == 6),
                ]
            )
    elif kind == "petroleum":
        shift, threshold = "CTH", 40
        conditions["process_alternatives"] = [
            "chemical_reaction",
            "atmospheric_distillation",
            "vacuum_distillation",
        ]
        src.append(_source("KR.pdf", 554, title="Article 3.8(2)(b) · chemical reaction"))
    else:
        shift = {
            "general": "CTH",
            "cth": "CTH",
            "cc_or_qvc": "CC",
            "ctsh": "CTSH",
            "ctsh_or_qvc": "CTSH",
            "ctsh_or_qvc30": "CTSH",
        }[kind]
        if kind not in {"cth", "ctsh"}:
            threshold = 30 if kind == "ctsh_or_qvc30" else 40
    if not en:
        en = shift
        ar = {"CC": "تغيّر الفصل", "CTH": "تغيّر البند", "CTSH": "تغيّر البند الفرعي"}[shift]
    if excludes := conditions.get("exclude_from_shift"):
        ids = ", ".join(excludes)
        en += " except from " + ("ginseng products of " if conditions.get("limited_to") else "") + ids
        ar += " باستثناء " + ("منتجات الجنسنغ من " if conditions.get("limited_to") else "") + ids
    if threshold:
        en += f" or QVC ≥ {threshold}% FOB or {threshold-5}% EXW"
        ar += f" أو قيمة مؤهلة لا تقل عن {threshold}٪ من FOB أو {threshold-5}٪ من سعر تسليم المصنع"
    if conditions.get("exclude_from_qvc"):
        en += " with the chapter 04 exception on both routes"
        ar += " مع تطبيق استثناء مواد الفصل 04 على كلا الخيارين"
    if kind == "petroleum":
        en += " or specified chemical reaction or atmospheric or vacuum distillation"
        ar += " أو التفاعل الكيميائي المحدد أو التقطير الجوي أو التقطير بالتفريغ"
    if kind == "general":
        en += " · unlisted in Annex 3-A"
        ar += " · غير مدرج في الملحق 3-A"
    ctc = None if review or excludes else shift
    fob = None if review or conditions.get("exclude_from_qvc") else threshold
    textile = 50 <= int(code[:2]) <= 63
    if kind != "wo":
        src.extend(
            [
                _source("KR.pdf", 550, title="Article 3.4 · QVC and prices"),
                _source("KR.pdf", 551, title="Article 3.4 · VNM"),
                _source("KR.pdf", 552, title="Articles 3.7–3.8 · tolerance and processing"),
                _source("KR-origin-law.pdf", 2),
                _source("KR-origin-law.pdf", 3),
                _source("KR-origin-law.pdf", 5),
            ]
        )
    return {
        "key": key or "Art. 3.4(1)",
        "page": page,
        "specific": bool(key),
        "kind": kind,
        "issue": review,
        "rule": en,
        "rule_ar": ar,
        "summary": [en, ar],
        "structured": not review,
        "ctc": ctc,
        "shift": shift,
        "shift_options": shift_options,
        "conditions": conditions,
        "fob": fob,
        "exw": fob - 5 if fob else None,
        "thresholds": {"FOB": threshold, "EXW": threshold - 5} if threshold else {},
        "tolerance": (10 if textile else 15) if ctc else None,
        "tolerance_basis": "EXW" if ctc else None,
        "weight_tolerance": 10 if textile and ctc else None,
        "sources": _unique(src),
        "shipment_verified": False,
    }


def _unique(sources):
    result = {}
    for row in sources:
        result.setdefault((row["url"], row.get("sheet"), row.get("row"), row.get("column")), row)
    return list(result.values())


def _category(raw):
    return "TR" if raw.startswith("TR") else raw or None


def _rate(base, category, year):
    value = _decimal(base)
    if value is None or not year or category in {None, "X"}:
        return None
    if category == "A":
        return Decimal(0)
    if category not in {"B", "C", "TR"}:
        return None
    if category == "TR" and year >= 5:
        # Paragraph 1(d) fixes the endpoint at exactly half of base.
        # Paragraph 3 expressly refers to interim staged rates only.
        return value / 2
    n = 5 if category == "B" else 10
    steps = min(year, 5 if category == "TR" else n)
    return (value * (n - steps) / n).quantize(Decimal("0.1"), rounding=ROUND_FLOOR)


def _commitment(code, row, year, split):
    page, standalone, serial, title, base, raw = row
    category = _category(raw)
    selected = _rate(base, category, year)
    return {
        "label": title,
        "category": category,
        "category_raw": raw,
        "base_raw": base,
        "base_year": 2021 if split and base else 2022 if base else None,
        "base_pct": _number(base),
        "scheduled_pct": float(selected) if selected is not None else None,
        "english": {"code": code, "serial": serial, "source": _source("KR-a.pdf", standalone)},
        "source": _source("KR.pdf", page),
    }


def _quota_rows(code, stamp):
    return [v for v in REGISTRY["quotas"] if v["start"] <= stamp <= v["through"] and code[:6] in v["codes"]]


def _quota(code, stamp):
    return [
        {
            "hs6": code[:6],
            "start": v["start"],
            "through": v["through"],
            "annex": v["annex"],
            "source": _source(f"KR-71-{v['annex']}.pdf", page),
        }
        for v in _quota_rows(code, stamp)
        for page in v["codes"][code[:6]]
    ]


def _active(rows, stamp):
    compact = stamp.replace("-", "")
    return [r for r in rows if r[7] <= compact <= r[8]]


def _plain(row):
    return _decimal(row[2]) is not None and not (row[3] or row[4] or row[6])


def _ordinary(code, stamp, doc):
    """KCS A is basic. C has priority only when lower. Conditional rates
    and special measures aren't prices for an unspecified shipment."""
    rows = _active(doc["kcs"][code], stamp)
    main = [w for w in rows if w[1] in {"A", "C"}]
    flags = []
    if not main or any(not _plain(r) or r[5] != "1" for r in main):
        flags.append("ordinary_condition")
        choice = None
    else:
        choice = min(main, key=lambda r: (Decimal(r[2]), r[1]))
    for r in rows:
        tag = r[1]
        if tag in {"A", "C"}:
            continue
        # These competing concessions have priority only if lower. A higher
        # simple offer cannot undercut A/C even if its country test is met.
        if tag in {"F", "D", "G1", "G2"} and choice and _plain(r) and Decimal(r[2]) >= Decimal(choice[2]):
            continue
        flags.append("quota" if tag.startswith(("P", "W")) else "special_measure")
    if _quota_rows(code, stamp):
        flags.append("quota")
    return (None if flags else choice), list(dict.fromkeys(flags))


def _verdict(code, when, doc):
    """Return the first controlling decision, all adjacent issues and any
    reliable ordinary row. The treaty calculation is checked on every read."""
    if when < FIRST:
        return "before_entry", ["before_entry"], None
    treaty = doc["annex"].get(code)
    legal = doc["legal"].get(code)
    if not legal:
        return "source_warning", ["no_statutory_link"], None
    if not treaty:
        return "source_warning", ["no_treaty_link"], None
    flags = []
    ordinary = None
    if when <= LAST:
        ordinary, flags = _ordinary(code, when.isoformat(), doc)
    if len(legal) > 1 or len(treaty) > 1:
        return "split", ["product_split", *flags], None
    base, raw = treaty[0][-2:]
    category = _category(raw)
    year = when.year - FIRST.year + 1
    amount = legal[0][2][min(year, 10) - 1]
    if _decimal(base) is None or _decimal(amount) is None:
        flags.insert(0, "compound")
    if code in doc["scope_review"]:
        flags.insert(0, "changed_scope")
    if category == "X":
        return "excluded", ["frozen_base", *flags], None
    if "changed_scope" in flags:
        return "conditions", flags, None
    if "quota" in flags:
        return "quota", ["quota", *(f for f in flags if f != "quota")], None
    if flags:
        return "conditions", flags, None
    pref = _rate(base, category, year)
    if pref is None or pref != _decimal(amount):
        if category == "TR" and year >= 5:
            return "stage_review", ["tr_endpoint"], None
        return "stage_review", ["rate_disagreement"], None
    if _rule_key(code) in {"7106", "7108", "7110"} and _precious(code) == "review":
        return "rule_review", ["precious_scope"], None
    if when > LAST:
        return "rate_only", ["future_ordinary"], None
    if not ordinary:
        return "conditions", ["ordinary_condition"], None
    if _decimal(ordinary[2]) < pref:
        return "conditions", ["lower_ordinary"], ordinary
    return "comparison", [], ordinary


def _period(when):
    if when < FIRST:
        return None
    return min(10, when.year - FIRST.year + 1)


def _term(when):
    year = _period(when)
    if not year:
        return {}
    return {
        "start": FIRST.isoformat() if year == 1 else f"{FIRST.year+year-1}-01-01",
        "through": f"{FIRST.year+year-1}-12-31" if year < 10 else None,
    }


def _published(row):
    n, tag, pct, amount, minimum, group, use, start, end = row
    return {
        "raw": pct,
        "pct": _number(pct) if _plain(row) else None,
        "tag": tag,
        "use": use or None,
        "unit_amount": amount or None,
        "base_price": minimum or None,
        "group": group,
        "start": date.fromisoformat(start).isoformat(),
        "through": date.fromisoformat(end).isoformat(),
        "source": _source("KR-ordinary.xlsx", row=n, column="C"),
    }


def _statute(code, when, doc, selected):
    lines = doc["legal"].get(code)
    year = _period(when)
    if not lines or not year:
        return None
    current = _term(when)
    ordinary = doc["kcs"][code]
    items = []
    for n, title, values in lines:
        raw = values[year - 1] if values else ""
        items.append(
            {
                **current,
                "label": title,
                "years": list(values),
                "raw": raw,
                "pct": _number(raw),
                "source": _source("KR-fta-17-9.xlsx", row=n, column=chr(66 + year) if values else "B"),
            }
        )
    return {
        **current,
        "file": "KR-fta-17-9.xlsx",
        "label": lines[0][1],
        "application": _source("KR-current.txt"),
        "general": _published(selected) if selected else None,
        "ordinary": [_published(r) for r in _active(ordinary, when.isoformat())] if when <= LAST else [],
        "ae": [item for item in items if item["raw"]],
        "rows": items,
    }


def _window(code, when):
    start = FIRST
    end = LAST
    # Do not let a pair valid today appear to apply during a later or
    # previous temporary Article 71 measure for the same HS6.
    for row in REGISTRY["quotas"]:
        if code[:6] not in row["codes"]:
            continue
        lo = date.fromisoformat(row["start"])
        hi = date.fromisoformat(row["through"])
        if when < lo:
            end = min(end, lo - timedelta(days=1))
        elif when > hi:
            start = max(start, hi + timedelta(days=1))
    return start.isoformat(), end.isoformat()


def _pair(code, when, statute):
    normal = statute["general"]
    pref = statute["ae"][0]
    start, end = _window(code, when)
    return {
        "normal": normal["pct"],
        "preference": pref["pct"],
        "on": when.isoformat(),
        "edition": start,
        "through": end,
        "normal_source": normal["source"],
        "preference_source": pref["source"],
        "normal_tag": normal["tag"],
        "equal": normal["pct"] == pref["pct"],
    }


def _variants(status, items, legal):
    # No ordinal pairing between language editions. Some paths were
    # consolidated or split again in the implementing tariff.
    if status != "split":
        return []
    return [
        {"scope": item["label"], "category": item["category"], "treaty": item, "ae": None}
        for item in items
        if item["category"]
    ] + [{"scope": item["label"], "category": None, "treaty": None, "ae": item} for item in legal["ae"]]


def _sources(terms):
    items = []
    if pair := terms["pair"]:
        items.extend([pair["normal_source"], pair["preference_source"]])
    if stat := terms["statutory"]:
        items.extend([x["source"] for x in stat["rows"]])
        items.extend([x["source"] for x in stat["ordinary"]])
        items.extend([stat["application"], _source("KR-fta-17-9.pdf", 1)])
        if stat["ordinary"]:
            art = next(name for stamp, name in reversed(LAW50) if terms["on"] >= stamp)
            items.extend(
                [
                    _source("KR-priority"),
                    _source(art),
                    _source("KR-article5-current.txt"),
                    _source("KR.pdf", 9, title="CEPA · Article 2.4 · lower applied MFN"),
                    _source("KR-apta"),
                ]
            )
    if catalog := terms["classification"]:
        items.append(catalog["source"])
    for item in terms["commitments"]:
        items.extend([item["english"]["source"], item["source"]])
    items.extend([q["source"] for q in terms["quota"]])
    items.extend(terms["psr"]["sources"])
    items.extend(
        [
            _source("KR.pdf", 17, title="Annex 2-A-1 · reductions and rounding"),
            _source("KR.pdf", 18, title="Annex 2-A-1 · calendar"),
            _source("KR-entry.html"),
            _source("KR-operations.pdf", 1),
        ]
    )
    return _unique(items)


def detail(code, when):
    if not isinstance(code, str) or not re.fullmatch("[0-9]{10}", code):
        return None
    doc = _book()
    if code not in doc["legal"] and code not in doc["annex"]:
        return None
    status, flags, ordinary = _verdict(code, when, doc)
    year = _period(when)
    statute = _statute(code, when, doc, ordinary)
    rows = doc["annex"].get(code, [])
    commitments = [_commitment(code, r, year, len(rows) > 1) for r in rows]
    one = commitments[0] if len(commitments) == 1 else None
    psr = _origin(code, doc)
    pair = _pair(code, when, statute) if status == "comparison" else None
    matched = status in {"comparison", "rate_only", "rule_review"} or flags in (
        ["frozen_base"],
        ["lower_ordinary"],
    )
    year_label = f"Year {year}" if year != 10 else "Year 10+"
    out = {
        "code": code,
        "on": when.isoformat(),
        "label": _label(code, doc),
        "headings": _headings(code, doc),
        "status": status,
        "issue": flags[0] if flags else None,
        "controls": flags,
        "category": "split" if len(rows) > 1 else one["category"] if one else None,
        "period": year_label if year and (statute or rows) else None,
        "edition": statute["start"] if statute else None,
        "edition_sha256": PINS["kr-checked.json.gz"],
        "date_in_scope": FIRST <= when <= LAST,
        "cross_checked": matched,
        "individually_checked": code in MANUAL,
        "general_pct": _number(ordinary[2]) if ordinary else None,
        "base_pct": one["base_pct"] if one and matched else None,
        "preference_pct": one["scheduled_pct"]
        if status in {"comparison", "rate_only", "rule_review"}
        else None,
        "ae_text": [a["raw"] for a in statute["ae"]] if statute else [],
        "treaty": one,
        "commitments": commitments,
        "statutory": statute,
        "pair": pair,
        "classification": _catalogue(code, doc),
        "quota": _quota(code, when.isoformat()) if FIRST <= when <= LAST else [],
        "variants": _variants(status, commitments, statute),
        "psr": psr,
        "structured": psr["structured"],
        "declaration_selected": False,
    }
    out["sources"] = _sources(out)
    return out


def stage(terms):
    def dec(v):
        return None if v is None else Decimal(str(v))

    return (
        terms["status"],
        dec(terms["base_pct"]),
        dec(terms["preference_pct"]),
        terms["period"] if terms["status"] in {"comparison", "rate_only", "rule_review"} else None,
    )


def check(terms):
    if not terms["cross_checked"]:
        return None
    item = terms["treaty"]
    law = terms["statutory"]["ae"][0]["source"]
    psr = terms["psr"]
    return {
        "label": terms["label"],
        "rule_verified": psr["structured"],
        "staging_verified": True,
        "method": "Korean CEPA · Annex 2-A-1 and FTA Customs Decree Annex 17-9",
        "edition": data.version("KR"),
        "code": terms["code"],
        "stage_note": f"Annex 2-A-1 · serial {item['english']['serial']} · p. {item['english']['source']['page']} · {terms['period']} · Annex 17-9 · {law['sheet']} {law['column']}{law['row']}.",
        "rule_note": f"HS 2022 · {psr['key']} · {psr['rule']} · CEPA p. {psr['page']}.",
    }


def illustration(terms, value):
    pair = terms["pair"]
    if terms["status"] != "comparison" or not pair:
        return None
    return rates.comparison(value, Decimal(str(pair["normal"])), Decimal(str(pair["preference"])))


GUIDES = {
    "before_entry": [
        "Korea's CEPA entered into force on 1 May 2026.",
        "دخلت اتفاقية كوريا حيز النفاذ في 1 مايو 2026.",
    ],
    "no_statutory_link": [
        "The treaty code is absent from the 2026 implementing schedule. Confirm its current Korean classification.",
        "رمز الاتفاقية لا يظهر في جدول التنفيذ لعام 2026. تحقّق من التصنيف الكوري الساري.",
    ],
    "no_treaty_link": [
        "The Korean tariff lists this code. Confirm how it maps to the 2022 treaty before using its published rate.",
        "الرمز وارد في التعرفة الكورية. تحقّق من مطابقته لجدول الاتفاقية لعام 2022 قبل استخدام النسبة المنشورة.",
    ],
    "changed_scope": [
        "The catalogue date or English title changed. Confirm the scope against the 2022 treaty description.",
        "تغيّر تاريخ البند في الدليل أو اسمه الإنجليزي. طابق نطاقه مع وصف الاتفاقية لعام 2022.",
    ],
    "product_split": [
        "Check the product and use against both sets of subentries. The two publications may group them differently.",
        "طابق السلعة واستخدامها مع التفريعات في كلا الجدولين، فقد تختلف طريقة التجميع بينهما.",
    ],
    "quota": [
        "A quota or temporary duty measure may cover part of this group. Confirm dates, product and allocation before pricing.",
        "قد تشمل الحصة أو المعاملة الجمركية المؤقتة بعض سلع هذه المجموعة. تحقق من التواريخ والسلعة والتخصيص قبل التسعير.",
    ],
    "frozen_base": [
        "Category X keeps its printed base. Check the applicable ordinary rate and any quantities or controls.",
        "تُبقي الفئة X على رسم الأساس المطبوع. تحقق من الرسم العادي والكميات وأي ضوابط سارية.",
    ],
    "compound": [
        "Check the value, quantity and specific duty terms. A percentage alone cannot price this provision.",
        "راجع القيمة والكمية وشروط الرسم النوعي. لا تكفي النسبة المئوية لتسعير هذا البند.",
    ],
    "ordinary_condition": [
        "Confirm the tariff unit, use and ordinary duty with Korea Customs.",
        "تحقق من وحدة التعرفة والاستخدام والرسم العادي مع الجمارك الكورية.",
    ],
    "special_measure": [
        "Review any competing, adjusted or special duty with Korea Customs.",
        "راجع أي رسم منافس أو معدل أو خاص مع الجمارك الكورية.",
    ],
    "precious_scope": [
        "Confirm physical form. Unwrought metal has different process alternatives.",
        "تحقق من شكل المعدن. تختلف بدائل التصنيع للمعدن غير المشغول.",
    ],
    "future_ordinary": [
        "The published annual schedule applies conditionally. Recheck the Korean code and ordinary rate after the 2026 customs edition.",
        "يبيّن الجدول المنشور النسبة السنوية المشروطة. أعد التحقق من الرمز الكوري والرسم العادي بعد إصدار الجمارك لعام 2026.",
    ],
    "tr_endpoint": [
        "Half of 0.5% is 0.25%. Korea prints 0.2% from year five. Confirm how the interim rounding rule applies to the final rate.",
        "نصف 0.5٪ هو 0.25٪. يورد جدول كوريا نسبة 0.2٪ من السنة الخامسة. تحقق من تطبيق قاعدة تقريب المراحل على النسبة النهائية.",
    ],
    "rate_disagreement": [
        "The statutory and treaty stages differ. Confirm the applicable rate with Korea Customs.",
        "تختلف مرحلة التعرفة القانونية عن الاتفاقية. تأكد من النسبة السارية لدى الجمارك الكورية.",
    ],
    "lower_ordinary": [
        "The published ordinary rate is lower and takes priority. The CEPA stage gives no extra relief.",
        "الرسم العادي المنشور أقل وله الأولوية. لا تمنح هذه المرحلة من الاتفاقية وفراً إضافياً.",
    ],
    "equal": [
        "The published rates are equal. Ordinary treatment has priority unless equal CEPA treatment is requested. No tariff saving.",
        "النسبتان المنشورتان متساويتان. الأولوية للرسم العادي ما لم يُطلب تطبيق الرسم الاتفاقي المساوي. لا يوجد وفر جمركي.",
    ],
    "comparison": [
        "Korea Customs 2026 basic duty only. Recheck current measures, classification and origin proof before filing.",
        "المقارنة للرسم الأساسي لدى الجمارك الكورية لعام 2026 فقط. تحقق من التدابير السارية والتصنيف وإثبات المنشأ قبل تقديم البيان.",
    ],
}


def guidance(terms):
    key = terms["issue"] or ("equal" if terms["pair"] and terms["pair"]["equal"] else "comparison")
    return list(GUIDES[key])


@lru_cache(maxsize=1)
def _counts():
    doc = _book()
    groups = []
    # Bound each count to the periods actually screened. Post-2026
    # projections never add to a published ordinary-rate comparison count.
    cuts = set([FIRST, LAST + timedelta(days=1)])
    for q in REGISTRY["quotas"]:
        cuts.update(
            day
            for day in [date.fromisoformat(q["start"]), date.fromisoformat(q["through"]) + timedelta(days=1)]
            if FIRST <= day <= LAST
        )
    cuts = sorted(cuts)
    for start, end in zip(cuts, cuts[1:]):
        counts = Counter(_verdict(code, start, doc)[0] for code in doc["legal"])
        groups.append(
            {
                "start": start.isoformat(),
                "through": (end - timedelta(days=1)).isoformat(),
                "codes": len(doc["legal"]),
                "statuses": dict(sorted(counts.items())),
                "pairs": counts["comparison"],
            }
        )
    return {
        "annex_rows": sum(len(v) for v in doc["annex"].values()),
        "annex_codes": len(doc["annex"]),
        "treaty_paths": sum(bool(r[-1]) for v in doc["annex"].values() for r in v),
        "treaty_only": len(doc["annex"].keys() - doc["legal"].keys()),
        "statutory_only": len(doc["legal"].keys() - doc["annex"].keys()),
        "heading_labels": len(doc["headings"]),
        "distinct_codes": len(doc["legal"]),
        "psr_entries": len(REGISTRY["rules"]),
        "article_3_4_default": True,
        "manual": len(MANUAL),
        "matched_ten_year_schedules": REGISTRY["matched"],
        "statutory_paths": sum(bool(r[-1]) for v in doc["legal"].values() for r in v),
        "quotas": len(REGISTRY["quotas"]),
        "splits": sum(len(v) > 1 for v in doc["legal"].values()),
        "edition_sha256": PINS["kr-checked.json.gz"],
        "editions": groups,
    }


def coverage():
    return deepcopy(_counts())
