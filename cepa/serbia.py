"""Dated Serbian tariff evidence for UAE-origin goods, never a proof of origin.

Annex I is the treaty commitment. The Serbian tariff publishes the normal
column and the AE column. Keep those records distinct through the entire
comparison. Code changes, unresolved exceptions and conflicting rates cannot
be cured by substituting a nearby code or another edition.
"""
from __future__ import annotations

from collections import Counter
from copy import deepcopy
from datetime import date
from decimal import Decimal
from functools import lru_cache
import re

from cepa import national_data as data, national_rates as rates

FIRST = date(2025, 6, 1)
LAST = date(2027, 12, 31)  # end of the last indexed tariff year, not treaty expiry
PINS = {
    "rs-sources.json": "60a42a0ad000042e609cd9d4f3d61d95e9878215e568d595b7e352fcbee4053d",
    "rs-checked.json.gz": "2f5135628495575311082fc1ecd401ff31321b3747e68f2eea37d16d2cc78161",
}
MANUAL = {code: line for (code, _), line in data.CHECKS["RS"].items()}
REGISTRY = data.checked("rs-sources.json", PINS["rs-sources.json"])
EDITION = REGISTRY["editions"]
QUOTAS = REGISTRY["quota"]
SPLITS = REGISTRY["splits"]
DECLARATIONS = {
    "E(0)": ["AE00A"],
    "E(3)": ["AE00B", "AE03P", "AE03S"],
    "E(5)": ["AE00B", "AE05P", "AE05S", "AE05V"],
    "TRQ": ["AE12K"],
}
# The 1006 pair conflicts across languages. Never infer an omitted CN from
# the English serial alone. All other ordinary Serbian entries are checked
# against the independently extracted English printed columns below.
RICE = {"1006304900", "1006306900"}
AIRCRAFT = {"8507908010", "8507908090"}
SPECIAL_DISAGREEMENTS = {"0202301000", "0202305000", "0807190000", "0809302000"}
NUMBER = re.compile(r"\d{1,2}(?:[.,]\d+)?")


def _source(file, page=None, title=None):
    item = REGISTRY["sources"][file]
    return {
        "url": item["url"] + ("#page=" + str(page) if page else ""),
        "title": title or item["title"],
        "page": page,
        "sha256": item["sha256"],
    }


def references():
    """Catalogue for the inspector. Physical PDF pages are one-based."""
    return deepcopy(list(REGISTRY["sources"].values()))


def _percentage(s):
    return s.replace(",", ".") if isinstance(s, str) and NUMBER.fullmatch(s) else None


def _number(s):
    value = _percentage(s)
    return float(value) if value is not None else None


@lru_cache(maxsize=1)
def _book():
    declared = {name: v for name, v in data.MANIFEST["checks"].items() if name.startswith("rs-")}
    if declared != PINS:
        raise RuntimeError("Serbian evidence edition is not the pinned release")
    doc = data.checked("rs-checked.json.gz", PINS["rs-checked.json.gz"])
    items = doc["annex"]
    if (
        doc["schema"] != 1
        or doc["direction"] != "AE-RS"
        or doc["source_sha256"] != PINS["rs-sources.json"]
        or REGISTRY["sources"]["RS.pdf"]["sha256"] != data.SOURCES["RS"]["sources"][0]["sha256"]
        or data.REVIEWS["RS"]["entry"] != REGISTRY["entry"]
        or FIRST.isoformat() != REGISTRY["entry"]
        or EDITION[-1]["through"] != LAST.isoformat()
        or len(doc["year_rows"]) != 10578
        or len(items) != 10442
        or items.keys() != doc["baseline"].keys()
        or len(REGISTRY["rules"]) != 30
        or len(doc["amendment"]) != 553
        or {k for k, v in items.items() if len(v) != 1} != SPLITS.keys()
    ):
        raise RuntimeError("Inconsistent Serbian tariff registers")
    seen = set()
    for code, locator, base, mode, years, flag in data._rows("RS"):
        seen.add(code)
        if code not in items:
            raise RuntimeError("Serbian index has an unmatched code")
        if flag or code in SPLITS or code in RICE:
            continue
        row = items[code][0]
        if (row[2], _percentage(row[9] or row[5]), row[6], row[10] or row[7]) != (locator, base, mode, years):
            raise RuntimeError("Serbian Annex I comparison failed")
    if set(items) - seen != {"1006306900"} or not MANUAL.keys() <= seen:
        raise RuntimeError("Serbian code register drifted")
    return doc


