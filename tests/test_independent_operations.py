"""Independent journeys across actuals, passports and aggregate research.

All records are fictional and run in conftest's isolated temporary database.
Expected amounts come from the fixed source documents in this file.
"""
from __future__ import annotations

from copy import deepcopy
from datetime import date, timedelta
from decimal import Decimal
from hashlib import sha256
import json
from uuid import uuid4

from fastapi.testclient import TestClient
import pytest

from cepa import industry_privacy as industry, outcomes
from cepa.case_store import transaction
from cepa.web_app import app
from test_product_operations import URL, act, event, revision, session, state, talk


@pytest.fixture
def lab(monkeypatch):
    monkeypatch.setenv("CEPA_OFFLINE_ONLY", "1")
    monkeypatch.setenv("ORIGINBRIDGE_ALLOW_EXTERNAL_INTAKE", "0")
    monkeypatch.setenv("ORIGINBRIDGE_DEMO", "1")
    client = TestClient(app)
    session(client, "demo")
    return client


def _upload(client, case, kind, blob):
    key = case["case_id"]
    page = state(client, "outcomes", key)
    envelope = event(page, "upload")
    body = {k: envelope[k] for k in ("room", "case_id", "revision", "workspace_revision")}
    return client.post(URL+"outcomes/files", data={**body, "kind": kind},
                       files={"file": (kind+".txt", blob, "text/plain")})


def _confirm(client, case, document, reference, selections=None, **more):
    key = case["case_id"]
    page = state(client, "outcomes", key)
    if selections is None:
        evidence = client.get(URL+f"outcomes/{key}/files/{document}")
        assert evidence.status_code == 200
        choices = evidence.json()["suggestions"]
        assert choices and all(len(v) == 1 for v in choices.values())
        selections = {k: v[0] for k, v in choices.items()}
    fields = {"id": document, "reference": reference, "issued": page["day"],
              "entries": selections, "confirm": True, **more}
    return client.post(URL+"action", json=event(page, "confirm", fields))


@pytest.mark.parametrize("kind, text, field, chosen", [
    ("payment", "Net duty paid: USD 75 converted to AED 275.44", "paid_aed", "75"),
    ("payment", "Duty assessed: AED 800.35", "paid_aed", "800.35"),
    ("assessment", "Preference granted: No, appeal lodged: Yes", "granted", "yes"),
    ("payment", "Net duty paid: AED 25 plus AED 30 under review", "paid_aed", "25"),
    ("payment", "Net duty paid: AED 25 per kg", "paid_aed", "25"),
    ("payment", "Duty paid: AED 20 or AED 50", "paid_aed", "50"),
    ("payment", "Net duty paid: AED 267.50 CR", "paid_aed", "267.50"),
])
def test_ambiguous_or_incompatible_anchors_cannot_supply_actuals(lab, kind, text, field, chosen):
    key = act(lab, "studio", "shipment")["case_id"]
    case = state(lab, key=key)["case"]
    blob = f"REF-1234\nShipment: {case['shipment']['shipment_id']}\n{text}".encode()
    uploaded = _upload(lab, case, kind, blob)
    assert uploaded.status_code == 200
    decision = _confirm(lab, case, uploaded.json()["id"], "REF-1234", {
        field: {"page": 1, "line": 3, "value": chosen}})
    assert decision.status_code in {400, 409}, (kind, text, chosen, decision.status_code)
    book = state(lab, "outcomes", key)["data"]["book"]
    assert book["metrics"][field] is None and not book["closed"]


def _from_passport(client, passport, due, ref):
    ship = passport["shipment"]
    fields = {
        "product": passport["id"], "version": passport["version"], "confirmed": True,
        "shipment_id": ref, "market": ship["destination_corridor"], "hs": ship["product_hs_code"],
        "due": due.isoformat(),
    }
    key = act(client, "products", "start", fields)["case_id"]
    return state(client, "products", key)["case"]


def test_upcoming_shipment_alerts_follow_each_linked_lot(lab):
    act(lab, "studio", "portfolio")
    s = state(lab, "products")
    p = s["passports"][0]
    today = date.fromisoformat(s["day"])
    assert s["data"]["prefs"]["shipment_days"] >= 6
    soon = _from_passport(lab, p, today+timedelta(days=5), "FICT-002-A")
    later = _from_passport(lab, p, today+timedelta(days=6), "FICT-002-B")
    future = _from_passport(lab, p, today+timedelta(days=45), "FICT-002-C")
    for _ in range(2):
        act(lab, "products", "check", {})
        dashboard = state(lab, "products")
        linked = {x["case_id"] for x in dashboard["passports"][0]["cases"]}
        assert {x["case_id"] for x in (soon, later, future)} <= linked
        alerts = [a for a in dashboard["data"]["alerts"] if a["kind"] == "shipment"
                  and a["status"] in {"queued", "sent"}]
        assert not any(a.get("case_id") == future["case_id"] for a in alerts)
        for lot in (soon, later):
            matches = [a for a in alerts if a.get("case_id") == lot["case_id"]]
            assert len(matches) == 1, "No unique reminder for "+lot["shipment"]["shipment_id"]
            notice = matches[0]
            assert notice["shipment"] == lot["shipment"]["shipment_id"]
            assert lot["ship_by"] in str(notice["evidence"])
            assert notice["action"] and notice["action_ar"]
            assert notice["exposure_aed"] == lot["verdict"]["economics"].get("buyer_gross_aed")


def _private(monkeypatch, number):
    monkeypatch.setenv("ORIGINBRIDGE_PRIVATE_INSTANCE", "1")
    monkeypatch.setenv("ORIGINBRIDGE_INDUSTRY", "1")
    c = TestClient(app)
    session(c, "private")
    with transaction(write=True) as db:
        assigned = industry.enrol(db, f"fictional-entity-{number:03d}")
    act(c, "intelligence", "admit", {"confirm": True, "key": assigned})
    return c


def _private_sku(client, number, *, scenario="submitted", quantity=12345):
    # Reuse only the numeric bill and materials from a local example. These
    # isolated test records have no correspondence with actual participants.
    from cepa.examples import DEMO_SCENARIOS
    ship = deepcopy(DEMO_SCENARIOS["skincare_india"]["shipment"])
    ship.update(exporter_name=f"Fictional firm {number}", consignee_name="Fictional buyer",
                supporting_docs=[], sourcing_mode="directory", scenario_kind=scenario,
                shipment_id=f"FICT-ORG-{number:03d}")
    for i, b in enumerate(ship["bom_lines"]):
        b.update(supplier_name=f"Fictional source {i}", source_reference=f"FICT-INV-{number}-{i}")
    response = client.post("/api/cases", json={"shipment": ship})
    assert response.status_code == 200
    key = response.json()["case_id"]
    params = {
        "sku": f"FICT-X-{number:03d}", "confirmed": True,
        "components": {"BOM-04": {"key": "PET-50ML", "unit": "each",
                                   "label": "50 mL airless PET bottle with pump", "quantity": quantity}},
    }
    product = act(client, "products", "create", params, key=key)
    return next(p for p in state(client, "products", key)["passports"] if p["id"] == product["product"])


def _study_fields(data, *, confirmed=True, contact=False, actuals=False):
    item = next(x for x in data["options"] if x["component"] == "PET-50ML")
    return {"source": item["source"], "area": "south", "confirmed": confirmed,
            "procurement": actuals, "local_gap": True, "invitations": contact, "consent": False,
            "days": 30, "purpose": data["term"]}


def _approve_study(client, **fields):
    page = state(client, "intelligence")
    request = _study_fields(page["data"], **fields)
    preview = act(client, "intelligence", "preview", request)
    payload = {**request, "receipt": preview["receipt"], "consent": True}
    return client.post(URL+"action", json=event(state(client, "intelligence"), "consent", payload))


def test_what_if_does_not_become_confirmed_study_demand_after_description_only_revision(monkeypatch):
    client = _private(monkeypatch, 1)
    hypothetical = _private_sku(client, 1, scenario="what_if")
    assert not state(client, "intelligence")["data"]["options"]
    request = revision(hypothetical, state(client)["day"])
    request["description"] = "Reworded description only"
    act(client, "products", "revise", request)
    after = state(client, "intelligence")["data"]
    assert not after["current"]
    if after["options"]:
        # A projection must remain separate if a modelled-only preview is offered.
        payload = _study_fields(after, confirmed=True)
        response = client.post(URL+"action", json=event(state(client, "intelligence"), "preview", payload))
        assert response.status_code in {400, 403, 409} or not response.json()["fields"]["confirmed"]


