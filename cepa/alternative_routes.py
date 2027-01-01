"""Where a published alternative needs facts outside the arithmetic.

The keys below are the decoded kinds from the country readers. Only an
independent tested route can pass on the arithmetic. Exhausting the tested
routes is inconclusive if an operation, scope or excluded-input check remains.
The annex references are carried by the exact national reading.
"""
from __future__ import annotations

from functools import lru_cache

from cepa import national_data

# A common instruction is used only where the missing facts really are the same.
OIL = (
    "Check the crude-oil refining record and any tariff change required by this row.",
    "راجع سجل تكرير الزيوت الخام وأي تغيّر في التصنيف يشترطه هذا البند.",
)
SUGAR = (
    "Check the raw sugar refining record and any required tariff change.",
    "تحقق من سجل تكرير السكر الخام وأي تغيّر مطلوب في التصنيف.",
)
TEXTILE = (
    "Check the chapter change and the required making-up operations in the parties.",
    "تحقق من تغيّر الفصل وعمليات التصنيع المطلوبة في طرفي الاتفاقية.",
)
COFFEE = (
    "Check the roasting and blending records for the separate coffee rule.",
    "تحقق من سجلات التحميص والخلط بموجب القاعدة الخاصة بالبن.",
)
PRECIOUS = (
    "Confirm the metal’s form and check the specified processing operation against the annex.",
    "حدّد شكل المعدن وتحقق من عملية التصنيع المحددة في الملحق.",
)
EXCEPT = (
    "Check the tariff-change alternative against the restricted input codes in the annex.",
    "راجع بديل تغيّر التصنيف مع رموز المدخلات المقيّدة في الملحق.",
)
ROUTES = {
    "AZ": {"oil": OIL, "palm": OIL, "sugar": SUGAR},
    "CD": {
        "oil": OIL, "sugar": SUGAR, "precious": PRECIOUS,
        "spices": (
            "Confirm whether the spices are a mixture before testing the tariff change.",
            "حدّد ما إذا كانت التوابل خليطاً قبل اختبار تغيّر التصنيف.",
        ),
        "stones": (
            "Confirm whether the stones were worked before choosing CTH or CTSH.",
            "تحقق من معالجة الأحجار قبل اختيار تغيّر البند أو البند الفرعي.",
        ),
    },
    "CL": {"coffee": COFFEE, "refining": OIL, "textiles": TEXTILE},
    "CR": {"CC-except": EXCEPT},
    "GE": {"oil": OIL, "knit": TEXTILE, "sew": TEXTILE, "metals": PRECIOUS},
    "IL": {"refining": OIL, "textile_process": TEXTILE},
    "KR": {
        "cc_except_ginseng_or_qvc": EXCEPT,
        "petroleum": (
            "Check records of any qualifying reaction or distillation under the product rule.",
            "تحقق من سجلات أي تفاعل أو تقطير مؤهّل بموجب قاعدة المنتج.",
        ),
    },
    "MY": {
        "processing_alternative": (
            "Check the factory record for the separate operation in Annex A.",
            "راجع سجل المصنع للعملية البديلة المحددة في الملحق أ.",
        ),
        "exception": EXCEPT,
    },
    "RS": {"coffee": COFFEE, "oil": OIL, "sugar": SUGAR, "knit": TEXTILE, "sew": TEXTILE},
    "UA": {
        "ceiling_only": (
            "Check the alternative process or tariff-change rule in the signed row.",
            "تحقق من شرط التصنيع البديل أو تغيّر التصنيف في البند الموقّع.",
        ),
        "refining": OIL,
    },
}


@lru_cache(maxsize=64)
def _control(iso, kind):
    return national_data.digest(["manual-alternative.1", iso, kind, ROUTES[iso][kind]])


def version(iso):
    return national_data.digest([_control(iso, kind) for kind in sorted(ROUTES[iso])])


def apply(iso, rule, extra):
    kind = rule.get("kind")
    pair = ROUTES.get(iso, {}).get(kind)
    if pair:
        extra.update(manual_route=pair[0], manual_route_ar=pair[1], manual_policy=_control(iso, kind))
