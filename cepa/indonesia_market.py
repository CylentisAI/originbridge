"""Join Indonesia's evidence without treating a general formula as a product rule."""
from __future__ import annotations

from copy import deepcopy
from decimal import Decimal
import re

from cepa import indonesia_customs as customs, indonesia_periods as periods
from cepa import national_data as db


def describe(profile):
    profile["indonesia_coverage"].update(periods.coverage())
    profile["period_reading_sha256"] = periods.READING
    if not (customs.pins() | periods.pins()).items() <= profile["supplements"].items():
        raise RuntimeError("Incomplete Indonesian market edition")


def attach(terms, when):
    witness = periods.detail(terms["code"], when)
    if (
        not witness
        or witness["serial"] != str(terms["serial"])
        or witness["page"] != terms["sources"][0]["page"]
    ):
        raise RuntimeError("Indonesian printed identity differs from the import register")
    terms["periods"] = witness
    terms["initial_control"] = terms["code"] in db.ID_STAGING["lines"]
    comparison = terms["law"]["comparison"]
    if comparison["available"] and not (
        witness["kind"] == "ordinary"
        and witness["confirmed"]
        and witness["unresolved"] == 0
        and Decimal(witness["observed"].removesuffix("%")) == Decimal(comparison["printed"])
    ):
        raise RuntimeError("Indonesian tariff operands have not been corroborated")


def item(code, when, label):
    witness = periods.detail(code, when)
    if not witness:
        raise RuntimeError("Missing signed Indonesian period")
    return {"serial": int(witness["serial"]), "period_checked": True, "label": label or customs.label(code)}


def guidance(terms):
    law = terms["law"]
    if terms["kind"] == "ordinary":
        if law["comparison"]["status"] == "outside_edition":
            return [
                "The selected year is a published schedule column only. Obtain a dated Customs check.",
                "السنة المختارة عمود من الجدول المنشور فقط. اطلب تحققاً مؤرخاً من الجمارك.",
            ]
        if law["classification"]["customs_match"] in {"missing", "context"}:
            return [
                "The Customs chapter copy is incomplete. Ask the importer to confirm the signed item and description.",
                "نسخة الفصل الجمركي غير مكتملة. اطلب من المستورد تأكيد البند ووصفه في الجدول الموقّع.",
            ]
        if law["ordinary"]["alternatives"]:
            return [
                "Resolve the separate import arrangements below with the importer before estimating duty.",
                "احسم ترتيبات الاستيراد المنفصلة أدناه مع المستورد قبل تقدير الرسم.",
            ]
        if law["comparison"]["status"] in {"specific", "mfn_only"}:
            return [
                "Check the ordinary treatment and any applicable exemption with the importer.",
                "راجع المعاملة العادية وأي إعفاء ينطبق مع المستورد.",
            ]
    return list(customs.guidance(terms))


def sources(terms):
    law = terms["law"]
    # Lead with the printed row and the independently dated ordinary source.
    return [
        terms["sources"][0],
        law["ordinary"]["source"],
        law["general"]["source"],
        *terms["periods"]["sources"],
        *law["sources"],
    ]


def answers(terms):
    law = terms["law"]
    w = terms["periods"]
    if not w["confirmed"]:
        return
    pair = law["comparison"]
    if pair["available"]:
        yield (
            f"PMK 87 · {terms['period']} · ordinary {pair['normal']:g}% vs published {w['observed']}. Basic duty only, subject to origin and any lower ordinary duty.",
            f"PMK 87 · {terms['period']} · الرسم العادي {pair['normal']:g}٪ والمنشور {w['observed']}. الرسم الأساسي فقط بشرط المنشأ ومراعاة أي رسم عادي أقل.",
        )
        if pair["status"] in {"same_rate", "lower_ordinary"}:
            yield pair["reason"]
    elif terms["kind"] == "ordinary":
        yield (
            f"PMK 87 · {terms['period']} · {w['observed']} printed. No duty comparison.",
            f"PMK 87 · {terms['period']} · المطبوع {w['observed']}. لا توجد مقارنة للرسوم.",
        )
    if terms["kind"] == "ordinary":
        sample = (
            ("Original control line", "بند العينة الأصلية")
            if terms["initial_control"]
            else ("Additional signed line", "بند إضافي من الجدول الموقّع")
        )
        yield (
            sample[0] + " · All 11 printed periods matched. The product rule remains unconfirmed.",
            sample[1] + " · تطابقت الفترات المطبوعة الإحدى عشرة. لا تزال قاعدة المنتج غير مؤكدة.",
        )
    for check in law["ordinary"]["checks"]:
        yield check["summary"]


