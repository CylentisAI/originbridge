"""Jordan's printed schedule, origin tests and clearance evidence.

The two publications reproduce one agreement. They substantiate the wording
and printed cells. The portal indicators are undated observations. No code
conversion, shipment-specific decision or duty calculation occurs here.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from copy import deepcopy
from datetime import date
from functools import lru_cache
from hashlib import sha256
import json
import re

from cepa import national_data as db

FILES = ("jo-gazette.json", "jo-gazette-lines.json.gz")
REG = db.checked(FILES[0], db.MANIFEST["checks"][FILES[0]])
ENTRY = db.REVIEWS["JO"]["entry"]
UAE = db.SOURCES["JO"]["sources"][0]
GAZETTE = REG["documents"]["jc-uae-instrument"]
AGREEMENTS = REG["applied_agreements"]
HELD = {"0303570000", "2102209000", "721310000", "8441590000"}

if (
    REG["schema"] != 1
    or REG["partner"] != "JO"
    or REG["direction"] != "AE exports"
    or REG["crosswalk"] is not False
    or REG["apply_rate"] is not False
    or REG["supplied_uae_sha256"] != UAE["sha256"]
    or ENTRY != "2025-05-15"
    or AGREEMENTS["portal_start"] != "2025-07-13"
    or AGREEMENTS["selector"] != "الإمارات2"
):
    raise RuntimeError("Jordan publication, scope or agreement change requires review")


def _source(x, page=None, label=None):
    return {
        "url": x["url"] + (f"#page={page}" if page else ""),
        "title": label or x["title"],
        "page": page,
        "sha256": x["sha256"],
    }


def _gazette(page, label):
    return _source(GAZETTE, page, f"Jordan Gazette 5971 · {label} · printed p. {page-2}")


def references():
    return deepcopy(list(REG["documents"].values()))


def _digest(rows):
    payload = json.dumps(rows, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + "\n"
    return sha256(payload.encode()).hexdigest()


def _validate(data):
    rows = defaultdict(list)
    original = {(code, page): (base, g[0]) for code, page, base, _, g, _ in db._rows("JO")}
    original.update(
        {(code, page): (base, g) for page, _, code, base, g in db.JO_VISUAL["rows"] if len(code) == 9}
    )
    uae, gazette, labels = [], [], []
    for item in data:
        code, page, pos, pdf, row, base, g, text = item
        if original.pop((code, page), None) != (base, g) or not text or not 127 <= pdf <= 287:
            raise RuntimeError("Jordan Gazette and agreement index disagree")
        uae.append([page, pos, code, base, g])
        gazette.append([pdf, row, code, base, g])
        labels.append([pdf, row, code, text])
        rows[code].append(tuple(item))
    if (
        original
        or len(data) != 6997
        or len(rows) != 6996
        or _digest(uae) != REG["uae_cells_sha256"]
        or _digest(gazette) != REG["gazette_cells_sha256"]
        or _digest(labels) != REG["label_cells_sha256"]
    ):
        raise RuntimeError("Jordan Gazette locator or description mismatch")
    candidates = {p["code"] for items in db.JORDAN.values() for p in items}
    if (
        len(candidates) != 31
        or set(REG["displays"]) != candidates
        or any(
            x["arab"] != x["emirati"] or x["arab"] not in (None, "0%") for x in REG["displays"].values()
        )
    ):
        raise RuntimeError("Jordan Customs agreement display scope changed")
    return dict(rows)


@lru_cache(maxsize=1)
def _index():
    return _validate(db.checked(FILES[1], db.MANIFEST["checks"][FILES[1]]))


def _caption(raw):
    # Captions are a search aid. Never infer classification from a clipped
    # qualifier or a bare continuation. Full glyphs remain in the register.
    raw = re.sub("،{2,}", "،", raw)
    end = ""
    if len(raw) > 158:
        raw = raw[:157].rsplit(" ", 1)[0].rstrip("،؛, ")
        raw = re.sub(r"\s+(?:لا|إلا|أو|من|في|على|عن|و|حتى|بما|عدا)$", "", raw)
        end = "…"
    if raw.count("(") != raw.count(")") or "()" in raw or raw.count('"') % 2:
        raw = " ".join(re.sub(r'[()"]', " ", raw).split())
    return raw + end


def label(code, uae_page):
    """One literal Arabic label by the UAE publication locator. Never substitute a code."""
    matches = [r for r in _index().get(code, ()) if r[1] == uae_page]
    if len(matches) == 1:
        return _caption(matches[0][7])
    return None


def _line(item):
    code, page, pos, pdf, row, mfn, gafta, text = item
    caption = _caption(text)
    return dict(
        code=code,
        label_ar=caption,
        excerpt=caption != text,
        context_only=bool(re.fullmatch(r"(?:غيرها|أخر|اخر|أخرى|غيره)[.:،؛]*", caption)),
        uae_page=page,
        uae_row=pos,
        page=pdf,
        printed_page=pdf - 2,
        row=row,
        mfn=mfn,
        gafta=gafta,
        continued=REG["continuations"].get(str(pdf + 1)) == code,
        source=_gazette(pdf, f"Annex 2A · row {row}"),
    )


# Gazette PDF pages are two greater than the printed folios. The signed UAE
# edition is independently paginated. Partial scopes always need the actual
# product description and can never be widened to the whole heading.
_WHOLE = {
    "01": (630, 353, "01"),
    "02": (631, 353, "01 + 02"),
    "03": (631, 353, "03"),
    "04": (631, 353, "04"),
    "05": (632, 354, "05"),
    "06": (632, 354, "06"),
    "07": (632, 355, "07"),
    "08": (632, 355, "08"),
    "09": (632, 355, "09"),
    "10": (633, 356, "10"),
    "12": (634, 356, "12"),
    "14": (634, 356, "14"),
    "2401": (636, 358, "2401"),
}
_SHIFTS = {
    "0901": (632, 355, "CTSH", 65),
    "0902": (632, 355, "CTSH", 65),
    "1507": (634, 356, "CTSH", None),
    "1508": (634, 356, "CTSH", None),
    "1509": (634, 357, "CC", None),
    "1511": (634, 357, "CTSH", 65),
    "1512": (634, 357, "CTSH", 65),
    "1513": (634, 357, "CTSH", 65),
    "1514": (635, 358, "CTSH", 65),
    "1515": (635, 358, "CTSH", 65),
    "1701": (636, 358, "CTSH", 65),
    "61": (636, 358, "CC", 65),
    "62": (636, 359, "CC", 65),
    "81": (638, 360, "CTSH", 65),
    "84": (638, 360, "CTSH", 65),
    "85": (638, 360, "CTSH", 65),
    "8709": (639, 360, "CTSH", 65),
    "8716": (639, 361, "CTSH", 65),
    "94": (639, 361, "CTSH", 65),
}
_PART = {
    "0403": (
        631,
        354,
        "CTH",
        "the specified fermented or acidified dairy products",
        "منتجات الألبان المخمرة أو المحمضة المحددة",
    ),
    "0405": (
        631,
        354,
        "CTH",
        "the listed milk fats, oils and spreads",
        "الدهون والزيوت والدهون القابلة للدهن المشتقة من الحليب والمحددة في الجدول",
    ),
    "0406": (632, 354, "CTH", "the listed cheese and curd", "الجبن والخثارة الواردان في الجدول"),
    "0910": (
        633,
        355,
        "CTSH",
        "mixtures in Chapter 9 note 1(b)",
        "المخاليط المذكورة في الملاحظة 1(ب) من الفصل 9",
    ),
    "1208": (
        634,
        356,
        "CTH",
        "the listed oilseed flour and meal, excluding mustard",
        "دقيق وسميد البذور الزيتية المحددين باستثناء الخردل",
    ),
}
_GEMS = {"7102", "7103", "7104"}
_METALS = {"7106", "7108", "7110"}
_CLAD = {"7107", "7109", "7111"}


def _family(code):
    h = code[:4]
    chapter = code[:2]
    if code in HELD:
        return "held", code
    if h in _PART or h in _GEMS | _METALS | _CLAD:
        return "partial", h
    if h in _SHIFTS or h in _WHOLE or h == "1510":
        return "product", h
    if chapter in _SHIFTS or chapter in _WHOLE:
        return "product", chapter
    if "28" <= chapter <= "39":
        return "chemical", chapter
    return "general", "7.3"


@lru_cache(maxsize=1)
def _coverage():
    counts = Counter()
    for code, rows in _index().items():
        counts[_family(code)[0]] += len(rows)
    return dict(
        items=sum(counts.values()),
        ten_digit_items=6996,
        unique_ten_digit_items=6995,
        description_continuations=len(REG["continuations"]),
        agreement_views=len(REG["displays"]),
        missing_indicators=sum(x["arab"] is None for x in REG["displays"].values()),
        held_scopes=counts["held"],
        rules=dict(counts),
    )


def coverage():
    return deepcopy(_coverage())


def _alternative(kind, en, ar, **facts):
    return {"kind": kind, "label": [en, ar], **facts}


def _shift(test):
    width = {"CC": 2, "CTH": 4, "CTSH": 6}[test]
    return _alternative(
        "shift",
        f"{test} · each non-originating material must change classification at {width} digits.",
        f"{test} · يجب أن يتغير تصنيف كل مادة غير ذات منشأ عند مستوى {width} خانات.",
        ctc=test,
        digits=width,
        materials="non_originating",
    )


def _cap(pct, general=False):
    if general:
        return _alternative(
            "value",
            f"Non-originating materials at most {pct}% of the ex-works price.",
            f"قيمة المواد غير ذات المنشأ لا تتجاوز {pct}% من سعر تسليم باب المصنع.",
            percent=pct,
            materials="non_originating",
            basis="EXW",
        )
    return _alternative(
        "value",
        f"Printed limit for all materials used is {pct}% of the ex-works price. Confirm valuation.",
        f"الحد المطبوع لقيمة جميع المواد المستخدمة {pct}% من سعر تسليم باب المصنع. تحقّق من التقييم.",
        percent=pct,
        materials="all",
        basis="EXW",
    )


def _process(key, en, ar):
    return _alternative("process", en, ar, process=key)


def _chemical(code):
    ch = code[:2]
    yield _process(
        "reaction",
        "A reaction in the territory creates a molecule with a new structure by breaking and forming bonds or rearranging atoms in space. Dissolving, removing solvent or changing water of crystallisation alone is insufficient.",
        "تفاعل داخل الإقليم ينتج جزيئاً ذا بنية جديدة بكسر روابط وتكوين أخرى أو بإعادة الترتيب الفراغي للذرات. لا يكفي الذوبان أو إزالة المذيب أو تغيير ماء التبلور وحده.",
    )
    if ch <= "35" or ch in {"38", "39"}:
        yield _process(
            "purification",
            "Purification removing 80% of impurities, or making the good suitable for a listed use by reducing impurities.",
            "تنقية تزيل 80% من الشوائب أو تخفّضها بما يجعل السلعة مناسبة لاستخدام محدد في المرفق.",
        )
    if ch in {"30", "31"} or code[:4] in {"3302", "3506", "3507", "3707"} or code[:6] == "350220":
        yield _process(
            "blending",
            "Deliberate, proportion-controlled blending to preset specifications producing distinct relevant physical or chemical properties.",
            "مزج متعمد مضبوط النسب وفق مواصفات مسبقة ينتج خصائص فيزيائية أو كيميائية مميزة ذات صلة.",
        )
    if ch in {"30", "31", "33", "39"}:
        yield _process(
            "particle_size",
            "Controlled particle-size change to a specified result with distinct physical and chemical properties. Simple crushing or pressing is insufficient.",
            "تعديل مضبوط لحجم الجسيمات يحقق نتيجة محددة وخصائص فيزيائية وكيميائية مختلفة. لا يكفي السحق أو الضغط البسيط.",
        )
    if ch <= "32" or ch in {"35", "38"}:
        yield _process(
            "reference_material",
            "A standard or reference material produced locally with precise manufacturer-certified purity or proportions.",
            "مادة قياسية أو مرجعية منتجة محلياً بدرجات نقاء أو نسب دقيقة معتمدة من المصنّع.",
        )
    if ch <= "32" or ch == "35":
        yield _process(
            "isomer_separation",
            "Local isolation or separation of isomers from a mixture.",
            "عزل الأيزومرات أو فصلها عن مخاليطها داخل الإقليم.",
        )


def _choice(test, pct, *, general=False):
    choices = [_shift(test)]
    en = f"{test} on non-originating inputs"
    ar = f"{test} للمدخلات غير ذات المنشأ"
    if pct:
        choices.append(_cap(pct, general))
        if general:
            en += f" or non-originating inputs at most {pct}% of ex-works"
            ar += f" أو مدخلات غير ذات منشأ بحد أقصى {pct}% من سعر باب المصنع"
        else:
            en += f" or all materials used at most {pct}% of ex-works as printed. Confirm valuation"
            ar += (
                f" أو جميع المواد المستخدمة بحد أقصى {pct}% من سعر باب المصنع بحسب النص. تحقّق من التقييم"
            )
    return choices, [en + ".", ar + "."]


def _part(h):
    if h in _PART:
        page, uae, shift, what, what_ar = _PART[h]
        choices, summary = _choice(shift, 65)
        summary = [
            f"Only for {what}. {summary[0]} Otherwise check the chapter’s wholly obtained rule.",
            f"فقط في حالة {what_ar}. {summary[1]} وإلا فتحقّق من شرط التحصّل الكامل للفصل.",
        ]
    elif h in _GEMS:
        page, uae = 637, 359
        choices, summary = _choice("CTSH", 70)
        summary = [
            "Only for the specified worked stones. " + summary[0],
            "خاص بالأحجار المشغولة المحددة. " + summary[1],
        ]
    elif h in _METALS:
        page, uae = 637, 359
        choices = [
            _process(
                "unwrought",
                "For unwrought metals check CTH or the listed extraction, melting or mixing route for 7106, 7108 and 7110.",
                "للمعادن غير المشغولة افحص CTH أو عمليات الاستخلاص أو الصهر أو الخلط المحددة للبنود 7106 و7108 و7110.",
            ),
            _process(
                "semi_or_powder",
                "For semi-manufactured metal or powder, check manufacture from unwrought precious metals.",
                "للمعدن نصف المصنّع أو المسحوق تحقّق من التصنيع من معادن ثمينة غير مشغولة.",
            ),
            _cap(70),
        ]
        summary = [
            "Different tests for unwrought metals and for semi-manufactures or powders. The printed alternative limits all materials to 70% of ex-works. Confirm form and valuation.",
            "تختلف الاختبارات حسب حالة المعدن غير المشغول أو نصف المصنّع أو المسحوق. يضع البديل المطبوع حداً لجميع المواد قدره 70% من سعر باب المصنع. أكد الحالة والتقييم.",
        ]
    else:
        page, uae = 638, 360
        choices = [
            _process(
                "cladding",
                "Check the specified process for cladding base metal with unwrought precious metal.",
                "تحقّق من عملية كسوة المعدن العادي بالمعدن الثمين غير المشغول وفق النص.",
            ),
            _cap(70),
        ]
        summary = [
            "Only for the specified semi-manufactured clad metals. Check the cladding process or the all-materials limit of 70% of ex-works. Confirm valuation.",
            "خاص بالمعادن المكسوة نصف المصنّعة المحددة. افحص عملية الكسوة أو حد جميع المواد البالغ 70% من سعر باب المصنع. تحقّق من التقييم.",
        ]
    return page, uae, choices, summary


def _product(prefix):
    if prefix in _SHIFTS:
        page, uae, shift, pct = _SHIFTS[prefix]
        return page, uae, *_choice(shift, pct)
    if prefix == "1510":
        page, uae = 634, 357
        text = [
            "The olive oil used must be wholly obtained.",
            "يجب أن يكون زيت الزيتون المستخدم متحصّلاً عليه بالكامل.",
        ]
        rule = _alternative("wholly_obtained", *text, inputs="olive_oil")
    else:
        page, uae, inputs = _WHOLE[prefix]
        if prefix == "01":
            text = [
                "Every Chapter 01 animal must be wholly obtained.",
                "يجب أن تكون جميع حيوانات الفصل 01 متحصّلاً عليها بالكامل.",
            ]
        else:
            text = [
                f"All inputs in {inputs} must be wholly obtained.",
                f"يجب أن تكون جميع المدخلات ضمن {inputs} متحصّلاً عليها بالكامل.",
            ]
        rule = _alternative("wholly_obtained", *text, inputs=inputs)
    return page, uae, [rule], text


def _rule(code):
    kind, prefix = _family(code)
    if kind == "held":
        return None
    if kind == "partial":
        page, uae, choices, summary = _part(prefix)
    elif kind == "product":
        page, uae, choices, summary = _product(prefix)
    else:
        page, uae = 40, 338
        choices, summary = _choice("CTH", 65, general=True)
    if kind == "chemical":
        processes = list(_chemical(code))
        choices.extend(processes)
        summary[0] += " A listed process in Attachment 1 may also qualify."
        summary[1] += " قد تنطبق أيضاً عملية محددة في المرفق 1."
        if not any(x["process"] == "blending" for x in processes):
            summary[0] += " Its blending provision excludes this line."
            summary[1] += " ولا يشمل حكم المزج هذا البند."
    title = "Article 7.3" if page == 40 else "Annex 7A"
    sources = [_gazette(page, title), _source(UAE, uae, "UAE publication · " + title)]
    if page != 40:
        sources.extend([_gazette(629, "Annex 7A · notes 1–3"), _gazette(630, "Annex 7A · notes 4–8")])
    if kind == "chemical":
        sources.extend(
            [
                _gazette(640, "Attachment 1 · reaction"),
                _gazette(641, "Attachment 1 · processes"),
                _source(UAE, 363, "UAE publication · process limits"),
            ]
        )
        if any(x["process"] == "isomer_separation" for x in processes):
            sources.append(_gazette(642, "Attachment 1 · isomers"))
    safeguards = [
        "Check the processing history. Simple packing, mixing, labelling or assembly alone cannot establish origin.",
        "تحقّق من عمليات التصنيع. لا تكفي التعبئة أو الخلط البسيط أو وضع الملصقات أو التجميع البسيط وحدها لإثبات المنشأ.",
    ]
    shift = any(a["kind"] == "shift" for a in choices)
    if shift:
        safeguards[
            0
        ] += " Article 7.6 allows up to 15% of ex-works for inputs missing the required tariff shift. Keep that test separate from value limits."
        safeguards[
            1
        ] += " تسمح المادة 7.6 بحد أقصى 15% من سعر باب المصنع للمدخلات التي لا تحقق تغيير التصنيف المطلوب. افصل هذا الاختبار عن حدود القيمة."
    sources.append(_gazette(41, "Articles 7.6–7.7 · shift tolerance and insufficient operations"))
    return dict(
        kind=kind,
        scope=prefix,
        partial=kind == "partial",
        summary=summary,
        alternatives=choices,
        safeguards=safeguards,
        shift_tolerance_percent=15 if shift else None,
        sources=sources,
        eligibility_determined=False,
    )


def _display(code):
    row = REG["displays"][code]
    src = _source(
        {"url": REG["portal"], "title": f"Jordan Customs · {code} · الاتفاقيات", "sha256": row["sha256"]}
    )
    return dict(code=code, **row, source=src, effective_on=None, apply_rate=False)


def _timing(day):
    if day < ENTRY:
        return "before_entry"
    if day < AGREEMENTS["portal_start"]:
        return "implementation_gap"
    if day > REG["observed"]:
        return "future_review"
    return "observed"


def _claim(day):
    timing = _timing(day)
    if timing == "before_entry":
        summary = [
            "The CEPA was not in force before 15 May 2025. Check the separate arrangements in force at import.",
            "لم تدخل اتفاقية الشراكة حيز النفاذ قبل 15 مايو 2025. راجع الترتيبات المستقلة السارية عند الاستيراد.",
        ]
    elif timing == "implementation_gap":
        summary = [
            "The CEPA entered into force on 15 May 2025. The Customs register shows 13 July for الإمارات2. Ask Customs how this earlier declaration was handled.",
            "دخلت الشراكة حيز النفاذ في 15 مايو 2025، ويعرض سجل الجمارك تاريخ 13 يوليو للرمز الإمارات2. اطلب من الجمارك توضيح معاملة البيان السابق.",
        ]
    else:
        summary = [
            "The importer or agent must claim CEPA during clearance. Circular 28/2025 specifies الإمارات 2 in field 36 and warns that omission forfeits the benefit. Confirm the selector before filing.",
            "على المستورد أو المفوّض طلب تفضيل الشراكة أثناء التخليص. يحدّد التعميم 28 لسنة 2025 الرمز «الإمارات 2» في الخانة 36 وينبّه إلى سقوط الحق عند إغفال الطلب. أكد الرمز قبل تقديم البيان.",
        ]
        if timing == "future_review":
            summary[0] = "The requested date is after this source check. " + summary[0]
            summary[1] = "التاريخ المطلوب لاحق لمراجعة المصادر. " + summary[1]
    return dict(
        timing=timing,
        entry=ENTRY,
        portal_start=AGREEMENTS["portal_start"],
        field=36,
        code_ar=AGREEMENTS["selector"],
        circular_ar="الإمارات 2",
        summary=summary,
        proof=[
            "Confirm the issuing authority and form. The Arabic certificate is valid for one year from issue. Check shipment timing, transit evidence and any retrospective endorsement.",
            "أكد الجهة المصدرة والنموذج. تسري الشهادة العربية سنة من الإصدار. تحقّق من موعد الشحن وأدلة العبور وأي تأشير بالإصدار بأثر رجعي.",
        ],
        zones=[
            "CEPA can cover free-zone manufacture meeting Chapter 7 with proof and supporting records. The Arab League guide treats free-zone production as foreign under GAFTA. Check transit separately.",
            "قد تشمل الشراكة تصنيع المناطق الحرة المستوفي للفصل 7 مع إثبات المنشأ والمستندات الداعمة. يعامل دليل الجامعة العربية إنتاج المناطق الحرة كمنتج أجنبي في إطار المنطقة العربية الكبرى. افحص العبور على حدة.",
        ],
        record_years_min=3,
        record_start={"producer": "issue", "exporter": "issue", "issuer": "issue", "importer": "import"},
    )


def detail(code, on):
    """Return held evidence for an exact printed item or an exact observed portal code."""
    rows = _index().get(code)
    current = code in REG["displays"]
    if not rows and not current:
        return None
    day = on.strftime("%Y-%m-%d") if isinstance(on, date) else date.fromisoformat(on).isoformat()
    lines = [_line(row) for row in rows or ()]
    rule = _rule(code) if rows else None
    displays = [_display(code)] if current else [_display(v["code"]) for v in db.JORDAN.get(code, ())]
    claim = _claim(day)
    refs = [item["source"] for item in lines] or [displays[0]["source"]]
    refs += [
        _gazette(10, "Articles 2.3–2.4 · GAFTA and exclusions"),
        _source(REG["documents"]["zci-28-attached"], 2),
        _source(AGREEMENTS),
        _gazette(50, "Article 7.25 · clearance claim"),
        _gazette(643, "Annex 7B · certificate notes"),
        _gazette(45, "Article 7.14 · free zones"),
        _source(REG["documents"]["regional-guide"], 82),
        _gazette(46, "Articles 7.16–7.17 · proof of origin"),
        _gazette(53, "Article 7.29 · evidence retention"),
        _source(REG["documents"]["jc-declaration"], 8),
    ]
    return dict(
        lines=lines,
        rule=rule,
        claim=claim,
        displays=displays,
        sources=refs,
        observed=REG["observed"],
        apply_rate=False,
        selected_code=None,
        crosswalk=False,
    )


def guidance(terms):
    """Lead with time-specific limits before the product-specific reason for review."""
    issue = terms["claim"]["timing"]
    if issue in ("before_entry", "implementation_gap"):
        return tuple(terms["claim"]["summary"])
    if issue == "future_review":
        return (
            "This date is after the tariff check. Obtain the dated Jordanian declaration item, treatment and origin proof before relying on a figure.",
            "يتجاوز التاريخ المطلوب تاريخ فحص التعرفة. اطلب بند البيان الأردني والمعاملة المؤرخة وإثبات المنشأ قبل اعتماد أي مبلغ.",
        )
    if any(item["arab"] is None for item in terms["displays"]):
        return (
            "The agreement columns show only a percent sign. Confirm the dated treatment and the declaration item with Customs before pricing.",
            "تظهر علامة النسبة وحدها في عمودي الاتفاقيات. أكد المعاملة المؤرخة وبند البيان مع الجمارك قبل التسعير.",
        )
    if not terms["lines"]:
        return (
            "This is a Customs display code. Confirm the declaration item and dated assessment. The generic Arab and Emirati columns do not identify CEPA.",
            "هذا رمز معروض في الجمارك. أكد بند البيان والتقييم المؤرخ. العمودان العربي والإماراتي العامان لا يحددان اتفاقية الشراكة.",
        )
    if not terms["rule"]:
        return (
            "Both publications retain the same code anomaly. Confirm the goods and declaration item directly with Jordan Customs.",
            "يظهر الإشكال نفسه في الرمز في النسختين. أكد السلعة وبند البيان مباشرة مع الجمارك الأردنية.",
        )
    if terms["rule"]["partial"]:
        return (
            "The product-specific test covers only part of this heading. Confirm the precise description, origin test and declaration item before comparing duties.",
            "لا يشمل اختبار المنشأ الخاص إلا جزءاً من البند. أكد الوصف الدقيق واختبار المنشأ وبند البيان قبل مقارنة الرسوم.",
        )
    return (
        "The agreement preserves GAFTA treatment for covered originating goods. Confirm classification, exclusions and dated duties. The printed columns cannot establish extra CEPA savings.",
        "تحافظ الشراكة على معاملة منطقة التجارة الحرة العربية الكبرى للسلع المشمولة المستوفية للمنشأ. أكد التصنيف والاستثناءات والرسوم المؤرخة. لا يثبت العمودان وفراً إضافياً.",
    )
