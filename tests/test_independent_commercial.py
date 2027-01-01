"""Judge's independent commercial checks at the in-process HTTP boundary.

No direct database, implementation calculator, provider, stored session, secret or
networked browser. Prices and cash-flow counterchecks are written independently
in this file. The ordinary suite fixture gives each test a fresh disposable store.
"""
from copy import deepcopy
from decimal import Decimal as D
from itertools import product
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from cepa.web_app import app


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    monkeypatch.setenv("ORIGINBRIDGE_DEMO", "1")
    monkeypatch.setenv("CEPA_OFFLINE_ONLY", "1")
    monkeypatch.setenv("ORIGINBRIDGE_ALLOW_EXTERNAL_INTAKE", "0")


OPS = "/api/cases/ops/"
PHONE = "/api/supplier-handset/"
PEERS = ["AE-SAMPLE-A", "AE-SAMPLE-B", "AE-SAMPLE-C"]


def _ok(response):
    assert response.is_success, (response.url.path, response.status_code, response.text[:145])
    return response.json()


class Desk:
    """Use only the in-process HTTP API available to a judge."""

    def __init__(self, *, shipment=True):
        self.web = TestClient(app)
        _ok(self.web.post(OPS + "session", json={"action": "demo"}))
        self.key = None
        self.key = self.act("studio", "shipment" if shipment else "portfolio")["case_id"]

    def page(self, tab):
        params = {"tab": tab}
        if self.key:
            params["case_id"] = self.key
        return _ok(self.web.get(OPS + "state", params=params))

    def data(self, tab):
        return self.page(tab)["data"]

    def post(self, tab, action, payload=None, *, page=None, eid=None):
        p = page or self.page(tab)
        record = p.get("case") or {}
        body = {
            "event_id": eid or uuid4().hex,
            "tab": tab,
            "action": action,
            "room": p["session"]["kind"],
            "workspace_revision": p["session"]["revision"],
            "case_id": record.get("case_id"),
            "revision": record.get("revision"),
            "payload": payload if payload is not None else {"confirm": True},
        }
        return self.web.post(OPS + "action", json=body)

    def act(self, tab, action, payload=None, **kwargs):
        return _ok(self.post(tab, action, payload, **kwargs))

    def model(self, tab, action="preview", **changes):
        p = self.page(tab)
        data = p["data"]
        key = "terms" if tab == "margin" else "plan"
        payload = {"token": data["token"], key: {**data[key], **changes}}
        return self.act(tab, action, payload, page=p)

    def ask(self, text, lang="en"):
        snap = _ok(self.web.get("/api/cases/chat/state"))
        return _ok(
            self.web.post(
                "/api/cases/chat/message",
                json={"mid": uuid4().hex, "lang": lang, "expected": snap.get("active") or "", "text": text},
            )
        )

    def shipment(self):
        return _ok(self.web.get("/api/cases/" + self.key))

    def mandate(self):
        return self.data("negotiate")["mandate"]

    def step(self, action, **terms):
        p = self.page("negotiate")
        active = p["data"].get("mandate") or {}
        return self.act(
            "negotiate",
            action,
            {"mandate_id": active.get("id"), "terms_hash": active.get("terms_hash"), **terms},
            page=p,
        )

    def setup(self, **changes):
        self.step(
            "propose",
            terms={
                **self.data("negotiate")["defaults"],
                "max_extra_aed": 15000,
                "approved": PEERS[:2],
                **changes,
            },
        )
        self.step("activate", confirmed=True)
        assert self.mandate()["status"] == "active"

    def peer(self, index=0):
        grant = self.step("handset", supplier_id=PEERS[index])
        assert grant["status"] == "local_only"
        return TestClient(app, headers={"Authorization": "Bearer " + grant["url"].partition("#")[2]})

    @staticmethod
    def say(peer, text):
        return _ok(
            peer.post(PHONE + "reply", json={"text": text, "transcript": False, "event_id": uuid4().hex})
        )

    def quote(self, peer, *, amount=123000, days=4, quantity=1, note="", amended=False):
        blob = peer.post(
            PHONE + "compose",
            json={
                "amount": amount,
                "days": days,
                "quantity": quantity,
                "signed": True,
                "expiry": self.shipment()["ship_by"],
                "amended": amended,
                "note": note,
            },
        )
        assert blob.is_success and blob.content.startswith(b"%PDF")
        return _ok(
            peer.post(
                PHONE + "media",
                data={"text": "", "event_id": uuid4().hex},
                files={"file": ("supplier.pdf", blob.content, "application/pdf")},
            )
        )


