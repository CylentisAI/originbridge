"""Exercise the same private, offline routes used by operations and WhatsApp."""
from copy import deepcopy
from uuid import uuid4

from fastapi.testclient import TestClient
import pytest

from cepa.web_app import app

SESSION = "/api/cases/ops/session"
STATE = "/api/cases/ops/state"
COMMAND = "/api/cases/ops/action"
MESSAGE = "/api/cases/chat/message"


@pytest.fixture
def lab(client, monkeypatch):
    monkeypatch.setenv("ORIGINBRIDGE_DEMO", "1")
    assert client.post(SESSION, json={"action": "demo"}).status_code == 200
    return client


def get(client, tab="margin", key=None):
    result = client.get(STATE, params={"tab": tab, **({"case_id": key} if key else {})})
    assert result.status_code == 200
    return result.json()


def envelope(state, action, **payload):
    case = state["case"] or {}
    return {
        "action": action, "event_id": uuid4().hex, "tab": state["tab"], "room": state["session"]["kind"],
        "workspace_revision": state["session"]["revision"], "case_id": case.get("case_id"),
        "revision": case.get("revision"), "payload": payload,
    }


def submit(client, req, status=200):
    response = client.post(COMMAND, json=req)
    assert response.status_code == status, response.text[:200]
    return response.json()


def setup(client, action):
    return submit(client, envelope(get(client, "studio"), action, confirm=True))


def terms_request(state, **changes):
    data = state["data"]
    return envelope(state, "save", token=data["token"], terms={**data["terms"], **changes})


def proposal_request(state, action, **extra):
    data = state["data"]
    return envelope(state, action, token=data["token"], digest=data["source_digest"], **extra)


def ask(client, key, text, *, lang="en", mid=None):
    request = dict(mid=mid or uuid4().hex, lang=lang, text=text, expected=key)
    response = client.post(MESSAGE, json=request)
    assert response.status_code == 200
    return response.json()


def test_cross_session_read_write_duplicate_and_sensitive_reply_boundaries(lab):
    assert get(lab)["data"]["empty"]
    key = setup(lab, "shipment")["case_id"]
    start = get(lab)
    assert start["case"]["case_id"] == key
    submit(lab, proposal_request(start, "download"), 403)
    request = terms_request(start, minimum_margin_aed=-7080, place="Jebel Ali", assumptions_confirmed=True,
                            valuation_reference="PRIVATE-SCENARIO")
    saved = submit(lab, request)
    assert "_save" not in saved
    assert submit(lab, request) == saved
    different = deepcopy(request)
    different["payload"]["terms"]["price_change_aed"] = 1
    submit(lab, different, 403)
    submit(lab, terms_request(start, place="Overwritten"), 409)
    current = get(lab)
    assert current["data"]["terms"]["valuation_reference"] == "PRIVATE-SCENARIO"
    assert current["case"]["revision"] == start["case"]["revision"]
    invalid = proposal_request(current, "approve", acknowledge=True)
    invalid["payload"]["digest"] = "outdated"
    submit(lab, invalid, 400)
    submit(lab, proposal_request(current, "approve", acknowledge=1), 403)
    approved = submit(lab, proposal_request(current, "approve", acknowledge=True))
    assert approved["approval"] == "approved" and approved["sent"] is False
    download = proposal_request(get(lab), "download")
    buyer = submit(lab, download)
    assert buyer["status"] == "approved_unsent"
    assert "PRIVATE-SCENARIO" not in str(buyer)
    assert "7,080" not in str(buyer)
    assert "Jebel Ali" in buyer["buyer"]["ar"]
    assert "BOM-" not in str(buyer)
    # A fresh user can open a separate fictional exercise in parallel, but
    # neither a case ID nor a copied action ID authorises crossing rooms.
    second = TestClient(app)
    assert second.post(SESSION, json={"action": "demo"}).status_code == 200
    assert get(second)["data"]["empty"]
    response = second.get(STATE, params={"tab": "margin", "case_id": key})
    assert response.status_code == 404 and "PRIVATE-SCENARIO" not in response.text
    submit(second, download, 404)
    submit(lab, proposal_request(get(lab), "revoke"))
    assert get(lab)["data"]["approval"] == "revoked"
    assert submit(lab, download) == {"replayed": True, "issued": True}
    submit(lab, proposal_request(get(lab), "download"), 403)


def test_session_recovery_parallel_cases_and_clock_invalidate_the_exact_draft(lab):
    one = setup(lab, "shipment")["case_id"]
    submit(lab, terms_request(get(lab), place="Jebel Ali", minimum_margin_aed=-7080,
                              floor_aed=51000, assumptions_confirmed=True))
    submit(lab, proposal_request(get(lab), "approve", acknowledge=True))
    other = setup(lab, "shipment")["case_id"]
    assert one != other
    assert not get(lab, "margin", other)["data"]["saved"]
    restored = get(lab, "margin", one)
    assert restored["data"]["approved"]
    assert restored["data"]["terms"]["floor_aed"] == 51000
    submit(lab, envelope(get(lab, "studio"), "advance", confirm=True, hours=24))
    expired = get(lab, "margin", one)
    assert expired["data"]["approval"] == "stale"
    submit(lab, proposal_request(expired, "download"), 403)


