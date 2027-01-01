"""Indonesian statutory evidence. Private implementation for indonesia_customs.

A general-duty difference and a general material calculation are separate
illustrations. Neither establishes an applicable PSR, decides origin or
authorises using these numbers in a price, case, claim or financial model.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from copy import deepcopy
from datetime import date
from decimal import Decimal, ROUND_FLOOR, ROUND_HALF_UP
from functools import lru_cache
import re

from cepa import indonesia_measures as safeguards, national_data as db


REGISTER = "id-law-sources.json"
DATA = "id-law-v1.json.gz"
CHAPTERS = "id-law-chapters.json"
PINS = {
    REGISTER: "b8be71645da24ed4f7f76b7a0a69fa27b2cf94cf8e8038b6a2f04788f1b25459",
    DATA: "661f9bed723c43e226132fca002f4a4b53432718024713bead0b126533d96a5a",
    safeguards.FILE: safeguards.DIGEST,
    CHAPTERS: "c95e6e89cebacfa5ce6b55d82a1b8191bf972ae17d94b28fb4e4c79f1dc5830c",
}
ENTRY = date(2023, 9, 1)
CHECKED = date(2026, 12, 29)
EV_END = date(2025, 12, 31)
LPG_RECHECK = date(2027, 1, 28)
RESIN_RECHECK = date(2027, 4, 9)
DATES = {
    "pmk26": date(2022, 4, 1),
    "pmk10": date(2024, 2, 15),
    "pmk62": date(2025, 9, 15),
    "pmk50": date(2026, 7, 28),
    "pmk68": date(2026, 10, 9),
    "labels": date(2026, 12, 1),
}
CENT = Decimal("0.01")


def pins():
    if any(db.MANIFEST["checks"].get(k) != v for k, v in PINS.items()):
        raise RuntimeError("Indonesian duty and source editions disagree")
    return dict(PINS)


def _chapter_pages(sources, joined):
    """Verify the fifteen image books without backfilling a missing cell."""
    archive = db.checked(CHAPTERS, PINS[CHAPTERS])
    rows = archive["rows"]
    if (
        archive["direction"] != "AE to ID"
        or archive["schema"] != 1
        or archive["checked"] != CHECKED.isoformat()
        or archive["ordinary_sha256"] != PINS[DATA]
        or archive["registry_sha256"] != PINS[REGISTER]
        or archive["missing"] != {"02109300": [2, 3]}
        or set(rows) != {c for c in joined if c < "16" and c != "02109300"}
        or Counter(v[-1] for v in rows.values()) != {"dual": 1049, "single": 202, "context": 72}
        or rows.get("02109290") != [2, 53, "dual"]
        or rows.get("02109910") != [3, 2, "dual"]
    ):
        raise RuntimeError("Incomplete Indonesian Customs chapter evidence")
    previous = (0, 0, 0)
    for code, (line, _) in joined.items():
        limits = sources["chapter" + code[:2]]["pages"]
        if code[:2] >= "16":
            if not isinstance(line[7], int) or not limits[0] <= line[7] <= limits[1]:
                raise RuntimeError("Missing Indonesian Customs text locator")
            continue
        if line[7] is not None:
            raise RuntimeError("Conflicting Indonesian chapter sources")
        if code in archive["missing"]:
            continue
        page, number, _ = rows[code]
        cell = (int(code[:2]), page, number)
        if not limits[0] <= page <= limits[1] or number < 1 or cell <= previous:
            raise RuntimeError("Invalid Indonesian Customs scan locator")
        previous = cell
    return archive


@lru_cache(maxsize=1)
def _edition():
    """Join only a verified row sequence. Locator leads have no such identity."""
    signatures = pins()
    sources = db.checked(REGISTER, signatures[REGISTER])
    data = db.checked(DATA, signatures[DATA])
    if (
        data["schema"] != 1
        or data["direction"] != "AE to ID"
        or data["checked"] != CHECKED.isoformat()
        or data["starts"] != {k: v.isoformat() for k, v in DATES.items()}
        or data["registry_sha256"] != signatures[REGISTER]
        or data["customs_sha256"] != db.MANIFEST["checks"]["id-customs-v1.json"]
        or data["staging_sha256"] != db.MANIFEST["checks"]["id-staging.json"]
        or data["schedule_sha256"] != db.MANIFEST["markets"]["ID"]["sha256"]
    ):
        raise RuntimeError("Mismatched Indonesian general duty evidence")
    for key, tag in [
        ("pmk26", "bm2022"),
        ("pmk10", "bm2024"),
        ("pmk62", "bm2025"),
        ("pmk50", "pmk50"),
        ("pmk68", "pmk68"),
        ("pmk87", "pmk87"),
        ("pmk88", "pmk88"),
        ("treaty", "treaty"),
    ]:
        if any(sources[key][f] != db.ID_STAGING["sources"][tag][f] for f in ("url", "sha256", "file")):
            raise RuntimeError("Indonesian source edition mismatch")
    codes = [row for row in db._rows("ID") if row[-1] != "locator"]
    if len(data["rows"]) != 11414 or len(codes) != 11414 or len(data["hierarchy"]) != 16726:
        raise RuntimeError("Incomplete Indonesian statutory schedule")
    joined = {}
    for row, schedule in zip(data["rows"], codes):
        code, page, amount, _, _, _, at, _ = row
        if (
            code != schedule[0]
            or code in joined
            or data["hierarchy"][at][1] != code
            or not 230 <= page <= 664
            or not (
                isinstance(amount, str)
                and amount.startswith("Rp. ")
                or isinstance(amount, int)
                and not isinstance(amount, bool)
                and 0 <= amount <= 15000
            )
        ):
            raise RuntimeError("Unbound Indonesian statutory line")
        joined[code] = (row, schedule)
    overlaps = defaultdict(list)
    for serial, (kind, key, pages, amend, headings) in data["special"].items():
        if kind not in {"lpg", "mro", "ship", "chassis"} or not key.startswith("98"):
            raise RuntimeError("Invalid Indonesian Chapter 98 record")
        for code in headings:
            if code not in joined:
                raise RuntimeError("Unknown Chapter 98 cross-reference")
            overlaps[code].append((kind, key, int(serial), pages, amend))
    data["chapter_scans"] = _chapter_pages(sources, joined)
    return data, sources, joined, dict(overlaps)


def references():
    # BTKI links all chapters. Attach the exact chapter to each classification.
    # Avoid duplicating entries in sources.json and id-customs-v1.json.
    return (
        deepcopy(
            [
                item
                for key, item in _edition()[1].items()
                if not key.startswith("chapter")
                and key not in {"pmk87", "pmk88", "pmk50", "pmk68", "pmk68_date"}
            ]
        )
        + safeguards.references()
    )


def coverage():
    data, sources, joined, links = _edition()
    counts = Counter(kind for rows in links.values() for kind in {v[0] for v in rows})
    scans = Counter(r[-1] for r in data["chapter_scans"]["rows"].values())
    return {
        "ordinary_lines": len(joined),
        "ad_valorem_lines": sum(isinstance(row[2], int) for row, _ in joined.values()),
        "specific_lines": sum(isinstance(row[2], str) for row, _ in joined.values()),
        "visual_duty_checks": sum(row[3] for row, _ in joined.values()),
        "nomenclature_lines": len(data["rows"]),
        "customs_chapters": sum(k.startswith("chapter") for k in sources),
        "searchable_customs_matches": sum(row[-1] is not None for row, _ in joined.values()),
        "scanned_customs_matches": scans["dual"] + scans["single"],
        "contextual_customs_pages": scans["context"],
        "customs_gaps": len(data["chapter_scans"]["missing"]),
        "changed_ordinary_lines": len(data["changed_duty"]),
        "general_ev_conditions": len(data["vehicle"]),
        "shipbuilding_cross_references": counts["ship"],
        "aircraft_cross_references": counts["mro"],
        "lpg_cross_references": counts["lpg"],
        "chassis_cross_references": counts["chassis"],
        "mfn_only": sum("MFN" in schedule[4] for _, schedule in joined.values()),
        "numeric_series": sum(bool(s[4]) and "MFN" not in s[4] for _, s in joined.values()),
        "verified_product_rules": 0,
        **safeguards.coverage(),
    }


def _path(code):
    data, _, index, _ = _edition()
    at = index[code][0][6]
    path = []
    while at is not None:
        if not 0 <= at < len(data["hierarchy"]) or len(path) > 6:
            raise RuntimeError("Invalid Indonesian description path")
        at, key, local, en, pages = data["hierarchy"][at]
        path.append({"code": key, "id": local, "en": en, "pages": pages[:]})
    return list(reversed(path))


def label(code):
    """Short navigation label. Full ancestry remains in law.classification."""
    if not isinstance(code, str) or code not in _edition()[2]:
        return None
    _, schedule = _edition()[2][code]
    if record := db.CHECKS["ID"].get((code, schedule[1])):
        return record["label"]
    path = [node["en"].lstrip(" -").rstrip(" :.") for node in _path(code)]
    leaf = path[-1]
    for parent in reversed(path[:-1]):
        if parent in {"Other", "Others", "Parts"}:
            continue
        if leaf in {"Other", "Others", "Parts"} or len(leaf) < 28:
            leaf = parent + " · " + leaf
        break
    return leaf if len(leaf) <= 180 else leaf[:176].rsplit(" ", 1)[0] + " …"


def _source(key, page=None):
    item = _edition()[1][key]
    if page is not None and not item["pages"][0] <= page <= item["pages"][1]:
        raise RuntimeError("Indonesian page outside source")
    return {
        "title": item["title"],
        "url": item["url"] + (f"#page={page}" if page else ""),
        "sha256": item["sha256"],
        "page": page,
    }


def _classification(code, row):
    path = _path(code)
    revised = any(n["code"] in _edition()[0]["revised_labels"] for n in path)
    refs = [_source("labels", p) for p in dict.fromkeys(p for part in path for p in part["pages"])]
    scans = _edition()[0]["chapter_scans"]
    page, number, reading = row[7], None, None
    match = "text"
    summary = [
        "Use the December 2026 descriptions as a guide. Check the complete hierarchy and the wording at registration. Only code and description columns were used from PMK 83.",
        "استخدم أوصاف ديسمبر 2026 للاستدلال. راجع تسلسل البنود كاملاً والنص الساري عند التسجيل. اقتصر استخدام PMK 83 على رموز السلع وأوصافها.",
    ]
    if code in scans["rows"]:
        page, number, reading = scans["rows"][code]
        match = "context" if reading == "context" else "scan"
        if match == "context":
            summary[
                0
            ] += " The Customs scan locates a corresponding description, but some code digits are unclear. Confirm them in the signed schedules."
            summary[
                1
            ] += " يحدد مسح الجمارك موضع الوصف المقابل لكن بعض أرقام الرمز غير واضحة. أكّدها في الجداول الموقعة."
    if code in scans["missing"]:
        match = "missing"
        refs.extend(_source("chapter" + code[:2], p) for p in scans["missing"][code])
        refs.extend(
            [_source("pmk26", row[1]), _source("pmk62", row[4]), _source("pmk87", _edition()[2][code][1][1])]
        )
        summary[
            0
        ] += " The Customs chapter book skips 02109300 between pages 2 and 3. Signed PMK 26 and 87 both include serial 133. Confirm the exact item before use."
        summary[
            1
        ] += " يغيب الرمز 02109300 بين الصفحتين 2 و3 من دليل الجمارك. يرد بالرقم التسلسلي 133 في الجدولين الموقّعين PMK 26 و87. تحقّق من الصنف قبل الاستخدام."
    else:
        refs.append(_source("chapter" + code[:2], page))
    refs.append(_source("pmk50", row[5]))
    if revised:
        refs.extend([_source("pmk62", 6), _source("pmk62", row[4])])
    return {
        "edition": DATES["labels"].isoformat(),
        "pages": path[-1]["pages"][:],
        "path": path,
        "customs_page": page,
        "customs_match": match,
        "customs_row": number,
        "customs_reading": reading,
        "translation_amendment": revised,
        "summary": summary,
        "sources": refs,
    }


_SPECIAL = {
    "mro": (
        "Aircraft maintenance may qualify separately under Chapter 98. Check the listed component, designated service company, validated SKVI and actual use. No selection or entitlement is assumed.",
        "قد تنطبق معاملة منفصلة لصيانة الطائرات بموجب الفصل 98. تحقق من القطعة المدرجة وشركة الصيانة المعتمدة وشهادة SKVI المصدّقة والاستخدام الفعلي. لم يُحدّد بند أو استحقاق.",
    ),
    "ship": (
        "For shipbuilding, check the exact component, the designated shipyard, validated SKVI and use restrictions in Chapter 98. Do not assume the special code applies.",
        "لبناء السفن تحقق من مواصفات القطعة وحوض السفن المعتمد وشهادة SKVI المصدّقة وقيود الاستخدام في الفصل 98. لا تفترض انطباق البند الخاص.",
    ),
    "lpg": (
        "Chapter 98 provides a six-month LPG scheme for qualifying petrochemical feedstock. Check end use, the ministry list and the applicable date. Recheck on 28 January 2027.",
        "يخصص الفصل 98 معاملة لستة أشهر لغاز البترول المسال المؤهل مادةً أولية للبتروكيماويات. راجع الاستخدام وقائمة الوزارة والتاريخ الساري. أعد التحقق في 28 يناير 2027.",
    ),
    "chassis": (
        "Check vehicle assembly, bus chassis specifications and industrial approval before choosing between the standard code and Chapter 98.",
        "راجع حالة تجميع المركبة ومواصفات هيكل الحافلة والموافقة الصناعية قبل الاختيار بين البند العادي والفصل 98.",
    ),
}


def _special_cases(code, when):
    data, _, _, extras = _edition()
    checks = []
    alternatives = []

    def note(key, summary, *refs):
        checks.append({"id": key, "summary": list(summary), "sources": list(refs)})

    if when < DATES["pmk26"]:
        return checks, alternatives
    if code in data["vehicle"] and DATES["pmk10"] <= when <= EV_END:
        current = when >= DATES["pmk62"]
        refs = [_source("pmk10", 3), _source("pmk10_date")]
        if current:
            refs.extend([_source("pmk62", 4), _source("pmk62", 5), _source("pmk62_date")])
        note(
            "ev",
            (
                "A separate zero rate required a qualifying battery vehicle import, investment approval and quota. Article 4A ran through 31 December 2025. Verify the approval against this registration.",
                "اشترط الرسم الصفري المنفصل استيراد مركبة مؤهلة تعمل بالبطارية وموافقة استثمارية وحصة. سرت المادة 4A حتى 31 ديسمبر 2025. تحقّق من الموافقة لهذا التسجيل.",
            ),
            *refs,
        )
        alternatives.append(
            {
                "kind": "ev",
                "code": code,
                "pct": 0,
                "granted": False,
                "from": DATES["pmk10"].isoformat(),
                "until": EV_END.isoformat(),
            }
        )
    for kind, key, serial, pages, amendment in extras.get(code, []):
        added = kind in {"mro", "lpg"}
        if added and when < DATES["pmk50"]:
            continue
        instrument = "pmk50" if added else "pmk26"
        refs = [_source(instrument, p) for p in pages]
        recheck = kind == "lpg" and when >= LPG_RECHECK
        alternatives.append(
            {
                "kind": kind,
                "code": key,
                "serial": serial,
                "sources": refs[:],
                "pct": None if recheck else 0,
                "granted": False,
                "from": DATES[instrument].isoformat(),
                "recheck": LPG_RECHECK.isoformat() if kind == "lpg" else None,
            }
        )
        previous = next((v for v in checks if v["id"] == kind), None)
        if previous:
            previous["sources"].extend(r for r in refs if r not in previous["sources"])
            continue
        if when >= DATES["pmk50"]:
            first = {"mro": 42, "lpg": 43, "ship": 40, "chassis": 37}[kind]
            refs += [_source("pmk50", first), _source("pmk50", first + 1), _source("pmk50_date")]
            if amendment:
                refs.append(_source("pmk50", amendment))
        else:
            first = 227 if kind == "ship" else 223
            refs += [_source("pmk26", first), _source("pmk26", first + 1)]
        if added:
            refs += [_source("pmk50", 3), _source("notice")]
        note(kind, _SPECIAL[kind], *refs)
    if code.startswith(
        (
            "870121",
            "870122",
            "870123",
            "870129",
            "8702",
            "8703",
            "8704",
            "8706",
            "8407",
            "8408",
            "870840",
            "870850",
        )
    ) and not any(v["id"] == "chassis" for v in checks):
        note(
            "vehicle_scope",
            (
                "Incompletely knocked-down vehicles and components have separate provisions. This standard-line comparison assumes they do not apply. Check assembly, classification and approvals.",
                "للمركبات المفككة جزئياً ومكوّناتها أحكام مستقلة. تفترض مقارنة البند العادي عدم انطباقها. راجع التجميع والتصنيف والموافقات.",
            ),
            _source("pmk26", 664),
            _source("pmk26", 665),
            _source("pmk50", 38) if when >= DATES["pmk50"] else _source("pmk26", 224),
        )
    return checks, alternatives


def _ordinary(code, when, row):
    data = _edition()[0]
    _, base_page, base, visual, revised_page, current_page, _, _ = row
    first = DATES["pmk26"]
    start = first
    end = None
    amount = base
    source = _source("pmk26", base_page)
    refs = [source, _source("pmk26", 3), _source("pmk26", 4), _source("pmk26_date")]
    history = [{"from": first.isoformat(), "display": _display(base), "source": source}]
    if code in data["changed_duty"]:
        history.append(
            {
                "from": DATES["pmk62"].isoformat(),
                "display": _display(data["changed_duty"][code]),
                "source": _source("pmk62", revised_page),
            }
        )
        if when >= DATES["pmk62"]:
            start = DATES["pmk62"]
            amount = data["changed_duty"][code]
            source = history[-1]["source"]
        else:
            end = date(2025, 9, 14)
    if when >= DATES["pmk62"]:
        refs.extend([_source("pmk62", revised_page), _source("pmk62", 7), _source("pmk62_date")])
    if when >= DATES["pmk50"]:
        refs.extend([_source("pmk50", current_page), _source("pmk50", 3), _source("pmk50_date")])
    temporary = code in data["temporary"]
    if temporary:
        short = _source("pmk68", 3)
        history.append(
            {
                "from": DATES["pmk68"].isoformat(),
                "display": "0,00%",
                "source": short,
                "recheck": RESIN_RECHECK.isoformat(),
            }
        )
        if when >= DATES["pmk68"]:
            start = DATES["pmk68"]
            end = date(2027, 4, 8)
            source = short
            amount = 0
            refs.extend([short, _source("pmk68_date")])
        else:
            end = date(2026, 10, 8)
    checks, alternatives = _special_cases(code, when)
    measures = safeguards.detail(code, when)
    for i, measure in enumerate(measures):
        checks.append(
            {
                "id": "safeguard" if i == 0 else "safeguard_next",
                "summary": measure["summary"][:],
                "sources": measure["sources"][:],
            }
        )
    if not first <= when <= CHECKED:
        state = "outside_edition"
    elif isinstance(amount, str):
        state = "specific"
    elif temporary and when >= DATES["pmk68"]:
        state = "temporary_zero"
    elif alternatives:
        state = "overlap"
    else:
        state = "statutory"
    return {
        "status": state,
        "display": None if state == "outside_edition" else _display(amount),
        "pct": amount / 100 if state not in {"outside_edition", "specific"} else None,
        "from": start.isoformat(),
        "until": end.isoformat() if end else None,
        "checked": CHECKED.isoformat(),
        "source": source,
        "sources": refs,
        "checks": checks,
        "alternatives": alternatives,
        "measures": measures,
        "history": history,
        "pmk26_reading": "visual" if visual else "three_readings",
        "effective_pct_for_case": None,
    }


def _display(amount):
    if isinstance(amount, str):
        return amount
    return f"{amount//100},{amount%100:02}%"


_REASONS = {
    "conditional": (
        "Illustrative difference in basic duty only. Assumes this standard line, accepted UAE origin and no other relief. Check the product rule and import conditions first.",
        "الفرق التوضيحي يخص الرسم الأساسي فقط ويفترض هذا البند العادي وقبول المنشأ الإماراتي وعدم تطبيق إعفاءات أخرى. راجع قاعدة المنتج وشروط الاستيراد أولاً.",
    ),
    "same_rate": (
        "The two printed rates match. This tariff comparison shows no reduction in basic duty.",
        "الرسمان المطبوعان متساويان. لا تُظهر هذه المقارنة انخفاضاً في الرسم الأساسي.",
    ),
    "lower_ordinary": (
        "The general rate is lower. PMK 87 Article 3(2) retains the lower duty. The agreement adds no reduction here.",
        "الرسم العام أقل. تُبقي المادة 3(2) من PMK 87 الرسم الأدنى. لا تضيف الاتفاقية تخفيضاً هنا.",
    ),
    "quota": (
        "Check the applicable quota terms and certificate. No allocation or effective rate has been assumed.",
        "راجع شروط الحصة والشهادة الواجبة. لا نفترض تخصيصاً أو رسماً مطبقاً.",
    ),
    "split": (
        "Confirm the precise product subentry and use before comparing. No branch has been selected.",
        "حدّد البند الفرعي الدقيق والاستعمال قبل المقارنة. لم يُختر أي فرع.",
    ),
    "specific": (
        "The general charge is per unit and PMK 87 prints MFN. No percentage comparison is available.",
        "الرسم العام لكل وحدة وتنص PMK 87 على معاملة الدولة الأولى بالرعاية. لا تتوفر مقارنة بالنسب المئوية.",
    ),
    "mfn_only": (
        "PMK 87 prints MFN. No numeric concession is shown for the standard line.",
        "تنص PMK 87 على معاملة الدولة الأولى بالرعاية. لم يُنشر تخفيض رقمي للبند العادي.",
    ),
    "overlap": (
        "A separate import scheme may apply. Verify classification, importer approval and end use before comparing.",
        "قد تنطبق معاملة استيراد منفصلة. تحقّق من التصنيف وموافقة المستورد والاستخدام النهائي قبل المقارنة.",
    ),
    "before_entry": (
        "The UAE agreement first applied on 1 September 2023. Confirm the date of import registration.",
        "سرت الاتفاقية مع الإمارات من 1 سبتمبر 2023. تحقق من تاريخ تسجيل الاستيراد.",
    ),
    "outside_edition": (
        "Evidence ends on 29 December 2026. Check the current general duty, exemptions and origin terms for this date.",
        "تنتهي تغطية الأدلة في 29 ديسمبر 2026. تحقّق من الرسم العام والإعفاءات وشروط المنشأ السارية في هذا التاريخ.",
    ),
}
_GUARDS = [
    [
        "Article 4(3) of PMK 88 requires any listed product rule even when a general test is met. Confirm the operative annex for this code and registration date.",
        "تلزم المادة 4(3) من PMK 88 بتطبيق قاعدة المنتج المدرج حتى عند استيفاء اختبار عام. أكّد الملحق الساري للبند وتاريخ التسجيل.",
    ],
    [
        "Use finished-goods FOB, or the price paid to the final manufacturer at the factory including all materials less refundable internal taxes.",
        "استخدم قيمة FOB للمنتج النهائي أو السعر المدفوع للصانع الأخير عند باب المصنع شاملاً كل المواد بعد طرح الضرائب الداخلية القابلة للاسترداد.",
    ],
    [
        "Use import CIF for non-originating materials. For local purchases verify the earliest price paid or payable and exclude onward domestic transport, insurance and packing. PMK 88 specifies the earliest paid price for undetermined origin. Reconcile any valuation difference first.",
        "استخدم قيمة CIF عند استيراد المواد غير المنشئة. للمشتريات المحلية راجع أول ثمن مدفوع أو مستحق واستبعد النقل الداخلي اللاحق والتأمين والتعبئة. تحدد PMK 88 أول سعر مدفوع عند تعذر تحديد المنشأ. سوِّ أي فرق في التقييم أولاً.",
    ],
    [
        "Check accumulation, intermediates, indirect materials, accessories and packaging. Keep unknown origin in the non-originating total. A heading change must cover every non-originating input. No product-specific tolerance is assumed.",
        "راجع التراكم والمواد الوسيطة وغير المباشرة والملحقات والتعبئة. أدرج مجهول المنشأ ضمن الإجمالي غير المنشئ. يجب أن يتغيّر بند كل مادة غير منشئة. لا نفترض سماحاً خاصاً بالمنتج.",
    ],
    [
        "Confirm processing beyond minimal operations, direct consignment, proof and filing separately. This exercise does not test wholly obtained or exclusively originating goods.",
        "راجع تجاوز العمليات البسيطة والإرسال المباشر والإثبات والتقديم على حدة. لا يختبر هذا التمرين السلع المتحصل عليها كلياً أو المصنوعة حصراً من مواد منشئة.",
    ],
]


def _general(when):
    return {
        "status": "psr_unresolved",
        "available": ENTRY <= when <= CHECKED,
        "basis": {"FOB": 40, "EXW": 35},
        "shift": "CTH",
        "digits": 4,
        "tolerance": None,
        "summary": [
            "Product rule unconfirmed. General alternatives for goods with non-originating inputs are a four-digit heading change for every such input, 40% content on FOB or 35% on ex-works value.",
            "قاعدة المنتج غير مؤكدة. البدائل العامة للسلع ذات المدخلات غير المنشئة هي تغيّر البند من أربعة أرقام لكل مدخل منها، أو محتوى 40٪ من FOB أو 35٪ من قيمة باب المصنع.",
        ],
        "assumptions": deepcopy(_GUARDS),
        "source": _source("pmk88", 8),
        "sources": [_source("pmk88", p) for p in (8, 24, 25, 26, 27, 28)]
        + [_source("treaty", p) for p in (32, 33, 34, 35, 36)],
    }


def _comparison(when, ordinary, schedule):
    _, page, _, _, periods, kind = schedule
    index = min(when.year - ENTRY.year, 10) if when >= ENTRY else None
    printed = periods[index] if periods and index is not None else None
    pref = None if printed in (None, "MFN") else Decimal(printed)
    normal = ordinary["pct"]
    lower = spread = None
    if when < ENTRY:
        status = "before_entry"
    elif when > CHECKED:
        status = "outside_edition"
    elif kind in {"split", "quota"}:
        status = kind
    elif ordinary["status"] in {"specific", "overlap"}:
        status = ordinary["status"]
    elif printed == "MFN":
        status = "mfn_only"
    else:
        if normal is None or pref is None:
            raise RuntimeError("Missing Indonesian comparison operand")
        baseline = Decimal(str(normal))
        lower = min(pref, baseline)
        spread = baseline - lower
        status = "lower_ordinary" if baseline < pref else "same_rate" if baseline == pref else "conditional"
    refs = [_source("pmk87", page)]
    if index is not None:
        refs.extend([_source("pmk87", 3 if index < 6 else 4), _source("pmk87", 5)])
    reason = list(_REASONS[status])
    if ordinary["measures"]:
        reason[0] += " Separate safeguards are excluded from this basic-duty comparison."
        reason[1] += " لا تشمل مقارنة الرسم الأساسي تدابير الحماية المنفصلة."
    return {
        "available": spread is not None,
        "status": status,
        "conditional": True,
        "basic_only": True,
        "safeguards_included": False,
        "normal": normal,
        "preference": float(pref) if pref is not None else None,
        "printed": printed,
        "lower": float(lower) if lower is not None else None,
        "spread_pct": float(spread) if spread is not None else None,
        "reason": reason,
        "sources": refs,
    }


def law(code, when):
    line = _edition()[2].get(code) if isinstance(code, str) else None
    if line is None:
        return None
    row, schedule = line
    ordinary = _ordinary(code, when, row)
    classification = _classification(code, row)
    general = _general(when)
    comparison = _comparison(when, ordinary, schedule)
    sources = []
    for obj in (comparison, ordinary, *ordinary["checks"], classification, general):
        for ref in obj["sources"]:
            if ref not in sources:
                sources.append(ref)
    return {
        "checked": CHECKED.isoformat(),
        "control": db.digest(["ID-trial-1", db.version("ID"), code, when.isoformat()]),
        "code": code,
        "date": when.isoformat(),
        "classification": classification,
        "ordinary": ordinary,
        "comparison": comparison,
        "general": general,
        "sources": sources,
        "use_for_pricing": False,
        "origin_verified": False,
    }


def _money(value, positive=False):
    if not isinstance(value, (float, int, str, Decimal)) or isinstance(value, bool):
        raise ValueError("Enter AED amounts with up to two decimal places.")
    text = str(value)
    if not re.fullmatch(r"(?:0|[1-9][0-9]{0,11})(?:\.[0-9]{1,2})?", text):
        raise ValueError("Enter a non-negative AED amount under 1 trillion, with up to two decimals.")
    amount = Decimal(text)
    if positive and amount == 0:
        raise ValueError("Enter a positive value for this calculation.")
    return amount


def _content(inputs, allowed):
    basis = inputs["basis"]
    if not isinstance(basis, str) or basis not in allowed:
        raise ValueError("Use FOB or EXW for this general illustration.")
    price = _money(inputs["price_aed"], positive=True)
    value = _money(inputs["vnm_aed"])
    if value > price:
        raise ValueError("Reconcile the input value with the selected price before continuing.")
    needed = allowed[basis]
    limit = (price * (100 - needed) / 100).quantize(CENT, rounding=ROUND_FLOOR)
    within = value * 100 <= price * (100 - needed)
    ratio = ((price - value) * 100 / price).quantize(Decimal("0.0001"), rounding=ROUND_FLOOR)
    return {
        "basis": basis,
        "price_aed": float(price),
        "required_pct": needed,
        "displayed_pct": format(ratio, "f"),
        "limit_aed": float(limit),
        "input_aed": float(value),
        "within": within,
        "room_aed": float(max(0, limit - value)),
        "excess_aed": float(max(0, value - limit)),
    }


def _duty(comparison, value):
    base = _money(value, positive=True)
    if not comparison["available"]:
        return None

    # AED illustrations only. Round each side to fils before subtracting
    # so the displayed difference always reconciles. Actual IDR assessment
    # and the customs exchange rate are outside this comparison.
    def charge(key):
        return (base * Decimal(str(comparison[key])) / 100).quantize(CENT, rounding=ROUND_HALF_UP)

    standard = charge("normal")
    lower = charge("lower")
    return {
        "customs_value_aed": float(base),
        "normal_aed": float(standard),
        "lower_aed": float(lower),
        "difference_aed": float(standard - lower),
        "conditional": True,
        "basic_only": True,
        "safeguards_included": False,
        "summary": [
            "AED illustration only. Each side is rounded to fils. Confirm customs value, official exchange rate, IDR rounding and all taxes, remedies and exemptions separately.",
            "مثال بالدرهم فقط. قُرّب كل مبلغ إلى أقرب فلس. راجع القيمة الجمركية وسعر الصرف الرسمي والتقريب بالروبية والضرائب والتدابير التجارية والإعفاءات على حدة.",
        ],
    }


def trial(terms, inputs):
    """Re-read by exact identifier and registration date. Never trust input rates."""
    if not isinstance(terms, dict) or not isinstance(terms.get("law"), dict):
        raise ValueError("Select an exact Indonesian tariff line and import registration date.")
    try:
        when = date.fromisoformat(terms["date"])
    except (KeyError, ValueError, TypeError):
        raise ValueError("Choose the import registration date.") from None
    evidence = law(terms.get("code"), when)
    if not evidence or terms["law"].get("control") != evidence["control"]:
        raise ValueError("Reopen the Indonesian evidence for this date and tariff code.")
    if not evidence["general"]["available"]:
        raise ValueError(
            "Choose a registration date covered by this evidence, 1 September 2023 to 29 December 2026."
        )
    required = {"basis", "price_aed", "vnm_aed"}
    if not isinstance(inputs, dict) or set(inputs) - required - {
        "edition",
        "customs_value_aed",
        "all_shifted",
    }:
        raise ValueError("Provide the value inputs without any rates, approvals or tolerance.")
    if "edition" in inputs and inputs["edition"] != evidence["control"]:
        raise ValueError("The evidence changed. Check the tariff line and date again.")
    supplied = required.intersection(inputs)
    if supplied and supplied != required:
        raise ValueError("Provide the price basis, price and non-originating material value together.")
    if not supplied and not {"customs_value_aed", "all_shifted"}.intersection(inputs):
        raise ValueError("Enter a customs value or a general material test.")
    shift = None
    if "all_shifted" in inputs:
        if not isinstance(inputs["all_shifted"], bool):
            raise ValueError("Confirm whether every non-originating input changed four-digit heading.")
        shift = {"within": inputs["all_shifted"], "basis": "declared", "digits": 4, "tolerance": None}
    result = {
        "illustration_only": True,
        "origin_verified": False,
        "use_for_pricing": False,
        "code": evidence["code"],
        "date": evidence["date"],
        "control": evidence["control"],
        "summary": [
            "General tests and a tariff illustration are separate. Neither establishes origin, eligibility or the actual duty. Confirm the applicable product rule.",
            "الاختبارات العامة ومثال الرسم منفصلان. لا يثبت أيّ منهما المنشأ أو الاستحقاق أو الرسم الفعلي. تأكد من قاعدة المنتج الواجبة.",
        ],
        "content": _content(inputs, evidence["general"]["basis"]) if supplied else None,
        "shift": shift,
        "comparison": evidence["comparison"],
        "measures": evidence["ordinary"]["measures"],
        "effective_pct_for_case": None,
        "duty": _duty(evidence["comparison"], inputs["customs_value_aed"])
        if "customs_value_aed" in inputs
        else None,
    }
    return result
