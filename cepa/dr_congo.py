"""DR Congo treatment of UAE goods under the English CEPA text and fiscal publications.

The base printed twice in Annex 2A represents 1 January 2024. Only a
separate, carried-forward import provision can support an ordinary comparison
in this edition. Article 2.18(5) preserves a lower MFN during elimination.
"""
from __future__ import annotations

from collections import Counter
from copy import deepcopy
from datetime import date
from decimal import Decimal
from functools import lru_cache
import re

from cepa import national_data as data, national_rates as rates

FIRST = date(2026, 10, 30)
LAST = date(2026, 12, 31)  # End of this fiscal comparison and unambiguous first calendar interval.
PINS = {
    "cd-sources.json": "a68d7660f9c8aa6cba5da9abd27f935f52fc7b1c9002f1030ab9de1d8e0220cf",
    "cd-checked.json.gz": "c4106ff814be0dabb14b9c77984e5f515eb986b6193da7c02c6fe64fbc5216ab",
}
REGISTRY = data.checked("cd-sources.json", PINS["cd-sources.json"])
MANUAL = {code: row for (code, _), row in data.CHECKS["CD"].items()}


@lru_cache(maxsize=1)
def _book():
    if {k: v for k, v in data.MANIFEST["checks"].items() if k.startswith("cd-")} != PINS:
        raise RuntimeError("DR Congo evidence edition is not the pinned release")
    doc = data.checked("cd-checked.json.gz", PINS["cd-checked.json.gz"])
    annex, statute = doc["annex"], doc["national"]
    if (
        any(x["schema"] != 1 or x["direction"] != "AE-CD" or x["hs"] != 2022 for x in (doc, REGISTRY))
        or len(annex) != 6450
        or len(statute) != 116
        or len(statute.keys() & annex.keys()) != 100
        or len(REGISTRY["selectors"]) != 67
        or len(REGISTRY["rules"]) != 37
        or doc["annex_sha256"] != REGISTRY["annex_sha256"]
        or not MANUAL.keys() <= annex.keys()
        or set(doc["rules"]) != {k[:4] for k in annex} | {"0901"}
    ):
        raise RuntimeError("DR Congo publication coverage mismatch")
    return doc


def _source(name="CD.pdf", page=None, title=None):
    item = REGISTRY["sources"][name]
    return {
        "title": title or item["title"],
        "url": item["url"] + (f"#page={page}" if page else ""),
        "sha256": item["sha256"],
        "page": page,
    }


def _agreement(page, title):
    return _source("CD.pdf", page, title)


def references():
    return [
        {**item, "file": name, "pages": [1, item["pages"]] if item.get("pages") else None}
        for name, item in REGISTRY["sources"].items()
    ]


def _unique(items):
    seen = set()
    result = []
    for item in items:
        key = item["url"]
        if key not in seen:
            result.append(item)
            seen.add(key)
    return result


def label(code):
    doc = _book()
    if code in MANUAL:
        return MANUAL[code]["label"]
    if code in doc["annex"]:
        return doc["annex"][code][1]
    if code in doc["national"]:
        return REGISTRY["selectors"][doc["national"][code]]["label"]
    return None


def matches(prefix, on, limit=8):
    """Only known eight-digit selectors. Never expand a four-digit heading into an invented suffix."""
    if not FIRST <= on <= LAST or not isinstance(prefix, str) or not re.fullmatch("[0-9]{0,8}", prefix):
        return [], 0
    doc = _book()
    # Neither book is exhaustive. A domestic-only selector must never
    # replace more specific treaty lines in the family list.
    codes = sorted(code for code in doc["national"].keys() | doc["annex"].keys() if code.startswith(prefix))
    return codes[: max(0, limit)], len(codes)


