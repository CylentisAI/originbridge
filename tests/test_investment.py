"""Independent multi-product optimisation, stage timing and evidence checks."""
from copy import deepcopy
from datetime import date, timedelta
from decimal import Decimal as D
from itertools import combinations

import pytest

from cepa import commerce, studio, investment, investment_inputs as inputs
from cepa.commerce_ledger import read_model
from cepa.engine import evaluate_shipment
from cepa.examples import _build
from cepa.investment_engine import Portfolio, _cashflow, _discount_factors, concentration, month

DAY = date(2026, 12, 29)


@pytest.fixture
def products(monkeypatch):
    # Fix the anchor for declaration dates independently of the machine clock.
    monkeypatch.setattr(studio, "DEMO_SCENARIOS", _build(DAY))
    products = []
    for sku in ("SF50", "DF50"):
        shipment, quantity = studio._shipment(sku, DAY)
        products.append({"id": sku, "sku": sku, "version": 1, "case_id": "OB-" + sku,
                         "shipment": shipment.model_dump(), "verdict": evaluate_shipment(shipment).model_dump(),
                         "opportunity": {"demo": True, "components": studio._components(quantity)}})
    return products


def prepared(products):
    return inputs.prepare(products, DAY, {})[1]


def compare(products, plan, *, stress=False):
    return Portfolio(products, plan, DAY).compare(sensitivities=stress)


def project_ids(winner):
    return {item["id"] for item in winner["projects"]}


def test_demo_f_aggregates_shipments_and_recovers_the_two_project_return(products):
    baseline = deepcopy(products)
    planner = Portfolio(products, prepared(products), DAY)
    inv = planner.inventory()
    result = planner.compare()
    assert products == baseline
    assert inv["count"] == result["evaluated"] == 225
    assert result["status"] == "candidate"
    assert result["feasible_excluding_baseline"] + sum(result["failure_counts"].values()) + 1 == 225
    assert {c["key"] for c in inv["components"]} == {"CARTON-50ML", "PET-50ML"}
    assert all(c["units_year"] == 12 * 12000 + 8 * 18000 for c in inv["components"])
    assert any(lead["hs6"] == "392330" for lead in inv["shared_imports"])
    assert all(len(v["products"]) == 2 for v in inv["common_suppliers"])
    assert all(entry["screen"]["shortfall_aed"] > 0 for entry in inv["products"])
    best = result["recommended"]
    assert project_ids(best) == {"demo_cell", "demo_carton"}
    assert all(set(route["products"]) == {"SF50", "DF50"} for route in best["projects"])
    assert all(set(item["lines"]) == {"BOM-04", "BOM-05"} for item in best["products"])
    # Separate arithmetic using only shipment records, trial costs and the
    # stated allocation. One duty change per product, never per replacement.
    duty = (12 * 650000 + 8 * 975000) * 22 // 100
    variable = 288000 * (545 + 115) // 100
    saved = 12 * (118000 + 26000) + 8 * (177000 + 39000) - variable
    transfer = duty * 30 // 100
    annual = saved + transfer - 170000 - 20000
    assert best["annual_duty_aed"] == duty == 3432000
    assert best["annual_revenue_aed"] == transfer
    assert best["annual_buyer_aed"] == duty - transfer
    assert best["annual_exporter_aed"] == annual == 2394800
    assert best["annual_combined_aed"] == duty + saved - 190000
    assert best["annual_variable_aed"] == variable
    assert best["annual_source_change_aed"] == -saved
    assert best["annual_local_aed"] == variable + 190000
    assert best["annual_local_change_aed"] == variable + 190000 - (12 * 26000 + 8 * 39000)
    assert best["hours"] == 2592
    assert best["full_month"] == 7 and best["full_date"] == "2027-07-29"
    assert best["capital_aed"] == 1380000 + 240000
    assert best["fixed_aed"] == 190000
    # Independent month-by-month floating point cross-check of the Decimal,
    # interval-based production implementation. Upfront capex and staggered
    # commissioning dates, effective annual rate 10%, constant annual demand.
    cash = [-1620000] + [0] * 3 + [-20000 / 12] * 3 + [annual / 12] * 54
    pv = sum(value / (1.10 ** (m / 12)) for m, value in enumerate(cash))
    payback = next(m for m in range(61) if sum(cash[:m + 1]) >= 0)
    cost_pv = 1620000 + sum((190000 if m > 6 else 20000) / 12 / 1.10 ** (m / 12) for m in range(4, 61))
    gross_pv = sum((annual + 190000) / 12 / 1.10 ** (m / 12) for m in range(7, 61))
    assert float(best["npv_aed"]) == round(pv, 2) == 6697615.35
    assert best["payback_months"] == payback == 15
    assert float(best["break_even_pct"]) == round(100 * cost_pv / gross_pv, 2)
    assert float(best["break_even_shipments"]) == round(20 * cost_pv / gross_pv, 2)
    assert all(float(route["break_even_units"]) == round(288000 * cost_pv / gross_pv, 2)
               for route in best["projects"])
    assert best["cashflows"][-1]["closing_aed"] == round(sum(cash), 2)
    assert any("credit" in item["obligations"] for item in best["products"])
    assert all(item["renewals"] for item in best["products"])
    assert all(item["status"] == "QUALIFIES" and item["unlocked"] for item in best["products"])


