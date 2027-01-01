"""One agent, an owner-specific notebook, explicit authority and no real outbound requests."""
from datetime import date, datetime, timezone
from hashlib import sha256
import json
import secrets

import pytest
from fastapi.testclient import TestClient

from cepa import agent_runtime, business_clock, case_store, channel, mcp_server, ops_access
from cepa.channel_input import Incoming
from cepa.discovery import casework
from cepa.discovery.index import Book, current
from cepa.discovery.search import Need, run
from cepa.discovery.review import brief, inspect_reply
from cepa.examples import DEMO_SCENARIOS
from cepa.models import ShipmentInput
from cepa.web_app import app

DAY = date(2026, 12, 30)
ROOT = "/api/cases"
OPS = ROOT + "/ops"
URL = OPS + "/research"
ACTION = OPS + "/action"


@pytest.fixture(autouse=True)
def frozen_review_day(monkeypatch):
    monkeypatch.setattr(business_clock, "now", lambda owner=None: datetime(2026, 12, 30, 12, tzinfo=timezone.utc))
    case_store.init_runtime_db()


def token():
    return secrets.token_hex(16)


def inquire(owner, words, **kw):
    channel.receive(owner, Incoming(mid=token(), text=words, **kw))
    return channel.snapshot(owner)["messages"][-1]


def post(client, path, payload, expected=200):
    res = client.post(path, json=payload)
    assert res.status_code == expected, res.text[:280]
    return res.json()


def state(client, key, tab="suppliers"):
    res = client.get(OPS+"/state", params={"tab": tab, "case_id": key})
    assert res.status_code == 200
    return res.json()


def ticket(client, key, action, r, lead, **kw):
    s = state(client, key)
    return {"event_id": token(), "tab": "suppliers", "action": action, "room": s["session"]["kind"],
            "case_id": key, "revision": s["case"]["revision"], "workspace_revision": s["session"]["revision"],
            "payload": {"line": r["request"]["line"], "lead": lead["id"], "evidence": lead["fingerprint"],
                        "edition": r["edition"], **kw}}


def test_autonomous_when_original_directory_has_no_actionable_swap(monkeypatch):
    data = DEMO_SCENARIOS["skincare_india"]["shipment"]
    data = data.model_dump() if hasattr(data, "model_dump") else json.loads(json.dumps(data))
    target = next(r for r in data["bom_lines"] if r["line_id"] == "BOM-04")
    target.update(description="cable tray", hs_code="7308.90", category="other", packaging_role="none")
    b = current()
    before = Book(sources=b.sources, records=[r for f in b.firms.values() if f.country != "TR" for r in f.rows])
    owner = token()
    monkeypatch.setattr(casework, "current", lambda: before)
    case = agent_runtime.create_rescue_case(shipment=ShipmentInput.model_validate(data), owner=owner)
    assert case["state"] == "ESCALATED" and not case["candidate_suppliers"]
    old = case["supplier_research"]
    assert len(old["lines"]) == 1 and old["searched"] == 24 and old["partial_sources"]
    assert "TR" not in {f["country"] for f in old["lines"][0]["top"]}
    monkeypatch.setattr(casework, "current", lambda: b)
    assert case_store.get_case(case["case_id"], owner=owner)["supplier_research"]["status"] == "recheck"
    from cepa.objectives import sweep
    assert sweep() == 1
    assert sweep() == 0
    with case_store.transaction() as db:
        assert not db.execute("SELECT 1 FROM ob_workspace WHERE owner=?", (owner,)).fetchone()
    new = case_store.get_case(case["case_id"], owner=owner)
    assert "TR" in {f["country"] for f in new["supplier_research"]["lines"][0]["top"]}
    assert new["supplier_research"]["searched"] == 25 and new["supplier_research"]["markets"] == 20
    assert new["revision"] == case["revision"] and new["approved_recipients"] == []
    assert not new["supplier_research"]["contacted"]


