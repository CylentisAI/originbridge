"""Observe read-only shipment trials through the private case boundary and the bilingual conversation."""
from copy import deepcopy
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from cepa import market_shipment, import_duty
from cepa.examples import DEMO_SCENARIOS
from cepa.web_app import app
from cepa.treaties import SCREENED


def path(iso):
    return "/api/cases/markets/UAE-" + iso + "/shipment"


def test_case_trial_scope_and_revision(client):
    c = client.post("/api/cases", json={"shipment": DEMO_SCENARIOS["skincare_india"]["shipment"]}).json()
    case = {k: c[k] for k in ("case_id", "revision")}
    read = "/api/cases/" + case["case_id"]
    original = client.get(read).json()
    trial = client.post(path("IN"), json=case)
    assert trial.status_code == 200 and trial.headers["Cache-Control"] == "no-store"
    parsed = trial.json()
    assert parsed["input"] is None and not parsed["case_changed"] and not parsed["exercise"]
    assert parsed["result"]["scenario_kind"] == "what_if"
    assert parsed["result"]["status"] == c["verdict"]["status"]
    stale = client.post(path("IN"), json={**case, "revision": case["revision"]+1})
    assert stale.status_code == 409 and "shipment" not in stale.json()
    assert client.post(path("IN"), json={"case_id": c["case_id"]}).status_code == 409
    assert client.post(path("IN"), json={**case, "input_cost": 1000}).status_code == 400
    assert client.post(path("IN"), json={**case, "sample_material": "domestic"}).status_code == 400
    assert client.post(path("RS"), json={**case, "on":"2027-02-25"}).json()["result"]["status"] == "HOLD_CLASSIFICATION"
    with TestClient(app) as other:
        for sent in (case, {**case, "revision": case["revision"]+1}):
            denied = other.post(path("IN"), json=sent)
            assert denied.status_code == 404 and c["case_id"] not in denied.text and "330499" not in denied.text
        assert other.post("/api/markets/UAE-IN/shipment", json=case).status_code == 404
        assert other.post(path("IN"), json={}).json()["exercise"]
        assert other.get("/api/cases").json()["cases"] == []
    assert client.get(read).json() == original


@pytest.mark.parametrize("bad", [
    {"member":"KZ"}, {"value": 0}, {"on": "2026-02-29"}, {"on": ""}, {"input_cost": -5},
    {"revision": 1}, {"hs": "33049990"}, {"owner": "other"}, {"exw": 110000},
    {"case_id": "guess"}, {"input_cost": True}, {"value": "12345.00"}, {"send": True},
])
def test_trial_rejects_invalid_inputs(client, bad):
    assert client.post(path("RS"), json=bad).status_code in {400,422}
    assert client.get("/api/cases").json() == {"cases":[]}


def test_national_code_not_copied_across_destinations():
    ship = market_shipment.example("UAE-RS").model_dump()
    saved = deepcopy(ship)
    with pytest.raises(ValueError):
        market_shipment.preview("UAE-CL", shipment=ship)
    x = market_shipment.preview("UAE-CL", shipment=ship, on="2026-12-30")
    assert x["changed_market"] and not x["exercise"]
    assert x["result"]["status"] == "HOLD_CLASSIFICATION"
    assert x["result"]["evidence"]["national"]["code"] == "761010"
    assert x["result"]["economics"]["basis_aed"] is None
    priced = market_shipment.preview("UAE-CL", shipment=ship, on="2026-12-30", hs="76101000")
    assert priced["result"]["status"] == "QUALIFIES"
    assert not priced["result"]["economics"]["available"]
    assert "separate assumed customs value" in priced["summary"]["en"]
    quoted = market_shipment.preview("UAE-CL", shipment=ship, on="2026-12-30", hs="76101000", value=123000)
    assert quoted["result"]["duty_at_stake_per_shipment_aed"] == 7380
    assert ship == saved


def test_identity_specific_membership_controls():
    x = market_shipment.preview("UAE-EAEU", member="AM")
    assert x["result"]["status"] == "HOLD_EVIDENCE"
    assert x["result"]["duty_at_stake_per_shipment_aed"] is None
    assert "Kazakhstan" in x["summary"]["en"]


@pytest.mark.parametrize("iso", sorted(c[4:] for c in SCREENED))
def test_exercise_reachable_from_both_languages_with_operative_qualifier(client, iso):
    x = client.post(path(iso), json={})
    assert x.status_code == 200, x.text[:90]
    data = x.json()
    assert data["exercise"] and data["read_only"] and not data["case_changed"] and not data["origin_is_certified"]
    assert data["input"]["scenario_kind"] == "sample" and data["input"]["sourcing_mode"] == "exercise"
    assert data["input"]["destination_corridor"] == "UAE-" + iso
    v = data["result"]
    assert v["status"] == "QUALIFIES" and v["evidence"]["psr_supported"]
    assert v["evidence"]["exact_tariff_line"] and v["evidence"]["sources"]
    r = v["evidence"]["national"]
    assert r["shipment_scope"] in ("full", "origin_only", "benchmark", "forecast")
    note = r["import_duty"]
    assert import_duty.basis(note) == v["economics"]["comparison_basis"]
    if r["shipment_scope"] == "full":
        assert import_duty.basis(note) == "dated"
        ordinary = Decimal(str(note["comparison_pct"]))
        preference = Decimal(str(r["preference_pct"]))
        assert v["economics"]["comparison_checked"]
        assert v["duty_at_stake_per_shipment_aed"] == float(max(0, ordinary - preference) * 1120)
    if r["shipment_scope"] == "origin_only":
        assert not v["economics"]["available"] and v["duty_at_stake_per_shipment_aed"] is None
    for utterance in ["Shipment example " + iso, "مثال شحنة " + iso]:
        kind, words, details = market_shipment.chat(utterance, None)
        assert kind == "shipment_trial" and details["exercise"] and details["assessment"] == v["status"]
        assert details["tariff"] and details["sources"]
        assert "Fictional" in words[0] and "شحنة افتراضية" in words[1]
        assert r["display_code"] in words[0] and r["display_code"] in words[1]
    assert client.get("/api/cases").json() == {"cases":[]}


def test_independent_serbian_2027_stage_and_what_if_readout():
    s = market_shipment.example("UAE-RS").model_dump()
    original = deepcopy(s)
    for question in ("Will this shipment qualify in Serbia 2027-01-11 customs AED 50,000?",
                     "هل تتأهل شحنتي في صربيا ٢٠٢٧-٠١-١١ القيمة الجمركية ٥٠٬٠٠٠ درهم؟"):
        kind, words, details = market_shipment.chat(question, {"shipment":s})
        assert kind == "shipment_trial"
        assert details["assessment"] == "QUALIFIES" and details["comparison_basis"] == "dated"
        assert all("4,500.00" in part and "2027-01-11" in part for part in words)
        assert not details["exercise"]
    assert s == original
    for fail in ("Test shipment RS customs 1200", "Shipment example RS 330499", "Test shipment IL",
                 "Test shipment RS 2027-02-30"):
        assert market_shipment.chat(fail, {"shipment":s})[0] == "market_detail"
    for side_effect in ("test shipment RS and send", "withdraw and test shipment RS", "approve 20000"):
        assert market_shipment.chat(side_effect, {"shipment":s}) is None
