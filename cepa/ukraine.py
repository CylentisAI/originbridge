"""Dated Ukrainian import tariff and CEPA evidence for UAE consignments.

The ordinary column is the independently read WTO rate in Law 2697-IX.
Special regimes, end use and proof require case review. Later printed
columns are visible as evidence, never priced across an unresolved date.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from copy import deepcopy
from datetime import date
from decimal import Decimal
from functools import lru_cache
import re

from cepa import national_data as db, national_rates as rates

ENTRY = FIRST = date(2026, 7, 1)
LAST = date(2026, 12, 29)
FIRST_COLUMN_END = date(2026, 12, 31)
PINS = {
    "ua-sources.json": "f775d4b0ecdc754b532a5182e2777d7f3f8a1480ec6eb474ac4f92cccf03b555",
    "ua-checked.json.gz": "9cc995081d74ed156836e0740ed07b1765eb113014bbda96a507942cc819e8b9",
}
REGISTRY = db.checked("ua-sources.json", PINS["ua-sources.json"])
MANUAL = {code: x for (code, _), x in db.CHECKS["UA"].items()}

# Physical pages in the 1,483-page signed English scan, additional to the
# dated control sample. Never infer page numbers from neighbouring codes.
_SUPPLEMENT_PAGES = {
    "0901110010": 104,
    "0904110000": 105,
    "1101001100": 109,
    "2501001000": 186,
    "3901300000": 299,
    "6202409000": 413,
    "8112411000": 496,
    "8112419000": 496,
    "8410110000": 512,
    "8418102010": 520,
    "8507600000": 573,
    "8541430000": 602,
    "8709111000": 636,
    "8716109200": 638,
    "9018110000": 650,
}
_VISUAL = {
    code: int(match[1])
    for code, record in MANUAL.items()
    if (match := re.search(r"Signed Annex 2A pp?\.(?:26 and )?(\d+)\.$", record["stage_note"]))
}
_VISUAL.update(_SUPPLEMENT_PAGES)


def pins():
    current = {k: v for k, v in db.MANIFEST["checks"].items() if k.startswith("ua-")}
    if current != PINS:
        raise RuntimeError("Ukrainian authority editions disagree")
    return dict(current)


def references():
    return deepcopy([v for k, v in REGISTRY["sources"].items() if k != "main"])


def _source(key, page=None, title=None):
    ref = REGISTRY["sources"][key]
    url = ref["url"]
    if ref["pages"]:
        if not isinstance(page, int) or isinstance(page, bool) or not 1 <= page <= ref["pages"][-1]:
            raise ValueError("Out-of-range Ukrainian source page")
        # The Ukrainian Parliament viewer opens at its cover. Retain the
        # local PDF page and printed page in the title for manual navigation.
        if key == "treaty":
            url += "#page=" + str(page)
    return dict(title=title or ref["title"], url=url, page=page, sha256=ref["sha256"])


def _law(n, description):
    second = n > 649
    page = n - 649 if second else n
    return _source("law2" if second else "law1", page, f"Law 2697-IX · {description} · p. {n} · PDF {page}")


@lru_cache(maxsize=1)
def _book():
    release = pins()
    book = db.checked("ua-checked.json.gz", release["ua-checked.json.gz"])
    header = dict(
        schema=1, direction="AE-UA", entry=ENTRY.isoformat(), first=FIRST.isoformat(), last=LAST.isoformat()
    )
    if (
        any(obj[k] != v for k, v in header.items() for obj in (book, REGISTRY))
        or book["source_sha256"] != release["ua-sources.json"]
        or book["index_sha256"] != db.MANIFEST["markets"]["UA"]["sha256"]
        or db.REVIEWS["UA"]["entry"] != ENTRY.isoformat()
        or any(REGISTRY["sources"]["main"][k] != v for k, v in db.SOURCES["UA"]["sources"][0].items())
        or len(book["psr"]) != 44
        or len(book["headings"]) != 3709
    ):
        raise RuntimeError("Inconsistent Ukrainian treaty or tariff sources")
    seen = set()
    for key, row, base, mode, annual, flag in db._rows("UA"):
        item = book["items"].get(key)
        if not item or key in seen:
            raise RuntimeError("Inconsistent Ukrainian tariff code")
        loc, _, cat, printed, warning, page, cell = item
        rate = cell if flag == "specific" else cell.replace(",", ".")
        if (
            (loc, rate, cat, printed, warning) != (row, base, mode, annual, flag)
            or len(annual) != 5
            or not 1 <= page <= 1294
            or (page <= 649) != (key[:2] < "50")
        ):
            raise RuntimeError("Inconsistent Ukrainian customs cells")
        seen.add(key)
    if (
        len(seen) != len(book["items"])
        or len(seen) != 11008
        or len(MANUAL) != 38
        or len(_VISUAL) != 53
        or not MANUAL.keys() <= _VISUAL.keys() <= seen
        or not all(26 <= n < 681 for n in _VISUAL.values())
    ):
        raise RuntimeError("Inconsistent Ukrainian tariff coverage")
    return book


def matches(prefix, on, limit=8):
    if not (isinstance(prefix, str) and re.fullmatch("[0-9]{0,10}", prefix) and FIRST <= on <= LAST):
        return [], 0
    keys = [k for k in _book()["items"] if k.startswith(prefix)]
    return keys[: max(0, limit)], len(keys)


def label(code):
    if not isinstance(code, str):
        return None
    if code in MANUAL:
        return MANUAL[code]["label"]
    item = _book()["items"].get(code)
    if not item:
        return None
    leaf = item[1].lstrip(" -–")
    if leaf.casefold().startswith(("інш", "решт")):
        for i in (8, 6, 4):
            parent = _book()["headings"].get(code[:i])
            if parent:
                name = parent[2].strip(" -–:")
                if not name.casefold().startswith("інш"):
                    return name + " · " + leaf
    return leaf


def _parents(code):
    result = []
    for i in (4, 6, 8):
        k = code[:i]
        if row := _book()["headings"].get(k):
            first, last, name = row
            result.append(dict(key=k, label=name, page=first, last=last, source=_law(first, k)))
    return result


@lru_cache(maxsize=1)
def _mapping():
    """Map the 44 signed rows. A partial scope cannot replace a general one by HS alone."""
    lookup = defaultdict(list)
    for i, (selector, *_) in enumerate(_book()["psr"], 1):
        name = selector.removeprefix("ex ")
        if len(name) == 2:
            codes = (name + f"{j:02d}" for j in range(1, 100))
        elif "–" in name:
            a, b = map(int, name.split("–"))
            codes = (f"{j:04d}" for j in range(a, b + 1))
        else:
            codes = name.split(", ")
        for k in codes:
            lookup[k].append(i)
    return dict(lookup)


@lru_cache(maxsize=1500)
def _route(hs4):
    """Return all applicable row numbers and only the unambiguous arithmetic branches."""
    candidates = tuple(reversed(_mapping().get(hs4, ())))
    first = candidates[0] if candidates else None
    # Dense rows first. Keep the displaced general descriptions for context.
    rule = _book()["psr"][first - 1] if first else None

    def result(kind, ctc=None, cap=None, together=None):
        return candidates, kind, ctc, cap, together

    if first in {5, 12, 16, 25, 26, 28, 35, 38}:
        return result("product_scope")
    if first in {1, 17, 29}:
        return result("wholly_obtained")
    if first in {2, 3, 4, 6, 7, 8, 9, 13, 15, 19, 22}:
        return result("wholly_obtained_materials")
    if first == 18:
        return result("different_materials")
    if first == 21:
        return result("processing")
    if first in {23, 32, 33, 34}:
        return result("ceiling_only", None, rule[5])
    if first in {40, 41, 42, 43, 44}:
        together = int(re.search(r"([0-9]+)%", rule[4]).group(1))
        return result("parallel", "CTSH", rule[5], together)
    if first == 24:
        return result("refining", "CTSH", rule[5])
    if rule:
        if rule[4] not in {"CC", "CTH", "CTSH"} or not isinstance(rule[5], int):
            raise RuntimeError("Unexpected Ukrainian origin branch")
        return result("listed", rule[4], rule[5])
    if "53" <= hs4[:2] <= "60":
        return result("textile")
    if "50" <= hs4[:2] <= "63":
        return result("ceiling_only", None, 65)
    if "28" <= hs4[:2] <= "38":
        return result("chemicals", "CTH", 65)
    return result("default", "CTH", 65)


_VALUATION = [
    "Art. 3.1. Use EXW paid to the last manufacturer in a Party, all inputs included, less refundable domestic taxes. Value non-originating and unknown inputs at import customs value. Only if unascertainable use their first ascertainable price paid in a Party.",
    "المادة 3.1. استخدم سعر باب المصنع المدفوع لآخر مصنّع في إحدى الدولتين شاملاً كل المدخلات وبعد خصم الضرائب المحلية القابلة للاسترداد. قيّم المواد غير الناشئة ومجهولة المنشأ بقيمة الاستيراد الجمركية. عند تعذّر تحديدها فقط استخدم أول سعر مدفوع يمكن تحديده في إحدى الدولتين.",
]
_TOLERANCE = [
    "Art. 3.7. Non-shifting inputs may use 15% EXW only within applicable non-originating limits. Keep separate routes separate.",
    "المادة 3.7. لا يطبق تسامح 15٪ من سعر المصنع على المواد التي لم يتغير تصنيفها إلا ضمن الحدود المقررة للمواد غير الناشئة. افحص كل مسار على حدة.",
]
_CHEMICAL = [
    "Headnote 8. Check the separate 20% EXW limit on all same-heading materials. Never add tolerances. Review process alternatives and the separation prohibition.",
    "الملاحظة 8. افحص الحد المنفصل البالغ 20٪ من سعر المصنع لجميع مواد البند نفسه. لا تجمع نسب التسامح. راجع بدائل التصنيع وحظر الفصل.",
]
_HOLDS = {
    "product_scope": (
        "Identify the described product before choosing between the narrower rule and its fallback.",
        "حدّد صنف المنتج قبل اختيار القاعدة الخاصة أو القاعدة الأعم.",
    ),
    "wholly_obtained": (
        "Verify wholly obtained status and keep the lot records.",
        "تحقّق من أن المنتج متحصّل عليه بالكامل واحتفظ بسجلّات الدفعات.",
    ),
    "different_materials": (
        "Separate modified mucilages and thickeners from other products. Check the all-materials test and the alternative ceiling.",
        "ميّز المواد الهلامية والمثخّنات المعدلة عن بقية المنتجات. راجع اختبار جميع المواد والحد البديل.",
    ),
    "processing": (
        "Materials of any heading may be used. Demonstrate qualifying production beyond the listed minimal operations.",
        "يمكن استخدام مواد من أي بند. أثبت عملية تصنيع تتجاوز العمليات البسيطة المذكورة.",
    ),
    "textile": (
        "Check the Chapters 53–60 side letter, any subsequent EU relaxation and textile conditions. No automatic percentage tolerance.",
        "راجع الخطاب الإضافي للفصول 53–60 وأي تيسير لاحق في الاتفاق مع الاتحاد الأوروبي وشروط المنسوجات. لا تُطبّق نسبة تسامح تلقائية.",
    ),
}
_SCOPES = {
    5: ("cheese or curd", "الأجبان والخثارة"),
    12: ("spice mixtures", "خلطات التوابل"),
    16: ("listed oilseed flours and meals", "الدقيق ومساحيق البذور الزيتية المحددة"),
    25: ("sunflower oil", "زيت دوار الشمس"),
    26: ("listed maize, linseed and mustard oils", "زيوت الذرة والكتان والخردل المحددة"),
    28: ("listed sugars", "السكريات المحددة"),
    35: ("footwear and heading 6406 assemblies", "الأحذية وتجميعات البند 6406"),
    38: ("unwrought precious metals", "المعادن الثمينة غير المشغولة"),
}


def _summary(code, route):
    rows, kind, shift, pct, together = route
    if kind in _HOLDS:
        reply = list(_HOLDS[kind])
        if kind == "product_scope":
            en, ar = _SCOPES[rows[0]]
            reply[0] = f"Check {en}. " + reply[0]
            reply[1] = f"راجع {ar}. " + reply[1]
        return reply
    if kind == "wholly_obtained_materials":
        inputs = {"02": "01 + 02", "15": "1201"}.get(code[:2], code[:2])
        return [
            f"Trace all specified inputs ({inputs}) as wholly obtained.",
            f"أثبت أن جميع المدخلات المحددة ({inputs}) متحصّل عليها بالكامل.",
        ]
    if kind == "parallel":
        return [
            f"{shift} and non-originating materials ≤{together}% EXW together, or ≤{pct}% EXW independently.",
            f"يلزم {shift} مع حدّ {together}٪ للمواد غير الناشئة من سعر المصنع، أو حدّ {pct}٪ بصورة مستقلة.",
        ]
    if kind == "ceiling_only":
        return [
            f"Non-originating materials ≤{pct}% EXW. Check the separate processing or tariff-shift route manually.",
            f"المواد غير الناشئة بحدّ أقصى {pct}٪ من سعر المصنع. راجع مسار التصنيع أو تغيير التصنيف منفصلاً.",
        ]
    reply = [
        f"{shift} or non-originating materials ≤{pct}% EXW.",
        f"{shift} أو مواد غير ناشئة بحدّ أقصى {pct}٪ من سعر المصنع.",
    ]
    if kind == "chemicals":
        reply = [x + " " + y for x, y in zip(reply, _CHEMICAL)]
    if kind == "refining":
        reply[0] += " Also check the independent crude-oil refining route."
        reply[1] += " افحص أيضاً مسار تكرير الزيوت الخام المستقل."
    return reply


def _rule(code, allow):
    route = _route(code[:4])
    rows, kind, shift, pct, together = route
    candidates, refs = [], {}
    for i in rows:
        key, description, uk3, uk4, a, b, page = _book()["psr"][i - 1]
        col4 = f"Max-NOM {b}%" if isinstance(b, int) else b
        candidates.append(
            {
                "row": i,
                "key": key,
                "page": page,
                "description_uk": description,
                "column3": a,
                "column4": col4,
                "column3_uk": uk3,
                "column4_uk": uk4,
                "omitted_number": i == 40,
            }
        )
        refs.setdefault(page, _source("treaty", page, f"Annex 3A · {key} · p. {page}"))
    summary = _summary(code, route)
    for n, title in [
        (1245, "Arts. 3.4–3.7 · origin and accumulation"),
        (1246, "Arts. 3.7–3.8 · tolerance limits and insufficient processing"),
        (1242, "Art. 3.1 · EXW"),
        (1243, "Art. 3.1 · non-originating material valuation"),
        (1259, "Annex 3A · HS 2022, ex and alternatives"),
        (1260, "Annex 3A · shifts"),
    ]:
        refs[n] = _source("treaty", n, title)
    if 40 in rows:
        refs[1483] = _source(
            "treaty", 1483, "Prevailing language · 8401–8487 missing number in Ministry text"
        )
    if kind == "chemicals":
        refs[1261] = _source("treaty", 1261, "Annex 3A · process alternatives")
        refs[1262] = _source("treaty", 1262, "Annex 3A · separation and same-heading materials")
    if "50" <= code[:2] <= "63":
        refs[1262] = _source("treaty", 1262, "Annex 3A · special textile rules")
        refs["side"] = _source("main", title="Ministry archive · additional letter on Chapters 53–60")
    if not allow:
        shift = pct = together = None
    assumptions = list(_VALUATION)
    if shift:
        assumptions = [x + " " + y for x, y in zip(assumptions, _TOLERANCE)]

    def cap(x):
        return {"pct": x, "materials": "non_originating"} if x else None

    return {
        "key": candidates[0]["key"] if candidates else "Art. 3.4",
        "kind": kind,
        "page": candidates[0]["page"] if candidates else 1245,
        "rule": summary[0],
        "rule_ar": summary[1],
        "summary": summary,
        "ctc": shift,
        "cap": cap(pct),
        "combined_cap": cap(together),
        "tolerance": 15 if shift else None,
        "tolerance_requires_cap": bool(shift),
        "tolerance_basis": "EXW" if shift else None,
        "same_heading_exw_pct": 20 if shift and kind == "chemicals" else None,
        "same_heading_materials": "all" if shift and kind == "chemicals" else None,
        "structured": bool(pct or shift),
        "trace_required": kind.startswith("wholly_obtained"),
        "partial": kind in {"chemicals", "refining", "ceiling_only"},
        "candidates": candidates,
        "assumptions": assumptions,
        "sources": list(refs.values()),
    }


_FORMS = [
    (
        "3.5–3.8",
        (1245, 1246),
        "Confirm any qualifying intermediate or bilateral accumulation. Simple mixing, dilution, packaging or assembly alone cannot establish origin.",
        "تحقّق من تأهل المواد الوسيطة أو التراكم الثنائي. لا يكفي الخلط أو التخفيف أو التغليف أو التجميع البسيط لإثبات المنشأ.",
    ),
    (
        "3.11–3.16",
        (1247, 1248, 1249),
        "Review retail and transport packaging separately. Sets have a separate 20% EXW rule. Outward processing has a 15% EXW ceiling on value added abroad plus further limits.",
        "افحص عبوات التجزئة والشحن بصورة منفصلة. للمجموعات قاعدة مستقلة بنسبة 20٪ من سعر المصنع. تخضع القيمة المضافة في التصنيع الخارجي لحدّ 15٪ وشروط أخرى.",
    ),
    (
        "3.17–3.20",
        (1250, 1251),
        "Document controlled transit and permitted handling. Check free-zone processing and identify any third-party invoice issuer.",
        "وثّق رقابة الجمارك أثناء العبور والمناولة المسموحة، وتحقّق من التصنيع في المنطقة الحرة وبيانات مُصدر أي فاتورة من طرف ثالث.",
    ),
    (
        "3.21–3.24, 3B",
        (1252, 1253, 1270, 1271, 1272),
        "UAE paper certificate under Annex 3B. Proof in English valid for 12 months from issue. Verify separate activation of electronic exchange or recognition and authorisation of the approved exporter declaration.",
        "شهادة إماراتية ورقية وفق الملحق 3B. الإثبات بالإنجليزية صالح 12 شهراً من الإصدار. تحقّق من تفعيل التبادل الإلكتروني أو قبول إقرار المصدّر المعتمد وترخيصه.",
    ),
    (
        "3.25–3.35",
        (1254, 1255, 1256, 1257, 1258),
        "Submit proof with the import declaration. Check exceptions for late issue. Retain origin records for at least 36 months from issue for exporters and from import for importers, longer if local law requires.",
        "قدّم الإثبات مع إقرار الاستيراد وتحقّق من شروط الإصدار اللاحق. احتفظ بسجلات المنشأ 36 شهراً على الأقل من الإصدار للمصدّر ومن الاستيراد للمستورد أو أكثر بحسب القانون المحلي.",
    ),
]


def _formalities():
    result = [
        dict(
            articles=articles,
            sources=[_source("treaty", page, f"CEPA · {articles} · p. {page}") for page in pages],
            summary=[en, ar],
        )
        for articles, pages, en, ar in _FORMS
    ]
    result.append(
        dict(
            articles="264 · IV.18, 7",
            sources=[_source("implementation")],
            summary=[
                "Check Ukrainian import preference 427, paper certificate 7030 or electronic certificate 7031. A document code does not establish activation or acceptance.",
                "راجع رمز تفضيل الاستيراد الأوكراني 427 والشهادة الورقية 7030 أو الإلكترونية 7031. لا يثبت الرمز تفعيل الوسيلة أو قبول المستند.",
            ],
        )
    )
    result.append(
        dict(
            articles="2.13–2.14",
            sources=[
                _source("treaty", 23, "Lower applied rates and acceleration"),
                _source("codex"),
                _source("main", title="Ministry archive · interpretative note on trade in goods"),
            ],
            summary=[
                "Check lower applied rates, special regimes, safeguards, sanctions, ownership and territorial restrictions, other taxes and charges. The WTO scenario assumes ordinary commercial use.",
                "تحقّق من الرسوم المطبّقة الأدنى والأنظمة الخاصة والتدابير الوقائية والعقوبات وقيود الملكية والأقاليم والضرائب الأخرى. تفترض المقارنة استخداماً تجارياً عادياً.",
            ],
        )
    )
    return result


def _outlook(annual, when, flag):
    if when <= FIRST_COLUMN_END or when.year > 2030 or flag == "excluded":
        return None

    def column(n):
        return {"year": n, "column": "EFGHI"[n - 1], "raw": annual[n - 1]}

    y = 1 + when.year - ENTRY.year
    calendar = column(y)
    anniversary = column(y - int((when.month, when.day) < (ENTRY.month, ENTRY.day)))
    return {
        "calendar": calendar,
        "anniversary": anniversary,
        "agree": calendar["raw"] == anniversary["raw"],
        "applied": False,
    }


def _controls(code):
    return [
        name
        for name, scope in REGISTRY["scopes"].items()
        if code.startswith(tuple(scope["include"])) and not code.startswith(tuple(scope["except"]))
    ]


def _classify(code, item, when):
    _, _, _, annual, flag, _, _ = item
    _, kind, _, cap, _ = _route(code[:4])
    if when < ENTRY:
        return "before_entry", ["before_entry"]
    if flag == "excluded":
        return "excluded", ["excluded"]
    if code.startswith("811241"):
        return "source_warning", ["printed_prefix"]
    if flag == "specific":
        return "conditions", ["specific"]
    if when > FIRST_COLUMN_END:
        outlook = _outlook(annual, when, flag)
        return "period_review", ["timing" if outlook and not outlook["agree"] else "period_review"]
    scopes = _controls(code)
    if kind.startswith("wholly_obtained"):
        return "conditions", ["trace", *scopes]
    if not cap:
        return "rule_review", ["rule_review", *scopes]
    if "energy" in scopes or "equipment" in scopes:
        return "rate_only", sorted(scopes, key=lambda k: k not in {"energy", "equipment"})
    if when > LAST:
        return "rate_only", ["late", *scopes]
    return "comparison", scopes


def _sources(terms):
    evidence = [
        terms["statutory"]["source"],
        terms["commitment"]["source"],
        _source("treaty", 23, "CEPA · Arts. 2.13–2.14 · MFN, lower rates, rounding"),
        _source("treaty", 26, "Annex 2A · Ukraine · elimination categories"),
        _source("codex"),
        _source("implementation"),
        _source("entry"),
        _source("cepa"),
        _source("law", 1),
        _source("card1" if terms["code"][:2] < "50" else "card2"),
    ]
    if signed := terms["commitment"]["signed_source"]:
        evidence.insert(2, signed)
    return evidence


def detail(code, when):
    if not isinstance(code, str) or not re.fullmatch("[0-9]{10}", code):
        return None
    item = _book()["items"].get(code)
    if not item:
        return None
    row, description, mode, annual, flag, n, ordinary = item
    status, issues = _classify(code, item, when)
    day = when.isoformat()
    in_scope = FIRST <= when <= LAST
    legal = _law(n, f"{code} · пільгова")
    offer = _source("main", title=f"Ukraine · Annex 2A · Аркуш1 · row {row} · C–I")
    signed = _VISUAL.get(code)
    statutory = {
        "page": n,
        "raw": ordinary,
        "column": "пільгова",
        "metric": "amount" if flag == "specific" else "percent",
        "effective": "2023-01-01",
        "verified_through": LAST.isoformat(),
        "source": legal,
    }
    commitment = {
        "row": row,
        "category": mode,
        "periods": list(annual),
        "flag": flag,
        "source": offer,
        "signed_source": _source("treaty", signed, f"Signed Annex 2A · {code} · p. {signed}")
        if signed
        else None,
        "description_uk": description,
        "active_column": "E" if ENTRY <= when <= FIRST_COLUMN_END and flag != "excluded" else None,
    }
    checked = status in {"comparison", "rate_only", "rule_review"}
    trial = status in {"comparison", "rate_only"}
    psr = _rule(code, trial)
    normal = float(ordinary.replace(",", ".")) if flag != "specific" else None
    pref = float(annual[0]) if checked else None
    pair = None
    if status == "comparison":
        pair = {
            "on": day,
            "normal": normal,
            "preference": pref,
            "edition": ENTRY.isoformat(),
            "through": LAST.isoformat(),
            "main_duty_only": True,
            "normal_source": legal,
            "preference_source": offer,
        }
    terms = {
        "code": code,
        "on": day,
        "label": label(code),
        "headings": _parents(code),
        "status": status,
        "issue": issues[0] if issues else None,
        "controls": issues,
        "category": mode,
        "edition": ENTRY.isoformat(),
        "edition_sha256": PINS["ua-checked.json.gz"],
        "date_in_scope": in_scope,
        "period": "Year 1" if checked else None,
        "cross_checked": checked,
        "individually_checked": code in MANUAL,
        "base_pct": normal if pair else None,
        "general_pct": normal if pair else None,
        "preference_pct": pref,
        "pair": pair,
        "statutory": statutory,
        "commitment": commitment,
        "outlook": _outlook(annual, when, flag),
        "psr": psr,
        "structured": psr["structured"],
        "origin_trial": trial and psr["structured"],
        "trace_required": psr["trace_required"],
        "claim_verified": False,
        "formalities": _formalities(),
    }
    terms["sources"] = _sources(terms)
    return terms


def stage(terms):
    def pct(name):
        v = terms[name]
        return Decimal(str(v)) if v is not None else None

    return terms["status"], pct("base_pct"), pct("preference_pct"), terms["period"]


def check(terms):
    if not terms["cross_checked"]:
        return None
    rule = terms["psr"]
    return {
        "edition": db.version("UA"),
        "code": terms["code"],
        "label": terms["label"],
        "rule_verified": rule["structured"],
        "staging_verified": True,
        "method": "Ukraine · independent replay of Law 2697-IX, CEPA Annex 2A and origin terms",
        "stage_note": f"Annex 2A · Аркуш1 · E{terms['commitment']['row']} · Year 1. "
        f"Law 2697-IX · пільгова · p. {terms['statutory']['page']}. Confirm exceptions and applied rates.",
        "rule_note": f"{rule['key']} · p. {rule['page']} · {rule['summary'][0]}",
    }


def illustration(terms, value):
    if terms["status"] != "comparison" or not terms["pair"]:
        return None
    current = detail(terms["code"], date.fromisoformat(terms["on"]))
    if not current or current["pair"] != terms["pair"]:
        raise ValueError("Reopen the Ukrainian code and date before comparing duty.")
    pair = current["pair"]
    return rates.comparison(value, Decimal(str(pair["normal"])), Decimal(str(pair["preference"])))


_NOTES = {
    "before_entry": (
        "The agreement took effect on 1 July 2026.",
        "دخلت الاتفاقية حيّز النفاذ في 1 يوليو 2026.",
    ),
    "specific": (
        "These are euro amounts per unit. Check quantity, units and conversion. No percentage or projected saving.",
        "هذه مبالغ باليورو لكل وحدة. تحقّق من الكمية والوحدة والتحويل. لم تُحتسب نسبة أو وفورات.",
    ),
    "excluded": (
        "Annex 2A excludes this product. The printed amounts do not establish a concession.",
        "يستثني الملحق 2A هذا المنتج. لا تثبت القيم المطبوعة أي تخفيض.",
    ),
    "printed_prefix": (
        "Page 958 prints 8512 41 above two 8112 41 lines. Confirm classification before any calculation.",
        "تورد الصفحة 958 الرمز 8512 41 فوق بندين من 8112 41. تحقّق من التصنيف قبل الحساب.",
    ),
    "late": (
        "Year 1 concession only. Refresh the ordinary rate and any waiver after 29 December 2026.",
        "يتوفر تخفيض السنة الأولى فقط. حدّث الرسم العادي وأي إعفاء بعد 29 ديسمبر 2026.",
    ),
    "period_review": (
        "Recheck the dated import schedule, current ordinary tariff, exemptions and continued entry into force.",
        "راجع جدول الاستيراد المؤرخ والرسم العادي الساري والإعفاءات واستمرار نفاذ الاتفاقية.",
    ),
    "energy": (
        "Section XXI 9-36 may separately exempt this energy equipment during martial law, no later than 1 January 2029. Confirm specification, use and exclusions before pricing.",
        "قد تعفى معدات الطاقة بموجب القسم XXI، الفقرة 9-36 أثناء الأحكام العرفية وحتى 1 يناير 2029 كحد أقصى. تحقّق من المواصفات والاستخدام والاستثناءات قبل التسعير.",
    ),
    "equipment": (
        "Section XXI 9-24 may exempt specific equipment during martial law, no later than 1 January 2027. Verify scope and exclusions.",
        "قد تعفى معدات محددة بموجب القسم XXI، الفقرة 9-24 أثناء الأحكام العرفية وحتى 1 يناير 2027 كحد أقصى. تحقّق من النطاق والاستثناءات.",
    ),
    "science": (
        "Check separate relief for qualifying public research institutions under Art. 282(1)(21).",
        "تحقّق من إعفاء المؤسسات البحثية الحكومية المؤهلة وفق المادة 282(1)(21).",
    ),
    "public": (
        "For listed defence purchases, check limits and separate treatment under Art. 282(1)(20).",
        "للمشتريات الدفاعية المحددة، راجع القيود والمعاملة الخاصة وفق المادة 282(1)(20).",
    ),
    "components": (
        "Check end use and separate component relief under Section XXI 9-27.",
        "تحقّق من الاستخدام النهائي وإعفاء المكونات المنفصل وفق القسم XXI، الفقرة 9-27.",
    ),
}
_NORMAL = (
    "Ordinary commercial import only. Verify applied duty, waivers, safeguards, other charges and UAE origin proof.",
    "استيراد تجاري عادي فقط. تحقّق من الرسم المطبق والإعفاءات والتدابير الوقائية والرسوم الأخرى وإثبات المنشأ الإماراتي.",
)


def guidance(terms):
    issue = terms["issue"]
    if issue in {"trace", "rule_review"}:
        return list(terms["psr"]["summary"])
    outlook = terms["outlook"]
    if issue == "specific" and outlook:
        a, b = outlook["calendar"], outlook["anniversary"]
        return [
            _NOTES[issue][0]
            + f" January reset would use year {a['year']} ({a['raw']}). July would use year {b['year']} ({b['raw']}). Verify the effective date.",
            _NOTES[issue][1]
            + f" عند الانتقال في يناير تستخدم السنة {a['year']} ({a['raw']}) وفي يوليو السنة {b['year']} ({b['raw']}). تحقّق من تاريخ التطبيق.",
        ]
    if issue in {"timing", "period_review"} and outlook:
        a, b = outlook["calendar"], outlook["anniversary"]
        if not outlook["agree"]:
            return [
                f"A January reset would give Year {a['year']} ({a['raw']}%). A July anniversary would give Year {b['year']} ({b['raw']}%). Confirm the reset and current applied rates with Ukrainian Customs.",
                f"بدء السنة في يناير يعطي السنة {a['year']} ({a['raw']}٪)، وفي يوليو السنة {b['year']} ({b['raw']}٪). تحقّق من تاريخ الانتقال والرسوم السارية لدى الجمارك الأوكرانية.",
            ]
        return [
            f"Both readings give {a['raw']}% in the original schedule. No current application is confirmed. "
            + _NOTES["period_review"][0],
            f"تعطي القراءتان {a['raw']}٪ في الجدول الأصلي. لم يتأكد التطبيق الحالي. "
            + _NOTES["period_review"][1],
        ]
    if terms["status"] == "comparison":
        return [" ".join([_NORMAL[i], *[_NOTES[k][i] for k in terms["controls"]]]) for i in (0, 1)]
    return list(_NOTES[issue])


@lru_cache(maxsize=1)
def _coverage():
    book = _book()
    states, controls, rules, commitments = Counter(), Counter(), Counter(), Counter()
    positive = trials = 0
    for k, item in book["items"].items():
        status, issues = _classify(k, item, LAST)
        kind = _route(k[:4])[1]
        states.update([status])
        controls.update(issues)
        rules.update([kind])
        commitments.update([item[2]])
        trials += status in {"comparison", "rate_only"}
        if status == "comparison":
            positive += Decimal(item[3][0]) < Decimal(item[6].replace(",", "."))
    return {
        "distinct_codes": len(book["items"]),
        "psr_entries": len(book["psr"]),
        "origin_by_line": dict(rules),
        "headings": len(book["headings"]),
        "manual": len(MANUAL),
        "signed_schedule_checks": len(_VISUAL),
        "origin_trials": trials,
        "treaty_lines": len(book["items"]),
        "matched_treaty_codes": len(book["items"]),
        "commitments": dict(commitments),
        "annual_cells": 5 * len(book["items"]),
        "edition_sha256": PINS["ua-checked.json.gz"],
        "editions": [
            {
                "start": ENTRY.isoformat(),
                "through": LAST.isoformat(),
                "statuses": dict(states),
                "controls": dict(controls),
                "pairs": states["comparison"],
                "positive": positive,
            }
        ],
    }


def coverage():
    return deepcopy(_coverage())
