"""An old edition carries evidence to a new assessment, never contact authority."""
from concurrent.futures import ThreadPoolExecutor
import json

from fastapi.testclient import TestClient
import pytest

from cepa import agent_runtime as rt
from cepa.case_store import transaction
from cepa.web_app import app
from test_channel_agent import case, send, state, tap, wake
from test_agent_runtime import start, approve, act, reply, release, through_quotes
from test_whatsapp_transport import A, B, current, drain, phones  # noqa: F401


def previous_edition(key, *, legacy=False):
    # Only pytest's disposable case store. The full release drill uses real
    # predecessor archives and unmodified, predecessor-generated cases.
    with transaction(write=True) as db:
        c = json.loads(db.execute("SELECT record FROM ob_cases WHERE id=?", (key,)).fetchone()[0])
        c["initial_verdict"]["rulebook_sha256"] = "f" * 64
        if legacy:
            for field in ("shipment", "original_shipment"):
                c[field].pop("sourcing_mode")
        db.execute("UPDATE ob_cases SET record=? WHERE id=?", (json.dumps(c), key))


@pytest.mark.parametrize("cmd", ["Recheck rules", "راجع القواعد"])
def test_stale_open_approval_clears_in_both_languages(cmd):
    send("Demo serum")
    key = state()["active"]
    old = state()["gate"]["action"]
    previous_edition(key, legacy=True)
    assert case()["recheck_rules"] and not state()["gate"]
    held = state()["case"]
    assert held["status"][0] == "Rules changed" and held["candidates"] == []
    assert held["current"] is None and held["selected_supplier_id"] is None
    send(action=old)
    assert state()["messages"][-1]["tool"] == "rules_changed"
    assert not case()["approved_recipients"]
    before = case()
    for origin in (dict(forwarded=True), dict(voice=True)):
        send(cmd, **origin)
        assert case() == before
    send(cmd)
    seen = case()
    assert not seen.get("recheck_rules") and seen["case_id"] == key and seen["ship_by"] == before["ship_by"]
    assert seen["state"] == "AWAITING_OUTREACH_APPROVAL" and not seen["approved_recipients"]
    assert seen["original_shipment"]["sourcing_mode"] == "exercise"
    assert seen["selected_supplier_id"] == "AE-SAMPLE-A"
    assert state()["gate"]["action"] != old
    send(action=old)
    assert not case()["approved_recipients"]
    tap()
    wake()
    assert case()["selected_supplier_id"] == "AE-SAMPLE-B"


def test_timer_cannot_simulate_a_reply_or_reissue_an_old_approval():
    send("Demo serum quiet")
    tap()
    pending = case()
    previous_edition(pending["case_id"])
    wake(80)
    assert case()["state"] == "WAITING_FOR_QUOTES"
    assert not case()["quotes"] and not state()["gate"]
    send("Recheck rules")
    assert case()["selected_supplier_id"] == "AE-SAMPLE-B"
    assert not case()["approved_recipients"] and case()["ship_by"] == pending["ship_by"]
    assert state()["gate"]["type"] == "pivot"
    message = state()["messages"][-1]
    assert "without repeating" in message["en"] and "دون تكرار" in message["ar"]


def test_no_followup_after_edition_change_even_through_paired_transport(phones):  # noqa: F811
    phones.inbound("JOIN TEST A", phone=A)
    phones.inbound("JOIN TEST B", phone=B)
    phones.inbound("Demo serum paired")
    phones.approve()
    prior = list(phones.texts(A))
    assert any("Dear Supplier A" in t for t in prior)
    previous_edition(current()["case_id"])
    drain(phones, 60)
    phones.inbound("Status")
    assert "Recheck rules" in phones.texts()[-1]
    assert list(phones.texts(A)) == prior
    phones.inbound("Recheck rules")
    assert not current()["approved_recipients"]
    assert not any("Dear Supplier B" in t for t in phones.texts(B))
    phones.approve()
    assert sum("Dear Supplier B" in text for text in phones.texts(B)) == 1
    assert list(phones.texts(A)) == prior


def test_prior_request_needs_recheck_and_current_revision(client):
    c = start(client)
    key = c["case_id"]
    previous_edition(key)
    route = "/api/cases/" + key + "/recheck-rules"
    assert TestClient(app).post(route, json={"revision": c["revision"]}).status_code == 404
    assert client.post(route, json={}).status_code == 409
    act(client, c, "approve-outreach", {"supplier_id": c["selected_supplier_id"]}, 409)
    again = act(client, c, "recheck-rules")
    assert again["state"] == "AWAITING_OUTREACH_APPROVAL"
    assert not again["approved_recipients"]
    act(client, c, "recheck-rules", {}, 409)
    act(client, again, "recheck-rules", {}, 409)
    act(client, c, "approve-outreach", {"supplier_id": c["selected_supplier_id"]}, 409)


def test_offer_and_record_survive_fresh_review_without_inheriting_permission(client):
    waiting = approve(client, start(client))
    previous_edition(waiting["case_id"], legacy=True)
    act(client, waiting, "nudge", {}, 409)
    held = reply(client, waiting)
    assert not held["can_attest"] and held["recheck_rules"] and held["state"] == "ESCALATED"
    assert held["latest_quote"]["lead_time_days"] == 18
    current_order = act(client, held, "recheck-rules")
    assert current_order["quotes"] == held["quotes"] and not current_order["latest_quote"]
    assert current_order["attempted_supplier_ids"] == ["AE-SAMPLE-A"]
    assert current_order["selected_supplier_id"] == "AE-SAMPLE-B"
    assert current_order["approved_recipients"] == []
    assert current_order["ship_by"] == waiting["ship_by"]
    assert current_order["deliver_by"] == waiting["deliver_by"]
    check = next(e["payload"] for e in current_order["events"] if e["event_type"] == "RULES_RECHECKED")
    assert check["current_rulebook"] != check["earlier_rulebook"]
    done = release(client, reply(client, approve(client, current_order)))
    assert done["has_pack"] and len(done["quotes"]) == 2
    act(client, done, "recheck-rules", {}, 409)
    assert client.get(done["verify_url"]).status_code == 200


def test_cost_cap_and_exclusions_cannot_reset():
    c = rt.create_rescue_case()
    key = c["case_id"]
    c = rt.revise_sourcing(key, revision=c["revision"], skip="AE-SAMPLE-A")
    c = rt.revise_sourcing(key, revision=c["revision"], limit=9000)
    previous_edition(key)

    def recheck(_):
        try:
            return rt.recheck_rules(key, owner="local", revision=c["revision"])
        except rt.InvalidStateTransitionError:
            return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = [v for v in pool.map(recheck, range(2)) if v]
    assert len(results) == 1
    updated = results[0]
    assert updated["excluded_suppliers"] == ["AE-SAMPLE-A"]
    assert updated["max_extra_aed"] == 9000
    assert updated["selected_supplier_id"] == "AE-SAMPLE-B"


def test_release_must_stop_on_rule_change_even_after_fit_review(client):
    old = through_quotes(client)
    previous_edition(old["case_id"])
    attempt = release(client, old)
    assert not attempt["has_pack"] and attempt["state"] == "ESCALATED"
    assert attempt["recheck_rules"]
    assert not attempt["deal"]
