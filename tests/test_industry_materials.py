"""A settled bill supports one consented component only with an exact, single input."""
from copy import deepcopy
import json

import pytest

from cepa import business_clock, intelligence, outcomes
from cepa.case_store import transaction
from test_actuals import result
from test_commerce_current import Clock, shipment, sign
from test_negotiation import CASES, Exporter, _read
from test_outcome_current import post
from test_product_operations import act, state
from test_study import TAB, consent


def product(monkeypatch, *, multiple=False):
    monkeypatch.setenv("ORIGINBRIDGE_DEMO", "1")
    monkeypatch.setattr(business_clock, "datetime", Clock)
    x = Exporter(create=False)
    s = shipment("KR", multiple=multiple)
    s["annual_shipments"] = 8
    name = "50 mL airless PET bottle with pump"
    s["bom_lines"][0].update(description=name, category="cosmetic_packaging", hs_code="392330")
    x.key = _read(x.web.post(CASES, json={"shipment": s}))["case_id"]
    _read(x.web.post(CASES + "/chat/focus", json={"case_id": x.key}))
    sign(x)
    spec = {"key": "PET-50ML", "label": name, "unit": "each", "quantity": 6200}
    act(x.web, "products", "create", {"sku": "FICT-PET-ONE", "confirmed": True,
                                      "components": {"INPUT-01": spec}}, key=x.key)
    return x


def settlement(x):
    x.advance(24 * 15)
    items = {
        "export": "Shipment dispatched: yes",
        "import": "Declared customs value: AED 112000\nPreference claimed: yes",
        "assessment": "Assessed customs value: AED 112000\nDuty assessed: AED 300\nPreference granted: yes",
        "payment": "Net duty paid: AED 300\nTransaction ID: FICT-12345",
        "broker": "Identical entry value: AED 112000\nDuty without preference: AED 10000",
        "invoice": "Net invoice amount: AED 100000",
        "production": "Total production cost: AED 60200\nTotal material purchases: AED 42500\nUAE material purchases: AED 950",
        "freight": "Actual freight: AED 1000\nActual insurance: AED 100\nSeller transport share: AED 0",
        "buyer": "Buyer confirmed price: AED 100000\nOther buyer costs: AED 200",
        "settlement": "Price settled: AED 100000\nOther seller costs: AED 100\nSeller duty share: AED 0",
        "baseline": "Alternative selling price: AED 100000\nAlternative seller costs ex duty: AED 60000\n"
                    "Alternative buyer extras ex duty: AED 1300\nAlternative payable duty: AED 10000\n"
                    "Alternative customs value: AED 112000\nAlternative seller duty share: AED 0\n"
                    "Alternative material purchases: AED 42000\nAlternative UAE material purchases: AED 0",
    }
    ids = {kind: post(x, kind, "FICT-UAE-" + kind, text) for kind, text in items.items()}
    report = result(x.web, x.key)
    assert report["book"]["closed"] and report["book"]["purchase_supported"]
    assert not report["book"]["supplier_records"] and not report["book"]["supplier_scope"]
    return ids["production"]


def option(x):
    options = state(x.web, TAB, x.key)["data"]["options"]
    assert len(options) == 1
    return options[0]


@pytest.mark.parametrize("multiple", [False, True])
def test_whole_bill_scope_and_permitted_actuals(monkeypatch, multiple):
    x = product(monkeypatch, multiple=multiple)
    try:
        plan = option(x)
        assert plan["preview"]["annual"] == 49600 and plan["with_outcome"] is None
        assert plan["outcome_scope"] == ("bill_excluded" if multiple else "single_input_bill")
        evidence_id = settlement(x)
        eligible = option(x)
        assert state(x.web, TAB, x.key)["data"]["current"] is None
        draft, preview = consent(x.web, actual=False, referrals=False)
        assert preview["outcome_scope"] == plan["outcome_scope"]
        assert not preview["fields"]["documented"]
        assert preview["fields"]["uae_change"] is preview["fields"]["relief"] is None
        if multiple:
            assert eligible["with_outcome"] is None and not eligible["basis"]
            act(x.web, TAB, "preview", {**draft, "procurement": True}, code=400)
            return
        private = x.read()
        with transaction() as db:
            book = outcomes.latest(db, x.owner, x.key)
            frozen = outcomes.projections(db, x.owner, x.key, 1)[0]
            assert intelligence._matches_bill(private, book, frozen)
            for change in ({"selection": "AE-SAMPLE-A"}, {"line": "INPUT-01"},
                           {"supply": {**frozen["supply"], "bill": "b"*64}},
                           {"materials_review": {**frozen["materials_review"], "version": 3}}):
                assert not intelligence._matches_bill(private, book, {**frozen, **change})
            another = deepcopy(private)
            another["shipment"]["bom_lines"][0]["cost_aed"] += 10
            assert not intelligence._matches_bill(another, book, frozen)
        assert eligible["with_outcome"]["uae_change"] == 950
        assert eligible["with_outcome"]["relief"] == 9700
        assert eligible["with_outcome"]["documented"] and not eligible["with_outcome"]["unrealised"]
        act(x.web, TAB, "consent", {**draft, "procurement": True}, code=403)
        allowed, preview = consent(x.web, actual=True, referrals=False)
        assert preview["receipt"] != draft["receipt"]
        assert preview["fields"]["relief"] == 9700
        for private_value in ("Issuer North", "FICT-UAE-", "Private file", "42500", "60200", "FICT-PET-ONE"):
            assert private_value not in json.dumps(preview)
        act(x.web, TAB, "consent", allowed)
        record = state(x.web, TAB, x.key)["data"]["current"]
        assert record["outcome_scope"] == "single_input_bill"
        assert record["fields"] == preview["fields"] and not record["held"]
        x.chat("Withdraw research consent")
        assert state(x.web, TAB, x.key)["data"]["current"] is None
        allowed, _ = consent(x.web, actual=True, referrals=False)
        act(x.web, TAB, "consent", allowed)
        act(x.web, "outcomes", "dispute", {"id": evidence_id, "note": "Confirm revised amount",
                                           "confirm": True}, key=x.key)
        assert state(x.web, TAB, x.key)["data"]["current"] is None
        assert option(x)["with_outcome"] is None
        act(x.web, TAB, "consent", allowed, code=400)
    finally:
        x.web.close()