def test_case_private_research_recheck_and_deletion(client):
    case = post(client, ROOT, {})
    key = case["case_id"]
    query = {"case_id": key, "revision": case["revision"], "line": case["target_line_id"]}
    r = post(client, URL, query)
    lead = r["leads"][0]
    assert r["request"]["line"] == "BOM-04" and r["request"]["component_hs"] == "392330"
    assert r["request"]["component"] == next(x["description"] for x in case["original_shipment"]["bom_lines"]
                                               if x["line_id"] == "BOM-04")
    assert r["count"] == case["supplier_research"]["lines"][0]["count"]
    assert all("name" not in x for x in case["supplier_research"]["lines"][0]["top"])
    post(client, URL, {**query, "revision": 0}, 409)
    post(client, URL, {**query, "component": "Different item"}, 422)
    post(client, URL, {**query, "location": "AE", "search_id": r["search_id"]}, 409)
    assert client.post(URL, json={**query, "line": "BOM-01"}).status_code in (400, 422)
    held = r["held"][0]
    post(client, ACTION, ticket(client, key, "shortlist", r, held), 403)
    post(client, ACTION, ticket(client, key, "approve", r, lead), 403)
    post(client, ACTION, ticket(client, key, "shortlist", r, lead, evidence="0"*64), 409)
    st = ticket(client, key, "shortlist", r, lead)
    with TestClient(app) as stranger:
        post(stranger, URL, query, 404)
        post(stranger, ACTION, st, 404)
    post(client, ACTION, st)
    post(client, ACTION, st)
    post(client, ACTION, {**st, "action": "exclude"}, 403)
    notes = state(client, key)["data"]["research_choices"][query["line"]]
    assert notes[lead["id"]]["decision"] == "shortlist"
    assert not state(client, post(client, ROOT, {})["case_id"])["data"]["research_choices"]
    post(client, ACTION, ticket(client, key, "exclude", r, lead))
    post(client, URL, {**query, "selected": lead["id"], "search_id": r["search_id"]}, 409)
    denied = post(client, URL, {**query, "selected": lead["id"]})
    assert denied["draft"] is None and "excluded" in denied["selected"]["holds"]
    post(client, ACTION, ticket(client, key, "clear", r, lead))
    assert not post(client, URL, {**query, "selected": lead["id"]})["selected"]["holds"]
    recovered = client.get(ROOT+"/"+key).json()
    for name in ("revision", "state", "events", "original_shipment", "approved_recipients", "quotes"):
        assert recovered[name] == case[name]
    assert client.delete(ROOT+"/"+key).status_code == 200
    post(client, URL, query, 404)
    with case_store.transaction() as db:
        for table in ("ob_supplier_research", "ob_supplier_choices"):
            assert not db.execute(f"SELECT 1 FROM {table} WHERE case_id=?", (key,)).fetchone()


def test_spoken_and_typed_research_preserve_context(client):
    owner = token()
    a = inquire(owner, "Find suppliers for lotion pumps HS 841320 in India")
    b = inquire(owner, "Find suppliers for lotion pumps in India HS 841320")
    assert a["research"] == b["research"] and b["research"]["hs"] == "841320"
    assert "shipment" in inquire(owner, "Check reply 1: 100 units")["en"]
    assert inquire(owner, "Suppliers AE")["tool"] != "supplier_research"
    answer = inquire(owner, "ابحث عن موردين لغطاء لولبي من البولي بروبيلين ٢٨ مم في الشارقة")
    assert answer["research"]["location"] == "AE-SH" and "Rawasy" in answer["ar"]
    assert inquire(owner, "افحص ١")["research"] == answer["research"]
    ask = inquire(owner, "Find suppliers for copper wire", voice=True)
    assert ask["tool"] == "supplier_research"
    assert "India" in inquire(owner, "Find suppliers for bottles in Atlantis")["en"]
    assert "research" not in inquire(owner, "Draft 1")
    assert "research" not in inquire(owner, "Find suppliers for carton", forwarded=True)


