"""Private, conditional general-rule measurements for UAE production exported to Indonesia.

The Ministry's article 4(3) precedence check is a separate fact. Nothing
returned here is an origin decision, statutory tolerance, duty or authority
to use a price. Use the server's current material assignments, never a
question's claimed rule, tariff, non-originating total or applicant status.
"""
from __future__ import annotations

from decimal import Decimal
from functools import lru_cache
from urllib.parse import quote

from cepa import indonesia_law, indonesia_origin, national_data, partner_materials, partner_screen, schedules
from cepa.partner_projection import CONTROL, END

_HOLDS = {"HOLD_EVIDENCE", "HOLD_MISSING_ORIGIN_FACTS", "HOLD_SCOPE", "HOLD_TRQ_AUTH_REQUIRED"}
# A quota, separate measure or a use-specific sub-entry can block pricing
# without changing the four-digit heading of the exact parent item.
_SCOPE = {"exclusive_only", "certificate", "first_come", "description_check", "separate_measure"}
_STALE = {"expired", "unreadable", "unverified"}
_FOREIGN = _STALE | {"third_country"}
_PKB = "https://jdih.kemenkeu.go.id/api/download/277e85f7-2a42-4291-b890-b08e9486c52f/7_PMK.04_2022Per.pdf"
_PKB_SHA = "09a589f58130c8291cfa94873bf847f64b385fe83170e1b4f315465d826800da"
_AR = ("https://www.moet.gov.ae/documents/20121/1347101/"
       + quote("النسخة+العربية+من+اتفاقية+الشراكة+الاقتصادية+الشاملة+مع+إندونيسيا.pdf")
       + "/499e44ef-2716-2974-9d57-1a1ccbdd5cf8?t=1687771313431")
_AR_SHA = "67d066429dbd6d93d17430e81935174f5935e0ef82bbf62db1e2c69d9792e92a"


@lru_cache(maxsize=1)
def _import_families():
    return frozenset(row[0][:6] for row in national_data._rows("ID") if row[-1] != "locator")


def _binding(shipment, authority, math, status):
    if (status not in _HOLDS or shipment.destination_corridor != "UAE-ID" or not authority
            or shipment.import_country not in (None, "ID") or not shipment.bom_lines
            or not math or math.get("psr_passed") or math.get("partner", {}).get("exclusive_met")):
        return None
    country = authority.national
    code = schedules.hs_digits(shipment.product_hs_code)
    when = shipment.import_day()
    day = when.isoformat()
    if shipment.expected_shipment_date and schedules.calendar_day(shipment.expected_shipment_date) > when:
        return None
    if shipment.confirmed_final_manufacture_uae is False or shipment.manufacturing_operation.startswith("simple_"):
        return None
    if (country.get("country") != "ID" or country.get("corridor") != "UAE-ID"
            or not country.get("exact") or country.get("collisions")
            or country.get("code") != code or country.get("as_of") != day
            or not "2023-09-01" <= day <= END or len(code) != 8
            or country.get("shipment_policy") != partner_screen.policy_digest("ID")
            or math.get("partner", {}).get("policy_sha256") != country["shipment_policy"]):
        return None
    rows, n = national_data.search("ID", code, 0, 1)
    if n != 1 or country.get("line_sha256") != national_data.digest(rows[0]):
        return None
    observed = country.get("indonesia_origin") or {}
    if (observed.get("status") not in _SCOPE or observed.get("foreign_input_supported") is not False
            or observed.get("product_rule") is not None or observed != indonesia_origin.lookup(code, when)):
        return None
    law = indonesia_law.law(code, when)
    if not law or law["checked"] != CONTROL or law["control"] != observed.get("control"):
        return None
    rule = law["general"]
    if (law["classification"]["customs_match"] not in {"text", "scan"}
            or rule["status"] != "psr_unresolved" or (not rule["available"] and day <= CONTROL)
            or rule["basis"] != {"FOB": 40, "EXW": 35} or rule["shift"] != "CTH"
            or rule["digits"] != 4 or rule["tolerance"] is not None):
        return None
    return observed, rule


