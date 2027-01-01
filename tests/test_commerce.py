"""Cash-flow reference calculations, origin holds and private buyer documents."""
from copy import deepcopy
from datetime import date, timedelta
from decimal import Decimal as D
from random import Random

import pytest

from cepa import commerce
from cepa.commerce_ledger import Charges, Costs, Ledger, Rates, Terms, import_charges, read_model, responsibility
from cepa.commerce_screen import analyse, defaults
from cepa.examples import _build

DAY = date(2026, 12, 29)
CENT = D("0.01")


def sample(name="skincare_india"):
    raw = deepcopy(_build(DAY)[name]["shipment"])
    return {"case_id": "OB-TEST", "revision": 3, "shipment": deepcopy(raw), "original_shipment": raw}


def args(name="skincare_india"):
    return {"case": sample(name), "day": DAY, "owner": "fixture", "passports": [], "saved": {}}


def terms(case, **changes):
    return read_model(Terms, {**defaults(case, DAY).model_dump(), **changes})


def margin(context):
    return commerce.view("margin", **context)


def save(context, **changes):
    old = margin(context)
    response = commerce.command("margin", "save", {
        "token": old["token"], "terms": {**old["terms"], **changes}}, **context)
    context["saved"] = response["_save"]
    return margin(context)


def action(context, kind, **values):
    state = margin(context)
    response = commerce.command("margin", kind, {
        "token": state["token"], "digest": state["source_digest"], **values}, **context)
    if "_save" in response:
        context["saved"] = response["_save"]
    return response


@pytest.mark.parametrize("code,offset,basis,gross", [
    ("33049990", 0, "historical", 143000), ("48239090", 0, "dated", 71500),
    ("33049990", 1, "forecast", 143000), ("48239090", 1, "forecast", 71500),
    ("60063100", 0, "review", None),
])
def test_revised_forecast_uses_the_originating_margin_evidence(code, offset, basis, gross):
    case = sample()
    day = DAY + timedelta(days=offset)
    for key in ("shipment", "original_shipment"):
        case[key].update(product_hs_code=code, supporting_docs=[], assessment_date=day.isoformat(),
                         expected_shipment_date=day.isoformat())
    # The original case snapshot may be older than the revised comparison.
    case["verdict"] = {"economics": {"comparison_basis": "stale"}}
    calculation = analyse(case, defaults(case, day), day, fast=True)
    source = calculation["evidence"]
    assert source["comparison_basis"] == source["national"]["comparison_basis"] == basis
    assert "comparison_pct" not in source["national"]["import_duty"]
    revised = commerce.forecast(case=case, day=day, saved={})
    if gross is None:
        assert revised is None
    else:
        assert revised["comparison_basis"] == basis and revised["gross_aed"] == gross


def test_published_examples_use_original_currency_units_and_no_conversion():
    # CBIC, Imports of Goods and Services, p.2. Historical 100 rupee valuation
    # example. Exempt cesses in this case. See source URLs in docs/commerce.md.
    india = import_charges(D(100), D(10), D(0), D(18), D(0))
    assert india["basic_aed"] == 10
    assert india["tax_base_aed"] == 110
    assert india["tax_aed"] == D("19.80")
    assert india["duty_aed"] + india["net_tax_aed"] == D("29.80")
    # ABF Import Declaration Guide §3.6 Fig.1, historical AUD arithmetic.
    australia = import_charges(D(2000), D(5), D(0), D(10), D(100), D(150))
    assert australia["duty_aed"] == 100
    assert australia["tax_base_aed"] == 2250
    assert australia["tax_aed"] == australia["recoverable_aed"] == 225
    assert australia["net_tax_aed"] == 0


