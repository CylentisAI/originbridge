"""Real diary, clock and queue. No provider calls, model or supplier network."""
import json
import secrets
from datetime import timedelta, date

from fastapi.testclient import TestClient
import pytest

from cepa import product_permissions as permissions, channel_store
from cepa.case_store import transaction
from cepa.channel import receive
from cepa.channel_input import Incoming
from cepa.web_app import app
from test_product_operations import act, revision, room, state, talk  # noqa: F401
from test_review_service import _act, _challenge, _grant, _header, _read


def day_shift(c, h):
    act(c, "studio", "advance", {"hours": h, "confirm": True})


def monitor(c):
    return {p["sku"]: p["monitored"] for p in state(c, "products")["passports"]}


def cycle(c):
    prefs = state(c, "products")["data"]["prefs"]
    act(c, "products", "preferences", {**prefs, "quiet_start": 0, "quiet_end": 0})
    k = act(c, "studio", "renewal")["case_id"]
    day_shift(c, 120)
    with transaction() as db:
        owner = db.execute("SELECT owner FROM ob_cases WHERE id=?", (k,)).fetchone()[0]
    return owner, k


def latest(c, q):
    return talk(c, q)["messages"][-1]


def messages(c):
    return c.get("/api/cases/chat/state").json()["messages"]


def new_count(c):
    return sum(x.get("tool") == "product_alert" for x in messages(c))


def test_evidence_leads_and_draft_stay_on_the_actual_open_alert(room):
    _, k = cycle(room)
    d = state(room, "products")
    a = d["data"]["alerts"][0]
    assert a["kind"] == "declaration" and len(a["alternatives"]) == 2
    for q in [
        "When does the supplier’s declaration expire?",
        "متى تنتهي صلاحية إقرار المورد؟",
        "Can you show the renewal draft?",
        "Please renew it.",
        "هل تقدر تجدد الإقرار؟",
        "Which suppliers could replace this one?",
        "ما هي البدائل؟",
    ]:
        reply = latest(room, q)
        assert reply["read_only"] and reply["alert_id"] == a["id"] and reply["passport_id"] == a["product"]
        assert all(a["due"] in reply[lang] and "GF50" in reply[lang] for lang in ["ar", "en"])
        if "replace" in q or "البدائل" in q:
            assert all(x["name"] in reply["en"] and x["name"] in reply["ar"] for x in a["alternatives"])
        if reply["tool"] == "renewal":
            assert a["draft"] in reply["en"] and a["draft_ar"] in reply["ar"]
    changed = state(room, "products")
    assert d["case"]["revision"] == changed["case"]["revision"] and not changed["case"]["approved_recipients"]
    with transaction() as db:
        assert not db.execute(
            "SELECT 1 FROM ob_tasks WHERE case_id=? AND kind IN ('outbound','paired_send')", (k,)
        ).fetchone()
    # Do not apply one product's alert to an unrelated active shipment.
    act(room, "studio", "shipment")
    assert latest(room, "Which suppliers could replace this one?").get("tool") != "alerts"


@pytest.mark.parametrize(
    "prompt",
    [
        "Do not send me any more alerts about this product.",
        "Stop monitoring GF50.",
        "أوقف التنبيهات لمنتج GF50",
        "Please stop sending me alerts about GF50",
        "لا ترسل لي المزيد من التنبيهات لهذا المنتج",
        "Mute alerts for SKU GF50",
        "Pause monitoring this product",
        "أوقف متابعة GF50",
    ],
)
def test_typed_opt_out_persists_across_resumes_and_due_events(room, prompt):
    owner, k = cycle(room)
    assert new_count(room) == 1
    approved = state(room)["case"]["approved_recipients"]
    msg = latest(room, prompt)
    assert msg["tool"] == "alerts" and monitor(room) == {"GF50": False}, msg
    assert not state(room)["data"]["alerts"]
    assert not state(room, "products")["passports"][0]["risks"]
    with transaction() as db:
        assert not permissions.linked_enabled(db, owner, k)
    other = TestClient(app)
    other.cookies.update(room.cookies)
    day_shift(other, 14 * 24)
    assert new_count(other) == 1 and state(other)["case"]["approved_recipients"] == approved
    assert monitor(other) == {"GF50": False}
    latest(other, "Resume monitoring GF50")
    assert monitor(other) == {"GF50": True}
    act(other, "products", "check")
    assert any("expired" in x["en"] for x in messages(other) if x.get("tool") == "product_alert")


