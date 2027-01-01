"""Israel, imports from the UAE.

The signed concession starts on 1 April 2023. Keep its 2022 base apart from
the single observed national tariff, the implementing discounts, and the
check digits printed on current and earlier editions. A trial never selects
a classification, awards a quota, establishes origin or prepares a filing.
"""
from __future__ import annotations

from collections import Counter
from copy import deepcopy
from datetime import date
from decimal import Decimal, ROUND_FLOOR
from functools import lru_cache
import re

from cepa import national_data as data, national_rates as rates

PINS = {
    "il-sources.json": "78ab0089c4809903cfe103f440dc1a07d6b14fc567dcc7b9b0112a8bc544dedb",
    "il-checked.json.gz": "e4b70550a062149d4fda2c5d6aababd1ddd6ff5a4418537118cd2fb1a1462ccf",
}
REG = data.checked("il-sources.json", PINS["il-sources.json"])
FIRST = date.fromisoformat(REG["entry"])
LAST = date.fromisoformat(REG["observed"])
MANUAL = {k: row["label"] for (k, p), row in data.CHECKS["IL"].items()}
CODE = re.compile("[0-9]{10}")
PCT = re.compile(r"([0-9]+(?:\.[0-9]+)?)%")


def _source(key, page=None, title=None):
    raw = REG["sources"][key]
    return dict(
        title=title or raw["title"],
        url=raw["url"] + (f"#page={page}" if page else ""),
        sha256=raw["sha256"],
        page=page,
    )


def references():
    return deepcopy(list(REG["sources"].values()))


def _verified(rows):
    if (
        REG["direction"] != "AE exports"
        or REG["schema"] != 1
        or REG["partner"] != "IL"
        or REG["index_sha256"] != data.MANIFEST["markets"]["IL"]["sha256"]
        or REG["rows_sha256"] != PINS["il-checked.json.gz"]
        or len(rows) != 9114
        or len(REG["rules"]) != 121
        or len(REG["changes"]) != 48
        or sorted(MANUAL) != REG["controls"]
    ):
        raise RuntimeError("Unexpected Israel source or direction")
    original = {r[0]: r for r in data._rows("IL")}
    book = {}
    domestic = set()
    for row in rows:
        k, a, b, law, revision, holds, (older, listing) = row
        if (
            not CODE.fullmatch(k)
            or k in book
            or not (a or b or k == "2106909520")
            or bool(a) != (k in original)
            or (not a) != ("no_annex_link" in holds)
            or (law and law[0] not in ("A", "B", "C", "D"))
            or (revision is not None and k not in REG["changes"][revision][4] + [REG["changes"][revision][5]])
        ):
            raise RuntimeError("Unexpected Israel identifier or domestic list")
        if a:
            p, i, end, caption, unit, raw, mfn, wto, within, printed, category, parents = a
            old = original[k]
            base = raw[:-1] if PCT.fullmatch(raw) else raw if raw in ("Duty Free", "0.12") else ""
            if (
                not 28 <= p <= end <= 408
                or i < 1
                or not caption
                or old[1:3] != [p, base]
                or old[3].upper() not in ("", category)
                or not printed
                or (old[-1] == "quota" and not {"quota", "wto_quota"}.intersection(holds))
            ):
                raise RuntimeError("Israel schedule columns changed")
        if b:
            i, digit, _, hebrew, _, _, en, he, *_ = b
            if (
                not 1 <= i <= 13172
                or not re.fullmatch("[0-9]", digit)
                or not hebrew
                or not he
                or (he == "פטור") != (en in ("", "Tax Free"))
                or any(old[1] != digit for old in older)
            ):
                raise RuntimeError("Israel tariff pairing changed")
            domestic.add(k)
        if any(not 34 <= j[2] <= j[0] <= 3078 or not re.fullmatch("[0-9]", j[1]) for j in older):
            raise RuntimeError("Israel historical check digit")
        if listing and (not 4801 <= listing[2] <= 4887 or listing[1] != (law[0] if law else "E")):
            raise RuntimeError("Israel historical list")
        book[k] = row
    if (
        len(original) != 8938
        or len(domestic) != 8771
        or len(domestic & original.keys()) != 8596
        or not original.keys() <= book.keys()
        or not MANUAL.keys() <= domestic
        or sum(not r[5] for r in rows) != 4414
    ):
        raise RuntimeError("Incomplete Israel register")
    return book


@lru_cache(maxsize=1)
def _book():
    if data.partner_pins("IL") != PINS:
        raise RuntimeError("Unsealed Israel register")
    return _verified(data.checked("il-checked.json.gz", PINS["il-checked.json.gz"]))


def matches(prefix, on, limit=8):
    if not isinstance(prefix, str) or not re.fullmatch("[0-9]{0,10}", prefix) or on != LAST:
        return [], 0
    hits = [k for k, r in _book().items() if r[2] and k.startswith(prefix)]
    return hits[: max(limit, 0)], len(hits)


def check_digit(code):
    """Return only an officially printed digit. The character '0' is significant."""
    if not isinstance(code, str) or not CODE.fullmatch(code):
        return None
    row = _book().get(code)
    if not row:
        return None
    if row[2]:
        return row[2][1]
    evidence = row[6][0]
    return evidence[0][1] if evidence else None