@pytest.mark.parametrize("term,keys,risk", [
    ("EXW", "", "at_disposal"),
    ("FCA", "E", "carrier"),
    ("FAS", "E", "alongside"),
    ("FOB", "E", "on_board"),
    ("CPT", "EF", "carrier"),
    ("CIP", "EFI", "carrier"),
    ("CFR", "EF", "on_board"),
    ("CIF", "EFI", "on_board"),
    ("DAP", "EFIL", "destination_ready"),
    ("DPU", "EFILU", "destination_unloaded"),
    ("DDP", "EFILCDT", "destination_ready"),
])
def test_payer_matrix_and_conservation(term, keys, risk):
    fields = dict(E="export_clearance", F="freight", I="insurance", C="import_clearance",
                  L="delivery", U="unloading", D="duty", T="import_tax")
    allocations = responsibility(Terms(incoterm=term))
    assert allocations["risk_point"] == risk
    for code, field in fields.items():
        assert allocations[field] == ("seller" if code in keys else "buyer")
    charges = Charges(freight=64, insurance=32, export_clearance=16, import_clearance=8, delivery=4, unloading=2)
    config = Terms(incoterm=term, price_aed=1200, customs_aed=1000, before=charges, after=charges)
    book = Ledger(config, Rates("UAE-IN", D(20), D(0)), Costs(D(25)))
    row = book.compare(D(0))
    assert row["before"]["seller_route_aed"] + row["before"]["buyer_route_aed"] == 126
    assert row["combined_delta_aed"] == 175
    assert row["exporter_delta_aed"] == (175 if term == "DDP" else -25)
    assert row["importer_delta_aed"] == (0 if term == "DDP" else 200)


def _rounded(numerator, denominator):
    """Independent, non-negative nearest integer reference in fils."""
    return (2 * numerator + denominator) // (2 * denominator)


def test_separate_integer_reference_for_fob_duty_tax_financing_and_allocation():
    rng = Random(1481)
    for _ in range(120):
        # All values up to the final comparison are integer fils.
        invoice, customs, uplift, freight = [rng.randint(10000, 5000000) for _ in range(4)]
        apr, d0, d1 = rng.randint(1, 25), rng.randint(0, 40), rng.randint(1, 140)
        base_rate, preferred = rng.randint(10, 35), rng.randint(1, 9)
        tax, credit = rng.randint(1, 19), rng.randint(0, 100)
        extra, buy, setup = rng.randint(0, 5500), rng.randint(0, 5000), rng.randint(0, 2500)
        units = lambda v: D(v) / 100
        config = Terms(incoterm="FOB", price_aed=units(invoice), customs_aed=units(customs),
                       before=Charges(freight=40), after=Charges(freight=40 + units(freight)),
                       import_tax_pct=tax, recoverable_pct=credit, surcharge_pct=10, seller_apr_pct=apr,
                       days_before=d0, days_after=d1, buyer_extra_aed=units(buy), setup_aed=units(setup))
        book = Ledger(config, Rates("UAE-IN", D(base_rate), D(preferred)), Costs(units(extra)))
        row = book.compare(units(uplift))
        new_value = customs + uplift + freight
        old_duty = _rounded(customs * base_rate * 110, 10000)
        new_duty = _rounded(new_value * preferred * 110, 10000)
        old_tax = _rounded((customs + old_duty) * tax, 100)
        new_tax = _rounded((new_value + new_duty) * tax, 100)
        net_tax_saving = old_tax - _rounded(old_tax * credit, 100) - new_tax + _rounded(new_tax * credit, 100)
        finance = _rounded((invoice + uplift) * d1 * apr, 36500) - _rounded(invoice * d0 * apr, 36500)
        seller = uplift - extra - setup - finance
        buyer = old_duty - new_duty + net_tax_saving - uplift - freight - buy
        assert row["exporter_delta_aed"] == units(seller)
        assert row["importer_delta_aed"] == units(buyer)
        assert row["combined_delta_aed"] == units(buyer + seller)
        assert row["gross_aed"] == units(old_duty - new_duty)
        assert row["after"]["customs_aed"] == units(new_value)


@pytest.mark.parametrize("corridor,term,cv,fob,taxable", [
    ("UAE-IN", "FOB", 1150, 120, 1207.50),
    ("UAE-IN", "CIF", 1120, 90, 1176),
    ("UAE-AU", "FOB", 1120, 120, 1256),
    ("UAE-AU", "CIF", 1090, 90, 1224.50),
])
def test_reprice_adds_receiving_transport_once(corridor, term, cv, fob, taxable):
    config = Terms(incoterm=term, price_aed=900, customs_aed=1000,
                   before=Charges(freight=40, insurance=10), after=Charges(freight=65, insurance=15),
                   import_tax_pct=10, recoverable_pct=50)
    row = Ledger(config, Rates(corridor, D(15), D(5)), Costs()).compare(D(120))
    assert row["after"]["customs_aed"] == cv
    assert row["fob_change_aed"] == fob
    assert row["after"]["tax_base_aed"] == taxable
    assert row["same_value_relief_aed"] != row["gross_aed"]
    assert row["after"]["buyer_cash_aed"] - row["after"]["buyer_landed_aed"] == row["after"]["recoverable_aed"]


