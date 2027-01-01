"""Institution-only fixed views. Bearers are purpose-specific, independent of any web journal."""
from __future__ import annotations

import json
from pathlib import Path
import re
import time
from typing import Literal

from fastapi import APIRouter, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel,ConfigDict,Field

from cepa import industry_privacy as ip, ops_store as st
from cepa.case_store import PermissionGateError, transaction

router=APIRouter()


def _actor(db,req,*,only=None):
    # No client-provided organisation/case IDs, filters or result-set arithmetic.
    if req.query_params:
        raise PermissionGateError("Only the fixed, protected research groups are available.")
    match=re.fullmatch(r"Bearer ([A-Za-z0-9_-]{43})",req.headers.get("authorization",""))
    row=None
    if match:
        role=ip.credential("role/"+match[1])
        row=db.execute("SELECT * FROM ob_institution WHERE secret=? AND expires>unixepoch()",(role,)).fetchone()
    if not row or only and row["capacity"]!=only:
        raise PermissionGateError("Use an active access key for the requested role.")
    if row["exercise_owner"]:
        from cepa.ops_access import can_demo
        if not can_demo(req) or row["namespace"]!=ip.namespace(row["exercise_owner"],True):
            raise PermissionGateError("Exercise access is restricted to this installation.")
    elif not ip.allowed() or row["namespace"]!=ip.PUBLIC:
        raise PermissionGateError("This study is unavailable.")
    return row


def _handle(actor,panel):
    # Audience-specific handles. An identifier copied out of an analyst's
    # brief cannot be correlated by ID with a liaison's contact releases.
    return "GRP-"+ip.credential(actor["secret"]+"/"+actor["capacity"]+"/"+panel)[:16].upper()


def _panels(db,actor):
    demo=bool(actor["exercise_owner"])
    result=[]
    for r in db.execute("""SELECT * FROM ob_panels WHERE namespace=? AND expires>unixepoch()
                          ORDER BY created DESC,id""",(actor["namespace"],)):
        if not ip.available_panel(db,r["id"]):
            continue
        stats=json.loads(r["report"])
        if st.digest(stats)!=r["checksum"]:
            raise ValueError("A group could not be verified. Review the study.")
        spec=stats["component"]
        short={"id":_handle(actor,r["id"]),"component":spec,"catalogue":ip.CAPABILITIES[spec],
              "expires":r["expires"],"leads":ip.leads(spec,demo)}
        if actor["capacity"]=="research":
            short.update(bands=stats,receipt=r["checksum"])
        else:
            calls=[]
            for call in db.execute("""SELECT * FROM ob_discovery WHERE panel=? AND expires>unixepoch()
                                    AND subject=? ORDER BY created DESC""",(r["id"],actor["id"])):
                released=[]
                for x in db.execute("""SELECT i.contact,i.mailbox,i.expires FROM ob_introductions i
                      JOIN ob_contributions c ON i.contribution=c.id
                      JOIN ob_panel_members m ON c.id=m.contribution AND m.panel=?
                      WHERE i.discovery=? AND i.approved=1 AND c.referrals=1 AND c.namespace=?
                        AND i.expires>unixepoch() AND c.expires>unixepoch()""",
                      (r["id"],call["id"],actor["namespace"])):
                    released.append(dict(x))
                calls.append({"id":call["id"],"lead":call["lead"],"expires":call["expires"],"contacts":released})
            short["requests"]=calls
        result.append(short)
    return result


@router.get("/industry")
@router.get("/industry/")
def page():
    return FileResponse(Path(__file__).with_name("static")/"industry.html",
                        headers={"Content-Security-Policy":"default-src 'self'; script-src 'self'; style-src 'self'; "
                                   "font-src 'self'; img-src 'self'; object-src 'none'; base-uri 'none'; "
                                   "form-action 'none'; frame-ancestors 'none'"})


@router.get("/api/industry/brief")
def brief(request:Request):
    with transaction(write=True) as db:
        actor=_actor(db,request)
        result=_panels(db,actor)
        ip.audit(db,actor["namespace"],actor["id"],"viewed "+actor["capacity"],"fixed view")
        return {"role":actor["capacity"],"expires":actor["expires"],"exercise":bool(actor["exercise_owner"]),
                "threshold":ip.K,"groups":result,"purpose":ip.PURPOSE,"areas":ip.AREAS,
                "signals":ip.CHALLENGES,"frequency":ip.FREQUENCIES}


class RequestDiscovery(BaseModel):
    model_config=ConfigDict(extra="forbid",strict=True)
    panel:str=Field(pattern=r"^GRP-[0-9A-F]{16}$")
    lead:str=Field(pattern=r"^[A-Z0-9_-]{3,70}$")
    intent:Literal["ask","close"]
    confirm:bool


@router.post("/api/industry/discovery")
def discover(data:RequestDiscovery,request:Request):
    with transaction(write=True) as db:
        actor=_actor(db,request,only="introductions")
        if not data.confirm:
            raise PermissionGateError("Confirm the introduction request.")
        panel=next((p for p in _panels(db,actor) if p["id"]==data.panel),None)
        if not panel or data.lead not in {item["id"] for item in panel["leads"]}:
            raise PermissionGateError("Choose an approved component and candidate from this view.")
        real=next(r[0] for r in db.execute("SELECT id FROM ob_panels WHERE namespace=? AND expires>unixepoch()",
                       (actor["namespace"],)) if _handle(actor,r[0])==data.panel)
        if data.intent=="close":
            result=db.execute("DELETE FROM ob_discovery WHERE panel=? AND lead=? AND subject=?",(real,data.lead,actor["id"]))
            if not result.rowcount:
                raise KeyError("Request unavailable.")
            ip.audit(db,actor["namespace"],actor["id"],"request withdrawn",data.panel)
            return {"closed":True}
        # Purpose and lead choices are fixed. A liaison cannot submit text to
        # businesses, name recipients, see declines or infer who read a request.
        ref=st.identity("MATCH")
        expires=min(int(time.time())+7*st.DAY,panel["expires"],actor["expires"])
        result=db.execute("""INSERT INTO ob_discovery VALUES(?,?,?,?,?,unixepoch())
                             ON CONFLICT(panel,lead) DO NOTHING""",
                          (ref,real,actor["id"],data.lead,expires))
        if not result.rowcount:
            # Retrying one's own request is idempotent. A distinct role must
            # neither see the first request nor receive a success for it.
            active=db.execute("""SELECT 1 FROM ob_discovery WHERE panel=? AND lead=? AND subject=?
                                 AND expires>unixepoch()""",(real,data.lead,actor["id"])).fetchone()
            return {"accepted":bool(active),"sent":False}
        ip.audit(db,actor["namespace"],actor["id"],"in-app request created",ref)
        for r in db.execute("""SELECT c.owner FROM ob_contributions c JOIN ob_panel_members m
                      ON m.contribution=c.id WHERE m.panel=? AND c.referrals AND NOT c.seed""",(real,)):
            st.record(db,r["owner"],"introduction_requested",{"action":"Review a supplier introduction",
                  "reason":["A candidate is available in Shared demand.","يتوفر مرشح في الطلب المشترك."],
                  "lead":data.lead},subject="research")
        return {"accepted":True,"sent":False}


@router.post("/api/industry/end")
def end(request: Request):
    with transaction(write=True) as db:
        actor=_actor(db,request)
        db.execute("DELETE FROM ob_institution WHERE id=?",(actor["id"],))
        ip.audit(db,actor["namespace"],actor["id"],"role ended","")
    return {"ended":True}