BRIEF = "/api/industry/brief"
INTRO = "/api/industry/discovery"


def _role(db, capacity):
    return {"Authorization": "Bearer "+industry.authority(db, capacity)["key"]}


def _brief(client, headers):
    result = client.get(BRIEF, headers=headers)
    assert result.status_code == 200
    return result.json()


def _assemble_private(monkeypatch):
    participants = []
    guest = TestClient(app)
    for number in range(1, 6):
        c = _private(monkeypatch, number)
        _private_sku(c, number)
        assert _approve_study(c, contact=number == 1).status_code == 200
        participants.append(c)
        with transaction(write=True) as db:
            if number == 1:
                research = _role(db, "research")
                referrals = _role(db, "introductions")
            released = industry.assemble(db, industry.PUBLIC)
            if number < 5:
                assert not released
        if number < 5:
            assert not _brief(guest, research)["groups"]
    assert len(released) == 1
    return participants, guest, research, referrals


def test_public_study_approval_and_whole_panel_withdrawal(monkeypatch):
    participants, guest, research, referrals = _assemble_private(monkeypatch)
    public = _brief(guest, research)
    assert not public["exercise"] and public["role"] == "research"
    assert len(public["groups"]) == 1
    report = public["groups"][0]
    assert report["component"] == "PET-50ML"
    assert report["bands"]["participants"] == [5, 9]
    low, high = report["bands"]["modelled_units"]
    assert low <= 5 * 12 * 12345 <= high and low < high
    assert not any(x in json.dumps(public) for x in ("FICT-", "Fictional", "12345", "148140", "740700"))
    assert guest.get(BRIEF, headers=research, params={"exclude": "FICT-X-001"}).status_code == 403
    assert not state(guest)["cases"]
    referrals_report = _brief(guest, referrals)
    assert "bands" not in json.dumps(referrals_report)
    panel = referrals_report["groups"][0]
    request = {"panel": panel["id"], "lead": panel["leads"][0]["id"], "intent": "ask", "confirm": True}
    assert guest.post(INTRO, headers=research, json=request).status_code == 403
    offered = guest.post(INTRO, headers=referrals, json=request)
    assert offered.json() == {"accepted": True, "sent": False}
    assert not _brief(guest, referrals)["groups"][0]["requests"][0]["contacts"]
    for participant in participants[1:]:
        assert not state(participant, "intelligence")["data"]["invitations"]
    inbox = state(participants[0], "intelligence")["data"]["invitations"]
    assert len(inbox) == 1
    answer = {"id": inbox[0]["id"], "decision": "approve", "confirm": True,
              "contact": "Fictional liaison", "mailbox": "buyer@work.example"}
    assert act(participants[0], "intelligence", "answer", answer)["sent"] is False
    contacts = _brief(guest, referrals)["groups"][0]["requests"][0]["contacts"]
    assert len(contacts) == 1 and contacts[0]["mailbox"] == answer["mailbox"]
    assert _brief(guest, research) == public
    assert act(participants[0], "intelligence", "withdraw")["deleted"]
    assert not state(participants[0], "intelligence")["data"]["current"]
    assert not _brief(guest, research)["groups"] and not _brief(guest, referrals)["groups"]
    assert guest.post(INTRO, headers=referrals, json=request).status_code == 403
    other = _private(monkeypatch, 6)
    _private_sku(other, 6)
    assert _approve_study(other).status_code == 200
    with transaction(write=True) as db:
        assert not industry.assemble(db, industry.PUBLIC)
        dump = "\n".join(db.iterdump())
        for value in [research["Authorization"].split()[1], referrals["Authorization"].split()[1],
                      answer["mailbox"], answer["contact"]]:
            assert value not in dump
    assert not _brief(guest, research)["groups"]


def test_small_published_cohort_cannot_reveal_all_participants_sensitive_attributes(monkeypatch):
    participants, guest, research, _ = _assemble_private(monkeypatch)
    # A participant is given the group result. With fewer than ten businesses,
    # a displayed count of at least five and a protected complement of at least
    # five is only possible under the full-population exception. Everyone is
    # thereby known to have the attribute, even though the counts are banded.
    report = _brief(guest, research)["groups"][0]["bands"]
    assert report["participants"][1] < 2 * industry.K
    assert all(state(c, "intelligence")["data"]["current"]["protected"] for c in participants)
    assert not any(report["signals"].values()), report["signals"]


def test_corrupt_source_suspends_current_savings_and_research(lab):
    key = act(lab, "studio", "signed")["case_id"]
    act(lab, "outcomes", "exercise")
    before = state(lab, "outcomes", key)
    assert before["data"]["book"]["status"] == "reconciled"
    receipt = next(r for r in before["data"]["receipts"] if r["kind"] == "assessment")
    document = receipt["id"]
    # Model a truncated stored source after reconciliation in this disposable
    # database. The ledger bytes themselves and all the indexes are untouched.
    with transaction(write=True) as db:
        db.execute("UPDATE ob_receipts SET raw=? WHERE id=?", (b"Truncated statement", document))
    for route in (f"files/{document}", "books/1"):
        assert lab.get(URL+f"outcomes/{key}/"+route).status_code in {400, 409, 422}
    current = {}
    for tab in ("outcomes", "products", "intelligence"):
        response = lab.get(URL+"state", params={"tab": tab, "case_id": key})
        assert response.status_code in {200, 400, 409, 422}
        if response.status_code == 200:
            current[tab] = response.json()
    trusted = []
    if "outcomes" in current:
        page = current["outcomes"]["data"]
        if page["book"].get("closed") or page["impact"][0]["confirmed_totals"]["net_combined_aed"] is not None:
            trusted.append("actuals")
    if "products" in current:
        remembered = current["products"]["passports"][0]["outcomes"]
        if any(x["case_id"] == key and x["closed"] for x in remembered):
            trusted.append("passport")
    if "intelligence" in current:
        options = current["intelligence"]["data"]["options"]
        if any((x.get("with_outcome") or {}).get("documented") for x in options):
            trusted.append("study")
    chat = lab.post("/api/cases/chat/message",
                    json={"mid": uuid4().hex, "text": "How much did we actually save?", "expected": key})
    assert chat.status_code in {200, 400, 409, 422}
    if chat.status_code == 200:
        last = lab.get("/api/cases/chat/state").json()["messages"][-1]
        if "135,060" in last.get("en", "") and "Savings reconciled" in last.get("en", ""):
            trusted.append("conversation")
    assert not trusted, "Still reporting confirmed savings after source failure in "+", ".join(trusted)


def test_changed_extraction_does_not_override_original_receipt(lab):
    key = act(lab, "studio", "shipment")["case_id"]
    case = state(lab, key=key)["case"]
    original = b"Reference: FICT-SOURCE\nNet duty paid: AED 501.90"
    document = _upload(lab, case, "payment", original).json()["id"]
    # Simulate a desynchronised text cache in the isolated test database.
    changed = json.dumps(["Reference: FICT-SOURCE\nNet duty paid: AED 9.99"])
    with transaction(write=True) as db:
        db.execute("UPDATE ob_receipts SET pages=? WHERE id=?", (changed, document))
    screen = lab.get(URL+"state", params={"tab": "outcomes", "case_id": key})
    assert screen.status_code in {200, 400, 409, 422}
    if screen.status_code == 200:
        choice = {"paid_aed": {"page": 1, "line": 2, "value": "9.99"}}
        answer = _confirm(lab, case, document, "FICT-SOURCE", choice,
                          association="Original remittance for this shipment.")
        assert answer.status_code in {400, 409, 422}, "An amount absent from the source bytes was posted."


def test_one_payment_line_cannot_be_reused_for_another_lot_in_same_journal(lab):
    act(lab, "studio", "portfolio")
    initial = state(lab, "products")
    p = initial["passports"][0]
    today = date.fromisoformat(initial["day"])
    lots = [_from_passport(lab, p, today+timedelta(days=5+i), f"FICT-LOT-{i}") for i in range(2)]
    raw = b"Reference: REF-NEW-1234\nNet duty paid: AED 822.66"
    counted = []
    for index, lot in enumerate(lots):
        result = _upload(lab, lot, "payment", raw)
        if index and result.status_code in {400, 409, 422}:
            continue
        assert result.status_code == 200
        decision = _confirm(lab, lot, result.json()["id"], "REF-NEW-1234",
                            association="Confirmed on original collection note.")
        if index and decision.status_code in {400, 409, 422}:
            continue
        assert decision.status_code == 200
        book = state(lab, "outcomes", lot["case_id"])["data"]["book"]
        if book["metrics"]["paid_aed"] == 822.66 and not book["issues"]:
            counted.append(lot["case_id"])
    assert counted == [lots[0]["case_id"]]