def _label(code, book):
    if code in MANUAL:
        return MANUAL[code]["label"]
    entries = book["annex"].get(code)
    if not entries:
        return None
    if code in SPLITS:
        return " / ".join(r[4] for r in entries)
    leaf = entries[0][4]
    if leaf.lower().strip(":") in {"other", "other than", "parts", "parts thereof"}:
        for n in (8, 6, 4):
            parent = book["headings"].get(code[:n])
            if parent and parent[1].lower() != "other":
                return parent[1] + " · " + leaf
    return leaf


def label(code):
    return _label(code, _book())


def _headings(code, book):
    return [
        {"key": prefix, "label": entry[1], "source": _source("RS-schedule-en.pdf", entry[0])}
        for prefix in (code[:4], code[:6], code[:8])
        if (entry := book["headings"].get(prefix))
    ]


@lru_cache(maxsize=1)
def _selectors():
    # A scoped ex row overrides a chapter entry only for review routing.
    # Both rows remain visible, without assuming the product is in the carve-out.
    selected = {}
    for text, page, kind in REGISTRY["rules"]:
        for item in text.split(", "):
            limits = item.removeprefix("ex ").split("-")
            for value in range(int(limits[0]), int(limits[-1]) + 1):
                h = f"{value:04d}"
                if h in selected and h not in {"0403", "0406"}:
                    raise RuntimeError("Serbian rule scopes overlap")
                selected[h] = (text, page, kind)
    return selected


def _scope(hs):
    key, page, kind = _selectors().get(hs[:4], ("Art. 3.4", 17, "general"))
    hold = {
        "unfinished": "unfinished_exception",
        "spice": "partial_spices",
        "dairy": "partial_dairy",
        "unwrought": "precious_scope",
    }.get(kind)
    if hs.startswith(("870990", "871680", "871690")):
        hold = "vehicle_scope"
    return key, page, kind, hold


# Each tuple represents a complete route. CTC plus processing, or CTC plus
# QVC, are cumulative within a route. QVC always uses the ex-works denominator.
RULES = {
    "general": ("CTH", "QVC 35%"),
    "ctsh": ("CTSH", "QVC 35%"),
    "ctsh25": ("CTSH + QVC 25%", "QVC 35%"),
    "unfinished": ("CTSH + QVC 25%", "QVC 35%"),
    "coffee": ("CTSH", "roasting and blending", "QVC 35%"),
    "oil": ("CTSH with crude-oil refining", "QVC 35%"),
    "sugar": ("CTSH with sugar refining", "QVC 35%"),
    "knit": ("CC + knit to shape and sew or otherwise assemble in one or both Parties", "QVC 35%"),
    "sew": ("CC + cut and sew or otherwise assemble in one or both Parties", "QVC 35%"),
    "spice": ("CTSH", "QVC 35%"),
    "dairy": ("CTH", "QVC 35%"),
    "unwrought": (
        "CTH",
        "electrolytic, thermal or chemical separation of precious metals of 7106, 7108 or 7110",
    ),
}
RULES_AR = {
    "roasting and blending": "التحميص والخلط",
    "CTSH with crude-oil refining": "CTSH مع تكرير الزيوت الخام",
    "CTSH with sugar refining": "CTSH مع تكرير السكر",
    RULES["knit"][0]: "CC مع الحياكة بالشكل المطلوب والخياطة أو التجميع بطريقة أخرى في أحد الطرفين أو كليهما",
    RULES["sew"][0]: "CC مع القص والخياطة أو التجميع بطريقة أخرى في أحد الطرفين أو كليهما",
    RULES["unwrought"][
        1
    ]: "الفصل الكهربائي أو الحراري أو الكيميائي للمعادن الثمينة في البنود 7106 أو 7108 أو 7110",
}