def _caption(k, a, b):
    if k in MANUAL:
        return MANUAL[k]
    if not (a or b):
        return None
    current = (b and b[2]) or (a and a[3]) or b[3]
    text = current.strip(" .,:;-")
    if re.match(r"^(?:others?|parts|remaining|residual)(?:\W|$)", text, re.I):
        for parent in reversed((b or a)[-1]):
            context = parent[1].strip(" .,:;-")
            if context and context.lower() not in ("other", "others", "parts"):
                text = context[:144] + ("…" if len(context) > 144 else "") + " · " + text
                break
    return text[:280] + ("…" if len(text) > 280 else "")


def label(code):
    row = _book().get(code) if isinstance(code, str) else None
    return _caption(*row[:3]) if row else None


def _number(n):
    if n is None:
        return None
    return int(n) if n == int(n) else float(n)


def _pct(raw):
    if raw == "Duty Free":
        return Decimal(0)
    return Decimal(m[1]) if (m := PCT.fullmatch(raw)) else None


def _treaty(k, a, on):
    if not a:
        return None
    p, i, end, caption, unit, raw, wto, pooled, within, printed, mode, parents = a
    base = _pct(raw)
    rate = period = None
    if on >= FIRST and base is not None:
        if mode == "0":
            rate, period = Decimal(0), "entry"
        elif mode in ("3", "5"):
            steps = int(mode)
            stage = min(steps, on.year - FIRST.year + 1)
            rate = (base * (steps - stage) / steps).quantize(Decimal("0.1"), rounding=ROUND_FLOOR)
            period = f"Y{stage}"
        elif m := re.fullmatch("MFN-([0-9]+)%", mode):
            rate = base * (100 - int(m[1])) / 100
            period = mode
    return dict(
        code=k,
        page=p,
        row=i,
        through=end,
        category=mode,
        printed=printed,
        description=caption,
        unit=unit or None,
        base=raw,
        base_pct=_number(base),
        base_on="2022-01-01",
        wto_mfn=wto or None,
        wto_quota=pooled or None,
        wto_within_quota=within or None,
        nominal_pct=_number(rate),
        period=period,
        parents=deepcopy(parents),
        source=_source("annex", p, f"Annex 2B · Israel {k} · row {i}"),
        continuation=_source("annex", end, "Annex 2B · continuation") if p != end else None,
    )


def _national(k, b):
    if not b:
        return None
    i, digit, en, he, u, v, eng, heb, duty_end, code_end, tax_en, tax_he, tax_end, addition, parents = b
    rate = Decimal(0) if heb == "פטור" else _pct(eng) if eng and heb == "שיעור " + eng else None
    return dict(
        row=i,
        code=k,
        check_digit=digit,
        full_code=f"{k}/{digit}",
        description=en or None,
        label_he=he,
        unit=u,
        unit_he=v,
        raw=heb,
        raw_en=eng or None,
        explicit_exemption=heb == "פטור",
        published_pct=_number(rate),
        duty_end=duty_end or None,
        classification_end=code_end or None,
        purchase_tax=tax_he or None,
        purchase_tax_en=tax_en or None,
        purchase_end=tax_end or None,
        addition=addition or None,
        parents=deepcopy(parents),
        source=_source("he", title=f"Israel Tax Authority · {k}/{digit} · Hebrew row {i} · {LAST}"),
        translation=_source("en", title=f"Israel Tax Authority · English row {i} · {LAST}"),
    )


def _archive(code, old):
    digits, listing = old
    if not (digits or listing):
        return None
    pages = sorted(
        {p for p, d, q in digits} | {q for p, d, q in digits} | ({listing[2]} if listing else set())
    )
    return dict(
        printed=REG["archive"],
        code=code,
        check_digit=digits[0][1] if digits else None,
        digit_occurrences=deepcopy(digits),
        list_reference=deepcopy(listing),
        sources=[_source("archive", p, f"Israel Customs · {REG['archive']} · archive only") for p in pages],
        current_rate_evidence=False,
    )


def _selectors():
    selected = {}
    for row in REG["rules"]:
        p, i, end, key, caption, c3, c4 = row
        if key.startswith("Chapter "):
            ids = [f"{int(key[8:]):02d}"]
        elif key == "ex 1507, 1508":
            ids = ["1507", "1508"]
        elif key == "ex 1510 to 1515":
            ids = [str(i) for i in range(1510, 1516)]
        else:
            ids = [re.sub("[^0-9]", "", key)]
        for code in ids:
            if (
                not 684 <= p <= end <= 694
                or code in selected
                or len(code) not in (2, 4, 6)
                or c4 not in ("N/A", "40%", "50%")
            ):
                raise RuntimeError("Unexpected Annex 3A selector")
            selected[code] = row
    if len(selected) != 127 or any(f"{n:02d}" not in selected for n in range(1, 98) if n != 77):
        raise RuntimeError("Incomplete Annex 3A")
    return selected


SELECTORS = _selectors()


def _choice(shift=None, minimum=None, process=None, chapters=None, same=None):
    return dict(
        ctc=shift,
        exw=minimum,
        process=process,
        wholly_obtained_chapters=chapters or [],
        same_heading_exw_pct=same,
    )


