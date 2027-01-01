"""Owner-scoped portfolio projections and read-only WhatsApp comparisons."""
from __future__ import annotations

from typing import get_args

from cepa.commerce_ledger import ZERO, cash, decimal, digest, public, read_model
from cepa.commerce_screen import duty_condition
from cepa.investment_engine import Portfolio
from cepa.investment_inputs import MAX_COMBINATIONS, MAX_PROJECTS, MODEL, ROUTES, Plan, portfolio_key, prepare
from cepa.models import OperationType

DEMO_AR = {"demo_cell": "خط عبوات دبي", "demo_carton": "مكبس الكرتون",
           "demo_contract": "التصنيع التعاقدي", "demo_pool": "خط العبوات المشترك",
           "demo_local": "مورد عبوات محلي", "demo_print": "عقد كرتون محلي"}


def with_purchases(passports, owner):
    """Join a documented invoice only to the owner's linked product cases."""
    from cepa.investment_inputs import _simulation
    from cepa.operations import supplier_record

    seen = {}
    scoped = []
    for p in passports:
        ids = set(p.get("suppliers") or [])
        if p.get("supplier_id"):
            ids.add(p["supplier_id"])
        case_ids = {r.get("case_id") for r in p.get("cases", [])} | {p.get("case_id")}
        cases = {}
        for source in ids:
            if source not in seen:
                seen[source] = supplier_record(owner, source)
            for item in seen[source]:
                key = item.get("case_id")
                if (key and key in case_ids and item.get("supplier_id") == source
                        and item.get("demo") is _simulation(p) and item.get("basis") == "documented"
                        and item.get("invoiced_aed") is not None):
                    cases[(source, key)] = cash(item["invoiced_aed"])
        scoped.append({**p, "_purchases": {"invoice_count": len(cases),
                                          "invoiced_aed": sum(cases.values(), ZERO) if cases else None}})
    return scoped


def _token(passports, day, saved):
    return digest(MODEL, day.isoformat(), portfolio_key(passports),
                  [(p.get("id"), p.get("outcomes"), p.get("_purchases")) for p in passports], saved)


def _project(active, model, day, *, stale, demo, token, saved, excluded_count, preview=False):
    portfolio = Portfolio(active, model, day)
    inventory = portfolio.inventory()
    result = ({"status": "changed", "recommended": None} if stale and not preview else portfolio.compare())
    return public({
        "empty": False, "model_id": MODEL, "as_of": day.isoformat(), "token": token, "demo": demo,
        "stale": stale, "excluded_count": excluded_count, "routes": list(ROUTES),
        "operations": list(get_args(OperationType)), "max_projects": MAX_PROJECTS,
        "max_combinations": MAX_COMBINATIONS, "preview": preview, "saved": bool(saved) and not stale and not preview,
        "plan": model.model_dump(), "inventory": inventory, "result": result,
        "previous_plan": saved.get("plan") if stale else None,
    })


def view(*, passports, day, saved):
    active, plan, _, stale, demo = prepare(passports, day, saved)
    if not active:
        return {"empty": True, "model_id": MODEL}
    return _project(active, plan, day, stale=stale, demo=demo, token=_token(passports, day, saved),
                    saved=saved, excluded_count=len(passports) - len(active))


def command(action, payload, *, passports, day, saved):
    from cepa.commerce import _guard
    if action not in ("save", "preview", "defaults"):
        raise ValueError("Unknown investment action.")
    token = _token(passports, day, saved)
    _guard(payload, () if action == "defaults" else ("plan",), token)
    active, baseline, key, stale, demo = prepare(passports, day, {} if action == "defaults" else saved)
    if not active:
        raise ValueError("Save a product passport before comparing options.")
    plan = baseline if action == "defaults" else read_model(Plan, payload["plan"])
    if action in ("preview", "defaults"):
        response = _project(active, plan, day, stale=stale, demo=demo, token=token,
                            saved=saved, excluded_count=len(passports) - len(active), preview=True)
        return {**response, "sensitive": True}
    portfolio = Portfolio(active, plan, day)
    result = portfolio.compare(sensitivities=False)
    if result["status"] == "too_many":
        raise ValueError("Reduce the number of enabled options. The complete search exceeds 4,096 assignments.")
    return {
        "saved": True, "status": result["status"],
        "_save": {"model_id": MODEL, "basis_key": key, "sequence": saved.get("sequence", 0) + 1,
                  "plan": public(plan.model_dump())},
    }


