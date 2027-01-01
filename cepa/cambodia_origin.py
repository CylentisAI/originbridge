"""UAE exports to Cambodia. HS 2022 exception list and Article 3.4 default.

Scope is the printed heading and, where narrower, the described products.
The value-content test uses the subtractive method only. Chapter materials
requiring wholly obtained evidence cannot use a percentage instead.
"""
from __future__ import annotations
from functools import lru_cache

# Physical order in Annex 3A. Each row has an explicit scope and route,
# rather than a chapter-wide guess. In particular, 1208 is absent.
EXCEPTIONS = (
    (39, "0101-0106", "WO"),
    (40, "0201-0210", "M01,02"),
    (40, "0301-0309", "M03"),
    (40, "0401-0410", "M04"),
    (40, "Ex 0406", "CHEESE"),
    (40, "0501-0511", "M05"),
    (40, "0601-0604", "M06"),
    (40, "0701-0714", "M07"),
    (40, "0801-0810", "M08"),
    (40, "0811-0814", "QVC"),
    (40, "0901", "COFFEE"),
    (41, "0902", "CC"),
    (41, "Ex 0904-0910", "SPICES"),
    (41, "1001-1008", "M10"),
    (41, "1201-1207,1209-1214", "M12"),
    (41, "1301", "WO"),
    (41, "1401-1404", "M14"),
    (41, "1510,1512,1514,1515", "OIL"),
    (41, "2401", "WO"),
    (41, "6101-6117", "CC"),
    (41, "6201-6217", "CC"),
    (42, "6301-6308", "CC"),
    (42, "7106,7108,7110", "METAL"),
    (42, "8702-8704", "QVC"),
    (42, "8711", "QVC"),
)


@lru_cache(maxsize=1)
def headings():
    table = {}
    for page, key, route in EXCEPTIONS:
        for term in key.removeprefix("Ex ").split(","):
            span = term.split("-")
            for n in range(int(span[0]), int(span[-1]) + 1):
                prefix = f"{n:04d}"
                if prefix in table and prefix != "0406":
                    raise RuntimeError("Check overlapping Cambodian rules")
                table[prefix] = (page, key, route)
    return table


QVC = ("QVC of at least 40% FOB or 35% ex-works", "محتوى مؤهل لا يقل عن 40٪ من قيمة FOB أو 35٪ من سعر المصنع")
TITLES = {
    "general": (
        "Change of four-digit heading or " + QVC[0] + ".",
        "تغيّر البند من أربعة أرقام أو " + QVC[1] + ".",
    ),
    "WO": (
        "The goods must be wholly obtained. Check Article 3.3.",
        "يلزم الحصول على السلعة بالكامل. راجع المادة 3.3.",
    ),
    "CHEESE": (
        "Cheese and curd only. Change of heading or QVC. Confirm the Ex scope before using it instead of the Chapter 4 material test.",
        "للجبن والخثارة فقط. تغيّر البند أو المحتوى المؤهل. تحقّق من النطاق قبل تطبيق الاستثناء من شرط مواد الفصل 4.",
    ),
    "QVC": (
        "Qualifying value content under Annex 3A. " + QVC[0] + ".",
        "محتوى مؤهل وفق الملحق 3A. " + QVC[1] + ".",
    ),
    "COFFEE": ("Roast and blend, or show " + QVC[0] + ".", "التحميص والخلط أو إثبات " + QVC[1] + "."),
    "CC": (
        "Change of chapter for non-originating materials or " + QVC[0] + ".",
        "تغيّر الفصل للمواد غير المنشأة أو " + QVC[1] + ".",
    ),
    "SPICES": (
        "For mixtures of spices only, change of chapter or QVC. Confirm mixture status before choosing between the exception and Article 3.4.",
        "لخلطات التوابل فقط، تغيّر الفصل أو المحتوى المؤهل. تحقّق من الخلطة قبل الاختيار بين الاستثناء والمادة 3.4.",
    ),
    "OIL": (
        "Change of six-digit subheading, manufacture by refining crude oils, or " + QVC[0] + ".",
        "تغيّر البند الفرعي من ستة أرقام أو التصنيع بتكرير الزيوت الخام أو " + QVC[1] + ".",
    ),
    "METAL": (
        "Confirm the unwrought form. For the described precious metals, change of heading or electrolytic, thermal or chemical separation of the specified metals.",
        "تحقّق من الشكل الخام. للمعادن الثمينة المحددة يلزم تغيّر البند أو الفصل بالتحليل الكهربائي أو الحرارة أو الوسائل الكيميائية.",
    ),
}


