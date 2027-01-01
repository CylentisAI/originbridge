"""Arabic display names for OriginBridge's own calculations and fictional exercises.

Never apply to signed data, source text, a customer's descriptions or document extracts.
Unknown methods and formulae pass through verbatim.
"""
from __future__ import annotations

import re

_METHOD = re.compile(r"(FOB|Ex-Works|Customs value)( (?:RVC|VA|QVC))? Build-(Up|Down)( \+ (?:CTH|CTSH|CC))?")
_BASES = {"FOB": "فوب", "Ex-Works": "سعر المصنع", "Customs value": "القيمة الجمركية"}
_NAMES = {
    "PE · production exclusively from originating materials": "PE · إنتاج بالكامل من مواد ذات منشأ مؤهل",
    "No content test": "لم تُحسب نسبة حدّ أدنى للمحتوى",
    "No value test": "لا يوجد اختبار للقيمة",
    "Wholly obtained evidence required": "يلزم إثبات الحصول على المنتج بالكامل في بلد المنشأ",
    "A specialist must resolve this product rule": "يلزم مختص لتحديد قاعدة هذا المنتج",
    "Product rule needs review": "تحتاج قاعدة المنتج إلى مراجعة",
}
_PARTS = "CTSH for same-heading parts or CTH for other parts"
_CONTENT = re.compile(r"(?:QVC|RVC|VA|EXW) \d+(?:\.\d+)?% (?:FOB|EXW)(?: / \d+(?:\.\d+)?% (?:FOB|EXW))?")
_CEILING = re.compile(r"(all materials|non-originating materials) ≤ (\d+(?:\.\d+)?)% EXW")
_LIMIT = re.compile(r" · check the separate (\d+(?:\.\d+)?)% EXW same-heading limit\Z")


def _translate_part(part):
    if part == "\x01":
        return "CTSH للأجزاء المصنّفة في البند نفسه أو CTH للأجزاء الأخرى"
    if part in {"CC", "CTH", "CTSH"} or _CONTENT.fullmatch(part):
        return part
    if ceiling := _CEILING.fullmatch(part):
        name = "جميع المواد" if ceiling[1] == "all materials" else "المواد غير ذات المنشأ"
        return f"{name} بحد أقصى {ceiling[2]}% من EXW"


def arabic(label: str) -> str:
    if label in _NAMES:
        return _NAMES[label]
    if match := _METHOD.fullmatch(label):
        direction = " بالجمع" if match[3] == "Up" else " بالخصم"
        return _BASES[match[1]] + (match[2] or "") + direction + (match[4] or "")
    if "\x01" in label:
        return label
    limit = _LIMIT.search(label)
    expression = label[:limit.start()] if limit else label
    options = []
    for option in expression.replace(_PARTS, "\x01").split(" or "):
        parts = [_translate_part(part) for part in option.split(" + ")]
        if None in parts:
            return label
        options.append(" + ".join(parts))
    tail = f" · تحقّق من الحد المستقل للمواد المصنّفة في البند نفسه، وهو {limit[1]}% من EXW" if limit else ""
    return " أو ".join(options) + tail


_EXERCISES = {
    "Classification exercise": "تمرين على التصنيف",
    "Assumed input": "مادة مفترضة",
    "Fabricated aluminium window frames": "إطارات نوافذ مصنّعة من الألومنيوم",
    "Hollow aluminium alloy profiles": "مقاطع مجوّفة من سبائك الألومنيوم",
    "Manufactured corrugated shipping cartons": "صناديق شحن مصنّعة من الورق المقوّى المموّج",
    "Unbleached kraftliner": "ورق كرافت للتبطين غير مبيّض",
    "Illuminated Christmas ornaments rated 110 V": "زينة مضيئة لعيد الميلاد بجهد 110 فولت",
    "High-density polyethylene resin for the moulded ornament": "راتنج بولي إيثيلين عالي الكثافة لتشكيل الزينة",
    "Multiwall paper sacks with a base width of at least 40 cm": "أكياس ورقية متعددة الطبقات بعرض قاعدة لا يقل عن 40 سم",
    "Unbleached sack kraft paper": "ورق كرافت للأكياس غير مبيّض",
    "Injection-moulded preforms for bottles over two litres": "قوالب أولية مصبوبة بالحقن لزجاجات سعتها أكثر من لترين",
    "PET resin with viscosity number at least 78 ml/g": "راتنج PET برقم لزوجة لا يقل عن 78 مل/غ",
    "Skin care cream": "كريم للعناية بالبشرة",
    "Glycerol": "غليسرول",
    "Roasted salted almonds": "لوز محمّص ومملّح",
    "Raw shelled almonds": "لوز نيّئ مقشّر",
    "Converted paper articles": "مصنوعات ورقية محوّلة",
    "Kraftliner": "ورق كرافت للتبطين",
    "Moulded plastic bottles sold empty to a distributor": "زجاجات بلاستيكية مصبوبة تباع فارغة لموزّع",
    "High-density polyethylene in primary form": "بولي إيثيلين عالي الكثافة في أشكاله الأولية",
    "Non-medicinal anti-acne cosmetic emulsion": "مستحلب تجميلي غير دوائي لمكافحة حب الشباب",
    "Glycerol for emulsification": "غليسرول للاستحلاب",
    "Handwoven palm leaf basket": "سلّة منسوجة يدوياً من سعف النخيل",
    "Palm leaves for plaiting": "سعف النخيل للضفر",
    "Plastic ball valve, 2 cm bore": "صمّام كروي بلاستيكي بقطر داخلي 2 سم",
    "Polypropylene resin": "راتنج بولي بروبيلين",
    "Non-aerosol skin care cream": "كريم غير بخّاخ للعناية بالبشرة",
    "Machined pneumatic tyre valves": "صمّامات مشغولة آلياً لإطارات هوائية",
    "Brass bar stock": "قضبان نحاس أصفر",
    "Domestic refrigerator-freezers over 340 litres with separate external doors":
        "ثلاجات منزلية مزوّدة بمجمد وأبواب خارجية منفصلة بسعة تزيد على 340 لتراً",
    "Refrigeration compressors": "ضواغط التبريد",
    "Aluminium door frame": "إطار باب من الألومنيوم",
}


