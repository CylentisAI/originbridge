"""Evidence requests and a private commercial pre-check. Never an outreach channel."""
from __future__ import annotations

from datetime import timedelta
from decimal import Decimal
import re

from cepa.discovery.parts import _GROUPS, _ALIASES
from cepa.schedules import calendar_day

_SHAREABLE = set(_GROUPS) | set(_ALIASES) | {
    "valve_body", "valve_casting", "nbr", "hnbr", "fkm", "viton", "nand", "dram", "sram", "ddr4", "ddr5", "cmos", "sdram", "t6", "t5", "316l", "316", "304", "304l", "317", "317l", "321", "347", "410", "430", "904l", "6063", "6061", "7075", "hdpe", "pvc", "epdm",
    "abs", "ldpe", "pe", "dc", "ac", "ev", "uv", "oled", "smt", "led", "bopp", "iso", "bilingual"}
_AR = {k: next((x for x in v.split() if re.fullmatch("[ء-ي]+", x)), k.upper() if len(k) <= 4 else k)
       for k, v in {**_GROUPS, **_ALIASES}.items()}
_AR.update({"assembly": "تجميعة", "subassembly": "تجميعة فرعية", "premachined": "مشغّل مسبقاً",
            "rough": "خشن", "machined": "مشغّل", "stainless": "مقاوم للصدأ", "instrument": "أجهزة القياس",
            "airless": "بدون هواء", "bottle": "عبوة", "closure": "غطاء", "pump": "مضخة",
            "outer": "خارجي", "profile": "مقطع", "aluminium": "ألمنيوم", "printed": "مطبوع",
            "lotion": "لوشن", "pet": "PET", "architectural": "معماري", "plastic": "بلاستيك",
            "valve_body": "جسم صمام", "valve_casting": "مسبوكة صمام", "casting": "مسبوك",
            "oring": "حلقة مانعة للتسرب", "preform": "قالب أولي", "rebar": "حديد تسليح",
            "steel": "فولاذ", "tray": "حامل", "cable": "كابل",
            "foil": "رقائق معدنية", "check": "عدم رجوع", "globe": "كروي المقعد",
            "pcb": "لوحة دوائر مطبوعة", "semiconductor": "أشباه الموصلات", "serum": "مصل تجميل",
            "enclosure": "حاوية معدنية", "housing": "غلاف", "brass": "نحاس أصفر",
            "epdm": "EPDM", "ceramic": "سيراميك", "rubber": "مطاط", "filter": "مرشح"})

_AR.update({"nonwoven": "غير منسوج", "uncoated": "غير مطلي", "unprinted": "غير مطبوع",
            "uninsulated": "غير معزول", "nonsterile": "غير معقم", "seamless": "بدون لحام",
            "unroasted": "غير محمص", "solid": "صلب", "liquid": "سائل", "adhesive": "لاصق",
            "kernel": "لب", "granule": "حبيبات", "hazelnut": "البندق", "raw": "خام",
            "ghee": "سمن", "conductor": "موصل", "tape": "شريط", "bronze": "برونز"})

_ISSUES = {
    "confirm_lot": ("Confirm quantity and units", "تحقق من الكمية والوحدات"),
    "partial_line": ("Part of the line only", "الرد يغطي جزءاً من البند"),
    "quantity": ("Quantity mismatch", "الكمية غير مطابقة"),
    "moq": ("Check order minimum", "راجع الحد الأدنى للطلب"),
    "lead_time": ("Missing delivery time", "مدة التسليم غير مذكورة"),
    "late": ("Delivery misses the deadline", "التسليم بعد المهلة"),
    "over_budget": ("Above the extra cost limit", "التكلفة الإضافية تتجاوز الحد"),
    "quote_validity": ("Check quote validity", "تحقق من صلاحية العرض"),
    "price": ("Check price basis", "تحقق من أساس السعر"),
    "cost_scope": ("Check included charges", "تحقق من التكاليف المشمولة"),
    "unsafe": ("Untrusted instructions", "تعليمات غير موثوق بها"),
    "withdrawn": ("Offer withdrawn", "عرض مسحوب"),
    "optout": ("Request to stop contact", "طلب إيقاف التواصل"),
    "refusal_unclear": ("Clarify conflicting terms", "تحقق من تعارض الشروط"),
    "refused": ("Request declined", "طلب مرفوض"),
    "identity": ("Different offer or supplier", "عرض أو مورد مختلف"),
    "uncertain": ("Unclear terms", "الشروط غير واضحة"),
    "unreadable": ("Unreadable reply", "الرد غير مقروء"),
    "scope": ("Check which item is covered", "تحقق من المكوّن المشمول"),
    "origin_conflict": ("Conflicting origin claims", "تعارض في بيانات المنشأ"),
    "document_conflict": ("Sources disagree", "تعارض بين المصادر"),
    "charges": ("Charges unresolved", "الرسوم غير محددة"),
    "validity": ("Check declaration validity", "تحقق من صلاحية الإقرار"),
    "expired_terms": ("Update expired terms", "جدّد الشروط المنتهية"),
}