def _specific(code, route):
    # Article 3.4(2) gives priority to the specific table. Annex 3A Note 4
    # confines an ex row to its description. Where two readings share
    # an independent value test, present that alone until the scope is known.
    shift, value, concurrent = "CTH", 35, None
    trace = []
    caution = []
    operation = None
    if route.startswith("wo"):
        trace = list(map(int, route[2:].split(",")))
        shift = value = None
    elif route == "chapter":
        shift = "CC"
    elif route in {"subheading", "coffee", "sugar", "oil", "joint"}:
        shift = "CTSH"
        if route == "joint":
            concurrent = {"EXW": 25}
        elif route in {"coffee", "sugar", "oil"}:
            operation = route
    elif route == "spices":
        if code == "09109100":
            shift = "CTSH"
            caution.append("spice_mixture")
        else:
            shift = None
            caution.append("spice_scope")
    elif route == "cheese":
        # Every indexed 0406 line names cheese or curds.
        caution.append("cheese")
    elif route == "chapter71":
        value = 30
    elif route == "stones":
        value = 30
        if code in {"71039100", "71039900"}:
            shift = "CTSH"
            caution.append("worked")
        else:
            shift = None
            caution.append("stone_scope")
    elif route == "precious":
        value = None
        if code.startswith(("710691", "710812")):
            operation = "unwrought"
            caution.append("unwrought")
        else:
            shift = None
            caution.append("other_metal")
    elif route != "general":
        raise RuntimeError("Unknown Annex 3A branch")
    if 28 <= int(code[:2]) <= 38:
        caution.append("chemistry")
    return shift, value, concurrent, trace, caution, operation


NOTES = {
    "spice_mixture": ("For the listed spice mixture only", "لخليط التوابل الوارد في الجدول فقط"),
    "spice_scope": (
        "Confirm the shift separately. Mixtures use CTSH, other products use CTH",
        "تحقق من التغيير المطلوب. ينطبق CTSH على الخلطات وCTH على غيرها",
    ),
    "cheese": (
        "For cheese or curds only. Confirm the specific description before applying the exception to the chapter 4 rule",
        "للجبن والخثارة فقط. تحقق من الوصف قبل تطبيق استثناء الفصل 4",
    ),
    "worked": ("Worked stones only", "للأحجار المشغولة فقط"),
    "stone_scope": (
        "Confirm whether worked. Worked stones use CTSH and the other chapter 71 goods here use CTH",
        "تحقق من حالة الحجر. ينطبق CTSH على الأحجار المشغولة وCTH على بقية السلع هنا من الفصل 71",
    ),
    "unwrought": ("Unwrought form only", "للأشكال الخام فقط"),
    "other_metal": (
        "Confirm form. Check the separate rule for manufacture from unwrought metal for powder or semi-manufactures",
        "تحقق من شكل المعدن وراجع قاعدة التصنيع من معدن خام للمساحيق والأشكال نصف المصنّعة",
    ),
    "chemistry": (
        "Review chemical operations and the separation prohibition. The special same-heading limit is 20% of EXW for all such materials. Never add it to 15%",
        "راجع العمليات الكيميائية وحظر الفصل. الحد الخاص لمجموع مواد البند نفسه 20٪ من سعر باب المصنع، ولا يُجمع مع 15٪",
    ),
}
OPERATIONS = {
    "coffee": ("roasting or blending", "التحميص أو المزج"),
    "sugar": ("refining sugar", "تكرير السكر"),
    "oil": ("refining crude oils", "تكرير الزيوت الخام"),
    "unwrought": (
        "specified separation, fusion, alloying or purification under Annex 3A",
        "الفصل أو الصهر أو تكوين السبائك أو التنقية وفق الملحق 3A",
    ),
}


def _summary(shift, value, concurrent, trace, caution, operation):
    out = []
    for i, join in enumerate((" or ", " أو ")):
        options = []
        if trace:
            ids = " + ".join(map(str, trace))
            options.append(
                (
                    f"Wholly obtained requirement for the animals or materials of chapter {ids}",
                    f"يلزم الحصول بالكامل على حيوانات أو مواد الفصل {ids}",
                )[i]
            )
        if shift:
            extra = (
                (" + QVC ≥ 25% EXW", " مع محتوى قيمي مؤهل لا يقل عن 25٪ من سعر باب المصنع")[i]
                if concurrent
                else ""
            )
            options.append(shift + extra)
        if operation:
            options.append(OPERATIONS[operation][i])
        if value:
            options.append(
                (f"QVC ≥ {value}% EXW", f"محتوى قيمي مؤهل لا يقل عن {value}٪ من سعر باب المصنع")[i]
            )
        out.append(". ".join(x for x in [join.join(options), *(NOTES[k][i] for k in caution)] if x))
    return out