def _greedy_trap(products):
    # Project A has the highest individual NPV and the highest NPV/capex.
    # Budget prevents it being combined. B and C together have higher NPV.
    cases = []
    choices = {"A": (60, 180), "B": (50, 140), "C": (50, 140)}
    for key in choices:
        p = deepcopy(products[0])
        s = p["shipment"]
        s.update(supporting_docs=[], annual_shipments=1)
        s["bom_lines"][3].update(origin_country="AE", supplier_name="Existing Dubai source",
                                  currency="AED", declaration_expiry_date="2028-01-01")
        s["bom_lines"][4]["swappable"] = False
        p.update(id=key, sku=key, opportunity={"demo": True, "components": {
            "BOM-04": {"key": "PET-" + key, "quantity": 1, "unit": "lot"}}})
        cases.append(p)
    plan = prepared(cases)
    plan.controls = inputs.Controls(budget_aed=100, max_risk=1, horizon_years=1, rate_pct=0, renewals=True)
    plan.projects = [inputs.Project(
        id=k, enabled=True, key="PET-" + k, name=k, route="in_house", country="AE", origin="assumption",
        capex_aed=c, fixed_aed=0, unit_cost_aed=118000 - saving, capacity=1, lead_months=0, risk=1,
    ) for k, (c, saving) in choices.items()]
    return cases, plan, choices


def test_global_optimum_matches_independent_subsets_and_defeats_greedy_selection(products):
    products, plan, raw = _greedy_trap(products)
    reference = []
    for count in range(4):
        for keys in combinations(raw, count):
            if sum(raw[k][0] for k in keys) <= 100:
                reference.append((sum(raw[k][1] - raw[k][0] for k in keys), set(keys)))
    optimum, assignment = max(reference, key=lambda row: row[0])
    assert optimum == 180 and assignment == {"B", "C"}
    result = compare(products, plan)
    assert result["evaluated"] == 8
    best = result["recommended"]
    assert project_ids(best) == assignment
    assert best["npv_aed"] == optimum
    assert best["annual_exporter_aed"] == 280 and best["capital_aed"] == 100
    assert best["annual_duty_aed"] == best["annual_revenue_aed"] == 0
    assert all(item["baseline_status"] == item["status"] == "QUALIFIES" for item in best["products"])
    assert not any(item["unlocked"] for item in best["products"])
    assert result["alternatives"][0]["projects"] == ["A"]
    assert result["alternatives"][0]["npv_aed"] == 120
    plan.projects.reverse()
    assert compare(list(reversed(products)), plan)["recommended"]["assignments"] == best["assignments"]