def issue_labels(flags, ar):
    unknown = ("Confirm remaining terms", "تحقق من بقية الشروط")
    return list(dict.fromkeys(_ISSUES.get(flag, unknown)[ar] for flag in flags))


def _technical(word):
    if word in {"premachined", "subassembly", "slipon"}:
        return {"premachined": "pre-machined", "subassembly": "sub-assembly", "slipon": "slip-on"}[word]
    if word in {"pet", "hdpe", "ldpe", "pvc", "pcb", "epdm", "bopp", "t6", "t5", "316l", "304l", "317l", "904l", "nbr",
                "pe", "dc", "ac", "ev", "uv", "oled", "smt", "led", "iso", "abs", "nand", "dram", "sram", "ddr4",
                "ddr5", "cmos", "sdram", "hnbr", "fkm", "petg", "pmma", "pc", "cpvc", "upvc"} or re.fullmatch(r"(?:dn|pn|ip|m|pco)\d+", word):
        return word.upper()
    return word.replace("_", " ")


def _current_terms(case, line, day):
    from cepa.negotiation_policy import elapsed
    spec = (case or {}).get("_negotiation") or {}
    terms = spec.get("terms") or {}
    if (not terms or spec.get("status") not in {"active", "draft"}
            or case.get("target_line_id") != line):
        return {}, False
    if elapsed(case, terms, day):
        return {}, True
    return terms, False


_AR.update({"coconut": "جوز الهند", "sunflower": "دوار الشمس", "nondairy": "خالٍ من الألبان",
            "screwtop": "لولبي", "fliptop": "مفصلي", "whole": "كامل الدسم", "skimmed": "منزوع الدسم",
            "glove": "قفاز", "raw": "خام", "transparent": "شفاف", "corrugated": "مموّج",
            "length": "طول", "height": "ارتفاع", "width": "عرض", "neck": "عنق",
            "diameter": "قطر", "thickness": "سماكة", "od": "قطر خارجي", "id": "قطر داخلي",
            "class": "فئة الضغط", "valves": "عدد الصمامات", "direct": "مباشر", "remote": "بعيد", "mount": "تركيب",
            "size": "مقاس", "pitch": "خطوة السن", "cotton": "قطن",
            "use": "لاستخدام", "exclude": "بدون", "additional": "إضافي", "optional": "اختياري",
            "ambiguous_material": "عدة خامات محتملة", "incompatible_accessory": "ملحق غير متوافق",
            "butter_type": "نوع الزبدة", "animal": "منتج حيواني", "plantbased": "نباتي"})
_TOKEN = re.compile(
    r"(?:(?:dn|pn|ip|m)[0-9]{1,4}|pco[0-9]{4}|[0-9]{2,3}/[0-9]{2,3}|"
    r"(?:[0-9]{1,6}(?:\.[0-9]{1,5})?x){0,3}[0-9]{1,6}(?:\.[0-9]{1,5})?(?:ml|mm2?|g|um|nf|w|amp|v|bar|hz|gsm|pc))")
_DIM = {"neck", "length", "width", "height", "thickness", "od", "id", "pitch", "diameter"}


def _safe(w):
    if w in _SHAREABLE or _TOKEN.fullmatch(w):
        return True
    tag, _, token = w.partition(":")
    return ((tag in _DIM and _TOKEN.fullmatch(token))
            or tag in {"class", "valves"} and re.fullmatch(r"[1-9][0-9]{0,3}", token)
            or tag == "size" and re.fullmatch(r"x{0,3}[sml]", token)
            or tag == "exclude" and bool(_TOKEN.fullmatch(token))
            or tag in {"exclude", "use", "additional"} and token in _SHAREABLE)