def _origin(code, doc):
    keys = doc["rules"].get(code[:4])
    if not keys:
        return None
    key = keys[-1]
    row = REGISTRY["rules"][key]
    page, route = row["page"], row["route"]
    shift, value, combined, trace, caution, operation = _specific(code, route)
    summary = _summary(shift, value, combined, trace, caution, operation)
    sources = [_agreement(page, f"CEPA · {'Article' if key=='3.4' else 'Annex 3A'} {key}")]
    if route == "precious":
        sources.append(_agreement(302, "Annex 3A · precious metal forms"))
    if trace:
        sources.append(_agreement(278, "CEPA · Article 3.3 · wholly obtained"))
    sources.extend(
        [
            _agreement(278, "CEPA · Articles 3.3–3.4"),
            _agreement(279, "CEPA · Articles 3.4–3.7 · priority, cumulation and tolerance"),
            _agreement(280, "CEPA · Article 3.8 · insufficient processing"),
            _agreement(295, "Annex 3A · HS 2022, alternatives and ex scope"),
        ]
    )
    if shift or value:
        sources.extend(
            [
                _agreement(296, "Annex 3A · changes in classification and qualifying value"),
                _agreement(297, "Annex 3A · local input costs and chemical rules"),
                _agreement(284, "CEPA · Article 3.17 · outward processing restriction"),
            ]
        )
    if "chemistry" in caution:
        sources.extend(
            [
                _agreement(298, "Annex 3A · controlled operations and separation"),
                _agreement(299, "Annex 3A · Rule 8, same-heading materials"),
            ]
        )
    structured = bool(trace or shift or value)
    return {
        "key": key,
        "keys": list(keys),
        "page": page,
        "kind": "wholly_obtained_materials" if trace else route,
        "summary": summary,
        "rule": summary[0],
        "rule_ar": summary[1],
        "structured": structured,
        "ctc": shift,
        "exw": value,
        "fob": None,
        "combined": combined,
        "cap": None,
        "tolerance": 15 if shift else None,
        "tolerance_basis": "EXW" if shift else None,
        "same_heading_exw_pct": 20 if "chemistry" in caution else None,
        "trace_required": bool(trace),
        "wholly_obtained_chapters": trace,
        "operations": operation,
        "scope_checks": caution,
        "sources": _unique(sources),
    }


def _proof():
    return {
        "language": "English",
        "ordinary_validity_years": 1,
        "record_years_min": 5,
        "summary": [
            "Check direct transport or qualifying transit and the authority-issued certificate. Confirm the joint system before using electronic exchange or approved-exporter declarations.",
            "تحقق من النقل المباشر أو العبور المستوفي للشروط وشهادة الجهة المختصة. تأكد من تفعيل النظام المشترك قبل التبادل الإلكتروني أو إقرارات المصدّر المعتمد.",
        ],
        "sources": [
            _agreement(284, "CEPA · Articles 3.17–3.18 · outward processing and transit"),
            _agreement(285, "CEPA · Articles 3.19–3.21 · zones, invoicing, English proof"),
            _agreement(286, "CEPA · Articles 3.21–3.23 · validity, commercial certificate"),
            _agreement(287, "CEPA · Articles 3.24–3.25 · exchange and approved exporter conditions"),
            _agreement(288, "CEPA · Articles 3.26–3.27 · retrospective proof"),
            _agreement(292, "CEPA · Article 3.35 · records"),
            _agreement(303, "CEPA · Annex 3B · certificate form"),
        ],
    }