def _terms(reading):
    terms = reading.get("indonesia")
    if (
        not terms
        or not reading.get("exact")
        or not terms["periods"]["confirmed"]
        or terms["periods"]["unresolved"]
        or not terms["law"]["general"]["available"]
    ):
        return None
    return terms


def _menu(terms):
    law = terms["law"]
    return {
        **deepcopy(law["general"]),
        "control": law["control"],
        "article": "PMK 88 · 4",
        "illustration_only": True,
        "origin_verified": False,
        "use_for_pricing": False,
    }


def explore(view, value):
    """Attach private values solely to an explicit explorer response."""
    terms = _terms(view["national"])
    if not terms:
        return
    view["general_terms"] = _menu(terms)
    if value is not None and terms["law"]["comparison"]["available"]:
        trial = customs.trial(terms, {"customs_value_aed": value})
        view["general_illustration"] = {
            **trial["duty"],
            "control": trial["control"],
            "eligibility_determined": False,
            "origin_verified": False,
            "use_for_pricing": False,
            "effective_pct_for_case": None,
        }


def evaluate(reading, inputs):
    terms = _terms(reading)
    if not terms:
        raise ValueError(
            "Choose a signed Indonesian item and a registration date from 1 September 2023 to 29 December 2026."
        )
    if (
        not isinstance(inputs, dict)
        or not {"basis", "price_aed", "vnm_aed"} <= set(inputs)
        or set(inputs) - {"basis", "price_aed", "vnm_aed", "edition", "all_shifted"}
    ):
        raise ValueError(
            "Use FOB or EXW, price and non-originating value. Declare any heading change separately. No tolerance is assumed."
        )
    trial = customs.trial(terms, inputs)
    return {
        **trial,
        "terms": _menu(terms),
        "scope": "general_only",
        "eligibility_determined": False,
        "assumptions_only": True,
        "shipment_changed": False,
    }


_SHIFT = re.compile(r"\s+(?:cth|تغير البند|تغيّر البند)\s+(yes|no|نعم|لا)$")
_JOURNAL = (
    "Saved in exporter chat only. No shipment fields, buyer drafts or supplier requests changed.",
    "حُفظت في محادثة المصدّر فقط. لم تتغير حقول الشحنة أو مسودات المشتري أو طلبات الموردين.",
)


def duty_message(reading, amount):
    """A customs-value request is independent of the price in a content test."""
    terms = reading.get("indonesia")
    meta = {"tariff": reading["link"]}
    if not terms:
        return "market_detail", tuple(reading["next"]), meta
    meta["sources"] = [
        {"kind": "national", "url": s["url"], "label": s["title"]} for s in terms["law"]["sources"]
    ]
    period = terms["periods"]
    pair = terms["law"]["comparison"]
    head = f"UAE-ID · {terms['code']} · {terms['date']} · PMK 87"
    if not _terms(reading) or not pair["available"]:
        reason = pair["reason"]
        return (
            "market_detail",
            (
                f"{head}\nNo AED comparison. {reason[0]}\n{reading['next'][0]}",
                f"{head}\nلا تتوفر مقارنة بالدرهم. {reason[1]}\n{reading['next'][1]}",
            ),
            meta,
        )
    view = {"national": reading}
    try:
        explore(view, amount)
    except ValueError as e:
        return (
            "market_detail",
            (str(e), "أدخل قيمة جمركية موجبة بالدرهم تقل عن تريليون بمنزلتين عشريتين كحد أقصى."),
            meta,
        )
    d = view["general_illustration"]
    en = [
        head,
        f"Ordinary {pair['normal']:g}% · AED {d['normal_aed']:,.2f}. Published {period['observed']}.",
        f"Lower amount if eligible AED {d['lower_aed']:,.2f} · difference AED {d['difference_aed']:,.2f}.",
        pair["reason"][0],
    ]
    ar = [
        head,
        f"العادي {pair['normal']:g}٪ · {d['normal_aed']:,.2f} درهم. المنشور {period['observed']}.",
        f"المبلغ الأقل عند التأهل {d['lower_aed']:,.2f} درهم · الفرق {d['difference_aed']:,.2f} درهم.",
        pair["reason"][1],
    ]
    for check in terms["law"]["ordinary"]["checks"]:
        en.append(check["summary"][0])
        ar.append(check["summary"][1])
    en.append(
        "Illustration only. Product rule unconfirmed. Excludes other charges and currency adjustments. "
        + _JOURNAL[0]
    )
    ar.append("مثال فقط. قاعدة المنتج غير مؤكدة. تُستبعد الرسوم الأخرى وتسويات العملة. " + _JOURNAL[1])
    return "market_detail", ("\n".join(en), "\n".join(ar)), meta


