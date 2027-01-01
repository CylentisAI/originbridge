"""Investment economics for national lines, conditional periods and production alone."""
from copy import deepcopy
from datetime import date
from decimal import Decimal as D

import pytest

from cepa import investment
from cepa.commerce_ledger import public
from cepa.investment_engine import Portfolio
from cepa.investment_inputs import Controls, Project, prepare
from test_commerce_partners import DAY, supplied


def portfolio(iso, *, factory=False, day=DAY, valuation=True, verified=False):
    row = supplied(iso)
    details = row.bom_lines[0].model_dump()
    s = supplied(iso, annual_shipments=12, bom_lines=[
        {**details, "origin_country": "ID" if verified else "CN", "origin_verified": verified,
         "swappable": True, "supplier_name": "Fictional Inc", "hs_code": row.product_hs_code[:6],
         "cost_aed": 70000}])
    p = {"id": "P1", "sku": "FICT-SKU", "version": 1, "shipment": s.model_dump()}
    products, plan, _, _, _ = prepare([p], day, {})
    plan.links[0].key = "TEST"
    plan.links[0].quantity = D(1)
    plan.controls = Controls(budget_aed=2000, horizon_years=1, rate_pct=0, max_risk=3,
                             manufacturing_only=factory, permit_new_terms=True)
    plan.projects = [Project(
        id="A", name="Fictional machine", enabled=True, route="in_house", key="TEST", country="AE",
        origin="assumption", capex_aed=1200, fixed_aed=240, unit_cost_aed=69000, capacity=12,
        lead_months=0, risk=2,
    )]
    if valuation:
        plan.lots[0].value_link = "independent"
        plan.lots[0].valuation_reference = "Customs value fixed by broker assumption"
    if not factory:
        plan.lots[0].capture_pct = D(25)
    return products, plan


def saved_plan(iso, day=DAY):
    products, plan = portfolio(iso, day=day)
    settings = dict(passports=products, day=day, saved={})
    token = investment.view(**settings)["token"]
    payload = dict(token=token, plan=public(plan.model_dump()))
    preview = investment.command("preview", payload, **settings)
    assert preview["sensitive"] and preview["preview"] and not preview["saved"]
    settings["saved"] = investment.command("save", payload, **settings)["_save"]
    return settings


@pytest.mark.parametrize("iso,duty,basis", [
    ("ID", 0, "forecast"), ("KR", 37440, "forecast"), ("NZ", 72000, "forecast"),
    ("VN", 53280, "forecast"), ("MU", 108000, "forecast"), ("KH", 504000, "forecast"),
    ("AZ", 216000, "forecast"), ("GE", 172800, "forecast"), ("EAEU", 47520, "forecast"),
    ("CR", 216000, "forecast"), ("RS", 129600, "dated"), ("TR", 31680, "forecast"),
])
def test_commercial_run_rate_and_authority_scope(iso, duty, basis):
    pp, plan = portfolio(iso, verified=iso == "ID")
    model = Portfolio(pp, plan, DAY)
    result = model.compare(sensitivities=False)
    assert len(model.inventory()["destinations"]) == 20
    assert not result["pricing_holds"] and not result["unpriced"]
    option = result["recommended"]
    assert option["annual_duty_aed"] == duty
    # Existing originating materials in the Indonesian control already
    # qualify. The machinery can lower cost but cannot unlock duty twice.
    assert option["annual_revenue_aed"] == duty / 4
    assert option["annual_exporter_aed"] == (70000 - 69000) * 12 - 240 + duty / 4
    assert option["annual_buyer_aed"] == duty * 3 / 4
    assert option["annual_combined_aed"] == duty + 11760
    periods = option["products"][0]["intervals"]
    assert all(row["basis"]["comparison_basis"] == basis for row in periods)
    assert all(row["basis"]["import_duty"]["sources"] for row in periods)
    assert periods[0]["from"] == 1 and periods[-1]["through"] == 12
    if iso == "ID":
        assert not option["products"][0]["unlocked"]


def test_insufficient_origin_evidence_is_not_assumed_in_production_only_mode():
    pp, plan = portfolio("ID", factory=True)
    result = Portfolio(pp, plan, DAY).compare()
    assert not result["recommended"] and result["unpriced"] and result["pricing_holds"] == ["assessment"]


@pytest.mark.parametrize("day,periods,npv", [
    (date(2026, 11, 30), [(1, 1, 9960), (2, 12, 15000)], 54300),
    (date(2026, 12, 11), [(1, 12, 15000)], 55560),
])
def test_malaysian_price_shift_first_period_dec_30_or_jan_11(day, periods, npv):
    settings = saved_plan("MY", day)
    answer = investment.view(**settings)
    selection = answer["result"]["recommended"]
    item, = selection["products"]
    assert item["hs"] == "8481807100"
    assert all(q["basis"]["comparison_basis"] == "forecast" for q in item["intervals"])
    assert [(q["from"], q["through"], q["duty_aed"]) for q in item["intervals"]] == periods
    assert selection["npv_aed"] == npv == 12 * 1000 - 240 - 1200 + sum(
        (end - start + 1) * gross / 4 for start, end, gross in periods
    )
    stresses = {x["key"]: x for x in answer["result"]["sensitivities"]}
    assert stresses["no_preference"]["npv_aed"] == stresses["no_capture"]["npv_aed"] == 10560
    en, ar = investment.answer("What should I invest in?", **settings)
    assert f"{npv:,}" in en and f"{npv:,}" in ar and "forecasts" in en and "توقعات" in ar
    assert "Import taxes are excluded" in en and "ضريبة الاستيراد مستبعدة" in ar
    assert ("first full-output month" in en) == (len(periods) > 1)


