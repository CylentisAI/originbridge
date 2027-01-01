"""Replay the 12-day founder scenario through the shared journal and PDF reader.

The original 2027 expiry is intentional. Freeze the assessment date so this
archive can still be rerun long after the exercise declarations expire.
"""
import secrets
from datetime import datetime, timezone

import pytest

from cepa import agent_runtime as rt
from cepa.channel import receive
from cepa.channel_ai import PLANNER
from cepa.channel_input import Incoming
from cepa.documents import DocumentEdit
from test_agent_runtime import start, approve, act, reply
from test_channel_agent import state, send, tap, case, wake, OWNER, quote_pdf


@pytest.fixture(autouse=True)
def archived_day(monkeypatch):
    instant = datetime(2026, 12, 29, 8, tzinfo=timezone.utc)
    monkeypatch.setattr("cepa.business_clock.now", lambda owner=None: instant)


def command(short):
    return next(r["action"] for r in state()["sample_choices"] if r["button"] == "btn-sim-" + short)


def choose(short):
    send(action=command(short))
    return case()


def check_offer(c, price, days, declared):
    q = c["latest_quote"]
    assert q["source"] == "sample_pdf" and not q["issues"]
    assert (q["quoted_price_aed"], q["lead_time_days"]) == (price, days)
    assert q["case_refs"] == [c["case_id"]] and q["supplier_refs"] == [q["supplier_id"]]
    assert q["line_refs"] == ["BOM-04"] and q["origin_declaration_attached"] is declared
    if declared:
        assert q["origin_declaration_valid_until"] == "2027-12-31"
        assert q["evidence_review"]["mode"] == "SIMULATED" and not q["evidence_review"]["verified_by_issuer"]
    else:
        assert not q["evidence_review"] and not q["origin_declaration_valid_until"]
    assert not c["seal_hash"]


def test_classic_controls_are_permission_and_revision_bound():
    send("Original rescue")
    assert case()["state"] == "AWAITING_OUTREACH_APPROVAL"
    assert "CAPACO" in state()["messages"][-1]["en"] and not state().get("sample_choices")
    tap()
    first = command("capaco-conflict")
    nudge = command("nudge")
    send(action=nudge)
    send(action=nudge)
    send(action=first)
    wake()
    c = case()
    assert c["approved_recipients"] == ["AE-SAMPLE-A"] and c["quotes"] == []
    assert sum(e["event_type"] == "AUTONOMOUS_TIMEOUT_NUDGE" for e in c["events"]) == 1
    c = choose("capaco-conflict")
    check_offer(c, 124200, 18, True)
    assert c["state"] == "AWAITING_REPLAN_APPROVAL" and "MPI" in state()["messages"][-1]["ar"]
    assert not state()["sample_choices"] and c["replan_count"] == 1
    tap()
    c = choose("mpi-pass")
    check_offer(c, 126850, 10, True)
    assert c["approved_recipients"] == ["AE-SAMPLE-A", "AE-SAMPLE-B"]
    assert c["state"] == "AWAITING_FINAL_APPROVAL"
    assert c["deal"]["combined_net_aed"] == 143000 - (126850 - 118000)
    assert c["deal"]["exporter_increment_aed"] == -8850
    assert c["deal"]["exporter_exw_headroom_after_aed"] == -2850
    tap()
    s = state()
    events = s["case"]["events"]
    assert [e["seq"] for e in events] == list(range(1, len(events) + 1))
    assert all(a["to_state"] == b["from_state"] for a, b in zip(events, events[1:]))
    assert events[-1]["to_state"] == "PACK_GENERATED" and s["case"]["max_replans"] == 2
    digest = s["messages"][-1]["pack"]
    assert rt.get_public_seal_verification(c["case_id"], digest)["valid"]
    assert digest == s["case"]["seal_hash"] and not s.get("sample_choices")


def test_omitted_declaration_remains_a_separate_reply():
    send("تجربة الإنقاذ الأصلية")
    tap()
    c = choose("missing-decl")
    check_offer(c, 125500, 10, False)
    assert c["state"] == "AWAITING_EVIDENCE" and not state()["gate"]
    c = choose("mpi-pass")
    check_offer(c, 126850, 10, True)
    assert c["state"] == "AWAITING_FINAL_APPROVAL" and len(c["quotes"]) == 2
    assert c["quotes"][0]["sha256"] != c["quotes"][1]["sha256"]
    assert c["latest_quote"]["supplier_id"] == "AE-SAMPLE-A"
    tap()
    assert case()["has_pack"]


