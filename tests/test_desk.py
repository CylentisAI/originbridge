from datetime import date, timedelta

from fastapi.testclient import TestClient
import pytest

from cepa.examples import DEMO_SCENARIOS
from cepa.web_app import app
from tools.evaluate_questions import check


def open_case(client):
    data = client.post("/api/cases", json={}).json()
    return "/api/cases/" + data["case_id"], data


def advance(client, route, case, sample="supplier_quote"):
    next_ = client.post(route+"/approve-outreach", json={
        "supplier_id": case["selected_supplier_id"], "revision": case["revision"]}).json()
    return client.post(route+"/supplier-reply", json={
        "scenario": sample, "supplier_id": next_["selected_supplier_id"], "revision": next_["revision"]}).json()


def test_sourcing_frontier_respects_observed_quotes_and_never_changes_a_case(client):
    route, case = open_case(client)
    case = advance(client, route, case)
    case = advance(client, route, case)
    for window, expected, kind in [(5, None, None), (9, "Supplier C", "estimate"), (10, "Supplier B", "quote"),
                                    (12, "Supplier B", "quote"), (17, "Supplier B", "quote"), (18, "Supplier A", "quote"),
                                    (20, "Supplier A", "quote")]:
        r = client.post(route+"/ask", json={"question": f"What if we had {window} days?"}).json()
        assert r["read_only"] and r["revision"] == case["revision"]
        assert r["projection"]["days"] == window
        pick = r["projection"]["pick"] or {}
        assert pick.get("name") == expected and pick.get("basis") == kind
    data = client.post(route+"/ask", json={"question": "ماذا لو كان لدينا ٢٠ يوماً؟"}).json()
    assert data["language"] == "ar" and data["projection"]["pick"]["estimated_joint_aed"] == 136800
    assert client.get(route).json() == case
    with TestClient(app) as stranger:
        assert stranger.post(route+"/ask", json={"question": "Show me the quote"}).status_code == 404


def test_earlier_shipment_date_and_document_expiry_are_hard_constraints(client):
    from cepa.schedules import as_of_today
    shipment = dict(DEMO_SCENARIOS["skincare_india"]["shipment"])
    shipment["expected_shipment_date"] = (as_of_today() + timedelta(days=10)).isoformat()
    case = client.post("/api/cases", json={"shipment": shipment}).json()
    ask = "/api/cases/" + case["case_id"] + "/ask"
    projection = client.post(ask, json={"question": "What if we had 20 days?"}).json()["projection"]
    assert projection["available_days"] == 10
    assert projection["pick"]["name"] == "Supplier B"
    shipment.pop("expected_shipment_date")
    response = client.post("/api/ask", json={"shipment": shipment, "question": "What if we had 100 days?"}).json()
    assert response["projection"]["available_days"] <= 90
    assert response["projection"]["pick"] is None


def test_held_quote_can_never_masquerade_as_a_favourable_estimate(client):
    route, case = open_case(client)
    case = advance(client, route, case, "expired_declaration")
    assert case["state"] == "AWAITING_EVIDENCE"
    result = client.post(route+"/ask", json={"question": "What if we had 20 days?"}).json()
    assert result["projection"]["pick"]["name"] == "Supplier B"
    assert "Review quote evidence" in result["projection"]["rows"][-1]["exclusions"]


@pytest.mark.parametrize("question", ["What if we had 11.5 days?", "What if we had 0 days?", "What if we had -1 day?",
                                     "What if we had 10 or 12 working days?", "What if we had 12 days or 15 days?",
                                     "What if we had 9-12 days?", "What if we had 181 days?"])
def test_ambiguous_time_requests_are_not_silently_used(client, question):
    route, _ = open_case(client)
    assert "projection" not in client.post(route+"/ask", json={"question": question}).json()


def test_explanations_use_current_evidence_not_a_predetermined_number(client):
    route, case = open_case(client)
    def ask(q):
        return client.post(route+"/ask", json={"question": q}).json()
    assert "30.9677" in ask("Why did my shipment fail?")["answer"]
    assert "135,920" in ask("Who pays for the switch?")["answer"]
    assert "143,000" in ask("How much import duty is at stake?")["answer"]
    assert ask("Where is your proof?")["sources"] == case["verdict"]["evidence"]["sources"]
    assert ask("What's the weather in Paris?")["tool"] == "clarify"
    assert ask("Approve the quote and send it")["tool"] == "approval_policy"
    assert client.get(route).json() == case
    assert case["active_plan"]["swaps"][0]["rvc_lift_pct"] == pytest.approx(19.0323)
    case = advance(client, route, case)
    assert "18 days" in ask("Why Supplier B?")["answer"]
    case = advance(client, route, case)
    assert "134,150" in ask("Who benefits?")["answer"]
    assert "50.0000" in ask("Do we meet the rules of origin?")["answer"]
    assert ask("What does the quote say?")["evidence"] == case["latest_quote"]["evidence_spans"][:4]