@pytest.mark.parametrize("ar", [False, True])
def test_private_research_notes_from_whatsapp_do_not_grant_authority(ar):
    owner = token()
    inquire(owner, "demo")
    initial = channel.snapshot(owner)["case"]
    k = initial["case_id"]
    case = case_store.get_case(k, owner=owner)
    def ask(en, arabic):
        return inquire(owner, arabic if ar else en)
    search = ask("Find suppliers for BOM-04", "ابحث عن موردين BOM-04")
    assert len(search["research"]["ids"]) == 4
    narrowed = ask("Part 2", "الجزء ٢")
    assert narrowed["research"]["part"] == 1
    assert ask("Only in Dubai", "فقط في دبي")["research"]["location"] == "AE-DU"
    assert ask("All countries", "كل الدول")["research"]["location"] == ""
    assert ask("Manufacturers only", "المصانع فقط")["research"]["maker"]
    assert ask("All suppliers here", "كل الموردين هنا")["research"]["maker"] is False
    assert ask("All parts", "كل المكونات")["research"]["part"] is None
    ident = search["research"]["ids"][0]
    assert ask("Vet 1", "افحص ١")["research"]["ids"][0] == ident
    draft = ask("Draft 1", "مسودة ١")
    assert "Unsent" in draft["en"] and "مسودة" in draft["ar"]
    raw = "total AED 80,000 · 20 days. Ref Q-98"
    checked = ask("Check reply 1: "+raw, "افحص الرد ١: "+raw)
    assert "No offer recorded" in checked["en"] and "تسجيل عرض" in checked["ar"]
    assert ask("Save lead 1", "احفظ المرشح ١")["research_note"]["lead"] == ident
    later = ask("Hide lead 1", "أخف المرشح ١")
    assert ident not in later["research"]["ids"]
    with case_store.transaction() as db:
        assert casework.choices(db, owner, k)["BOM-04"][ident]["decision"] == "exclude"
    assert not ask("Find suppliers for BOM-01", "ابحث عن موردين BOM-01").get("research")
    assert "Unsent" not in ask("Draft 1", "مسودة ١")["en"]
    assert not ask("Save lead 1", "احفظ المرشح ١").get("research_note")
    latest = case_store.get_case(k, owner=owner)
    for field in ("revision", "quotes", "events", "state", "approved_recipients", "selected_supplier_id"):
        assert latest[field] == case[field]


def test_typed_only_and_context_invalidation(client):
    for props in ({"voice": True}, {"forwarded": True}):
        owner = token()
        inquire(owner, "demo")
        k = channel.snapshot(owner)["case"]["case_id"]
        inquire(owner, "Find suppliers for BOM-04")
        inquire(owner, "Save lead 1", **props)
        with case_store.transaction() as db:
            assert not casework.choices(db, owner, k)
    owner = token()
    inquire(owner, "demo")
    inquire(owner, "Find suppliers for BOM-04")
    assert "differs" in inquire(owner, "Find suppliers for BOM-04 HS 999999 in India")["en"]
    assert "Unsent" not in inquire(owner, "Draft 1")["en"]
    inquire(owner, "Find suppliers for BOM-04")
    inquire(owner, "status")
    assert "Unsent" not in inquire(owner, "Draft 1")["en"]


def test_no_private_search_or_raw_offer_in_api_storage(client):
    case = post(client, ROOT, {})
    k = case["case_id"]
    private = "ACCT"+token()
    q = {"case_id": k, "line": "BOM-04", "revision": case["revision"]}
    r = post(client, URL, q)
    body = "Total AED 60,000, 42 days. "+private
    pick = {"selected": r["leads"][0]["id"], "search_id": r["search_id"]}
    check = post(client, URL, {**q, **pick, "reply": body})
    assert check["response"]["reply_hash"] == sha256(body.encode()).hexdigest()
    assert private not in json.dumps(check) and not check["response"]["recorded_as_offer"]
    assert not check["draft"]["sent"] and not check["draft"]["origin_confirmed"]
    post(client, URL, {"component": "PET bottles " + private})
    with case_store.transaction() as db:
        assert not any(private in line for line in db.iterdump())


