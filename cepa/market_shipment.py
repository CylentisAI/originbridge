"""Private shipment trials on the same engine used for live case decisions.

A forecast, published example or replay is never a replacement declaration,
commercial authority, saved assessment or outcome. No activity is scheduled.
"""
from __future__ import annotations

from decimal import Decimal
import re

from cepa import national, schedules
from cepa.engine import evaluate_shipment
from cepa.formula_labels import arabic, exercise_labels, route_sentence
from cepa.models import ShipmentInput
from cepa.treaties import SCREENED


_FOUNDATION = {
    "IN": {"hs":"48239090", "material_hs":"480411", "product":"Converted paper articles",
           "material":"Kraftliner", "on":"2026-12-29"},
    "AU": {"hs":"76101000", "material_hs":"760421", "product":"Fabricated aluminium window frames",
           "material":"Hollow aluminium alloy profiles", "on":"2026-12-29"},
}


def reference(corridor):
    from cepa.partner_screen import policies
    if corridor not in SCREENED:
        raise ValueError("Choose an indexed destination.")
    iso = corridor[4:]
    item = _FOUNDATION.get(iso) or policies().get(iso, {}).get("example")
    if not item:
        raise ValueError("No verified shipment exercise is available for this destination.")
    return {k: item[k] for k in ("hs", "on", "product", "material", "material_hs", "sample_origin") if k in item}


def example(corridor):
    """One fully editable, deliberately simple fictional cost sheet per market."""
    row = reference(corridor)
    declared = row.get("sample_origin")
    return ShipmentInput(
        shipment_id="EXERCISE-" + corridor[4:], scenario_kind="sample", sourcing_mode="exercise",
        exporter_name="Training workshop · fictional", exporter_zone="Dubai · demonstration",
        destination_corridor=corridor, import_country="KZ" if corridor=="UAE-EAEU" else corridor[4:],
        product_name=row["product"], product_hs_code=row["hs"], assessment_date=row["on"],
        expected_shipment_date=row["on"], expected_import_date=row["on"],
        confirmed_final_manufacture_uae=True, manufacturing_operation="substantial_manufacturing",
        fob_value_aed=100000, ex_works_value_aed=88000, customs_value_aed=112000,
        bom_lines=[dict(line_id="INPUT-01", description=row["material"], hs_code=row["material_hs"],
                        origin_country=declared or "CN", origin_verified=bool(declared),
                        cost_aed=42000, swappable=False,
                        source_reference=("Fictional originating input · declaration assumed for this exercise"
                                          if declared else "Fictional input · no supplier or evidence asserted"))])


