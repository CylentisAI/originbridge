"""Verified Mauritius CEPA commitments and separately dated customs guidance.

Only the UAE column is relevant to goods made in the Emirates. A current
domestic code, a base rate or an identical General/UAE entry cannot establish
an operative preference. Nothing in this reader establishes origin, import
admissibility or a quota balance.
"""

from __future__ import annotations

from collections import Counter
from copy import deepcopy
from datetime import date
from decimal import Decimal
from functools import lru_cache
import re

from cepa import national_data as data, national_rates as rates

FIRST = date(2025, 4, 1)
ANNIVERSARY = date(2026, 4, 1)
LATEST = date(2026, 10, 1)
LAST = date(2026, 12, 31)
# Conservative illustration windows. The first two publications are
# replacement tables only. These end dates are research cutoffs.
EDITION_WINDOWS = ((FIRST, date(2025, 6, 5)), (ANNIVERSARY, date(2026, 6, 12)), (LATEST, LAST))
PINS = {
    "mu-sources.json": "cd3cb69df6dc1df3c353b5c2c8b202d9885af5a5ea744bb1b7e8e7633d9ba7ff",
    "mu-checked.json.gz": "089c299d5278fb139cd8a393c7ca24255bbb29392a1d1f012dc1dc365d9f1645",
}
REGISTRY = data.checked("mu-sources.json", PINS["mu-sources.json"])
MANUAL = {code: row for (code, _), row in data.CHECKS["MU"].items()}


@lru_cache(maxsize=1)
def _book():
    if {k: v for k, v in data.MANIFEST["checks"].items() if k.startswith("mu-")} != PINS:
        raise RuntimeError("Mauritius evidence edition is not the pinned release")
    doc = data.checked("mu-checked.json.gz", PINS["mu-checked.json.gz"])
    papers = doc["editions"]
    a = doc["annex"]
    if (
        any(x["schema"] != 1 or x["direction"] != "AE-MU" or x["hs"] != 2022 for x in (doc, REGISTRY))
        or doc["annex_sha256"] != REGISTRY["annex_sha256"]
        or len(a) != 6874
        or not MANUAL.keys() <= a.keys()
        or {k: len(v) for k, v in papers.items()}
        != {"2025-04-01": 340, "2026-04-01": 106, "2026-10-01": 6978}
        or papers.keys() != REGISTRY["releases"].keys()
        or len(papers[LATEST.isoformat()].keys() & a.keys()) != 6816
        or len(REGISTRY["rules"]) != 122
        or len(REGISTRY["sources"]) != 32
        or len(doc["headings"]) != 2768
        or len(doc["drift"][LATEST.isoformat()]) != 78
    ):
        raise RuntimeError("Mauritius publication coverage mismatch")
    return doc


def _source(name="MU.pdf", page=None, title=None):
    item = REGISTRY["sources"][name]
    return {
        "title": title or item["title"],
        "url": item["url"] + (f"#page={page}" if page else ""),
        "sha256": item["sha256"],
        "page": page,
    }


def _agreement(page, title):
    return _source("MU-portal-signed.pdf", page, "CEPA · " + title)


def _integrated(page, title):
    return _source("MU.pdf", page, "MRA · 1 October 2026 · " + title)


def references():
    return [{**v, "file": k, "pages": [1, v["pages"]]} for k, v in REGISTRY["sources"].items()]


def _unique(items):
    seen = set()
    result = []
    for item in items:
        if item["url"] not in seen:
            seen.add(item["url"])
            result.append(item)
    return result


def _present():
    return _book()["editions"][LATEST.isoformat()]


def _plain(text):
    return text.lstrip("- ").rstrip(" :")


@lru_cache(maxsize=1)
def _changes():
    # The agreement permits transposition. A new sibling can narrow the
    # meaning of a residual "Other" line while leaving its number unchanged.
    changes = {}
    for code in _present().keys() ^ _book()["annex"].keys():
        changes.setdefault(code[:6], []).append(code)
    return {k: tuple(sorted(v)) for k, v in changes.items()}


def label(code):
    if not isinstance(code, str) or not re.fullmatch(r"[0-9]{8}", code):
        return None
    doc = _book()
    if code in MANUAL:
        return MANUAL[code]["label"]
    if row := _present().get(code):
        return _heading_label(row)
    if row := doc["annex"].get(code):
        return _plain(row[1])
    return None


def _heading_label(row):
    title = _plain(row[1])
    if title.casefold() in {"other", "new", "second-hand", "parts", "in can", "other goods", "other parts"}:
        levels = [_plain(_book()["headings"][i][3]) for i in row[-1]]
        title = " · ".join([*levels, title])
    return title


# Earlier customs publications announce changes only. Apply the
# individually identified deletions and additions to the search list,
# never a guessed one-to-one tariff lineage.
REVISIONS = (
    (date(2025, 10, 1), {"17049000"}, {"17049010", "17049090"}),
    (
        date(2026, 6, 13),
        {"31010000", "31051000", "94012010", "94012090"},
        {
            "31010010",
            "31010020",
            "31010030",
            "31010090",
            "31051010",
            "31051020",
            "31051030",
            "31051090",
            "94012000",
            "94018030",
        },
    ),
    (date(2026, 6, 20), set(), {"68109920"}),
    (
        LATEST,
        {
            "19019090",
            "21069090",
            "39233000",
            "84181010",
            "84182110",
            "84182910",
            "84183000",
            "84184000",
            "84186900",
        },
        set(),
    ),
)