def _assignment_check(shipment, authority, math, rule):
    lines = shipment.bom_lines
    # Reuse the same assignment function as the operative PE test. Only the
    # diagnostic shift level differs. Do not convert an expired, contradicted
    # or unidentified record into a proven originating intermediate.
    valid_on = max(shipment.import_day(), schedules.calendar_day(shipment.assessment_date)
                   if shipment.assessment_date else schedules.as_of_today())
    totals = partner_materials._compile(lines, set(), authority, {"digits": rule["digits"]}, valid_on)
    actual = math.get("partner", {}).get("assignments") or []
    if len(actual) != len(lines) or len({b.line_id.casefold() for b in lines}) != len(lines) or any(
            before.get("line") != after["line"] or before.get("treatment") != after["treatment"]
            for before, after in zip(actual, totals.assignments, strict=True)):
        return None
    if not any(t["treatment"] in _FOREIGN for t in actual):
        return None
    if any(b.sub_bom or b.is_indirect_material and b.packaging_role != "none" for b in lines):
        return None
    if not any(b.packaging_role == "none" and not b.is_indirect_material for b in lines):
        return None
    return totals


def _amount(x):
    return Decimal(str(x))


def _bad(x):
    return x <= 0 or x != x.quantize(Decimal("0.01"))


def _brief(amount):
    # Avoid rounded displays that obscure a one-fils gap.
    return f"{amount:,.2f}".removesuffix(".00")


def _ids(lines):
    head = ", ".join(lines[:4])
    return head if len(lines) <= 4 else f"{head} (+{len(lines)-4})"


def _sources(rule):
    yield from ({"kind": "rule", "label": item["title"], "page": item["page"],
                 "url": item["url"], "sha256": item["sha256"]} for item in rule["sources"])
    yield {"kind": "rule", "label": "اتفاقية الشراكة مع إندونيسيا · المادة 3-4",
           "url": f"{_AR}#page=28", "page": 28, "sha256": _AR_SHA}
    for p in (5, 14, 15):
        yield {"kind": "procedure", "label": "Indonesia · PMK 7/PMK.04/2022 · PKBSI",
               "url": f"{_PKB}#page={p}", "page": p, "sha256": _PKB_SHA}


def _shift(lines, totals, product):
    failed, unknown, tested, retail = [], [], [], []
    for line, assigned in zip(lines, totals.assignments, strict=True):
        if assigned["treatment"] not in _FOREIGN:
            continue
        if line.packaging_role == "retail":
            retail.append(line.line_id)
            continue
        if (line.line_id in totals.bad_codes
                or schedules.hs_digits(line.hs_code)[:6] not in _import_families()):
            unknown.append(line.line_id)
            continue
        tested.append(line.line_id)
        if assigned["shift"] == "fails":
            failed.append(line.line_id)
    within = None if unknown or not tested else not failed
    return {"level": "CTH", "digits": 4, "heading": product[:4], "within": within, "tolerance": None,
            "failed_lines": failed, "unconfirmed_hs": unknown, "tested": tested,
            "retail_excluded": retail}


def _measure(shipment, totals, rule):
    # No default EXW, substituted customs value or free material. An
    # unreliable price on one basis does not supply another denominator.
    lines = [b for b in shipment.bom_lines if b.packaging_role != "transport"]
    invalid = [b.line_id for b in lines if _bad(_amount(b.cost_aed))]
    blocked, measured = [], []
    if invalid or totals.issues:
        return measured, invalid, blocked
    for key, price in (("FOB", shipment.fob_value_aed), ("EXW", shipment.ex_works_value_aed)):
        if price is None:
            continue
        price = _amount(price)
        if _bad(price) or price < totals.materials:
            blocked.append(key)
            continue
        try:
            measured.append(indonesia_law._content(
                {"basis": key, "price_aed": format(price, "f"),
                 "vnm_aed": format(totals.non_originating, "f")}, rule["basis"]))
        except ValueError:
            blocked.append(key)
    return measured, invalid, blocked