def test_budget_and_deadline_apply_per_line_and_not_to_a_partial_order(client):
    case = post(client, ROOT, {})
    raw = {"quantity": 1000, "unit": "units", "max_moq": 1000, "max_extra_aed": 500,
           "deliver_by": "2027-01-08", "expires_on": "2027-01-07", "minimum_slack_days": 1}
    case["_negotiation"] = {"status": "draft", "terms": raw}
    need = casework.for_line(case, "BOM-04", {})
    r = run(need)
    lead = r["leads"][0]
    draft = brief(r, lead, case)
    assert draft["quantity_requested"] == "1000 units" and draft["delivery_requested"] == raw["deliver_by"]
    assert "500" not in draft["en"] and "500" not in draft["ar"]
    text = "1000 units, MOQ 1000 units. Total AED 244000. Delivery in 18 days. Quote valid until 2027-01-09."
    trial = inspect_reply(case=case, lead=lead, day=DAY, need=need, text=text)
    assert {"late", "over_budget"} <= set(trial["flags"]), trial
    assert trial["extra_aed"] is not None and not trial["recorded_as_offer"]
    partial = next(x for x in r["leads"] if x["missing_parts"])
    assert not brief(r, partial, case)["quantity_requested"]
    trial = inspect_reply(case=case, lead=partial, day=DAY, need=need, text=text)
    assert trial["extra_aed"] is None and "partial_line" in trial["flags"]
    trial = inspect_reply(case=case, lead=lead, day=DAY, need=need, text="Withdrawn. No offer.")
    assert trial["extra_aed"] is None and trial["status"] == "hold"
    assert trial["flags"] == ["withdrawn"] and trial["no_follow_up"]
    for reply, reason in [("STOP", "optout"), ("أوقف التواصل", "optout"), ("No bid", "refused"),
                          ("Do not contact us again. 1000 units for AED 70000.", "optout")]:
        held = inspect_reply(case=case, lead=lead, day=DAY, need=need, text=reply)
        assert held["flags"] == [reason] and held["no_follow_up"] and not held["required"]
        assert not held["contacted"] and not held["recorded_as_offer"]
        assert held["total_aed"] is held["extra_aed"] is held["delivery_days"] is None
    raw["expires_on"] = "2026-12-29"
    assert not brief(r, lead, case)["quantity_requested"]


def test_shared_mcp_contract_and_legacy_directory(client):
    tool = "find_uae_suppliers"
    assert len(mcp_server.MCP_TOOLS) == 11
    assert mcp_server._execute_tool(tool, {"hs_code": "3923"})
    query = {"component": "24/410 lotion pump", "location": "IN", "hs_code": "841320"}
    rpc = mcp_server._execute_tool(tool, query)
    web = post(client, URL, {"component": query["component"], "location": "IN", "component_hs": "841320"})
    wa = inquire(token(), "Find suppliers for 24/410 lotion pump in India HS 841320")
    assert rpc["search_id"] == web["search_id"]
    assert wa["research"]["ids"] == [x["id"] for x in rpc["leads"][:4]]
    with pytest.raises(ValueError):
        mcp_server._execute_tool(tool, {**query, "approve": True})


def test_desk_and_whatsapp_cannot_erase_each_others_newer_decisions(client):
    case = post(client, ROOT, {})
    key = case["case_id"]
    owner = ops_access.resolve(client.cookies.get("ob_session"), client.cookies.get("ob_exercise", ""), False)[0]
    channel.focus(owner, key)
    query = {"case_id": key, "revision": case["revision"], "line": case["target_line_id"], "focus": 1}
    r = post(client, URL, query)
    item = r["leads"][0]
    inquire(owner, "Find suppliers for BOM-04")
    inquire(owner, "Part 2")
    assert inquire(owner, "Save lead 1")["research_note"]["action"] == "shortlist"
    old = ticket(client, key, "clear", r, item)
    assert inquire(owner, "Hide lead 1")["research_note"]["action"] == "exclude"
    post(client, ACTION, old, 409)
    assert state(client, key)["data"]["research_choices"]["BOM-04"][item["id"]]["decision"] == "exclude"
    post(client, ACTION, ticket(client, key, "clear", r, item))
    assert not inquire(owner, "Hide lead 1").get("research_note")
    assert not state(client, key)["data"]["research_choices"]


