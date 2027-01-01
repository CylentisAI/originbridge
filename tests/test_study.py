"""Exporter enrolment and separation of institutional roles. All inputs are test fixtures."""
from __future__ import annotations

from copy import deepcopy
from fastapi.testclient import TestClient
import json
import pytest

from cepa import industry_privacy as ip, ops_store as st
from cepa.case_store import transaction,owner_digest
from cepa.web_app import app
from test_product_operations import URL,act,event,room,session,state,talk

TAB="intelligence"
BRIEF="/api/industry/brief"
REQUEST="/api/industry/discovery"


def consent(c,*,actual=False,referrals=True):
    d=state(c,TAB)["data"]
    item=next(i for i in d["options"] if i["component"]=="PET-50ML")
    values={"source":item["source"],"area":"south","confirmed":True,"procurement":actual,
        "local_gap":True,"invitations":referrals,"consent":False,"days":30,"purpose":d["term"]}
    preview=act(c,TAB,"preview",values)
    request={**values,"receipt":preview["receipt"],"consent":True}
    return request,preview


def join(c,*,actual=False,referrals=True):
    if actual:
        act(c,"studio","signed")
        act(c,"outcomes","exercise")
    else:
        act(c,"studio","portfolio")
    args,info=consent(c,actual=actual,referrals=referrals)
    act(c,TAB,"consent",args)
    g=act(c,TAB,"create")
    assert g["inputs"]==45 and g["prepared"]==3
    return info


def token(c,role="research"):
    data=event(state(c,TAB),"role",{"role":role,"confirm":True})
    grant=c.post(URL+"action",json=data).json()
    repeat=c.post(URL+"action",json=data)
    assert repeat.json()["replayed"] and grant["key"] not in repeat.text
    return {"Authorization":"Bearer "+grant["key"]}


def get(headers,client=None):
    r=(client or TestClient(app)).get(BRIEF,headers=headers)
    assert r.status_code==200,r.text[:100]
    return r.json()


def row(x,cat="PET-50ML"):
    return next(g for g in x["groups"] if g["component"]==cat)


def invite(c):
    key=token(c,"introductions")
    guest=TestClient(app)
    lead=row(get(key))
    payload={"panel":lead["id"],"lead":lead["leads"][0]["id"],"intent":"ask","confirm":True}
    res=guest.post(REQUEST,headers=key,json=payload)
    assert res.json()=={"accepted":True,"sent":False}
    return guest,key,payload


def test_no_automatic_participation_or_personal_information(room):
    act(room,"studio","portfolio")
    assert state(room,TAB)["data"]["current"] is None
    assert room.get(BRIEF).status_code==403
    assert not get(token(room))["groups"]
    choice,d=consent(room)
    assert not state(room,TAB)["data"]["current"]
    for change in [{"invitations":False},{"confirmed":False},{"consent":False},{"receipt":"z"*64}]:
        act(room,TAB,"consent",{**choice,**change},code=403)
    for wrong in [{"purpose":"promo"},{"area":"arbitrary"},{"source":"0"*64},{"days":91},{"procurement":True},{"secret_price":1}]:
        act(room,TAB,"consent",{**choice,**wrong},code=400)
    act(room,TAB,"consent",choice)
    entry=state(room,TAB)["data"]["current"]
    assert entry["fields"]==d["fields"] and not entry["protected"]
    assert entry["basis"] is None and entry["fields"]["uae_change"] is None
    act(room,TAB,"consent",choice,code=403)
    with transaction() as db:
        data=db.execute("SELECT fields FROM ob_contributions").fetchone()[0]
        assert not any(s in data for s in ("Fictional","SF50","DF50","OB-","price","supplier","contact","quote","BOM-"))