def test_exporter_chat_routes_one_question_once_and_never_changes_authority(lab):
    key = setup(lab, "shipment")["case_id"]
    original = get(lab)
    question = "If I change the packaging supplier, how much money do I actually make?"
    mid = uuid4().hex
    first = ask(lab, key, question, mid=mid)
    duplicate = ask(lab, key, question, mid=mid)
    assert [r["en"] for r in first["messages"]] == [r["en"] for r in duplicate["messages"]]
    last = first["messages"][-1]
    assert "7,080" in last["en"] and "ينخفض" in last["ar"]
    ceiling = ask(lab, key, "How much can I increase my price while leaving the customer at least AED 50,000 better off?")
    assert "93,000" in ceiling["messages"][-1]["en"]
    arabic = ask(lab, key, "كم أرفع السعر ليوفر المشتري ٥٠٬٠٠٠ درهم على الأقل؟", lang="ar")
    assert "93,000" in arabic["messages"][-1]["ar"] and "الاعتماد" in arabic["messages"][-1]["ar"]
    assert get(lab)["data"]["token"] == original["data"]["token"]
    submit(lab, terms_request(get(lab), place="Jebel Ali", minimum_margin_aed=-7080, assumptions_confirmed=True))
    draft = ask(lab, key, "Buyer draft")["messages"][-1]
    assert "private" in draft["en"] and "Jebel Ali" not in draft["en"]
    submit(lab, proposal_request(get(lab), "approve", acknowledge=True))
    approved = ask(lab, key, "مسودة للمشتري", lang="ar")["messages"][-1]
    assert "Approved" in approved["en"] and "Jebel Ali" in approved["ar"]
    assert "7,080" not in str(approved)
    assert get(lab)["data"]["approval"] == "approved"


def test_portfolio_chat_and_persisted_assumptions_share_one_model(lab):
    assert get(lab, "invest")["data"]["empty"]
    key = setup(lab, "portfolio")["case_id"]
    state = get(lab, "invest")
    data = state["data"]
    assert data["demo"] and data["inventory"]["count"] == 225
    assert data["result"]["recommended"]["npv_aed"] == 6697615.35
    question = ("We have AED 4 million available to invest in manufacturing capability in Dubai. "
                "What should we manufacture locally to improve our export competitiveness?")
    original = ask(lab, key, question)["messages"][-1]
    assert "Dubai bottle cell" in original["en"] and "1,620,000" in original["en"]
    fresh = get(lab, "invest")
    changed = deepcopy(data["plan"])
    changed["controls"]["budget_aed"] = 600000
    submit(lab, envelope(fresh, "save", plan=changed, token=fresh["data"]["token"]))
    recovered = get(lab, "invest")
    assert recovered["data"]["saved"] and recovered["data"]["plan"] == changed
    assert recovered["data"]["result"]["recommended"]["capital_aed"] == 545000
    lower = ask(lab, key, "ما أفضل استثمار في التصنيع المحلي؟", lang="ar")["messages"][-1]
    assert "المشترك" in lower["ar"] and "545,000" in lower["ar"]
    temporary = ask(lab, key, question)["messages"][-1]
    assert original["en"] == temporary["en"]
    assert get(lab, "invest")["data"]["plan"]["controls"]["budget_aed"] == 600000
    other = TestClient(app)
    assert get(other, "invest")["data"]["empty"]


def _round(monkeypatch, **terms):
    from test_negotiation import Exporter

    monkeypatch.setenv("ORIGINBRIDGE_DEMO", "1")
    journal = Exporter(create=False)
    journal.key = setup(journal.web, "shipment")["case_id"]
    journal.start(**terms)
    return journal