def _amount(value):
    return f"{value:,.0f}" if value == int(value) else f"{value:,.2f}"


def _market_review(portfolio, context):
    pending = [v for k, v in portfolio.checks.items()
               if v and not v["ready"] and portfolio.products[k].lot.shipments]
    if not pending:
        return "", ""
    if context is not None:
        context["investment_review"] = True
    card = pending[0]
    note = f' · {card["description"][:115]}' if card.get("description") else ""
    fact = f'{card["product"][:95]} · {card["market"]} · {card["code"]}{note}'
    if not card["classification_token"]:
        return (f"On hold · {fact}. Open Make or source and correct the national line. "
                "A six-digit match alone cannot price this change. ",
                f"معلّق · {fact}. افتح «التصنيع أو الشراء» وصحّح البند الوطني. "
                "تطابق الأرقام الستة وحده لا يكفي لتسعير تغيير الوجهة. ")
    return (f"On hold · {fact}. Open Make or source, then Product volumes, markets and evidence. "
            "Check the national description and any material assumptions for the new market. "
            "Correct any mismatch before saving. New proof is required. ",
            f"معلّق · {fact}. افتح «التصنيع أو الشراء» ثم «حجم المنتجات والأسواق والأدلة». "
            "راجع وصف البند الوطني وافتراضات المواد في السوق الجديد وصحّح أي تعارض قبل الحفظ. يلزم إثبات جديد. ")