def matches(prefix, on, limit=8):
    if not isinstance(prefix, str) or not re.fullmatch("[0-9]{0,8}", prefix):
        return [], 0
    # Only the October book is a whole domestic tariff. Never hide any
    # ordinary line because it was absent from a changes-only annex.
    if on >= LATEST:
        pool = _present().keys()
    elif on >= FIRST:
        pool = set(_book()["annex"])
        for day, book in _book()["editions"].items():
            if day <= on.isoformat():
                pool.update(book)
        for start, removed, added in REVISIONS:
            if start <= on:
                pool.difference_update(removed)
                pool.update(added)
    else:
        return [], 0
    matches = sorted(c for c in pool if c.startswith(prefix))
    return matches[: max(0, limit)], len(matches)


def _year(on):
    if on < FIRST:
        return None
    return on.year - FIRST.year + int((on.month, on.day) >= (FIRST.month, FIRST.day))


def _commitment(code, r, on):
    page, title, unit, base, category, annual, mode = r
    year = _year(on)
    quota = mode == "quota"
    continued = mode in {"immediate", "gradual"}
    cell = annual[min(5, year) - 1] if year and (year <= 5 or continued) else None
    selected = cell is not None and mode in {"immediate", "gradual", "reduced"}
    return {
        "code": code,
        "label": _plain(title),
        "unit": unit or None,
        "category": category,
        "category_cell": category,
        "mode": mode,
        "base_pct": float(base),
        "base_on": "2023-08-01",
        "year": year,
        "annual_cells": list(annual),
        "annual_pct": [float(v) for v in annual] if not quota else [None] * 5,
        "cell": cell,
        "scheduled_pct": float(cell) if selected else None,
        "bound_zero": continued,
        "print_clipped": code == "87042392",
        "source": _source("MU-a.pdf", page, f"Annex 2A · HS 2022 · {code} · {mode}"),
    }


def _edition(code, on):
    # Expose the nearest dated source for inspection when no active
    # comparison exists, but never transfer that source to another date.
    options = []
    for start, end in EDITION_WINDOWS:
        name = start.isoformat()
        row = _book()["editions"][name].get(code)
        if row:
            options.append((start, end, row))
    if not options:
        return None
    return next((opt for opt in reversed(options) if opt[0] <= on), options[0])


def _statutory(code, when):
    if not (record := _edition(code, when)):
        return None
    start, end, row = record
    page, title, unit, normal, uae, agency, excise, vat, levy, raw, last, refs = row
    release = start.isoformat()
    name = REGISTRY["releases"][release]
    tag = "MRA " + release + " · " + code
    gen = _source(name, page, f"{tag} · General {normal}%")
    pct = None if "Kg" in uae else float(uae)
    value = uae if pct is None else uae + "%"
    pref = _source(name, page, f"{tag} · UAE {value}")
    anchor = _source(name, page, f"{tag} · General {normal}% · UAE {value}")
    sources = [anchor]
    if last != page:
        sources.append(_source(name, last, f"{tag} · continuation"))
    if start == FIRST:
        sources.extend([_source("MU-note", 1), _source("MU-note", 2), _source("MU-reg.pdf", 1)])
    elif start == ANNIVERSARY:
        sources.extend([_source("MU-2026-notice.pdf", 1), _source("MU-NoticeCusLaws.pdf", 1)])
    else:
        sources.extend(
            [
                _integrated(4, "notes 2–3 · ordinary duty and identical columns"),
                _integrated(7, "note 16 · UAE origin and proof"),
                _integrated(8, "notes 16–17 · quotas and defective proof"),
                _integrated(1, "guidance only · latest law prevails"),
            ]
        )
    return {
        "code": code,
        "printed": raw,
        "label": _plain(title),
        "unit": unit,
        "general": {"tag": "General", "pct": float(normal), "raw": normal, "source": gen},
        "uae": {"tag": "UAE", "pct": pct, "raw": uae, "source": pref},
        "active_window": start <= when <= end,
        "start": release,
        "through": end.isoformat(),
        "label_change": code in _book()["drift"][release],
        "informational": True,
        "changes_only": start != LATEST,
        "source": anchor,
        "sources": sources,
        "agency": {"MO E": "MOE", "DCC B": "DCCB"}.get(agency, agency) or None,
        "agency_cell": agency,
        "excise": excise or None,
        "vat": vat or None,
        "levy": levy or None,
        "levy_column": start == LATEST and 156 <= page <= 162,
        "headings": [
            {
                "label": _plain(_book()["headings"][i][3]),
                "source": _integrated(_book()["headings"][i][0], "classification heading"),
            }
            for i in refs
        ],
    }


def _quota(treaty, statute):
    if not treaty or treaty["mode"] != "quota":
        return []
    text = treaty["annual_cells"][0]
    kg, rate = text.split(" Kg at ")
    current = (
        statute
        and statute["active_window"]
        and statute["uae"]["raw"].replace(" ", "") == text.replace(" ", "")
    )
    return [
        {
            "kg": int(kg.replace(",", "")),
            "pct": float(rate.split("%")[0]),
            "over_pct": statute["general"]["pct"] if current else None,
            "source": treaty["source"],
            "verified_column": bool(current),
            "allocation_known": False,
            "sources": _unique(
                [
                    treaty["source"],
                    *(statute["sources"] if current else []),
                    _source("MU-note", 2),
                    _integrated(8, "TRQ allocation and excess"),
                ]
            ),
        }
    ]