# These are screening flags, not a tariff classification of the measures.
# In particular, the energy sector exclusion and regional measures are not
# published as exhaustive eight-digit lists. Targeted review is mandatory.
def _risks(code):
    h = code[:4]
    if (
        code.startswith("27")
        or "2901" <= h <= "2904"
        or h in {"3811", "3814"}
        or "73061100" <= code <= "73062900"
    ):
        yield "energy"
    if h in {"3304", "3305", "3307"}:
        yield "cosmetic"
    if h in {"3919", "3920", "3921", "3923"}:
        yield "plastic"
    if h in {
        "3402",
        "3917",
        "6907",
        "7213",
        "7214",
        "7215",
        "7221",
        "7222",
        "7227",
        "7228",
        "7402",
        "7801",
        "8544",
        "2207",
        "2202",
        "2203",
        "2523",
    }:
        yield "regional"
    if h in {"3101", "3102", "3103", "3104", "3105", "3602", "3603", "3808"} or code.startswith("93"):
        yield "permit"
    if code.startswith(("38248", "382491", "382492", "3825", "3808", "2620", "2621")):
        yield "hazardous"
    if h == "1514":
        yield "rapeseed"
    if h == "2501":
        yield "salt"
    if h in {"2207", "2208"}:
        yield "alcohol"
    if h in {"7118", "4907"}:
        yield "currency"
    if h == "8528":
        yield "television"
    if h == "3004" or code.startswith("293920"):
        yield "medicine"
    if code.startswith(("401220", "6309", "6310")):
        yield "used"


def _commitment(code, row, when):
    page, description, clipped, category, duration, first_base, second_base, cells = row
    group = "C" if category == "C" else category + duration
    eligible = when >= FIRST and (when <= LAST or group == "A0") and group != "C" and first_base != "-"
    return {
        "code": code,
        "category": group,
        "category_cell": category,
        "duration_cell": duration,
        "label": description,
        "print_clipped": clipped,
        "raw_bases": [first_base, second_base + "%"],
        "base_pct": float(second_base) if first_base != "-" else None,
        "base_on": "2024-01-01",
        "annual_pct": [float(c) for c in cells],
        "year_10_continues": True,
        "scheduled_pct": float(cells[0]) if eligible else None,
        "source": _agreement(page, f"DR Congo · Annex 2A · {code} · {group}"),
    }


def _statutory(code, doc, when):
    key = doc["national"].get(code)
    if not key:
        return None
    entry = deepcopy(REGISTRY["selectors"][key])
    title = f"Act 25/044 · import Annex XV · {key} · {entry['pct']}%"
    src = _source("CD-budget2025rect.pdf", entry["page"], title)
    valid = FIRST <= when <= LAST
    return {
        "general": {**entry, "tag": key, "selector": key, "source": src},
        "active_window": valid,
        "start": "2026-08-07",
        "through": LAST.isoformat(),
        "application": _source("CD-lfr2026.pdf", 6, "Act 26/032 · Article 6 · fiscal measures and annexes"),
        "sources": [
            src,
            _source("CD-lfr2026.pdf", 6, "Act 26/032 · Article 6 · continuation"),
            _source("CD-lfr2026.pdf", 7, "Act 26/032 · Articles 7 and 10 · correction of annexes"),
            _source("CD-lfr2026.pdf", 17, "Act 26/032 · Articles 50 and 51 · commencement"),
            _source("CD-budget2025rect.pdf", 37, "Act 25/044 · signed Annex XV"),
            _source("CD-budget2025rect.pdf", 11, "Act 25/044 · Article 7 · special assembly regimes"),
            _source("CD-budget2026.pdf", 13, "Act 25/060 · Article 10 · initial fiscal framework"),
            _source(
                "CD-budget2026.pdf", 14, "Act 25/060 · Article 11 · withdrawal of earlier temporary measures"
            ),
        ],
        "ae": [],
    }


def _verdict(code, when, treaty, statute, psr):
    if when < FIRST:
        return "before_entry", ["before_entry"]
    if not treaty:
        if statute and when > LAST:
            return "period_review", ["national_only"]
        return ("normal_only", ["national_only"]) if statute else ("unknown", ["psr_only"])
    controls = []
    if treaty["raw_bases"][0] == "-":
        controls.append("dash")
    if statute and statute["general"]["problem"]:
        controls.append(statute["general"]["problem"])
    controls.extend(_risks(code))
    if treaty["category"] == "C":
        return "excluded", ["excluded", *controls]
    if when > LAST and treaty["category"] != "A0":
        return "period_review", ["rollover", *controls]
    if controls:
        return "conditions", controls
    if not psr or not psr["structured"]:
        return "rule_review", ["metal_form"]
    if psr["trace_required"]:
        return "conditions", ["trace"]
    if not statute or not statute["active_window"]:
        return "rate_only", ["outside" if when > LAST else "ordinary_missing"]
    if statute["general"]["pct"] < treaty["scheduled_pct"]:
        return "conditions", ["lower_ordinary"]
    return "comparison", []