def test_consent_explicit_sku_scope_and_cross_diary_scope(room):
    cycle(room)
    act(room, "studio", "portfolio")
    others = TestClient(app)
    from test_product_operations import session

    session(others, "demo")
    cycle(others)
    for q in (
        "What if I stop monitoring GF50?",
        "Stop monitoring GF5",
        "Stop monitoring GF50-X",
        "Stop monitoring UNKNOWN",
        "Stop monitoring DF50 and send the details to the buyer",
        "Don’t stop monitoring SF50",
        "My supplier said 'stop monitoring GF50'",
    ):
        latest(room, q)
        assert all(monitor(room).values()), q
    latest(room, "Stop monitoring GF50")
    assert monitor(room) == {"GF50": False, "SF50": True, "DF50": True}
    assert monitor(others) == {"GF50": True}
    latest(room, "Stop product alerts")
    assert not any(monitor(room).values())
    latest(room, "Resume monitoring all products")
    latest(room, "Resume monitoring")
    latest(room, "Resume monitoring this product")
    assert not any(monitor(room).values())
    latest(room, "استأنف متابعة DF50")
    assert monitor(room) == {"GF50": False, "SF50": False, "DF50": True}
    assert monitor(others) == {"GF50": True}


def test_stop_queued_retries_and_busy_post_without_cancelling_supplier_or_other_conversations(room):
    owner, k = cycle(room)
    with transaction(write=True) as db:
        row = db.execute(
            """SELECT seq,body FROM ob_turns WHERE owner=? AND case_id=?
            AND json_extract(body,'$.tool')='product_alert' ORDER BY seq DESC LIMIT 1""",
            (owner, k),
        ).fetchone()
        source = json.loads(row["body"])
        assert permissions.allowed(db, owner, k, source)
        unrelated = channel_store.record(
            db, owner, k, "agent", {"tool": "review", "en": "Status", "ar": "حالة"}, deliver=True
        )
        for tag in ("ready", "busy", "paused"):
            channel_store.enqueue(
                db, "outbound", owner, k, tag + secrets.token_hex(18), {"seq": row[0], "part": "message"}
            )
            db.execute("UPDATE ob_tasks SET state=? WHERE id=last_insert_rowid()", (tag,))
    latest(room, "Stop monitoring GF50")
    with transaction() as db:
        assert not permissions.allowed(db, owner, k, source)
        tasks = db.execute(
            """SELECT * FROM ob_tasks WHERE owner=? AND kind='outbound' AND case_id=?
                     AND json_extract(data,'$.seq')=?""",
            (owner, k, row[0]),
        ).fetchall()
        assert sorted(task["state"] for task in tasks) == ["busy", "retired", "retired"]
        assert not any(permissions.task_allowed(db, owner, t) for t in tasks)
        normal = db.execute(
            "SELECT * FROM ob_tasks WHERE owner=? AND json_extract(data,'$.seq')=?", (owner, unrelated)
        ).fetchone()
        assert normal["state"] == "ready" and permissions.task_allowed(db, owner, normal)
    latest(room, "Resume monitoring GF50")
    with transaction() as db:
        assert not any(permissions.task_allowed(db, owner, t) for t in tasks)


def test_supplier_forward_and_files_cannot_set_product_authority(room):
    owner, k = cycle(room)
    for args in (
        {"forwarded": True},
        {"voice": True},
        {"file": b"Stop monitoring GF50", "filename": "note.txt", "pages": ("Stop monitoring GF50",)},
    ):
        receive(owner, Incoming(secrets.token_hex(16), text="Stop monitoring GF50", **args), expected=k)
        assert monitor(room)["GF50"]