def _criteria(c3, c4):
    """Keep each column intact. A plus binds the shift to the value floor."""
    choices = []
    issue = None
    shift = minimum = same = combined = process = None
    chapters = []
    if c3 == "WO":
        kind = "wo"
        title = ["Wholly obtained under Article 3.3", "متحصل عليه بالكامل وفق المادة 3.3"]
        choices.append(_choice(process="wholly_obtained"))
    elif "wholly obtained" in c3:
        kind = "wholly_obtained_materials"
        chapters = [int(q) for q in re.findall("[0-9]+", c3)]
        group = " + ".join(f"{i:02d}" for i in chapters)
        title = [
            f"All inputs from HS {group} must be wholly obtained",
            f"يشترط الحصول بالكامل على كل المواد الداخلة من فصول HS {group}",
        ]
        choices.append(_choice(chapters=chapters))
    elif c3.startswith("CTH, however") and "20% of the Ex works price" in c3:
        kind = "same_heading"
        shift = "CTH"
        same = 20
        title = [
            "CTH allowing non-originating inputs in the same heading up to 20% of EXW",
            "تغيير البند CTH مع السماح بمواد غير منشئة من البند نفسه حتى 20٪ من EXW",
        ]
        choices.append(_choice(shift, same=same))
    elif m := re.fullmatch(r"CTSH\s*\+\s*(\d+)%\s*QVC", c3):
        kind = "combined"
        shift = "CTSH"
        n = int(m[1])
        combined = {"EXW": n}
        title = [
            f"CTSH and QVC ≥{n}% EXW together",
            f"تغيير البند الفرعي CTSH وقيمة مؤهلة QVC لا تقل عن {n}٪ من EXW معاً",
        ]
        choices.append(_choice(shift, n))
    elif c3.startswith("CC + cut and sewn"):
        kind = "textile_process"
        process = "cut_sewn_or_assembled"
        title = [
            "CC plus cutting and sewing or other assembly in one or both parties",
            "تغيير الفصل CC مع القص والخياطة أو التجميع بطريقة أخرى في أحد الطرفين أو كليهما",
        ]
        choices.append(_choice("CC", process=process))
        if c4 == "N/A":
            issue = "assembly"
    elif c3.startswith("CTSH or manufactur") and "refining" in c3:
        kind = "refining"
        process = "refining_crude_oil" if "crude oils" in c3 else "refining_sugar"
        shift = "CTSH"
        title = (
            ["CTSH or refining crude oils", "تغيير البند الفرعي CTSH أو تكرير الزيوت الخام"]
            if process == "refining_crude_oil"
            else ["CTSH or production by refining", "تغيير البند الفرعي CTSH أو التصنيع بالتكرير"]
        )
        choices.extend([_choice(shift), _choice(process=process)])
    elif c3 in ("CTH", "CTSH", "CC"):
        kind = "shift"
        shift = c3
        title = dict(
            CC=["Change of chapter (CC)", "تغيير الفصل CC"],
            CTH=["Change of heading (CTH)", "تغيير البند CTH"],
            CTSH=["Change of subheading (CTSH)", "تغيير البند الفرعي CTSH"],
        )[shift]
        choices.append(_choice(shift))
    else:
        raise RuntimeError("Unreviewed Israel production condition")
    if c4 != "N/A":
        minimum = int(c4.removesuffix("%"))
        choices.append(_choice(minimum=minimum))
        if kind == "shift":
            kind = "shift_or_value"
        title = [
            f"{title[0]} or QVC ≥{minimum}% EXW independently",
            f"{title[1]} أو قيمة مؤهلة QVC لا تقل عن {minimum}٪ من EXW بمفردها",
        ]
    return dict(
        kind=kind,
        issue=issue,
        summary=list(title),
        alternatives=choices,
        ctc=shift,
        exw=minimum,
        combined=combined,
        process=process,
        wholly_obtained_chapters=chapters,
        same_heading_exw_pct=same,
        same_heading_materials="non_originating" if same else None,
        trace_required=kind.startswith("wo") or kind == "wholly_obtained_materials",
    )


# These tariff subdivisions can contain goods outside the Annex 3A exception's
# description. Showing the exception is useful. Substituting the easier chapter
# rule or offering its threshold without settling scope would be misleading.
EX_SCOPE = (
    "090190",
    "271020",
    "271091",
    "271099",
    "310510",
    "310590",
    "350520",
    "841590",
    "850490",
    "870990",
    "871680",
    "871690",
)


