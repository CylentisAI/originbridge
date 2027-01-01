"""Read-only Indonesian import evidence for UAE-origin consideration.

This module cannot select a product subentry, establish origin, check live
quota use, issue a certificate or establish a saving. Explicit illustrations
are separate from any verified tariff or case outcome.
"""
from __future__ import annotations

from copy import deepcopy
from datetime import date
from functools import lru_cache
import math

from cepa import national_data as db
from cepa import indonesia_law


FILE = "id-customs-v1.json"
ENTRY = date(2023, 9, 1)
CERTIFICATE = date(2025, 1, 1)
END_PLASTICS_QUOTA = date(2033, 1, 1)
TEMP_START = date(2026, 10, 9)
# Article 4B specifies six months from effectiveness. This is an exclusive
# screening boundary. The importer must check the end and any extension.
TEMP_RECHECK = date(2027, 4, 9)
CONSULTATION = date(2026, 8, 8)


def pins():
    return {FILE: db.MANIFEST["checks"][FILE], **indonesia_law.pins()}


@lru_cache(maxsize=1)
def _edition():
    data = db.checked(FILE, pins()[FILE])
    if (data["schema"] != 1 or data["direction"] != "AE to ID"
            or data["schedule_sha256"] != db.MANIFEST["markets"]["ID"]["sha256"]
            or data["quota_sha256"] != db.MANIFEST["checks"]["id-allocations.json"]
            or data["periods"] != db.ID_TERMS["periods"]
            or db.ID_TERMS["entry"] != ENTRY.isoformat()):
        raise RuntimeError("Mismatched Indonesian import evidence")
    sources = data["sources"]
    for key, tag in (("schedule", "pmk87"), ("origin", "pmk88"), ("temporary", "pmk68")):
        if any(sources[key][f] != db.ID_STAGING["sources"][tag][f] for f in ("sha256", "url")):
            raise RuntimeError("Mismatched Indonesian primary source")
    exact = {}
    for code, page, _, _, rates, flag in db._rows("ID"):
        if flag == "locator":
            continue
        if (code in exact or (flag == "split") != (code in data["splits"])
                or (flag == "quota") != (code in db.QUOTAS)
                or (flag in ("quota", "split") and rates)):
            raise RuntimeError("Mismatched Indonesian classification")
        exact[code] = (len(exact) + 1, page)
    if (len(exact) != 11_414 or set(db.ID_VISUAL["split"]) != data["splits"].keys()
            or data["trade"].keys() != {k for k, v in db.QUOTAS.items() if v["group"] == 2}
            or set(data["plastics"]) != {k for k in db.QUOTAS if k.startswith("39")}
            or len(data["kbli"]) != 34):
        raise RuntimeError("Incomplete Indonesian customs register")
    for code, row in data["splits"].items():
        if exact[code] != (row["serial"], row["page"]):
            raise RuntimeError("Indonesian split entry moved")
        for n, alt in enumerate(row["alternatives"]):
            if (alt["serial"] != str(row["serial"]) + "abc"[n]
                    or alt["page"] not in (row["page"], row["page"] + 1)
                    or len(alt["rates"]) != len(data["periods"]) or len(alt["description"]) != 2
                    or not all(type(v) in (int, float) and math.isfinite(v)
                               and 0 <= v <= 100 for v in alt["rates"])):
                raise RuntimeError("Malformed Indonesian split variant")
    return data, exact


def references():
    """Additional source register entries. Web notices have no PDF range."""
    return [{**source, "pages": [1, source["pages"]] if source["pages"] else []}
            for key, source in _edition()[0]["sources"].items()
            if key not in ("schedule", "origin")] + indonesia_law.references()