def origin(code, source):
    page, key, route = headings().get(code[:4], (20, "Art. 3.4", "general"))
    if route.startswith("M"):
        chapters = route[1:].split(",")
        description = " and ".join(chapters)
        summary = [
            f"All materials in chapter{'s' if len(chapters)>1 else ''} {description} must be wholly obtained. Trace each relevant input.",
            "يجب الحصول بالكامل على جميع مواد الفصل " + " و".join(chapters) + ". تتبّع كل مدخل مشمول.",
        ]
        mode = "wholly_obtained_materials"
    else:
        summary = list(TITLES[route])
        chapters = []
        mode = {"WO": "wo", "general": "general"}.get(route, "exception")
    shift = {
        "general": "CTH",
        "CC": "CC",
        "OIL": "CTSH",
        "METAL": "CTH",
        "SPICES": "CC",
        "CHEESE": "CTH",
    }.get(route)
    held = route in {"CHEESE", "SPICES", "METAL"}
    trace = route == "WO" or bool(chapters)
    qvc = not trace and route != "METAL"
    where = source(
        "text",
        page,
        ("Annex 3A · " + key) if route != "general" else "Article 3.4 · sufficient working or production",
    )
    cites = [where]
    if page != 20:
        cites.extend(
            [
                source("text", 38, "Annex 3A · scope and alternatives"),
                source("text", 39, "Annex 3A · definitions and QVC"),
                source("text", 20, "Article 3.4 · qualifying processes"),
            ]
        )
    else:
        cites.append(source("text", 38, "Annex 3A · exceptions checked through page 42"))
    if trace:
        cites.append(source("text", 19, "Article 3.3 · wholly obtained goods"))
    if qvc:
        cites.append(source("text", 21, "Article 3.4 · value of materials"))
    if shift:
        cites.append(source("text", 22, "Article 3.7 · tolerance"))
    cites.append(source("text", 23, "Article 3.8 · insufficient operations, continued"))
    return dict(
        key=key,
        kind=mode,
        route=route,
        scope_required=held,
        trace_required=trace,
        structured=not held,
        wholly_obtained_chapters=chapters,
        summary=summary,
        rule=summary[0],
        page=page,
        ctc=shift,
        exw=35 if qvc else None,
        fob=40 if qvc else None,
        tolerance_by_basis={"EXW": 15, "FOB": 10} if shift else None,
        annex_qvc_reference=bool(qvc and route != "general"),
        sources=cites,
    )


def proof(source):
    return {
        "sources": [
            source("text", 26, "Transit, free zones and third-party invoicing"),
            source("text", 27, "Proof of origin and paper certificates"),
            source("text", 28, "Electronic system and approved exporters"),
            source("text", 29, "Approved exporter authorisation"),
        ],
        "checks": [
            [
                "Keep transport records. Through a third country, document customs control and permitted handling. Free-zone manufacture still needs qualifying work and proof.",
                "احتفظ بسجلات النقل. وثّق الرقابة الجمركية والمناولة المسموح بها عند العبور. يتطلب التصنيع في المنطقة الحرة استيفاء قواعد المنشأ وإثباتها.",
            ],
            [
                "For a third-party invoice, identify that arrangement and the issuer’s name and country on the certificate.",
                "للفوترة من طرف ثالث، وضّح ذلك واذكر اسم مُصدر الفاتورة وبلده في الشهادة.",
            ],
            [
                "Use proof in English, valid for one year from issue. Check the competent authority’s certificate or the approved exporter’s authorisation. Verify availability of the electronic exchange.",
                "استخدم إثباتاً بالإنجليزية صالحاً لعام من تاريخ إصداره. راجع شهادة الجهة المختصة أو ترخيص المصدّر المعتمد وتحقق من إتاحة التبادل الإلكتروني.",
            ],
            [
                "Simple mixing, packaging, assembly or relabelling alone cannot establish origin. Test the manufacturing record before relying on a numerical route.",
                "الخلط أو التعبئة أو التجميع البسيط أو تغيير الملصقات وحده لا يثبت المنشأ. راجع سجل التصنيع قبل الاعتماد على الحساب.",
            ],
            [
                "For the deduction method use the customs or CIF value of imported non-originating materials. Check the earliest ascertainable domestic price and exclude the covered local transport costs.",
                "لطريقة الخصم استخدم القيمة الجمركية أو قيمة CIF للمواد المستوردة غير المنشأة. راجع أول سعر محلي يمكن تحديده واستبعد تكاليف النقل المحلي المشمولة.",
            ],
        ],
    }