def answer(raw, number=None, *, passports, saved, day, previous=None, context=None):
    from cepa.investment_chat import apply, constraints
    from cepa.quotes import normalize_text
    request, clarification = constraints(normalize_text(raw).casefold())
    if clarification:
        return clarification
    if number is not None:
        request["controls"].setdefault("budget_aed", cash(number))
    token = _token(passports, day, saved)
    if previous:
        if previous["basis"] != token:
            from cepa.dialogue import _CHANGED
            return _CHANGED
        earlier = previous["request"]
        if not request["controls"] and not request.get("factors") and not request["local"]:
            from cepa.investment_chat import _UNCLEAR
            return _UNCLEAR
        request = {
            "controls": {**earlier["controls"], **request["controls"]},
            "local": earlier["local"] or request["local"],
            "factors": {**{k: decimal(v) for k, v in earlier.get("factors", {}).items()},
                        **request.get("factors", {})},
        }
    active, plan, _, stale, demo = prepare(passports, day, saved)
    if not active:
        return ("Save the relevant product passports first. I need comparable components and annual volumes.",
                "احفظ جوازات المنتجات أولًا. أحتاج إلى مكوّنات قابلة للمقارنة وكميات سنوية.")
    if stale:
        return ("The products have changed. Recheck the component links and costs before investing.",
                "تغيّرت المنتجات. راجع روابط المكوّنات وتكاليفها قبل الاستثمار.")
    from cepa import investment_scenarios as scenarios
    from cepa.investment_market import review_scope
    if market_request := review_scope(raw, plan, context):
        return market_request
    try:
        plan = apply(plan, request, active)
    except ValueError as exc:
        return scenarios._UNITS if str(exc) == "volume" else scenarios._SCOPE
    portfolio = Portfolio(active, plan, day)
    result = portfolio.compare(sensitivities=False)
    market_en, market_ar = _market_review(portfolio, context)
    if result["status"] == "needs_inputs":
        return (market_en + "I need a budget, production volumes, comparable prices, capacity, capital and running costs, "
                "risk limit and discount rate. Complete the investment assumptions first.",
                market_ar + "أحتاج إلى الميزانية والكميات والأسعار المتقابلة والطاقة والتكاليف الرأسمالية والتشغيلية وحد المخاطر ومعدل الخصم. أكمل افتراضات الاستثمار أولًا.")
    if result["status"] == "too_many":
        return ("The exact comparison exceeds 4,096 assignments. Narrow the enabled manufacturing options.",
                "تتجاوز المقارنة الدقيقة 4,096 توليفة. قلّل عدد بدائل التصنيع المفعّلة.")
    if context is not None:
        context["commercial_context"] = {"topic": "invest", "request": public(request), "basis": token}
    selected = result["recommended"]
    lead_en, lead_ar = ("Simulation · ", "محاكاة · ") if demo else ("", "")
    ctrl = plan.controls
    limit = _amount(ctrl.budget_aed)
    lead_en += f"Capital limit AED {limit} · Risk up to {ctrl.max_risk}/5."
    lead_ar += f"حد رأس المال {limit} درهم · المخاطر حتى {ctrl.max_risk}/5."
    if ctrl.max_payback_months:
        lead_en += f" Recover within {ctrl.max_payback_months} months."
        lead_ar += f" الاسترداد خلال {ctrl.max_payback_months} شهرًا."
    if not ctrl.permit_new_terms:
        lead_en += " Existing buyer terms and prices only."
        lead_ar += " وفق شروط المشتري والأسعار الحالية فقط."
    if ctrl.manufacturing_only:
        lead_en += " Production costs only. No duty, repricing or buyer savings included."
        lead_ar += " تكاليف الإنتاج فقط. استُبعدت الرسوم وتعديلات السعر ووفر المشتري."
    lead_en += " "
    lead_ar += " "
    more, more_ar = scenarios.explain(plan, request)
    if more:
        lead_en += more + " "
        lead_ar += more_ar + " "
    if result["failure_counts"].get("surcharge_hold"):
        warning, warning_ar = duty_condition({"surcharge_hold": True})
        lead_en += f"Some options need review. {warning} "
        lead_ar += f"بعض الخيارات تتطلب مراجعة. {warning_ar} "
    lead_en += market_en
    lead_ar += market_ar
    if selected and result["pricing_holds"]:
        lead_en += " Only priced routes are ranked. Other alternatives still need review. "
        lead_ar += " شمل الترتيب البدائل المسعّرة فقط. تحتاج البدائل الأخرى إلى مراجعة. "
    if not selected:
        if market_en and result["unpriced"]:
            return lead_en.strip(), lead_ar.strip()
        if result["failure_counts"].get("factory_scope"):
            return (lead_en + "Use the existing market and a zero buyer savings target to compare production costs only.",
                    lead_ar + "للمقارنة على أساس الإنتاج وحده، اختر السوق الحالي وأدخل صفرًا لهدف وفر المشتري.")
        if result["failure_counts"].get("schedule"):
            return (lead_en + "At least one import period lacks a supported duty comparison. Check the horizon "
                    "or request production costs only. I cannot rank those unpriced routes.",
                    lead_ar + "تفتقر فترة استيراد واحدة على الأقل إلى مقارنة موثقة للرسوم. راجع المدة أو اطلب تكاليف "
                    "الإنتاج فقط. لا أستطيع ترتيب البدائل بلا أسعار موثقة.")
        if result["failure_counts"].get("value_link"):
            return (lead_en + "In Investments, specify how the invoice affects customs value. Add the valuation source or assumption.",
                    lead_ar + "في الاستثمار، حدّد أثر تغيير سعر الفاتورة على القيمة الجمركية وأضف مصدر التقييم أو الافتراض.")
        if result["unpriced"]:
            return (lead_en + "I cannot price the routes. Check the product classification, origin evidence and valuation in Investments.",
                    lead_ar + "يتعذّر تسعير البدائل حاليًا. راجع تصنيف المنتج وأدلة المنشأ والتقييم في الاستثمار.")
        return (lead_en + "Keep current sourcing for now. No modelled option has positive NPV within the limits. "
                "Check the binding constraints and missing evidence in Investments.",
                lead_ar + "أبقِ التوريد الحالي مؤقتًا. لا يوجد بديل مدروس بصافي قيمة حالية موجبة ضمن الحدود. راجع القيود والأدلة الناقصة في الاستثمار.")
    capital, value = _amount(selected["capital_aed"]), _amount(selected["npv_aed"])
    names = [p["name"] for p in selected["projects"]]
    labels = [DEMO_AR.get(p["id"], p["name"]) if demo else p["name"] for p in selected["projects"]]
    routes = " + ".join(names[:3]) + (" …" if len(names) > 3 else "")
    options = " + ".join(labels[:3]) + (" …" if len(labels) > 3 else "")
    count = len(selected["products"])
    recovery, months = selected["payback_months"], plan.controls.horizon_years * 12
    pay = (f"payback {recovery} {'month' if recovery == 1 else 'months'}"
           if recovery is not None else f"no payback within {months} months")
    pay_ar = ("الاسترداد في شهر واحد" if recovery == 1 else "الاسترداد في شهرين" if recovery == 2
              else f"الاسترداد خلال {recovery} شهرًا" if recovery is not None else f"لا استرداد خلال {months} شهرًا")
    annual = _amount(selected["annual_exporter_aed"])
    rate = format(ctrl.rate_pct.normalize(), "f")
    exposure = _amount(selected["annual_revenue_aed"])
    terms = any("buyer_terms" in item["obligations"] for item in selected["products"])
    condition = (f" Buyer agreement needed for an annual invoice change of AED {exposure}." if terms else "")
    condition_ar = (f" يتطلب تغير الفواتير السنوي بمقدار {exposure} درهم موافقة المشتري." if terms else "")
    if ctrl.manufacturing_only:
        basis_en, basis_ar = ("Origin checked on the planning date only.", "فُحص المنشأ في تاريخ التخطيط فقط.")
    else:
        basis_en, basis_ar = duty_condition(*(period["basis"] for item in selected["products"]
                                              for period in item["intervals"]))
        from cepa.commerce_ledger import LOCAL_RULES
        if any(item["market"] not in LOCAL_RULES for item in selected["products"]):
            basis_en += " Confirm the valuation assumptions. Import taxes are excluded."
            basis_ar += " أكّد افتراضات التقييم. ضريبة الاستيراد مستبعدة."
        if any("new_proof" in item["obligations"] for item in selected["products"]):
            basis_en += " New markets require fresh origin, transport and buyer documents."
            basis_ar += " يتطلب السوق الجديد مستندات منشأ ونقل ومشترٍ جديدة."
    if any(len(item["intervals"]) > 1 for item in selected["products"]):
        basis_en += " Annual figures use the first full-output month. NPV follows each rate period."
        basis_ar += " تستند المبالغ السنوية لأول شهر تشغيل كامل. يراعي صافي القيمة الحالية كل فترة للرسوم."
    duration = "1 year" if ctrl.horizon_years == 1 else f"{ctrl.horizon_years} years"
    duration_ar = ("سنة واحدة" if ctrl.horizon_years == 1 else "سنتين" if ctrl.horizon_years == 2
                   else f"{ctrl.horizon_years} سنوات")
    return (lead_en + f"Investigate {routes} for {count} {'product' if count == 1 else 'products'}. "
            f"AED {capital} upfront, AED {annual} annual exporter gain at full output. "
            f"Modelled NPV AED {value} over {duration} at "
            f"{rate}%, {pay}.{condition} {basis_en} Validate demand, quotations and origin first.",
            lead_ar + f"ادرس {options} لعدد {count} من المنتجات. رأس المال {capital} درهم، ومنفعة المصدّر السنوية "
            f"{annual} درهم عند اكتمال التشغيل. صافي القيمة الحالية التقديري {value} درهم خلال "
            f"{duration_ar} بمعدل {rate}٪، {pay_ar}.{condition_ar} "
            f"{basis_ar} تحقّق من الطلب والعروض والمنشأ أولًا.")