def test_two_changes_can_unlock_one_shipment_when_neither_can_individually(products):
    p = products[0]
    s = p["shipment"]
    s.update(supporting_docs=[], direct_labor_aed=0, direct_overhead_aed=0)
    s["bom_lines"][4].update(origin_country="CN", cost_aed=100000, declaration_expiry_date=None)
    plan = prepared([p])
    plan.projects = [r for r in plan.projects if r.route == "in_house"]
    result = compare([p], plan)
    assert result["evaluated"] == 4
    assert result["failure_counts"] == {"origin": 2}
    assert result["feasible_excluding_baseline"] == 1
    best = result["recommended"]
    assert len(best["projects"]) == 2
    assert len(best["products"]) == 1
    assert best["annual_duty_aed"] == 143000 * 12
    assert best["annual_revenue_aed"] == 42900 * 12


def test_sensitivities_reoptimise_the_entire_portfolio(products):
    plan = prepared(products)
    current = compare(products, plan, stress=True)
    tests = {item["key"]: item for item in current["sensitivities"]}
    assert set(tests) == {"budget", "frequency", "capacity", "materials", "discount", "payback",
                          "risk", "no_capture", "no_preference"}
    assert tests["risk"]["best"]["projects"] == ["demo_contract", "demo_local", "demo_print"]
    assert tests["frequency"]["best"]["projects"] == ["demo_carton", "demo_pool"]
    assert tests["materials"]["npv_aed"] < current["recommended"]["npv_aed"]
    assert tests["discount"]["npv_aed"] < current["recommended"]["npv_aed"]
    assert tests["no_capture"]["best"]["annual_revenue_aed"] == 0
    assert tests["no_preference"]["best"]["annual_duty_aed"] == 0
    assert tests["no_preference"]["npv_aed"] == tests["no_capture"]["npv_aed"]
    plan.controls.budget_aed = D(600000)
    reduced = compare(products, plan)
    assert project_ids(reduced["recommended"]) == {"demo_pool", "demo_print"}
    assert reduced["recommended"]["capital_aed"] <= 600000
    plan.controls.budget_aed = D(0)
    refused = compare(products, plan)
    assert refused["status"] == "keep_current"
    assert refused["failure_counts"] == {"budget": 224}
    assert refused["recommended"] is None


@pytest.mark.parametrize("key,value,failure", [
    ("hours", D(0), "hours"), ("opex_limit_aed", D(0), "opex"),
    ("max_supplier_pct", D(10), "concentration"), ("max_payback_months", 1, "payback"),
    ("max_risk", 1, "risk"), ("renewals", False, "renewals"), ("permit_new_terms", False, "terms"),
])
def test_individual_constraints_remove_infeasible_assignments(products, key, value, failure):
    plan = prepared(products)
    setattr(plan.controls, key, value)
    result = compare(products, plan)
    assert result["failure_counts"][failure] > 0
    if failure == "hours":
        assert result["recommended"]["hours"] == 0
        assert not any(r["route"] == "in_house" for r in result["recommended"]["projects"])
    elif failure == "payback" and result["recommended"]:
        assert result["recommended"]["payback_months"] <= value
    else:
        assert result["recommended"] is None


def test_capacity_is_joint_not_per_customer_and_zero_demand_is_excluded(products):
    plan = prepared(products)
    plan.projects = [r for r in plan.projects if r.id == "demo_cell"]
    cell = plan.projects[0]
    cell.capacity = D(287999)
    tight = compare(products, plan)
    assert tight["failure_counts"]["capacity"] == 1
    assert len(tight["recommended"]["products"]) == 1
    cell.capacity = D(288000)
    exact = compare(products, plan)
    assert len(exact["recommended"]["products"]) == 2
    assert exact["recommended"]["projects"][0]["utilisation_pct"] == 100
    plan.lots[0].shipments = 0
    partial = compare(products, plan)
    assert partial["evaluated"] == 2
    assert [p["product"] for p in partial["recommended"]["products"]] == ["DF50"]
    plan.lots[1].shipments = 0
    assert compare(products, plan)["status"] == "needs_inputs"


def test_no_unsupported_supplier_concentration_score_or_renewal_guarantee(products):
    assert concentration({"A": D(90), "B": D(10)})["hhi"] == 8200
    unknown = concentration({"": D(40), "B": D(60)})
    assert unknown["hhi"] is None and unknown["largest_pct"] is None
    assert unknown["unknown_aed"] == 40
    plan = prepared(products)
    products[0]["shipment"]["bom_lines"][0]["supplier_name"] = ""
    plan.controls.max_supplier_pct = D(100)
    out = compare(products, plan)
    assert out["recommended"] is None
    assert out["failure_counts"]["concentration"] > 0
    plan.controls.max_supplier_pct = None
    for p in products:
        p["shipment"]["bom_lines"][2]["declaration_expiry_date"] = "2026-12-28"
    held = compare(products, plan)
    assert held["recommended"] is None
    assert held["failure_counts"]["assessment"] > 0