def _origin(k):
    key = next((k[:i] for i in (6, 4, 2) if k[:i] in SELECTORS), None)
    if not key:
        return None
    p, i, end, printed, caption, c3, c4 = SELECTORS[key]
    a = _criteria(c3, c4)
    if k.startswith(EX_SCOPE):
        a["issue"] = "exception_scope"
    shift = a["ctc"] or ("CC" if a["kind"] == "textile_process" else None)
    rule = a["summary"]
    same = a["same_heading_exw_pct"]
    tolerance = (same or 15) if shift else None
    weight = 15 if shift and 50 <= int(k[:2]) <= 63 else None
    refs = [
        _source("annex", p, f"Annex 3A · {printed} · row {i}"),
        _source("rules", p - 634, f"Israel · parallel Annex 3A · {printed}"),
    ]
    if p != end:
        refs.extend(
            [
                _source("annex", end, f"{printed} · continuation"),
                _source("rules", end - 634, "Israel · continuation"),
            ]
        )
    refs.extend(
        [
            _source("annex", 682, "Annex 3A · scope, exceptions and alternative columns"),
            _source("annex", 683, "Annex 3A · definitions and EXW calculation"),
            _source("annex", 667, "Articles 3.5–3.8 · intermediate goods, de minimis and cumulation"),
            _source("annex", 668, "Article 3.9 · insufficient operations"),
            _source("annex", 669, "Articles 3.10–3.12 · accessories, unit of qualification and sets"),
            _source("annex", 670, "Articles 3.13–3.15 · accounting, territory and outward processing"),
        ]
    )
    if a["trace_required"]:
        refs.append(_source("annex", 666, "Article 3.3 · wholly obtained"))
    if same:
        note = [
            "The 20% allowance covers non-originating material in the same heading. Do not add Article 3.6’s 15%.",
            "حد 20٪ للمواد غير المنشئة من البند نفسه. لا تضف إليه حد المادة 3.6 البالغ 15٪.",
        ]
    elif weight:
        note = [
            "For the shift, non-shifting inputs may meet the 15% EXW or 15% product-weight test. Processing and value conditions remain.",
            "لاختبار التغيير يجوز تطبيق حد 15٪ من EXW أو 15٪ من وزن المنتج على المواد غير المتغيرة. تبقى شروط التصنيع والقيمة قائمة.",
        ]
    elif shift:
        note = [
            "Only the shift can use Article 3.6. Non-shifting inputs may total up to 15% of EXW. Count their value in QVC.",
            "ينطبق حد المادة 3.6 على التغيير فقط. يجوز ألا تتجاوز المواد غير المتغيرة 15٪ من EXW وتبقى قيمتها ضمن حساب QVC.",
        ]
    else:
        note = [
            "Article 3.6 does not waive a wholly obtained requirement.",
            "لا تلغي المادة 3.6 شرط الحصول بالكامل.",
        ]
    return dict(
        **a,
        key=printed,
        selector=key,
        specific=len(key) > 2,
        page=p,
        through=end,
        row=i,
        description=caption,
        column3=c3,
        column4=c4,
        rule=rule[0],
        rule_ar=rule[1],
        structured=a["issue"] is None,
        tolerance=tolerance,
        tolerance_basis="EXW" if tolerance else None,
        weight_tolerance_pct=weight,
        tolerance_note=note,
        valuation=[
            "QVC uses EXW less non-originating value, divided by EXW. Include all materials and deduct refundable domestic taxes. Use import CIF or the earliest ascertainable local price, excluding local delivery, packing and insurance.",
            "تحسب QVC بطرح قيمة المواد غير المنشئة من EXW ثم القسمة عليه. أدرج كل المواد واطرح الضرائب المحلية القابلة للرد. استخدم CIF عند الاستيراد أو أقدم سعر محلي يمكن إثباته دون تكاليف التوصيل المحلي والتغليف والتأمين.",
        ],
        sources=refs,
    )


def _revision(index):
    if index is None:
        return None
    no, page, day, letter, prior, new = REG["changes"][index]
    return dict(
        gazette=no,
        page=page,
        effective=day,
        list=letter,
        prior=list(prior),
        replacement=new,
        automatic_link=False,
        source=_source("amend" + no, page, f"Gazette {no} · Schedule 19 list {letter} · {day}"),
    )


def _statutory(code, native, order, change, on, flags):
    if not (native or order or change):
        return None
    letter, locations, reduction, pool = order or ("E", [], None, None)
    candidate = None
    general = native["published_pct"] if native and on == LAST else None
    if not native:
        kind = "absent"
    elif "column_disagreement" in flags:
        kind = "language_hold"
    elif native["explicit_exemption"]:
        kind = "free"
    elif native["published_pct"] is not None:
        kind = "percentage"
    else:
        kind = "specific_or_mixed"
    authority = _source("frame", title="Israel Customs · §14 and §23ו · domestic reductions")
    refs = [
        _source("gazette", p, f"Gazette 2059 · Schedule 19 list {letter} · line {i}") for p, i in locations
    ]
    if change:
        refs.append(change["source"])
    # Scope changes, pooled quantities and label exceptions stay separate.
    # A domestic replacement on its own never creates a treaty crosswalk.
    if general is not None and not pool and not {"dates", "food_code"}.intersection(flags):
        pct = {"A": 0, "B": reduction, "C": 100, "D": 80, "E": 100}.get(letter)
        if (letter != "E" or "no_annex_link" not in flags) and pct is not None:
            candidate = _number(Decimal(str(general)) * (100 - pct) / 100)
    else:
        pct = None
    return dict(
        kind=kind,
        start=LAST.isoformat(),
        through=LAST.isoformat(),
        general_pct=general,
        candidate_pct=candidate,
        schedule=19,
        list=letter if order or "no_annex_link" not in flags else None,
        listed_reduction=reduction,
        reduction_pct=pct if candidate is not None else None,
        annual_pool=dict(
            first_code=pool[0],
            page=pool[1],
            amount=pool[2],
            unit="eggs" if pool[0] == "0407210000" else "tonnes",
            allocation=None,
            source=_source("gazette", pool[1], f"Schedule 19 B · shared quantity · {pool[0]}"),
        )
        if pool
        else None,
        locations=deepcopy(locations),
        amendment=change,
        source=authority,
        sources=[authority, *refs],
    )