def _summary(kind, shift, exw, both, trace):
    if trace:
        chapters = " + ".join(trace)
        return [
            f"Article 3.3 requires wholly obtained inputs in HS {chapters}",
            f"تشترط المادة 3.3 أن تكون مدخلات الفصول {chapters} متحصّلاً عليها بالكامل",
        ]
    if kind == "parts":
        return [
            "CTH, or CTSH with 25% QVC when parts share the heading. Alternatively 35% QVC on EXW.",
            "تغيير البند، أو تغيير البند الفرعي مع محتوى مؤهل 25٪ عندما تندرج الأجزاء في البند نفسه. البديل محتوى مؤهل 35٪ من سعر المصنع.",
        ]
    if kind == "chemical":
        return [
            "CTH or 35% QVC on EXW. Check the separate same-heading limit and Appendix I processes.",
            "تغيير البند أو محتوى مؤهل 35٪ من سعر المصنع. تحقّق من الحد المنفصل لمواد البند نفسه ومن عمليات الملحق الأول.",
        ]
    if kind == "labneh":
        return [
            "Identify dehydrated yoghurt (labneh) first. Its CTH or 35% QVC alternative differs from the dairy trace rule.",
            "حدّد أولاً ما إذا كان المنتج لبنة مجففة. يختلف خيار تغيير البند أو المحتوى المؤهل 35٪ عن شرط تتبّع الألبان.",
        ]
    if kind == "clad":
        return [
            "Confirm the metal form. Semi-manufactures require unwrought clad inputs. Other forms fall under the chapter.",
            "أكّد شكل المعدن. تتطلّب المنتجات نصف المصنّعة مدخلات مكسوّة غير مشغولة. تتبع الأشكال الأخرى قاعدة الفصل.",
        ]
    if kind == "stones":
        return [
            "30% QVC on EXW applies to both scopes. Confirm the working of the stones before choosing CTH or CTSH.",
            "المحتوى المؤهل 30٪ من سعر المصنع ينطبق على النطاقين. تأكّد من معالجة الأحجار قبل اختيار تغيير البند أو البند الفرعي.",
        ]
    if kind == "metal":
        return [
            "CTH or the specific Annex 3A process for the metal’s form. Verify the operation separately.",
            "تغيير البند أو عملية التصنيع المحدّدة لشكل المعدن في الملحق 3أ. تحقّق من العملية بصورة مستقلة.",
        ]
    en = shift
    ar = {"CTH": "تغيير البند", "CTSH": "تغيير البند الفرعي"}[shift]
    if both:
        en += f" with {both['EXW']}% QVC on EXW"
        ar += f" مع محتوى مؤهل {both['EXW']}٪ من سعر المصنع"
    if exw:
        en += f" or {exw}% QVC on EXW"
        ar += f" أو محتوى مؤهل {exw}٪ من سعر المصنع"
    if kind == "worked":
        en += " for worked stones"
        ar += " للأحجار المشغولة"
    return [en + ".", ar + "."]


def _scope(code, key, row, on):
    # Annex 3A headnote 4. An ex selector applies only to the named
    # product. Determine a common alternative only where it appears in
    # both columns under the same article and basis.
    if not row["partial"]:
        return row["kind"], row
    chapter = REGISTRY["rules"][code[:2]]
    if key == "040390":
        if code == "04039010":
            return chapter["kind"], chapter  # liquid, not dehydrated
        return "labneh", {}
    if row["kind"] == "clad":
        return "clad", {}
    if key in {"7102", "7103", "7104"}:
        if on >= LATEST and code in {"71039100", "71039900"}:
            # The parent label explicitly limits these to otherwise worked stones.
            return "worked", row
        if row.get("exw") == chapter.get("exw") == 30:
            return "stones", {"exw": 30}
    raise RuntimeError("Unknown partial Mauritius rule")


