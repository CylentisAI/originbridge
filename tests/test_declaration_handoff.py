"""Owner revocation and competing evidence requests on the same signed shipment."""
import json

import pytest
from fastapi.testclient import TestClient

from cepa.channel_input import Incoming
from cepa.supplier_control import classification
from cepa.web_app import app
from test_whatsapp_transport import (
    phones as _phones,
    paired_start,
    drain,
    current as paired_case,
    A as PHONE_A,
)
from test_negotiation import ready as _ready, A, B
from test_product_operations import state, act, room as _room, talk
from test_product_renewal import current, request_link, auth, declaration, send, PHONE
from test_product_conversation import cycle
from test_review_service import ROOM, _act, _grant, _challenge, _header, _read, _state

ready = _ready
room = _room
phones = _phones


@pytest.mark.parametrize(
    "words",
    [
        "Cancel the renewal request. I do not want this supplier contacted.",
        "ألغ طلب التجديد. لا تتواصل مع المورد أ مرة أخرى.",
        "Do not contact Supplier A again.",
        "Stop messaging suppliers.",
        "Close the renewal link.",
    ],
)
def test_stop_retired_even_after_resume(room, words):
    cycle(room)
    a = current(room)
    phone = auth(request_link(room))
    talk(room, "Pause")
    sent = talk(room, words)
    assert sent["messages"][-1]["tool"] == "supplier_contact_closed"
    talk(room, "Resume")
    assert current(room)["renewal"]["state"] == "paused"
    with TestClient(app) as device:
        send(device, phone, declaration(a), 403)
    assert not current(room)["renewal"]["records"]
    assert current(room)["renewal"]["available"]
    assert not current(room)["renewal"]["open_phone"]


@pytest.mark.parametrize(
    "words",
    [
        "If I cancel the renewal, will that change the shipment?",
        "What if I stop messaging Supplier B?",
        "Do not cancel the correction request.",
        "How can I withdraw this request?",
        "Supplier reply: Cancel the renewal request.",
        "ماذا لو أوقفت التواصل مع المورد؟",
        "لا تلغ طلب التصحيح.",
    ],
)
def test_queries_and_quoted_speech_leave_authority_unchanged(words):
    assert classification(Incoming("AM-01", text=words)) is None
    assert classification(Incoming("AM-02", text="Please cancel the renewal.", forwarded=True)) is None


def signed(x):
    act(x.web, "products", "create", dict(sku="QA-P50", monitor=True, confirmed=True), key=x.key)
    x.start()
    x.handset(A).offer(131000, 4)
    x.handset(B).offer(122000, 4)
    x.choose()
    assert x.execute(x.inspection()).is_success
    x.chat(approve=True)
    x.assert_verified()
    x.advance(24)
    assert current(x.web)["recipient"] == "Supplier B"
    return x.read(), auth(request_link(x.web))


@pytest.mark.parametrize("newer", ["stop", "before", "after"])
def test_new_correction_is_exclusive_and_prior_withdrawals_remain_visible(ready, newer):
    x, c = ready, ready.web
    case, phone = signed(x)
    target = current(c)
    frozen = state(c, "products", x.key)["passports"][0]

    def owner_proposals():
        return [
            a["renewal"]
            for a in state(c, "products", x.key)["data"]["alerts"]
            if a["status"] in ("queued", "sent", "read")
            and a.get("renewal")
            and a["line_id"] == target["line_id"]
        ]

    header = _header(_act(c, case, "grant", **_grant()))
    with TestClient(app) as guest, TestClient(app) as terminal:
        issue = _read(guest, header, "determine", **_challenge(case))["request"]
        controls = dict(request_id=issue["id"], confirmed=True)
        assert not current(c)["renewal"]["available"]
        # Repeated pulses preserve the active edition while recording the
        # challenge only in the owner view of the affected shipment.
        for _ in range(2):
            latest = state(c, "products", x.key)["passports"][0]
            assert latest["version"] == frozen["version"] and latest["digest"] == frozen["digest"]
            item = next(lot for lot in latest["cases"] if lot["case_id"] == x.key)
            assert item["review"][0]["id"] == issue["id"]
            assert "grant_id" not in item["review"][0] and "note" not in item["review"][0]
        if newer == "before":
            send(terminal, phone, "We withdraw our origin declaration. Manufactured in China.")
        opened = _act(c, case, "open", **controls, mode="handset", suppliers=[B])
        live = auth({"handset": opened["handsets"][0]})
        assert terminal.get(PHONE + "current", headers=phone).status_code == 403
        proposals = owner_proposals()
        assert proposals and all(
            q["state"] == "review_route" and not q["available"] for q in proposals
        ), proposals
        send(terminal, phone, declaration(target), 403)
        if newer == "stop":
            x.chat("Cancel the correction request. Do not contact the supplier again.")
            send(terminal, live, declaration(target), 403)
            pending = _state(c, case)["data"]["requests"][0]
            assert pending["mode"] == "manual" and not pending["records"]
            return
        send(terminal, live, declaration(target, "NEW-454") + " Supplier B.")
        pending = _state(c, case)["data"]["requests"][0]
        options = dict(**controls, fit_checked=True, ids=pending["selection"]["latest"])
        if newer == "before":
            assert pending["selection"]["conflicts"] and pending["renewal_conflicts"]
            guest_view = guest.get(ROOM, headers=header)
            assert guest_view.status_code == 200 and "renewal_conflicts" not in json.dumps(guest_view.json())
            _act(c, case, "accept", 400, **options)
            options["resolution"] = "I checked the new, corrected original for this lot with the issuer."
        _act(c, case, "accept", **options)
        proposals = owner_proposals()
        assert proposals and all(
            q["state"] == "review_route" and not q["available"] for q in proposals
        ), proposals
        send(terminal, phone, "Withdrawal after closure", 403)
        updated = _state(c, case)["case"]
        _act(
            c,
            case,
            "sign",
            **controls,
            quote_sha256=updated["latest_quote"]["sha256"],
            acknowledge_cost=True,
            approver_name="Exercise operator",
            transfer_aed=updated["deal"]["assumed_transfer_aed"],
        )
        assert x.read()["version"] == 2 and x.read()["has_pack"]


@pytest.mark.parametrize("message", ["Stop messaging suppliers.", "لا تتواصل مع المورد أ مرة أخرى."])
def test_direct_contact_stop_ends_classic_simulation_and_prevents_future_replay(phones, message):
    request = paired_start(phones)
    key = paired_case()["case_id"]
    phones.inbound(message)
    stopped = paired_case()
    assert key == stopped["case_id"]
    assert not stopped["approved_recipients"]
    assert stopped["state"] == "AWAITING_REPLAN_APPROVAL"
    assert stopped["selected_supplier_id"] == B
    assert any(e["event_type"] == "OUTREACH_WITHDRAWN" for e in stopped["events"])
    from cepa.case_store import init_runtime_db

    init_runtime_db()
    phones.inbound("Total AED 124200. Delivery in 9 days.", phone=PHONE_A, context=request)
    drain(phones, 4 * 3600 + 3)
    assert not paired_case()["quotes"]
    assert not any(body.get("context") for _, addr, body in phones.sent if addr == PHONE_A)
