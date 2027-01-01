"""An independent import formality. Never a rate, substitute customs value or origin decision."""
from __future__ import annotations

from datetime import date
from decimal import Decimal
import re

from cepa import national_data

FILE = "surveillance-2026-37.json"
PIN = "82d5e34014a1def0e30c96fb2575b7fd07ae3719c186038b4d69814750dcae08"
_REGISTER = national_data.checked(FILE, PIN)
SOURCE = _REGISTER["source"]
_LIMITS = _REGISTER["usd_per_gross_kg"]
START = date.fromisoformat(SOURCE["published"])
if len(_LIMITS) != 38 or any(not re.fullmatch(r"[0-9]{12}", k) or not isinstance(v, int) or v <= 0
                            for k, v in _LIMITS.items()):
    raise RuntimeError("Inconsistent import surveillance register")


def control(code, day):
    """Publish an exact-code, as-of lead. Confirm both description and application on entry."""
    if day < START or code not in _LIMITS:
        return None
    rate = _LIMITS[code]
    extra = []
    if code.startswith("8481"):
        extra.append(("Check the exemption for spray mechanisms used in aerosol production.",
                      "تحقق من استثناء آليات الرش المستخدمة في إنتاج الهباء الجوي."))
    if code == "848130990000":
        extra.append(("Also check whether the item is for making lighters.",
                      "تحقق أيضاً مما إذا كان الصنف مخصصاً لصناعة الولاعات."))
    note = [
        f"Türkiye 2026/37. Below USD {rate} per gross kg, check whether a surveillance document is required. "
        "Confirm scope and current terms at entry. Keep basic duty and customs valuation separate.",
        f"تركيا 2026/37. إذا قلّت القيمة عن {rate} دولاراً لكل كغ إجمالي، فتحقق من اشتراط وثيقة المراقبة. "
        "راجع النطاق والأحكام عند الاستيراد. افصل هذا الفحص عن الرسم الأساسي والتقييم الجمركي.",
    ]
    return dict(code=code, as_of=day.isoformat(), usd_per_gross_kg=rate, comparison="strictly_below",
                exceptions=[" ".join(t[i] for t in extra) for i in range(2)],
                notice=note, source=SOURCE.copy(), edition=PIN, clearance_determined=False)


def _quantity(raw, precision):
    if not isinstance(raw, str) or not re.fullmatch(r"[0-9]{1,13}(?:\.[0-9]{1," + str(precision) + "})?", raw):
        raise ValueError("Use positive decimal amounts with a point and no grouping or currency conversion.")
    value = Decimal(raw)
    if value <= 0:
        raise ValueError("Use positive customs value and gross weight.")
    return value


def check(corridor, code, on, usd, gross):
    """Compare unrounded totals. A certificate can still depend on the exact use of these goods."""
    if (corridor != "UAE-TR" or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", on)
            or not (item := control(code, date.fromisoformat(on)))):
        raise ValueError("No reviewed surveillance threshold for this code and date.")
    weight = _quantity(gross, 6)
    value = _quantity(usd, 2)
    threshold = item["usd_per_gross_kg"]
    below = value < weight * threshold
    status = (
        ("Below the threshold. If covered, obtain a surveillance document for declaration registration. "
         "Check its six-month validity.",
         "أقل من الحدّ. إذا انطبق القرار، فاحصل على وثيقة مراقبة عند تسجيل البيان وتحقق من صلاحيتها لستة أشهر.")
        if below else
        ("At or above the threshold. The below-value condition in this notice is not met.",
         "القيمة تساوي الحدّ أو تتجاوزه. لا يتحقق شرط انخفاض القيمة في هذا القرار.")
    )
    formula = (f"USD {value:,.2f} ÷ {weight:f} gross kg", f"{value:,.2f} دولار ÷ {weight:f} كغ إجمالي")
    explain = (
        f"Threshold USD {threshold}/gross kg. Check the description, exceptions and current measure. "
        "This does not set customs value or establish clearance.",
        f"الحدّ {threshold} دولار لكل كغ إجمالي. راجع الوصف والاستثناءات وسريان القرار. "
        "لا يحدد الفحص القيمة الجمركية ولا يثبت التخليص.",
    )
    return {"control": item, "below": below, "case_changed": False, "read_only": True,
            "answer": [" ".join(filter(None, [f"{code} · {on} · 2026/37", formula[i]+".", status[i],
                                              item["exceptions"][i], explain[i]])) for i in range(2)]}


_REQUEST = re.compile(
    r"(?:surveillance|import surveillance|رقابة|رقابة الاستيراد)\s+(?:tr\s+)?(?P<code>[0-9]{12})\s+"
    r"(?P<on>[0-9]{4}-[0-9]{2}-[0-9]{2})\s+(?:usd|دولار)\s+(?P<usd>[0-9.]+)\s+"
    r"(?:gross|إجمالي|اجمالي)\s+(?P<gross>[0-9.]+)\s*(?:kg|كغ)"
)


def message(text):
    """Lookup only. An answer never consumes a pending approval or changes a shipment."""
    if not re.match(r"^(?:(?:import )?surveillance|رقابة)(?:\s|$)", text):
        return None
    hit = _REQUEST.fullmatch(text.replace("٫", "."))
    if hit:
        try:
            answer = check("UAE-TR", **hit.groupdict())
        except ValueError:
            pass
        else:
            link = SOURCE["url"]
            return "market_detail", tuple(t+"\n"+link for t in answer["answer"]), {
                "sources": [{"kind": "national", "label": SOURCE["title"], "url": link}],
                "surveillance": answer}
    return "market_detail", (
        "Use an exact item from Türkiye notice 2026/37 and an import date from 2026-04-09. "
        "Enter the total USD customs value and gross kg. Example only\n"
        "Surveillance TR 848180400000 2026-12-29 USD 1499 gross 100 kg",
        "أدخل بنداً دقيقاً من قرار تركيا 2026/37 وتاريخ الاستيراد من 2026-04-09. "
        "استخدم القيمة الجمركية الإجمالية بالدولار والوزن الإجمالي بالكيلوغرام. مثال فقط\n"
        "رقابة TR 848180400000 2026-12-29 دولار 1499 إجمالي 100 كغ"), {}