def test_pending_offer_drives_chat_terms_and_forecast_and_blocks_buyer_copy(monkeypatch):
    from test_negotiation import A, B

    x = _round(monkeypatch)
    initial = get(x.web)["data"]
    assert not initial["available"] and initial["buyer"] is None
    assert not initial["choices"] and "offer_unavailable" in initial["issues"]
    a, b = x.handset(A), x.handset(B)
    a.offer(131000, 12)
    b.offer(122000, 5)
    for who, total, loss, benefit in (("A", "131,000", "13,000", "130,000"),
                                       ("B", "122,000", "4,000", "139,000")):
        answer = x.chat(f"How much do I make if I take Supplier {who}’s offer?")["messages"][-1]
        assert all(s in answer["en"] for s in ("Supplier "+who, total, loss, benefit))
        assert all(s in answer["ar"] for s in (total, loss, benefit))
        assert "7,080" not in answer["en"] and "135,920" not in answer["en"]
    before = get(x.web)
    assert before["data"]["offer"]["names"] == ["Supplier B"]
    assert not before["data"]["offer"]["selected"]
    assert before["data"]["limits"]["max_extra_aed"] == 15000
    assert before["data"]["limits"]["without_credit_premium_aed"] == 15000
    assert before["data"]["selected"]["exporter_delta_aed"] == -4000
    assert before["data"]["buyer"] is None and not before["data"]["can_approve"]
    submit(x.web, terms_request(before, replacement_total=125080), 400)
    submit(x.web, terms_request(get(x.web), place="Jebel Ali", minimum_margin_aed=-15000,
                                assumptions_confirmed=True))
    assert x.execute(x.choice()).status_code == 403
    x.act("reassess")
    x.choose()
    page = get(x.web)
    model = page["data"]
    assert page["case"]["state"] == "AWAITING_EVIDENCE" and model["offer"]["selected"]
    assert not model["can_approve"] and not model["approved"] and model["buyer"] is None
    assert model["proposal"]["extra_aed"] == 4000
    assert model["selected"]["combined_delta_aed"] == 139000
    submit(x.web, proposal_request(page, "approve", acknowledge=True), 403)
    submit(x.web, proposal_request(page, "download"), 403)
    response = x.chat("Buyer draft")["messages"][-1]["en"]
    assert "private" in response and "unsent" in response and "122,000" not in response
    revised = get(x.web, "outcomes")["data"]["forecast"]["revised"]
    assert revised["comparison_basis"] == model["evidence"]["comparison_basis"]
    assert revised["combined_delta_aed"] == 139000 and revised["factors"]["selected"]
    assert revised["factors"]["conditional_option"] == model["offer"]["id"]
    assert revised["factors"]["offer_sources"] == model["offer"]["sources"]
    assert revised["source_digest"] == model["source_digest"]
    assert "4,000" in x.chat("كم أربح إذا اخترت المورد B؟")["messages"][-1]["ar"]
    b.say("We withdraw this offer.")
    after = get(x.web)["data"]
    assert after["offer"]["names"] == ["Supplier A"] and not after["offer"]["selected"]
    assert after["selected"]["exporter_delta_aed"] == -13000
    blocked = x.chat("What is my margin on Supplier B's offer?")["messages"][-1]["en"]
    assert not any(value in blocked for value in ("13,000", "4,000", "7,080"))
    submit(x.web, proposal_request(page, "download"), 409)


def test_split_offer_stays_whole_and_expires_without_catalogue_fallback(monkeypatch):
    from test_negotiation import A, B

    x = _round(monkeypatch, quantity=1000, unit="units", max_moq=1000, allow_partial=True, allow_split=True)
    a, b = x.handset(A), x.handset(B)
    a.offer(51000, 6, quantity=400)
    assert not get(x.web)["data"]["available"]
    b.offer(72100, 9, quantity=600)
    model = get(x.web)["data"]
    assert set(model["offer"]["names"]) == {"Supplier A", "Supplier B"}
    assert len(model["offer"]["sources"]) == 2
    assert model["proposal"]["delivered_aed"] == 123100 and model["proposal"]["extra_aed"] == 5100
    assert model["selected"]["combined_delta_aed"] == 137900
    assert not model["buyer"]
    only_one = x.chat("What is my margin with Supplier B?")["messages"][-1]["en"]
    assert "5,100" not in only_one and "7,080" not in only_one
    x.advance(72)
    after = get(x.web)["data"]
    assert after["offer"]["reason"] == "expired" and not after["available"] and not after["buyer"]
    assert "7,080" not in x.chat("What is my margin with Supplier B?")["messages"][-1]["en"]


def test_specific_supplier_without_matching_offer_never_receives_catalogue_estimate(lab):
    key = setup(lab, "shipment")["case_id"]
    answer = ask(lab, key, "What is my profit with Supplier A?")["messages"][-1]
    assert "7,080" not in answer["en"] and "offer" in answer["en"]


def test_negotiation_thresholds_bind_the_ceiling_under_conditional_costs(monkeypatch):
    from test_negotiation import B

    x = _round(monkeypatch, max_extra_aed=15000, min_combined_aed=138000)
    x.handset(B).offer(122000, 5)
    model = get(x.web)["data"]
    assert model["limits"]["min_combined_aed"] == 138000
    # 143,000 relief minus 138,000 floor gives room for a total 5,000
    # premium, inclusive of the 4,000 already in the signed counteroffer.
    assert model["limits"]["without_credit_premium_aed"] == 5000
    assert model["limits"]["maximum_supplier_premium_aed"] <= 5000
    assert not model["can_approve"] and not model["buyer"]