def test_today_moves_for_new_samples_only(client, monkeypatch):
    import cepa.examples as ex
    route, case = open_case(client)
    monkeypatch.setattr(ex, "as_of_today", lambda: date(2027, 5, 15))
    sample = client.get("/api/scenarios").json()["scenarios"][0]["shipment"]
    assert sample["bom_lines"][-1]["declaration_expiry_date"] == "2027-07-14"
    assert client.get(route).json() == case


def test_failed_release_reverts_obsolete_modelled_outcome(client, monkeypatch):
    import cepa.agent_runtime as agent
    route, case = open_case(client)
    case = advance(client, route, case)
    case = advance(client, route, case)
    monkeypatch.setattr(agent, "as_of_today", lambda: date.fromisoformat(case["deliver_by"]) - timedelta(days=9))
    updated = client.post(route+"/approve-pack", json={"quote_sha256": case["latest_quote"]["sha256"],
                                                       "revision": case["revision"], "acknowledge_cost": True}).json()
    assert updated["state"] == "AWAITING_REPLAN_APPROVAL"
    assert updated["selected_supplier"]["name"] == "Supplier C"
    assert updated["deal"] is None and updated["verdict"]["status"] == "DOES_NOT_QUALIFY"
    assert updated["shipment"] == updated["original_shipment"]


def test_in_house_intent_check_is_reproducible():
    result = check()
    assert result["count"] == 66
    assert result["counts"].get("misroute", 0) == 0
    assert result["counts"]["match"] >= 64


@pytest.mark.parametrize("question,days", [
    ("We have two weeks to deliver.", 14), ("What if we had 3 weeks?", 21),
    ("عندي أسبوعين", 14), ("لدينا ثلاثة أسابيع", 21),
    ("What if we only had one week?", 7), ("What if we only had twenty-one days?", 21),
    ("What if we had 10 to 14 days?", None), ("What if we had five to nine days?", None),
    ("Quote is valid for 7 days", None), ("Delivery in 8 to 13 business days", None),
])
def test_replay_needs_one_clear_window(client, question, days):
    route, case = open_case(client)
    result = client.post(route+"/ask", json={"question":question}).json()
    assert result.get("projection",{}).get("days")==days, result
    assert client.get(route).json() == case


def test_percentage_comparison_uses_actual_bases_and_sealed_terms(client):
    route, case = open_case(client)
    why = client.post(route+"/ask", json={"question":"Why 35% instead of 40%?"}).json()["answer"]
    assert "35% of EXW" in why and "40% of FOB" in why and "25,000" in why
    case = advance(client, route, case, "expired_declaration")
    assert "hold" in client.post(route+"/ask", json={"question":"Who pays?"}).json()["answer"]
    case = client.post(route+"/supplier-reply", json={"scenario":"supplier_quote",
        "supplier_id":case["selected_supplier_id"], "revision":case["revision"]}).json()
    case = advance(client, route, case)
    approved = client.post(route+"/approve-pack", json={"quote_sha256":case["latest_quote"]["sha256"],
                              "acknowledge_cost":True,"transfer_aed":10000,"revision":case["revision"]}).json()
    assert approved["has_pack"]
    split = client.post(route+"/ask", json={"question":"Who benefits?"}).json()["answer"]
    assert "133,000" in split and "1,150" in split and "134,150" in split


@pytest.mark.parametrize("today", [date(2026,12,31),date(2027,1,1),date(2027,3,28),date(2027,5,31)])
def test_full_journey_stays_usable_at_year_and_stage_boundaries(client,monkeypatch,today):
    import cepa.examples, cepa.engine, cepa.agent_runtime, cepa.quotes, cepa.desk, cepa.schedules
    for module in (cepa.examples,cepa.engine,cepa.agent_runtime,cepa.quotes,cepa.desk,cepa.schedules):
        monkeypatch.setattr(module,"as_of_today",lambda:today)
    route, case = open_case(client)
    assert case["deliver_by"] == (today+timedelta(days=12)).isoformat()
    case = advance(client, route, case)
    case = advance(client, route, case)
    assert case["deal"]["combined_net_aed"]==134150
    assert case["verdict"]["evidence"]["notification"]["matches_stage"] == (today.year==2026 or today.month<3)
    release = client.post(route+"/approve-pack",json={"quote_sha256":case["latest_quote"]["sha256"],
                 "revision":case["revision"],"acknowledge_cost":True})
    assert release.json()["has_pack"]