def _origin(code, on):
    rules = REGISTRY["rules"]
    keys = [k for k in (code[:2], code[:4], code[:6]) if k in rules]
    if not keys:
        return None
    key = keys[-1]
    row = rules[key]
    kind, route = _scope(code, key, row, on)
    if route is rules[code[:2]] and row["partial"]:
        key = code[:2]
        row = route
    shift = route.get("ctc")
    exw = route.get("exw")
    both = deepcopy(route.get("combined"))
    trace = list(route.get("trace", []))
    summary = _summary(kind, shift, exw, both, trace)
    sources = []
    for name in dict.fromkeys([key, *reversed(keys)]):
        hit = rules[name]
        for page in range(hit["page"], hit["last"] + 1):
            sources.append(_agreement(page, f"Annex 3A · {hit['selector']}"))
    if row["partial"] and on >= LATEST and code in _present():
        sources.append(_integrated(_present()[code][0], "confirm product form and description"))
    sources.extend(
        [
            _agreement(24, "Article 3.4 · EXW and non-originating materials"),
            _agreement(25, "Articles 3.7–3.8 · tolerance and insufficient operations"),
            _agreement(46, "Annex 3A · alternative rules and ex entries"),
            _agreement(47, "Annex 3A · CTH, CTSH and QVC"),
            _agreement(22, "Articles 3.2–3.3 · qualifying production"),
            _agreement(23, "Articles 3.3–3.4 · wholly obtained goods and QVC"),
        ]
    )
    if kind == "chemical":
        sources.extend(_agreement(p, "Annex 3A · Appendix I · chemical processes") for p in (62, 63, 64))
    structured = bool(trace or shift or exw)
    result = {
        "key": key,
        "keys": keys,
        "page": row["page"],
        "selector": row["selector"],
        "kind": kind,
        "structured": structured,
        "summary": summary,
        "rule": summary[0],
        "rule_ar": summary[1],
        "ctc": shift,
        "exw": exw,
        "fob": None,
        "combined": both,
        "cap": None,
        "trace_required": bool(trace),
        "wholly_obtained_chapters": trace,
        "tolerance": 15 if shift else None,
        "tolerance_basis": "EXW" if shift or kind == "parts" else None,
        "same_heading_exw_pct": 20 if kind == "chemical" else None,
        "same_heading_materials": "all" if kind == "chemical" else None,
        "qvc_basis": "EXW" if exw or both else None,
        "conditions": [deepcopy(rules[k]) for k in keys],
        "partial_scope": any(rules[k]["partial"] for k in keys),
        "sources": _unique(sources),
    }
    if kind == "parts":
        result.update(
            shift_options={"same_heading": "CTSH", "otherwise": "CTH"},
            shift_option_tolerance=15,
            combined_if_same_heading={"EXW": 25},
        )
    return result


def _proof():
    return {
        "document_language": "en",
        "ordinary_validity_years": 1,
        "export_record_years_minimum": 5,
        "import_record_years_minimum": 5,
        "summary": [
            "Use an English certificate from the competent authority or an approved exporter’s declaration. Confirm electronic exchange, one-year validity, transit and any exception. Retain supporting records for at least five years from issue for the exporter and import for the importer, subject to longer domestic periods.",
            "قدّم شهادة باللغة الإنجليزية من الجهة المختصة أو إقرار منشأ من مصدّر معتمد. أكّد التبادل الإلكتروني والصلاحية لسنة وشروط العبور وأي استثناءات. احتفظ بالأدلة خمس سنوات على الأقل من الإصدار للمصدّر ومن الاستيراد للمستورد، أو مدة أطول وفق القانون المحلي.",
        ],
        "sources": [
            _source("MU-note", 1),
            _agreement(29, "Article 3.14 · transport and transit"),
            _agreement(30, "Articles 3.14–3.15 · transit and free zones"),
            _agreement(32, "Articles 3.17–3.18 · invoices, proof, language and validity"),
            _agreement(33, "Articles 3.18–3.19 · exceptions and certificate"),
            _agreement(34, "Articles 3.20–3.21 · electronic exchange and approved exporters"),
            _agreement(35, "Article 3.22 · issue procedure"),
            _agreement(38, "Article 3.29 · denial"),
            _agreement(42, "Article 3.32 · records"),
            _integrated(8, "note 17 · defective proof"),
        ],
    }


def _plastic(code):
    if code.startswith(("3923291", "3923292")):
        return "bag_proof"
    if code == "42029291" or code.startswith(("392321", "3923299")):
        return "bags"
    if code in {"39172911", "39173911", "39249091", "39249094"} or code.startswith("3924101"):
        return "single_use"
    if code in {"39249093", "39249096"} or code.startswith("3924102"):
        return "registration"
    if code.startswith(("392410", "3924909", "391729", "391739")):
        return "reusable"
    return None


def _revision(code, when):
    # A dated deletion is different from a line simply absent from the
    # integrated register. Neither case authorises an automatic substitution.
    if code == "39233000":
        return "bottle_split"
    if code == "33049990":
        return "baby"
    if any(code in removed and when >= start for start, removed, _ in REVISIONS):
        return "withdrawn"
    if when >= LATEST and code not in _present():
        return "absent"
    return None


def _variants(code):
    if code[:6] not in _changes():
        return []
    possible = {c for c in _present() if c[:6] == code[:6] and c != code}
    if code in {"19019090", "21069090", "84181010", "84182110", "84182910"}:
        possible = {c for c in possible if c[:7] == code[:7]}
    elif code in {"94012010", "94012090"}:
        possible.add("94018030")
    return [
        {
            "code": c,
            "label": _heading_label(_present()[c]),
            "source": _integrated(_present()[c][0], f"{c} · check classification"),
        }
        for c in sorted(possible, key=lambda c: (c[:7] != code[:7], c not in _changes()[code[:6]], c))
    ]


