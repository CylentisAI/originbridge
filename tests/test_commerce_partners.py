"""Commercial terms on nationally scoped shipments are opt-in and conditional."""
from datetime import date
from decimal import Decimal as D

import pytest

from cepa import commerce, outcomes, outcome_calc
from cepa.commerce_ledger import Costs, Ledger, QUOTE_CURRENCIES, Rates, Terms
from cepa.commerce_screen import analyse, defaults, duty_condition
from cepa.engine import evaluate_shipment
from cepa.models import ShipmentInput
from cepa.partner_screen import policies

DAY = date(2026, 12, 29)
# Independently specified comparisons at AED 120,000. These are bounded test
# scenarios. National tests separately pin the source text and line rulings.
GROSS = {
    "ID": 10320, "MY": 9960, "KR": 1560, "NZ": 6000, "VN": 2280,
    "MU": 9000, "JO": None, "KH": 42000, "AZ": 18000, "GE": 14400,
    "IL": 2520, "EAEU": 2040, "CL": 7200, "CR": 18000, "CD": 600,
    "RS": 7200, "TR": 2640, "UA": 2040,
}


def supplied(iso, **updates):
    row = policies()[iso]["example"]
    line = dict(
        line_id="BOM-01", description=row["material"], hs_code=row["material_hs"], cost_aed=52000,
        origin_country=row.get("sample_origin", "CN"), origin_verified=bool(row.get("sample_origin")),
    )
    d = dict(
        exporter_name="Fictional manufacturer", destination_corridor="UAE-" + iso,
        product_name=row["product"], product_hs_code=row["hs"], fob_value_aed=100000,
        ex_works_value_aed=90000, customs_value_aed=120000, assessment_date=DAY.isoformat(),
        expected_shipment_date=DAY.isoformat(), expected_import_date=DAY.isoformat(),
        import_country="KZ" if iso == "EAEU" else None, manufacturing_operation="substantial_manufacturing",
        confirmed_final_manufacture_uae=True, bom_lines=[line],
    )
    return ShipmentInput(**{**d, **updates})


def filed(s):
    v = evaluate_shipment(s).model_dump()
    return {"case_id": "OB-TEST", "shipment": s.model_dump(), "revision": 3,
            "original_shipment": s.model_dump(), "initial_verdict": v, "verdict": v}


def assumptions(**updates):
    return {
        "value_link": "independent", "tax_basis": "excluded", "place": "Jebel Ali, UAE",
        "valuation_reference": "Exporter private review XYZ-47", "assumptions_confirmed": True,
        "strategy": "negotiated", "price_change_aed": 100, **updates,
    }


def assigned(s, **patch):
    c = filed(s)
    t = Terms(**{**defaults(c, DAY).model_dump(), **assumptions(**patch)})
    return analyse(c, t, DAY, fast=True)


def sale(iso, when="2027-01-11", *, swappable=False):
    s = supplied(iso, expected_shipment_date=when, expected_import_date=when)
    if swappable:
        s.bom_lines[0].swappable = True
    c = filed(s)
    if swappable:
        c["target_line_id"] = "BOM-01"
    args = dict(owner="private", case=c, passports=[], day=DAY, saved={})
    initial = commerce.view("margin", **args)
    assert not initial["can_approve"] and not initial["available"]
    assert commerce.forecast(case=c, saved={}, day=DAY) is None
    t = {**initial["terms"], **assumptions()}
    args["saved"] = commerce.command("margin", "save", {"terms": t, "token": initial["token"]}, **args)["_save"]
    return args, commerce.view("margin", **args)