def test_whole_month_payback_and_staggered_loss_recheck():
    # Annualised AED 10 yields exactly AED 10 after 12 months, no float drift.
    pv, payback, flows = _cashflow(D(10), {1: D(10)}, 12, _discount_factors(D(0), 12))
    assert pv == 0 and payback == 12 and flows[-1]["closing_aed"] == 0
    pv, payback, _ = _cashflow(D(1), {1: D(12), 4: D(-36), 7: D(36)}, 12, _discount_factors(D(0), 12))
    assert pv == 2 and payback == 10
    assert month(date(2028, 1, 31), 1) == date(2028, 2, 29)


def test_eligible_market_change_replaces_volume_and_requires_new_terms(products):
    plan = prepared(products)
    p = plan.lots[0]
    p.destination, p.hs, p.surcharge_pct, p.price_aed = "UAE-AU", "33049900", D(0), D(670000)
    start = Portfolio(products, plan, DAY)
    check = start.inventory()["products"][0]["market_check"]
    assert not check["ready"] and check["description"] and check["url"]
    assert start.compare()["recommended"]["markets"] == ["UAE-IN"]
    assert {r["country"] for r in check["materials"]} == {"AE"}
    p.market_classification = check["classification_token"]
    assert compare(products, plan)["failure_counts"]["market_match"] > 0
    p.market_origins = check["origins_token"]
    market = compare(products, plan)["recommended"]
    assert market["markets"] == ["UAE-AU", "UAE-IN"]
    assert market["annual_runs"] == 20
    item = next(item for item in market["products"] if item["market"] == "UAE-AU")
    assert item["baseline_status"] == "QUALIFIES" and not item["unlocked"]
    assert "buyer_terms" in item["obligations"]
    p.hs = "33049990"  # Exact in India, unavailable as this Australian line.
    result = compare(products, plan)
    assert result["recommended"]["markets"] == ["UAE-IN"]
    assert result["failure_counts"]["assessment"] > 0
    p.hs = "330499"
    with pytest.raises(ValueError, match="eight-digit"):
        compare(products, plan)
    p.hs, p.customs_aed = "33049900", None
    with pytest.raises(ValueError, match="customs"):
        compare(products, plan)


def test_no_price_when_future_stage_missing_or_changed(monkeypatch, products):
    from cepa import investment_engine
    original = investment_engine.lookup_tariff_8digit

    def staged(corridor, code, day):
        if day >= date(2028, 1, 1):
            return None
        return original(corridor, code, day)

    monkeypatch.setattr(investment_engine, "lookup_tariff_8digit", staged)
    plan = prepared(products)
    out = compare(products, plan)
    assert out["recommended"] is None and out["failure_counts"]["schedule"] > 0
    plan.controls.horizon_years = 1
    plan.controls.max_payback_months = None
    assert compare(products, plan)["recommended"] is not None


def test_supplied_project_completeness_scope_and_origin_do_not_imply_market_data(products):
    for p in products:
        p["shipment"].update(scenario_kind="submitted", sourcing_mode="directory")
        p["opportunity"]["demo"] = False
    plan = prepared(products)
    assert plan.projects == [] and plan.controls.budget_aed is None
    assert not any(p.capture_pct for p in plan.lots)
    assert compare(products, plan)["status"] == "needs_inputs"
    route = inputs.Project(id="unknown", name="Pending site study", key="PET-50ML", route="in_house", enabled=True)
    plan.projects.append(route)
    report = Portfolio(products, plan, DAY).inventory()
    assert {"country", "capex_aed", "fixed_aed", "unit_cost_aed", "capacity", "lead_months", "risk",
            "origin"} == set(report["excluded"][0]["fields"])
    assert not report["products"][0]["history"]["reconciled"]
    assert report["products"][0]["history"]["documented_uae_change_aed"] is None
    assert report["products"][0]["history"]["historic_spend_aed"] is None
    assert report["products"][0]["history"]["invoiced_aed"] is None