def _multi_lot(client, count=2):
    act(client, "studio", "portfolio")
    page = state(client, "products")
    start = date.fromisoformat(page["day"])
    return [_from_passport(client, page["passports"][0], start + timedelta(days=6+i), f"FICT-SPLIT-{i}")
            for i in range(count)]


def _payment(client, lot, text, *, occurrence=0, ref="REF-ALPINE-3005", amount="822.66", **details):
    data = text.encode("utf-8")
    uploaded = _upload(client, lot, "payment", data)
    assert uploaded.is_success, uploaded.text[:120]
    key = uploaded.json()["id"]
    source = client.get(URL + f"outcomes/{lot['case_id']}/files/{key}").json()
    lines = [idx for idx, row in enumerate(source["pages"][0].splitlines(), 1)
             if "paid" in row.casefold() or "المدفوع" in row]
    chosen = {"paid_aed": {"value": amount, "page": 1, "line": lines[occurrence]}}
    response = _confirm(client, lot, key, ref, chosen, association="Matched to original consolidated payment slip.",
                        **details)
    return response, key


@pytest.mark.parametrize("copy", [
    "Reference: REF-ALPINE-3005\r\nNet duty paid: AED 822.66",
    "Reference: REF-ALPINE-3005\n\nNet duty paid: AED 822.66",
    "Bank duplicate\nReference: REF-ALPINE-3005\nDuty paid: 822.6600 AED",
])
def test_reexported_payment_does_not_count_for_another_lot(lab, copy):
    first, second = _multi_lot(lab)
    original = "Reference: REF-ALPINE-3005\nNet duty paid: AED 822.66"
    ok, _ = _payment(lab, first, original)
    assert ok.is_success
    blocked, _ = _payment(lab, second, copy)
    assert blocked.status_code in {400, 409, 422}
    assert "another shipment" in blocked.text
    assert first["case_id"] not in blocked.text
    assert state(lab, "outcomes", second["case_id"])["data"]["book"]["metrics"]["paid_aed"] is None


def test_two_equal_monetary_lines_remain_individually_allocatable(lab):
    first, second, third = _multi_lot(lab, 3)
    source = "Reference: REF-ALPINE-3005\nNet duty paid: AED 822.66\nNet duty paid: AED 822.66"
    revised = "Bank duplicate\r\n" + source.replace("\n", "\r\n\r\n")
    ok, _ = _payment(lab, first, source, occurrence=0)
    split, _ = _payment(lab, second, revised, occurrence=1)
    assert ok.is_success and split.is_success
    reused, _ = _payment(lab, third, source, occurrence=1)
    assert not reused.is_success
    for lot in (first, second):
        book = state(lab, "outcomes", lot["case_id"])["data"]["book"]
        assert not book["issues"] and book["metrics"]["paid_aed"] == 822.66


def test_foreign_payment_identity_precedes_exchange_rate_conversion(lab):
    first, second = _multi_lot(lab)
    body = "Reference: REF-ALPINE-3005\nNet duty paid: USD 822.66"
    # Use the exercise date. A yearless December rate would be in the future each January.
    issued = state(lab, "outcomes", first["case_id"])["day"]
    source = {"currency": "USD", "rate_source": f"Demo bank {issued}"}
    answer, receipt = _payment(lab, first, body, rate="3.66", **source)
    assert answer.is_success
    act(lab, "outcomes", "dispute", {"id": receipt, "confirm": True, "note": "Verify this bank reference."},
        key=first["case_id"])
    duplicate, duplicate_id = _payment(lab, second, body + "\nDuplicate", rate="3.67", **source)
    assert duplicate.status_code in {400, 409, 422}
    act(lab, "outcomes", "withdraw", {"id": receipt, "confirm": True, "note": "Originally assigned to wrong lot."},
        key=first["case_id"])
    approval = _confirm(lab, second, duplicate_id, "REF-ALPINE-3005",
                        {"paid_aed": {"page": 1, "line": 2, "value": "822.66"}},
                        association="Corrected the allocation against the original.", rate="3.67", **source)
    assert approval.is_success
    value = state(lab, "outcomes", second["case_id"])["data"]["book"]["metrics"]["paid_aed"]
    assert value == float((Decimal("822.66") * Decimal("3.67")).quantize(Decimal("0.01")))


def test_same_reference_and_value_are_independent_across_owners(lab):
    other = TestClient(app)
    session(other, "demo")
    source = "Reference: REF-ALPINE-3005\nNet duty paid: AED 822.66"
    for client in (lab, other):
        lot, = _multi_lot(client, 1)
        response, _ = _payment(client, lot, source)
        assert response.is_success
        assert state(client, "outcomes", lot["case_id"])["data"]["book"]["metrics"]["paid_aed"] == 822.66


def test_legacy_duplicate_is_held_across_views_until_one_allocation_is_withdrawn(lab, monkeypatch):
    first = _post_shipment(lab, "signed")
    key = first["case_id"]
    act(lab, "outcomes", "exercise", key=key)
    ledger = state(lab, "outcomes", key)["data"]
    book = ledger["book"]
    assert book["closed"] and book["supplier"]
    decision = next(r["decision"] for r in ledger["receipts"] if r["kind"] == "payment")
    reference = decision["reference"]
    sid = book["supplier"]["supplier_id"]
    with transaction() as db:
        owner = db.execute("SELECT owner FROM ob_cases WHERE id=?", (key,)).fetchone()[0]
    assert len(outcomes.supplier_record(owner, sid)) == 1
    other = act(lab, "studio", "shipment")["case_id"]
    lot = state(lab, "outcomes", other)["case"]
    # Simulate a decision accepted by the former byte-only check. All later
    # reads, archival checks and withdrawal use the ordinary application.
    with monkeypatch.context() as previous:
        previous.setattr(outcomes.proof, "unused", lambda *args: None)
        response, duplicate = _payment(lab, lot, f"Reference: {reference}\nNet duty paid: AED 0.00",
                                       ref=reference, amount="0", issued=decision["issued"])
    assert response.status_code == 200 and response.json()["status"] == "disputed"
    for case_id in (key, other):
        data = state(lab, "outcomes", case_id)["data"]
        current = data["book"]
        assert current["integrity"] == "allocation" and current["issues"][0]["key"] == "allocation"
        assert data["receipts"] and not current["supplier"] and not current["closed"]
        assert not current["duty_supported"] and not current["purchase_supported"]
        assert all(value is None for value in current["metrics"].values())
        assert data["impact"][0]["closed"] == 0
        assert data["impact"][0]["confirmed_totals"]["net_combined_aed"] is None
        trail = lab.get(URL + f"outcomes/{case_id}/books/{current['version']}").json()
        assert trail["latest"] and trail["result"]["integrity"] == "allocation"
        assert trail["result"]["metrics"]["paid_aed"] is None
    assert not outcomes.supplier_record(owner, sid)
    entry = state(lab, "products", key)["passports"][0]["outcomes"][0]
    assert not entry["closed"] and entry["metrics"]["net_combined_aed"] is None
    act(lab, "outcomes", "withdraw", {"id": duplicate, "confirm": True, "note": "Allocated to incorrect lot."},
        key=other)
    restored = state(lab, "outcomes", key)["data"]
    assert restored["book"]["closed"] and restored["book"]["digest"] == book["digest"]
    assert restored["impact"][0]["closed"] == 1
    assert len(outcomes.supplier_record(owner, sid)) == 1


def test_equal_reference_and_amount_on_distinct_printed_dates_do_not_collide(lab):
    first, second = _multi_lot(lab)
    today = date.fromisoformat(state(lab)["day"])
    for offset, lot in enumerate((first, second)):
        issue_date = (today - timedelta(days=offset)).isoformat()
        source = f"Reference: REF-ALPINE-3005\nIssued: {issue_date}\nNet duty paid: AED 822.66"
        accepted, _ = _payment(lab, lot, source, issued=issue_date)
        assert accepted.is_success
    for lot in (first, second):
        assert state(lab, "outcomes", lot["case_id"])["data"]["book"]["metrics"]["paid_aed"] == 822.66