def exercise_labels(s):
    return {"product": _EXERCISES.get(s.product_name, s.product_name),
            "material": _EXERCISES.get(s.bom_lines[0].description, s.bom_lines[0].description)}

_ROUTES = {
    "content": ("value content", "نسبة القيمة"),
    "shift_and_content": ("tariff shift with content", "تغيّر البند مع نسبة القيمة"),
    "shift_and_ceiling": ("tariff shift with materials limit", "تغيّر البند مع حدّ المواد"),
    "materials_ceiling": ("materials limit", "حدّ المواد"),
    "shift_and_alternate_ceiling": ("tariff shift with alternate limit", "تغيّر البند مع الحدّ البديل"),
    "shift": ("tariff shift", "تغيّر البند"),
    "exclusive": ("all materials originating", "جميع المواد ذات منشأ مؤهّل"),
}


def route_sentence(evidence, *, ar=False):
    """Report only the routes actually met. A failed value test need not disqualify the product."""
    reasons = []
    for entry in evidence.get("routes_met", ()):
        basis, _, route = entry.partition(":")
        if route in _ROUTES:
            reasons.append(f"{basis} · {_ROUTES[route][ar]}")
    if reasons:
        return ("تحقّق " if ar else "Met ") + ("، " if ar else ", ").join(reasons) + "."
    if manual := evidence.get("manual_review"):
        return manual[ar]
    shift = evidence.get("shift")
    measured = evidence.get("measurements") or []
    if shift and any(row.get("shift_met") is False for row in measured):
        if any((row.get("combined") or {}).get("content", {}).get("within") and
               row.get("shift_met") is False for row in measured):
            return (f"تحقّق شرط القيمة للمسار المشترك، لكن شرط تغيّر التصنيف {shift} لم يتحقق."
                    if ar else f"The value test passed on the combined route, but the required {shift} failed.")
        return (f"لم يتحقق شرط تغيّر التصنيف {shift} ولا أي بديل مختبر."
                if ar else f"The {shift} requirement failed. No tested alternative passed.")
    return "لم يتحقّق أي مسار مختبر." if ar else "No tested route passed."


def materials_answer(current, *, ar=False):
    """A short read-only explanation based on the actual route traces, including products without RVC."""
    from cepa.engine import precise_pct

    evidence = current["evidence"]["material_test"]
    rule = current["psr_rule_code"]
    lines = [
        ("اجتاز فحص المنشأ المبدئي." if current["status"] == "QUALIFIES" else "لم يجتز فحص المنشأ المبدئي.")
        if ar else current["headline"] + ".",
        arabic(rule) if ar else rule,
        route_sentence(evidence, ar=ar),
    ]
    best = next((m for m in current["rvc_checks"] if m["method"] == current["best_rvc_method"]), None)
    if best:
        label = best["method"]
        threshold = best["required_pct"]
        value = precise_pct(best["computed_pct"], threshold, 4)
        basis = "EXW" if label.startswith("Ex-Works") else "FOB"
        price = next(item["price_aed"] for item in evidence["measurements"] if item["basis"] == basis)
        cost = current["non_originating_materials_aed"]
        method = f"({price:,.2f} − {cost:,.2f}) ÷ {price:,.2f}"
        if ar:
            label = arabic(label)
            value = value.replace("below ", "أقل من ")
        lines.append(f"{label} · {method} × 100 = {value} " +
                     (f"والمطلوب {threshold:g}%." if ar else f"vs {threshold:g}%."))
    elif evidence["exclusive_met"]:
        lines.append("تحقّق من إقرارات جميع المدخلات والإنتاج الفعلي قبل المطالبة."
                     if ar else "Verify every input declaration and actual production before claiming.")
    for measurement in evidence["measurements"]:
        cap = measurement.get("ceiling")
        alternate = (measurement.get("parallel") or {}).get("ceiling")
        if cap:
            for cost in (cap, alternate):
                if cost:
                    amount = cost["input_aed"]
                    limit = cost["limit_aed"]
                    lines.append((f"المواد المحتسبة {amount:,.2f} درهم مقابل حدّ {limit:,.2f} درهم."
                                  if ar else f"Counted materials AED {amount:,.2f} vs limit AED {limit:,.2f}."))
            break
    if failed := current.get("ctc_failed_lines"):
        keys = ", ".join(failed[:3]) + ("…" if len(failed) > 3 else "")
        lines.append(("قبل تطبيق أي سماح لم يتغيّر تصنيف " if ar else "Before tolerances, no shift on ") + keys + ".")
    return "\n".join(lines)