def _summary(s, v, *, exercise):
    r = v.evidence["national"]
    day = s.import_day().isoformat()
    past = day < schedules.as_of_today().isoformat()
    if exercise:
        title = ("Fictional shipment", "شحنة افتراضية")
    elif past:
        title = ("Historical what-if", "اختبار تاريخي افتراضي")
    else:
        title = ("Shipment what-if", "اختبار افتراضي للشحنة")
    key = f"{v.corridor} · {r['display_code']} · {day}"
    en, ar = [title[0] + " · " + key], [title[1] + " · " + key]
    if v.corridor == "UAE-EAEU":
        if s.import_country == "KZ":
            en.append("Import market · Kazakhstan (KZ) only.")
            ar.append("سوق الاستيراد · كازاخستان (KZ) فقط.")
        elif r.get("member_hold"):
            en.append(r["next"][0])
            ar.append(r["next"][1])
            en.append("No case or permission changed.")
            ar.append("لم تتغير الشحنة أو الأذونات.")
            return ("\n".join(en), "\n".join(ar))
    if exercise:
        en.append(f"{s.product_name} · {s.bom_lines[0].description} AED {s.bom_lines[0].cost_aed:,.2f} · HS {s.bom_lines[0].hs_code}")
        names = exercise_labels(s)
        ar.append(f"{names['product']} · {names['material']} {s.bom_lines[0].cost_aed:,.2f} درهم · HS {s.bom_lines[0].hs_code}")
        if s.bom_lines[0].origin_verified:
            en.append("This fictional input assumes a verified UAE declaration. Prove origin for each actual lot.")
            ar.append("يفترض هذا المدخل الخيالي إقرار منشأ إماراتياً موثّقاً. أثبت منشأ كل دفعة فعلية.")
    if v.status in ("QUALIFIES", "DOES_NOT_QUALIFY"):
        if v.status=="QUALIFIES":
            en.append("Passes the modelled origin test.")
            ar.append("استوفى فحص المنشأ المبدئي.")
        else:
            traces = v.evidence.get("material_test") or {}
            en.append(route_sentence(traces))
            ar.append(route_sentence(traces, ar=True))
        en.append(v.psr_rule_code)
        ar.append(arabic(v.psr_rule_code))
        if v.status == "QUALIFIES" and (traces := v.evidence.get("material_test")):
            en.append(route_sentence(traces))
            ar.append(route_sentence(traces, ar=True))
        if v.rvc_checks:
            from cepa.engine import precise_pct
            pct = precise_pct(v.best_rvc_pct, v.best_rvc_required_pct, 4)
            en.append(f"{v.best_rvc_method} · {pct} vs {v.best_rvc_required_pct:g}%.")
            pct_ar = pct.replace("below ", "أقل من ")
            ar.append(f"{arabic(v.best_rvc_method)} · {pct_ar} والمطلوب {v.best_rvc_required_pct:g}%.")
        if v.economics["available"]:
            from cepa.import_duty import basis_text
            basis = basis_text(v.economics["comparison_basis"])
            value = f"{s.customs_value_aed:,.2f}"
            gap = f"{v.duty_at_stake_per_shipment_aed:,.2f}"
            from cepa.economics import lower_duty_message
            text = lower_duty_message(v.economics) or (
                f"Conditional duty difference AED {gap}.", f"فرق الرسم المشروط {gap} درهم.")
            en.append(f"{basis[0]} · customs value AED {value}. {text[0]}")
            ar.append(f"{basis[1]} · قيمة جمركية {value} درهم. {text[1]}")
            if v.status != "QUALIFIES" and v.duty_at_stake_per_shipment_aed:
                en.append("This difference requires qualifying origin. It is unavailable on this bill.")
                ar.append("يشترط هذا الفرق منشأً مؤهلاً. لا يتاح بناءً على التكاليف الحالية.")
            if v.swap_plans:
                opt = v.swap_plans[0]
                actions = ", ".join(a.line_id for a in opt.swaps)
                en.append(f"Check {actions} first. Modelled extra cost AED {opt.estimated_switch_cost_aed:,.2f}.")
                ar.append(f"راجع {actions} أولاً. الزيادة التقديرية {opt.estimated_switch_cost_aed:,.2f} درهم.")
        elif s.customs_value_aed is None and r["calculation_supported"]:
            en.append("Give a separate assumed customs value in AED to price this market.")
            ar.append("اذكر قيمة جمركية مفترضة مستقلة بالدرهم لحساب فرق الرسوم.")
        else:
            en.append("No duty estimate. Confirm the rates in force at customs entry.")
            ar.append("لا يوجد تقدير للرسوم. تحقق من النسب السارية عند الاستيراد.")
    elif v.status=="HOLD_MISSING_ORIGIN_FACTS" and v.blocking_questions:
        question = v.blocking_questions[0]
        en.append(question.question_en)
        ar.append(question.question_ar)
    elif v.status == "HOLD_EVIDENCE" and (manual := (v.evidence.get("material_test") or {}).get("manual_review")):
        en.append("Origin needs review. " + manual[0])
        ar.append("المنشأ يحتاج إلى مراجعة. " + manual[1])
    elif v.status=="HOLD_CLASSIFICATION":
        count = r.get("candidate_count")
        name, name_ar = national.code_format(r)
        en.append(f"Confirm the destination code ({name}). I found {count} candidate items under this family.")
        ar.append(f"أكد رمز الوجهة ({name_ar}). وجدت {count} من البنود المحتملة في هذه الفئة.")
    else:
        en.append(v.plain_english_summary[:310])
        ar.append({
            "HOLD_EVIDENCE":"راجع بيانات الإنتاج وقيم المواد وتواريخ الأدلة والمستندات قبل الاعتماد.",
            "BLOCKED_ORIGIN_CONTRADICTION":"يتعارض ادعاء المنشأ مع مستند. راجع الدليل قبل المتابعة.",
            "BLOCKED_INSUFFICIENT_OPERATION":"راجع العملية الصناعية. هذه الخطوة وحدها لا تكفي.",
            "BLOCKED_DIRECT_CONSIGNMENT":"أرفق دليل الرقابة الجمركية وعدم التلاعب أثناء العبور."
        }.get(v.status, r["next"][1]))
    if check := r.get("process_check"):
        en.append(check["note"][0])
        ar.append(check["note"][1])
    if note := v.evidence.get("indonesia_advisory"):
        en.append(note["summary"][0])
        ar.append(note["summary"][1])
    elif r.get("shipment_notice"):
        en.append(r["shipment_notice"][0])
        ar.append(r["shipment_notice"][1])
    if past:
        en.append("The date is historical. Recheck before quoting.")
        ar.append("التاريخ سابق. أعد الفحص قبل تقديم عرض.")
    en.append("No case or permission changed.")
    ar.append("لم تتغير الشحنة أو الأذونات.")
    return ("\n".join(en), "\n".join(ar))