# Independent paper exercise. Each item represents a different document issued
# for the same lot. All names and figures below were invented for these tests.
DOCUMENTS = {
    "certificate": "Certificate issued: Yes",
    "export": "Shipment dispatched: Yes",
    "import": "Preference claimed: Yes\nDeclared customs value: AED 733000",
    "assessment": "Assessed customs value: AED 733000\nDuty assessed: AED 7500\nPreference granted: Yes",
    "payment": "Net duty paid: AED 7500",
    "broker": "Identical entry value: AED 733000\nDuty without preference: AED 12800",
    "supplier": ("Final line cost: AED 125000\nUAE purchases for this line: AED 65000\n"
                 "Delivery lead days: 9 days\nSupplier documents complete: Yes"),
    "invoice": "Net invoice amount: AED 700000",
    "production": "Total production cost: AED 655000.05",
    "freight": "Actual freight: AED 1990.44\nActual insurance: AED 300.56\nSeller transport share: AED 900",
    "buyer": "Buyer confirmed price: AED 700000\nOther buyer costs: AED 1200",
    "settlement": "Price settled: AED 700000\nOther seller costs: AED 800.77\nSeller duty share: AED 2500",
    "baseline": ("Alternative selling price: AED 695000\nAlternative seller costs ex duty: AED 650000.33\n"
                 "Alternative buyer extras ex duty: AED 10300\nAlternative customs value: AED 725000\n"
                 "Alternative payable duty: AED 19500\nAlternative seller duty share: AED 500\n"
                 "Alternative line cost: AED 121000\nAlternative UAE purchases for this line: AED 22000"),
}


def _post_documents(client, case, documents):
    posted = {}
    lot = case["shipment"]["shipment_id"]
    for kind, lines in documents.items():
        ref = f"FICT-{lot}-{kind.upper()}"
        raw = f"Reference: {ref}\nShipment: {lot}\n{lines}".encode()
        receipt = _upload(client, case, kind, raw)
        assert receipt.status_code == 200, (kind, receipt.text[:180])
        identifier = receipt.json()["id"]
        response = _confirm(client, case, identifier, ref)
        assert response.status_code == 200, (kind, response.text[:180])
        posted[kind] = (identifier, raw)
    return posted


def _post_shipment(client, stage="signed"):
    key = act(client, "studio", stage)["case_id"]
    page = state(client, key=key)
    due = date.fromisoformat(page["case"]["ship_by"])
    offset = (due-date.fromisoformat(page["day"])).days + 2
    if offset > 0:
        act(client, "studio", "advance", {"hours": offset * 24, "confirm": True})
    return state(client, key=key)["case"]


def test_custom_receipts_margin_loss_importer_gain_and_sourcing_delta(lab):
    case = _post_shipment(lab)
    key = case["case_id"]
    posted = _post_documents(lab, case, DOCUMENTS)
    result = state(lab, "outcomes", key)["data"]
    book = result["book"]
    assert book["status"] == "reconciled" and book["closed"] and len(book["evidence"]) == 13
    assert book["duty_supported"] and book["purchase_supported"]
    assert not (book["missing"] or book["pending"] or book["issues"])
    # Independent reconstruction in fils. Opposing invoice cashflows and duty
    # shares must cancel out of the combined change, even with partial incidence.
    current_profit = 70000000 - 65500005 - 80077 - 90000 - 250000
    previous_profit = 69500000 - 65000033 - 50000
    landed = 70000000 + 199044 + 30056 - 90000 + 120000 + 750000 - 250000
    previous_landed = 69500000 + 1030000 + 1950000 - 50000
    combined = ((65000033 + 1030000 + 1950000)
                - (65500005 + 80077 + 199044 + 30056 + 120000 + 750000))
    assert current_profit - previous_profit < 0 < combined < previous_landed - landed
    assert combined == (current_profit - previous_profit) + (previous_landed - landed)
    expected = {
        "assessed_aed": 750000, "paid_aed": 750000, "declared_aed": 73300000,
        "actual_exporter_margin_aed": current_profit, "alternative_margin_aed": previous_profit,
        "exporter_delta_aed": current_profit - previous_profit, "buyer_landed_aed": landed,
        "importer_delta_aed": previous_landed - landed, "net_combined_aed": combined,
        "additional_sourcing_aed": 12500000 - 12100000,
        "additional_uae_procurement_aed": 6500000 - 2200000,
        "documented_duty_reduction_aed": 1280000 - 750000,
        "commercial_duty_difference_aed": 1950000 - 750000,
    }
    summary = result["impact"][0]
    assert summary["count"] == summary["closed"] == summary["converted"] == 1
    assert summary["demo"] and summary["rows"][0]["book"] == book["digest"]
    for name, fils in expected.items():
        assert Decimal(str(book["metrics"][name])) * 100 == fils, name
        if name in summary["confirmed_totals"]:
            assert Decimal(str(summary["confirmed_totals"][name])) * 100 == fils, name
    sources = dict(posted.values())
    assert set(book["evidence"]) == set(sources)
    for anchors in book["links"].values():
        for anchor in anchors:
            raw = sources[anchor["id"]]
            assert anchor["hash"] == sha256(raw).hexdigest()
            assert anchor["page"] == 1 and 3 <= anchor["line"] <= len(raw.splitlines())
    assert book["supplier"]["supplier_id"] == case["selected_supplier_id"]
    assert book["supplier"]["invoiced_aed"] == 125000 and book["supplier"]["lead_days"] == 9
    assert book["supplier"]["difference_aed"] == 125000 - case["latest_quote"]["quoted_price_aed"]
    with transaction() as db:
        owner = db.execute("SELECT owner FROM ob_cases WHERE id=?", (key,)).fetchone()[0]
    performance = outcomes.supplier_record(owner, book["supplier"]["supplier_id"])
    assert len(performance) == 1 and performance[0]["invoiced_aed"] == 125000
    original = state(lab, "products", key)["passports"][0]
    assert original["outcomes"][0]["book"] == book["digest"]
    assert original["outcomes"][0]["metrics"]["net_combined_aed"] == combined / 100
    assert state(lab, key=key)["case"]["seal_hash"] == case["seal_hash"]


def test_new_passport_includes_existing_shipment_result_and_preserves_replacement(lab):
    case = _post_shipment(lab, "shipment")
    key = case["case_id"]
    posted = _post_documents(lab, case, DOCUMENTS)
    prior = state(lab, "outcomes", key)["data"]["book"]
    assert prior["closed"] and prior["metrics"]["net_combined_aed"] == 13008.51
    new = act(lab, "products", "create", {"sku": "FICT-AFTER-SHIPMENT", "confirmed": True}, key=key)
    passport = state(lab, "products", key)["passports"][0]
    assert passport["id"] == new["product"] and passport["cases"][0]["case_id"] == key
    assert [o["book"] for o in passport["outcomes"]] == [prior["digest"]]
    act(lab, "outcomes", "dispute", {"id": posted["payment"][0], "confirm": True,
                                      "note": "Investigate possible duplicate in payment file."}, key=key)
    after = state(lab, "products", key)["passports"][0]
    assert len(after["outcomes"]) == 1
    assert after["outcomes"][0]["status"] == "disputed" and not after["outcomes"][0]["closed"]
    assert after["history"][-1]["digest"] == passport["digest"]


def test_chat_answers_requested_private_actual_instead_of_other_totals(lab):
    key = act(lab, "studio", "signed")["case_id"]
    act(lab, "outcomes", "exercise")
    act(lab, "outcomes", "correction")
    before = state(lab, "outcomes", key)["data"]["book"]
    assert before["closed"] and before["metrics"]["paid_aed"] == 1650
    # Exercise invoice AED 675,000. Exporter costs 623,350+850, zero duty share.
    # Buyer gains 144,760 less the invoice uplift 25,000 and actual duty 1,650.
    requested = [
        ("How much duty did we actually pay?", "en", "1,650"),
        ("الرسوم المدفوعة", "ar", "1,650"),
        ("What was our actual exporter margin?", "en", "50,800"),
        ("How much money did the importer actually save?", "en", "118,110"),
    ]
    absent = []
    for question, language, figure in requested:
        answer = talk(lab, question)["messages"][-1]
        assert answer["read_only"]
        text = answer[language].translate(str.maketrans("٠١٢٣٤٥٦٧٨٩٬", "0123456789,"))
        if figure.replace(",", "") not in text.replace(",", ""):
            absent.append((question, figure))
    assert state(lab, "outcomes", key)["data"]["book"]["digest"] == before["digest"]
    assert not absent, absent