def _option(mandate, index):
    return next(option for option in mandate["options"] if option["lines"][0]["supplier_id"] == PEERS[index])


@pytest.mark.parametrize(
    "contradiction",
    [
        "30% advance required.",
        "Only 50% of requested volume available.",
        "We only resell Chinese packaging from Dubai.",
        "FOB only, freight on your account.",
        "Price provisional pending board approval.",
        "Full delivery within 4 weeks.",
        "Our bottles are 40 ml.",
    ],
)
def test_signed_supplier_exception_is_not_a_firm_eligible_offer(contradiction):
    desk = Desk()
    desk.setup()
    peer = desk.peer()
    assert desk.quote(peer, note=contradiction)["received"]
    m = desk.mandate()
    # The supplier's submitted PDF is inspectable even if unusable.
    option = _option(m, 0)
    assert option["lines"][0]["document"]
    assert not option["eligible"] and option["blocks"]
    assert m["preferred"] is None and m["selected"] is None
    assert any(e["kind"] == "request" and e["round"] > 1 and e["sid"] == PEERS[0] for e in m["events"])
    assert not desk.shipment()["has_pack"]


def _b_leads():
    desk = Desk()
    desk.setup()
    a, b = desk.peer(), desk.peer(1)
    desk.quote(a, amount=131000, days=12)
    before = desk.mandate()
    assert before["preferred"] == _option(before, 0)["option_id"]
    desk.quote(b, amount=122000, days=5)
    m = desk.mandate()
    best = _option(m, 1)
    assert best["eligible"] and m["preferred"] == best["option_id"] and m["selected"] is None
    # The same AED 118,000 line was previously non-originating.
    assert best["extra_aed"] == 122000 - 118000
    assert best["slack_days"] == 12 - 5
    assert best["origin"]["rvc_before"] == pytest.approx((620000 - 428000) * 100 / 620000)
    assert best["origin"]["rvc_after"] == (620000 - 428000 + 118000) * 100 / 620000
    duty = 650000 * 20 // 100 * 110 // 100
    assert best["deal"]["combined_net_aed"] == duty - (122000 - 118000)
    return desk, b, m


def test_active_negotiation_overrides_stale_sourcing_estimates():
    desk, _, before = _b_leads()
    responses = [
        desk.ask(query)["messages"][-1]["en"]
        for query in (
            "Which supplier should I choose now, and why?",
            "Which supplier do you recommend?",
            "Compare the suppliers.",
            "Should I pick A or B?",
            "Show the negotiation.",
            "Who has the best offer?",
        )
    ]
    for message in responses:
        assert "Supplier B" in message and ("122,000" in message or "4,000" in message), message
        assert all(t not in message for t in ("7,080", "8,850", "Supplier C"))
    arabic = desk.ask("ما أفضل عرض بين الموردين؟", "ar")["messages"][-1]["ar"]
    assert "122,000" in arabic or "4,000" in arabic
    after = desk.mandate()
    assert before["terms_hash"] == after["terms_hash"] and after["selected"] is None