def coverage():
    data, exact = _edition()
    branches = [alt for row in data["splits"].values() for alt in row["alternatives"]]
    return {
        "identified_lines": len(exact),
        "split_headings": len(data["splits"]),
        "split_subentries": len(branches),
        "split_cells": sum(len(r["rates"]) for r in branches),
        "quota_lines": len(db.QUOTAS),
        "trade_lines": len(data["trade"]),
        "trade_pools": len({db.ID_TERMS["lines"][k]["pool"] for k in data["trade"]}),
        "plastics_lines": len(data["plastics"]),
        "plastics_sectors": len(data["kbli"]),
        "temporary_lines": len(data["temporary"]),
        "remedy_checks": len(data["investigation"]),
        **indonesia_law.coverage(),
    }


def _source(key, page):
    info = _edition()[0]["sources"][key]
    if ((page is None) != (info["pages"] is None)
            or page is not None and not 1 <= page <= info["pages"]):
        raise ValueError("Invalid Indonesian source page")
    url = info["url"] + (f"#page={page}" if page is not None else "")
    return {"title": info["title"], "url": url, "page": page, "sha256": info["sha256"]}


def _add(terms, key, en, ar, *cites):
    sources = [_source(*c) for c in cites]
    terms["checks"].append({"id": key, "summary": [en, ar], "sources": sources})
    terms["sources"].extend(s for s in sources if s not in terms["sources"])


def _origin(terms):
    _add(terms, "origin",
         "Check the current product rule first. PMK 88 art. 4 lists alternatives for goods with foreign inputs, subject to any product rule. No product rule has been confirmed here.",
         "تحقق أولاً من قاعدة المنتج السارية. تحدد المادة 4 من PMK 88 بدائل للسلع ذات المدخلات الأجنبية تخضع لأي قاعدة خاصة بالمنتج. لم نتحقق من قاعدة المنتج هنا.",
         ("origin", 8))
    _add(terms, "certificate_of_origin",
         "Check signed English Form IUAE for each item. Standard issue is by day five after shipment or export. Later issue within twelve months requires the retrospective mark in box 14. Check the twelve-month validity at import registration.",
         "راجع نموذج IUAE الموقّع بالإنجليزية لكل صنف. يصدر عادة حتى اليوم الخامس بعد الشحن أو التصدير. يتطلب الإصدار اللاحق خلال 12 شهراً تأشير الخانة 14 بأثر رجعي. تحقق من صلاحية النموذج لمدة 12 شهراً عند تسجيل الاستيراد.",
         ("origin", 9), ("origin", 10), ("origin", 13))
    _add(terms, "declaration",
         "On a standard BC 2.0 declaration enter facility code 74, the Form IUAE reference and date. Check special-zone filings separately. For third-party invoices check boxes 10 and 13, including the exception if the invoice is pending.",
         "في بيان BC 2.0 العادي أدخل رمز التسهيل 74 ومرجع نموذج IUAE وتاريخه. راجع إجراءات المناطق الخاصة منفصلة. لفواتير الطرف الثالث راجع الخانتين 10 و13 وحالة الفاتورة المعلّقة.",
         ("origin", 25), ("origin", 11))
    _add(terms, "filing",
         "For filings other than exchanged e-Forms, confirm the customs lane. Red has one day after SPJM. Green has three days after SPPB, and MITA or AEO has five. Count working days unless the office is designated 24/7. Customs can require originals within one day of its request.",
         "للتقديم بغير النماذج المتبادلة إلكترونياً، تحقق من المسار الجمركي. الأحمر يوم واحد بعد SPJM، والأخضر 3 أيام بعد SPPB، ولدى MITA أو AEO خمسة أيام. تُحسب أيام العمل إلا في المكاتب المعتمدة للعمل على مدار الساعة طوال الأسبوع. قد تطلب الجمارك الأصل خلال يوم من الطلب.",
         ("filing", 5), ("filing", 6), ("filing", 7), ("filing", 8))
    _add(terms, "transit",
         "For transit through another country, document the route and why it was needed. Show no sale, consumption or processing beyond unloading, reloading and preservation. Retain a through transport document or equivalent supporting proof.",
         "للعبور ببلد ثالث، وثّق المسار وسبب الحاجة إليه وأثبت عدم البيع أو الاستهلاك أو المعالجة بخلاف التفريغ وإعادة التحميل والحفظ. احتفظ بوثيقة نقل شاملة أو دليل مؤيد مماثل.",
         ("origin", 8), ("origin", 9))