def test_introduction_consent_scoped_to_requesting_coordinator(monkeypatch):
    participants, guest, research, first = _assemble_private(monkeypatch)
    panel = _brief(guest, first)["groups"][0]
    assert panel["id"] != _brief(guest, research)["groups"][0]["id"]
    request = {"panel": panel["id"], "lead": panel["leads"][0]["id"], "intent": "ask", "confirm": True}
    assert guest.post(INTRO, headers=first, json=request).json() == {"accepted": True, "sent": False}
    identity = state(participants[0], "intelligence")["data"]["invitations"][0]["id"]
    answer = {"id": identity, "decision": "approve", "confirm": True,
              "contact": "Fictional desk", "mailbox": "fictional@example.test"}
    act(participants[0], "intelligence", "answer", answer)
    assert answer["mailbox"] in json.dumps(_brief(guest, first))
    with transaction(write=True) as db:
        second = _role(db, "introductions")
    another = _brief(guest, second)
    assert answer["mailbox"] not in json.dumps(another)
    if another["groups"]:
        other_id = another["groups"][0]["id"]
        assert other_id != panel["id"]
        denied = guest.post(INTRO, headers=second, json={**request, "panel": other_id, "intent": "close"})
        assert denied.status_code in {403, 404, 409}
    assert answer["mailbox"] in json.dumps(_brief(guest, first))
    assert guest.post("/api/industry/end", headers=first, json={}).status_code == 200
    assert guest.get(BRIEF, headers=first).status_code == 403


def _lot_facts(ref, day, made=True, originals=True, amount=975100.40):
    from base64 import b64encode
    def cite(reference,line):
        excerpt=f"Shipment: {ref}\nReference: {reference}\nDate: {day}\n{line}"
        detail=dict(issuer="Imaginary sample maker",reference=reference,issued_on=str(day),excerpt=excerpt)
        if originals:
            raw=f"Imaginary sample maker\n{excerpt}\n".encode()
            detail["original"]=dict(name=reference+".txt",page=1,content=b64encode(raw).decode())
        return detail
    return dict(shipment_id=ref,as_of=str(day),confirmed=True,customs_value_aed=amount,
                confirmed_final_manufacture_uae=made,assumed_surcharge_pct=0,
                valuation=cite("VAL-LOT-20",f"Customs value: AED {amount:,.2f}"),
                production=cite("PO-LOT-18","Final manufacture in UAE: "+("Yes" if made else "No")))


def _lot_plan(lab, *, overseas=False, facts=True):
    act(lab, "studio", "portfolio")
    s = state(lab, "products")
    p = s["passports"][0]
    today = date.fromisoformat(s["day"])
    body = dict(product=p["id"], version=p["version"], due=str(today + timedelta(days=15)),
                shipment_id="FICT-LOT-082", confirmed=True, market="UAE-AU" if overseas else "UAE-IN",
                hs="33049900" if overseas else "33049990")
    if facts:
        body["facts"] = _lot_facts(body["shipment_id"], today)
    return p, today, body


def _lot_link(client, product, key):
    p = next(item for item in state(client, "products", key)["passports"] if item["id"] == product["id"])
    return p, next(item for item in p["cases"] if item["case_id"] == key)


# Previously the Australian lot qualified on the Indian declarations alone.
# The transaction's customs value and production evidence do not prove origin
# under the new agreement. Fresh declarations are tested in test_product_boundaries.
@pytest.mark.parametrize("overseas,decision", [(False, "DOES_NOT_QUALIFY"), (True, "HOLD_MISSING_ORIGIN_FACTS")])
def test_fresh_sources_stay_on_their_lot_through_receipt_and_withdrawal(lab, overseas, decision):
    from base64 import b64decode
    p, _, req = _lot_plan(lab, overseas=overseas)
    key = act(lab, "products", "start", req)["case_id"]
    lot = state(lab, "products", key)["case"]
    s = lot["original_shipment"]
    assert not s["supporting_docs"] and s["confirmed_final_manufacture_uae"] is True
    assert s["customs_value_aed"] == 975100.4 and s["assumed_surcharge_pct"] == 0
    assert not lot["seal_hash"] and not lot["approved_recipients"] and not lot["latest_quote"]
    assert lot["verdict"]["status"] == decision
    if overseas:
        assert all(not line["origin_verified"] for line in s["bom_lines"])
        assert lot["verdict"]["duty_at_stake_per_shipment_aed"] is None
        assert lot["verdict"]["economics"].get("buyer_gross_aed") is None
    if not overseas:
        assert lot["target_line_id"] == "BOM-04" and lot["state"] == "AWAITING_OUTREACH_APPROVAL"
    original, link = _lot_link(lab, p, key)
    for kind in ("valuation", "production"):
        meta = link["facts"][kind]
        raw = b64decode(req["facts"][kind]["original"]["content"])
        assert meta["original"]["sha256"] == sha256(raw).hexdigest()
        assert "content" not in meta["original"]
        detail = dict(case_id=key, product=p["id"], kind=kind, digest=link["facts"]["digest"])
        downloaded = act(lab, "products", "lot_source", detail, key=key)
        assert b64decode(downloaded["content"]) == raw
        other = TestClient(app)
        session(other, "demo")
        act(other, "products", "lot_source", detail, code=400)
        assert "VAL-LOT-20" not in json.dumps(lab.get("/api/cases/chat/state").json())
    assert original["digest"] == p["digest"] and link["market"] == req["market"]
    posted = _post_documents(lab, lot, {"payment": "Net duty paid: AED 822.66"})
    original, link = _lot_link(lab, p, key)
    for field in ("version", "digest", "shipment", "verdict", "opportunity", "case_id", "history"):
        assert original[field] == p[field], field
    result = next(o for o in original["outcomes"] if o["case_id"] == key)
    assert result["market"] == req["market"] and result["hs"] == req["hs"]
    assert result["shipment_id"] == req["shipment_id"] and result["product_version"] == 1
    asserted = state(lab, "outcomes", key)["data"]["book"]
    assert asserted["metrics"]["paid_aed"] == 822.66
    for action in ("dispute", "withdraw"):
        act(lab, "outcomes", action, {"id": posted["payment"][0], "confirm": True,
                                    "note": "Receipt belongs to another shipment."}, key=key)
        later, link = _lot_link(lab, p, key)
        assert later["digest"] == p["digest"] and link["facts"]["basis"] == p["digest"]
        item = next(o for o in later["outcomes"] if o["case_id"] == key)
        assert item["book"] != result["book"] and not item["closed"]
        assert state(lab, "outcomes", key)["data"]["book"]["metrics"]["paid_aed"] is None
    archived = lab.get(URL+f"outcomes/{key}/books/{result['version']}")
    assert archived.status_code == 200 and "822.66" in archived.text