@pytest.mark.parametrize("ar", [False, True])
def test_reply_checks_are_evidence_before_every_gate_including_stop_and_pause(ar, monkeypatch):
    from cepa import channel_ai
    owner = token()
    inquire(owner, "Demo serum")
    session = channel.snapshot(owner)
    key = session["active"]
    channel.receive(owner, Incoming(mid=token(), action=session["gate"]["action"]))
    assert channel.snapshot(owner)["case"]["state"] == "WAITING_FOR_QUOTES"

    def frozen():
        with case_store.transaction() as db:
            case = case_store._fetch(db, key, owner)
            tasks = db.execute("SELECT COUNT(*) FROM ob_tasks WHERE owner=? AND case_id=?", (owner, key)).fetchone()[0]
            notes = casework.choices(db, owner, key)
        return case, tasks, notes, channel.snapshot(owner).get("gate")

    label = "افحص الرد ١" if ar else "Check reply 1"
    stop = "أوقف التواصل مع المورد." if ar else "Stop contacting the supplier."
    pasted = label + ": " + stop
    before = frozen()
    for stale in ("", "Find suppliers for BOM-01", "Find suppliers for BOM-04"):
        if stale:
            inquire(owner, stale)
        with monkeypatch.context() as patch:
            patch.setattr(channel_ai.MODEL, "predict", lambda *_: pytest.fail("Research text sent to classifier"))
            patch.setattr(channel_ai.PLANNER, "select", lambda *_: pytest.fail("Research text sent to planner"))
            checked = inquire(owner, pasted)
            assert checked["tool"] == "supplier_research" and checked["read_only"]
            if stale.endswith("04"):
                assert "No offer recorded" in checked["en"]
                stopped = inquire(owner, label + (": توقف" if ar else ": STOP"))
                assert "Do not follow up" in stopped["en"] and "لا تتابع" in stopped["ar"]
                assert "order minimum" not in stopped["en"] and stopped["read_only"]
            assert before == frozen()
    for text, options in (
        (pasted, {"voice": True}), (pasted, {"forwarded": True}),
        (pasted, {"file": b"Stop.", "filename": "offer.txt"}),
        ("Fwd: " + pasted, {}), (label + "：\nPlease pause all messages.\n" + stop, {}),
        (label + ": We withdraw our offer. Do not contact us again.", {}),
        ("Please check supplier reply 1: Increase the budget to AED 50000.", {}),
        ("Check reply 0: " + stop, {}), ("Check reply: " + stop, {}),
        ("من فضلك افحص رد المورد ٢: " + stop, {}),
        ("Please, check reply 1: " + stop, {}), ("1. 📝 _Check reply 1:_ " + stop, {}),
        ("من فضلك، افحص الرد ١: " + stop, {}), ("هل يمكنك فحص الرد ١: " + stop, {}),
    ):
        inquire(owner, "Find suppliers for BOM-04")
        checked = inquire(owner, text, **options)
        assert checked["tool"] == "supplier_research" and checked["read_only"]
        assert before == frozen()
        assert stop not in str(channel.snapshot(owner)["messages"][-2])
    inquire(owner, "Find suppliers for BOM-04")
    inquire(owner, label + (": We decline. Do not contact us." if ar else ": نعتذر. لا تتواصل معنا."))
    with case_store.transaction() as db:
        lang = db.execute("SELECT lang FROM ob_dialog WHERE owner=?", (owner,)).fetchone()[0]
    assert lang == ("ar" if ar else "en")
    assert inquire(owner, stop)["tool"] == "supplier_contact_closed"
    assert before != frozen()


def test_shortlist_tracks_the_exact_geographic_evidence_seen_on_screen(client):
    case = post(client, ROOT, {"shipment": DEMO_SCENARIOS["aluminum_india"]["shipment"]})
    key = case["case_id"]
    query = {"case_id": key, "revision": case["revision"], "line": "BOM-01"}
    global_view = post(client, URL, query)
    dubai = post(client, URL, {**query, "location": "AE-DU"})
    candidate = next(x for x in dubai["leads"] if "Gulf Extrusion" in x["name"])
    worldwide = post(client, URL, {**query, "selected": candidate["id"]})["selected"]
    assert worldwide["fingerprint"] != candidate["fingerprint"]
    options = {"location": "AE-DU", "manufacturer_only": False, "focus": None}
    post(client, ACTION, ticket(client, key, "shortlist", dubai, candidate), 409)
    post(client, ACTION, ticket(client, key, "shortlist", dubai, candidate,
                                **options, search_id=global_view["search_id"]), 409)
    post(client, ACTION, ticket(client, key, "shortlist", dubai, candidate,
                                **options, search_id=dubai["search_id"]))
    saved = state(client, key)["data"]["research_choices"]["BOM-01"][candidate["id"]]
    assert saved["view"] == options