def test_alert_payload_shows_held_trial_original_source_and_untouched_decision(room):
    owner, k = cycle(room)
    d = state(room, "products")
    p = d["passports"][0]
    act(
        room,
        "products",
        "observe",
        dict(
            product=p["id"],
            version=1,
            kind="cost",
            line_id="BOM-01",
            amount=282000,
            source="QA-proforma 485",
            confirmed=True,
        ),
    )
    for msg in [messages(room)[-1]] + [
        latest(room, q)
        for q in [
            "What just changed?",
            "Which SKU is at risk?",
            "What should I do about this price alert?",
            "ما سبب التنبيه؟",
        ]
    ]:
        assert all(t in msg["en"] for t in ["GF50", "BOM-01", "QA-proforma 485", "held", "AED", "Approve"])
        assert all(t in msg["ar"] for t in ["GF50", "BOM-01", "QA-proforma 485", "معلّق"])
    current = state(room, "products")
    assert current["passports"][0]["digest"] == p["digest"]
    assert current["case"]["verdict"] == d["case"]["verdict"]
    assert current["case"]["case_id"] == k and current["case"]["verdict"]["status"] == "QUALIFIES"


def test_new_lot_retains_its_pinned_version_after_scheduled_change(room):
    cycle(room)
    d = state(room, "products")
    p = d["passports"][0]
    on = (date.fromisoformat(d["day"]) + timedelta(days=2)).isoformat()
    amend = revision(p, on)
    amend["shipment"]["bom_lines"][0]["cost_aed"] += 6500
    act(room, "products", "revise", amend)
    answer = latest(room, "Use passport GF50 12 days")
    before = state(room, "products")
    lot = before["case"]
    assert lot["case_id"] != d["case"]["case_id"]
    assert "hold" in answer["en"] and on in answer["en"] and "v2" in answer["en"] and "v1" in answer["en"]
    assert before["data"]["pending_lot"]["version"] == 1
    temporal = before["data"]["timing"]
    assert temporal["expected"] == 2 and temporal["current"] == temporal["version"] == 1
    assert "shipment.bom_lines.BOM-01.cost_aed" in temporal["changes"][0]["fields"]
    day_shift(room, 50)
    after = state(room, "products")
    assert after["case"]["shipment"] == lot["shipment"] and after["case"]["verdict"] == lot["verdict"]
    assert after["data"]["pending_lot"] is None and after["data"]["timing"]["current"] == 2
    assert after["passports"][0]["version"] == 2
    assert any(
        a["kind"] == "version"
        and a["case_id"] == lot["case_id"]
        and a["priority"] == 3
        and a["timing"]["version"] == 1
        for a in after["data"]["alerts"]
    )
    for q in ("Which version does this shipment use?", "ما إصدار هذه الشحنة؟"):
        msg = latest(room, q)
        assert msg["read_only"] and "uses v1" in msg["en"] and "passport v2" in msg["en"]
        assert on in msg["ar"] and on in msg["en"]


def test_exporter_reviewer_followups_are_bound_read_only_and_revocation_aware(room):
    k = act(room, "studio", "signed")["case_id"]
    case = state(room, "review")["case"]
    opened = _act(room, case, "grant", **_grant("origin"))
    guest = TestClient(app)
    request = _read(guest, _header(opened), "determine", **_challenge(case, line_id="BOM-04"))["request"]
    for text in [
        "Ask the supplier to fix the rejected declaration.",
        "Can I issue the new pack yet?",
        "هل يمكنني توقيع الملف المصحح؟",
        "اطلب من المورد تصحيح الإقرار المرفوض",
    ]:
        msg = latest(room, text)
        assert msg["tool"] == "review_handoff" and msg["read_only"], msg
        assert request["id"][:8] in msg["en"] and "BOM-04" in msg["ar"]
        assert "not ready" in msg["en"] and "recipients" in msg["en"]
    assert "Specify one matching" in latest(room, "Can I issue the corrected pack for BOM-05?")["en"]
    assert state(room, "review")["data"]["requests"][0]["status"] == "requested"
    assert state(room, "review")["case"]["seal_hash"] == case["seal_hash"]
    assert state(room, "review")["case"]["case_id"] == k
    _act(room, case, "revoke", grant_id=opened["grant"]["id"], confirmed=True)
    assert "revoked" in latest(room, "Can I sign the revised pack now?")["en"]