def test_ddp_backsolves_embedded_levies_and_seller_keeps_relief_at_a_fixed_total():
    terms_ = Terms(incoterm="DDP", price_aed=1320, customs_aed=1000, import_tax_pct=10, recoverable_pct=0)
    book = Ledger(terms_, Rates("UAE-IN", D(20), D(10)), Costs())
    fixed = book.compare(D(0))
    # 1,320 / (1.10 * 1.10) = 1,090.909... when duties are separately identifiable.
    assert fixed["after"]["customs_aed"] == D("1090.91")
    assert fixed["after"]["tax_aed"] == 120
    assert fixed["after"]["duty_aed"] == D("109.09")
    assert fixed["exporter_delta_aed"] == D("90.91")
    assert fixed["importer_delta_aed"] == 0
    discount = book.compare(-D(110))
    assert discount["after"]["customs_aed"] == 1000
    assert (discount["exporter_delta_aed"], discount["importer_delta_aed"]) == (0, 110)


@pytest.mark.parametrize("term", ["CIF", "FOB", "DDP", "DPU"])
def test_fils_price_solver_with_nonzero_preference_recovery_and_interest(term):
    config = Terms(incoterm=term, price_aed=14550, customs_aed=11000, seller_apr_pct=12, days_before=15,
                   days_after=60, floor_aed=400, share_pct=40, import_tax_pct=18, recoverable_pct=63,
                   surcharge_pct=10, before=Charges(insurance=25), after=Charges(insurance=28))
    book = Ledger(config, Rates("UAE-IN", D(17), D(4)), Costs(D(163)))
    goals = book.price_limits()
    ceiling = goals["buyer_ceiling_change_aed"]
    assert book.compare(ceiling)["importer_delta_aed"] >= 400
    assert book.compare(ceiling + CENT)["importer_delta_aed"] < 400
    for name, target in [("break_even_change_aed", 0), ("share_change_aed", 40)]:
        point = goals[name]
        row = book.compare(point)
        assert row["exporter_delta_aed"] * 100 >= row["combined_delta_aed"] * target
        for i in range(1, 60):
            prior = book.compare(point - CENT * i)
            assert prior["exporter_delta_aed"] * 100 < prior["combined_delta_aed"] * target


@pytest.mark.parametrize("bad", [
    {"shipments": True}, {"shipments": 0}, {"days_after": 367}, {"price_aed": True},
    {"replacement_total": 20, "supplier_once_aed": 20}, {"replacement_total": 20, "fx_to_aed": 2},
    {"valuation_reference": "", "basis": "reviewed"}, {"before": {"freight": "NaN"}},
    {"import_tax_pct": 15, "recoverable_pct": 110}, {"share_pct": "50.00001"},
    {"price_aed": "001.001"}, {"floor_aed": -100}, {"discount_pct": 100},
    {"assumptions_confirmed": 1}, {"valid_until": "2027-02-30"}, {"place": "<b>Dubai</b>"},
    {"incoterm": "CIP", "insurance_by": "buyer"}, {"incoterm": "FOB", "unloading_by_carrier": True},
    {"seller_apr_pct": 100, "days_after": 365}, {"currency": "USD", "fx_to_aed": "-1"},
    {"replacement_total": "1e100"}, {"after": {"freight": float("inf")}}, {"already_approved": True},
])
def test_no_coercion_and_no_unrecognised_financial_fields(bad):
    with pytest.raises(ValueError):
        read_model(Terms, bad)