def test_genuinely_different_deadline_changes_outcome():
    send("Original rescue")
    tap()
    choose("capaco-conflict")
    old = state()["gate"]["action"]
    send("Set deadline to 20 days")
    send(action=old)
    c = case()
    assert c["state"] == "AWAITING_FINAL_APPROVAL" and len(c["quotes"]) == 1
    assert c["deal"]["switch_cost_aed"] == 6200 and c["approved_recipients"] == ["AE-SAMPLE-A"]
    assert not c["has_pack"]


def test_manual_response_can_never_be_replaced_with_generated_evidence():
    send("Original rescue")
    tap()
    stale = command("missing-decl")
    send(filename="own.pdf", file=quote_pdf("Total AED 123,004. Delivery in 9 days."))
    assert state()["mode"] == "manual" and not state().get("sample_choices")
    send(action=stale)
    c = case()
    assert len(c["quotes"]) == 1 and c["latest_quote"]["source"] == "uploaded_pdf"
    assert c["state"] == "AWAITING_EVIDENCE"
    for key in ("mpi_fast_verified", "missing_origin_declaration", "supplier_quote", "expired_declaration"):
        with pytest.raises(ValueError, match="practice evidence"):
            rt.ingest_supplier_reply(c["case_id"], supplier_id="AE-SAMPLE-A", scenario=key,
                                     owner=OWNER, revision=c["revision"])
    assert case() == c


def test_document_revision_ends_rehearsal():
    send("Original rescue")
    tap()
    c = case()
    rt.update_documents(c["case_id"], DocumentEdit(revision=c["revision"], consignee_name="Changed LLC"), owner=OWNER)
    wake()
    assert state()["mode"] == "manual" and not state().get("sample_choices")


def test_rehearsal_tokens_cannot_approve_other_shipments_or_resume_paused_work():
    send("Original rescue")
    tap()
    pending = command("capaco-conflict")
    send("Pause")
    assert not state().get("sample_choices")
    send(action=pending)
    assert state()["paused"] and not case()["quotes"]
    send("Original rescue")
    tap()
    before = case()
    send(action=pending)
    assert case() == before
    send("Original rescue", forwarded=True)
    assert case()["case_id"] == before["case_id"]


def test_signed_webhook_cannot_run_historical_exercise():
    receive(OWNER, Incoming(secrets.token_hex(10), text="Original rescue"), mode="signed_local")
    from cepa.channel_store import history
    from cepa.case_store import transaction
    assert not state()["cases"] and not state()["messages"]
    with transaction() as db:
        assert history(db, OWNER, None)[-1]["tool"] == "demo_guard"


@pytest.mark.parametrize("text", ["Original rescue", "تجربة الإنقاذ الأصلية", "توريد السيروم 15", "Source serum 15 days", "Demo serum"])
def test_explicit_commands_do_not_cold_start_a_model(monkeypatch, text):
    def fail(*_a, **_kw):
        pytest.fail("Exact exercise selectors require no model consultation")
    monkeypatch.setattr(PLANNER, "select", fail)
    send("Original rescue")
    first = state()["active"]
    send(text)
    assert state()["active"] != first


def test_archive_quote_identifiers_and_no_substitution_to_another_recipient(client):
    a = approve(client, start(client))
    act(client, a, "supplier-reply", {"scenario": "mpi_fast_verified"}, 400)
    b = reply(client, a, "capaco_deadline_conflict")
    check_offer(b, 124200, 18, True)
    b = approve(client, b)
    act(client, b, "supplier-reply", {"scenario": "capaco_deadline_conflict"}, 400)
    check_offer(reply(client, b, "mpi_fast_verified"), 126850, 10, True)
    held = reply(client, approve(client, start(client)), "missing_origin_declaration")
    check_offer(held, 125500, 10, False)
    check_offer(reply(client, held, "mpi_fast_verified"), 126850, 10, True)