def _verdict(code, when, treaty, statute, psr):
    if when < FIRST:
        return "before_entry", "before_entry"
    if code.startswith("98"):
        return "normal_only", "administrative"
    if not treaty:
        if code.startswith("392330"):
            return "conditions", "bottle_split"
        if code == "33049920":
            return "conditions", "baby"
        if not statute["active_window"]:
            return "period_review", "new_code"
        return "source_warning", "new_code"
    if change := _revision(code, when):
        if change == "withdrawn":
            return "withdrawn", change
        if change == "absent":
            return "source_warning", change
        return "conditions", change
    mode = treaty["mode"]
    if statute and statute["start"] <= when.isoformat() and statute["label_change"]:
        return "source_warning", "clipped" if treaty["print_clipped"] else "wording"
    active = bool(statute and statute["active_window"])
    if mode == "quota":
        return "quota", "quota"
    if mode == "exclusion":
        return "excluded", "excluded"
    if mode == "sensitive":
        return "conditions", "sensitive"
    if _plastic(code) in {"bags", "single_use"}:
        return "conditions", _plastic(code)
    if (
        code[:6] in _changes()
        and treaty["label"].casefold().startswith("other")
        and (
            when >= LATEST
            or code == "68109990"
            and when >= date(2026, 6, 20)
            or code == "94018090"
            and when >= date(2026, 6, 13)
            or code.startswith("22")
        )
    ):
        return "conditions", "residual"
    if not treaty["cell"]:
        return "period_review", "later"
    if active:
        general = statute["general"]["pct"]
        pref = statute["uae"]["pct"]
        if general == pref:
            return "normal_only", "equal"
        if general < pref or pref != treaty["scheduled_pct"]:
            return "source_warning", "disagreement"
    if not psr or not psr["structured"]:
        return "rule_review", "rule_scope"
    if psr["trace_required"]:
        return "conditions", "trace"
    if not active:
        # No stage of a change-only table can prove all other general duties.
        # Avoid extending an unresolved family or changed wording to another date.
        if code not in _present() or code in _book()["drift"][LATEST.isoformat()]:
            return "source_warning", "wording" if code in _present() else "absent"
        return "rate_only", "unpriced"
    return "comparison", None


def _pair(when, treaty, statute):
    gen = statute["general"]
    uae = statute["uae"]
    return {
        "normal": gen["pct"],
        "preference": uae["pct"],
        "normal_source": gen["source"],
        "preference_source": uae["source"],
        "treaty_source": treaty["source"],
        "normal_tag": "General",
        "preference_tag": "UAE",
        "on": when.isoformat(),
        "normal_start": statute["start"],
        "edition": statute["start"],
        "through": statute["through"],
        "equal": False,
        "informational": True,
    }


def _special_sources(code, when):
    plastic = _plastic(code)
    if plastic in {"bags", "bag_proof"}:
        yield _source(
            "MU-Plastic-1.pdf", 3, "GN 197/2020 · regulations 3–5 · scope, prohibition and exemptions"
        )
        yield _source("MU-Plastic-1.pdf", 4, "GN 197/2020 · biodegradable and compostable bags")
        yield _source("MU-Plastic-1.pdf", 5, "GN 197/2020 · registration and clearance")
        if when >= date(2025, 10, 1):
            yield _source("MU-Plastic-Amendment-2025.pdf", 2)
        yield _integrated(299, "carrier bags · pooled quantity and registration note")
        yield _integrated(300, "continuation of exempt uses")
    if plastic in {"single_use", "registration", "reusable"}:
        yield _source("MU-Plastic-3.pdf", 2, "GN 156/2020 · home consumption, registration and scope")
        yield _source("MU-Plastic-3.pdf", 3, "GN 156/2020 · regulation 11 · clearance")
        yield _source("MU-Plastic-3.pdf", 7, "GN 156/2020 · biodegradable products")
        yield _source("MU-Plastic-3.pdf", 8, "GN 156/2020 · non-biodegradable products")
        yield _source("MU-Plastic-4.pdf", 1)
        yield _source("MU-Plastic-5.pdf", 1)
        if when >= date(2025, 6, 14):
            yield _source("MU-Plastic-6.pdf", 1)
        if when >= date(2025, 10, 1):
            yield _source("MU-Plastic-7.pdf", 1)
        if when >= date(2026, 1, 15):
            yield _source("MU-Plastic-Exemption.pdf", 1)
        if code.startswith("392410"):
            yield _integrated(304, "starred items · distinguish the separate quota column")
    if code.startswith(("392330", "220110", "220190", "220210")):
        yield _source("MU-NotPlasticBottles.pdf", 1)
        yield _source("MU-NotPlasticBottles.pdf", 2)
        yield _source("MU-Anx1PlasticBottles.pdf", 1)
    if code.startswith(("190190", "190590", "210690")):
        yield _source("MU-NotPlasticBottles.pdf", 2)
        yield _source("MU-Anx2PlasticBottles.pdf", 1)
        yield _source("MU-Anx2PlasticBottles.pdf", 2)
    if code.startswith(("170490", "1806", "210500")):
        yield _source("MU-Notice290925.pdf", 1)
        yield _source("MU-Annex2-290925.pdf", 1)
        yield _source("MU-Annex2-290925.pdf", 2)
    if code.startswith(("190219", "310100", "310510", "940120", "940180")):
        yield _source("MU-NoticeCusLaws.pdf", 1)
        yield _source("MU-Ann1CusLaws.pdf", 1 if code.startswith(("190219", "310100")) else 2)
    if code.startswith("681099"):
        yield _source("MU-NotBudget26.pdf", 1)
        yield _source("MU-Ann1Budget26.pdf", 1)
    if code.startswith("8418"):
        yield _source("MU-NoticeEnergy.pdf", 1)
        yield _source("MU-Annx1Energy.pdf", 1)
        yield _source("MU-Annx1Energy.pdf", 2)
    if code.startswith("87"):
        yield _source("MU-reg.pdf", 1)
    if when >= date(2026, 11, 1) and code[:2] <= "22":
        yield _source("MU-Notice301026.pdf", 1)


