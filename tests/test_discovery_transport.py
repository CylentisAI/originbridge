"""Authenticated test phones, local webhook and no Graph traffic."""
import pytest

import test_negotiation_transport as sandbox
from cepa import channel_store, paired, whatsapp_graph as graph
from cepa.case_store import transaction
from test_whatsapp_transport import A, B, EXPORTER, current, owner, phones


@pytest.mark.parametrize("label,stop", [
    ("Check reply 1", "Do not contact us again."),
    ("افحص الرد ١", "أوقف التواصل معي."),
])
def test_attributed_stop_is_private_only_for_authenticated_exporter(phones, monkeypatch, label, stop):
    monkeypatch.setenv("ORIGINBRIDGE_DEMO", "0")
    monkeypatch.setattr(graph, "build_opener", lambda *_: pytest.fail("Provider disabled"))
    sandbox._start(phones)
    spec = graph.Sandbox.configured()
    phones.inbound("Find suppliers for BOM-04")
    def latest():
        case = current()
        with transaction() as db:
            return channel_store.history(db, owner(), case["case_id"])[-1]
    assert latest().get("research")
    before = current()
    requests = [item for item in phones.sent if item[1] in (A, B)]
    text = label + ": " + stop
    phones.inbound(text)
    last = latest()
    assert last["tool"] == "supplier_research" and "No offer recorded" in last["en"]
    assert current()["events"] == before["events"]
    assert requests == [item for item in phones.sent if item[1] in (A, B)]
    with transaction() as db:
        assert not paired.blocked(db, spec, EXPORTER)
    # Even the same words from an actual supplier must never bypass opt-out.
    phones.inbound(text, phone=A)
    with transaction() as db:
        assert paired.blocked(db, spec, A) and not paired.blocked(db, spec, B)
    phones.inbound(stop)
    with transaction() as db:
        assert paired.blocked(db, spec, EXPORTER)