def _pair(when, treaty, statute):
    general = statute["general"]
    return {
        "normal": general["pct"],
        "preference": treaty["scheduled_pct"],
        "normal_source": general["source"],
        "preference_source": treaty["source"],
        "normal_tag": general["tag"],
        "normal_start": statute["start"],
        "on": when.isoformat(),
        "edition": FIRST.isoformat(),
        "through": LAST.isoformat(),
        "equal": general["pct"] == treaty["scheduled_pct"],
    }


def _sources(t):
    refs = []
    if pair := t["pair"]:
        refs.extend([pair["normal_source"], pair["preference_source"]])
    if treaty := t["treaty"]:
        refs.append(treaty["source"])
    if statute := t["statutory"]:
        refs.extend(statute["sources"])
    if t["issue"] == "psr_only":
        refs.append(_agreement(26, "DR Congo · Annex 2A · 0814 to 0902"))
    refs.extend(
        [
            _source("CD-products"),
            _source("CD-measures"),
            _agreement(508, "CEPA · Annex 18A · energy sector scope"),
            _agreement(13, "CEPA · Article 2.18 · 1 January 2024 base and acceleration"),
            _agreement(14, "CEPA · Article 2.18(5) · lower MFN during elimination"),
            _agreement(17, "CEPA · Annex 2A · category, duration and annual columns"),
            _source("CD-entry"),
            _source("CD-ministry"),
            _agreement(507, "CEPA · Articles 18.5 and 18.6"),
            _source("CD-customs-focal"),
            _source("CD-DGDA-2022"),
            _agreement(324, "CEPA · Chapter 7 · trade remedies"),
            _source("CD-WTO-2026.pdf", 49, "WTO · 2026 tariff coverage, aggregate only"),
            _source("CD-WTO-2026.pdf", 58, "WTO · paragraph 3.59 · renewed regional restrictions"),
        ]
    )
    if rule := t["psr"]:
        refs.extend(rule["sources"])
    refs.extend(t["proof"]["sources"])
    return _unique(refs)


def detail(code, when):
    if not isinstance(code, str) or not re.fullmatch("[0-9]{8}", code):
        return None
    doc = _book()
    row = doc["annex"].get(code)
    statute = _statutory(code, doc, when)
    if not row and not statute and not code.startswith("0901"):
        return None
    # A coffee prefix locates an origin rule. Never count the user's
    # suffix as an indexed national line. Domestic-only rows have no
    # automatic concordance with the agreement nomenclature either.
    treaty = _commitment(code, row, when) if row else None
    psr = _origin(code, doc) if treaty or code.startswith("0901") else None
    status, issues = _verdict(code, when, treaty, statute, psr)
    pair = _pair(when, treaty, statute) if status == "comparison" else None
    structured = bool(treaty and psr and psr["structured"])
    stage_known = bool(
        treaty and when >= FIRST and (treaty["category"] == "C" or treaty["scheduled_pct"] is not None)
    )
    period = (
        ("Immediate" if treaty["category"] == "A0" else "Year 1")
        if stage_known and treaty["category"] != "C"
        else None
    )
    selected = status in {"comparison", "rate_only", "rule_review"}
    out = {
        "code": code,
        "on": when.isoformat(),
        "status": status,
        "issue": issues[0] if issues else None,
        "controls": issues,
        "label": label(code),
        "headings": [],
        "treaty": treaty,
        "commitments": [treaty] if treaty else [],
        "statutory": statute,
        "psr": psr,
        "structured": structured,
        "trace_required": bool(psr and psr["trace_required"]),
        "category": treaty["category"] if treaty else None,
        "period": period,
        "stage_known": stage_known,
        "base_pct": treaty["base_pct"] if selected else None,
        "preference_pct": treaty["scheduled_pct"] if selected else None,
        "general_pct": pair["normal"] if pair else None,
        "date_in_scope": FIRST <= when <= LAST,
        "edition": FIRST.isoformat() if FIRST <= when <= LAST else None,
        "edition_sha256": PINS["cd-checked.json.gz"],
        "individually_checked": code in MANUAL,
        "cross_checked": bool(treaty),
        "origin_trial": structured and status in {"comparison", "rate_only"},
        "pair": pair,
        "quota": [],
        "variants": [],
        "classification": None,
        "proof": _proof(),
        "declaration_selected": False,
    }
    out["sources"] = _sources(out)
    return out