def test_shipment_screen_price_strategies_and_authority_caps_preserve_original():
    case = sample()
    source = deepcopy(case)
    state = analyse(case, terms(case, strategy="protect", floor_aed=50000), DAY)
    assert case == source
    assert state["available"] and not state["can_approve"]
    assert state["screen"]["status"] == "DOES_NOT_QUALIFY"
    assert state["proposal"]["line_ids"] == ["BOM-04"]
    prices = state["strategies"]
    assert len(prices) == 6
    assert prices["hold"]["exporter_delta_aed"] == -7080
    assert prices["hold"]["importer_delta_aed"] == 143000
    assert prices["hold"]["combined_delta_aed"] == 135920
    assert prices["recover"]["price_aed"] == 657080
    assert prices["recover"]["exporter_delta_aed"] == 0
    assert prices["share"]["price_aed"] == 725040
    assert prices["share"]["exporter_delta_aed"] == prices["share"]["importer_delta_aed"] == 67960
    assert prices["protect"]["price_aed"] == 743000
    assert prices["protect"]["importer_delta_aed"] == 50000
    assert prices["protect"]["exporter_delta_aed"] == 85920
    assert "credit" in prices["protect"]["issues"]
    assert state["limits"]["credit_ceiling_aed"] == 650000
    assert state["limits"]["maximum_supplier_premium_aed"] == 0
    assert state["limits"]["without_credit_premium_aed"] == 93000
    assert state["sensitivity"]["standard"]["gross_aed"] == -20460
    assert state["sensitivity"]["standard"]["importer_delta_aed"] == -113460


def test_supplier_limit_applies_to_supplier_only_other_outlays_still_hit_margin():
    c = sample("aluminum_india")
    c["max_extra_aed"] = 15300
    state = analyse(c, terms(c, strategy="share", certification_aed=2000, tooling_aed=900), DAY)
    assert "budget" not in state["selected"]["issues"]
    assert state["limits"]["maximum_supplier_premium_aed"] == 15300
    assert state["selected"]["seller_cost_change_aed"] == 18200
    c["max_extra_aed"] = 15299.99
    assert "budget" in analyse(c, terms(c, strategy="share"), DAY)["selected"]["issues"]


def test_one_off_costs_fx_and_discount_thresholds_use_one_delivery_total():
    c = sample()
    config = terms(c, shipments=4, currency="USD", fx_to_aed="3.5", replacement_total=36000,
                   supplier_once_aed=6000, tooling_aed=12000, setup_aed=2400, seller_risk_aed=300,
                   certification_aed=150, manufacturing_aed=50, buyer_extra_aed=40,
                   strategy="volume", discount_pct=1, discount_from=4)
    state = analyse(c, config, DAY)
    row = state["selected"]
    assert state["proposal"]["delivered_aed"] == 126000
    assert row["supplier_extra_aed"] == 8000
    assert row["one_off_aed"] == 20400
    assert row["price_change_aed"] == -6500
    assert row["exporter_delta_aed"] == -29400
    assert row["annual_exporter_aed"] == -20400 - 4 * 9000
    assert row["annual_importer_aed"] == 4 * (143000 + 6500 - 40)
    assert row["annual_combined_aed"] == row["annual_importer_aed"] + row["annual_exporter_aed"]
    assert state["sensitivity"]["volume"]["price_change_aed"] == 0
    assert state["sensitivity"]["fx"]["exporter_delta_aed"] == -41400
    below = analyse(c, config.model_copy(update={"shipments": 3}), DAY)
    assert not below["available"] and below["selected"]["issues"] == ["volume"]


@pytest.mark.parametrize("name,status", [
    ("carotar_audit", "BLOCKED_ORIGIN_CONTRADICTION"),
    ("chocolate_trap", "BLOCKED_INSUFFICIENT_OPERATION"),
    ("valves_australia", "HOLD_MISSING_ORIGIN_FACTS"),
])
def test_inconvenient_evidence_is_never_removed_to_price_a_switch(name, status):
    state = margin(args(name))
    assert state["screen"]["status"] == status
    assert not state["available"] and state["buyer"] is None and not state["can_approve"]


@pytest.mark.parametrize("changes,issue", [
    ({"customs_aed": None}, "customs"), ({"price_aed": 500000}, "price_anchor"),
    ({"price_aed": None}, "price"), ({"import_tax_pct": 18}, "recovery"),
    ({"incoterm": None}, "term"), ({"basis": "unsupported"}, "valuation"),
    ({"source": "unknown"}, "no_source"),
])
def test_unknown_input_never_becomes_a_costless_assumption(changes, issue):
    c = sample()
    state = analyse(c, terms(c, **changes), DAY)
    assert issue in state["issues"]
    assert not state["available"] and state["selected"] is None