def _sources(out, when):
    result = []
    if statute := out["statutory"]:
        result.append(statute["source"])
    if treaty := out["treaty"]:
        result.append(treaty["source"])
    result.extend(_special_sources(out["code"], when))
    if statute:
        result.extend(statute["sources"])
    result.extend(
        [
            _source("MU-n.pdf", 1),
            _agreement(11, "Article 2.4 · Mauritian concessions and lower MFN"),
            _agreement(12, "Articles 2.5–2.6 · acceleration and tariff splits"),
            _source("MU-note", 1),
            _source("MU-2026-notice.pdf", 1),
            _integrated(4, "notes 2–3 · equal columns"),
            _source("MU-CTA.pdf", 3, "Customs Tariff Act · basic duty and exemptions · information copy"),
            _integrated(1, "guidance only · official law prevails"),
            _agreement(88, "Article 7.3 · check bilateral safeguards"),
        ]
    )
    if when >= date(2026, 11, 17) and when <= LAST:
        result.append(_source("MU-Notice171126.pdf", 1))
    if out["psr"]:
        result.extend(out["psr"]["sources"])
    result.extend(out["proof"]["sources"])
    return _unique(result)


def detail(code, when):
    if not isinstance(code, str) or not re.fullmatch(r"[0-9]{8}", code):
        return None
    row = _book()["annex"].get(code)
    statute = _statutory(code, when)
    if not row and not statute:
        return None
    treaty = _commitment(code, row, when) if row else None
    psr = _origin(code, when)
    status, issue = _verdict(code, when, treaty, statute, psr)
    active = bool(statute and statute["active_window"])
    pair = _pair(when, treaty, statute) if status == "comparison" else None
    structured = bool(psr and psr["structured"] and treaty)
    selected = status in {"comparison", "rate_only"}
    verified = bool(
        treaty
        and when >= FIRST
        and (treaty["cell"] or treaty["mode"] == "exclusion")
        and status not in {"source_warning", "withdrawn"}
        and issue not in {"bottle_split", "baby", "residual"}
    )
    period = None
    if selected:
        period = f"Year {treaty['year']}" if treaty["year"] <= 5 else "Bound zero"
    if not active and treaty:
        title = MANUAL.get(code, {}).get("label", treaty["label"])
    elif active and statute["start"] != LATEST.isoformat():
        title = MANUAL.get(code, {}).get("label", statute["label"])
    else:
        title = label(code)
    controls = list(dict.fromkeys(x for x in (issue, _plastic(code)) if x))
    out = {
        "code": code,
        "on": when.isoformat(),
        "status": status,
        "issue": issue,
        "controls": controls,
        "label": title,
        "headings": statute["headings"] if statute else [],
        "treaty": treaty,
        "commitments": [treaty] if treaty else [],
        "statutory": statute,
        "psr": psr,
        "structured": structured,
        "trace_required": bool(psr and psr["trace_required"]),
        "category": treaty["category"] if treaty else None,
        "period": period,
        "stage_known": verified,
        # The common comparison and its nested general track are dated.
        # Annex 2A's 2023 MFN remains a separate historical reference.
        "base_pct": pair["normal"] if pair else None,
        "preference_pct": treaty["scheduled_pct"] if selected else None,
        "general_pct": pair["normal"] if pair else None,
        "date_in_scope": active,
        "edition": statute["start"] if active else None,
        "edition_sha256": PINS["mu-checked.json.gz"],
        "individually_checked": code in MANUAL,
        "cross_checked": bool(treaty),
        "origin_trial": structured and selected,
        "pair": pair,
        "quota": _quota(treaty, statute),
        "variants": _variants(code) if code[:6] in _changes() and not pair else [],
        "classification": None,
        "proof": _proof(),
        "declaration_selected": False,
        "eligibility_determined": False,
        "informational": True,
    }
    if issue == "equal":
        from cepa import mauritius_origin
        out["origin_trial"] = mauritius_origin.equal_supported(out)
    out["sources"] = _sources(out, when)
    return out


def stage(terms):
    def number(value):
        return Decimal(str(value)) if value is not None else None

    return (
        terms["status"],
        number(terms["base_pct"]) if terms["pair"] else None,
        number(terms["preference_pct"]),
        terms["period"],
    )


def check(terms):
    if not terms["treaty"]:
        return None
    row = terms["treaty"]
    rule = terms["psr"]
    where = f"Annex 2A p. {row['source']['page']} · {row['category_cell']}."
    if row["mode"] == "gradual":
        where += " Equal cuts every 1 April from 2025."
    if terms["issue"]:
        where += " " + guidance(terms)[0]
    return {
        "code": terms["code"],
        "label": terms["label"],
        "method": "Mauritius · CEPA Annexes 2A and 3A with separate MRA publications",
        "edition": data.version("MU"),
        "rule_verified": terms["structured"],
        "staging_verified": terms["stage_known"],
        "stage_note": where,
        "rule_note": f"HS 2022 · {rule['selector']} · {rule['summary'][0]} · CEPA p. {rule['page']}.",
    }


def illustration(terms, value):
    pair = terms["pair"]
    if not pair or terms["status"] != "comparison":
        return None
    return rates.comparison(value, Decimal(str(pair["normal"])), Decimal(str(pair["preference"])))