LOWER_ORDINARY_NOTICE = (
    "Origin only. The last checked ordinary duty was lower. Article 2.18(5) gives a lower ordinary "
    "rate priority during phasing. Verify both rates at entry. No saving calculated.",
    "المنشأ فقط. كان الرسم العادي أقل عند آخر تحقق. تُطبّق النسبة العادية إذا كانت أقل خلال التخفيض "
    "المرحلي بموجب المادة 2.18(5). تحقّق من النسبتين يوم الاستيراد. لم يُحسب وفر.",
)


def lower_ordinary_rule(reading):
    """Article 2.18(5) concerns the charge only, independent of Article 3.4.

    Require an exact, uncontested national line and the published general rule.
    Neither a chapter selector nor an excluded concession can use this path.
    """
    entry = reading.get("dr_congo") or {}
    if (reading.get("country") != "CD" or reading.get("state") != "conditions"
            or not reading.get("exact") or not reading.get("line_sha256")
            or reading.get("check_digit_confirmed") is False
            or any(reading.get(key) for key in ("collisions", "caution", "trace_required", "quota"))
            or reading.get("general_pct") is not None or reading.get("preference_pct") is not None
            or entry.get("controls") != ["lower_ordinary"]
            or entry.get("on") != reading.get("as_of") or entry.get("code") != reading.get("code")):
        return None
    try:
        day = date.fromisoformat(entry["on"])
    except (KeyError, ValueError, TypeError):
        return None
    if not FIRST <= day <= LAST or entry != detail(entry["code"], day):
        return None
    treaty = entry["treaty"]
    statute = entry["statutory"]
    general = statute["general"]
    rule = entry["psr"]
    if (entry["status"] != "conditions" or entry["pair"] or entry["quota"] or entry["variants"]
            or not statute["active_window"] or general["scope"] != "line" or general["problem"]
            or general["tag"] != entry["code"] or treaty["category"] not in {"A5", "B10"}
            or general["pct"] >= treaty["scheduled_pct"]
            or not rule or not rule["structured"] or rule["kind"] != "general" or rule["keys"] != ["3.4"]
            or rule["trace_required"] or rule["operations"] or rule["scope_checks"]
            or rule["ctc"] != "CTH" or rule["exw"] != 35):
        return None
    return rule


def stage(terms):
    # Only the common comparison path needs the frozen treaty base.
    def dec(value):
        return Decimal(str(value)) if value is not None else None

    return (
        terms["status"],
        dec(terms["base_pct"]) if terms["pair"] else None,
        dec(terms["preference_pct"]),
        terms["period"] if terms["preference_pct"] is not None else None,
    )


def check(terms):
    if not terms["cross_checked"]:
        return None
    row = terms["treaty"]
    rule = terms["psr"]
    note = f"Annex 2A p. {row['source']['page']} · {row['category_cell']} + {row['duration_cell']}."
    if row["category"] in {"A5", "B10"}:
        note += " Year 1 used only from 30 October to 31 December 2026. Confirm the next cutover."
    if row["raw_bases"][0] == "-":
        note += " First base is a dash. Rate held."
    return {
        "code": terms["code"],
        "label": terms["label"],
        "method": "DR Congo · Annexes 2A and 3A",
        "edition": data.version("CD"),
        "rule_verified": terms["structured"],
        "staging_verified": terms["stage_known"],
        "stage_note": note,
        "rule_note": f"HS 2022 · {rule['key']} · {rule['summary'][0]} · CEPA p. {rule['page']}.",
    }