def test_private_chat_finds_the_item_without_conflating_distributors_makers_and_quantities():
    user = token()
    for q in ("Who makes copper tubes in Dubai?", "Who manufactures copper tubes in Dubai?",
              "Find me a copper tube manufacturer in Dubai", "I need a copper tube manufacturer in Dubai",
              "من يصنع أنابيب نحاسية في دبي؟", "من ينتج أنابيب نحاسية في دبي؟"):
        answer = inquire(user, q)
        assert answer["research"]["maker"] and answer["research"]["location"] == "AE-DU"
        assert not answer["research"]["ids"] and "Leminar" not in answer["en"]
    answer = inquire(user, "Find suppliers for copper tubes in UAE")
    assert "distributor" in answer["en"] and "موزّع" in answer["ar"]
    vet = inquire(user, "Vet 1")
    assert "distributor" in vet["en"] and "UN entity" in vet["en"] and "owners" in vet["en"]
    for question in ("Source 28mm screw caps in Sharjah", "I need 5000 28mm screw caps from Sharjah"):
        answer = inquire(user, question)
        assert answer["research"]["location"] == "AE-SH" and "Rawasy" in answer["en"]
        if "5000" in question:
            assert "5,000" in answer["en"] and "confirm quantity" in inquire(user, "Draft 1")["en"].lower()
    assert "5000 units" in inquire(user, "Find suppliers for 5000 units of 28mm screw caps in Sharjah")["en"].replace(",", "")
    assert "5000 units" in inquire(user, "Draft 1")["en"]
    assert not channel.snapshot(user)["active"]


def test_research_never_erases_shipping_holds_and_surfaces_the_actual_blocked_line():
    from cepa.channel_policy import decide
    for example, blocked in [("valves_australia", "BOM-03"), ("carotar_audit", "BOM-11"), ("aluminum_india", "BOM-01")]:
        owner = token()
        case = agent_runtime.create_rescue_case(
            shipment=ShipmentInput.model_validate(DEMO_SCENARIOS[example]["shipment"]), owner=owner)
        plan = decide(case, "manual")
        assert not plan.gate and not plan.work
        assert case["supplier_research"]["lines"][0]["line"] == blocked
        assert f"Find suppliers for {blocked}" in plan.en and blocked in plan.ar
        if example == "carotar_audit":
            assert all(item in plan.en and item in plan.ar for item in ("PK-449", "AE", "CN"))
            assert "shipping fields" not in plan.en
            report = run(casework.for_line(case, blocked, {}), on=DAY)
            assert report["context"] == {"incumbent_local": True}
            assert "local" not in report["parts"][0]["specifications"]
            assert not brief(report, report["leads"][0], case)["needs_detail"]
        elif example == "aluminum_india":
            assert "priced option" in plan.en
        else:
            assert "declaration" in plan.en and "إقرار" in plan.ar


def test_supplier_country_is_never_inferred_from_a_buyer_or_an_exclusion():
    o = token()
    for q in ("Find suppliers for PET preforms not in Jordan", "Find suppliers for caps in UAE, not in Dubai",
              "Find suppliers for caps in Serbia and Jordan", "Find suppliers for PET preforms outside Jordan",
              "Find suppliers for plastic caps excluding companies in Dubai", "ابحث عن موردين لأغطية ليست من الأردن",
              "ابحث عن موردين خارج الأردن", "ابحث عن موردين لأغطية بلاستيكية ليسوا في الأردن"):
        result = inquire(o, q)
        assert not result.get("research"), (q, result["en"])
    for q, code in (("Find suppliers for PET preforms from Jordan for buyers in India", "JO"),
                    ("I need a manufacturer of plastic caps in Azerbaijan for a buyer in Georgia", "AZ"),
                    ("I need a factory in Dubai for plastic caps for a customer in Jordan", "AE-DU"),
                    ("أحتاج مصنع في الأردن لأغطية بلاستيكية", "JO")):
        result = inquire(o,q)
        assert result["research"]["location"] == code, (q, result["en"])
    for q in ("Find suppliers for UAE-made plastic caps", "Find suppliers for Jordanian-made plastic caps",
              "ابحث عن موردين لأغطية بلاستيكية مصنوعة في الأردن", "ابحث عن موردين لأغطية إماراتية المنشأ"):
        m = inquire(o, q)
        assert "manufacturing origin" in m["en"] and not m["research"]["ids"], (q, m)