GUIDES = {
    "before_entry": (
        "CEPA entered into force on 1 April 2025.",
        "دخلت الاتفاقية حيز النفاذ في 1 أبريل 2025.",
    ),
    "comparison": (
        "MRA basic-duty illustration only. Check current law, origin, shipment, licences, safeguards and other charges before pricing.",
        "تقدير للرسم الأساسي وفق دليل مصلحة الإيرادات فقط. تحقّق من القانون الساري والمنشأ والشحن والتراخيص وتدابير الوقاية والرسوم الأخرى قبل التسعير.",
    ),
    "administrative": (
        "This domestic code is for administrative use. Check the underlying product classification.",
        "هذا الرمز المحلي مخصّص لأغراض إدارية. تحقّق من تصنيف المنتج نفسه.",
    ),
    "bottle_split": (
        "From 1 October 2026, check 39233010 for plastic bottles containing goods and 39233090 for other goods. Verify bottle dimensions, home use, licence, excise and exceptions.",
        "من 1 أكتوبر 2026 تحقّق من 39233010 للقوارير البلاستيكية المحتوية على سلع و39233090 لغيرها. راجع الأبعاد والاستهلاك المحلي والترخيص والضريبة الانتقائية والإعفاءات.",
    ),
    "baby": (
        "The October 2026 tariff lists baby lotions under 33049920. Confirm the product before using residual code 33049990.",
        "يُدرج جدول أكتوبر 2026 مستحضرات ترطيب الأطفال تحت 33049920. أكّد المنتج قبل استخدام الرمز المتبقي 33049990.",
    ),
    "new_code": (
        "This number appears in a dated domestic table only. Obtain an official correspondence to Annex 2A before relying on the UAE column.",
        "يرد هذا الرقم في جدول محلي مؤرّخ فقط. اطلب تأكيداً رسمياً للبند المقابل في الملحق 2أ قبل الاعتماد على عمود الإمارات.",
    ),
    "withdrawn": (
        "A dated amendment removed the earlier selector. Check the successor descriptions and units with the importer.",
        "حذف تعديل مؤرّخ الرمز السابق. راجع الأوصاف والوحدات البديلة مع المستورد.",
    ),
    "absent": (
        "The earlier code is absent from the October 2026 register. Confirm the applicable code for the shipment date.",
        "الرمز السابق غير موجود في سجل أكتوبر 2026. تحقّق من الرمز المنطبق بتاريخ الشحن.",
    ),
    "clipped": (
        "The printed description is clipped on Annex 2A page 303. Verify the complete vehicle description before matching.",
        "وصف المركبة مبتور في الصفحة 303 من الملحق 2أ. تحقّق من الوصف الكامل قبل المطابقة.",
    ),
    "wording": (
        "The domestic description differs from the agreement. Check the exact product and any revised tariff splits.",
        "يختلف الوصف المحلي عن وصف الاتفاقية. راجع المنتج بدقة وأي تقسيمات مستحدثة للبند.",
    ),
    "residual": (
        "An adjacent tariff split may change the scope of this residual line. Recheck the classification against the full description.",
        "قد يُغيّر التقسيم الجديد نطاق هذا البند المتبقي. أعد التحقّق من التصنيف وفق الوصف الكامل.",
    ),
    "bags": (
        "Plastic bag restrictions can prohibit import. Verify the polymer, applicable standards, territory, exemption and registration before quoting.",
        "قد تحظر قيود الأكياس البلاستيكية الاستيراد. تحقّق من البوليمر والمواصفات والإقليم والإعفاء والتسجيل قبل تقديم العرض.",
    ),
    "single_use": (
        "Home-use imports of listed non-biodegradable single-use items are restricted. Confirm product, territory and a valid exception. A packaging authorisation for a local manufacturer cannot establish importer clearance.",
        "يُقيَّد استيراد المنتجات غير القابلة للتحلّل والمعدّة للاستخدام مرة واحدة للاستهلاك المحلي. تحقّق من المنتج والإقليم والاستثناء. ترخيص التعبئة للمصنّع المحلي لا يثبت موافقة الاستيراد.",
    ),
    "sensitive": (
        "Sensitive line. Zero is the baseline. Exceptional increases are capped for the UAE at half the new rate and return to zero afterwards. Verify whether a measure applies.",
        "بند حسّاس أساسه صفر. عند الزيادة الاستثنائية لا يتجاوز الرسم على الإمارات نصف النسبة الجديدة ثم يعود إلى الصفر. تحقّق من سريان أي تدبير.",
    ),
    "excluded": (
        "Annex 2A excludes this line from a cut. Check the applicable ordinary duty and any lower MFN rate.",
        "يستثني الملحق 2أ هذا البند من التخفيض. تحقّق من الرسم العادي وأي رسم أقل للدولة الأولى بالرعاية.",
    ),
    "later": (
        "The selected date is beyond the five printed years. Confirm the later treatment with Mauritius Customs.",
        "يقع التاريخ المختار بعد السنوات الخمس المنشورة. أكّد المعاملة اللاحقة مع جمارك موريشيوس.",
    ),
    "equal": (
        "General and UAE rates match. MRA note 3 says no preferential rate operates. Verify excise, VAT and any permits separately.",
        "يتساوى الرسم العام ورسم الإمارات. وفق الملاحظة 3 لا تسري نسبة تفضيلية. تحقّق من الضريبة الانتقائية وضريبة القيمة المضافة والتصاريح بصورة منفصلة.",
    ),
    "disagreement": (
        "Reconcile the two publications and any lower MFN rate before pricing.",
        "طابق المنشورين وتحقّق من أي رسم أقل للدولة الأولى بالرعاية قبل التسعير.",
    ),
    "rule_scope": (
        "Confirm the form or processing of the product to select the applicable origin rule.",
        "أكّد شكل المنتج أو طريقة معالجته لاختيار قاعدة المنشأ المنطبقة.",
    ),
    "trace": (
        "Trace the origin and lots of the required inputs before pricing.",
        "تتبّع منشأ المدخلات المطلوبة ودفعاتها قبل التسعير.",
    ),
    "unpriced": (
        "Conditional treaty stage only. Obtain the ordinary and UAE rates for this date. The 2023 base cannot establish savings.",
        "مرحلة الاتفاقية مشروطة فقط. احصل على النسبة العامة ونسبة الإمارات لهذا التاريخ. لا يُثبت أساس 2023 قيمة الوفر.",
    ),
}


