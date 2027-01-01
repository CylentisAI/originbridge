"""The queue, the latest case and the durable observed event must agree."""
from datetime import date

import pytest

from cepa import objectives
from test_product_operations import room, act, state
from test_review_service import _act, _challenge, _fixture, _grant, _header, _read
from test_negotiation import Exporter, A, B


def today(client, key):
    result = state(client, "today", key)["data"]
    assert result["decision"] == next(x for x in result["progress"] if x["id"] == key)["decision"]
    return result


def observed(page):
    task = page["decision"]
    assert task[1] and task[2]
    entry = next(x for x in page["history"] if x["topic"] == "observed")
    assert entry["event"]["tool"] == task[0]
    assert entry["event"]["reason"] == task[1:]
    return entry


def test_issuer_sees_the_current_reviewer_request_and_corrected_edition(room):
    case = _fixture(room)
    key = case["case_id"]
    first = today(room, key)
    assert first["decision"][0] == "review"
    grant = _act(room, case, "grant", **_grant("chamber"))
    header = _header(grant)
    challenge = _challenge(case, item="licence", copy_sha256=case["reviewer_hashes"]["chamber"],
                           note="Please cite the licence reference and page.")
    issue = _read(room, header, "determine", **challenge)["request"]
    task = today(room, key)
    assert "reopen" in task["decision"][1]
    event = observed(task)
    assert event["event"]["cause"] == "review_request"
    assert event == observed(today(room, key))
    request = dict(request_id=issue["id"], confirmed=True)
    _act(room, case, "open", mode="manual", **request)
    pending = today(room, key)
    assert pending["decision"][0] == "review" and "correction" in pending["decision"][1]
    _act(room, case, "answer", sources=[{"item": "licence", "reference": "LIC-02", "page": 1}], **request)
    ready = today(room, key)
    assert ready["decision"][0] == "review" and "sign" in ready["decision"][1]
    observed(ready)
    _act(room, case, "sign", **request, quote_sha256=case["latest_quote"]["sha256"], transfer_aed=0,
         approver_name="Operator", acknowledge_cost=True)
    follow = today(room, key)
    assert "access" in follow["decision"][1]
    observed(follow)
    _read(room, header, "verify", 403, version=2)


def test_a_dispute_wakes_the_agent_without_mutating_the_signed_case(room):
    key = act(room, "studio", "signed")["case_id"]
    case = state(room, key=key)["case"]
    act(room, "outcomes", "exercise", key=key)
    closed = today(room, key)
    assert closed["decision"][0] == "outcomes" and "reconciled" in closed["decision"][1]
    assert observed(closed)["event"]["cause"] == "actual_evidence"
    docs = state(room, "outcomes", key)["data"]["receipts"]
    doc = next(i for i in docs if i["kind"] == "payment")
    act(room, "outcomes", "dispute", {"id": doc["id"], "confirm": True, "note": "Payment reversed."}, key=key)
    held = today(room, key)
    assert "disputed" in held["decision"][1] and "المتنازع" in held["decision"][2]
    current = observed(held)
    assert observed(today(room, key)) == current
    assert state(room, key=key)["case"]["seal_hash"] == case["seal_hash"]
    act(room, "outcomes", "correction", key=key)
    assert "reconciled" in today(room, key)["decision"][1]


def test_supplier_mandate_overrides_old_single_supplier_next_step(monkeypatch):
    monkeypatch.setenv("ORIGINBRIDGE_DEMO", "1")
    x = Exporter()
    x.start()
    x.handset(A).offer(125000, 9)
    x.handset(B).offer(124000, 11)
    latest = x.read()
    assert latest["negotiation"]["status"] == "active"
    page = today(x.web, x.key)
    assert page["decision"] == ["negotiate", *[latest["negotiation"]["headline"][k] for k in ("en", "ar")]]
    observed(page)


@pytest.mark.parametrize("extra,expected", [
    ({"recheck_rules": True}, "whatsapp"),
    ({"conversation": {"paused": True}}, "whatsapp"),
    ({"materials_request": {"ready": True}}, "desk"),
    ({"doc_audit": {"invoice_basis": {"status": "stale"}}}, "margin"),
    ({"ship_by": "2026-12-20"}, "desk"),
    ({}, "markets"),
])
def test_focus_on_the_outstanding_decision(extra, expected):
    case = {"state": "SCREEN_COMPLETE", "doc_audit": {}, "ship_by": "2027-01-11",
            "verdict": {"economics": {"available": False}}, **extra}
    route = objectives.route(case, day=date(2026, 12, 30))
    assert route[0] == expected and route[1] and route[2]