def test_factory_means_a_maker_in_both_languages():
    o = token()
    for question in ("I need a factory for liquid soap in Costa Rica", "أريد مصانع صابون في كوستاريكا",
                     "أحتاج مصانع صابون سائل في كوستاريكا", "Find manufacturers of liquid soap in Costa Rica"):
        reply = inquire(o, question)
        assert reply["research"]["maker"] and reply["research"]["location"] == "CR"
        assert not reply["research"]["ids"]
    for question in ("Find suppliers for 50 ml bottle (no PET) in Chile",
                     "Find suppliers for 50 ml bottle w/o PET in Chile"):
        result = inquire(o, question)
        assert result["research"]["ids"]
        selected = inquire(o, "Draft 1")
        assert "without PET" in selected["en"] and "FRA01010001" not in selected["en"]


def test_standalone_whatsapp_refresh_surfaces_real_changes_without_messaging_or_a_new_grant(monkeypatch):
    from cepa.objectives import sweep
    o = token()
    whole = current()
    subset = Book(sources=whole.sources, records=[r for f in whole.firms.values() if f.country != "CL" for r in f.rows])
    monkeypatch.setattr(casework, "current", lambda: subset)
    inquire(o, "Demo serum")
    first = channel.snapshot(o)
    assert first["case"]["research"] and not first["case"]["research_change"]
    monkeypatch.setattr(casework, "current", lambda: whole)
    assert sweep() == 1
    after = channel.snapshot(o)
    change = after["case"]["research_change"]
    assert change["line"] == "BOM-04" and "Lead count changed" in change["en"]
    assert first["gate"] == after["gate"] and first["messages"] == after["messages"]
    assert first["case"]["revision"] == after["case"]["revision"]
    for q in ("Supplier updates", "هل هناك موردون جدد؟", "Any new suppliers?"):
        reply = inquire(o, q)
        assert reply["read_only"] and change["en"] in reply["en"] and change["ar"] in reply["ar"]
    assert inquire(o, "Find suppliers for BOM-04")["research"]["change"] == change["id"]
    assert channel.snapshot(o)["gate"] == first["gate"]
    inquire(o, "Hide lead 1")
    assert not channel.snapshot(o)["case"]["research_change"]


def test_pre_upgrade_standalone_exporter_gets_automatic_research_before_another_message():
    from cepa.objectives import sweep
    owner = token()
    inquire(owner, "Demo serum")
    first = channel.snapshot(owner)
    # A live case from the previous build predates the two supplier tables.
    with case_store.transaction(write=True) as db:
        db.execute("DELETE FROM ob_supplier_research WHERE owner=?", (owner,))
        before = list(map(tuple, db.execute("SELECT * FROM ob_cases WHERE owner=?", (owner,))))
        assert before and not db.execute("SELECT 1 FROM ob_workspace").fetchone()
    assert sweep() == 1
    with case_store.transaction() as db:
        assert list(map(tuple, db.execute("SELECT * FROM ob_cases WHERE owner=?", (owner,)))) == before
        assert not db.execute("SELECT 1 FROM ob_workspace").fetchone()
    after = channel.snapshot(owner)
    assert after["case"]["research"] == first["case"]["research"]
    assert after["gate"] == first["gate"] and after["messages"] == first["messages"]
    assert sweep() == 0


def test_renewal_outside_window_wakes_at_sixty_days_without_a_workspace(monkeypatch):
    from cepa.objectives import sweep
    from datetime import timedelta
    owner = token()
    inquire(owner, "Demo serum")
    with case_store.transaction(write=True) as db:
        saved = db.execute("SELECT id,record FROM ob_cases WHERE owner=?", (owner,)).fetchone()
        shipment = json.loads(saved["record"])
        shipment["initial_verdict"]["status"] = "QUALIFIES"
        for row in shipment["original_shipment"]["bom_lines"]:
            row["declaration_expiry_date"] = (DAY + timedelta(days=61)).isoformat()
        db.execute("UPDATE ob_cases SET record=? WHERE owner=?", (json.dumps(shipment), owner))
        casework.reconsider(db, owner, shipment, on=DAY)
        assert not casework.project(db, owner, shipment)
    assert sweep() == 0
    monkeypatch.setattr(business_clock, "now", lambda owner=None: datetime(2026, 12, 31, 12, tzinfo=timezone.utc))
    assert sweep() == 1
    with case_store.transaction() as db:
        report = casework.project(db, owner, shipment)
        assert report["reason"] == "renewal" and report["lines"][0]["count"] > 0
        assert not report["contacted"] and not db.execute("SELECT 1 FROM ob_workspace").fetchone()
    assert sweep() == 0