def _origin(hs):
    key, page, kind, hold = _scope(hs)
    required = kind.split("_")[1:] if kind.startswith("wo_") else []
    if required:
        routes = ["All materials of chapter(s) " + " and ".join(required) + " used must be wholly obtained"]
        ar = "يجب أن تكون جميع المواد المستخدمة من الفصول " + " و".join(required) + " متحصلًا عليها بالكامل"
        if kind == "wo_01":
            routes = ["All animals of chapter 01 must be wholly obtained"]
            ar = "يجب أن تكون جميع حيوانات الفصل 01 متحصلًا عليها بالكامل"
    else:
        routes = list(RULES[kind])
        ar = " أو ".join(RULES_AR.get(s, s) for s in routes)
    en = " or ".join(routes)
    if kind == "general":
        en += " · unlisted heading"
        ar += " · بند غير مدرج في الملحق"
    if hold:
        en += " · scope unresolved"
        ar += " · النطاق يحتاج إلى مراجعة"
    locs = [_source("RS-original-en.pdf", page)]
    if kind != "general":
        locs.append(_source("RS-original-en.pdf", 17))
    locs.append(_source("RS-original-en.pdf", 31))
    if kind == "unfinished":
        locs.extend(
            [
                _source("U-RS.pdf", 39),
                _source("RS-original-sr.pdf", 34),
                _source("RS-carina-cepa.pdf", 17),
                _source("RS-parl.pdf", 41),
                _source("RS-original-en.pdf", 135),
            ]
        )
    return {
        "key": key,
        "page": page,
        "kind": kind,
        "issue": hold,
        "rule": en,
        "rule_ar": ar,
        "routes": routes,
        "structured": not hold,
        "wholly_obtained_chapters": required,
        "qvc_basis": "EXW" if any("QVC" in s for s in routes) else None,
        "ctc_tolerance_exw_pct": 20 if any(s.startswith(("CTH", "CTSH", "CC")) for s in routes) else None,
        "sources": locs,
        "overlap": "0401-0410 · chapter 04 inputs wholly obtained" if kind == "dairy" else None,
        "specific": kind != "general",
        "shipment_verified": False,
    }


def _position(when):
    stamp = when.isoformat()
    return next((i for i, ed in enumerate(EDITION) if ed["start"] <= stamp <= ed["through"]), None)


def matches(prefix, on, limit=8):
    """Candidates from one applicable tariff, with no substitution across years."""
    pos = _position(on)
    if pos is None or not isinstance(prefix, str) or not re.fullmatch(r"[0-9]{0,10}", prefix):
        return [], 0
    codes = [k for k, v in _book()["year_rows"].items() if k.startswith(prefix) and v[pos]]
    return codes[: max(0, limit)], len(codes)


def _year(pos):
    return int(EDITION[pos]["start"][:4]) - FIRST.year