def _shift_text(shift):
    heading = shift["heading"]
    if shift["failed_lines"]:
        lines = _ids(shift["failed_lines"])
        yield [f"CTH · Unchanged heading {heading} for {lines}. No tolerance applied.",
               f"CTH · بقي البند {heading} للمدخلات {lines}. لم يُطبَّق أي سماح."]
    elif shift["within"]:
        yield [f"CTH · All tested inputs change heading to {heading}. No tolerance applied.",
               f"CTH · تغيّر بند كل المدخلات المختبرة إلى {heading}. لم يُطبَّق أي سماح."]
    elif not shift["unconfirmed_hs"]:
        yield ["CTH untested. No direct non-originating input to compare.",
               "تعذّر اختبار CTH لعدم وجود مدخل مباشر غير منشئ للمقارنة."]
    if shift["unconfirmed_hs"]:
        lines = _ids(shift["unconfirmed_hs"])
        yield [f"CTH incomplete. Confirm the material HS codes for {lines}.",
               f"اختبار CTH غير مكتمل. تحقّق من رموز المواد {lines}."]
    if shift["retail_excluded"]:
        lines = _ids(shift["retail_excluded"])
        yield [f"Retail packs {lines} count towards value. CTH assumes classification with the goods.",
               f"يشمل حساب القيمة عبوات البيع {lines}. يفترض اختبار CTH تصنيفها مع البضاعة."]


def _content_text(measured):
    for item in measured:
        basis = item["basis"]
        price = _brief(item["price_aed"])
        pct, minimum = item["displayed_pct"], item["required_pct"]
        if item["within"]:
            balance = _brief(item["room_aed"])
            en = f"AED {balance} room for non-originating value"
            ar = f"الهامش المتبقي للقيمة غير المنشئة {balance} درهم"
        else:
            balance = _brief(item["excess_aed"])
            en = f"Non-originating value exceeds the limit by AED {balance}"
            ar = f"تجاوزت القيمة غير المنشئة الحد بمقدار {balance} درهم"
        yield [f"{basis} AED {price} · QVC {pct}% (min {minimum}%). {en}.",
               f"{basis} {price} درهم · المحتوى المؤهل {pct}٪ (الحد الأدنى {minimum}٪). {ar}."]


def _details(shipment, observed, shift, stale, measured, invalid, blocked, processing):
    if observed["planning"]:
        yield [f"Planning only. Assumes the rules checked through {CONTROL} continue.",
               f"للتخطيط فقط. نفترض استمرار القواعد التي راجعناها حتى {CONTROL}."]
    if not shipment.expected_import_date:
        yield ["Entry date assumed. Confirm the import registration date.",
               "تاريخ الدخول مفترض. تحقّق من تاريخ تسجيل الاستيراد."]
    if not processing:
        yield ["Confirm final UAE production beyond minimal operations.",
               "تحقّق من التصنيع النهائي في الإمارات بما يتجاوز العمليات البسيطة."]
    if observed["status"] != "exclusive_only":
        yield ["Check product scope, any quota and special measures separately.",
               "تحقّق بشكل مستقل من نطاق السلعة والحصص وأي تدابير خاصة."]
    if stale:
        lines = _ids(stale)
        yield [f"Unproven inputs {lines} count in full as non-originating.",
               f"تُحتسب المدخلات غير المثبتة {lines} بالكامل كمواد غير منشئة."]
    yield from _shift_text(shift)
    yield from _content_text(measured)
    if invalid:
        lines = _ids(invalid)
        yield [f"QVC withheld. Confirm positive AED costs to two decimal places for {lines}.",
               f"توقف حساب المحتوى. تحقّق من تكاليف موجبة بالدرهم حتى منزلتين عشريتين للمواد {lines}."]
    elif not measured and not blocked:
        yield ["QVC withheld. Check material values and treatment.",
               "توقف حساب المحتوى. راجع قيم المدخلات ومعاملتها."]
    if blocked:
        bases = ", ".join(blocked)
        yield [f"Reconcile {bases} with all material values and check AED precision.",
               f"طابق {bases} مع إجمالي قيم المواد وتحقّق من دقة المبلغ بالدرهم."]
    if shipment.ex_works_value_aed is None:
        yield ["EXW not supplied. No EXW calculation.", "لم تتوفر قيمة باب المصنع EXW فلم نحتسب هذا المسار."]
    if measured:
        yield ["Costs are proxies. Confirm import CIF or the earliest local purchase net of onward costs, "
               "and EXW net of refundable taxes.",
               "التكاليف تقريبية. راجع قيمة CIF عند الاستيراد أو أول شراء محلي دون التكاليف اللاحقة، "
               "وسعر باب المصنع بعد استبعاد الضرائب القابلة للاسترداد."]
        if any(row.cost_foreign is not None and row.currency != "AED" for row in shipment.bom_lines):
            yield ["Currency conversion is illustrative. Verify the applicable exchange rate.",
                   "تحويل العملة توضيحي. تحقّق من سعر الصرف الواجب تطبيقه."]