def term(word, ar=False):
    """Display a component property. Only whitelist-approved terms may enter drafts."""
    tag, sep, token = word.partition(":")
    if sep and tag in _DIM | {"class", "valves", "size", "exclude", "use", "additional", "optional"}:
        prefix = _AR.get(tag, tag) if ar else {"use": "for", "exclude": "without"}.get(tag, tag)
        return prefix + " " + (token.upper() if tag == "size" else term(token, ar))
    if "-" in word:
        name, key = word.split("-", 1)
        if name in _GROUPS:
            return term(name, ar) + " " + term(key, ar)
    return _AR.get(word, _technical(word)) if ar else _technical(word)


def _label(part, arabic):
    key = part["key"]
    if key not in _SHAREABLE:
        return "[أضف اسم القطعة والمواصفات]" if arabic else "[add exact part and specification]"
    accessories = part.get("included", [])
    keys = {item["key"] for item in accessories}
    words = [w for w in part["specifications"] if w.split("-", 1)[0] not in keys]
    terms = [w for w in words if _safe(w)]
    omitted = len(words) != len(terms)
    if key == "valve_body":
        terms = [x for x in terms if x not in {"valve", "body"}]
    if "premachined" in terms:
        terms = [x for x in terms if x != "machined"]
    if key == "valve_casting":
        terms = [x for x in terms if x not in {"valve", "casting"}]
    if "plastic" in terms and set(terms) & {"pet", "petg", "hdpe", "polypropylene", "ldpe", "pvc", "pc", "pmma"}:
        terms.remove("plastic")
    if "metal" in terms and len(terms) > 1:
        terms.remove("metal")
    if "polyethylene" in terms and set(terms) & {"ldpe", "hdpe"}:
        terms.remove("polyethylene")
    if "pvc" in terms and set(terms) & {"cpvc", "upvc"}:
        terms.remove("pvc")
    if key == "rebar" and arabic:
        terms = [w for w in terms if w != "steel"]
    ends = [w for w in terms if ":" in w or _TOKEN.fullmatch(w)]
    other = [w for w in terms if w not in ends]
    name = {"oring": "O-ring"}.get(key, _technical(key))
    # Keep construction, mounting and casting phrases together. A drawing
    # and a confirmed assembly are still necessary for any substitution.
    prefixes, suffixes = [], []
    def take(*tokens):
        if set(tokens).issubset(other):
            for token in tokens:
                other.remove(token)
            return True
        return False
    for assembly in ("assembly", "subassembly"):
        if take(assembly):
            suffixes.append(term(assembly, arabic))
    if key == "valve_body" and take("rough", "casting"):
        suffixes.append("من مسبوكة خام" if arabic else "(rough casting)")
    if key == "manifold":
        for mounting in ("remote", "direct"):
            if take(mounting, "mount"):
                prefixes.append(("تركيب " + term(mounting, True)) if arabic else mounting + " mount")
        for token in tuple(ends):
            if token.startswith("valves:"):
                take("valve")
                ends.remove(token)
                prefixes.append(term(token, True) if arabic else token.split(":")[1] + "-valve")
    if key == "flange":
        for kind, qualifier in (("weld", "neck"), ("raised", "face"), ("flat", "face")):
            if take(kind, qualifier):
                prefixes.append((" ".join(term(w, arabic) for w in (kind, qualifier))))
    if take("stainless", "steel"):
        prefixes.insert(0, "فولاذ مقاوم للصدأ" if arabic else "stainless steel")
    grades = [v for v in other if re.fullmatch(r"[0-9]{3,4}l?", v)]
    other = [v for v in other if v not in grades]
    attributes = [*map(term, grades), *prefixes, *(term(w, arabic) for w in other)]
    result = (" ".join([term(key, True), *attributes, *suffixes, *(term(w, True) for w in ends)]).replace("_", " ")
              if arabic else " ".join([*attributes, name, *suffixes, *map(term, ends)]))
    if part.get("shared"):
        result += (" (يرجى تأكيد مادة التجميعة المشتركة)" if arabic else " (confirm the common assembly material)")
    if accessories:
        result += (" مع " if arabic else " with ") + (" و" if arabic else " and ").join(
            _label(acc, arabic) for acc in accessories)
    if omitted:
        result += " [أضف المواصفات المتبقية]" if arabic else " [add remaining specifications]"
    return result