def _verdict(code, pos, doc):
    """A simple result needs compatible texts, no extra unit, and a dated AE match."""
    all_editions = doc["year_rows"][code]
    line = all_editions[pos]
    terms = doc["annex"].get(code)
    flags = []
    if not line:
        return "source_warning", ["not_in_edition"]
    if not terms:
        return "source_warning", ["no_annex_link"]
    if code in RICE:
        return "source_warning", ["rice_collision"]
    if pos == 3 and code in AIRCRAFT:
        return "source_warning", ["parallel_duplicate"]
    if pos == 3 and code in REGISTRY["unconfirmed_amendment"]:
        flags.append("unnamed_change")
    if code in SPLITS:
        return "split", flags + ["product_split"]
    if code in QUOTAS:
        return "quota", flags + ["quota_allocation"]
    item = terms[0]
    base, category, series = item[5:8]
    if code == "8485901090":
        return "source_warning", ["base_conflict"]
    if code in SPECIAL_DISAGREEMENTS:
        flags.append("special_conflict")
    if not all(_percentage(x) is not None for x in [base, *series]):
        flags.append("compound")
    if code == "9111900000":
        flags.append("supplementary_unit")
    if len(line[2]) > 1:
        flags.append("duplicate_ae" if len({t[1] for t in line[2]}) == 1 else "conflicting_ae")
    # A symbol on a previous post-2024 edition still requires a crosswalk
    # from the HS 2022 treaty line even if the next year's code stayed intact.
    if any(not r or r[3] for r in all_editions[: pos + 1]):
        flags.append("changed_scope")
    # EX remains an exclusion even if the amount payable without a
    # concession depends on season, weight or another specific duty.
    if category == "EX" and "changed_scope" not in flags:
        return "excluded", ["exclusion", *flags]
    if flags:
        if "unnamed_change" in flags or "conflicting_ae" in flags or "special_conflict" in flags:
            return "source_warning", flags
        return "conditions", flags
    if not _percentage(doc["baseline"][code][1]) or _percentage(doc["baseline"][code][1]) != _percentage(
        base
    ):
        return "source_warning", ["baseline_gap"]
    ae = _percentage(line[2][0][1])
    general = _percentage(line[1])
    pref = _percentage(series[_year(pos)])
    if not ae or not general or not pref:
        return "conditions", ["non_percentage"]
    if ae != pref:
        return "stage_review", ["initial_rate" if pos == 2 else "rate_disagreement"]
    if Decimal(pref) > Decimal(general):
        return "conditions", ["check_lower_mfn"]
    if hold := _scope(code)[3]:
        return "rule_review", [hold]
    return "comparison", []


def _as_of(code, pos, doc):
    edition = EDITION[pos]
    file = edition["file"]
    key = {"start": edition["start"], "through": edition["through"]}
    line = doc["year_rows"][code][pos]
    if not line:
        return None
    page, general, slots, marker = line

    def amount(raw, p):
        return {**key, "raw": raw, "pct": _number(raw), "source": _source(file, p)}

    parity = []
    if pos == 3:
        for p, g, other, _ in doc["parallel"].get(code, []):
            parity.append(
                {"page": p, "general": g, "ae": [t[1] for t in other], "source": _source("RS-2026-en.pdf", p)}
            )
    return {
        **key,
        "file": file,
        "marker": marker or None,
        "general": amount(general, page),
        "ae": [amount(raw, p) for p, raw in slots],
        "english_check": parity,
        "application": _source(file, 1),
        "prior_scope_flags": [
            {"start": EDITION[i]["start"], "mark": x[3], "source": _source(EDITION[i]["file"], x[0])}
            for i, x in enumerate(doc["year_rows"][code][: pos + 1])
            if x and x[3]
        ],
    }


def _amendment(code, doc):
    if code not in doc["amendment"] and code not in REGISTRY["unconfirmed_amendment"]:
        return None
    before, after = doc["year_rows"][code][2:4]
    old, new = before[2][-1], after[2][-1]
    return {
        "effective": "2026-05-23",
        "explicit": code in doc["amendment"],
        "scope": "other" if code == "8462290000" else "whole_line",
        "before_pct": _number(old[1]),
        "after_pct": _number(new[1]),
        "sources": [
            _source("RS-2026-Jan.pdf", old[0]),
            _source("RS-2026.pdf", new[0]),
            _source("RS-SG45"),
            _source("RS-updates"),
        ],
    }


def _published_quota(code, pos):
    if code not in QUOTAS or pos is None:
        return None
    cap, unit, above = QUOTAS[code]
    ed = EDITION[pos]
    return {
        "quantity": cap,
        "unit": unit,
        "within_pct": 0,
        "outside_pct": _number(above),
        "table": 4 if pos == 0 else 5,
        "available": None,
        "allocated": None,
        "review_after_years": 7,
        "source": _source(ed["file"], ed["quota_page"]),
        "management": _source("RS-quota-data"),
    }