def guidance(terms):
    issue = terms["issue"]
    if issue == "quota" and not terms["treaty"]["cell"]:
        en, ar = GUIDES["later"]
    elif issue == "quota":
        q = terms["quota"][0]
        cap = f"{q['kg']:,}"
        rate = f"{q['pct']:g}"
        en = f"Check remaining allocation for {cap} kg at {rate}%. Claims follow the validation time of the bill of entry for home consumption. General duty applies to excess quantities."
        ar = f"تحقّق من رصيد الحصة البالغة {cap} كغ بنسبة {rate}٪. يكون التخصيص بحسب وقت اعتماد بيان الاستهلاك المحلي. تخضع الكمية الزائدة للرسم العام."
        if not q["verified_column"]:
            en += " Confirm both current tariff columns before relying on the treaty quota."
            ar += " أكّد النسبتين الساريتين قبل الاعتماد على حصة الاتفاقية."
    else:
        en, ar = GUIDES[issue or "comparison"]
    if issue != "before_entry":
        if issue == "equal" and terms.get("origin_trial"):
            en += " You can still check the production rule separately. Both listed customs rates are zero."
            ar += " يمكنك فحص قاعدة الإنتاج بشكل منفصل. كلتا نسبتي الرسم الجمركي المدرجتين صفر."
        if "bag_proof" in terms["controls"] or "registration" in terms["controls"]:
            en += " Confirm environmental standards, registration and import clearance."
            ar += " أكّد المعايير البيئية والتسجيل وموافقة الاستيراد."
        if "reusable" in terms["controls"]:
            en += " Confirm reusability and applicable environmental controls."
            ar += " تحقّق من إمكان إعادة الاستخدام والضوابط البيئية المنطبقة."
        if terms["code"] == "84818000":
            en += " Check MSB requirements for specified butane and LPG regulators."
            ar += " راجع متطلبات هيئة المواصفات لمنظّمات غاز البوتان والغاز المسال المحدّدة."
        if terms["code"] in {"18069091", "18069099"}:
            en += " Check the sugar content for the excise treatment."
            ar += " تحقّق من محتوى السكر لتحديد الضريبة الانتقائية."
    return [en, ar]


@lru_cache(maxsize=1)
def _counts():
    doc = _book()
    annex = doc["annex"]
    active = _present()
    all_codes = annex.keys() | active.keys()
    editions = []
    for start, end in EDITION_WINDOWS:
        name = start.isoformat()
        rows = doc["editions"][name]
        stats = Counter()
        for code in rows:
            r = annex.get(code)
            commitment = _commitment(code, r, start) if r else None
            statute = _statutory(code, start)
            status, _ = _verdict(code, start, commitment, statute, _origin(code, start))
            stats[status] += 1
        editions.append(
            {
                "start": name,
                "through": end.isoformat(),
                "codes": len(rows),
                "changes_only": start != LATEST,
                "statuses": dict(sorted(stats.items())),
                "pairs": stats["comparison"],
                "overlap": len(annex.keys() & rows.keys()),
                "wording_changes": len(doc["drift"][name]),
                "source": _source(REGISTRY["releases"][name], 2 if start == FIRST else 1),
            }
        )
    return {
        "annex_rows": len(annex),
        "annex_codes": len(annex),
        "treaty_paths": len(annex),
        "distinct_codes": len(all_codes),
        "ordinary_overlap": len(annex.keys() & active.keys()),
        "statutory_paths": len(active),
        "statutory_only": len(active.keys() - annex.keys()),
        "treaty_only": len(annex.keys() - active.keys()),
        "statutory_selectors": len(active),
        "administrative_codes": sum(c.startswith("98") for c in active),
        "psr_entries": len({v["selector"] for v in REGISTRY["rules"].values()}),
        "psr_selectors": len(REGISTRY["rules"]),
        "manual": len(MANUAL),
        "editions": editions,
        "modes": dict(sorted(Counter(r[-1] for r in annex.values()).items())),
        "trial_codes": editions[-1]["pairs"],
        "edition_sha256": PINS["mu-checked.json.gz"],
    }


def coverage():
    return deepcopy(_counts())