def _quota(terms, code, when, data):
    group = db.QUOTAS[code]["group"]
    terms["quota_group"] = group
    if terms["phase"] == "quota_removed":
        _add(terms, "removed",
             "The published schedule removes this plastics quota from 2033. Verify successor measures, origin and the general duty on the import date.",
             "يلغي الجدول المنشور حصة البلاستيك هذه بدءاً من 2033. تحقق من التدابير اللاحقة والمنشأ والرسم العام في تاريخ الاستيراد.",
             ("schedule", db.QUOTAS[code]["page"]))
        return
    if terms["kind"] == "trade_quota":
        entry = data["trade"][code]
        terms["trade_serial"] = entry["serial"]
        _add(terms, "trade",
             "Check the shared or individual balance in SINSW. The importer files on a first-come basis with code 74, manifest number and date, quota HS, quantity and unit. Check separate controls for restricted goods.",
             "تحقق من الرصيد المشترك أو الفردي في SINSW. يقدم المستورد الطلب حسب أسبقية الوصول بالرمز 74 ورقم البيان العام وتاريخه وبند الحصة والكمية والوحدة. راجع قيود الاستيراد المنفصلة.",
             ("trade", entry["page"]), ("trade", 5), ("origin", 25))
        _add(terms, "trade_result",
             "A complete filing over quota can receive the out-of-quota terms with valid origin proof. Other failed checks or missing proof can mean general duty. Confirm treatment with Customs before splitting a consignment.",
             "قد يسري رسم خارج الحصة عند تجاوزها مع اكتمال البيانات وثبوت المنشأ. قد يؤدي نقص الإثبات أو فشل التحقق الآخر إلى الرسم العام. أكد المعاملة مع الجمارك قبل تقسيم الشحنة.",
             ("trade", 6))
    elif terms["phase"] == "first_come":
        _add(terms, "plastics_initial",
             "Through 2024, first-come SINSW validation used the declaration, facility code, manifest number and date, quota HS, quantity and unit. No separate quota certificate was required. Check origin and out-of-quota treatment.",
             "حتى نهاية 2024 كان SINSW يتحقق حسب أسبقية التقديم من البيان ورمز التسهيل ورقم البيان العام وتاريخه وبند الحصة والكمية والوحدة. لم تكن هناك حاجة لشهادة حصة مستقلة. تحقق من المنشأ والمعاملة خارج الحصة.",
             ("industry", 5), ("industry", 6))
    else:
        _add(terms, "plastics_certificate",
             "For 2025–2032 check the importer’s first-come allocation and a separate QR quota certificate per import. Apply through SINSW with SKVI, the materials list, invoice and UAE packing list. Check the certificate against the goods.",
             "للفترة 2025–2032 تحقق من تخصيص المستورد حسب أسبقية التقديم ومن شهادة حصة ذات رمز QR لكل عملية استيراد. يقدم الطلب عبر SINSW مع SKVI وقائمة المواد والفاتورة وقائمة التعبئة الإماراتية. طابق الشهادة مع البضاعة.",
             ("industry", 5), ("industry", 7), ("industry", 19))
        _add(terms, "plastics_expiry",
             "The quota certificate must be valid at customs registration. Check 30 days from issue or 31 December for December issues. No certificate or an exhausted quota leads to out-of-quota terms if origin qualifies. Without origin proof check general duty.",
             "يجب أن تكون شهادة الحصة سارية عند التسجيل الجمركي. راجع مهلة 30 يوماً من الإصدار، أو 31 ديسمبر لشهادات ذلك الشهر. دون الشهادة أو عند نفاد الحصة تسري شروط خارج الحصة إذا ثبت المنشأ. وإلا فتحقق من الرسم العام.",
             ("industry", 8), ("industry", 5))
        _add(terms, "plastics_sector",
             "Confirm the industrial user, contract where needed and precise KBLI 2020 activity in Annex II, pp. 20–26. Industrial verification covers capacity and intended use. Check the SKVI, reporting and final verification separately.",
             "تحقق من المستخدم الصناعي والعقد عند اللزوم والنشاط الدقيق وفق KBLI 2020 في الملحق الثاني، الصفحات 20–26. يشمل التحقق الصناعي الطاقة والاستخدام المقصود. راجع SKVI والإبلاغ والتحقق النهائي كلّاً على حدة.",
             ("industry", 10), ("industry", 20), ("industry", 11), ("industry", 12), ("industry", 13))
    if when >= CONSULTATION:
        _add(terms, "consultation",
             "Trade ministers discussed quota and transshipment issues on 7 August 2026. Check current instructions. The meeting report establishes no allocation or change in rates.",
             "بحث وزيرا التجارة مسائل الحصص وإعادة الشحن في 7 أغسطس 2026. راجع التعليمات السارية. لا يثبت تقرير الاجتماع تخصيص حصة أو تغييراً في الرسوم.",
             ("consultation", None))


