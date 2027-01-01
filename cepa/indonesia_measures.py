"""Dated Indonesian BMTP checks. A code match never assigns a safeguard or an exemption."""
from __future__ import annotations

from collections import defaultdict
from copy import deepcopy
from datetime import date
from functools import lru_cache
import re

from cepa import national_data as db

FILE = "id-law-measures.json"
DIGEST = "de333c4b0e270a6825c200883ee648accf9f1836b29c04e0a9edf5caa81010e9"
REGISTRY = "1f2367ba3576072ad9782f3b5991dfd445c408a519e0a7e83dee8e37c2a4f7fd"
CHECKED = "2026-12-29"


@lru_cache(maxsize=1)
def _edition():
    data = db.checked(FILE, DIGEST)
    if (
        db.MANIFEST["checks"].get(FILE) != DIGEST
        or data["schema"] != 1
        or data["direction"] != "AE to ID"
        or data["checked"] != CHECKED
        or data["ordinary_sha256"] != db.MANIFEST["checks"].get("id-law-v1.json.gz")
        or data["registry_sha256"] != REGISTRY
        or len(data["sources"]) != 44
        or len(data["orders"]) != 21
        or len(data["tables"]) != 17
    ):
        raise RuntimeError("Mismatched Indonesian safeguard evidence")
    codes = {r[0] for r in db._rows("ID") if r[-1] != "locator"}
    orders = {int(k): v for k, v in data["orders"].items()}
    by_code = defaultdict(list)
    for key, rows in data["tables"].items():
        n = int(key)
        order = orders[n]
        for code, row in rows.items():
            if (
                code not in codes
                or len(row) != 8
                or len(row[-1]) != order["years"]
                or row[-2] not in {"tonne", "kg", "m", "m2", "piece", "pct"}
                or not all(re.fullmatch(r"\d{1,3}(?:\.\d{3})*(?:,\d{1,3})?", r) for r in row[-1])
                or not isinstance(row[3], bool)
                or not isinstance(row[5], bool)
                or row[5]
                and not order["ae_item"]
                or not order["publication"] <= order["start"] < order["end"]
            ):
                raise RuntimeError("Unbound Indonesian safeguard row")
            by_code[code].append((n, row))
    if len(by_code) != 373 or sum(map(len, by_code.values())) != 460:
        raise RuntimeError("Incomplete Indonesian safeguards")
    for sequence in by_code.values():
        sequence.sort(key=lambda x: orders[x[0]]["start"])
        if any(
            orders[left[0]]["end"] >= orders[right[0]]["start"] for left, right in zip(sequence, sequence[1:])
        ):
            raise RuntimeError("Incompatible Indonesian safeguard periods")
    return orders, dict(by_code), data["sources"]


def references():
    return deepcopy(list(_edition()[2].values()))


def coverage():
    orders, rows, _ = _edition()
    in_period = [n for n, v in orders.items() if v["start"] <= CHECKED <= v.get("end", "")]
    return {
        "safeguard_instruments": len(orders),
        "safeguard_schedules": sum("end" in v for v in orders.values()),
        "safeguard_codes": len(rows),
        "safeguard_period_codes": sum(n in in_period for matches in rows.values() for n, _ in matches),
        "safeguard_date_holds": sum(n == 8 for matches in rows.values() for n, _ in matches),
    }


def _reference(key, page=None):
    source = _edition()[2][key]
    if page is not None and not source["pages"][0] <= page <= source["pages"][1]:
        raise RuntimeError("Invalid Indonesian safeguard page")
    return {
        "title": source["title"],
        "sha256": source["sha256"],
        "page": page,
        "url": source["url"] + (f"#page={page}" if page else ""),
    }


def _citations(n, row, when):
    orders = _edition()[0]
    order = orders[n]
    evidence = []

    def cite(number, *selected):
        item = orders[number]
        for page in dict.fromkeys([*selected, *item["articles"], item["publication_page"]]):
            evidence.append(_reference(item["document"], page))
        evidence.append(_reference(item["record"]))

    scope, rates = row[:2]
    # Amendments can change the scope or country proof without renewing the rate term.
    if n == 10:
        cite(33, scope)
        cite(10, rates, *([order["ae_page"]] if when < orders[74]["start"] else []))
        if when >= orders[74]["start"]:
            cite(74, orders[74]["ae_page"])
    elif n == 157:
        cite(35, scope)
        cite(157, rates, order["ae_page"])
    elif n == 142:
        cite(38, scope)
        cite(142, 7, order["ae_page"])
    else:
        cite(n, scope, rates, *([order["ae_page"]] if order["ae_page"] else []))
    if n == 8:
        evidence.append(_reference("wool0.html"))
    if n == 75 and when >= "2026-06-22":
        evidence.append(_reference("evap.html"))
    return evidence