@pytest.mark.parametrize("iso", ["JO", "UA", "IL", "CD", "CL"])
def test_partial_or_unverified_schedule_can_never_produce_a_priced_ranking(iso):
    pp, plan = portfolio(iso)
    result = Portfolio(pp, plan, DAY).compare()
    assert result["unpriced"] and result["failure_counts"] == {"schedule": 1}
    assert result["recommended"] is None
    held = next(row for row in result["sensitivities"] if row["key"] == "no_preference")
    assert held["main_constraint"] == "schedule" and held["unpriced"] and held["npv_aed"] is None
    # The separate production-only mode has no dependency on a tax, duty or price model.
    products, alternative = portfolio(iso, factory=True, valuation=False)
    alternative.lots[0].price_aed = alternative.lots[0].customs_aed = None
    cost = Portfolio(products, alternative, DAY).compare()
    chosen = cost["recommended"]
    assert chosen["manufacturing_only"] and chosen["npv_aed"] == 10560
    assert chosen["annual_exporter_aed"] == 11760 and chosen["annual_revenue_aed"] == 0
    assert chosen["annual_duty_aed"] is chosen["annual_buyer_aed"] is chosen["annual_combined_aed"] is None
    assert len(cost["sensitivities"]) == 7
    item = chosen["products"][0]
    assert not item["unlocked"] and item["intervals"][0]["customs_aed"] is None
    alternative.lots[0].buyer_floor_aed = D(1)
    assert Portfolio(products, alternative, DAY).compare()["failure_counts"] == {"factory_scope": 1}


def test_ukraine_mixed_periods_preserve_the_unsupported_jan_11_rate():
    day = date(2026, 12, 11)
    pp, plan = portfolio("UA", day=day)
    model = Portfolio(pp, plan, day)
    assert plan.lots[0].hs == "8418102010"
    early, later = model.windows["P1"]
    assert early["pair"] is None and (early["from"], early["through"]) == (1, 6)
    assert early["basis"]["comparison_basis"] == "review" and early["basis"]["import_duty"]["issue"]
    assert later["basis"]["comparison_basis"] == "forecast" and later["from"] == 7
    # Six months of commissioning leave no operational claim for the
    # unresolved first half. Neither duty nor production credit is backfilled.
    plan.projects[0].lead_months = 6
    result = Portfolio(pp, plan, day).compare()["recommended"]
    assert result["full_month"] == 7 and result["npv_aed"] == 6 * (1000 + 3960 / 4 - 20) - 1200


def test_chat_requests_production_only_without_rewriting_the_saved_comparison():
    settings = saved_plan("UA", date(2026, 12, 11))
    baseline = deepcopy(settings)
    en, ar = investment.answer("What should I invest in?", **settings)
    assert "lacks a supported duty" in en and "الإنتاج فقط" in ar
    for prompt in ("Consider only production costs", "أريد الاستثمار في التصنيع وفق تكاليف الإنتاج فقط"):
        en, ar = investment.answer(prompt, **settings)
        assert "10,560" in en and "10,560" in ar and "Production costs only" in en and "تكاليف الإنتاج فقط" in ar
        assert "No duty" in en and "planning date only" in en
    assert baseline == settings
    assert investment.view(**settings)["result"]["unpriced"]


def test_no_silent_bridge_or_market_substitution():
    pp, plan = portfolio("MY", valuation=False)
    result = Portfolio(pp, plan, DAY).compare()
    assert not result["recommended"] and result["pricing_holds"] == ["value_link"]
    with pytest.raises(ValueError, match="same HS6"):
        # Reusing an exact but unrelated paper bag line for a valve.
        lot = plan.lots[0]
        lot.destination, lot.hs, lot.import_country = "UAE-EAEU", "4819300001", "KZ"
        Portfolio(pp, plan, DAY)
    lot.hs, lot.import_country = "8481800010", None
    with pytest.raises(ValueError, match="Kazakhstan"):
        Portfolio(pp, plan, DAY)
    lot.destination, lot.hs = "UAE-TR", "848180400000"
    lot.value_link, lot.valuation_reference = "independent", "Market-specific scenario"
    pp[0]["shipment"]["incoterm"] = "CIF"
    with pytest.raises(ValueError, match="FOB"):
        Portfolio(pp, plan, DAY)
    lot.market_fob_aed = D(99500)
    rerouted = Portfolio(pp, plan, DAY)
    assert rerouted.base["P1"][0].fob_value_aed == 99500
    check = rerouted.inventory()["products"][0]["market_check"]
    assert "ball valve" in check["product"] and "tyres" in check["description"]
    assert not check["ready"] and check["url"].startswith("https://ticaret.gov.tr/")
    blocked = rerouted.compare()
    assert blocked["unpriced"] and not blocked["recommended"]
    assert blocked["pricing_holds"] == ["market_match"]
    # The capacity cut cannot supply the volume regardless of tariff. Its
    # only feasible benchmark is no investment. All priceable volumes wait.
    for trial in blocked["sensitivities"]:
        assert trial["best"] is None
        if trial["key"] == "capacity":
            assert trial["main_constraint"] == "capacity" and trial["npv_aed"] == 0
        else:
            assert trial["main_constraint"] == "market_match" and trial["npv_aed"] is None