def changes_market(corridor, shipment, member=None):
    """A union name alone never confirms the customs territory of a new trial."""
    if isinstance(shipment, ShipmentInput):
        shipment = shipment.model_dump(include={"destination_corridor", "import_country"})
    if shipment["destination_corridor"] != corridor:
        return True
    return corridor == "UAE-EAEU" and member is not None and shipment.get("import_country") != member


def destination_prompt(corridor):
    """Ask for this market's inputs without reusing a date, price or destination suffix."""
    union = corridor == "UAE-EAEU"
    target = "KZ" if union else corridor[4:]
    en = ["For this bill, give the full destination code and expected import date."]
    ar = ["لفحص الشحنة أدخل الرمز المحلي الكامل وتاريخ الاستيراد المتوقع."]
    if union:
        en.append("Confirm the importing member. Only use KZ if customs entry is in Kazakhstan.")
        ar.append("حدد الدولة العضو المستوردة. استخدم KZ فقط إذا كان التخليص في كازاخستان.")
    en += [f"Test shipment {target} [code] YYYY-MM-DD",
           "Add “customs AED [amount]” for a duty comparison. Customs value, origin proof and permissions do not transfer. "
           "Your shipment is unchanged."]
    ar += [f"افحص الشحنة {target} [الرمز] YYYY-MM-DD",
           "أضف «القيمة الجمركية [المبلغ] درهم» لمقارنة الرسوم. لا تُنقل القيمة الجمركية أو أدلة المنشأ أو الأذونات. "
           "لم تتغير الشحنة."]
    return "\n".join(en), "\n".join(ar)