def test_disjoint_bands_and_no_filter_or_individual_export_api(room):
    join(room)
    guest=TestClient(app)
    auth=token(room)
    doc=get(auth)
    assert doc["exercise"] and doc["threshold"]==5 and doc["role"]=="research"
    assert len(doc["groups"])==3
    assert "VLV-SS-25" not in str(doc)
    assert any(p["component"]=="AL-6063-T6" for p in doc["groups"])
    assert set(row(doc)["bands"]["signals"])>={"shortfall","blocked","unrealised","local_gap","documents"}
    assert row(doc)["bands"]["participants"]==[15,19]
    assert row(doc)["bands"]["modelled_units"][0]>0
    assert all(row(doc)["bands"][f] for f in ("sourcing_change","duty_reduction","confirmed_units"))
    body=json.dumps(doc)
    assert not any(s in body for s in ("OB-","AE-SAMPLE","SKU-","ST-","SF50","DF50","price_aed","BOM-",
                                      "access_key","Fictional · Dubai practice","mailbox","214500","144000"))
    for params in ({"region":"south"},{"case":"OB-ABC"},{"exclude":"me"},{"fields":"*"},{"since":"yesterday"}):
        assert guest.get(BRIEF,headers=auth,params=params).status_code==403
    assert get(auth)==get(auth)
    assert not state(guest)["cases"]
    invite_data={"intent":"ask","panel":row(doc)["id"],"lead":"SIM-PET-1","confirm":True}
    assert guest.post(REQUEST,headers=auth,json=invite_data).status_code==403
    assert not state(room,TAB)["data"]["invitations"]
    assert guest.post("/api/industry/end",headers=auth,json={}).status_code==200
    assert guest.get(BRIEF,headers=auth).status_code==403


def test_approval_is_per_lead_and_contacts_are_retractable(room):
    join(room)
    r=token(room)
    guest,key,payload=invite(room)
    doc=get(key)
    assert doc["role"]=="introductions" and "bands" not in str(doc) and "estimate" not in str(doc)
    assert not row(doc)["requests"][0]["contacts"]
    assert guest.post(REQUEST,headers=key,json={**payload,"lead":"SIM-AL-1"}).status_code==403
    assert guest.post(REQUEST,headers=key,json={**payload,"note":"Tell other firms my price"}).status_code==422
    assert guest.post(REQUEST,headers=key,json=payload).status_code==200
    inbox=state(room,TAB)["data"]["invitations"]
    assert len(inbox)==1
    consent={"id":inbox[0]["id"],"decision":"approve","confirm":True}
    act(room,TAB,"answer",{**consent,"confirm":False},code=403)
    act(room,TAB,"answer",{**consent,"mailbox":"should-never-appear@example.org"})
    details=row(get(key))["requests"][0]["contacts"]
    assert len(details)==1 and details[0]["mailbox"].endswith(".example")
    assert set(details[0])=={"mailbox","expires","contact"}
    assert "mailbox" not in str(get(r))
    act(room,TAB,"answer",{**consent,"decision":"retract"})
    assert row(get(key))["requests"][0]["contacts"]==[]
    with transaction() as db:
        assert not db.execute("SELECT 1 FROM ob_introductions WHERE mailbox IS NOT NULL").fetchone()
    assert guest.post(REQUEST,headers=key,json={**payload,"intent":"close"}).json()=={"closed":True}
    assert not state(room,TAB)["data"]["invitations"]


def test_referral_opt_out_and_whatsapp_withdrawal_shutdown(room):
    join(room,referrals=False)
    guest,key,payload=invite(room)
    assert not state(room,TAB)["data"]["invitations"]
    assert "PET-50ML" in json.dumps(talk(room,"Shared demand")["messages"][-1])
    talk(room,"اسحب موافقة الدراسة")
    assert state(room,TAB)["data"]["current"] is None
    assert all(g["id"]!=payload["panel"] for g in get(key)["groups"])
    assert guest.post(REQUEST,headers=key,json=payload).status_code==403
    assert state(room,TAB)["data"]["cooldown"]
    args,x=consent(room)
    act(room,TAB,"consent",args,code=403)
    with transaction(write=True) as db:
        space=db.execute("SELECT namespace FROM ob_contributions LIMIT 1").fetchone()[0]
        assert not ip.assemble(db,space)