@pytest.mark.parametrize("ar", [False, True])
def test_change_beyond_first_page_survives_equal_total_and_vets_the_right_match(monkeypatch, ar):
    from cepa.discovery import search
    from cepa.objectives import sweep
    owner = token()
    whole = current()

    def without(name):
        return Book(sources=whole.sources,
                    records=[r for f in whole.firms.values() if f.name != name for r in f.rows])

    name = "Chemco (CP Gulf)"
    before, after = without(name), without("Techplas Australia Pty Ltd")
    assert len(before.firms) == len(after.firms) == len(whole.firms) - 1
    monkeypatch.setattr(casework, "current", lambda: before)
    inquire(owner, "تجربة السيروم" if ar else "Demo serum")
    chat = channel.snapshot(owner)
    key = chat["active"]

    def notebook():
        report = case_store.get_case(key, owner=owner)["supplier_research"]
        assert "_matches" not in json.dumps(report) and "_highlight" not in json.dumps(report)
        return report

    first = notebook()["lines"][0]
    monkeypatch.setattr(casework, "current", lambda: after)
    monkeypatch.setattr(search, "current", lambda: after)
    assert sweep() == 1
    updated = notebook()
    second = updated["lines"][0]
    assert first["count"] == second["count"] and first["top"] == second["top"]
    change = updated["change"]
    assert change["added"] == change["removed"] == 1
    assert change["candidate"]["offset"] >= 8
    assert name in change["en"] and name in change["ar"]
    assert channel.snapshot(owner)["messages"] == chat["messages"]
    msg = inquire(owner, "تحديثات الموردين" if ar else "Supplier updates")
    assert msg["research"]["ids"][0] == change["candidate"]["id"]
    assert msg["read_only"] and name in msg["ar"] and name in msg["en"]
    proof = inquire(owner, "افحص ١" if ar else "Vet 1")
    assert name in proof["en"] and name in proof["ar"]
    assert "https://" in proof["en"]
    saved = inquire(owner, "احفظ المرشح ١" if ar else "Save lead 1")
    assert saved["research_note"]["lead"] == change["candidate"]["id"]
    assert not channel.snapshot(owner)["case"]["research_change"]
    assert channel.snapshot(owner)["gate"] == chat["gate"]


def test_wikidata_records_have_company_links_and_keep_the_original_query(client):
    import re
    from cepa.discovery.search import evidence
    book = current()
    checked = set()
    for firm in book.firms.values():
        for record in firm.rows:
            source = book.sources[record.source]
            if source.domain != "query.wikidata.org":
                continue
            item = evidence(book, record, DAY)
            assert item["url"] == source.url and item["sha256"] == source.sha256
            assert re.fullmatch("https://www[.]wikidata[.]org/wiki/Q[1-9][0-9]{0,11}", item["record_url"])
            assert item["record_url"].endswith("/" + record.locator.split()[0])
            checked.add(source.id)
    assert len(checked) == 9
    # A locator remains untrusted text, even when it includes a real identifier.
    row = next(r for f in book.firms.values() for r in f.rows if r.source in checked)
    for text in ("Q1/redirect", "Q123?key=X", "https://example.org/Q7", "Q42", "Q8 · headquarters P159 · product P1056."):
        assert "record_url" not in evidence(book, row.model_copy(update={"locator": text}), DAY)
    q = {"component": "cable tray", "location": "TR"}
    rpc = mcp_server._execute_tool("find_uae_suppliers", q)
    desk = post(client, URL, q)
    entry = desk["leads"][0]["sources"][0]
    assert entry["record_url"] == "https://www.wikidata.org/wiki/Q138081688"
    assert entry == json.loads(json.dumps(rpc["leads"][0]["sources"][0]))
    assert len(entry["url"]) > 240 and "query.wikidata.org" in entry["url"]
    owner = token()
    inquire(owner, "Find suppliers for cable tray in Türkiye")
    reply = inquire(owner, "افحص ١")
    for lang in ("en", "ar"):
        assert entry["record_url"] in reply[lang] and entry["url"] not in reply[lang]