@pytest.mark.parametrize("iso,expected", GROSS.items())
def test_all_current_partner_examples_and_dated_splits(iso, expected):
    r = assigned(supplied(iso))
    assert r["partner_valuation"] and r["evidence"]["as_of"] == DAY.isoformat()
    proof = r["evidence"]["national"]
    assert proof["country"] == iso and proof["assumed_surcharge_pct"] is None
    if expected is None:
        assert not r["available"] and not r["can_approve"] and r["selected"] is None
        assert proof["shipment_scope"] == "origin_only" and "assessment" in r["issues"]
        return
    assert r["available"] and r["can_approve"] and r["cautions"] == [
        "conditional", "annual_run_rate", "basis_assumed", "valuation_scenario", "tax_omitted",
    ]
    assert proof["comparison_basis"] == "dated" and proof["shipment_scope"] == "full"
    assert proof["import_duty"]["sources"] and duty_condition(proof)[0].startswith("Dated")
    offer = r["selected"]
    assert offer["before"]["customs_aed"] == offer["after"]["customs_aed"] == 120000
    assert offer["after"]["tax_aed"] is offer["before"]["tax_base_aed"] is None
    assert offer["before"]["surcharge_aed"] == offer["after"]["surcharge_aed"] == 0
    assert offer["fob_aed"] == 100100 and offer["exw_aed"] == 90100
    assert offer["gross_aed"] == offer["combined_delta_aed"] == expected
    assert offer["importer_delta_aed"] == expected - 100 and offer["exporter_delta_aed"] == 100
    assert offer["origin"]["status"] == "QUALIFIES"


@pytest.mark.parametrize("when,gross", [("2026-12-30", 9960), ("2027-01-11", 15000)])
def test_future_malaysia_forecast_end_to_end_and_never_actual(when, gross):
    args, r = sale("MY", when)
    case = args["case"]
    assert r["hs"] == "8481807100" and r["selected"]["gross_aed"] == gross
    assert r["evidence"]["comparison_basis"] == r["evidence"]["national"]["comparison_basis"] == "forecast"
    assert r["evidence"]["national"]["import_duty"]["forecast"]
    en, ar = commerce.chat("Who gets the savings?", **args, investment={})
    for key, answer, qualifier in [("en", en, "forecast"), ("ar", ar, "توقع")]:
        proposal = r["buyer"][key]
        assert qualifier in answer and qualifier in proposal and f"{gross-100:,}" in answer
        assert "XYZ-47" not in proposal and "52,000" not in proposal and "BOM-01" not in proposal
    auth = {"token": r["token"], "digest": r["source_digest"]}
    with pytest.raises(PermissionError):
        commerce.command("margin", "download", auth, **args)
    agreed = commerce.command("margin", "approve", {**auth, "acknowledge": True}, **args)
    assert agreed["approval"] == "approved" and not agreed["sent"]
    args["saved"] = agreed["_save"]
    permitted = commerce.view("margin", **args)
    auth["token"] = permitted["token"]
    download = commerce.command("margin", "download", auth, **args)
    assert download["status"] == "approved_unsent" and download["buyer"] == r["buyer"]
    first = outcomes.original(case)
    price = commerce.forecast(case=case, saved=args["saved"], day=DAY)
    assert price["approved"] and price["conditional"] and price["comparison_basis"] == "forecast"
    assert first["gross_aed"] == price["gross_aed"] == gross and first["comparison_date"] == when
    book = outcome_calc.calculate(case, {"original": first, "revised": price}, [])
    assert not book["closed"] and book["metrics"]["paid_aed"] is None
    assert book["metrics"]["documented_duty_reduction_aed"] is None
    assert book["metrics"]["net_combined_aed"] is None
    args["saved"] = commerce.command("margin", "revoke", auth, **args)["_save"]
    auth["token"] = commerce.view("margin", **args)["token"]
    with pytest.raises(PermissionError):
        commerce.command("margin", "download", auth, **args)


@pytest.mark.parametrize("iso,reason", [
    ("UA", "origin test"), ("JO", "GAFTA"), ("CL", "Historical comparison"),
])
def test_no_proposals_or_forecasts_from_unpriced_or_historical_duty(iso, reason):
    args, r = sale(iso, swappable=True)
    c = args["case"]
    if iso == "UA":
        assert r["hs"] == "8418102010"
    assert not r["can_approve"] and r["buyer"] is None
    if iso == "CL":
        assert r["available"] and "historical_benchmark" in r["cautions"]
    else:
        assert r["evidence"]["national"]["shipment_scope"] == "origin_only" and not r["available"]
    en, ar = commerce.chat("Who gets the savings?", **args, investment={})
    assert reason in en and ar and "AED" not in en
    assert commerce.forecast(case=c, saved=args["saved"], day=DAY) is None
    assert commerce.negotiation_margin(case=c, saved=args["saved"], day=DAY,
                                       switch_cost_aed=100, offer_aed=52100) is None
    first = outcomes.original(c)
    assert first["gross_aed"] is first["preferential_aed"] is first["standard_aed"] is None
    if iso == "CL":
        assert first["benchmark_only"]
        assert outcome_calc.calculate(c, {"original": first}, [])["status"] == "unpriced"
    with pytest.raises(PermissionError):
        commerce.command("margin", "approve", {
            "token": r["token"], "digest": r["source_digest"], "acknowledge": True,
        }, **args)