def message(body, trial_pattern):
    """Only labelled amounts. Never infer a declared four-digit change from value."""
    from cepa import national, schedules

    use = (
        "For Indonesia use a general illustration only. Give a price basis and AED values. CTH yes or no is optional. No shift allowance. Example\nOrigin test ID 18069010 2026-12-29 FOB 100000 VNM 60000 CTH yes",
        "لإندونيسيا مثال عام فقط. أدخل أساس السعر والقيم بالدرهم. التصريح بتغيّر البند اختياري ولا نفترض أي سماح. مثال\nاختبار المنشأ ID 18069010 2026-12-29 FOB 100000 مواد غير منشأة 60000 تغير البند نعم",
    )
    body = body.replace("٬", ",").replace("٫", ".")
    suffix = _SHIFT.search(body)
    part = body[: suffix.start()] if suffix else body
    match = trial_pattern.fullmatch(part)
    if not match or any(match[k] for k in ("failed", "exw", "same", "total", "parts", "grams", "miss")):
        return "market_detail", use, {}
    try:
        when = schedules.calendar_day(match["on"])
        reading = national.reading("UAE-ID", match["hs"], when)
    except ValueError:
        return "market_detail", use, {}
    terms = _terms(reading)
    meta = {"tariff": reading["link"]}
    if not terms:
        return (
            "market_detail",
            (
                "General illustration unavailable. Confirm the eight-digit item and registration date. "
                + reading["next"][0],
                "المثال العام غير متاح. راجع رمز البند من ثمانية أرقام وتاريخ التسجيل. " + reading["next"][1],
            ),
            meta,
        )
    basis = "FOB" if match["basis"] == "fob" else "EXW"
    inputs = {
        "basis": basis,
        "price_aed": match["price"].replace(",", ""),
        "vnm_aed": match["vnm"].replace(",", ""),
    }
    if suffix:
        inputs["all_shifted"] = suffix[1] in {"yes", "نعم"}
    try:
        trial = evaluate(reading, inputs)
    except ValueError as e:
        return (
            "market_detail",
            (str(e), "راجع أساس السعر وقيم المواد بالدرهم. لا تتجاوز قيمة المواد سعر المنتج."),
            meta,
        )
    c = trial["content"]
    head = f"UAE-ID · {terms['code']} · {terms['date']} · PMK 88 art. 4 · {basis}"
    en = [
        head,
        f"General content {c['displayed_pct']}% vs {c['required_pct']}% · non-originating limit AED {c['limit_aed']:,.2f}.",
    ]
    ar = [
        head,
        f"المحتوى العام {c['displayed_pct']}٪ مقابل {c['required_pct']}٪ · حدّ المواد غير المنشئة {c['limit_aed']:,.2f} درهم.",
    ]
    if c["within"]:
        en.append(f"Within this limit · room AED {c['room_aed']:,.2f}.")
        ar.append(f"ضمن الحد · هامش {c['room_aed']:,.2f} درهم.")
    else:
        en.append(f"Over by AED {c['excess_aed']:,.2f}.")
        ar.append(f"تجاوز بقيمة {c['excess_aed']:,.2f} درهم.")
    if shift := trial["shift"]:
        en.append(
            "Four-digit change for every non-originating input, as declared · "
            + ("yes" if shift["within"] else "no")
            + ". No tolerance."
        )
        ar.append(
            "تغيّر البند من أربعة أرقام لكل مدخل غير منشئ حسب التصريح · "
            + ("نعم" if shift["within"] else "لا")
            + ". لا سماح."
        )
    en.append(
        "Illustration only. The product rule is unconfirmed. Check the CIF basis, processing and proof. "
        + _JOURNAL[0]
    )
    ar.append("مثال فقط. قاعدة المنتج غير مؤكدة. تحقق من أساس CIF والتصنيع والإثبات. " + _JOURNAL[1])
    meta["sources"] = [
        {"kind": "national", "url": s["url"], "label": s["title"]} for s in trial["terms"]["sources"]
    ]
    return "market_detail", ("\n".join(en), "\n".join(ar)), meta