def illustration(terms, value):
    pair = terms["pair"]
    if terms["status"] != "comparison" or not pair:
        return None
    return rates.comparison(value, Decimal(str(pair["normal"])), Decimal(str(pair["preference"])))


GUIDES = {
    "comparison": (
        "Compare basic duty only. Check the current DGDA code, lower MFN, local controls, proof and other taxes before pricing.",
        "قارن الرسم الأساسي فقط. تحقق من الرمز لدى الجمارك وأي رسم عادي أقل والقيود المحلية وإثبات المنشأ والضرائب الأخرى قبل التسعير.",
    ),
    "before_entry": ("Entry was 30 October 2026.", "بدأ النفاذ في 30 أكتوبر 2026."),
    "ordinary_missing": (
        "Ask DGDA for the current ordinary duty. The 2024 base cannot establish savings.",
        "اطلب من الجمارك الرسم العادي الحالي. لا يثبت أساس عام 2024 قيمة الوفر.",
    ),
    "outside": (
        "The immediate treaty concession continues. Obtain the selected year's ordinary duty separately.",
        "يستمر الامتياز الفوري. تحقّق من الرسم العادي للسنة المحددة بصورة مستقلة.",
    ),
    "rollover": (
        "Confirm the annual change date with DGDA. Only the initial interval through 31 December 2026 was mapped.",
        "تحقق من تاريخ الانتقال السنوي لدى الجمارك. حُدّدت الفترة الأولى فقط حتى 31 ديسمبر 2026.",
    ),
    "excluded": (
        "The C entry is excluded. Check ordinary treatment and local restrictions.",
        "الفئة C مستثناة. تحقق من المعاملة العادية والقيود المحلية.",
    ),
    "lower_ordinary": (
        "The ordinary rate is lower. Check Article 2.18(5). No preference saving is indicated.",
        "الرسم العادي أقل. راجع المادة 2.18(5). لا يظهر وفر تفضيلي.",
    ),
    "national_only": (
        "The domestic selector has no exact agreement match. Request a current classification and concordance from DGDA.",
        "لا توجد مطابقة دقيقة للرمز المحلي في الاتفاقية. اطلب التصنيف الحالي والمطابقة من الجمارك.",
    ),
    "psr_only": (
        "Coffee has a product rule on page 300. Annex 2A page 26 skips 0901. Confirm the national code and tariff with DGDA.",
        "للقهوة قاعدة في الصفحة 300. لا يظهر 0901 في الصفحة 26 من الملحق 2A. تحقّق من الرمز والرسم لدى الجمارك.",
    ),
    "metal_form": (
        "Confirm unwrought, powder or semi-manufactured form and the specific operations on pages 301–302.",
        "حدّد ما إذا كان المعدن خاماً أو مسحوقاً أو نصف مصنّع وراجع العمليات في الصفحتين 301 و302.",
    ),
    "trace": (
        "Trace wholly obtained animals or materials by lot. A percentage cannot replace that evidence.",
        "تتبّع الحيوانات أو المواد المتحصّل عليها بالكامل لكل دفعة. لا تكفي نسبة مئوية لإثبات ذلك.",
    ),
    "dash": (
        "One printed base is a dash. Verify currency controls and the rate with DGDA.",
        "إحدى خانتي الأساس تحمل شرطة. تحقق من ضوابط العملة والرسم لدى الجمارك.",
    ),
    "description_conflict": (
        "The domestic wording is conflicting or incomplete. Seek a classification ruling.",
        "الوصف المحلي متعارض أو ناقص. اطلب قراراً بشأن التصنيف.",
    ),
    "use_restriction": (
        "The domestic rate refers to manufacturing use. Confirm the end use and required authorisation.",
        "يتعلق الرسم المحلي باستخدام صناعي. تحقّق من الاستخدام النهائي والترخيص المطلوب.",
    ),
    "energy": (
        "Confirm the Annex 18A energy sector exclusion before applying any CEPA term.",
        "تحقق من استثناء قطاع موارد الطاقة في الملحق 18A قبل تطبيق أي حكم.",
    ),
    "cosmetic": (
        "Check the formulation. DGDA prohibits cosmetics containing hydroquinone.",
        "تحقق من التركيبة. تحظر الجمارك مستحضرات التجميل المحتوية على الهيدروكينون.",
    ),
    "plastic": (
        "Confirm authorisation for plastic packaging or film, especially food and pharmaceutical containers.",
        "تحقق من ترخيص الأغلفة أو الأفلام البلاستيكية، خصوصاً عبوات الأغذية والأدوية.",
    ),
    "regional": (
        "Confirm the destination province, exact product and renewal of temporary restrictions with DGDA.",
        "حدّد المقاطعة ووصف المنتج وتحقّق من تجديد القيود المؤقتة لدى الجمارك.",
    ),
    "permit": (
        "Check DGDA's prior-authorisation requirements for this controlled family.",
        "تحقّق من متطلبات الترخيص المسبق لدى الجمارك لهذه الفئة الخاضعة للرقابة.",
    ),
    "hazardous": (
        "Confirm the substance, waste status and environmental prohibitions with DGDA.",
        "تحقّق لدى الجمارك من المادة وتصنيف النفايات والمحظورات البيئية.",
    ),
    "rapeseed": (
        "DGDA lists rapeseed oil and its fractions as prohibited. Confirm composition and classification.",
        "تُدرج الجمارك زيت بذور اللفت وأجزاءه ضمن المحظورات. تحقق من التركيب والتصنيف.",
    ),
    "salt": ("Check the prohibition on non-iodised table salt.", "تحقق من حظر ملح الطعام غير المدعم باليود."),
    "alcohol": (
        "Verify product type, strength and regional controls.",
        "تحقق من نوع المنتج وتركيزه والقيود الإقليمية.",
    ),
    "currency": (
        "Check authorisation for notes or coins.",
        "تحقق من ترخيص الأوراق النقدية أو العملات المعدنية.",
    ),
    "television": (
        "Check the broadcast standard and DGDA restrictions.",
        "تحقق من معيار البث وقيود الجمارك.",
    ),
    "medicine": (
        "Check authorisation and formulation, including quinine restrictions.",
        "تحقق من الترخيص والتركيبة بما في ذلك قيود الكينين.",
    ),
    "used": (
        "Confirm end use, condition and controls on second-hand goods.",
        "تحقق من الاستخدام والحالة والقيود على السلع المستعملة.",
    ),
}