def brief(result, lead, case=None):
    if not lead or lead["holds"] or not lead["matches"]:
        return None
    focus = result["request"].get("focus")
    matched = [m["part"] for m in lead["matches"] if not m["reason"] and focus in (None, m["part"])]
    partial = len(matched) != len(result["parts"])
    parts = [result["parts"][i] for i in matched]
    if not parts:
        return None
    materials = ", ".join(_label(p, False) for p in parts)
    arabic = "، ".join(_label(p, True) for p in parts)
    bundled = (any(m.get("supplied_with") in matched for m in lead["matches"])
               or any(part.get("included") for part in parts))
    if bundled:
        materials += " (as one assembled unit, confirm compatibility and the exact SKU)"
        arabic += " (كوحدة مجمّعة واحدة، يرجى تأكيد التوافق ورمز الصنف)"
    # Only echo public product references from the selected company's own
    # product page. A licence number or a different variant is not a SKU.
    vendor_pages = {s["source_id"] for s in lead["sources"] if s["kind"] == "company"}
    references = list(dict.fromkeys(m["reference"] for m in lead["matches"]
                       if m["part"] in matched and m["source_id"] in vendor_pages
                       and re.fullmatch(r"(?=[A-Z0-9./_ -]{2,40}$)(?=.*\d)[A-Z0-9][A-Z0-9./_ -]*", m.get("reference") or "")))
    if references:
        ids = ", ".join(references)
        materials += f". Please confirm the catalogue reference {ids}"
        arabic += f". يرجى تأكيد مرجع المنتج {ids}"
    terms, _ = _current_terms(case, result["request"]["line"], calendar_day(result["checked"]))
    qty = terms.get("quantity") if not partial else None
    by = terms.get("deliver_by") or (case or {}).get("deliver_by")
    if by and calendar_day(by) < calendar_day(result["checked"]):
        by = None
    quantity = f"{qty} {terms['unit']}" if qty else None
    context = result.get("context", {})
    if not case and not partial and context.get("units"):
        quantity = f"{context['units']} units"
    if context.get("number_to_confirm"):
        materials += " [confirm quantity and units]"
        arabic += " [تأكيد الكمية والوحدة]"
    detail = f" for {quantity}" if quantity else ""
    detail_ar = f" للكمية {quantity.replace(' units', ' وحدة')}" if quantity else ""
    deadline = f" by {by}" if by else ""
    deadline_ar = f" قبل {by}" if by else ""
    prefix = ("Please identify the actual manufacturer, the registered business name and the factory address."
              if "identify_maker" in lead["follow_up"] else
              "Please confirm your registered company name and the factory address for these parts.")
    en = (f"Non-binding enquiry{detail} — {materials}.\n"
          f"{prefix} Can you supply the exact specification{deadline}? Please send a technical sheet, "
          "sample options, conformity certificates and an itemised quote in AED with freight, tooling, MOQ, "
          "capacity, lead time and quote expiry. For each component, specify the country of manufacture "
          "and supply a signed, dated origin declaration with its validity. No order or purchase commitment.")
    ar = (f"استفسار غير ملزم{detail_ar} — {arabic}.\n"
          f"يرجى تحديد الجهة المصنّعة واسمها المسجّل وعنوان المصنع. هل يمكنكم توفير المواصفات المطلوبة{deadline_ar}؟ "
          "نرجو إرفاق ورقة المواصفات وخيارات العيّنات وشهادات المطابقة وعرض مفصّل بالدرهم يشمل الشحن والقوالب "
          "والحد الأدنى للطلب والطاقة ومدة التوريد وصلاحية العرض. يرجى ذكر بلد التصنيع لكل مكوّن "
          "وإرفاق إقرار منشأ موقّع ومؤرّخ مع تاريخ صلاحيته. هذا ليس طلب شراء أو تعهداً بالشراء.")
    return {"en": en, "ar": ar, "parts": matched, "only_part_of_line": partial,
            "assembled": bundled, "references": references, "needs_detail": "[" in materials, "delivery_requested": by, "quantity_requested": quantity, "sent": False,
            "exact_specification_required": True, "origin_confirmed": False}


