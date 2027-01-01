"""An attested original bill enters capital planning exactly once."""
from copy import deepcopy

from cepa.commerce_ledger import public
from test_commerce_current import act, ask, sign, start, state
from test_investment_partners import portfolio


def invest(x):
    return state(x.web, "invest", x.key)["data"]


def prices(x):
    act(x.web, "products", "create", {"sku": "FICT-MY", "confirmed": True}, key=x.key)
    plan = deepcopy(invest(x)["plan"])
    _, blank = portfolio("MY")
    plan.update(controls=public(blank.controls.model_dump()), projects=[public(blank.projects[0].model_dump())])
    plan["projects"][0]["unit_cost_aed"] = 41000
    plan["lots"][0].update(shipments=12, capture_pct=25, value_link="independent",
                           valuation_reference="Equivalent valuation on unchanged bill")
    plan["links"][0].update(key="TEST", quantity=1)
    return plan


def save(x, plan):
    act(x.web, "invest", "save", {"plan": plan, "token": invest(x)["token"]}, key=x.key)
    return invest(x)


def test_existing_preference_cannot_be_earned_again_after_signing(monkeypatch):
    x = start(monkeypatch)
    signed = sign(x)
    plan = prices(x)
    report = save(x, plan)
    best = report["result"]["recommended"]
    assert best["products"][0]["baseline_status"] == "QUALIFIES"
    assert not best["products"][0]["unlocked"]
    assert best["annual_duty_aed"] == best["annual_revenue_aed"] == best["annual_buyer_aed"] == 0
    # 12 unchanged shipments, 1,000 AED less cost each, fixed 240 and capital 1,200.
    assert best["annual_exporter_aed"] == 11760 and best["npv_aed"] == 10560
    for prompt in ("What should I manufacture?", "شو نصنّع؟"):
        response = ask(x, prompt)
        assert "10,560" in response["en"] and "10,560" in response["ar"]
        assert "14,000" not in response["en"]
    for prompt in ("What should I invest in for Türkiye?", "شو نصنّع لتركيا؟"):
        query = ask(x, prompt)
        assert query["investment_review"] is True
        assert "UAE-TR" in query["en"] and "UAE-TR" in query["ar"]
        assert "10,560" not in query["en"] + query["ar"]
    assert invest(x)["result"]["recommended"]["markets"] == ["UAE-MY"]
    assert x.read()["revision"] == signed["revision"]


def test_held_reroute_can_be_saved_and_reopened_in_both_languages(monkeypatch):
    x = start(monkeypatch)
    signed = sign(x)
    plan = prices(x)
    plan["lots"][0].update(destination="UAE-TR", hs="848180400000", import_country="TR",
                           price_aed=105000, customs_aed=112500, valuation_reference="New market scenario")
    preview = save(x, plan)
    assert preview["result"]["pricing_holds"] == ["market_match"]
    for prompt in ("Make or source?", "التصنيع أو الشراء؟"):
        response = ask(x, prompt)
        assert response["investment_review"] is True
        assert "Make or source" in response["en"] and "التصنيع أو الشراء" in response["ar"]
        for lang in ("en", "ar"):
            assert "848180400000" in response[lang] and "tyres" in response[lang]
            assert "10,560" not in response[lang]
    assert invest(x)["result"]["pricing_holds"] == ["market_match"]
    assert not invest(x)["inventory"]["products"][0]["market_check"]["ready"]
    assert x.read()["revision"] == signed["revision"]