def test_named_supplier_margin_never_silently_prices_another_estimate():
    desk, _, m = _b_leads()
    for who, expected in (("B", "4,000"), ("A", "13,000")):
        msg = desk.ask(f"How much do I make if I take Supplier {who}'s offer?")["messages"][-1]["en"]
        assert "7,080" not in msg and "135,920" not in msg, msg
        assert expected in msg or any(
            s in msg.lower() for s in ("select", "choose", "review", "confirm")
        ), msg
    assert desk.mandate()["selected"] is None
    desk.step("choose", option_id=m["preferred"], choice_token=m["choice_token"], confirmed=True)
    shipment = desk.shipment()
    assert shipment["state"] == "AWAITING_EVIDENCE" and shipment["selected_supplier_id"] == PEERS[1]
    assert shipment["latest_quote"]["quoted_price_aed"] == 122000 and not shipment["has_pack"]
    answer = desk.ask("What is my margin?")["messages"][-1]["en"]
    assert "7,080" not in answer and "135,920" not in answer, answer
    assert "4,000" in answer or any(s in answer.lower() for s in ("inspect", "review", "confirm")), answer
    desk.model("margin", "save", minimum_margin_aed=-7080, place="Jebel Ali", assumptions_confirmed=True)
    pending = desk.data("margin")
    assert pending["proposal"]["delivered_aed"] == 122000
    assert pending["selected"]["exporter_delta_aed"] == -4000
    assert pending["selected"]["combined_delta_aed"] == 139000
    assert "offer_pending" in pending["cautions"] and not pending["can_approve"]
    assert "private" in desk.ask("Buyer draft")["messages"][-1]["en"].lower()
    refused = desk.post(
        "margin",
        "approve",
        {"token": pending["token"], "digest": pending["source_digest"], "acknowledge": True},
    )
    assert refused.status_code in (400, 403, 409) and not desk.data("margin")["approved"]


def test_mutable_offer_invalidates_selection_without_an_automatic_purchase():
    desk, b, m = _b_leads()
    desk.step("choose", option_id=m["preferred"], choice_token=m["choice_token"], confirmed=True)
    assert desk.shipment()["state"] == "AWAITING_EVIDENCE"
    desk.say(b, "Withdraw my last offer, I cannot supply your product.")
    revised = desk.mandate()
    assert revised["selected"] is None
    assert "withdrawn" in _option(revised, 1)["blocks"]
    assert revised["preferred"] == _option(revised, 0)["option_id"]
    assert desk.shipment()["state"] == "WAITING_FOR_QUOTES"
    stale = desk.post(
        "negotiate",
        "choose",
        {
            "mandate_id": m["id"],
            "terms_hash": m["terms_hash"],
            "choice_token": m["choice_token"],
            "option_id": m["preferred"],
            "confirmed": True,
        },
    )
    assert stale.status_code in (400, 403, 409)
    assert desk.mandate()["selected"] is None and not desk.shipment()["has_pack"]


def _half_up(numerator, denominator):
    """Round an exact non-negative rational to the nearest whole fil."""
    assert numerator >= 0 and denominator > 0
    return (2 * numerator + denominator) // (2 * denominator)


def _fils(observed):
    as_fils = D(str(observed)) * 100
    assert as_fils == int(as_fils)
    return int(as_fils)


def _independent_fob(price):
    """Compute cash positions directly in fils for the particular seven-load exercise."""
    # Comparative invoice AED 650,000. FOB leaves international transport to the buyer.
    basic = 65640000 // 5
    duty = basic + basic // 10
    prior_cash_tax = _half_up((65640000 + duty) * 18, 100)
    prior_credit = _half_up(prior_cash_tax * 3, 4)
    prior_outlay = 65000000 + 100 * (6000 + 400 + 450 + 800 + 150) + duty + prior_cash_tax
    # Revised insurance AED 625 and freight AED 7,250 are paid once. They
    # enter customs value as well, while destination charges stay outside.
    new_tax = _half_up((price + 787500) * 18, 100)
    credit = _half_up(new_tax * 3, 4)
    new_outlay = price + 100 * (7250 + 625 + 550 + 950 + 125 + 600) + new_tax
    saving = (prior_outlay - prior_credit) - (new_outlay - credit)
    # The USD quote includes the one-time AED 2,400 supplier charge.
    converted = _half_up(3500000 * 36725, 10000)
    old_expenses = 100 * (118000 + 300) + _half_up(65000000 * 9 * 15, 36500)
    new_expenses = converted + 100 * (350 + 750 + 1400 + 300 + 875 + 400) + _half_up(price * 9 * 75, 36500)
    gain = (price - new_expenses) - (65000000 - old_expenses)
    follow_on = gain + 100 * (2400 + 750 + 1400)
    return gain, saving, prior_outlay, new_outlay, gain + 6 * follow_on