def test_missing_customs_or_classification_do_not_inherit_fob_or_destination_suffix():
    c = sample()
    base = c["original_shipment"]
    base.update(customs_value_aed=None)
    assert defaults(c, DAY).customs_aed is None
    assert not analyse(c, defaults(c, DAY), DAY)["available"]
    for code in ("330499", "99999999", "33049990-script"):
        base["product_hs_code"] = code
        state = analyse(c, terms(c, customs_aed=648000), DAY)
        assert state["screen"]["status"] == "HOLD_CLASSIFICATION"
        assert not state["available"]


def test_accepted_quote_uses_paid_total_and_disallows_expired_evidence_or_budget_reuse():
    c = sample()
    row = c["shipment"]["bom_lines"][3]
    row.update(cost_aed=126850, origin_country="AE", supplier_name="Confidential supplier", currency="AED")
    c.update(target_line_id="BOM-04", latest_quote={"quoted_price_aed": 126850,
             "quote_valid_until": "2027-01-01", "negotiated": {"one_off_aed": 3850}}, deal={"switch_cost_aed": 8850})
    before = deepcopy(c)
    model = terms(c, shipments=5, place="Jebel Ali", minimum_margin_aed=-8850, assumptions_confirmed=True)
    state = analyse(c, model, DAY)
    assert c == before
    assert state["proposal"]["basis"] == "quote"
    assert state["selected"]["exporter_delta_aed"] == -8850
    assert state["selected"]["annual_exporter_aed"] == -28850
    assert "quote_window" in state["cautions"]
    assert not state["can_approve"]
    c["latest_quote"]["quote_valid_until"] = "2026-12-28"
    for change in ({}, {"replacement_total": 124000}):
        changed = analyse(c, terms(c, **change), DAY)
        assert not changed["available"] and "quote_expired" in changed["issues"]


def test_approval_binds_exact_content_and_reconciliation_forecast_does_not_double_count():
    context = args("aluminum_india")
    initial = margin(context)
    with pytest.raises(PermissionError):
        action(context, "download")
    preview = commerce.command("margin", "preview", {
        "terms": {**initial["terms"], "strategy": "share"}, "token": initial["token"]}, **context)
    assert not preview["approved"] and preview["sensitive"] and not context["saved"]
    state = save(context, strategy="share", place="Jebel Ali", certification_aed=1234.56,
                 assumptions_confirmed=True, valuation_reference="Internal case file", basis="reviewed")
    assert state["can_approve"] and state["approval"] == "draft"
    for bad in (False, 1, "true"):
        with pytest.raises(PermissionError):
            action(context, "approve", acknowledge=bad)
    with pytest.raises(ValueError):
        action(context, "approve", acknowledge=True, digest="wrong")
    with pytest.raises(ValueError):
        action(context, "approve", acknowledge=True, buyer="modified buyer text")
    accepted = action(context, "approve", acknowledge=True)
    assert accepted["sent"] is False
    with pytest.raises(PermissionError):
        action(context, "approve", acknowledge=True)
    assert margin(context)["approved"]
    receipt = action(context, "download")
    assert receipt["buyer"] == state["buyer"]
    assert receipt["sensitive"] and receipt["status"] == "approved_unsent"
    for text in receipt["buyer"].values():
        for confidential in ("Internal case file", "1,234.56", "355,300", "340,000", "15,300",
                             "margin", "supplier", "BOM-01", context["case"]["case_id"]):
            assert confidential not in text
        assert "Jebel Ali" in text and "FOB" in text
    assert "المشتري" in receipt["buyer"]["ar"]
    assert "Historical comparison" in receipt["buyer"]["en"]
    assert "مقارنة تاريخية" in receipt["buyer"]["ar"]
    forecast = commerce.forecast(**{key: context[key] for key in ("case", "saved", "day")})
    assert forecast["approved"] and forecast["source_digest"] == receipt["digest"]
    assert forecast["combined_delta_aed"] == 104465.44
    assert forecast["factors"]["seller_cost_change_aed"] == 16534.56
    en, ar = commerce.chat("buyer draft", **context, investment={})
    assert "Approved" in en and "غير مرسلة" in ar
    action(context, "revoke")
    assert margin(context)["approval"] == "revoked"
    with pytest.raises(PermissionError):
        action(context, "download")
    assert "private" in commerce.chat("مسودة للمشتري", **context, investment={})[0]