def assess(shipment, authority, math, status):
    """Return a private note only when the exact shipment supports a diagnostic.

    'within' describes a single numerical or heading test. It cannot select
    the applicable legal rule or change any shipment outcome.
    """
    bound = _binding(shipment, authority, math, status)
    if not bound:
        return None
    observed, rule = bound
    totals = _assignment_check(shipment, authority, math, rule)
    if totals is None:
        return None
    code, day = observed["code"], observed["on"]
    stale = [a["line"] for a in totals.assignments if a["treatment"] in _STALE]
    shift = _shift(shipment.bom_lines, totals, code)
    measured, invalid, blocked = _measure(shipment, totals, rule)
    processing = (shipment.confirmed_final_manufacture_uae is True
                  and shipment.manufacturing_operation == "substantial_manufacturing")
    pending = bool(stale or totals.issues or blocked or not measured or shift["unconfirmed_hs"]
                   or not processing or not shipment.expected_import_date)
    summary = [
        f"Indonesia · {code} · {day}. Product rule unconfirmed. Conditional general tests only. "
        "No origin decision or pricing.",
        f"إندونيسيا · {code} · {day}. قاعدة المنتج غير مؤكدة. بدائل القاعدة العامة مشروطة. "
        "لا قرار منشأ ولا تسعير.",
    ]
    if measured:
        value = _brief(totals.non_originating)
        summary[0] += f" AED {value} treated as non-originating."
        summary[1] += f" احتُسبت مواد بقيمة {value} درهم كمواد غير منشئة."
    details = list(_details(shipment, observed, shift, stale, measured, invalid, blocked, processing))
    next_step = [
        f"PMK 88/2023 Art. 4(3) puts any listed product rule first. Ask Indonesian Customs which rule "
        f"applies to {code} on {day}, or to confirm it is unlisted. An advance origin ruling (PKBSI) "
        "is specific to the applicant and facts.",
        f"المادة 4(3) من PMK 88/2023 تعطي الأولوية لأي قاعدة خاصة بالمنتج. اطلب من الجمارك الإندونيسية "
        f"تحديد القاعدة السارية للبند {code} في {day} أو تأكيد عدم إدراجه. قرار المنشأ المسبق (PKBSI) "
        "يخصّ مقدّم الطلب والوقائع المعروضة.",
    ]
    control = national_data.digest(["ID-general-1", observed["origin_sha256"], observed["control"],
                                    authority.national["shipment_policy"], code, day, _PKB_SHA, _AR_SHA])
    return {
        "status": "inputs_required" if pending else "general_only",
        "code": code, "on": day, "planning": observed["planning"], "private": True,
        "eligibility_determined": False, "use_for_pricing": False,
        "summary": summary, "details": details, "next": next_step, "shift": shift, "content": measured,
        "unverified_lines": stale, "invalid_cost_lines": invalid, "blocked_bases": blocked,
        "sources": list(_sources(rule)), "assumptions": rule["assumptions"], "control": control,
    }


def message(note):
    """Bilingual text for the owner only. Keep all caveats with the amounts."""
    if (not note or note.get("private") is not True or note.get("eligibility_determined") is not False
            or note.get("use_for_pricing") is not False):
        return ["", ""]
    rows = [note["summary"], *note["details"], note["next"]]
    return ["\n".join(row[lang] for row in rows) for lang in (0, 1)]
