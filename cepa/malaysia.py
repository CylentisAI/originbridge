"""Malaysia's published import and origin terms for UAE goods, read-only.

A general-duty amount needs a date-specific statutory row and a compatible
CEPA item. The Second Schedule supplies no treaty baseline. Quotas, mixed
rates, contradictory scopes and uncertain origin routes are never priced.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from copy import deepcopy
from datetime import date
from decimal import Decimal
from functools import lru_cache
import re

from cepa import national_data as db, national_rates as rates


FIRST = date(2025, 10, 1)
LAST = date(2026, 12, 29)  # evidence cutoff, not expiry
PINS = {
    "my-sources.json": "c82a4881f6136906215e56949a247ce24e51cd8042927975076773a4be653ba6",
    "my-checked.json.gz": "2195aea904d77d2d83330c0cea2d6596d69db64300757f8e5db6f8a0da3e0dd4",
}
REGISTRY = db.checked("my-sources.json", PINS["my-sources.json"])
EDITIONS = REGISTRY["editions"]
MANUAL = {code: x for (code, _), x in db.CHECKS["MY"].items()}
PERIODS = db.SOURCES["MY"]["periods"]


def pins():
    current = {k: v for k, v in db.MANIFEST["checks"].items() if k.startswith("my-")}
    if current != PINS:
        raise RuntimeError("Malaysia evidence edition is not the pinned release")
    return dict(current)


def references():
    """The source index already lists the principal CEPA Order."""
    return deepcopy([v for k, v in REGISTRY["sources"].items() if k != "cepa"])


def _source(key, page, title=None):
    entry = REGISTRY["sources"][key]
    if not 1 <= page <= entry["pages"][1]:
        raise ValueError("Malaysia source page is out of range")
    return {"title": title or entry["title"], "page": page,
            "url": entry["url"] + "#page=" + str(page), "sha256": entry["sha256"]}


@lru_cache(maxsize=1)
def _book():
    release = pins()
    data = db.checked("my-checked.json.gz", release["my-checked.json.gz"])
    if (data["schema"] != 1 or REGISTRY["schema"] != 1 or data["direction"] != "AE-MY"
            or REGISTRY["direction"] != "AE-MY" or data["source_sha256"] != release["my-sources.json"]
            or data["index_sha256"] != db.MANIFEST["markets"]["MY"]["sha256"]
            or db.REVIEWS["MY"]["entry"] != FIRST.isoformat() or REGISTRY["entry"] != FIRST.isoformat()
            or EDITIONS[0][0] != FIRST.isoformat() or EDITIONS[-1][1] != LAST.isoformat()
            or any(REGISTRY["sources"]["cepa"][field] != db.SOURCES["MY"]["sources"][0][field]
                   for field in ("url", "sha256"))
            or len(data["items"]) != 11442 or len(data["psr"]) != 1840 or len(REGISTRY["quotas"]) != 27):
        raise RuntimeError("Inconsistent Malaysian publication controls")
    indexed = set()
    for code, page, base, mode, annual, flag in db._rows("MY"):
        item = data["items"].get(code)
        if not item or code in indexed or item[0] != page or len(item[5]) != 8 or mode or base:
            raise RuntimeError("Inconsistent Malaysian Second Schedule item")
        printed = [v.removesuffix("%") for v in item[5]]
        held = any(v == "NO" or "RM" in v for v in printed)
        if flag != ("terms" if held else "") or (not held and printed != annual) or (held and annual):
            raise RuntimeError("Inconsistent Malaysian annual cells")
        indexed.add(code)
    if (len(indexed) != 11432 or not MANUAL.keys() <= indexed
            or indexed != {k for k, v in data["items"].items() if v[0]}):
        raise RuntimeError("Inconsistent Malaysian code coverage")
    return data


def _position(when):
    day = when.isoformat()
    return next((i for i, (start, end, _) in enumerate(EDITIONS) if start <= day <= end), None)


def matches(prefix, on, limit=8):
    """Current edition candidates, including ordinary-only codes. Never select a suffix."""
    if _position(on) is None or not isinstance(prefix, str) or not re.fullmatch("[0-9]{0,10}", prefix):
        return [], 0
    keys = [k for k in _book()["items"] if k.startswith(prefix)]
    return keys[:max(0, limit)], len(keys)


def label(code):
    if not isinstance(code, str):
        return None
    if code in MANUAL:
        return MANUAL[code]["label"]
    item = _book()["items"].get(code)
    if item is None:
        return None
    leaf = item[1]
    if leaf.lower().strip(":") in {"other", "parts", "parts thereof"}:
        for idx in reversed(item[4]):
            parent = _book()["headings"][idx][2].rstrip(":")
            if parent.lower() not in ("other", "parts"):
                return parent + " · " + leaf
    return leaf


def _headings(item):
    file = "cepa" if item[0] else "new"
    return [{"key": key, "label": text, "source": _source(file, page),
             "continuation": _source(file, end) if end else None}
            for page, key, text, end in (_book()["headings"][idx] for idx in item[4])]


# Only independently complete, unqualified alternatives can feed the
# arithmetic tool. In particular, an exception to CTSH is never plain CTSH.
# The full printed branch remains available alongside each bilingual guide.
_QVC = ("QVC ≥35% of EXW", "محتوى مؤهل لا يقل عن 35٪ من سعر المصنع")
_WO = ("Wholly obtained under Article 3", "متحصل عليها بالكامل وفق المادة 3")
_SHIFT = {
    "CC": ("CC (2 digits)", "تغيّر الفصل CC (رقمان)"),
    "CTH": ("CTH (4 digits)", "تغيّر البند CTH (4 أرقام)"),
    "CTSH": ("CTSH (6 digits)", "تغيّر البند الفرعي CTSH (6 أرقام)"),
}
_PROCESSES = {
    "smoked": ("smoking in a Party", "التدخين في أحد الطرفين"),
    "cooked": ("cooking in the Parties", "الطهي في أراضي الطرفين"),
    "refining": ("refining", "التكرير"),
    "chemical reaction": ("specified change with a chemical reaction", "التحول المحدد مع تفاعل كيميائي"),
    "distillation": ("specified change by reaction or distillation", "التحول المحدد بالتفاعل أو التقطير"),
    "wet state": ("processing from wet to dry", "المعالجة من الحالة الرطبة إلى الجافة"),
    "fabric": ("specified dyeing or printing and finishing of fabric", "صبغ القماش أو طباعته وتجهيزه بالشروط المحددة"),
    "recording": ("specified recording on blank media", "التسجيل المحدد على وسائط فارغة"),
}
_REVIEW = {
    "ambiguous_key": ("Confirm the repeated, shortened or displaced HS reference in Annex A.",
                      "تحقق من الرمز المكرر أو المختصر أو الوارد في موضع مختلف في الملحق أ."),
    "ceramic_scope": ("Confirm how the glazed tile entry at 6908 maps to HS 2022 before using 6907.",
                      "تحقق من مطابقة البلاط المزجج في البند 6908 مع تصنيف 2022 قبل استخدام البند 6907."),
    "precious_scope": ("Check the exact form, excluded inputs and operations for precious goods.",
                       "تحقق من شكل السلعة الثمينة بدقة والمدخلات المستثناة والعمليات المطلوبة."),
    "rubber": ("Check the 40% regional rubber weight condition and which alternatives it governs.",
               "تحقق من شرط نسبة المطاط الإقليمي البالغة 40٪ بالوزن ومن البدائل الخاضعة له."),
    "excluded_inputs": ("Check the excluded non-originating input headings before testing the change.",
                        "تحقق من البنود المستثناة للمواد غير المنشئة قبل اختبار تغير التصنيف."),
    "no_annex_link": ("No corresponding CEPA row.", "لم يُعثر على صف مطابق في جدول الاتفاقية."),
}


@lru_cache(maxsize=1)
def _selectors():
    keys = defaultdict(list)
    for row in _book()["psr"]:
        key = row[0]
        if key == "0306":  # description-only heading above specific six-digit rules
            continue
        if key == "2901.1":
            keys["290110"].append(row)
        elif "," in key:
            for heading in re.findall("[0-9]{4}", key):
                keys[heading].append(row)
        else:
            keys[key.replace(".", "")].append(row)
    return keys


def _decode(printed):
    """Return kind, trial shift, trial QVC, omitted branches, summary, review issue."""
    text = printed.replace("QVC (35)", "QVC(35)")
    if text.startswith("Manufacture"):
        return "process", None, None, False, _REVIEW["precious_scope"], "precious_scope"
    if "rubber content" in text:
        return "conditional", None, None, False, _REVIEW["rubber"], "rubber"
    if text.lower().startswith("all ") and text.endswith("wholly obtained"):
        material = re.search(r"(?:Chapter )?[0-9.]+", text).group()
        words = (f"All {material} inputs must be wholly obtained",
                 f"يجب الحصول بالكامل على جميع مدخلات {material.replace('Chapter', 'الفصل')}")
        return "wholly_obtained_materials", None, None, False, words, None
    has_qvc = text.startswith("QVC(35) or ")
    rest = text.removeprefix("QVC(35) or ")
    qvc = 35 if has_qvc else None
    branches = [_QVC] if has_qvc else []
    shift, partial = None, False
    head, _, tail = rest.partition(" or ")
    kind = "alternative" if has_qvc else "shift"
    if ", except from" in rest:
        if not has_qvc:
            return "exception", None, None, False, _REVIEW["excluded_inputs"], "excluded_inputs"
        partial, kind = True, "exception"
        movement, exception = rest.split(", except from ")
        other = (exception.replace("subheadings", "البنود الفرعية").replace("subheading", "البند الفرعي")
                 .replace("heading", "البند").replace(" through ", " إلى ").replace(" or ", " أو "))
        branches.append((f"{_SHIFT[movement][0]} except from {exception}",
                         f"{_SHIFT[movement][1]} باستثناء التحول من {other}"))
    else:
        if head == "WO":
            kind = "wholly_obtained" if not has_qvc else "alternative"
            branches.append(_WO)
        elif head in {"CC", "CTH", "CTSH"}:
            shift = head
            branches.append(_SHIFT[shift])
        else:
            raise RuntimeError("Unclassified Malaysian origin rule")
        if tail:
            # The process is another route. Its evidence is never inferred
            # from a value or an unchanged tariff code.
            kind, partial = "processing_alternative", True
            process = "distillation" if "distillation" in tail else next(k for k in _PROCESSES if k in tail)
            branches.append(_PROCESSES[process])
    summary = (" or ".join(v[0] for v in branches), " أو ".join(v[1] for v in branches))
    return kind, shift, qvc, partial, summary, None


@lru_cache(maxsize=6100)
def _resolve(six):
    keys = _selectors()
    if six.startswith("6907"):
        return keys["6908"], "unresolved", None, None, False, _REVIEW["ceramic_scope"], "ceramic_scope"
    rows = keys.get(six, keys.get(six[:4]))
    if six == "030822":
        rows = keys["030812"]
    if not rows:
        words = (_SHIFT["CTH"][0] + " or " + _QVC[0], _SHIFT["CTH"][1] + " أو " + _QVC[1])
        return [], "general", "CTH", 35, False, words, None
    if len(rows) > 1 or rows[0][0] == "2901.1":
        return rows, "unresolved", None, None, False, _REVIEW["ambiguous_key"], "ambiguous_key"
    return rows, *_decode(rows[0][-1])


def _origin(code, linked):
    rows, kind, shift, qvc, partial, words, issue = _resolve(code[:6])
    if not linked:
        rows, kind, shift, qvc, partial, words, issue = (
            [], "unresolved", None, None, False, _REVIEW["no_annex_link"], "no_annex_link")
    key = rows[0][0] if rows else ("Annex A · 11" if linked else None)
    pages = sorted({p for r in rows for p in r[1]})
    refs = sorted({p for r in rows for p in r[2]})
    sources = [_source("cepa", n, "First Schedule · Annex A · HS 2022") for n in pages or [23]]
    sources.extend(_source("treaty", n, "Annex 7A · HS 2022") for n in refs or [60])
    for n, title in ((8, "Article 4 · EXW and QVC"), (9, "Articles 4–7 · VNM and tolerance"),
                     (22, "Annex A · Headnotes 1–9"), (23, "Annex A · Headnotes 9–12")):
        if n not in pages and (n != 23 or rows):
            sources.append(_source("cepa", n, title))
    if kind.startswith("wholly") or any("WO" in r[-1] for r in rows):
        sources.append(_source("cepa", 7, "Article 3 · wholly obtained"))
    return {
        "key": key, "kind": kind, "page": pages[0] if pages else 23, "issue": issue,
        "summary": list(words), "rule": words[0], "rule_ar": words[1], "structured": issue is None,
        "partial": partial, "ctc": shift, "exw": qvc, "qvc_basis": "EXW" if qvc else None,
        "tolerance": 20 if shift else None, "tolerance_basis": "EXW" if shift else None,
        "alternatives": (kind in {"alternative", "exception", "processing_alternative", "general"})
                        if issue is None else None,
        "qvc_and_ctc": None if issue else False,
        "assumptions": [
            "Test each product processed in the Parties. Check sets and outward processing separately. "
            "Shifts apply to non-originating inputs. Retail packing classified with the product counts for QVC "
            "and is excluded from the shift. Disregard shipment packing.",
            "اختبر كل منتج على حدة مع التصنيع داخل أراضي الطرفين. راجع المجموعات والتصنيع الخارجي بشكل منفصل. "
            "يُختبر التحول للمواد غير المنشئة. تُحتسب عبوات البيع المصنفة مع السلعة للمحتوى المؤهل وتُستثنى من اختبار التحول. تُستبعد عبوات الشحن.",
        ],
        "published": [{"reference": r[0], "pages": list(r[1]), "treaty_pages": list(r[2]),
                       "scope": r[3], "text": r[4]} for r in rows],
        "valuation": {
            "article": "4(2)", "basis": "EXW",
            "summary": [
                "Include all inputs in the last producer’s ex-works price. Deduct refundable export-related "
                "internal taxes. Value non-originating inputs at import including freight and insurance to port. "
                "If unascertainable use the first known purchase price in the exporting Party. For local purchases "
                "exclude supplier-to-producer delivery, insurance and packing.",
                "يشمل سعر المصنع لدى آخر منتج جميع المدخلات وتُخصم الضرائب الداخلية القابلة للرد عند التصدير. "
                "تُقيّم المواد غير المنشئة عند الاستيراد شاملة النقل والتأمين إلى الميناء، وعند تعذر ذلك يُعتد "
                "بأول سعر شراء يمكن تحديده في بلد التصدير. في الشراء المحلي تُستبعد تكاليف النقل والتأمين "
                "والتعبئة من مستودع المورد إلى المنتج.",
            ],
            "formula": "100 × (EXW − VNM) / EXW" if qvc else None,
            "sources": [_source("cepa", p) for p in (8, 9, 11, 12, 13)],
        },
        "tolerance_note": {
            "article": "7", "sources": [_source("cepa", 9), _source("cepa", 13)], "summary": [
                "The non-originating inputs failing the shift may total at most 20% of EXW. Keep them in VNM for QVC.",
                "لا تتجاوز قيمة المدخلات غير المنشئة التي لم تحقق التحول 20٪ من سعر المصنع، وتبقى ضمن قيمتها عند حساب المحتوى المؤهل.",
            ],
        } if shift else None,
        "sources": sources, "eligibility_determined": False,
    }


def _formalities():
    # These are separate tests even if the arithmetic is favourable.
    clauses = [
        ("5–9", (9, 10),
         "Verify intermediate goods, bilateral accumulation and actual UAE processing. Bottling, relabelling or simple mixing alone is insufficient.",
         "تحقق من السلع الوسيطة والتراكم الثنائي والتصنيع الفعلي في الإمارات. لا تكفي التعبئة أو إعادة وضع الملصقات أو الخلط البسيط وحدها."),
        ("10–14", (11, 12),
         "Check accessories, retail containers and transport packaging separately. Apply the rule to each identical item. Document segregation or a permitted inventory method for fungibles.",
         "راجع اللوازم وعبوات التجزئة والشحن كلّاً على حدة. طبّق القاعدة على كل قطعة متماثلة ووثّق فصل المواد المثلية أو طريقة الجرد المسموح بها."),
        ("15–16", (12, 13),
         "GRI 3 sets and outward processing have separate 15% EXW limits and conditions. Article 16(5) excludes the outward-processing exception if relying on tolerance alone.",
         "للمجموعات وفق القاعدة 3 والتصنيع الخارجي حدّان منفصلان بنسبة 15٪ من سعر المصنع وشروط مستقلة. تمنع المادة 16(5) استثناء التصنيع الخارجي عند الاعتماد على التسامح وحده."),
        ("17–19", (13, 14),
         "For third-country transit keep proof of supervision and permitted handling. Check free-zone production and identify any third-party invoicing.",
         "عند العبور بدولة ثالثة احتفظ بإثبات الرقابة والمناولة المسموح بها. تحقق من إنتاج المناطق الحرة وبيّن الفوترة من طرف ثالث."),
        ("20–25", (14, 15, 16, 17),
         "Check an English proof, normally valid one year from issue. Obtain the certificate by shipment. Exceptional retrospective certificates are limited to one year from shipment. Confirm acceptance of electronic exchange or an approved exporter declaration.",
         "تحقق من إثبات باللغة الإنجليزية صالح عادةً سنة من إصداره. استخرج الشهادة بحلول الشحن. يقتصر سريان الشهادة الاستثنائية بأثر رجعي على سنة من الشحن. تأكد من قبول التبادل الإلكتروني أو إقرار المصدّر المعتمد."),
        ("33", (20,),
         "Retain records for at least three years from proof issuance on the export side and from importation on the import side. Observe any longer domestic period.",
         "احتفظ بالسجلات لثلاث سنوات على الأقل من إصدار الإثبات للمصدّر ومن تاريخ الاستيراد للمستورد، مع مراعاة أي مدة وطنية أطول."),
    ]
    return [{"articles": articles, "summary": [en, ar], "sources": [_source("cepa", p) for p in pages]}
            for articles, pages, en, ar in clauses]


def _percent(raw):
    if not raw or not re.fullmatch(r"\d+(?:\.\d+)?%?", raw):
        return None
    return float(raw.removesuffix("%"))


def _active(code, item, pos):
    """Read the statutory import column only, after its express amendments."""
    old = pos == 0
    tag = "old" if old else "new"
    page, extra, raw = item[6 if old else 7]
    original = ("replace" if old and code == "3824999900" else tag, page)
    change = REGISTRY["replacements"].get(code) if old else None
    if pos == 4 and code == "7115901000":
        change = ["silver", 3, "10%", "0%"]
    return tag, original, extra, raw, change


def _rates(code, item, pos):
    if pos is None:
        return None, None
    _, _, _, orig, change = _active(code, item, pos)
    general = _percent(change[3] if change else orig)
    return general, item[5][0 if pos <= 2 else 1] if item[0] else None


def _outcome(code, item, pos, published, ordinary):
    flags = []
    if pos == 1:
        flags.append("transition")
    if not item[0]:
        flags.append("no_annex_link")
    scope = _book()["scope"].get(code, {}).get("old" if pos == 0 else "new", {})
    if scope.get("hold"):
        flags.append("unit_conflict" if "unit" in scope else "scope_conflict")
    if published == "N.O.":
        flags.append("exclusion")
    if code in REGISTRY["quotas"]:
        flags.append("quota_allocation")
    if published == "NO":
        flags.append("unclear_no")
    elif (published and published != "N.O." and _percent(published) is None) or (
            ordinary is None and code not in REGISTRY["quotas"]):
        flags.append("non_percentage")
    if item[0] and (issue := _resolve(code[:6])[-1]):
        flags.append(issue)
    if not flags:
        return "comparison", flags
    if flags[0] in {"transition", "no_annex_link", "scope_conflict", "unit_conflict"}:
        return "source_warning", flags
    if flags[0] == "exclusion":
        return "excluded", flags
    if flags[0] in {"unclear_no", "non_percentage", "quota_allocation"}:
        return "conditions", flags
    return "rule_review", flags


def _statute(code, item, pos):
    start, end, _ = EDITIONS[pos]
    tag, original, extra, raw, change = _active(code, item, pos)
    basis = _source(*original)
    normal = change[3] if change else raw
    src = _source(*change[:2]) if change else basis
    difference = _book()["scope"].get(code, {}).get(tag, {})
    notes = []
    if pos == 0 and code in ("2404192000", "3824999900"):
        notes.append(_source("replace", 4))
    if code == "7207209900":
        notes.extend([_source("old", item[6][0]), _source("new", item[7][0])])
    if code == "7115901000" and pos == 4:
        notes.append(_source("treaty", 6, "Article 2.4(3) · lower applied MFN"))
    return {
        "file": REGISTRY["sources"][tag]["file"], "start": start, "through": end,
        "general": {"raw": normal, "pct": _percent(normal), "source": src},
        "original": {"raw": raw, "source": basis, "continuation": _source(tag, extra) if extra else None},
        "amendment": {"source": src, "before": change[2], "after": change[3]} if change else None,
        "classification": _source(tag, 7 if pos == 0 else 4),
        "label": difference.get("description", item[1]), "unit": difference.get("unit", item[3]),
        "scope_hold": bool(difference.get("hold")),
        "headings": [{"key": key, "label": text, "source": _source(tag, p)}
                     for p, key, text, _ in difference.get("headings", [])],
        "notes": notes,
    }


def _quota(code, pos):
    if pos is None or code not in REGISTRY["quotas"]:
        return None
    old, new, unit, low, high, agency = REGISTRY["quotas"][code]
    return {"unit": unit, "within_pct": _percent(low), "outside_pct": _percent(high),
            "agency": agency, "allocated": None, "available": None, "quantity": None,
            "source": _source("old", old) if pos == 0 else _source("new", new)}


def _commitment(item, when):
    if not item[0]:
        return None
    idx = min(when.year - FIRST.year, 7) if when >= FIRST else None
    term = item[5][idx] if idx is not None else None
    return {"period": PERIODS[idx] if idx is not None else None, "periods": list(PERIODS),
            "label": item[1], "unit": item[3], "years": list(item[5]),
            "printed_term": term, "scheduled_pct": _percent(term),
            "source": _source("cepa", item[0], "P.U. (A) 238/2025 · Second Schedule · column 5"),
            "continuation": _source("cepa", item[2]) if item[2] else None}


def _sources(terms):
    rows = []
    if item := terms["commitment"]:
        rows.extend([item["source"], item["continuation"]])
    if statute := terms["statutory"]:
        rows.extend([statute["general"]["source"], statute["original"]["source"],
                     statute["original"]["continuation"], statute["classification"], *statute["notes"]])
    if quota := terms["quota"]:
        rows.append(quota["source"])
    if "exclusion" in terms["controls"] or "unclear_no" in terms["controls"]:
        rows.append(_source("cepa", 1400))
    if "transition" in terms["controls"]:
        rows.extend([_source("new", 5), _source("read", 32), _source("read", 33)])
    rows.extend([*terms["psr"]["sources"], _source("cepa", 4), _source("cepa", 5),
                 _source("commence", 3), _source("entry", 1), _source("links", 4), _source("links", 5),
                 _source("treaty", 6)])
    rows.extend(s for group in terms["formalities"] for s in group["sources"])
    distinct = {}
    for s in rows:
        if s:
            distinct.setdefault(s["url"], s)
    return list(distinct.values())


def detail(code, when):
    """Return only public evidence. All effective controls belong to the requested date."""
    if not isinstance(code, str) or not re.fullmatch("[0-9]{10}", code):
        return None
    item = _book()["items"].get(code)
    if not item:
        return None
    pos = _position(when)
    commitment = _commitment(item, when)
    ordinary, published = _rates(code, item, pos)
    if pos is None:
        status = "before_entry" if when < FIRST else "period_review"
        flags, statutory = [status], None
    else:
        status, flags = _outcome(code, item, pos, published, ordinary)
        statutory = _statute(code, item, pos)
    psr = _origin(code, bool(commitment))
    pref = _percent(published) if status in ("comparison", "rule_review") else None
    pair = None
    if status == "comparison":
        lower = ordinary < pref
        if lower and (code, pos) != ("7115901000", 4):
            raise RuntimeError("Unreviewed ordinary rate below the CEPA column")
        # CEPA Article 2.4(3). Keep the printed column intact even if
        # the reduced general rate supersedes it for this comparison.
        if lower:
            pref = ordinary
        pair = {"normal": ordinary, "preference": pref, "on": when.isoformat(),
                "edition": statutory["start"], "through": statutory["through"],
                "normal_source": statutory["general"]["source"],
                "preference_source": statutory["general"]["source"] if lower else commitment["source"],
                "lower_applied_mfn": lower, "scheduled_pct": commitment["scheduled_pct"]}
    result = {
        "code": code, "on": when.isoformat(), "label": label(code), "headings": _headings(item),
        "status": status, "issue": flags[0] if flags else None, "controls": flags,
        "category": "annual" if commitment else "ordinary_only",
        "period": commitment["period"] if commitment else None, "edition": EDITIONS[pos][0] if pos is not None else None,
        "edition_sha256": PINS["my-checked.json.gz"], "date_in_scope": pos is not None and pos != 1,
        "cross_checked": status in {"comparison", "rule_review", "excluded"},
        "individually_checked": code in MANUAL, "general_pct": ordinary if pair else None,
        "base_pct": None, "preference_pct": pref, "pair": pair, "quota": _quota(code, pos),
        "commitment": commitment, "statutory": statutory, "psr": psr, "structured": psr["structured"],
        "claim_verified": False, "formalities": _formalities() if commitment else [],
    }
    result["sources"] = _sources(result)
    return result


def stage(terms):
    pref = terms["preference_pct"]
    return (terms["status"], None, Decimal(str(pref)) if pref is not None else None,
            terms["period"] if pref is not None else None)


def illustration(terms, value):
    """Rebuild the public pair. No client-provided percentage can enter the comparison."""
    if terms["status"] != "comparison" or not terms["pair"]:
        return None
    official = detail(terms["code"], date.fromisoformat(terms["on"]))
    if not official or terms["pair"] != official["pair"]:
        raise ValueError("Reopen the Malaysian code and date before comparing duty.")
    pair = official["pair"]
    return rates.comparison(value, Decimal(str(pair["normal"])), Decimal(str(pair["preference"])))


def check(terms):
    """Cross-read evidence without counting it as an individual manual check."""
    if not terms["cross_checked"]:
        return None
    item, rule, statute = terms["commitment"], terms["psr"], terms["statutory"]
    return {
        "label": terms["label"], "rule_verified": rule["structured"], "staging_verified": True,
        "method": "Malaysian import orders and First Schedule matched to Annex 7A",
        "edition": db.version("MY"), "code": terms["code"],
        "stage_note": f"P.U. (A) 238/2025 p. {item['source']['page']} · {terms['period']} · "
                      f"ordinary duty from {terms['edition']} p. {statute['general']['source']['page']}.",
        "rule_note": f"HS 2022 · {rule['key']} · {rule['rule']} · First Schedule p. {rule['page']}.",
    }


_MESSAGES = {
    "before_entry": ("Order 321 changed commencement to 1 October 2025.",
                     "غيّر الأمر 321 بدء النفاذ إلى 1 أكتوبر 2025."),
    "period_review": ("The later CEPA columns are published. Recheck the general tariff and amendments after 29 December 2026.",
                      "أعمدة الاتفاقية اللاحقة منشورة. راجع التعرفة العامة والتعديلات بعد 29 ديسمبر 2026."),
    "transition": ("The 2022 tariff was revoked on 1 November 2025. Order 430 updated the references on 16 December. Confirm their effect during this interval.",
                   "أُلغيت تعرفة 2022 في 1 نوفمبر 2025 وحدّث الأمر 430 الإحالات في 16 ديسمبر. تحقق من أثر الإحالات في هذه الفترة."),
    "no_annex_link": ("An ordinary line exists. Confirm the Malaysia–UAE concession code independently.",
                      "يتوفر بند في التعرفة العامة. تحقق بشكل مستقل من رمز الامتياز بين ماليزيا والإمارات."),
    "scope_conflict": ("The product descriptions conflict. Confirm the exact dimensions, composition and subheading with Malaysian Customs.",
                       "تتعارض أوصاف المنتج. تحقق من الأبعاد والتركيب والبند الفرعي مع الجمارك الماليزية."),
    "unit_conflict": ("The quantity units disagree. Confirm the declaration unit and product scope.",
                      "تختلف وحدات الكمية. تحقق من وحدة البيان ونطاق المنتج."),
    "unclear_no": ("The column prints NO without the punctuation of N.O. Ask Customs to confirm the treatment.",
                   "طُبعت NO دون علامات الترقيم في N.O. اطلب من الجمارك تأكيد المعاملة."),
    "exclusion": ("N.O. means no offer. Check the full ordinary duty under paragraph 3(4).",
                  "تعني N.O. عدم تقديم امتياز. تحقق من الرسم العام كاملاً وفق الفقرة 3(4)."),
    "quota_allocation": ("N.O. means no offer. Check Appendix B with the agency for allocation and the applicable in- or out-of-quota rate.",
                         "تعني N.O. عدم تقديم امتياز. راجع الملحق ب مع الجهة المختصة لتأكيد التخصيص والرسم داخل الحصة أو خارجها."),
    "non_percentage": ("Check the ringgit amounts, quantity unit and any sum or higher-of condition in the complete printed cells.",
                       "راجع مبالغ الرينغيت ووحدة الكمية وشروط الجمع أو تطبيق الأعلى في الخانات المنشورة كاملة."),
    "lower": ("Order 350 reduced ordinary duty to zero from 1 November 2026. Under Article 2.4(3) the lower rate leaves no additional duty saving.",
              "خفّض الأمر 350 الرسم العام إلى صفر من 1 نوفمبر 2026. لا يترتب وفر جمركي إضافي عند تطبيق الرسم الأقل وفق المادة 2.4(3)."),
    **{k: v for k, v in _REVIEW.items() if k != "no_annex_link"},
}


def guidance(terms):
    """Bilingual decision guidance. Never imply proof, quota allocation or a binding rate."""
    issue = terms["issue"]
    if issue == "exclusion" and terms["quota"]:
        return list(_MESSAGES["quota_allocation"])
    if issue:
        return list(_MESSAGES[issue])
    if terms["pair"]["lower_applied_mfn"]:
        return list(_MESSAGES["lower"])
    if terms["psr"]["partial"]:
        return ["Check the additional process or input conditions in Annex A. Only unconditional alternatives enter the arithmetic.",
                "راجع شروط العمليات أو المدخلات الإضافية في الملحق أ. تقتصر الحسابات على البدائل غير المشروطة."]
    return ["Basic duty only. Confirm classification, sufficient processing, proof of origin, transit, exemptions, remedies and other charges.",
            "الرسم الأساسي فقط. تحقق من التصنيف وكفاية التصنيع وإثبات المنشأ والعبور والإعفاءات والتدابير التجارية والرسوم الأخرى."]


@lru_cache(maxsize=1)
def _counts():
    book = _book()
    entries = []
    for pos, (start, end, kind) in enumerate(EDITIONS):
        statuses, issues, positive, lower = Counter(), Counter(), 0, 0
        for code, item in book["items"].items():
            general, chosen = _rates(code, item, pos)
            status, flags = _outcome(code, item, pos, chosen, general)
            statuses[status] += 1
            issues.update(flags)
            if status == "comparison":
                positive += general > _percent(chosen)
                lower += general < _percent(chosen)
        entries.append({"start": start, "through": end, "kind": kind, "statuses": dict(statuses),
                        "controls": dict(issues), "pairs": statuses["comparison"], "positive": positive,
                        "lower_ordinary": lower})
    psr = Counter(_resolve(k[:6])[1] for k, r in book["items"].items() if r[0])
    return {"annex_rows": sum(psr.values()), "distinct_codes": len(book["items"]),
            "ordinary_only": len(book["items"]) - sum(psr.values()), "psr_entries": len(book["psr"]),
            "origin_by_line": dict(psr), "quotas": len(REGISTRY["quotas"]), "manual": len(MANUAL),
            "heading_labels": len(book["headings"]), "edition_sha256": PINS["my-checked.json.gz"],
            "editions": entries}


def coverage():
    return deepcopy(_counts())