def _decision(k, t, n, law, psr, holds, on):
    if on < FIRST:
        return "before_entry", "before_entry"
    if not t:
        return "source_warning", holds[0]
    if "wto_quota" in holds or "quota" in holds or "other_pool" in holds:
        return "quota", holds[0]
    if t["category"] == "X":
        return "excluded", "exclusion"
    if holds:
        issue = holds[0]
        if issue == "not_in_edition":
            return "withdrawn" if on >= LAST else "source_warning", issue
        if issue in ("truncated", "dates", "wto_blank", "unlabelled_base", "unreadable_glyph"):
            return "conditions", issue
        return "source_warning", issue
    if t["base_pct"] is None:
        return "conditions", "specific"
    if t["nominal_pct"] is None:
        return "stage_review", "stage"
    if not psr or psr["issue"]:
        return "conditions", psr["issue"] if psr else "no_rule"
    if psr["trace_required"]:
        return "conditions", "trace"
    if on != LAST:
        return "rate_only", "projection"
    if law["general_pct"] is None:
        return "conditions", "specific"
    if law["candidate_pct"] is None:
        return "conditions", "stage"
    # A discrepancy beyond the general rate or a published concession ceiling
    # requires an independent check of the national measure, including rounding.
    if law["candidate_pct"] > min(law["general_pct"], t["nominal_pct"]):
        return "source_warning", "ceiling"
    return "comparison", None


def _proof():
    return dict(
        language="English",
        certificate_validity_months=6,
        retention_years_minimum=5,
        electronic_exchange_assumed=False,
        approved_exporter_required_for_declaration=True,
        summary=[
            "Present English proof at import clearance. Check an authority certificate (normally six months from issue), the agreed electronic route or an approved exporter’s declaration. Retain supporting records for at least five years. Document direct carriage and customs supervision during transit, including any free-zone handling.",
            "قدّم إثباتاً بالإنجليزية عند التخليص. تحقّق من شهادة الجهة المختصة الصالحة عادة ستة أشهر من الإصدار، أو المسار الإلكتروني المتفق عليه، أو إقرار مصدّر معتمد. احتفظ بالمستندات خمس سنوات على الأقل ووثّق النقل المباشر والإشراف الجمركي أثناء العبور وأي مناولة في منطقة حرة.",
        ],
        sources=[
            _source("frame", title="Customs tariff framework · §14 · timing of proof"),
            _source("procedure", 3, "Israel customs procedure · commencement and scope"),
            _source("annex", 671, "Articles 3.15–3.16 · direct transport"),
            _source("annex", 672, "Articles 3.16–3.18 · transit, free zones and English proof"),
            _source("annex", 673, "Articles 3.18–3.20 · accepted routes and approved exporters"),
            _source("annex", 674, "Articles 3.20–3.21 · exporter obligations and issuance"),
            _source("annex", 675, "Articles 3.22–3.24 · retrospective issue and submission"),
            _source("annex", 676, "Articles 3.25–3.28 · validity, retention and verification"),
            _source("annex", 678, "Articles 3.29–3.30 · third-party invoicing and denial"),
        ],
    )


def _sources(t, n, law, psr, proof, archive):
    refs = []
    if t:
        refs.append(t["source"])
        if t["continuation"]:
            refs.append(t["continuation"])
    if n:
        refs.extend([n["source"], n["translation"]])
    if law:
        refs.extend(law["sources"])
        if law["annual_pool"]:
            refs.append(law["annual_pool"]["source"])
    refs.extend(
        [
            _source("annex", 16, "Article 2.4 · apply a lower MFN while in force"),
            _source("annex", 17, "Articles 2.4–2.5 · acceleration and classification changes"),
            _source("annex", 25, "Annex 2B · Israel annual steps and reductions"),
            _source("annex", 26, "Annex 2B · rounding, dates, exclusions and quotas"),
            _source("annex", 27, "Annex 2B · tariff scope and 2022 base"),
            _source("entry"),
            _source("gazette", 3, "Gazette 2059 · Schedule 19 matrix"),
        ]
    )
    if t and t["category"].endswith("MEDJOOL"):
        refs.extend(
            [
                _source("gazette", 28, "Gazette 2059 · date fruit exception"),
                _source("gazette", 29, "Gazette 2059 · transitional terms"),
            ]
        )
    if psr:
        refs.extend(psr["sources"])
    refs.extend(proof["sources"])
    if archive:
        refs.extend(archive["sources"])
    seen = set()
    return [r for r in refs if not (r["url"] in seen or seen.add(r["url"]))]