@pytest.mark.parametrize("bad", [
    {"route": "existing_local", "country": "CN"}, {"route": "international", "country": "AE"},
    {"origin": "documented"}, {"route": "shared", "operation": "chemical_formulation_blending"},
    {"capacity": 0}, {"risk": 0}, {"capex_aed": -1}, {"country": "ZZ"}, {"material_hs": "HSX"},
    {"fixed_aed": "1e6"}, {"hours_per_unit": -1}, {"enabled": "true"},
])
def test_project_input_validation(bad):
    with pytest.raises(ValueError):
        read_model(inputs.Project, {"id": "test", "name": "Project", "key": "PET", "route": "contract", **bad})


def test_only_authorised_links_pass_and_key_ambiguity_is_never_silently_pooled(products):
    original = prepared(products)
    invalid = deepcopy(original)
    invalid.links[0].unit = "kg"
    with pytest.raises(ValueError, match="incompatible"):
        compare(products, invalid)
    invalid = deepcopy(original)
    invalid.links.pop()
    with pytest.raises(ValueError, match="missing"):
        compare(products, invalid)
    invalid = deepcopy(original)
    invalid.links[0].line = "unrelated"
    with pytest.raises(ValueError, match="missing"):
        compare(products, invalid)
    invalid = deepcopy(original)
    invalid.lots[0].hs = "99999999"
    with pytest.raises(ValueError, match="passport classification"):
        compare(products, invalid)
    products[1]["opportunity"]["components"]["BOM-04"]["label"] = "Different size or closure"
    products[1]["opportunity"]["components"]["BOM-05"]["quantity"] = 0.1234567
    fresh = prepared(products)
    assert all(x.key != "PET-50ML" for x in fresh.links)
    assert Portfolio(products, fresh, DAY).inventory()["unmatched"] == 3
    assert compare(products, fresh)["recommended"] is None


def test_changed_passport_and_scoped_observations_cannot_reuse_forecasts(products, monkeypatch):
    from cepa import operations
    original = products[0]
    original.update(suppliers=["A"], supplier_id="A")
    original["outcomes"] = [
        {"case_id": "c1", "demo": True, "status": "reconciled", "metrics": {"additional_uae_procurement_aed": 90}},
        {"case_id": "c1", "demo": True, "status": "reconciled", "metrics": {"additional_uae_procurement_aed": 999}},
        {"case_id": "c2", "demo": False, "status": "reconciled", "metrics": {"additional_uae_procurement_aed": 999}},
        {"case_id": "c3", "demo": True, "status": "pending", "metrics": {"additional_uae_procurement_aed": 999}},
    ]
    seen = []

    def observations(owner, supplier):
        seen.append((owner, supplier))
        purchase = dict(supplier_id="A", case_id=original["case_id"], invoiced_aed=1000, demo=True, basis="documented")
        return [purchase, purchase, {**purchase, "supplier_id": "other"}, {**purchase, "case_id": "another"},
                {**purchase, "demo": False}, {**purchase, "basis": "assumption", "invoiced_aed": 999}]

    monkeypatch.setattr(operations, "supplier_record", observations)
    context = {"owner": "one", "case": None, "passports": products, "day": DAY, "saved": {}}
    state = commerce.view("invest", **context)
    assert seen == [("one", "A")]
    observations = state["inventory"]["products"][0]["history"]
    assert observations["reconciled"] == observations["invoice_count"] == 1
    assert observations["invoiced_aed"] == 1000 and observations["documented_uae_change_aed"] == 90
    payload = {"token": state["token"], "plan": state["plan"]}
    result = commerce.command("invest", "save", payload, **context)
    context["saved"] = result["_save"]
    assert commerce.view("invest", **context)["saved"]
    original["version"] += 1
    changed = commerce.view("invest", **context)
    assert changed["stale"] and changed["result"]["status"] == "changed"
    assert changed["result"]["recommended"] is None
    assert changed["previous_plan"] == state["plan"]
    with pytest.raises(ValueError):
        commerce.command("invest", "save", payload, **context)