_CARPETS = ("carpets and textile floor coverings", "السجاد وأغطية الأرضيات النسيجية")
_PAPER = (
    "cigarette paper or non-porous filter wrap (CORESTA ≤12 cm³/min/cm² for the wrap)",
    "ورق السجائر أو غلاف المرشح غير المسامي (نفاذية الغلاف حسب CORESTA حتى 12 سم³/دقيقة/سم²)",
)
_FURNISHING = (
    "curtains, blinds, bed valances and listed furnishings",
    "الستائر والحجابات وحواشي الأسرّة والمفروشات المدرجة",
)
_YARN = (
    "synthetic or artificial staple-fibre yarn other than sewing thread",
    "غزل الألياف القصيرة التركيبية أو الاصطناعية عدا خيط الخياطة",
)
_EPS = ("expansible polystyrene beads", "حبيبات البوليسترين القابل للتمدد")
_COTTON = ("woven cotton fabrics", "أقمشة القطن المنسوجة")
_SCOPE = {
    10: _CARPETS,
    49: _CARPETS,
    157: _PAPER,
    151: _PAPER,
    45: _FURNISHING,
    36: _FURNISHING,
    46: _YARN,
    37: _YARN,
    174: _EPS,
    29: _EPS,
    98: _COTTON,
    142: ("apparel and accessories", "الملابس ولوازمها"),
    75: (
        "roll-bond and fin evaporators for refrigeration or freezing",
        "مبخرات التبريد أو التجميد الملتحمة بالدرفلة أو ذات الزعانف",
    ),
    8: (
        "slag or rock wool in bulk, sheets, slabs, boards, rolls or blankets",
        "صوف الخبث أو الصوف الصخري السائب أو في صفائح أو ألواح أو لفائف أو بطانيات",
    ),
    67: ("cotton yarn", "الغزل القطني"),
}
_FABRICS = {
    "A": _COTTON,
    "B": ("woven synthetic or artificial filament fabrics", "أقمشة الخيوط المستمرة التركيبية أو الاصطناعية"),
    "C": (
        "woven synthetic or artificial staple-fibre fabrics",
        "أقمشة الألياف القصيرة التركيبية أو الاصطناعية",
    ),
    "D": ("tulle, net, lace and embroidery", "التل والشباك والدانتيل والتطريز"),
    "E": ("knitted or crocheted fabrics", "الأقمشة المحبوكة أو المصنرة"),
}
_SPECIAL = {
    "54071020": (
        "tyre fabric or conveyor duck, excluding unbleached fabric",
        "قماش الإطارات أو أحزمة النقل عدا غير المبيّض",
    ),
    "39219070": (
        "woven PE strip core coated on both sides with non-cellular PE film, in sheets or rolls",
        "شرائح بولي إيثيلين منسوجة مكسوة من الجانبين بغشاء مماثل غير خلوي، صفائح أو لفائف",
    ),
    "39269099": (
        "finished PE tarpaulin with a coated woven core and eyelets, with or without cords. Check Article 2(b)",
        "مشمع بولي إيثيلين مُجهّز بنسيج مكسو وحلقات تعليق، بحبال أو بدونها. راجع المادة 2(ب)",
    ),
}
_UNITS = {
    "kg": ("kg", "كغ"),
    "m": ("m", "م"),
    "m2": ("m²", "م²"),
    "tonne": ("t", "طن"),
    "piece": ("piece", "قطعة"),
}


def _scope(n, code, segment):
    if n == 97 or code == "54071020":
        return _SPECIAL[code]
    return _FABRICS[segment] if n == 48 else _SCOPE[n]


def _amount(raw, unit):
    # Localise separators for the summaries only. Retain the printed strings
    # in raw and annual. No numerical operation is performed on these figures.
    raw = raw.translate(str.maketrans(".,", ",."))
    if unit == "pct":
        return raw + "%", raw + "٪"
    en, ar = _UNITS[unit]
    return f"IDR {raw}/{en}", f"{raw} روبية إندونيسية/{ar}"