def _commitment(code, entry, pos):
    pe, ne, ps, ns, title, raw, category, years, cs, bs, ys = entry
    chosen = years[_year(pos)] if pos is not None else None
    return {
        "label": title,
        "category": category,
        "base_raw": raw,
        "base_pct": _number(raw),
        "years": list(years),
        "printed_term": chosen,
        "scheduled_pct": _number(chosen) if category not in ("EX", "TRQ") else None,
        "english": {"code": code, "serial": ne, "source": _source("RS-schedule-en.pdf", pe)},
        "serbian": {
            "code": cs or code,
            "serial": ns,
            "base_raw": bs or raw,
            "years": list(ys or years),
            "source": _source("RS.pdf", ps),
        },
    }


def _variants(code, commitments, statute):
    if code not in SPLITS:
        return []
    # The plant-based exception follows "other" in Annex I and comes first
    # in the statutory AE column. The order agrees for the machine-tools split.
    out = []
    for i, scope in enumerate(SPLITS[code]):
        seq = 1 - i if code == "2106909890" else i
        item = commitments[i]
        out.append(
            {
                "scope": scope,
                "category": item["category"],
                "treaty": item,
                "ae": statute["ae"][seq] if statute else None,
            }
        )
    return out


def _sources(terms):
    items = []
    if statute := terms["statutory"]:
        items.extend(
            [
                statute["general"]["source"],
                *(a["source"] for a in statute["ae"]),
                *(a["source"] for a in statute["english_check"]),
                statute["application"],
            ]
        )
        if statute["file"] == "RS-2026.pdf":
            items.append(_source("RS-updates"))
    for v in terms["commitments"]:
        items.extend([v["english"]["source"], v["serbian"]["source"]])
    if terms["baseline"]:
        items.append(terms["baseline"]["source"])
    if change := terms["amendment"]:
        items.extend(change["sources"])
    if quota := terms["quota"]:
        items.extend([quota["source"], quota["management"]])
    if terms["code"] in RICE:
        items.extend([_source("RS-schedule-en.pdf", 36), _source("RS.pdf", 36)])
    if "changed_scope" in terms["controls"] and statute:
        items.extend(x["source"] for x in statute["prior_scope_flags"])
        items.append(_source("RS-2026-en.pdf", 3))
    items.extend(
        [
            *terms["psr"]["sources"],
            _source("RS-customs.pdf", 8),
            _source("RS-original-en.pdf", 7),
            _source("RS-original-en.pdf", 8),
        ]
    )
    return list({s["url"]: s for s in items}.values())