@pytest.mark.parametrize("lang", ["en", "ar"])
def test_held_whatsapp_lot_takes_first_confirmation_once_with_original_window(lab, lang):
    p, today, _ = _lot_plan(lab)
    discover = talk(lab, "passport DF50" if lang=="en" else "جواز DF50")
    assert discover["messages"][-1]["passport_id"] == p["id"]
    held = talk(lab, "Use passport DF50 12 days" if lang=="en" else "استخدم جواز DF50 ١٢ يوم")
    key = held["active"]
    assert held["messages"][-1]["held_lot"] == key
    page = state(lab, "products", key)
    pending = page["data"]["pending_lot"]
    initial = page["case"]
    assert initial["state"] == "ESCALATED" and initial["verdict"]["status"] == "HOLD_EVIDENCE"
    assert pending == dict(case_id=key, product=p["id"], version=p["version"])
    shipment = initial["shipment"]
    assert shipment["customs_value_aed"] is None and shipment["confirmed_final_manufacture_uae"] is None
    assert not initial["target_line_id"] and not initial["approved_recipients"]
    act(lab, "studio", "advance", {"hours": 49, "confirm": True}, key=key)
    stale = {**pending, "facts": _lot_facts(shipment["shipment_id"], today)}
    act(lab, "products", "supplement", stale, key=key, code=400)
    fresh_day = state(lab, "products", key)["day"]
    facts = _lot_facts(shipment["shipment_id"], fresh_day, originals=False)
    if lang=="ar":
        for kind, text in (("valuation", "القيمة الجمركية = ٩٧٥٬١٠٠٫٤٠ درهم"),
                           ("production", "التصنيع النهائي في الإمارات = نعم")):
            quote = facts[kind]
            quote["excerpt"] = (f"الشحنة · {shipment['shipment_id']}\nالمرجع · {quote['reference']}\n"
                                f"التاريخ · {fresh_day}\n{text}")
    submission = {**pending, "facts": facts}
    act(lab, "products", "supplement", submission, key=key)
    refreshed = state(lab, "products", key)
    updated = refreshed["case"]
    assert refreshed["data"]["pending_lot"] is None and updated["case_id"] == key
    assert updated["deliver_by"] == initial["deliver_by"] and updated["ship_by"] == initial["ship_by"]
    assert updated["initial_verdict"]["screening_date"] == fresh_day
    assert updated["verdict"]["status"] == "DOES_NOT_QUALIFY" and updated["target_line_id"] == "BOM-04"
    assert updated["state"] == "AWAITING_OUTREACH_APPROVAL" and not updated["approved_recipients"]
    assert updated["events"][:2] == initial["events"]
    assert not any(m.get("held_lot") for m in lab.get("/api/cases/chat/state").json()["messages"])
    act(lab, "products", "supplement", submission, key=key, code=400)
    stored, link = _lot_link(lab, p, key)
    assert stored["version"] == 1 and link["facts"]["valuation"]["original"] is None
    act(lab, "products", "delete", {"product": p["id"], "confirm_sku": p["sku"]}, key=key)
    assert not any(m.get("passport_id") == p["id"] for m in lab.get("/api/cases/chat/state").json()["messages"])


def test_planning_sources_reject_unrelated_lots_stale_facts_mismatches_and_hidden_conflicts(lab):
    from base64 import b64encode, b64decode
    p, today, req = _lot_plan(lab)
    before = state(lab, "products")
    previous = req["facts"]["valuation"]["original"]
    raw = b64decode(previous["content"])
    altered = [
        ("facts", "confirmed", False),
        ("facts", "shipment_id", "FICT-LOT-082-B"),
        ("facts", "as_of", str(today-timedelta(days=1))),
        ("facts", "customs_value_aed", 975100.49),
        ("facts", "confirmed_final_manufacture_uae", False),
        ("valuation", "reference", "VAL-LOT-2"),
        ("valuation", "issued_on", str(today+timedelta(days=1))),
        ("valuation", "issuer", "  "),
        ("valuation", "excerpt", req["facts"]["valuation"]["excerpt"].replace("082", "082.1")),
        ("valuation", "original", {**previous, "page": 2}),
        ("production", "original", previous),
    ]
    for bad_line in (b"Customs value: AED 2000", b"Shipment: FICT-OTHER", b"Final manufacture in UAE: No"):
        altered.append(("valuation", "original", {**previous, "content": b64encode(raw+bad_line).decode()}))
    for target, field, value in altered:
        inputs = deepcopy(req)
        node = inputs["facts"] if target == "facts" else inputs["facts"][target]
        node[field] = value
        response = lab.post(URL+"action", json=event(before, "start", inputs))
        assert response.status_code == 400, (target, field, response.text[:80])
    after = state(lab, "products")
    assert after["session"]["revision"] == before["session"]["revision"]
    assert after["passports"][0]["cases"] == p["cases"]
    req["facts"] = _lot_facts(req["shipment_id"], today, made=False)
    lot = act(lab, "products", "start", req)["case_id"]
    no_made = state(lab, "products", lot)["case"]
    assert no_made["verdict"]["status"] == "HOLD_EVIDENCE" and not no_made["target_line_id"]
    assert no_made["shipment"]["confirmed_final_manufacture_uae"] is False


def test_future_product_changes_keep_late_observations_on_their_own_lot(lab):
    p, today, req = _lot_plan(lab, overseas=True)
    key = act(lab, "products", "start", req)["case_id"]
    lot = state(lab, "products", key)["case"]
    future = revision(p, (today+timedelta(days=2)).isoformat())
    future["description"] = "Revised filling line"
    revised = act(lab, "products", "revise", future, key=key)
    assert revised["version"] == 2
    _post_documents(lab, lot, {"payment": "Net duty paid: AED 222.66"})
    on_day, _ = _lot_link(lab, p, key)
    assert on_day["version"] == 1 and on_day["latest"] == 2 and on_day["digest"] == p["digest"]
    act(lab, "studio", "advance", {"hours": 49, "confirm": True}, key=key)
    edition, link = _lot_link(lab, p, key)
    assert edition["digest"] == revised["digest"] and edition["description"] == future["description"]
    assert edition["shipment"]["destination_corridor"] == "UAE-IN"
    assert link["market"] == "UAE-AU" and link["version"] == 1
    assert any(o["case_id"] == key and o["product_version"] == 1 for o in edition["outcomes"])
    act(lab, "products", "capture", {"confirmed": True}, key=key, code=400)


def test_manual_adoption_does_not_copy_another_lots_receipts(lab):
    p, _, req = _lot_plan(lab, overseas=True)
    prior = state(lab, "products", p["case_id"])["case"]
    _post_documents(lab, prior, {"payment": "Net duty paid: AED 432.21"})
    reviewed = state(lab, "products", p["case_id"])["passports"][0]
    assert reviewed["version"] == 2 and reviewed["outcome"]["case_id"] == prior["case_id"]
    assert reviewed["shipment"] == p["shipment"] and reviewed["verdict"] == p["verdict"]
    req["version"] = reviewed["version"]
    key = act(lab, "products", "start", req)["case_id"]
    adopted = act(lab, "products", "capture", {"confirmed": True}, key=key)
    updated, link = _lot_link(lab, p, key)
    assert updated["case_id"] == key and updated["version"] == adopted["version"] == 3
    assert updated["shipment"]["destination_corridor"] == "UAE-AU" and not updated.get("outcome")
    assert {o["case_id"] for o in updated["outcomes"]} == {prior["case_id"]}
    assert link["version"] == 3 and link["facts"]["edition"] == 2


def _study_choice(client, item, key, *, actuals=False, referrals=False, confirmed=False):
    data = state(client, "intelligence", key)["data"]
    request = _study_fields(data, actuals=actuals, contact=referrals, confirmed=confirmed)
    request["source"] = item["source"]
    result = act(client, "intelligence", "preview", request, key=key)
    return {**request, "receipt": result["receipt"], "consent": True}, result["fields"]


def test_two_closed_lots_share_one_plan_with_independent_permissions(lab):
    product, today, fields = _lot_plan(lab)
    keys = []
    for n in range(2):
        body = {**fields, "shipment_id": f"FICT-LOT-STUDY-{n}"}
        body["facts"] = _lot_facts(body["shipment_id"], today, originals=False, amount=950000 + n*10000)
        for kind in ("production", "valuation"):
            src = body["facts"][kind]
            name = src["reference"]+str(n)
            src["excerpt"] = src["excerpt"].replace(src["reference"], name)
            src["reference"] = name
        keys.append(act(lab, "products", "start", body)["case_id"])
    act(lab, "studio", "advance", {"hours": 24*17, "confirm": True}, key=keys[0])
    payments = {}
    for key in keys:
        case = state(lab, "products", key)["case"]
        payments[key] = _post_documents(lab, case, DOCUMENTS)["payment"][0]
    data = state(lab, "intelligence", keys[0])["data"]
    sourced = [x for x in data["options"] if x["linked"]]
    assert len(sourced)==2 and {x["lot"] for x in sourced} == set(keys)
    assert not data["current"]
    by_key = {x["lot"]: x for x in sourced}
    for n, key in enumerate(keys):
        opt = by_key[key]
        assert opt["lot_version"] == opt["version"] == product["version"] == 1
        assert opt["component"] == "PET-50ML" and opt["line"] == "BOM-04"
        assert opt["preview"]["estimate"] == 190000 + n*2000
        for projection in (opt["preview"], opt["with_outcome"]):
            assert projection["annual"] == 18000*8
        assert opt["preview"]["documented"] is False
        assert opt["with_outcome"]["uae_change"] == 65000-22000
        assert opt["with_outcome"]["relief"] == 12800-7500
    first, second = keys
    demand, preview = _study_choice(lab, by_key[first], first)
    real, realised = _study_choice(lab, by_key[second], second, actuals=True, confirmed=True)
    assert preview["confirmed"] is False and preview["documented"] is False
    assert preview["relief"] is None and preview["uae_change"] is None
    assert realised["documented"] is True and realised["confirmed"] is True
    for public in (preview, realised):
        structured = json.dumps(public)
        assert not any(value in structured for value in ("FICT-", "BOM-", "VAL-LOT", "WO-", product["id"], *keys))
    act(lab, "intelligence", "consent", {**demand, "source": real["source"]}, key=first, code=403)
    act(lab, "intelligence", "consent", demand, key=first)
    act(lab, "intelligence", "consent", real, key=second, code=403)
    with transaction() as db:
        assert db.execute("SELECT count(*) FROM ob_contributions WHERE seed=0").fetchone()[0] == 1
    # A reviewed outcome amendment cannot withdraw an unrelated demand-only choice.
    act(lab, "outcomes", "dispute", {"id":payments[first],"confirm":True,
                                      "note":"Check first payment allocation."}, key=first)
    active = state(lab, "intelligence", first)["data"]["current"]
    assert active["fields"] == preview and not active["basis"] and not active["held"]
    assert active["reference"] == by_key[first]["reference"] and not active["referrals"]
    act(lab, "intelligence", "withdraw", key=first)
    act(lab, "intelligence", "consent", real, key=second)
    active = state(lab, "intelligence", second)["data"]["current"]
    assert active["fields"] == realised and not active["held"] and not active["referrals"]
    assert active["basis"] == by_key[second]["basis"] and active["reference"] == by_key[second]["reference"]
    # This consent did include this book. The new dispute ends its use.
    act(lab, "outcomes", "dispute", {"id": payments[second], "confirm": True,
                                    "note": "Check second payment allocation."}, key=second)
    after = state(lab, "intelligence", second)["data"]
    assert not after["current"] and not any(x["linked"] for x in after["options"])