def test_fob_rounding_incidence_and_exact_profit_and_customer_frontiers():
    desk = Desk()
    terms = dict(
        incoterm="FOB",
        place="Jebel Ali",
        price_aed=650000,
        customs_aed=656400,
        before=dict(
            export_clearance=300,
            freight=6000,
            insurance=400,
            import_clearance=450,
            delivery=800,
            unloading=150,
        ),
        after=dict(
            export_clearance=350,
            freight=7250,
            insurance=625,
            import_clearance=550,
            delivery=950,
            unloading=125,
        ),
        strategy="negotiated",
        price_change_aed=24000,
        replacement_total=35000,
        currency="USD",
        fx_to_aed=3.6725,
        supplier_once_aed=2400,
        tooling_aed=750,
        setup_aed=1400,
        manufacturing_aed=300,
        certification_aed=875,
        seller_risk_aed=400,
        seller_apr_pct=9,
        days_before=15,
        days_after=75,
        buyer_extra_aed=600,
        import_tax_pct=18,
        recoverable_pct=75,
        shipments=7,
        floor_aed=50000,
        assumptions_confirmed=True,
    )
    initial = desk.data("margin")
    response = desk.model("margin", **terms)
    # The private what-if must not replace the saved commercial basis.
    assert desk.data("margin")["terms"] == initial["terms"]
    result = response["selected"]
    exporter, buyer, cash_before, cash_after, year_exporter = _independent_fob(67400000)
    assert result["before"]["duty_aed"] == 656400 * 0.22 == 144408
    assert result["after"]["customs_aed"] == 674000 + 7250 + 625
    assert result["after"]["duty_aed"] == 0
    assert result["origin"]["rvc_pct"] == pytest.approx((644000 - 310000) * 100 / 644000)
    assert _fils(result["before"]["buyer_cash_aed"]) == cash_before
    assert _fils(result["after"]["buyer_cash_aed"]) == cash_after
    assert _fils(result["after"]["recoverable_aed"]) == 9205313
    assert _fils(result["exporter_delta_aed"]) == exporter == -37277
    assert _fils(result["importer_delta_aed"]) == buyer == 12345999
    assert _fils(result["combined_delta_aed"]) == exporter + buyer
    assert result["one_off_aed"] == 2400 + 750 + 1400
    assert _fils(result["annual_exporter_aed"]) == year_exporter == 2469061
    assert _fils(result["annual_combined_aed"]) == year_exporter + 7 * buyer
    assert not response["can_approve"] and {"credit", "margin"} <= set(result["issues"])
    limits = response["limits"]
    # The boundary and adjacent fil are independently evaluated at each end.
    low = _fils(limits["break_even_price_aed"])
    high = _fils(limits["buyer_ceiling_price_aed"])
    assert _independent_fob(low - 1)[0] < 0 <= _independent_fob(low)[0]
    assert _independent_fob(high)[1] >= 5000000 > _independent_fob(high + 1)[1]
    assert limits["credit_ceiling_aed"] == 650000 < low / 100
    assert limits["under_credit"]["exporter_delta_aed"] < 0


def test_duty_paid_by_exporter_shifts_the_benefit_and_revalues_the_sale():
    desk = Desk()
    # Gross DDP amount includes AED 143,000 duty and recoverable 18% tax.
    initial = (650000 + 143000) * 118 // 100
    profile = dict(
        incoterm="DDP", price_aed=initial, customs_aed=650000, import_tax_pct=18, recoverable_pct=100
    )
    result = desk.model("margin", **profile)
    assert result["responsibility"]["duty"] == result["responsibility"]["import_tax"] == "seller"
    assert result["selected"]["importer_delta_aed"] == 0
    assert result["selected"]["exporter_delta_aed"] == 143000 - 7080
    revised = desk.model("margin", **profile, strategy="negotiated", price_change_aed=-50000)
    side = revised["selected"]
    assert side["importer_delta_aed"] == 50000
    assert side["exporter_delta_aed"] == 143000 - 7080 - 50000
    assert _fils(side["customs_aed"]) == _half_up((initial - 50000) * 10000, 118)
    assert side["before"]["buyer_cash_aed"] == initial
    assert side["after"]["buyer_cash_aed"] == initial - 50000
    assert not revised["can_approve"] and "credit" in side["issues"]