# Additional reading of the exact published headings. Scope remains a
# confirmation step. Never remove a quota, classification change or other
# substantive hold by fuzzy matching, or from a historical rate.
REVIEWED_BRANCHES = (
    (
        ("19019021", "19019022"),
        {"parent"},
        "The Hebrew heading supplies the missing HS 0401–0404 clause and the under-5% defatted cocoa limit.",
        "يؤكد البند العبري عبارة 0401–0404 المفقودة وحد الكاكاو الأقل من 5٪ بعد نزع الدهن.",
    ),
    (
        ("2005",),
        {"parent", "caption"},
        "The vinegar spelling and vegetable singular differ. The Hebrew heading confirms unfrozen vegetables outside 2006.",
        "يختلف التهجّي وصيغة المفرد. يؤكد البند العبري الخضروات غير المجمدة خارج 2006.",
    ),
    (
        ("200819",),
        {"residual"},
        "The change in cranberry wording under 200893 is outside the unchanged 200819 subdivisions.",
        "يخص تغيّر وصف التوت البند 200893 ولا يمس تقسيمات 200819 المطابقة.",
    ),
    (
        ("24031910", "240391"),
        {"caption", "branch"},
        "The changed subdivisions are under 240399. The named tobacco descriptions match apart from quotation marks.",
        "تخص التعديلات تقسيمات 240399. يتطابق وصف التبغ المعني عدا علامات الاقتباس.",
    ),
    (
        ("711011", "711019"),
        {"parent"},
        "The signed heading misspells unwrought. The Hebrew text confirms unwrought, semi-manufactured and powdered platinum.",
        "يوجد خطأ إملائي في وصف البلاتين الخام بالاتفاقية. يؤكد النص العبري الحالات الخام ونصف المصنّعة والمسحوقة.",
    ),
    (
        ("870911", "870919"),
        {"parent"},
        "Confirm a self-propelled works truck. The Hebrew heading also lists station-platform tractors and parts outside this check.",
        "أكّد أن المنتج عربة عمل ذاتية الدفع. يذكر النص العبري أيضاً جرارات أرصفة المحطات والقطع خارج هذا الاختبار.",
    ),
    (
        ("87019",),
        {"residual"},
        "Revised road-tractor descriptions under 87012 do not alter the load-tractor power subdivisions.",
        "لا تغيّر أوصاف جرارات الطرق في 87012 تقسيمات قدرة جرارات التحميل.",
    ),
    (
        ("870310",),
        {"branch"},
        "All four 870310 subdivisions match. Other vehicle subheadings changed.",
        "تتطابق تقسيمات 870310 الأربعة. تغيّرت بنود فرعية أخرى للمركبات.",
    ),
    (
        ("8705",),
        {"parent"},
        "The Hebrew heading confirms the omitted examples, including spraying lorries, mobile workshops and radiology units.",
        "يؤكد النص العبري الأمثلة الناقصة ومنها شاحنات الرش والورش المتنقلة ووحدات الأشعة.",
    ),
)


def _resolution(code, t, n, h, flags):
    if not (flags and t and n and len(h[0]) == 1 and h[1] and h[1][0] == code and h[0][0][1] == n[1]):
        return None
    for starts, valid, en, ar in REVIEWED_BRANCHES:
        if not code.startswith(starts) or not set(flags) <= valid:
            continue
        # Both independent language records and both signed/printed lines
        # must be present, including the parent headings used in this review.
        if not n[2] or not n[3] or not t[-1] or not n[-1]:
            return None
        if [p[0].ljust(10, "0") for p in t[-1]] != [p[0] for p in n[-1]]:
            return None
        signed, current = t[-1][0], n[-1][0]
        if not current[-1] or not signed[1] or not current[1]:
            return None
        return dict(
            reviewed=list(flags),
            reason=[en, ar],
            requires_confirmation=True,
            sources=[
                _source("annex", signed[2], f"Annex 2B · heading {code[:4]}"),
                _source("he", title=f"Hebrew heading {code[:4]} · Tax Authority row {current[2]}"),
                _source("en", title=f"English heading {code[:4]} · Tax Authority row {current[2]}"),
                _source("archive", h[1][2], f"2024 printed list {h[1][1]} · {code}"),
            ],
        )
    return None


def detail(code, when):
    if not isinstance(code, str) or not CODE.fullmatch(code):
        return None
    row = _book().get(code)
    if not row:
        return None
    k, a, b, o, i, flags, h = row
    resolution = _resolution(k, a, b, h, flags)
    if resolution:
        flags = []
    t = _treaty(k, a, when)
    n = _national(k, b)
    rule = _origin(k)
    change = _revision(i)
    law = _statutory(k, n, o, change, when, flags)
    state, issue = _decision(k, t, n, law, rule, flags, when)
    historical = _archive(k, h)
    proof = _proof()
    cross = bool(a and b and not flags)
    pair = None
    if state == "comparison":
        pair = dict(
            normal=law["general_pct"],
            preference=law["candidate_pct"],
            on=when.isoformat(),
            edition=REG["observed"],
            through=REG["observed"],
            normal_source=deepcopy(n["source"]),
            preference_source=deepcopy(law["source"]),
        )
    structured = bool(cross and rule and rule["structured"])
    return dict(
        code=k,
        on=when.isoformat(),
        status=state,
        issue=issue,
        controls=list(flags),
        scope_review=resolution,
        label=_caption(k, a, b),
        check_digit=check_digit(k),
        individually_checked=k in MANUAL,
        edition=REG["observed"],
        edition_sha256=REG["sources"]["he"]["sha256"],
        category=t["category"] if t else None,
        period=t["period"] if t else None,
        date_in_scope=when == LAST,
        cross_checked=cross,
        structured=structured,
        origin_trial=structured and state in ("comparison", "rate_only"),
        trace_required=issue == "trace",
        scope_confirmation=bool(cross and (resolution or k in MANUAL or rule and rule["specific"])),
        base_pct=t["base_pct"] if t else None,
        general_pct=law["general_pct"] if law else None,
        preference_pct=pair["preference"] if pair else t["nominal_pct"] if state == "rate_only" else None,
        treaty=t,
        national=n,
        statutory=law,
        archive=historical,
        psr=rule,
        proof=proof,
        pair=pair,
        sources=_sources(t, n, law, rule, proof, historical) + (resolution["sources"] if resolution else []),
        declaration_selected=False,
    )


def stage(terms):
    if p := terms["pair"]:
        return terms["status"], Decimal(str(p["normal"])), Decimal(str(p["preference"])), terms["period"]
    if terms["status"] == "rate_only":
        return "rate_only", None, Decimal(str(terms["preference_pct"])), terms["period"]
    return terms["status"], None, None, None