def test_matching_frames_with_a_new_market_need_fresh_destinations_and_proof():
    pp, plan = portfolio("CL")
    source = pp[0]["shipment"]
    source.update(incoterm="CIF", has_trq_authorization=True, consignee_name="Old Buyer",
                  third_country_transit=True, transit_country="SG", transit_under_customs_control=True,
                  transit_non_manipulation_cert=True, third_party_invoicing_declared=True,
                  supporting_docs=[dict(doc_type="letter_of_credit", doc_id="LC-001",
                                        text="Original buyer", doc_value_aed=105000)])
    preserved = deepcopy(pp)
    lot = plan.lots[0]
    lot.destination, lot.hs, lot.import_country = "UAE-RS", "7610100000", None
    lot.market_fob_aed = D(99500)
    lot.valuation_reference = "Market-specific scenario"
    review = Portfolio(pp, plan, DAY)
    check = review.checks["P1"]
    assert "window" in check["description"].lower() and "window" in check["product"].lower()
    assert not check["materials"] and check["url"].endswith("#page=209")
    assert not review.compare()["recommended"]
    lot.market_classification = check["classification_token"]
    cleared = Portfolio(pp, plan, DAY)
    route = cleared.base["P1"][0]
    assert not any((route.supporting_docs, route.has_trq_authorization, route.consignee_name,
                    route.third_country_transit, route.transit_non_manipulation_cert,
                    route.transit_under_customs_control, route.third_party_invoicing_declared))
    choice = cleared.compare()["recommended"]
    assert choice["markets"] == ["UAE-RS"] and choice["annual_runs"] == 12
    assert choice["products"][0]["obligations"] == ["buyer_terms", "new_proof"]
    assert pp == preserved
    for update in ({"version": 4}, {"shipment": {**source, "product_name": "Different goods"}}):
        changed = [{**pp[0], **update}]
        assert Portfolio(changed, plan, DAY).compare()["pricing_holds"] == ["market_match"]
    assert Portfolio(pp, plan, date(2026,12,30)).compare()["pricing_holds"] == ["market_match"]
    lot.destination, lot.hs = "UAE-AU", "76101000"
    assert Portfolio(pp, plan, DAY).compare()["pricing_holds"] == ["market_match"]


def test_process_and_page_evidence_stays_with_its_market_classification_and_operation():
    from cepa.commerce_screen import hypothetical
    from cepa.investment_market import reroute_inputs
    from cepa.models import ShipmentInput
    record = dict(scope_sha256="a" * 64, finding="exception_documented",
                  reference="Private process record 8", page=2)
    source = supplied("CL", process_record=record, parts_heading="same_heading", supporting_docs=[
        dict(doc_type="commercial_invoice", doc_id="IN-1", text="Original invoice fields",
             doc_value_aed=100000, doc_incoterm="FOB", doc_consignee="First buyer",
             field_pages={"doc_value_aed": 3, "doc_incoterm": 4, "doc_consignee": 5})])
    before = source.model_dump()
    new = reroute_inputs(source, {"market": "UAE-RS", "ready": True})
    assert new.process_record is None and new.parts_heading is None and not new.supporting_docs
    for changes in ({"corridor": "UAE-RS", "hs": "7610100000"},
                    {"hs": "76109000"}, {"operation": "extrusion_fabrication"}):
        trial, _ = hypothetical(source, {}, fob_change=D(0), customs=D(120000), reprice=False, **changes)
        assert trial.process_record is None
        if "operation" not in changes:
            assert trial.parts_heading is None
            assert trial.supporting_docs[0].field_pages == {"doc_consignee": 5}
        ShipmentInput.model_validate(trial.model_dump())
    pricing, _ = hypothetical(source, {}, fob_change=D(100), customs=D(120000), reprice=True)
    assert pricing.process_record == source.process_record
    assert pricing.supporting_docs[0].field_pages == {"doc_incoterm": 4, "doc_consignee": 5}
    assert source.model_dump() == before


@pytest.mark.parametrize("iso,code", [("NZ", "3304990019A"), ("IL", "2008199100/2")])
def test_check_characters_cannot_change_under_a_saved_product(iso, code):
    pp, plan = portfolio(iso)
    plan.lots[0].hs = code
    with pytest.raises(ValueError, match="passport classification"):
        Portfolio(pp, plan, DAY)