def test_changed_product_suspends_group_at_effective_date_and_does_not_revive(monkeypatch):
    from cepa import business_clock
    participants, guest, research, referrals = _assemble_private(monkeypatch)
    owner = participants[0]
    product = state(owner, "products")["passports"][0]
    page = state(owner, "products")
    today = date.fromisoformat(page["day"])
    request = revision(product, str(today+timedelta(days=1)))
    request["shipment"]["annual_shipments"] += 1
    act(owner, "products", "revise", request)
    assert state(owner, "intelligence")["data"]["current"]["protected"]
    report = _brief(guest, research)
    assert len(report["groups"]) == len(_brief(guest, referrals)["groups"]) == 1
    # Both views are read on the private organisation's business date, including
    # a role request that has no case or active exporter session of its own.
    instant = business_clock.now()
    monkeypatch.setattr(business_clock,"now",lambda owner=None: instant+timedelta(days=2))
    held = state(owner, "intelligence")["data"]
    assert held["current"]["held"] and not held["current"]["fields"] and not held["invitations"]
    assert owner.post("/api/cases/chat/focus",json={"case_id":product["case_id"]}).is_success
    assert "on hold" in talk(owner, "Shared demand")["messages"][-1]["en"]
    assert not _brief(guest, research)["groups"] and not _brief(guest, referrals)["groups"]
    changed = state(owner,"products")["passports"][0]
    revert = revision(changed, state(owner)["day"])
    revert["shipment"]["annual_shipments"] = product["shipment"]["annual_shipments"]
    act(owner,"products","revise",revert)
    assert state(owner, "intelligence")["data"]["current"]["held"]
    assert not _brief(guest,research)["groups"]
    with transaction(write=True) as db:
        assert not industry.assemble(db,industry.PUBLIC)


def test_unedited_plan_survives_its_own_receipt_but_a_volume_change_stops_it(lab):
    p, _, _ = _lot_plan(lab)
    key = p["case_id"]
    data = state(lab,"intelligence",key)["data"]
    option = next(x for x in data["options"] if x["lot"] == key and x["line"] == "BOM-04")
    choice, approved = _study_choice(lab,option,key)
    act(lab,"intelligence","consent",choice,key=key)
    _post_documents(lab,state(lab,"products",key)["case"],{"payment":"Net duty paid: AED 211.94"})
    current = state(lab,"intelligence",key)["data"]["current"]
    assert current["fields"] == approved and not current["held"]
    amended = state(lab,"products",key)["passports"][0]
    assert amended["version"] > p["version"]
    proposal = revision(amended,state(lab)["day"])
    proposal["components"]["BOM-04"]["quantity"] += 250
    act(lab,"products","revise",proposal,key=key)
    assert state(lab,"intelligence",key)["data"]["current"]["held"]


@pytest.mark.parametrize("n,parent,child,visible", [
    (10,5,5,False), (13,8,5,False), (14,10,5,False), (15,10,5,True),
    (15,10,6,False), (17,12,4,False), (18,12,6,True), (20,20,9,False),
])
def test_nested_members_and_counterexamples_both_need_protection(n,parent,child,visible):
    rows = [dict(annual=125000, area="south", frequency="monthly", corridor="UAE-IN",
                 shortfall=i<parent, blocked=i<child, documented=i<parent, unrealised=i<child,
                 estimate=20000, uae_change=8000, relief=7000) for i in range(n)]
    bands = industry.summarize("PET-50ML",rows)
    for key in ("unrealised","blocked"):
        assert (key in bands["signals"]) is visible
        if visible:
            assert bands["signals"][key] == [5,9]


def test_two_nonoverlapping_releases_cannot_be_filtered_or_recombined(lab):
    from cepa import industry_lab
    p, today, _ = _lot_plan(lab)
    sample = [x for k, _, x in industry_lab.population(today,1) if k=="PET-50ML"]
    assert len(sample) == 18 and sum(x["documented"] for x in sample) == 12
    assert sum(x["unrealised"] for x in sample) == 6
    assert sum(x["shortfall"] for x in sample) == 12 and sum(x["blocked"] for x in sample) == 6
    assert all(not x["blocked"] or x["shortfall"] for x in sample)
    act(lab,"intelligence","create")
    guest = TestClient(app)
    key = act(lab,"intelligence","role",{"role":"research","confirm":True})["key"]
    audience = {"Authorization":"Bearer "+key}
    first = next(x for x in _brief(guest,audience)["groups"] if x["component"]=="PET-50ML")
    for key in ("unrealised","blocked"):
        assert first["bands"]["signals"][key] == [5,9]
    # Subsequent participation creates a disjoint group, never a rolling delta.
    assert _approve_study(lab).status_code == 200
    act(lab,"intelligence","create")
    groups = [x for x in _brief(guest,audience)["groups"] if x["component"]=="PET-50ML"]
    assert len(groups)==2 and first in groups
    with transaction() as db:
        rows=db.execute("""SELECT c.entity,count(*) FROM ob_contributions c
                           JOIN ob_panel_members m ON c.id=m.contribution
                           WHERE c.component='PET-50ML' GROUP BY c.entity""").fetchall()
    assert len(rows)==37 and all(x[1]==1 for x in rows)
    for filter_key in ("documented","unrealised","blocked","shortfall","area","owner","exclude","panel"):
        assert guest.get(BRIEF,headers=audience,params={filter_key:"1"}).status_code==403
    assert all(p["id"] not in json.dumps(x) for x in groups)
    act(lab,"intelligence","withdraw")
    assert [x for x in _brief(guest,audience)["groups"] if x["component"]=="PET-50ML"]==[first]


def test_zero_outcomes_do_not_pad_a_confidential_monetary_subgroup():
    for changed,unchanged,visible in [(4,6,False),(5,4,False),(5,5,True),(7,0,True),(6,1,False)]:
        values=[10000]*changed+[0]*unchanged
        assert bool(industry.magnitude(values,len(values),1000)) is visible
        assert bool(industry.magnitude([-v for v in values],len(values),1000)) is visible


def test_approved_field_preview_distinguishes_confirmed_zero_from_missing_input(lab):
    from cepa import intelligence
    p, _, _ = _lot_plan(lab)
    for known in (True,False):
        screen=deepcopy(p["verdict"])
        screen["economics"]["buyer_gross_aed"]=0 if known else None
        preview=intelligence.capsule(p["shipment"],screen,p["doc_audit"],"BOM-04",18000)
        assert preview["estimate"] == (0 if known else None)
        assert not preview["documented"] and preview["relief"] is None