def check(terms):
    t = terms["treaty"]
    rule = terms["psr"]
    if not (terms["cross_checked"] and t and rule):
        return None
    return dict(
        code=terms["code"],
        label=terms["label"],
        rule_verified=rule["structured"],
        staging_verified=t["nominal_pct"] is not None or t["category"] == "X",
        method="Annex 2B, Customs Tariff Order §23ו, Schedule 19 and Annex 3A",
        edition=data.version("IL"),
        stage_note=f"Annex 2B p. {t['page']} · {t['category']}. Israel Customs §23ו · Schedule 19. National tariff observed {LAST}.",
        rule_note=f"Annex 3A · {rule['key']} · p. {rule['page']}. {rule['rule']}.",
    )


def illustration(terms, value):
    pair = terms["pair"]
    if terms["status"] != "comparison" or not pair:
        return None
    return rates.comparison(value, Decimal(str(pair["normal"])), Decimal(str(pair["preference"])))


ADVICE = {
    "before_entry": (
        "The CEPA began on 1 April 2023. The printed 2022 date is not its commencement.",
        "بدأ تطبيق الاتفاقية في 1 أبريل 2023. تاريخ 2022 المطبوع لا يحدّد النفاذ.",
    ),
    "projection": (
        "Signed schedule only. Verify classification, the ordinary tariff, lower rates and measures for the shipment date.",
        "المعروض جدول الاتفاقية فقط. تحقق من التصنيف والرسم العادي والنسب الأقل والتدابير السارية يوم الشحن.",
    ),
    "exclusion": (
        "Annex 2B marks X. Check the ordinary treatment and other relief separately.",
        "يستثني الملحق 2B هذا البند بالرمز X. تحقق من المعاملة العادية وأي إعفاءات أخرى بصورة مستقلة.",
    ),
    "quota": (
        "Verify the bilateral quota, licence, remaining allocation and excess rate. No quantity is reserved.",
        "تحقق من الحصة الثنائية والترخيص والرصيد المتاح والرسم خارج الحصة. لم تُحجز أي كمية.",
    ),
    "wto_quota": (
        "A WTO quota is marked. Distinguish it from any CEPA quota and check the licence, balance and excess rate before comparing.",
        "توجد إشارة إلى حصة منظمة التجارة العالمية. ميّزها عن أي حصة للاتفاقية وتحقق من الترخيص والرصيد والرسم خارج الحصة قبل المقارنة.",
    ),
    "other_pool": (
        "The domestic amount spans several rows. Check the group quota and any separate percentage reduction. No allocation is assumed.",
        "تشمل الكمية الوطنية عدة صفوف. تحقّق من حصة المجموعة وأي تخفيض مستقل. لا توجد حصة مفترضة.",
    ),
    "not_in_edition": (
        "The signed identifier is absent from the observed classifications. Confirm the code in force on the requested day.",
        "الرمز الموقّع غير موجود في التصنيفات المرصودة. تحقّق من الرمز النافذ في اليوم المطلوب.",
    ),
    "no_annex_link": (
        "The national identifier has no exact signed row. Confirm the conversion, product scope and treatment with Customs.",
        "لا يقابل هذا الرمز الوطني صف مطابق في الاتفاقية. أكّد التحويل ونطاق المنتج والمعاملة مع الجمارك.",
    ),
    "food_code": (
        "The annex and Gazette disagree at 21069095. Check Gazette 2143 and the current classification before use.",
        "يختلف الملحق والجريدة الرسمية عند 21069095. راجع العدد 2143 والتصنيف الجاري قبل الاستخدام.",
    ),
    "dates": (
        "Separate Medjool from other dates and check the temporary provisions and the current subdivision.",
        "ميّز تمر المجهول عن بقية التمور وتحقق من الأحكام المؤقتة والتقسيم الحالي.",
    ),
    "truncated": (
        "The printed valve exception ends mid-sentence on page 332. Obtain its complete scope before pricing.",
        "ينقطع نص استثناء الصمامات في الصفحة 332. تحقّق من نطاقه الكامل قبل التسعير.",
    ),
    "unlabelled_base": (
        "The printed base has no percentage sign. Confirm the unit before calculating.",
        "لا تتضمن النسبة الأساسية المطبوعة علامة مئوية. تحقّق من الوحدة قبل الحساب.",
    ),
    "unreadable_glyph": (
        "A temperature condition is unclear. Check the original classification with Customs.",
        "يوجد شرط حرارة غير واضح. راجع التصنيف الأصلي مع الجمارك.",
    ),
    "column_disagreement": (
        "English and Hebrew duty cells diverge. Obtain the controlling rate and any monetary limit.",
        "تختلف خليتا الرسم بالعبرية والإنجليزية. تحقّق من النسبة المعتمدة وأي حد نقدي.",
    ),
    "wto_blank": (
        "The WTO quota field is blank. Confirm the applicable column with Customs.",
        "خانة حصة منظمة التجارة العالمية فارغة. تحقّق من العمود المنطبق لدى الجمارك.",
    ),
    "caption": (
        "Product wording differs. Compare the full national and signed descriptions before relying on the code.",
        "يختلف وصف المنتج. قارن النص الوطني ونص الاتفاقية كاملين قبل اعتماد الرمز.",
    ),
    "branch": (
        "The classifications under this heading changed. Confirm the national subdivision and any transferred scope.",
        "تغيّرت التصنيفات تحت هذا البند. أكّد التقسيم الوطني وأي انتقال في نطاق السلع.",
    ),
    "parent": (
        "A broader heading differs or is incomplete. Verify its full scope, including exclusions.",
        "يوجد اختلاف أو نقص في نص البند الأوسع. تحقّق من نطاقه الكامل بما فيه الاستثناءات.",
    ),
    "residual": (
        "Check all competing subdivisions before using this residual description.",
        "تحقّق من جميع التقسيمات الأخرى قبل استخدام هذا الوصف المتبقي.",
    ),
    "specific": (
        "Review the currency, quantities and any minimum or ceiling on the signed and national duties.",
        "راجع العملة والكميات وأي حد أدنى أو أقصى في رسم الاتفاقية والرسم الوطني.",
    ),
    "stage": (
        "Confirm the signed stage and domestic list with Customs before calculation.",
        "أكّد مرحلة التخفيض والقائمة الوطنية مع الجمارك قبل الحساب.",
    ),
    "ceiling": (
        "The national discount and signed ceiling need reconciliation. Check the exact rate and rounding.",
        "يلزم التوفيق بين التخفيض الوطني وسقف الاتفاقية. تحقّق من النسبة الدقيقة والتقريب.",
    ),
    "no_rule": (
        "Find the applicable origin provision before pricing.",
        "حدّد قاعدة المنشأ المنطبقة قبل التسعير.",
    ),
    "exception_scope": (
        "Confirm whether the product fits the named exception before applying either rule.",
        "أكّد شمول المنتج بالاستثناء المسمى قبل تطبيق أي قاعدة.",
    ),
    "assembly": (
        "A chapter change alone is insufficient. Verify cutting and sewing or other assembly in the parties.",
        "تغيير الفصل وحده لا يكفي. أثبت القص والخياطة أو التجميع بطريقة أخرى لدى أحد الطرفين أو كليهما.",
    ),
    "trace": (
        "Document every relevant input and the qualifying lots before comparing duty.",
        "وثق جميع المدخلات المعنية والدفعات المؤهلة قبل مقارنة الرسوم.",
    ),
}