def guidance(terms):
    return list(GUIDES[terms["issue"] or "comparison"])


@lru_cache(maxsize=1)
def _counts():
    doc = _book()
    annex, national = doc["annex"], doc["national"]
    states = Counter()
    primary = Counter()
    numeric = trace = 0
    for code, row in annex.items():
        psr = _origin(code, doc)
        treaty = _commitment(code, row, FIRST)
        status, controls = _verdict(code, FIRST, treaty, _statutory(code, doc, FIRST), psr)
        states[status] += 1
        if controls:
            primary[controls[0]] += 1
        trace += int(psr["trace_required"])
        numeric += int(status in {"comparison", "rate_only"} and psr["structured"])
    return {
        "annex_rows": len(annex),
        "annex_codes": len(annex),
        "treaty_paths": len(annex),
        "distinct_codes": len(annex.keys() | national.keys()),
        "statutory_selectors": len(REGISTRY["selectors"]),
        "statutory_paths": len(national),
        "statutory_only": len(national.keys() - annex.keys()),
        "treaty_only": len(annex.keys() - national.keys()),
        "ordinary_overlap": len(annex.keys() & national.keys()),
        "psr_entries": len(REGISTRY["rules"]) - 1,
        "psr_only": ["0901"],
        "article_3_4_default": True,
        "manual": len(MANUAL),
        "trace_required": trace,
        "trial_codes": numeric,
        "printed_clips": sum(row[2] for row in annex.values()),
        "primary_controls": dict(sorted(primary.items())),
        "edition_sha256": PINS["cd-checked.json.gz"],
        "editions": [
            {
                "start": FIRST.isoformat(),
                "through": LAST.isoformat(),
                "codes": len(annex),
                "statuses": dict(sorted(states.items())),
                "pairs": states["comparison"],
            }
        ],
    }


def coverage():
    return deepcopy(_counts())