def test_future_and_synthetic_rows_stay_out_of_a_real_portfolio(products):
    products[1]["effective_on"] = (DAY + timedelta(days=1)).isoformat()
    result = investment.view(passports=products, day=DAY, saved={})
    assert result["excluded_count"] == 1
    products[1]["effective_on"] = DAY.isoformat()
    products[1]["shipment"].update(scenario_kind="submitted", sourcing_mode="directory")
    products[1]["opportunity"]["demo"] = False
    mixed = investment.view(passports=products, day=DAY, saved={})
    assert not mixed["demo"] and mixed["excluded_count"] == 1
    assert [p["product"] for p in mixed["plan"]["lots"]] == ["DF50"]
    assert mixed["plan"]["projects"] == []
    assert investment.view(passports=[], day=DAY, saved={})["empty"]


def test_large_search_is_held_whole_and_never_truncated(products):
    more = deepcopy(products[0])
    more.update(id="third", sku="third")
    products.append(more)
    fourth = deepcopy(more)
    fourth.update(id="fourth", sku="fourth")
    products.append(fourth)
    state = investment.view(passports=products, day=DAY, saved={})
    assert state["inventory"]["count"] == 15 ** 4
    assert state["result"]["status"] == "too_many"
    assert state["result"]["recommended"] is None
    with pytest.raises(ValueError, match="4,096"):
        investment.command("save", {"token": state["token"], "plan": state["plan"]},
                           passports=products, day=DAY, saved={})


def test_conversation_explains_context_and_changes_for_a_supplied_budget(products):
    context = {"owner": "private", "case": None, "passports": products,
               "day": DAY, "saved": {}, "investment": {}}
    before = deepcopy(context)
    en, ar = commerce.chat("We have AED 4 million available to invest in manufacturing capability in Dubai. "
                           "What should we manufacture locally to improve our export competitiveness?", **context)
    assert all(value in en for value in ("Simulation", "Dubai bottle cell", "1,620,000", "6,697,615",
                                          "15 months", "Validate demand"))
    assert "محاكاة" in ar and "خط عبوات دبي" in ar
    reduced = commerce.chat("لدينا ٦٠٠٬٠٠٠ درهم للاستثمار في التصنيع المحلي", **context)
    assert "Shared PET line" in reduced[0] and "المشترك" in reduced[1]
    assert "Keep current" in commerce.chat("Invest AED 0", **context)[0]
    assert "one amount" in commerce.chat("Invest USD 5 million", **context)[0]
    assert "passports" in commerce.chat("Invest AED 4 million", **{**context, "passports": []})[0]
    assert context == before


@pytest.mark.parametrize("question,controls", [
    ("manufacture locally with risk at most 3/5 and payback under one year under aed 500,000",
     {"max_risk": 3, "max_payback_months": 11, "budget_aed": D("499999.99")}),
    ("صنع محلي بمخاطر أقل من 4 واسترداد خلال سنتين دون رفع أسعار البيع",
     {"max_risk": 3, "max_payback_months": 24, "permit_new_terms": False}),
    ("local manufacturing with zero capital", {"budget_aed": D(0)}),
    ("local investment with no new buyer terms and payback at most 12 months",
     {"permit_new_terms": False, "max_payback_months": 12}),
])
def test_commercial_chat_limits_are_distinct_units(question, controls):
    from cepa.investment_chat import constraints

    changes, clarification = constraints(question)
    assert clarification is None
    assert changes == {"controls": controls, "local": True}


@pytest.mark.parametrize("question", [
    "what should i manufacture locally with low risk?",
    "what should i invest in with no budget limit?",
    "manufacture locally with payback below one month",
    "local manufacturing with zero budget and aed 200,000 available",
    "what can i manufacture locally assuming aed 40,000 in annual operating costs?",
    "ما الاستثمار المحلي الذي يحقق ربح 100000 درهم؟",
])
def test_unsupported_or_inconsistent_terms_request_clarification(question):
    from cepa.investment_chat import constraints

    changes, clarification = constraints(question)
    assert changes is None
    assert clarification and all(clarification)