def guidance(terms):
    issue = terms["issue"]
    if issue:
        msg = list(ADVICE[issue])
        if issue in ("assembly", "trace", "exception_scope"):
            msg = [f"{brief}. {step}" for brief, step in zip(terms["psr"]["summary"], msg)]
        if issue == "exclusion" and terms["controls"]:
            msg = [f"{x} {y}" for x, y in zip(msg, ADVICE[terms["controls"][0]])]
    elif terms["general_pct"] == 0:
        msg = [
            "Ordinary duty is already zero. There is no customs duty saving. Check purchase tax, VAT and import requirements separately.",
            "الرسم العادي صفر بالفعل، فلا وفر في الرسوم الجمركية. تحقّق بصورة منفصلة من ضريبة الشراء وضريبة القيمة المضافة ومتطلبات الاستيراد.",
        ]
    else:
        msg = [
            "Conditional discount under §23ו. Verify classification, production, documentation, safeguards, purchase tax and other charges.",
            "التخفيض مشروط وفق المادة 23و. أكّد التصنيف والإنتاج والمستندات وتدابير الوقاية وضريبة الشراء والرسوم الأخرى.",
        ]
    if terms["status"] in ("comparison", "rate_only") and terms["scope_confirmation"]:
        if terms.get("scope_review"):
            msg = [x + " " + y for x, y in zip(msg, terms["scope_review"]["reason"])]
        msg[0] += " Confirm the exact product scope."
        msg[1] += " أكّد نطاق المنتج بدقة."
    if terms["date_in_scope"] and terms["status"] == "comparison":
        msg[0] += f" Tariff checked for {LAST}."
        msg[1] += f" تاريخ التحقق من التعرفة {LAST}."
    elif not terms["date_in_scope"] and issue not in ("before_entry", "projection"):
        msg[0] += f" The ordinary tariff is evidenced only for {LAST}."
        msg[1] += f" يتوفر دليل الرسم العادي ليوم {LAST} فقط."
    return msg


@lru_cache(maxsize=1)
def _counts():
    states = Counter()
    issues = Counter()
    rules = Counter()
    ordinary = Counter()
    zero = trial = 0
    for code, row in _book().items():
        terms = detail(code, LAST)
        states[terms["status"]] += 1
        issues.update(terms["controls"])
        if row[2]:
            ordinary[terms["statutory"]["kind"]] += 1
        if row[1]:
            rules[terms["psr"]["kind"]] += 1
        pair = terms["pair"]
        if pair and pair["normal"] == pair["preference"]:
            zero += 1
        trial += int(terms["origin_trial"])
    return dict(
        as_of=REG["observed"],
        entry=REG["entry"],
        items=len(_book()),
        national=sum(ordinary.values()),
        treaty=sum(rules.values()),
        shared_codes=8596,
        original_controls=len(MANUAL),
        comparisons=states["comparison"],
        zero_difference=zero,
        origin_trials=trial,
        statuses=dict(states),
        issues=dict(issues),
        rules=dict(rules),
        ordinary=dict(ordinary),
        origin_rows=len(REG["rules"]),
        lists=2484,
        archive_digits=144,
        amendments=len(REG["changes"]),
    )


def coverage():
    return deepcopy(_counts())