def _summary(n, scope, item):
    order = item["order"]
    end = item["until"]
    start = item["from"]
    state = item["state"]
    if state == "closed":
        return [
            f"{order} · The published safeguard term for {scope[0]} ended {end}. Check any replacement. No charge carried forward.",
            f"{order} · انتهت مدة تدبير الحماية المنشورة بشأن {scope[1]} في {end}. راجع أي إجراء بديل. لم يُرحّل أي رسم.",
        ]
    if state == "date_review":
        return [
            f"{order} · Check {scope[0]}. Article 10 specifies ten working days after publication on 2025-02-10. JDIH lists {start}, but the Customs directory predates publication. Confirm the start and annual period before using a charge or a UAE exception.",
            f"{order} · راجع {scope[1]}. تحدد المادة 10 عشرة أيام عمل بعد النشر في 2025-02-10. يذكر سجل الوزارة {start} بينما يسبق تاريخ دليل الجمارك النشر. ثبّت تاريخ السريان والفترة السنوية قبل اعتماد أي رسم أو استثناء للإمارات.",
        ]
    if state == "future":
        when = (
            f"Scheduled {start} to {end}. Recheck before entry.",
            f"الفترة المعلنة من {start} إلى {end}. أعد التحقق قبل الدخول.",
        )
    elif state == "recheck":
        when = (
            f"Published dates {start} to {end}. Check later changes before use.",
            f"التواريخ المنشورة من {start} إلى {end}. راجع أي تعديل لاحق قبل الاستخدام.",
        )
    else:
        en, ar = _amount(item["raw"], item["unit"])
        when = (
            f"Year {item['period']} lists {en} in addition to basic duty.",
            f"ورد في السنة {item['period']} مبلغ {ar} إضافةً للرسم الأساسي.",
        )
    if item["ae_treatment"] == "all_countries":
        proof = (
            "All origins are covered. Check product scope and weight.",
            "يشمل التدبير كل المناشئ. راجع مواصفات المنتج ووزنه.",
        )
    elif item["ae_treatment"] == "subject":
        proof = (
            "The UAE exception does not cover this segment. Check product scope and quantity.",
            "لا يشمل استثناء الإمارات هذه الفئة. راجع مواصفات المنتج والكمية.",
        )
    else:
        proof = (
            "A UAE exception requires accepted origin proof. Check transit, procedure and any retroactive verification.",
            "يتطلب الاستثناء الإماراتي إثبات منشأ مقبولاً. راجع مسار الشحن والإجراءات وأي تحقق بأثر رجعي.",
        )
    return [
        f"{order} · Safeguard for {scope[0]}. {when[0]} {proof[0]} No charge or exemption applied.",
        f"{order} · تدبير حماية بشأن {scope[1]}. {when[1]} {proof[1]} لم يُحتسب رسم أو إعفاء.",
    ]


def _read(code, n, row, day):
    orders = _edition()[0]
    order = orders[n]
    _, _, serial, ex, segment, exception, unit, values = row
    country = orders[74] if n == 10 and day >= orders[74]["start"] else order
    period = None
    if n == 8:
        state = "date_review"
    elif day < order["start"]:
        state = "future"
    elif day > order["end"]:
        state = "closed"
    elif day > CHECKED:
        state = "recheck"
    else:
        state = "active"
        start = date.fromisoformat(order["start"])
        when = date.fromisoformat(day)
        period = when.year - start.year + int((when.month, when.day) >= (start.month, start.day))
        if not 1 <= period <= order["years"]:
            raise RuntimeError("Invalid safeguard year")
    scope = _scope(n, code, segment)
    item = {
        "kind": "safeguard",
        "order": f"PMK {n}/{order['publication'][:4]}",
        "published": order["publication"],
        "from": order["start"],
        "until": order["end"],
        "state": state,
        "date_disputed": n == 8,
        "period": period,
        "raw": values[period - 1] if period else None,
        "unit": unit,
        "annual": values[:],
        "ex": ex,
        "segment": segment,
        "serial": serial,
        "scope": list(scope),
        "ae_item": country["ae_item"],
        "ae_treatment": "conditional_exception" if exception else "all_countries" if n == 36 else "subject",
        "effective_pct_for_case": None,
        "granted": False,
        "sources": _citations(n, row, day),
    }
    item["summary"] = _summary(n, scope, item)
    return item


def detail(code, when):
    """Return dated leads, never an assessed charge. Intervals are inclusive."""
    if when < date(2023, 9, 1):
        return []
    orders, index, _ = _edition()
    day = when.isoformat()
    result = []
    for n, row in index.get(code, ()):
        order = orders[n]
        if day < order["publication"]:
            continue
        if day > order["end"] and n != 75:
            continue
        result.append(_read(code, n, row, day))
    return result