def detail(code, when):
    """Publicly sourced terms only. No shipment, price or claim enters this object."""
    if not isinstance(code, str) or not re.fullmatch("[0-9]{10}", code):
        return None
    doc = _book()
    if code not in doc["year_rows"]:
        return None
    pos = _position(when)
    psr = _origin(code)
    if pos is None:
        status = "before_entry" if when < FIRST else "period_review"
        flags = [status]
    else:
        status, flags = _verdict(code, pos, doc)
    active = _as_of(code, pos, doc) if pos is not None else None
    commitments = [_commitment(code, entry, pos) for entry in doc["annex"].get(code, [])]
    one = commitments[0] if len(commitments) == 1 else None
    baseline = doc["baseline"].get(code)
    control = status in {"comparison", "rule_review"} or flags == ["exclusion"]
    pair = None
    if status == "comparison":
        normal = active["general"]
        pref = active["ae"][0]
        pair = {
            "normal": normal["pct"],
            "preference": pref["pct"],
            "on": when.isoformat(),
            "edition": active["start"],
            "through": active["through"],
            "normal_source": normal["source"],
            "preference_source": pref["source"],
        }
    declarations = sorted({item for v in commitments for item in DECLARATIONS.get(v["category"], ())})
    out = {
        "code": code,
        "on": when.isoformat(),
        "label": _label(code, doc),
        "headings": _headings(code, doc),
        "status": status,
        "issue": flags[0] if flags else None,
        "controls": flags,
        "category": one["category"] if one else "split" if code in SPLITS else None,
        "period": f"Year {_year(pos)+1}" if pos is not None and commitments else None,
        "edition": EDITION[pos]["start"] if pos is not None else None,
        "edition_sha256": PINS["rs-checked.json.gz"],
        "date_in_scope": pos is not None,
        "cross_checked": control,
        "individually_checked": code in MANUAL,
        "general_pct": pair["normal"] if pair else None,
        "base_pct": one["base_pct"] if pair else None,
        "preference_pct": one["scheduled_pct"] if status in ("comparison", "rule_review") else None,
        "ae_text": [a["raw"] for a in active["ae"]] if active else [],
        "treaty": one,
        "commitments": commitments,
        "statutory": active,
        "pair": pair,
        "amendment": _amendment(code, doc),
        "quota": _published_quota(code, pos),
        "baseline": {"raw": baseline[1], "source": _source("RS-2024.pdf", baseline[0])} if baseline else None,
        "variants": _variants(code, commitments, active),
        "psr": psr,
        "structured": psr["structured"],
        "notice_codes": declarations,
        "declaration_selected": False,
    }
    out["sources"] = _sources(out)
    return out


def stage(terms):
    """Mirror national_rates.stage while excluding unsupported amounts."""

    def dec(v):
        return None if v is None else Decimal(str(v))

    return (
        terms["status"],
        dec(terms["base_pct"]),
        dec(terms["preference_pct"]),
        (terms["period"] if terms["status"] in {"comparison", "rule_review"} else None),
    )


def check(terms):
    """A reproducible publication check, separate from the 35 manual controls."""
    if not terms["cross_checked"]:
        return None
    rule = terms["psr"]
    item = terms["treaty"]
    return {
        "label": terms["label"],
        "rule_verified": rule["structured"],
        "staging_verified": True,
        "method": "English and Serbian Annex I, 2024 baseline and dated Serbian tariff",
        "edition": data.version("RS"),
        "code": terms["code"],
        "stage_note": f"Annex I · English p. {item['english']['source']['page']}, Serbian p. "
        f"{item['serbian']['source']['page']} · {terms['period']} · tariff from {terms['edition']}.",
        "rule_note": f"HS 2022 · {rule['key']} · {rule['rule']} · English p. {rule['page']}.",
    }


def illustration(terms, value):
    """An illustrative basic-duty comparison. No value appears in detail()."""
    pair = terms["pair"]
    if terms["status"] != "comparison" or not pair:
        return None
    return rates.comparison(value, Decimal(str(pair["normal"])), Decimal(str(pair["preference"])))