def _special(terms, code, when, data):
    if code in data["temporary"] and when >= TEMP_START:
        if when < TEMP_RECHECK:
            _add(terms, "ordinary_zero",
                 "PMK 68 art. 4B sets general duty at 0% for six months from 9 October 2026. Check the exact date and product scope first. No positive basic-duty saving if it applies.",
                 "تحدد المادة 4B من PMK 68 الرسم العام بنسبة 0٪ لستة أشهر من 9 أكتوبر 2026. تحقق من التاريخ الدقيق ونطاق المنتج أولاً. لا يوجد وفر في الرسم الأساسي إذا انطبق الإعفاء.",
                 ("temporary", 3), ("effective", None), ("schedule", 5))
        else:
            _add(terms, "ordinary_recheck",
                 "The six-month ordinary-duty measure began on 9 October 2026. Check expiry, extension and the current rate. The temporary zero has not been carried forward.",
                 "بدأ التدبير المؤقت للرسم العام في 9 أكتوبر 2026 لمدة ستة أشهر. تحقق من انتهائه أو تمديده ومن النسبة السارية. لم نمدد النسبة الصفرية المؤقتة.",
                 ("temporary", 3), ("effective", None))
    if code in data["investigation"]:
        _add(terms, "anti_dumping",
             "Check any anti-dumping order on UAE polypropylene copolymers other than liquids or pastes. KADI lists an investigation for 3902.30.90. This alone establishes no duty or amount.",
             "تحقق من أي قرار لمكافحة الإغراق على بوليمرات البروبيلين المشتركة الإماراتية عدا السوائل والعجائن. تسجل KADI تحقيقاً للبند 3902.30.90. لا يثبت التحقيق وحده فرض رسم أو مبلغه.",
             ("kadi", None))


def _phase(kind, when):
    if when < ENTRY:
        return "before_entry"
    if kind == "split":
        return "description_check"
    if kind == "trade_quota":
        return "first_come"
    if kind == "plastics_quota":
        if when >= END_PLASTICS_QUOTA:
            return "quota_removed"
        return "certificate" if when >= CERTIFICATE else "first_come"
    return "ordinary"


