"""One read-only customs-value illustration for the exporter and coverage audit.

A price used to test qualifying content is never an assumed customs value.
No recommendation, shipment, permission, tariff decision or evidence is changed.
"""
from __future__ import annotations

from decimal import Decimal
import re

from cepa import national_data, national_rates, new_zealand, schedules


def amounts(r, value):
    """Select a pair only from the dated source that actually supplied it."""
    c = r.get("comparison") or {}
    iso = r["country"]
    if iso == "ID":
        from cepa import indonesia_market

        view = {"national": r}
        indonesia_market.explore(view, value)
        if figures := view.get("general_illustration"):
            return "general_only", figures
    if r.get("general_comparison_supported") and c.get("general"):
        return "dated_pair", c["general"]
    if (
        iso in national_data.FOUNDATION
        and r.get("comparison_basis") == "dated"
        and c.get("difference_aed") is not None
    ):
        return "dated_pair", c
    if iso == "NZ" and (nz := r.get("nz")):
        if (
            nz["status"] == "snapshot"
            and nz["pair"]
            and r["state"] == "comparison"
            and c.get("difference_aed") is not None
        ):
            return "dated_pair", c
        if published := new_zealand.illustration(nz, value):
            return "printed_pair", published
    if c.get("difference_aed") is not None:
        return "treaty_only", c
    return "withheld", None


_PREFIX = r"(?:value test|duty test|test duty|origin test|test origin|اختبار الرسوم|حساب الرسوم|اختبار المنشأ|اختبار المنشا|حساب المنشأ)"
_CV = r"(?:customs(?: value)?|القيمة الجمركية|قيمة جمركية)"
_USE = (
    "Give one market, full code, import date and assumed customs value in AED. Example\nValue test KH 33049920 2026-12-29 customs AED 100000",
    "أرسل سوقاً واحداً والرمز الكامل وتاريخ الاستيراد وقيمة جمركية مفترضة بالدرهم. مثال\nاختبار الرسوم KH 33049920 2026-12-29 القيمة الجمركية 100000 درهم",
)


def message(body):
    from cepa import national, origin_math, market_chat, indonesia_market

    if not re.match(_PREFIX + r"\b", body):
        return None
    if not re.search(r"\b" + _CV + r"\b", body) and not re.match(
        r"(?:duty test|test duty|اختبار الرسوم|حساب الرسوم)\b", body
    ):
        return None
    m = re.fullmatch(
        _PREFIX
        + r"\s+(?:uae-)?(?P<iso>[a-z]{2}|eaeu)\s+(?:hs\s*)?(?P<hs>[0-9][0-9. -]*?(?:[a-z]|/\s*[0-9])?)"
        + r"\s+(?:on\s+)?(?P<on>[0-9]{4}-[0-9]{2}-[0-9]{2})\s+"
        + _CV
        + r"\s+(?:(?P<unit>aed|درهم)\s*)?(?P<value>"
        + origin_math.AMOUNT
        + r")(?(unit)|(?:\s+(?:aed|درهم))?)",
        body.replace("٬", ",").replace("٫", "."),
    )
    if not m or not (corridor := market_chat._market(m["iso"])):
        return "market_detail", _USE, {}
    try:
        value = Decimal(m["value"].replace(",", ""))
        national_rates.comparison(value, None, Decimal(0))
        on = schedules.calendar_day(m["on"])
        r = national.reading(corridor, m["hs"], on, value=value)
    except ValueError:
        return "market_detail", _USE, {}
    if r["country"] == "ID":
        return indonesia_market.duty_message(r, str(value))
    if r["state"] in {"classification", "pending", "unknown", "collision", "source_warning", "locator"}:
        return market_chat._resolve(corridor, m["hs"], on)
    kind, figures = amounts(r, value)
    # Reuse the exact same source citations and next questions as a tariff
    # lookup. Never retain valuation operands in continuation or link data.
    _, answer, meta = market_chat._resolve(corridor, m["hs"], on)
    title = f"{corridor} · {r['display_code']} · {on}"
    if not figures:
        return (
            "market_detail",
            ("No AED comparison. " + answer[0], "لا تتوفر مقارنة بالدرهم. " + answer[1]),
            meta,
        )
    historic = kind == "treaty_only"
    printed = kind == "printed_pair"
    base = figures["base_aed"]
    preferred = figures["preference_aed"]
    gap = figures["difference_aed"]
    labels = (
        ("Historical reference", "مرجع تاريخي")
        if historic
        else ("Printed normal duty", "الرسم العادي المطبوع")
        if printed
        else ("Ordinary duty", "الرسم العادي")
    )
    warning = (
        (
            "This historical gap cannot establish a current saving. Ask for the applied rate.",
            "لا يثبت هذا الفرق التاريخي وفراً حالياً. اطلب النسبة المطبقة.",
        )
        if historic
        else (
            "Published scenario outside the Customs snapshot. Reconfirm both rates.",
            "مثال من الجدول المنشور خارج تاريخ الرصد الجمركي. أكّد النسبتين.",
        )
        if printed
        else ("Confirm origin and treatment with the importer.", "أكّد المنشأ والمعاملة مع المستورد.")
    )
    en = [
        title,
        f"On AED {value:,.2f} customs value, basic duty only.",
        f"{labels[0]} AED {base:,.2f} · if eligible AED {preferred:,.2f} · difference AED {gap:,.2f}.",
        warning[0],
    ]
    ar = [
        title,
        f"على قيمة جمركية {value:,.2f} درهم، الرسم الأساسي فقط.",
        f"{labels[1]} {base:,.2f} درهم · عند التأهل {preferred:,.2f} درهم · الفرق {gap:,.2f} درهم.",
        warning[1],
    ]
    if r["country"] == "CR" and len(r["code"]) == 10:
        en.append("Confirm the 12-digit filing code.")
        ar.append("أكّد رمز التصريح المكون من 12 رقماً.")
    en.append("Illustration in chat only. Other charges excluded. No shipment changed.")
    ar.append("مثال في المحادثة فقط. تُستبعد الرسوم الأخرى. لم تتغير الشحنة.")
    return "market_detail", ("\n".join(en), "\n".join(ar)), meta