def inspect_reply(*, case, need, lead, text, day):
    """Read the same private negotiation facts without creating a mandate or a booked quote."""
    from cepa.channel_input import Incoming, opted_out
    from cepa.negotiation_terms import parse_reply
    if not case or not need.line or not lead or not text.strip() or lead["holds"]:
        raise ValueError("Choose a current lead and line, then supply an uncommitted response.")
    row = next(r for r in case["original_shipment"]["bom_lines"] if r["line_id"] == need.line)
    terms, expired = _current_terms(case, need.line, day)
    partial = bool(lead["missing_parts"] or (need.focus is not None and len(lead["matches"]) > 1))
    if partial:
        terms = {}
    mandate = {"unit": "lots", "quantity": 1, "allow_partial": False,
               "quality": need.component, **terms}
    event = Incoming(mid="private-research", text=text)
    parsed = parse_reply(event, day=day, mandate=mandate, case_id=case["case_id"], sid=lead["id"], line_id=need.line)
    checks = list(parsed["issues"])
    if opted_out(text):
        checks.insert(0, "optout")
    if any(k in checks for k in ("optout", "withdrawn", "refused")):
        # The exporter is showing us a copy. Surface the stop immediately,
        # without treating it as an authenticated change to either party.
        checks = [k for k in checks if k in {"optout", "withdrawn", "refused", "unsafe", "identity"}]
        return {"status": "hold", "flags": checks, "no_follow_up": True,
                "labels": {"en": issue_labels(checks, False), "ar": issue_labels(checks, True)},
                "total_aed": None, "extra_aed": None, "delivery_days": None, "deliver_by": None,
                "required": [], "reply_hash": parsed["sha256"], "recorded_as_offer": False,
                "contacted": False, "origin_confirmed": False}
    withheld = any(v in checks for v in ("unsafe", "identity", "unreadable", "refusal_unclear", "price",
                                          "document_conflict", "uncertain", "scope"))
    by = min(calendar_day(case["deliver_by"]), calendar_day(mandate.get("deliver_by", case["deliver_by"])))
    by -= timedelta(days=mandate.get("minimum_slack_days", 0))
    extra_limit = min([v for v in (case.get("max_extra_aed"), terms.get("max_extra_aed")) if v is not None],
                      default=None)
    if expired:
        checks.append("expired_terms")
    if not terms:
        checks.append("confirm_lot")
    if terms and parsed["quantity"] != mandate["quantity"]:
        checks.append("quantity")
    if not parsed["moq"] or (terms and parsed["moq"] > mandate.get("max_moq", mandate["quantity"])):
        checks.append("moq")
    if parsed["days"] is None:
        checks.append("lead_time")
    elif parsed["days"] > (by - day).days:
        checks.append("late")
    if not parsed["quote_until"] or calendar_day(parsed["quote_until"]) < day:
        checks.append("quote_validity")
    if partial:
        checks.append("partial_line")
    if not parsed["total_aed"]:
        checks.append("price")
    if parsed["charges"]:
        checks.append("cost_scope")
    # Time and price can both fail on the same quote. Withhold arithmetic
    # only when the price or comparison basis is ambiguous.
    comp = (not withheld and not partial and parsed["total_aed"] and terms
            and parsed["quantity"] == mandate["quantity"] and not parsed["charges"]
            and not (set(checks) - {"late", "quote_validity", "lead_time", "moq"}))
    delta = None
    if comp:
        delta = float(Decimal(str(parsed["total_aed"])) - Decimal(str(row["cost_aed"])))
        if extra_limit is not None and delta > extra_limit:
            checks.append("over_budget")
    return {"status": "hold" if checks else "review", "flags": list(dict.fromkeys(checks)), "no_follow_up": False,
            "labels": {"en": issue_labels(checks, False), "ar": issue_labels(checks, True)},
            "total_aed": None if withheld else parsed["total_aed"], "extra_aed": delta,
            "delivery_days": None if withheld else parsed["days"], "deliver_by": by.isoformat(),
            "required": ["business_identity", "factory_site", "exact_specification", "origin_documents",
                         "sanctions_and_ownership", "permission_to_contact"],
            "reply_hash": parsed["sha256"], "recorded_as_offer": False, "contacted": False, "origin_confirmed": False}
