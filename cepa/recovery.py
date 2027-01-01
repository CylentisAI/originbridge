"""Read-only search for a feasible counteroffer under a time and cost constraint.

Only numbers supported by the exporter's message or current case enter planning.
Each candidate change goes back through the origin, date, document, approval and
pricing checks. A projection cannot contact suppliers or change the case.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
import re

from cepa.duration_text import days_ar, days_en
from cepa.desk import _planning, _WORDS
from cepa.models import ShipmentInput
from cepa.schedules import as_of_today, calendar_day


@dataclass(frozen=True)
class Limits:
    days: int
    reserve: int
    maximum: float | None


_COST = re.compile(
    r"\b(?:maximum|max|cap|limit|budget|up to|at most|no more than|extra|afford|additional|"
    r"spend|pay|(?:وال|ال|لل|بال|ب)?(?:سقف|ميزانية|أقصى|اقصى|إضافية|إضافي|زيادة|حد))\b",
    re.I,
)
_AED = re.compile(
    r"(?:(?:\bAED|\bDHS?)\s*(?=\d)|(?<![\d.,-])(?=\d[\d,.]*\s*(?:k\s*)?(?:AED|DHS?|درهم)))"
    r"(\d{1,3}(?:,\d{3})+|\d{1,12})(\.\d{1,2})?\s*(k\b)?\s*(?:AED|DHS?|درهم)?(?![\d.]|,\d)",
    re.I,
)
_DAYS = re.compile(r"(?<![\w.,-])(\d{1,3})\s*[ -]?\s*(?:calendar\s*)?(?:days?|أيام|ايام|يوم[ًا]*)\b", re.I)
_AMBIGUOUS_CHANGE = re.compile(
    r"\b(?:(?:\d{1,3}|" + "|".join(_WORDS) + r") (?:more|extra|additional|fewer|less) days?|"
    r"(?:another|an extra|an additional|a further) day|يوم (?:زيادة|إضافي|أقل))\b", re.I)
_LOSS = re.compile(
    r"\b(?:lose|lost|losing|give up|gave up|shorten(?:ed)? (?:the |our )?(?:deadline|window) by|"
    r"cut (?:the |our )?(?:window|deadline) by|(?:deadline|window) (?:is |was )?(?:shortened|cut|reduced) by|"
    r"نخسر|خسرنا|فقدنا|نفقد|ضاعت|نقصت المهلة|تقلصت المهلة)\s*(?:another\s*|بـ?\s*)?$", re.I)
_GAIN = re.compile(
    r"\b(?:gain|gained|get another|have another|extend(?:ed)? (?:the |our )?(?:window|deadline) by|"
    r"(?:deadline|window) (?:is |was )?extended by|كسبنا|نكسب|زادت المهلة|مددنا المهلة)\s*(?:another\s*|بـ?\s*)?$", re.I)
_CARRIER = (r"(?:(?:the )?(?:carrier|courier|truck|transit|freight|shipping|transport|driver)|"
            r"(?:ال)?(?:توصيل|نقل|مندوب|ناقل)|شركة الشحن)")
_TRAVEL_BEFORE = re.compile(
    rf"\b(?:{_CARRIER}\b[^.!?؟\d]{{0,55}}?"
    rf"(?:take[sn]?|need[s]?|requires?|delay(?:ed)?(?: by| for)?|arrive[s]? in|late by|"
    rf"تأخر|يتأخر|استغرق|يستغرق|يحتاج|تحتاج)|"
    rf"(?:يستغرق|استغرق|يتأخر|تأخر|تأخرت) (?:الشحن|{_CARRIER})|"
    r"(?:delay(?:ed)?|late) by|(?:add|adds|adding) (?:an )?(?:extra|additional))"
    r"\s*(?:another |an? (?:extra|additional) |لمدة |بـ?)?$", re.I)
_TRAVEL_AFTER = re.compile(
    rf"^\s*(?:(?:for |of |in )?{_CARRIER}|(?:of )?delay|late|للنقل|للتوصيل|تأخير)\b", re.I)
_WORK = r"(?:production|packing|bottling|filling|manufacturing|testing|processing|checks|dispatch|التصنيع|الإنتاج|الانتاج|التعبئة|الفحص)"
_FOR_WORK = r"لل(?:تصنيع|إنتاج|انتاج|تعبئة|فحص)"
_RESERVE_BEFORE = re.compile(
    rf"(?:\b(?:reserve|allow|save|set aside|keep|buffer|احجز|خصص)|{_WORK}\s+(?:takes|needs|requires|يحتاج|يستغرق))\s*$",
    re.I,
)
_RESERVE_AFTER = re.compile(
    rf"^\s*(?:(?:for|of)\s+(?:the\s+)?{_WORK}|{_WORK}\b|after (?:arrival|delivery)|{_FOR_WORK}|بعد التسليم)",
    re.I,
)
_ASK = re.compile(
    r"\b(?:what would it take|what needs to change|how (?:much (?:longer|more time)|many more days)|"
    r"shortest extension|minimum extension|extra time|rescue (?:this|it)|save (?:the|this|our) (?:deal|order|shipment)|"
    r"what can (?:we|i) (?:change|do)|get (?:us|me) out of this|how (?:can|do) (?:we|i) make (?:this|it) work|"
    r"أقصر مهلة|كيف ننقذ|كم يوما إضافيا|ما الذي يجب تغييره)\b",
    re.I,
)


def _expand(text):
    # "Twelve days total, three for production" inherits only an explicit day unit.
    # Never promote an unlabelled amount, an hour count or a supplier promise.
    def number(match):
        return str(_WORDS[match[0].lower()])

    text = text.translate(str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹٬٫", "01234567890123456789,."))
    text = re.sub(r"\b(?:يومين|يومان)\b", "2 يوم", text)
    text = re.sub(r"\ba (calendar )?day\b", r"1 \1day", text, flags=re.I)
    text = re.sub(
        r"\b(?:" + "|".join(_WORDS) + r")\b(?=\s+(?:calendar\s+)?(?:days?|for |أيام|ايام|يوم|لل))",
        number,
        text,
        flags=re.I,
    )
    if _DAYS.search(text):
        text = re.sub(
            rf"(?<![\d.,-])(\d{{1,3}})(?=\s+(?:for\s+{_WORK}|{_FOR_WORK})\b)", r"\1 days", text, flags=re.I
        )
    return text


def relative_time(text):
    expanded = _expand(text)
    return bool(_AMBIGUOUS_CHANGE.search(expanded)) or any(
        _LOSS.search(expanded[:m.start()]) or _GAIN.search(expanded[:m.start()])
        for m in _DAYS.finditer(expanded))


def travel_duration(text):
    """A quoted transit time or delay does not define a shipment deadline."""
    expanded = _expand(text)
    return any(_TRAVEL_BEFORE.search(expanded[:m.start()]) or _TRAVEL_AFTER.search(expanded[m.end():])
               for m in _DAYS.finditer(expanded))


def _numbers(text, *, remaining=None):
    """Avoid interpreting a quoted lead time, documentation date or vague range as a new limit."""
    text = _expand(text)
    if not re.search(r"\d|\b(?:days?|weeks?|hours?|months?|AED|DHS?|درهم|يوم|أيام|أسبوع)\b", text, re.I):
        return {}
    days = list(_DAYS.finditer(text))
    money = list(_AED.finditer(text))
    if (
        travel_duration(text)
        or _AMBIGUOUS_CHANGE.search(text)
        or len(money) > 1
        or len(days) > 2
        or any(
            re.search(pattern, text, re.I)
            for pattern in (
                r"\b(?:or|between|roughly|about|approximately|around|business|working|weeks?|months?|hours?|sooner|earlier|later|forward by|pushed back|more days?|extra days?|"
                r"quote valid|valid for|warranty|payment|promises?|deliver in|delivery (?:in|takes)|أو|عمل|أسابيع|تقريبا)\b",
                r"(?:\d\s*[-–]\s*\d|\d\s+(?:to|إلى)\s+\d|(?<!\w)-\d|\d+[.]\d+\s*days?)",
                r"\b(?:USD|EUR|GBP|INR|million|billion|thousand|m)\b|[$€£<>]",
            )
        )
    ):
        raise ValueError
    slots = {}
    for match in days:
        start, end = match.span()
        work = _RESERVE_BEFORE.search(text[:start]) or _RESERVE_AFTER.search(text[end:])
        name = "reserve" if work else "days"
        if name in slots or int(match[1]) > 180 or (name == "days" and not int(match[1])):
            raise ValueError
        delta = -1 if _LOSS.search(text[:start]) else 1 if _GAIN.search(text[:start]) else 0
        if delta:
            if work or remaining is None:
                raise ValueError
            slots[name] = max(0, remaining + delta * int(match[1]))
            if slots[name] > 180:
                raise ValueError
        else:
            slots[name] = int(match[1])
    if money:
        if not _COST.search(text):
            raise ValueError
        m = money[0]
        value = Decimal(m[1].replace(",", "") + (m[2] or "")) * (1000 if m[3] else 1)
        if value > Decimal("1000000000000"):
            raise ValueError
        slots["maximum"] = float(value)
    # No silently discarded numbers, durations or unsupported currency.
    residue = _DAYS.sub(" ", _AED.sub(" ", text))
    if re.search(r"\d|\b(?:days?|AED|DHS?|درهم|أيام|ايام|يوم|weeks?)\b", residue, re.I):
        if not re.search(r"\d", text) and _ASK.search(text):
            return slots
        raise ValueError
    return slots


def requested(text):
    text = _expand(text)
    days = list(_DAYS.finditer(text))
    return bool(
        _ASK.search(text) or relative_time(text) or travel_duration(text)
        or _COST.search(text)
        and _AED.search(text)
        or len(days) > 1
        and any(
            _RESERVE_BEFORE.search(text[: m.start()]) or _RESERVE_AFTER.search(text[m.end() :]) for m in days
        )
    )


def _money(value):
    return f"AED {value:,.2f}".removesuffix(".00")


def _evaluate(c, limits):
    original = ShipmentInput.model_validate(c["original_shipment"]).model_copy(
        update={"expected_shipment_date": c.get("input_deadline"), "post_delivery_days": limits.reserve}
    )
    counted = {q["supplier_id"] for q in c["quotes"]}
    retired = set(c["attempted_supplier_ids"]) - counted - {c["selected_supplier_id"]}
    plan = {
        **c,
        "max_extra_aed": limits.maximum,
        "excluded_suppliers": [*c.get("excluded_suppliers", []), *retired],
    }
    return _planning(original, limits.days, plan, True)


def _description(pick):
    name, days, extra = pick["name"], pick["lead_days"], pick["estimated_extra_aed"]
    basis = ("quote", "عرض") if pick["basis"] == "quote" else ("estimate", "تقدير")
    if extra < 0:
        cost = (f"{_money(-extra)} less", f"توفير {_money(-extra)}")
    else:
        cost = (f"{_money(extra)} extra", f"{_money(extra)} إضافية")
    return (
        f"{name} ({basis[0]}) · {days_en(days)} · {cost[0]}.",
        f"{name} ({basis[1]}) · {days_ar(days)} · {cost[1]}.",
    )


def search(c, text=""):
    en, ar = [], []

    def add(a, b):
        en.append(a)
        ar.append(b)

    def result(calls=0):
        return (
            "\n".join(en),
            "\n".join(ar),
            {"read_only": True, "tool": "recovery_options", "plans_checked": calls},
        )

    today = as_of_today()
    current_days = (calendar_day(c["ship_by"]) - today).days
    try:
        slots = _numbers(text, remaining=current_days)
    except ValueError:
        add(
            "I need one calendar deadline, one production allowance and one maximum extra cost in AED. Which figures should I use?",
            "أحتاج إلى مهلة تقويمية واحدة ومدة واحدة للإنتاج وحد أقصى واحد للتكلفة الإضافية بالدرهم. ما القيم المعتمدة؟",
        )
        return result()
    limits = Limits(
        slots.get("days", current_days),
        slots.get("reserve", c["post_delivery_days"]),
        slots.get("maximum", c.get("max_extra_aed")),
    )
    if (
        not c["candidate_suppliers"]
        or c.get("replan_count", 0) > c["max_replans"]
        or limits.days < 1
        or c["state"] == "DOCUMENT_HOLD"
        or c.get("correction", {}).get("pending")
    ):
        add(
            "I can’t support a switch on these records. Check the deadline, evidence and outstanding document holds.",
            "لا يمكنني اقتراح تغيير بناءً على هذه السجلات. راجع الموعد والأدلة والمستندات المعلقة.",
        )
        return result()
    seen = {}

    def test(plan):
        if plan not in seen:
            seen[plan] = _evaluate(c, plan)
        return seen[plan]

    base = test(limits)
    left = base["available_days"]
    budget = limits.maximum
    add(
        f"{days_en(left, 'supplier')} after allowing {limits.reserve} for production."
        + (f" Extra cost capped at {_money(budget)}." if budget is not None else ""),
        f"مهلة التوريد {days_ar(left)} بعد تخصيص {days_ar(limits.reserve, oblique=True)} للإنتاج."
        + (f" الحد الأقصى للزيادة {_money(budget)}." if budget is not None else ""),
    )
    if base["pick"]:
        add(*_description(base["pick"]))
        if not base["release_ready"]:
            add("Open document checks still block release.", "لا يزال الإصدار متوقفاً على فحص المستندات.")
    else:
        add(
            "No option fits both limits. I compared priced options only."
            if budget is not None
            else "No option fits the current constraints. I compared priced options only.",
            "لا يوجد خيار مسعّر يستوفي جميع القيود.",
        )
        alternatives = 0
        # Origin evidence and credit can expire. Increasing a deadline never overrides either.
        for days in sorted({row["lead_days"] + limits.reserve for row in base["rows"] if row["lead_days"]}):
            if not limits.days < days <= 180:
                continue
            revised = test(Limits(days, limits.reserve, budget))
            if revised["pick"]:
                delay = days - limits.days
                a, b = _description(revised["pick"])
                add(
                    f"• With {delay} more calendar day{'s' if delay!=1 else ''} ({days} total), {a}",
                    f"• إذا زادت المهلة بمقدار {days_ar(delay, oblique=True)} (الإجمالي {days})، {b}",
                )
                alternatives += 1
                break
        if budget is not None:
            best = test(Limits(limits.days, limits.reserve, None))["pick"]
            if best and best["estimated_extra_aed"] > budget:
                rise = _money(round(best["estimated_extra_aed"] - budget, 2))
                a, b = _description(best)
                add(
                    f"• Keep the deadline and raise the limit by {rise} for {a}",
                    f"• مع الموعد نفسه وزيادة السقف بمقدار {rise} يصبح الخيار {b}",
                )
                alternatives += 1
        if not alternatives:
            add(
                "Changing one limit didn’t produce an eligible alternative. Check the credit, exclusions and evidence.",
                "لم ينتج عن تغيير قيد واحد بديل مقبول. راجع الاعتماد والاستبعادات والأدلة.",
            )
    add("Planning only. Your instructions are unchanged.", "للتخطيط فقط. لم أغيّر تعليماتك.")
    return result(len(seen))