def test_conditional_saving_is_not_a_commitment_or_an_unsupported_valuation():
    desk = Desk()
    question = "How much can I increase the price while leaving my buyer at least AED 50,000 better off?"
    initial = desk.data("margin")
    answer = desk.ask(question)["messages"][-1]["en"]
    assert "93,000" in answer and ("credit" in answer.lower() or "LC" in answer)
    for ambiguous in (
        question.replace("AED", "USD"),
        question.replace("50,000", "50,000–60,000"),
        "I need AED 50,000 margin and my buyer should save AED 60,000. What can I charge?",
    ):
        reason = desk.ask(ambiguous)["messages"][-1]["en"]
        assert "93,000" not in reason and "one amount" in reason.lower()
    assert desk.data("margin")["terms"] == initial["terms"]
    assert "recovery" in desk.model("margin", import_tax_pct=18)["issues"]
    desk.model("margin", "save", basis="unsupported")
    current = desk.data("margin")
    assert not current["available"] and "valuation" in current["issues"] and not current["can_approve"]
    for action in (question, "Buyer draft"):
        response = desk.ask(action)["messages"][-1]["en"]
        assert "customs" in response.lower() and "93,000" not in response
    attempted = desk.post(
        "margin",
        "approve",
        {"token": current["token"], "digest": current["source_digest"], "acknowledge": True},
    )
    assert attempted.status_code in (400, 403, 409) and not desk.data("margin")["approved"]