def test_completed_ledger_contribution_revoked_on_correction(room):
    preview=join(room,actual=True)
    assert preview["fields"]["uae_change"]==127350 and preview["fields"]["relief"]==150260
    token_a=token(room)
    old=row(get(token_a))
    assert "127350" not in str(old)
    assert state(room,TAB)["data"]["current"]["protected"] is True
    act(room,"outcomes","correction")
    assert state(room,TAB)["data"]["current"] is None
    assert not any(g["component"]=="PET-50ML" for g in get(token_a)["groups"])
    assert state(room,"outcomes")["data"]["book"]["metrics"]["net_combined_aed"]==133410


def test_separate_rooms_reset_membership_expiry_and_audit(room):
    join(room)
    key=token(room)
    guest=TestClient(app)
    session(guest,"demo")
    assert not get(token(guest))["groups"]
    assert not state(guest,TAB)["data"]["current"]
    invitation=state(room,TAB)["data"]["roles"][0]
    act(guest,TAB,"close",{"id":invitation["id"],"confirm":True},code=404)
    assert get(key)["groups"]
    with transaction(write=True) as db:
        assert key["Authorization"].split(" ")[1] not in "\n".join(db.iterdump())
        assert not db.execute("SELECT 1 FROM ob_institution_audit WHERE subject LIKE '%@%'").fetchone()
        db.execute("UPDATE ob_contributions SET expires=unixepoch()-1 WHERE NOT seed")
    assert len(get(key)["groups"])==2
    session(room,"reset_demo")
    assert room.get(BRIEF,headers=key).status_code==403
    with transaction() as db:
        for table in ("ob_panel_members","ob_contributions","ob_panels","ob_cooldown"):
            assert not db.execute("SELECT 1 FROM "+table).fetchone()


@pytest.mark.parametrize("n,count,visible",[(4,4,False),(5,5,True),(7,5,False),(9,4,False),(10,5,True),(11,8,False)])
def test_small_group_and_complement(n,count,visible):
    assert bool(ip.count_band(count,n))==visible


@pytest.mark.parametrize("values,shown",[
 ([9000]*4,False),([9000]*5,True),([9000]*5+[None],False),
 ([99000,100,100,100,100,100],False),([3000,3200,1000,1000,1000,1000],False),
 ([100,100,-200,100,-200],True),([0]*9,False)])
def test_no_dominated_or_unrepresentative_aggregates(values,shown):
    assert bool(ip.magnitude(values,len(values),1000))==shown


def test_operator_workflow_siloed_from_simulations_and_replay(room,monkeypatch):
    first,second=TestClient(app),TestClient(app)
    session(first,"private");session(second,"private")
    with transaction(write=True) as db:
        with pytest.raises(PermissionError):
            ip.authority(db,"research")
    monkeypatch.setenv("ORIGINBRIDGE_PRIVATE_INSTANCE","1")
    monkeypatch.setenv("ORIGINBRIDGE_INDUSTRY","1")
    with transaction(write=True) as db:
        admission=ip.enrol(db,"private-group-0001")
        with pytest.raises(PermissionError):
            ip.enrol(db,"PRIVATE-GROUP-0001")
        grant=ip.authority(db,"research")
    act(first,TAB,"admit",{"confirm":True,"key":admission})
    assert state(first,TAB)["data"]["enrolled"]
    act(second,TAB,"admit",{"confirm":True,"key":admission},code=403)
    join(room)
    research={"Authorization":"Bearer "+grant["key"]}
    assert not get(research)["groups"] and not get(research)["exercise"]
    act(first,TAB,"role",{"role":"research","confirm":True},code=403)
    act(first,TAB,"create",code=403)
    assert not state(first,TAB)["data"]["options"]
    with transaction(write=True) as db:
        assert admission not in "\n".join(db.iterdump())
        assert not ip.assemble(db,ip.PUBLIC)
        db.execute("UPDATE ob_institution SET expires=unixepoch()-10 WHERE id=?",(grant["id"],))
    assert first.get(BRIEF,headers=research).status_code==403