def detail(code, when):
    """Return controls for a national line, never a selected subentry or grant."""
    data, exact = _edition()
    if not isinstance(code, str) or code not in exact:
        return None
    if type(when) is not date:
        raise ValueError("Provide the date of the Indonesian import registration.")
    serial, page = exact[code]
    kind = ("split" if code in data["splits"] else
            "trade_quota" if code in data["trade"] else
            "plastics_quota" if code in data["plastics"] else "ordinary")
    index = min(when.year - ENTRY.year, 10) if when >= ENTRY else None
    terms = {
        "code": code, "serial": serial, "date": when.isoformat(), "kind": kind,
        "label": label(code), "law": indonesia_law.law(code, when),
        "period": data["periods"][index] if index is not None else None,
        "phase": _phase(kind, when), "use_for_pricing": False, "allocation_confirmed": False,
        "splits": [], "checks": [], "sources": [_source("schedule", page)],
    }
    if index is None:
        _add(terms, "before_entry",
             "The UAE agreement first applied on 1 September 2023. Check the customs registration date.",
             "بدأ تطبيق الاتفاقية مع الإمارات في 1 سبتمبر 2023. تحقق من تاريخ التسجيل الجمركي.",
             ("schedule", 5), ("origin", 21))
        return terms
    if kind == "split":
        for alt in data["splits"][code]["alternatives"]:
            ref = _source("schedule", alt["page"])
            if ref not in terms["sources"]:
                terms["sources"].append(ref)
            terms["splits"].append({**deepcopy(alt), "source": ref, "rate_pct": alt["rates"][index]})
        _add(terms, "description",
             "Check the complete parent description, conditions and exclusions. These alternatives are mutually exclusive. No subentry has been selected.",
             "راجع وصف البند الأصلي كاملاً وشروطه واستثناءاته. لا تجتمع البدائل في سلعة واحدة. لم يُحدد أي بند فرعي.",
             ("schedule", page), ("origin", 15))
    if code in db.QUOTAS:
        _quota(terms, code, when, data)
    _special(terms, code, when, data)
    _origin(terms)
    return terms


def sector(code):
    """Locate an industry description. A KBLI match alone establishes no eligibility."""
    data = _edition()[0]
    if not isinstance(code, str) or code not in data["kbli"]:
        return None
    record = data["kbli"][code]
    return {"code": code, "serial": record["serial"], "edition": "KBLI 2020",
            "sources": [_source("industry", p) for p in record["pages"]]}


def label(code):
    """Short classification label, with no interpretation of user goods."""
    return indonesia_law.label(code)


def trial(terms, inputs):
    """An explicit, unsaved tariff or general-rule illustration only."""
    return indonesia_law.trial(terms, inputs)


def guidance(terms):
    """A short bilingual handoff for the destination and case interfaces."""
    if not terms:
        return ("Confirm the Indonesian tariff line.", "تحقق من بند التعرفة الإندونيسية.")
    by_id = {c["id"]: c for c in terms["checks"]}
    for key in ("before_entry", "ordinary_zero", "ordinary_recheck", "description", "removed"):
        if key in by_id:
            return tuple(by_id[key]["summary"])
    if "anti_dumping" in by_id:
        if terms["phase"] == "certificate":
            return ("Check quota and SKVI certificates, origin and any anti-dumping order. Allocation unknown.",
                    "تحقق من شهادة الحصة وSKVI والمنشأ وأي قرار لمكافحة الإغراق. التخصيص غير معلوم.")
        return ("Check allocation, origin and any anti-dumping order. No allocation is assumed.",
                "تحقق من التخصيص والمنشأ وأي قرار لمكافحة الإغراق. لا نفترض تخصيص أي حصة.")
    if terms["phase"] == "certificate":
        return ("Confirm the SKVI and a valid quota certificate for this import. Check origin separately. Allocation unknown.",
                "أكد صلاحية SKVI وشهادة الحصة لهذه العملية. راجع المنشأ على حدة. التخصيص غير معلوم.")
    if terms["phase"] == "first_come":
        return ("Confirm first-come allocation in SINSW and valid origin proof. The published pool is not a live balance.",
                "أكد التخصيص حسب الأسبقية في SINSW وصلاحية إثبات المنشأ. الحصة المنشورة ليست الرصيد المتاح حالياً.")
    return ("Confirm the current product rule, Form IUAE and importer filing deadline. Check general duty and other charges.",
            "تحقق من قاعدة المنتج السارية ونموذج IUAE وموعد تقديم المستورد. راجع الرسم العام والرسوم الأخرى.")