@pytest.mark.parametrize("legacy",[False,True])
def test_unclaimed_preference_cannot_also_have_claim_refusal(lab, monkeypatch, legacy):
    from cepa import outcome_calc
    case = _post_shipment(lab,"signed")
    key = case["case_id"]
    papers = {**DOCUMENTS,
        "import": "Preference claimed: No\nDeclared customs value: AED 733000",
        "assessment": "Assessed customs value: AED 733000\nDuty assessed: AED 12800\nPreference granted: No",
        "payment": "Net duty paid: AED 12800"}
    _post_documents(lab,case,papers)
    no_claim = state(lab, "outcomes", key)["data"]["book"]
    assert no_claim["closed"] and no_claim["status"]=="settled"
    assert no_claim["metrics"]["documented_duty_reduction_aed"]==0
    assert no_claim["metrics"]["net_combined_aed"] == 7708.51
    with monkeypatch.context() as before:
        if legacy:
            before.setattr(outcome_calc,"claim_conflict",lambda values:False)
        refused = _post_documents(lab,case,{"rejection":"Preference rejected: Yes"})
        if legacy:
            assert state(lab, "outcomes", key)["data"]["book"]["closed"]
    ledger = state(lab,"outcomes",key)["data"]
    suspended = ledger["book"]
    assert not suspended["closed"] and suspended["status"]=="disputed" and suspended["human_review"]
    assert any(x["key"]=="claim" for x in suspended["issues"])
    assert not suspended["supplier"] and not suspended["purchase_supported"] and not suspended["duty_supported"]
    assert all(value is None for value in suspended["metrics"].values())
    assert ledger["impact"][0]["confirmed_totals"]["net_combined_aed"] is None
    trail = lab.get(URL+f"outcomes/{key}/books/{suspended['version']}").json()
    assert trail["latest"] and not trail["result"]["closed"]
    assert trail["result"]["digest"]==suspended["digest"]
    assert trail["result"]["metrics"]["net_combined_aed"] is None
    summary = state(lab,"products",key)["passports"][0]["outcomes"][0]
    assert summary["status"]=="disputed" and summary["metrics"]["net_combined_aed"] is None
    assert not any(x["with_outcome"] for x in state(lab,"intelligence",key)["data"]["options"])
    act(lab,"outcomes","withdraw",{"id":refused["rejection"][0],"confirm":True,
                                   "note":"Refusal belongs to another entry."},key=key)
    corrected = state(lab,"outcomes",key)["data"]["book"]
    assert corrected["closed"] and corrected["status"]=="settled"
    assert corrected["metrics"]["net_combined_aed"]==7708.51
    assert corrected["version"]>suspended["version"]


def test_documents_can_establish_a_real_rejected_claim(lab):
    case=_post_shipment(lab,"signed")
    papers={**DOCUMENTS,
        "assessment":"Assessed customs value: AED 733000\nDuty assessed: AED 12800\nPreference granted: No",
        "payment":"Net duty paid: AED 12800","rejection":"Preference rejected: Yes"}
    _post_documents(lab,case,papers)
    result=state(lab,"outcomes",case["case_id"])["data"]["book"]
    assert result["status"]=="rejected" and result["closed"] and result["human_review"]
    assert result["metrics"]["claimed"] is True and result["metrics"]["granted"] is False
    assert result["metrics"]["documented_duty_reduction_aed"]==0


def test_new_lot_does_not_borrow_australian_profit_or_export_costs(lab):
    from cepa.examples import DEMO_SCENARIOS
    shipment=deepcopy(DEMO_SCENARIOS["valves_australia"]["shipment"])
    shipment.update(au_profit_aed=14000,au_other_export_costs_aed=2800)
    reply=lab.post("/api/cases",json={"shipment":shipment})
    assert reply.status_code==200
    source=reply.json()["case_id"]
    act(lab,"products","create",{"sku":"AU-V-1","confirmed":True},key=source)
    page=state(lab,"products",source)
    p=page["passports"][0]
    assert any("Build-Up" in test["method"] for test in p["verdict"]["rvc_checks"])
    day=date.fromisoformat(page["day"])
    fields=dict(product=p["id"],version=p["version"],shipment_id="AU-NEW-VALVE-01",confirmed=True,
                market="UAE-AU",hs=p["shipment"]["product_hs_code"],due=str(day+timedelta(days=24)))
    fields["facts"]=_lot_facts(fields["shipment_id"],day)
    new=act(lab,"products","start",fields,key=source)["case_id"]
    case=state(lab,"products",new)["case"]
    assert case["shipment"]["au_profit_aed"] is None
    assert case["shipment"]["au_other_export_costs_aed"] is None
    assert not any("Build-Up" in test["method"] for test in case["verdict"]["rvc_checks"])
    assert state(lab,"products",source)["passports"][0]["shipment"]["au_profit_aed"]==14000


def test_scope_hold_does_not_promise_a_late_facts_override(lab):
    p, _, fields = _lot_plan(lab, facts=False)
    fields.update(market="UAE-MY",hs="330499")
    key = act(lab,"products","start",fields)["case_id"]
    page = state(lab,"products",key)
    # The former HOLD_SCOPE now identifies the exact incomplete classification.
    verdict=page["case"]["verdict"]
    assert verdict["status"]=="HOLD_CLASSIFICATION" and page["data"]["pending_lot"] is None
    assert verdict["evidence"]["national"]["digits"]==10 and "10-digit" in verdict["unresolved"][0]
    assert verdict["duty_at_stake_per_shipment_aed"] is None and verdict["economics"].get("buyer_gross_aed") is None
    message = lab.get("/api/cases/chat/state").json()["messages"][-1]
    assert message.get("passport_id")==p["id"] and not message.get("held_lot")
    assert "national code" in message["en"] and "الرمز الوطني" in message["ar"]


def test_relinking_same_case_restores_only_its_own_private_sources(lab):
    p, _, fields = _lot_plan(lab)
    key = act(lab,"products","start",fields)["case_id"]
    _, link = _lot_link(lab,p,key)
    citation = link["facts"]
    params = dict(product=p["id"],case_id=key,kind="valuation",digest=citation["digest"])
    act(lab,"products","delete",{"product":p["id"],"confirm_sku":p["sku"]},key=key)
    act(lab,"products","lot_source",params,key=key,code=400)
    recreated = act(lab,"products","create",{"sku":"FICT-RELINK","confirmed":True},key=key)
    again, replacement = _lot_link(lab,{"id":recreated["product"]},key)
    assert again["id"]!=p["id"] and replacement["facts"]==citation
    act(lab,"products","lot_source",params,key=key,code=400)
    params["product"]=again["id"]
    result=act(lab,"products","lot_source",params,key=key)
    assert result["content"]==fields["facts"]["valuation"]["original"]["content"]
    for variant in ({"digest":"0"*64},{"case_id":p["case_id"]},{"case_id":[]},{"kind":"unknown"}):
        act(lab,"products","lot_source",{**params,**variant},key=key,code=400)
    with transaction(write=True) as db:
        db.execute("UPDATE ob_lot_facts SET valuation=? WHERE case_id=?",(b"Edited copy",key))
    act(lab,"products","lot_source",params,key=key,code=400)
    with transaction(write=True) as db:
        db.execute("UPDATE ob_lot_facts SET data=? WHERE case_id=?",("{}",key))
    _, held = _lot_link(lab,again,key)
    assert held["facts"]=={"held":True}
    act(lab,"products","lot_source",params,key=key,code=400)
    assert lab.delete("/api/cases/"+key).is_success
    with transaction() as db:
        assert not db.execute("SELECT 1 FROM ob_lot_facts WHERE case_id=?",(key,)).fetchone()


def test_save_chat_opens_current_product_and_warns_before_unworkable_window(lab):
    from cepa.examples import DEMO_SCENARIOS
    shipment=deepcopy(DEMO_SCENARIOS["skincare_india"]["shipment"])
    shipment["post_delivery_days"]=3
    source=lab.post("/api/cases",json={"shipment":shipment}).json()["case_id"]
    assert lab.post("/api/cases/chat/focus",json={"case_id":source}).is_success
    result=talk(lab,"Save passport READY-11")
    product=state(lab,"products",source)["passports"][0]
    assert result["messages"][-1]["passport_id"]==product["id"]
    short=talk(lab,"استخدم جواز READY-11 ٣ أيام")
    assert short["active"]==source
    assert "at least 4 days" in short["messages"][-1]["en"]
    assert short["messages"][-1]["passport_id"]==product["id"]
    assert len(state(lab,"products",source)["passports"][0]["cases"])==1