@pytest.mark.parametrize("changes,hold", [
    ({"surcharge_pct": 10}, "surcharge"), ({"price_aed": None}, "price"),
    ({"price_aed": 100901}, "price_anchor"), ({"customs_aed": None}, "customs"),
    ({"value_link": None}, "value_link"), ({"valuation_reference": " "}, "value_link"),
    ({"tax_basis": None}, "tax_basis"), ({"tax_basis": "value_duty"}, "tax_basis"),
    ({"tax_extra_after_aed": 1}, "tax_basis"), ({"import_tax_pct": 8}, "tax_basis"),
    ({"import_tax_pct": 8, "tax_basis": "value_duty"}, "recovery"),
    ({"adjustments_aed": -120000}, "invalid_bases"),
])
def test_unsupported_foreign_value_or_tax_assumptions_remain_on_hold(changes, hold):
    r = assigned(supplied("MY"), **changes)
    assert hold in r["issues"] and not r["available"] and not r["can_approve"]


def test_customs_price_link_reprices_instead_of_using_unchanged_relief():
    result = assigned(supplied("MY"), price_change_aed=1000, adjustments_aed=200,
                      value_link="net_export", before={"freight": 500}, after={"freight": 800})
    row = result["selected"]
    # Buyer-paid carriage is included in landed cost. The stated bridge adds
    # exactly AED 200, independent of a foreign country's valuation rules.
    assert row["after"]["customs_aed"] == 121200 and row["fob_aed"] == 101000
    assert row["gross_aed"] == D(30000) - D(121200) * D("0.167")
    assert row["combined_delta_aed"] == row["gross_aed"] - 300
    assert row["exporter_delta_aed"] == 1000


def test_ddp_inverts_only_supplied_tax_and_customs_model():
    # Fictional rates exercise the ledger inversion, not a published tax claim.
    data = dict(incoterm="DDP", price_aed=15000, customs_aed=10000, tax_basis="value_duty",
                tax_extra_before_aed=100, tax_extra_after_aed=200, import_tax_pct=10, recoverable_pct=40,
                before={"freight": 100}, after={"freight": 120}, valuation_reference="Explicit trial",
                value_link="net_export", adjustments_aed=15)
    plan = Ledger(Terms(**data), Rates("UAE-MY", D(10), D(5)), Costs(D(100)))
    row = plan.compare(D(620))
    assert row["after"]["customs_aed"] == 11000
    assert row["before"]["tax_aed"] == 1110 and row["after"]["tax_aed"] == 1175
    assert row["after"]["tax_base_aed"] == 11750
    assert row["fob_change_aed"] == 985 and row["gross_aed"] == 450
    assert row["exporter_delta_aed"] == 911 and row["importer_delta_aed"] == -620
    assert row["combined_delta_aed"] == 291
    # The same revised value supplied independently must produce the same
    # origin bases, even though the recovered portion affects the net margin.
    fixed = Ledger(Terms(**{**data, "value_link": "independent", "adjustments_aed": 1000}),
                   Rates("UAE-MY", D(10), D(5)), Costs(D(100)))
    assert fixed.compare(D(620)) == row


def test_no_implicit_foreign_exchange_even_when_source_and_target_amounts_are_equal():
    assert {"AUD", "INR", "IDR", "MYR", "KRW", "NZD", "VND", "MUR", "JOD", "KHR", "AZN", "GEL",
            "ILS", "KZT", "CLP", "CRC", "CDF", "RSD", "TRY", "UAH"} <= QUOTE_CURRENCIES
    with pytest.raises(ValueError, match="explicit AED rate"):
        Terms(currency="CRC", replacement_total=400)
    assert Terms(currency="RSD", replacement_total=500, fx_to_aed="0.033").fx_to_aed == D("0.033")