def preview(corridor, *, shipment=None, hs=None, on=None, value=None, member=None,
            exw=None, parts=None, input_cost=None, sample_material=None):
    if corridor not in SCREENED:
        raise ValueError("Use one of the twenty indexed destinations.")
    exercise = shipment is None
    s = example(corridor) if exercise else ShipmentInput.model_validate(shipment)
    record = s.model_dump()
    changed = not exercise and changes_market(corridor, record, member)
    prior, _ = national.destination_key(s.destination_corridor, s.product_hs_code)
    if member is not None and corridor != "UAE-EAEU":
        raise ValueError("Select a customs union member only in the EAEU corridor.")
    if member is not None and member not in {"KZ", "AM", "BY", "KG", "RU"}:
        raise ValueError("Confirm the customs union member.")
    if hs is not None and not hs.strip():
        raise ValueError("Enter the destination code.")
    if hs is None:
        hs = prior[:6] if changed else s.product_hs_code
    code, char = national.destination_key(corridor, hs)
    if not 6 <= len(code) <= 12:
        raise ValueError("Confirm the national code and any printed control.")
    if changed and not on:
        raise ValueError("Confirm the expected import date in the new destination.")
    when = schedules.calendar_day(on) if on is not None else s.import_day()
    if changed:
        # No copying a national suffix, foreign customs value, verified
        # bilateral origin, commercial mandate or supplier permissions.
        record.update(assumed_surcharge_pct=0, customs_value_aed=None, import_country=None, process_record=None,
                      parts_heading=None, has_trq_authorization=False, au_profit_aed=None, au_other_export_costs_aed=None)
        for line in record["bom_lines"]:
            line.update(origin_verified=False, swappable=False)
            for child in line.get("sub_bom", ()):
                child.update(origin_verified=False, swappable=False)
    if code != prior:
        if exercise:
            # A code sensitivity reuses only the stated arithmetic assumptions.
            # Never give an alternative item the original product's identity.
            record.update(product_name="Classification exercise")
            record["bom_lines"][0].update(description="Assumed input")
        record["parts_heading"] = None
        record["process_record"] = None
    if corridor=="UAE-EAEU" and member is not None:
        record["import_country"] = member
    if sample_material is not None:
        if not exercise or sample_material not in ("imported", "domestic", "pending"):
            raise ValueError("This illustration cannot change a shipment's materials.")
        record["bom_lines"][0].update(
            origin_country="CN" if sample_material == "imported" else "AE",
            origin_verified=sample_material == "domestic",
            source_reference=("Fictional originating input · declaration assumed for this exercise"
                              if sample_material == "domestic" else "Fictional input · no declaration assumed"))
    if input_cost is not None:
        if not exercise:
            raise ValueError("Edit the bill in a separate analysis to change actual material costs.")
        record["bom_lines"][0]["cost_aed"] = input_cost
    if parts is not None:
        record["parts_heading"] = parts
    if value is not None:
        record["customs_value_aed"] = value
    if exw is not None:
        record["ex_works_value_aed"] = exw
    if exercise:
        record.update(assessment_date=when.isoformat(), expected_shipment_date=when.isoformat())
    else:
        # Never backdate a case to release an expired declaration or bypass
        # the dispatch date. Historical replays use a fictional shipment.
        record["scenario_kind"] = "what_if"
    record.update(destination_corridor=corridor, product_hs_code=code+(char or ""), expected_import_date=when.isoformat())
    trial = ShipmentInput.model_validate(record)
    verdict = evaluate_shipment(trial)
    words = _summary(trial, verdict, exercise=exercise)
    return {"exercise":exercise, "read_only":True, "case_changed":False, "origin_is_certified":False,
            "entry":when.isoformat(), "changed_market":changed,
            "input":trial.model_dump() if exercise else None, "result":verdict.model_dump(),
            **({"example_ar":exercise_labels(trial)} if exercise else {}),
            "summary":{"en":words[0], "ar":words[1]}}


