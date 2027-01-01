"""Local room isolation, immutable versions, observation timing and durable handoff."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from datetime import timedelta, datetime, timezone
import io
import json
import secrets
import time

from fastapi.testclient import TestClient
from fpdf import FPDF
import pytest

from cepa import business_clock, ops_store as st, passports
from cepa.case_store import get_case, owner_digest, transaction
from cepa.channel import receive, snapshot
from cepa.channel_input import Incoming
from cepa.objectives import sweep
from cepa.schedules import as_of_today
from cepa.web_app import app

URL="/api/cases/ops/"


def session(c,action=None,code=200,**kw):
    if not action:
        r=c.get(URL+"session")
    else:
        row=session(c)
        r=c.post(URL+"session",json={"action":action,"confirm":True,"room":row["kind"],"revision":row["revision"],**kw})
    assert r.status_code==code, r.text[:160]
    return r.json()


def state(c,tab="today",key=None):
    r=c.get(URL+"state",params={"tab":tab,**({"case_id":key} if key else {})})
    assert r.status_code==200, r.text[:180]
    return r.json()


def event(s,action,payload=None):
    case=s["case"] or {}
    return {"event_id":secrets.token_hex(12),"tab":s["tab"],"room":s["session"]["kind"],
            "workspace_revision":s["session"]["revision"],"case_id":case.get("case_id"),
            "revision":case.get("revision"),"action":action,"payload":payload if payload is not None else {"confirm":True}}


def act(c,tab,action,payload=None,*,code=200,key=None):
    r=c.post(URL+"action",json=event(state(c,tab,key),action,payload))
    assert r.status_code==code, (action,r.status_code,r.text[:300])
    return r.json()


def talk(c,text):
    key=state(c)["case"]
    r=c.post("/api/cases/chat/message",json={"mid":secrets.token_hex(14),"text":text,"expected":key["case_id"] if key else ""})
    assert r.status_code==200,r.text[:160]
    return c.get("/api/cases/chat/state").json()


@pytest.fixture
def room(monkeypatch):
    monkeypatch.setenv("ORIGINBRIDGE_DEMO","1")
    c=TestClient(app)
    session(c,"demo")
    return c


def revision(p,day):
    return dict(product=p["id"],version=p["version"],effective=day,confirmed=True,
                shipment=deepcopy(p["shipment"]),variant=p["variant"],description=p["description"],
                reason="Remeasured and verified",components=p["opportunity"]["components"])


def test_default_room_cannot_advance_or_publish(monkeypatch):
    c=TestClient(app)
    monkeypatch.delenv("ORIGINBRIDGE_DEMO",raising=False)
    session(c,"demo",403)
    act(c,"studio","advance",{"confirm":True,"hours":24},code=403)
    monkeypatch.setenv("ORIGINBRIDGE_DEMO","1")
    remote=TestClient(app,base_url="https://deployment.test")
    session(remote,"demo",403)
    session(remote,"private",403)
    monkeypatch.setenv("CEPA_OFFLINE_ONLY","0")
    session(c,"demo",403)


def test_reset_scope_and_expired_links(room):
    c=room
    s=act(c,"studio","shipment")
    session(c,"leave")
    assert session(c)["kind"]=="window" and session(c)["has_demo"]
    original=c.post("/api/cases",json={}).json()
    assert c.get("/api/cases/"+s["case_id"]).status_code==404
    session(c,"demo")
    assert state(c)["case"]["case_id"]==s["case_id"]
    stale=event(state(c,"today"),"objective",{"goal":"Old room intent"})
    session(c,"reset_demo")
    assert not state(c)["cases"]
    assert c.post(URL+"action",json=stale).status_code in (404,409)
    session(c,"leave")
    assert state(c)["case"]["case_id"]==original["case_id"]


def test_private_recovery_revokes_old_cookie_and_expires():
    origin=TestClient(app)
    new=TestClient(app)
    original=origin.post("/api/cases",json={}).json()
    key=original["case_id"]
    secret=session(origin,"private",days=90)["key"]
    with transaction(write=True) as db:
        db.execute("UPDATE ob_cases SET created='2024-01-01T00:00:00+00:00'")
        assert secret not in "\n".join(db.iterdump())
    assert origin.get("/api/cases/"+key).status_code==200
    session(new,"recover",key=secret)
    assert new.get("/api/cases/"+key).status_code==200
    assert origin.get("/api/cases/"+key).status_code==409
    assert origin.get("/api/cases/"+key).status_code==404
    session(TestClient(app),"recover",403,key=secret)
    session(new,"sign_out",403)
    session(new,"key")
    with transaction(write=True) as db:
        db.execute("UPDATE ob_workspace SET expires=unixepoch()-1 WHERE kind='private'")
    assert new.get("/api/cases/"+key).status_code==404
    with transaction(write=True) as db:
        assert not db.execute("SELECT 1 FROM ob_cases WHERE id=?",(key,)).fetchone()
        assert not db.execute("SELECT 1 FROM ob_access").fetchone()


def test_temporary_does_not_extend_case_ttl():
    c=TestClient(app)
    key=c.post("/api/cases",json={}).json()["case_id"]
    state(c)
    with transaction(write=True) as db:
        db.execute("UPDATE ob_cases SET created='2024-01-01T00:00:00+00:00'")
    assert c.get("/api/cases/"+key).status_code==404


def test_duplicate_and_conflicting_commands_across_connections(room):
    data=event(state(room,"studio"),"shipment")
    def concurrent(_):
        other=TestClient(app)
        other.cookies.update(room.cookies)
        return other.post(URL+"action",json=data)
    with ThreadPoolExecutor(max_workers=3) as pool:
        responses=list(pool.map(concurrent,range(3)))
    assert all(r.status_code==200 for r in responses)
    assert sum(r.json().get("replayed",False) for r in responses)==2
    assert len(state(room)["cases"])==1
    assert room.post(URL+"action",json={**data,"action":"portfolio"}).status_code==403
    assert room.post(URL+"action",json={**data,"event_id":secrets.token_hex(16)}).status_code==409


def test_clock_only_advances_room_not_security(room):
    other=TestClient(app)
    original=as_of_today()
    act(room,"studio","renewal")
    initial=session(room)
    assert not state(room,"products")["data"]["alerts"]
    act(room,"studio","advance",{"hours":168,"confirm":True})
    assert session(room)["offset"]==168*3600
    assert session(room)["expires"]==initial["expires"]
    assert session(other)["offset"]==0 and as_of_today()==original
    assert state(room)["day"]==(original+timedelta(days=7)).isoformat()
    for data in ({"hours":0},{"hours":-1},{"hours":8766*3},{"hours":1,"confirm":False}):
        act(room,"studio","advance",{"confirm":True,**data},code=400)
    assert session(room)["offset"]==168*3600


def test_quiet_watch_recovery_expiry_and_suppression(room):
    c=room
    state0=state(c,"products")
    now=(datetime.now(timezone.utc)+timedelta(hours=4)).hour
    pref={**state0["data"]["prefs"],"quiet_start":(now-1)%24,"quiet_end":(now+2)%24}
    act(c,"products","preferences",pref)
    key=act(c,"studio","renewal")["case_id"]
    act(c,"studio","advance",{"hours":168,"confirm":True})
    view=state(c,"products")
    msg=view["data"]["alerts"][0]
    assert msg["kind"]=="declaration" and "11 days" in msg["en"] and msg["exposure_aed"]==143000
    assert msg["draft"] and msg["draft_ar"] and len(msg["alternatives"])==2
    assert msg["status"]=="queued" and not msg["sent"]
    with transaction(write=True) as db:
        db.execute("UPDATE ob_workspace SET next_watch=0")
    assert sweep()>=1
    again=TestClient(app)
    again.cookies.update(c.cookies)
    act(again,"studio","advance",{"hours":4,"confirm":True})
    active=state(again,"products")["data"]["alerts"]
    assert len(active)==1 and active[0]["status"]=="sent"
    act(again,"products","check",{})
    turns=again.get("/api/cases/chat/state").json()["messages"]
    assert len([m for m in turns if m.get("tool")=="product_alert"])==1
    act(again,"products","suppress",{"id":msg["id"]})
    act(again,"studio","advance",{"hours":24,"confirm":True})
    # If quiet hours end after Dubai midnight, advancing another day
    # also crosses the seven-day shipment reminder. Check the actual
    # declaration identity and its delivery count independently of order.
    refreshed = state(again, "products")["data"]["alerts"]
    assert [(a["id"], a["status"]) for a in refreshed if a["kind"] == "declaration"] == [
        (msg["id"], "suppressed")
    ]
    assert all(a["kind"] == "shipment" for a in refreshed if a["status"] == "sent")
    turns = again.get("/api/cases/chat/state").json()["messages"]
    assert len([t for t in turns if t.get("tool") == "product_alert" and "expires " in t["en"]]) == 1
    act(again,"studio","advance",{"hours":24*11,"confirm":True})
    expired=[a for a in state(again,"products")["data"]["alerts"] if a["kind"]=="declaration" and "expired" in a["en"]]
    assert expired and expired[0]["priority"]==3
    with transaction() as db:
        assert not db.execute("SELECT 1 FROM ob_tasks WHERE case_id=? AND kind IN ('outbound','paired_send')",(key,)).fetchone()


def test_product_versions_replay_and_future_effect(room):
    c=room
    act(c,"studio","portfolio")
    curr=state(c,"products")
    p=curr["passports"][0]
    request=revision(p,curr["day"])
    request["shipment"]["bom_lines"][3]["supplier_name"]="Different source"
    act(c,"products","revise",request,code=400)
    request["shipment"]["bom_lines"][3]["source_reference"]="New invoice LF-3"
    request["shipment"]["bom_lines"][3]["cost_aed"]+=1400
    request["effective"]=(as_of_today()+timedelta(days=2)).isoformat()
    act(c,"products","revise",request)
    before=state(c,"products")["passports"][0]
    assert (before["version"],before["latest"])==(1,2)
    assert before["shipment"]==p["shipment"]
    act(c,"studio","advance",{"hours":49,"confirm":True})
    after=state(c,"products")["passports"][0]
    assert after["version"]==2 and after["digest"]!=p["digest"]
    target=URL+"products/"+p["id"]
    response=c.get(target+"/2").json()
    assert response["consistent"] and response["previous"]==p["digest"]
    assert {e["field"] for e in response["changes"]}>={"shipment.bom_lines.BOM-04.supplier_name","shipment.bom_lines.BOM-04.cost_aed"}
    assert c.get(target+"/1").json()["replay_matches"]
    assert c.get(target+"/1").json()["snapshot"]["verdict"]==p["verdict"]
    assert TestClient(app).get(target+"/1").status_code==404
    with transaction(write=True) as db:
        db.execute("UPDATE ob_versions SET previous='wrong' WHERE version=2")
    assert c.get(target+"/2").status_code==400


def test_input_watch_no_silent_adoption(room):
    c=room
    act(c,"studio","renewal")
    p=state(c,"products")["passports"][0]
    data=dict(product=p["id"],version=1,confirmed=True,line_id="BOM-01",
              amount=5.1,source="Dated bank indication FX-102",kind="fx")
    assert act(c,"products","observe",data)["observed"]
    after=state(c,"products")
    notice=next(a for a in after["data"]["alerts"] if a["kind"]=="changes")
    assert notice["observations"][0]["assumed_rate"]
    assert notice["delta_aed"]>0 and notice["proposed"]!=p["shipment"]
    assert p["digest"]==after["passports"][0]["digest"]
    act(c,"products","observe",{**data,"kind":"supplier","supplier":"Supplier Q","line_id":"BOM-04"})
    after=state(c,"products")
    notice=next(a for a in after["data"]["alerts"] if a["kind"]=="changes" and a["status"] in ("sent","queued"))
    assert not notice["proposed"]["bom_lines"][3]["origin_verified"]
    assert not notice["proposed"]["bom_lines"][3]["origin_country"]


def test_reuse_clears_approvals_and_prior_shipment_docs(room):
    act(room,"studio","signed")
    s=state(room,"products")
    p=s["passports"][0]
    payload=dict(product=p["id"],version=1,confirmed=True,shipment_id="NEXT-01",
                 market="UAE-MY",hs="330499",due=(as_of_today()+timedelta(days=35)).isoformat())
    key=act(room,"products","start",payload)["case_id"]
    created=state(room,"today",key)["case"]
    assert not created["seal_hash"] and not created["approved_recipients"]
    assert not created["shipment"]["supporting_docs"]
    assert created["shipment"]["customs_value_aed"] is None
    # This was HOLD_SCOPE before Malaysia gained its own national screen.
    verdict=created["verdict"]
    assert verdict["status"]=="HOLD_CLASSIFICATION"
    assert verdict["evidence"]["national"]["digits"]==10 and "10-digit" in verdict["unresolved"][0]
    assert verdict["duty_at_stake_per_shipment_aed"] is None and verdict["economics"].get("buyer_gross_aed") is None
    assert created["shipment"]["confirmed_final_manufacture_uae"] is None
    act(room,"products","start",payload,code=400)


def test_document_reader_rejects_opaque_and_active_files():
    from cepa.evidence_reader import extract
    pdf=FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica",size=15)
    pdf.cell(0,15,"Import assessment, paid AED 105.80")
    raw=bytes(pdf.output())
    assert "105.80" in extract(raw,"assessment.pdf")[0]
    for content,filename in ((raw.replace(b"/OpenAction",b"/JavaScript"),"wrong.pdf"),
            (b"not an image","d.jpg"),(b"foo\\x00bar".replace(b"\\x00",b"\x00"),"event.txt"),(raw,"receipt.exe")):
        with pytest.raises(ValueError):
            extract(content,filename)