def test_changed_revision_day_quote_and_product_withdraw_approval_and_reject_replay():
    context = args("aluminum_india")
    save(context, strategy="share", place="Port Rashid", assumptions_confirmed=True)
    action(context, "approve", acknowledge=True)
    before = margin(context)
    for altered in ({"revision": 4}, {"latest_quote": {"source": "replaced"}}, {"max_extra_aed": 0}):
        added = {**context, "case": {**context["case"], **altered}}
        assert margin(added)["approval"] == "stale"
        with pytest.raises(PermissionError):
            action(added, "download")
        with pytest.raises(ValueError):
            commerce.command("margin", "download", {
                "token": before["token"], "digest": before["source_digest"]}, **added)
    assert margin({**context, "day": DAY + timedelta(days=1)})["approval"] == "stale"
    save(context, buyer_extra_aed=1)
    assert margin(context)["approval"] == "draft"
    context["case"]["original_shipment"]["product_name"] = "New edition"
    stale = margin(context)
    assert stale["stale"] and stale["previous_terms"]["buyer_extra_aed"] == 1
    assert stale["terms"]["buyer_extra_aed"] == 0
    assert commerce.forecast(**{key: context[key] for key in ("case", "saved", "day")}) is None
    with pytest.raises(PermissionError):
        margin({**context, "owner": ""})


def test_negotiation_uses_same_transaction_and_never_reapplies_delivery_costs():
    context = args()
    c = context["case"]
    c["target_line_id"] = "BOM-04"
    state = save(context, minimum_margin_aed=-9000, certification_aed=150, shipments=4)
    kwargs = dict(case=c, saved=context["saved"], switch_cost_aed=8850, offer_aed=126850, day=DAY, one_off_aed=1000)
    result = commerce.negotiation_margin(**kwargs)
    assert result["eligible"] and result["conditional"]
    assert result["exporter_delta_aed"] == -9000
    assert result["combined_delta_aed"] == state["selected"]["gross_aed"] - 9000
    assert commerce.negotiation_margin(**{**kwargs, "switch_cost_aed": 0}) is None
    assert commerce.negotiation_margin(**{**kwargs, "one_off_aed": 126850}) is None
    c["original_shipment"]["bom_lines"][3]["swappable"] = False
    assert commerce.negotiation_margin(**kwargs) is None


def test_bilingual_read_only_chat_answers_use_distinct_saving_and_price_inputs():
    context = args()
    baseline = deepcopy(context)

    def ask(question):
        return commerce.chat(question, **context, investment={})

    en, ar = ask("If I change the packaging supplier, how much money do I actually make?")
    assert "falls by AED 7,080" in en and "143,000" in en and "135,920" in en
    assert "Conditional" in en and "ينخفض" in ar and "المشتري" in ar
    price = ask("How much can I increase my price while leaving the customer at least AED 50,000 better off?")
    arabic = ask("كم أرفع السعر ليوفر المشتري ٥٠٬٠٠٠ درهم على الأقل؟")
    assert price == arabic
    assert all(token in price[0] for token in ("93,000", "743,000", "650,000", "credit", "amendment"))
    assert "الاعتماد" in arabic[1]
    changed = ask("Can I increase the price for my buyer by AED 20,000?")
    assert "670,000" in changed[0] and "123,000" in changed[0]
    assert ask("Can I raise my price to AED 670,000 for the customer?") == changed
    assert "discount" in ask("Can I leave my buyer at least AED 160,000?")[0]
    assert "657,080" in ask("What is my break-even price?")[0]
    for ambiguity in ("USD 50,000", "$10", "2000", "AED 45,00", "AED -123", "AED 1.3.2",
                      "AED 1000 or AED 2000", "EUR 1 million", "AED 1e6", "10%"):
        assert "one amount" in ask(f"Can I leave the buyer at least {ambiguity}?")[0]
    assert ask("Send buyer proposal") is None
    assert ask("اعتمد عرض المشتري") is None
    assert ask("Where is my shipment?") is None
    assert context == baseline