_REQUEST = re.compile(
    r"(?:please )?(?P<kind>shipment example|example shipment|try shipment|example for|مثال شحنة|تجربة شحنة|"
    r"(?:check|test|assess|compare|screen)(?: this| my| the)? shipment(?: for| to| in)?|"
    r"(?:would|will|can|does) (?:this|my|the) shipment qualify (?:for|in|to)|"
    r"افحص (?:شحنة|شحنتي|الشحنة)(?: إلى| في)?|اختبر (?:شحنة|الشحنة)(?: إلى| في)?|هل تتأهل شحنتي (?:إلى|في))\s+"
    r"(?P<target>(?:uae-)?[\w]+(?: [^\s\d]+){0,4}?)"
    r"(?:\s+(?!\d{4}-\d\d-\d\d\b)(?:hs\s*|رمز\s*)?(?P<hs>\d{4}(?:[. -]?\d){2,8}(?:[a-z]|/\d)?))?"
    r"(?:\s+(?:on\s+|بتاريخ\s+)?(?P<on>\d{4}-\d\d-\d\d))?"
    r"(?:\s+(?:customs(?: value)?|قيمة الجمارك|القيمة الجمركية)\s+(?:aed\s+)?"
    r"(?P<value>\d{1,3}(?:,\d{3})+|\d{1,13})(?P<fils>\.\d{1,2})?(?: درهم)?)?"
)


def destination(target):
    """Resolve a country in either language, keeping the member separate from the agreement."""
    from cepa import market_chat
    target = target.strip().casefold()
    market = market_chat._market(target)
    if not market:
        market = next(("UAE-"+iso for iso, vocab in market_chat.ALIASES.items() if re.fullmatch(vocab, target)), None)
    member = "KZ" if target.removeprefix("uae-") in {"kazakhstan", "كازاخستان", "kz"} else None
    return market, member


def chat(text, case):
    body = text.strip().strip(" .?!؟").casefold().translate(national.DIGITS).replace("٬", ",").replace("٫", ".")
    if not body or len(body)>230 or "\n" in body:
        return None
    m = _REQUEST.fullmatch(body)
    if not m:
        return None
    market, member = destination(m["target"])
    if market not in SCREENED:
        return None
    example = m["kind"].startswith(("shipment example", "example", "try shipment", "مثال", "تجربة"))
    if not example and not case:
        return "market_detail", ("Send the shipment and its costs first, or ask “Shipment example MY”.",
                                 "أرسل الشحنة وتكاليفها أولاً أو اكتب «مثال شحنة MY»."), {}
    if m["value"] and not re.search(r"\b(?:aed|درهم)\b", body):
        return "market_detail", ("Label the customs value in AED.", "اذكر القيمة الجمركية بالدرهم."), {}
    try:
        value = float(Decimal(m["value"].replace(",","")+(m["fils"] or ""))) if m["value"] else None
        if example and m["hs"]:
            return "market_detail", (
                "The example uses its own verified code and fictional inputs. Use “Test shipment” to test a different code.",
                "يستخدم المثال رمزه ومواد افتراضية. اكتب «افحص الشحنة» لاختبار رمز آخر."), {}
        if not example and changes_market(market, case["shipment"], member) and not m["on"]:
            return "market_detail", destination_prompt(market), {}
        x = preview(market, shipment=None if example else case["shipment"],
                    hs=m["hs"], on=m["on"], value=value, member=member)
    except ValueError:
        return "market_detail", ("Check the full destination code, YYYY-MM-DD entry date and AED value.",
                                 "راجع الرمز الكامل وتاريخ الاستيراد بصيغة YYYY-MM-DD والقيمة بالدرهم."), {}
    return "shipment_trial", *chat_result(x)


def chat_result(x):
    """Render one preview. A held member has no domestic tariff link to offer."""
    result = x["result"]
    ev = result["evidence"]
    extra = {"exercise": x["exercise"], "assessment": result["status"],
             "comparison_basis": result["economics"]["comparison_basis"]}
    if link := ev["national"].get("link"):
        extra["tariff"] = link
    if note := ev.get("indonesia_advisory"):
        from cepa.indonesia_advisory import message
        en, ar = message(note)
        extra.update(sources=note["sources"], comparison_basis="review")
        return (en+"\nNo case or permission changed.", ar+"\nلم تتغير الشحنة أو الأذونات."), extra
    from cepa.economics import comparison_sources
    extra["sources"] = comparison_sources(ev, rules=2, limit=6)
    return (x["summary"]["en"], x["summary"]["ar"]), extra