def guidance(terms):
    """A short decision-specific explanation in both desk languages."""
    issue = terms["issue"]
    if issue == "before_entry":
        return ["The agreement took effect on 1 June 2025.", "دخلت الاتفاقية حيز النفاذ في 1 يونيو 2025."]
    if issue == "period_review":
        return [
            "The last indexed Serbian tariff year is 2027. Later treaty columns do not establish the current duty.",
            "آخر سنة للتعرفة الصربية المفهرسة هي 2027. أعمدة الاتفاقية اللاحقة لا تثبت الرسم الساري.",
        ]
    if issue in {"not_in_edition", "no_annex_link", "changed_scope"}:
        return [
            "Verify the dated Serbian tariff code and scope. No automatic link to the 2024 concession.",
            "تحقق من الرمز الصربي ونطاقه في تاريخ الاستيراد. يلزم إثبات ربطه بامتياز عام 2024.",
        ]
    if issue == "unnamed_change":
        return [
            "The consolidation changed AE. I could not match this change to an AE instruction in SG 45/26. Confirm with Customs.",
            "عدّل النص الموحّد نسبة الإمارات، ولم يتضح سند هذا التعديل لبند الإمارات في العدد 45 لسنة 2026. راجع الجمارك.",
        ]
    if issue in {"initial_rate", "rate_disagreement"}:
        return [
            "The printed AE rate and treaty stage differ for this date. Confirm the applicable notice before comparing.",
            "تختلف النسبة المنشورة للإمارات عن مرحلة الاتفاقية في هذا التاريخ. تحقق من القرار الساري قبل المقارنة.",
        ]
    if issue == "unfinished_exception":
        return [
            "English and Arabic leave an exception unfinished for headings 8401–8487. Obtain an authoritative interpretation.",
            "الاستثناء الوارد في النصين الإنجليزي والعربي للبنود 8401–8487 غير مكتمل. اطلب تفسيراً رسمياً.",
        ]
    if issue == "quota_allocation":
        return [
            "The published quota is a ceiling. Confirm allocation and remaining volume before entry.",
            "الحصة المنشورة حد أقصى. تحقق من التخصيص والكمية المتبقية قبل الاستيراد.",
        ]
    if issue == "product_split":
        return [
            "This code covers separate product descriptions. Verify the exact goods before using either AE rate.",
            "يشمل هذا الرمز أوصافاً مختلفة. تحقق من وصف السلعة قبل استخدام أي نسبة للإمارات.",
        ]
    if issue == "exclusion":
        return [
            "Annex I excludes this product from concessions. Check the current ordinary tariff.",
            "تستثني القائمة الأولى هذه السلعة من الامتيازات. راجع التعرفة العادية السارية.",
        ]
    if issue in {"partial_spices", "partial_dairy", "precious_scope", "vehicle_scope"}:
        return [
            "Verify the exact product against the limited description in Appendix 3A before choosing its origin rule.",
            "طابق السلعة مع الوصف المحدد في الملحق 3A قبل اختيار قاعدة المنشأ.",
        ]
    if issue in {"compound", "supplementary_unit", "non_percentage"}:
        return [
            "Check product units, any specific or seasonal duties and declaration codes 02 and 05. A percentage alone is insufficient.",
            "تحقق من وحدات السلعة والرسوم النوعية أو الموسمية والرمزين 02 و05. النسبة وحدها لا تكفي.",
        ]
    if issue:
        return [
            "Conflicting or incomplete printed evidence. Confirm the exact code, scope and duty with Serbian Customs.",
            "الأدلة المنشورة متعارضة أو غير مكتملة. تحقق من الرمز والنطاق والرسم لدى الجمارك الصربية.",
        ]
    return [
        "Basic duty only. Confirm any lower applied MFN, origin proof, safeguards and other charges before filing.",
        "المقارنة للرسم الأساسي فقط. تحقق من أي رسم أقل للدولة الأولى بالرعاية وإثبات المنشأ والتدابير الوقائية والرسوم الأخرى قبل تقديم البيان.",
    ]


@lru_cache(maxsize=1)
def _counts():
    doc = _book()
    groups = []
    for pos, ed in enumerate(EDITION):
        counts = Counter(_verdict(code, pos, doc)[0] for code, year in doc["year_rows"].items() if year[pos])
        groups.append({**ed, "statuses": dict(sorted(counts.items())), "pairs": counts["comparison"]})
    return {
        "annex_rows": sum(map(len, doc["annex"].values())),
        "annex_codes": len(doc["annex"]),
        "heading_labels": len(doc["headings"]),
        "distinct_codes": len(doc["year_rows"]),
        "psr_entries": len(REGISTRY["rules"]),
        "article_3_4_default": True,
        "manual": len(MANUAL),
        "amendment_checked": len(doc["amendment"]),
        "unconfirmed_changes": len(REGISTRY["unconfirmed_amendment"]),
        "quotas": len(QUOTAS),
        "splits": len(SPLITS),
        "edition_sha256": PINS["rs-checked.json.gz"],
        "editions": groups,
    }


def coverage():
    return deepcopy(_counts())