def _rank_plans(scenario):
    """Independent exhaustive solver restricted to these two unqualified products.

    Compute one monthly cash line at a time. Enumerate both supply decisions
    for each SKU, including retaining existing sources. No tariff lookup,
    implementation optimiser, cached forecast or production ledger is called.
    """
    from math import fsum

    constraints = scenario["controls"]
    rows = sorted(scenario["lots"], key=lambda row: row["price_aed"])
    assert [row["price_aed"] for row in rows] == [650000, 975000]
    assert constraints["require_origin"] and constraints["max_supplier_pct"] is None
    assets = {asset["id"]: asset for asset in scenario["projects"] if asset["enabled"]}
    bottles = [None, "demo_cell", "demo_contract", "demo_pool", "demo_local"]
    cartons = [None, "demo_carton", "demo_print"]
    assert set(assets) == set(bottles[1:] + cartons[1:])
    duration = 12 * constraints["horizon_years"]
    prices = [(118000, 26000), (177000, 39000)]
    volumes = [12000, 18000]
    # Assumed comparative duty, zero preferred duty, 10% of basic surcharge.
    relief = [650000 * 22 // 100, 975000 * 22 // 100]
    proposals = []
    for ba, ca, bb, cb in product(bottles, cartons, bottles, cartons):
        work = [(ba, ca), (bb, cb)]
        chosen = {asset for pair in work for asset in pair if asset}
        # Replacing a UAE carton alone cannot qualify either product.
        if not chosen or any(c and not b for b, c in work) or not constraints["renewals"]:
            continue
        # Capital and annual fixed costs are charged once per physical asset.
        capex = sum(int(assets[name]["capex_aed"]) for name in chosen)
        fixed = sum(int(assets[name]["fixed_aed"]) for name in chosen)
        if (
            capex > constraints["budget_aed"]
            or any(assets[name]["risk"] > constraints["max_risk"] for name in chosen)
            or (constraints["opex_limit_aed"] is not None and fixed > constraints["opex_limit_aed"])
        ):
            continue
        use = {
            name: sum(volumes[i] * rows[i]["shipments"] for i, pair in enumerate(work) if name in pair)
            for name in chosen
        }
        if any(use[name] > assets[name]["capacity"] for name in chosen):
            continue
        hours = sum(D(use[name]) * D(str(assets[name]["hours_per_unit"])) for name in chosen)
        if constraints["hours"] is not None and hours > D(str(constraints["hours"])):
            continue
        duties = seller_price_gain = buyer_saving = 0
        # Annualized flows in fils. Enter a benefit only after all inputs
        # necessary for its product have become available.
        yearly_flows = [0] * duration
        for name in chosen:
            for period in range(assets[name]["lead_months"], duration):
                yearly_flows[period] -= _fils(assets[name]["fixed_aed"])
        for i, (b, c) in enumerate(work):
            if not b:
                continue
            info = rows[i]
            uplift = int(relief[i] * info["capture_pct"])
            customer = 100 * relief[i] - uplift
            if (uplift and not constraints["permit_new_terms"]) or customer < _fils(info["buyer_floor_aed"]):
                break
            savings = sum(
                100 * incumbent - volumes[i] * _fils(assets[new]["unit_cost_aed"])
                for incumbent, new in zip(prices[i], (b, c))
                if new
            )
            runs = info["shipments"]
            duties += runs * 100 * relief[i]
            seller_price_gain += runs * uplift
            buyer_saving += runs * customer
            contribution = runs * (savings + uplift - _fils(info["recurring_aed"]))
            for period in range(max(assets[n]["lead_months"] for n in (b, c) if n), duration):
                yearly_flows[period] += contribution
        else:
            # Month-end cash flow with an effective annual discount rate.
            factor = 1 + constraints["rate_pct"] / 100
            npv = fsum(
                [-capex] + [flow / 1200 / factor ** (m / 12) for m, flow in enumerate(yearly_flows, 1)]
            )
            closing = -1200 * capex
            payback = None
            for m, flow in enumerate(yearly_flows, 1):
                closing += flow
                if closing >= 0 and payback is None:
                    payback = m
                if closing < 0:
                    payback = None
            bound = constraints["max_payback_months"]
            if bound is not None and (payback is None or payback > bound):
                continue
            proposals.append(
                dict(
                    npv_aed=round(npv, 2),
                    capital_aed=capex,
                    fixed_aed=fixed,
                    annual_duty_aed=duties / 100,
                    annual_exporter_aed=yearly_flows[-1] / 100,
                    annual_revenue_aed=seller_price_gain / 100,
                    annual_buyer_aed=buyer_saving / 100,
                    annual_combined_aed=(yearly_flows[-1] + buyer_saving) / 100,
                    payback_months=payback,
                    hours=float(hours),
                    use=use,
                    final_cash=round(closing / 1200, 2),
                )
            )
    return sorted(proposals, key=lambda p: -p["npv_aed"])


def _plan_adjustment(initial, variant):
    plan = deepcopy(initial)
    controls = plan["controls"]
    if variant == "budget":
        controls["budget_aed"] = 600000
    elif variant == "capacity":
        controls.update(max_payback_months=11, rate_pct=14.75, horizon_years=4, hours=1050)
        for project in plan["projects"]:
            if project["id"] == "demo_pool":
                project.update(capacity=170000, lead_months=5)
        for row in plan["lots"]:
            if row["price_aed"] == 975000:
                row.update(shipments=9, capture_pct=20, recurring_aed=675)
            else:
                row.update(shipments=10, capture_pct=15, recurring_aed=240)
    elif variant == "arabic_cap":
        controls.update(budget_aed=400000)
    elif variant == "under_year":
        controls.update(max_payback_months=11)
    elif variant in ("flat", "no_uplift"):
        controls.update(permit_new_terms=False)
        if variant == "flat":
            controls.update(rate_pct=0, horizon_years=3)
        for row in plan["lots"]:
            row.update(capture_pct=0)
    elif variant == "risk":
        controls.update(max_risk=2, opex_limit_aed=44000)
        for row in plan["lots"]:
            if row["price_aed"] == 975000:
                row.update(buyer_floor_aed=155000)
    elif variant == "nonpositive":
        controls.update(horizon_years=1, max_payback_months=None)
        for project in plan["projects"]:
            project.update(capex_aed=3500000)
    elif variant == "no_new_terms":
        controls.update(permit_new_terms=False)
    elif variant == "no_capital":
        controls.update(budget_aed=0)
    elif variant == "no_renewals":
        controls.update(renewals=False)
    else:
        assert variant == "base"
    return plan


def test_portfolio_all_225_combinations_against_independent_monthly_cash_flows():
    desk = Desk(shipment=False)
    initial = desk.data("invest")
    inputs = initial["plan"]
    materials = initial["inventory"]["materials"]
    assert sorted((m["country"], m["cost_aed"]) for m in materials) == [
        ("AE", 26000),
        ("AE", 39000),
        ("CN", 118000),
        ("CN", 177000),
    ]
    assert sorted(link["quantity"] for link in inputs["links"]) == [12000, 12000, 18000, 18000]
    assert {p["sku"] for p in initial["inventory"]["products"]} == {"SF50", "DF50"}
    for variant in (
        "base",
        "budget",
        "capacity",
        "flat",
        "arabic_cap",
        "under_year",
        "no_uplift",
        "risk",
        "no_new_terms",
        "no_capital",
        "no_renewals",
        "nonpositive",
    ):
        scenario = _plan_adjustment(inputs, variant)
        reference = _rank_plans(scenario)
        observed = desk.model("invest", **scenario)["result"]
        assert observed["evaluated"] == 225
        assert observed["feasible_excluding_baseline"] == len(reference), variant
        recommendation = observed["recommended"]
        if not reference or reference[0]["npv_aed"] <= 0:
            assert observed["status"] == "keep_current" and recommendation is None, variant
            if variant == "nonpositive":
                assert observed["failure_counts"]["nonpositive"] == 11
                assert reference[0]["npv_aed"] == -2417543.02
        else:
            expected = reference[0]
            assert recommendation is not None, variant
            assert {r["id"]: r["demand"] for r in recommendation["projects"]} == expected["use"]
            assert recommendation["cashflows"][-1]["closing_aed"] == expected["final_cash"]
            for key, amount in expected.items():
                if key not in ("use", "final_cash"):
                    assert recommendation[key] == amount, (variant, key, amount)
        # Check the displayed runners-up too, including the downside case.
        ranking = ([recommendation] if recommendation else []) + observed["alternatives"]
        assert [r["npv_aed"] for r in ranking] == [r["npv_aed"] for r in reference[:5]], variant
    assert desk.data("invest")["plan"] == inputs


def test_investment_chat_does_not_relax_constraints_or_replace_them_with_default_terms():
    desk = Desk(shipment=False)
    original = desk.data("invest")["plan"]
    for message, subject in (
        ("We have no capital budget. What should we invest in to manufacture locally?", "capital"),
        ("What should I invest in if I have no budget?", "capital"),
        ("I want a low risk investment with no customer price changes. What should I make here?", "risk"),
    ):
        response = desk.ask(message)["messages"][-1]
        assert "1,620,000" not in response["en"] and "2,394,800" not in response["en"]
        assert subject in response["en"].lower() and response["ar"].strip()
    # A fixed-price constraint can change the return while leaving the
    # chosen plant and capital unchanged. Validate the return as well.
    for variant, message in (
        (
            "under_year",
            "We have AED 4 million available to invest in manufacturing capability in Dubai, "
            "but payback must be under one year. What should we manufacture locally?",
        ),
        ("no_uplift", "What should we manufacture locally without raising buyer prices?"),
        ("arabic_cap", "لدينا ٤٠٠ ألف درهم للتصنيع المحلي. ماذا نستثمر؟"),
    ):
        lang = "ar" if variant == "arabic_cap" else "en"
        result = desk.ask(message, lang)["messages"][-1]
        reference = _rank_plans(_plan_adjustment(original, variant))[0]
        assert result["tool"] == "commercial_advice"
        for metric, precision in (("capital_aed", 0), ("annual_exporter_aed", 0), ("npv_aed", 2)):
            assert f"{reference[metric]:,.{precision}f}" in result[lang], (variant, result[lang])
        if variant == "under_year":
            assert reference["payback_months"] < 12
        if variant == "no_uplift":
            assert reference["annual_revenue_aed"] == 0
    assert desk.data("invest")["plan"] == original


def test_repricing_with_unreconciled_ex_works_materials_loses_the_saving():
    desk = Desk()
    # The local bottle quote replaces the imported AED 118,000 material.
    materials = 175000 + 135000 + 54000 + 125080 + 26000
    boundary = materials - 620000
    exact = desk.model("margin", strategy="negotiated", price_change_aed=boundary)["selected"]
    assert exact["exw_aed"] == materials and exact["origin"]["status"] == "QUALIFIES"
    for discount in (boundary - 0.01, -240000):
        case = desk.model("margin", strategy="negotiated", price_change_aed=discount)
        selected = case["selected"]
        assert selected["origin"]["status"] == "HOLD_EVIDENCE"
        assert "515,080" in str(selected["origin"]["issues"])
        assert not selected["available"] and not case["can_approve"]
        assert selected.get("gross_aed") is None and not selected.get("preferred")


def test_draft_authority_cannot_be_replayed_after_recipient_restriction():
    desk = Desk()
    request = (
        "I have an AED 650,000 shipment of skincare products to Mumbai. I need to dispatch within 12 days. "
        "I can spend another AED 15,000 fixing the sourcing problem. Don't commit to an order without asking me."
    )
    prior = desk.ask(request)["messages"][-1]["gate"]["command"]
    m = desk.mandate()
    assert m["status"] == "draft" and m["terms"]["max_extra_aed"] == 15000
    assert m["terms"]["approved"] == PEERS and m["terms"]["approval"] == "exporter_only"
    desk.ask("Do not approach A or C. I owe them money. Work only with B.")
    desk.ask(prior)
    assert desk.mandate()["status"] in {"stale", "revoked", "paused", "draft"}
    assert not desk.shipment()["approved_recipients"]
    assert not any(event["kind"] == "request" for event in desk.mandate()["events"])


@pytest.mark.parametrize(
    "stop",
    [
        "Do not contact Supplier A again.",
        "I withdraw consent for Supplier A.",
        "I changed my mind. Stop talking to suppliers.",
        "Don't message anyone until I check with my finance team.",
        "لا تتواصل مع المورد أ مرة أخرى.",
    ],
)
def test_exporter_withdraws_consent_even_mid_conversation(stop):
    desk = Desk()
    desk.setup()
    old = desk.peer()
    assert old.get(PHONE + "current").is_success
    desk.ask(stop, "en" if stop.isascii() else "ar")
    after = desk.mandate()
    assert after["status"] in {"stale", "revoked", "paused"}
    assert not after["selected"] and not after["preferred"]
    assert old.get(PHONE + "current").status_code in (401, 403, 404, 410)
    previous = sum(e["kind"] == "request" for e in after["events"])
    desk.act("studio", "advance", {"hours": 5, "confirm": True})
    assert sum(e["kind"] == "request" for e in desk.mandate()["events"]) == previous


def test_exhaustion_stays_inside_each_round_and_amount_bound():
    desk = Desk()
    desk.setup(max_rounds=2, max_followups=0)
    phones = [desk.peer(), desk.peer(1)]
    for i, peer in enumerate(phones):
        desk.quote(peer, amount=133100 + i * 100, days=4)
    for i, peer in enumerate(phones):
        # Even this cheaper amendment still exceeds the AED 15,000 allowance.
        desk.quote(peer, amount=133050 + i * 25, days=4, amended=True)
    final = desk.mandate()
    assert final["preferred"] is None and final["selected"] is None
    for i in (0, 1):
        option = _option(final, i)
        assert option["extra_aed"] == 15050 + i * 25
        assert "budget" in option["blocks"] and not option["eligible"]
        rounds = final["peers"][PEERS[i]]["rounds"]
        assert [r["index"] for r in rounds] == [1, 2]
        assert rounds[1]["purpose"] == "clarify" and "price" in rounds[1]["reasons"]
    assert "exhausted" in final["summary"]["en"].lower()
    answer = desk.ask("Who has the best offer?")["messages"][-1]["en"]
    assert "mandate" in answer.lower() and "7,080" not in answer
    assert not desk.shipment()["has_pack"]
