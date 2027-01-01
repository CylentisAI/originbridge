"""Exporter source files and revocable, write-only, one-document integration."""
from __future__ import annotations

import hashlib
import json
import re

from fastapi import APIRouter, File, Form, Request, Response, UploadFile
from fastapi.responses import JSONResponse

from cepa import outcome_proof as proof, business_clock, evidence_reader as reader, ops_store as st, outcomes
from cepa.case_store import get_case, InvalidStateTransitionError, PermissionGateError, owner_digest, transaction

router=APIRouter()
BASE="/api/cases/ops/outcomes"


def read(upload):
    raw=upload.file.read(reader.MAX_BYTES+1)
    name=reader.safe_name(upload.filename or "")
    return raw,name,reader.extract(raw,name)


def _check(db,owner,key,revision,workspace_revision,room):
    work=st.workspace(db,owner)
    case=get_case(key,owner=owner)
    if (not work or work["kind"]!=room or work["revision"]!=workspace_revision or case["revision"]!=revision):
        raise InvalidStateTransitionError("The shipment changed. Check the source and try again.")
    return case


@router.post(BASE+"/files")
def attach(request: Request, file: UploadFile=File(...), kind: str=Form(...), case_id:str=Form(...),
           revision:int=Form(...), workspace_revision:int=Form(...), room:str=Form(...)):
    owner=request.state.owner
    args=(owner,case_id,revision,workspace_revision,room)
    with transaction() as db:
        _check(db,*args)
    raw,name,pages=read(file)
    with transaction(write=True) as db:
        case=_check(db,*args)
        return outcomes.ingest(db,owner,case,kind,raw,name,pages,origin="web")


@router.get(BASE+"/{key}/files/{doc_id}")
def evidence(request: Request, key:str, doc_id:str, download:bool=False):
    owner=request.state.owner
    with transaction() as db:
        get_case(key,owner=owner)
        detail=outcomes.document(db,owner,key,doc_id)
        if download:
            raw=db.execute("SELECT raw FROM ob_receipts WHERE owner=? AND case_id=? AND id=?",
                           (owner,key,doc_id)).fetchone()[0]
            ext=detail["name"].lower().rsplit(".",1)[-1]
            if ext not in {"pdf","jpg","jpeg","png","txt","webp","csv","json","tsv","md"}:
                ext="bin"
            return Response(content=raw,media_type="application/octet-stream",
                    headers={"Content-Disposition":f'attachment; filename="{doc_id}.{ext}"',
                             "Content-Security-Policy":"sandbox; default-src 'none'"})
        decisions=[{"at":r["created"],"status":r["status"],"digest":r["digest"],
                    "decision":json.loads(r["decision"])} for r in db.execute(
                    "SELECT * FROM ob_receipt_decisions WHERE owner=? AND id=? ORDER BY seq DESC",(owner,doc_id))]
        for check in decisions:
            proof.check_decision(doc_id,detail["signature"],check["status"],check["decision"],check["digest"])
        return {**detail,"history":decisions}


@router.get(BASE+"/{key}/books/{version}")
def book(request: Request, key:str,version:int):
    owner=request.state.owner
    with transaction() as db:
        get_case(key,owner=owner)
        selected,expected=proof.chain(db,owner,key,version)
        if not selected:
            raise KeyError(version)
        forecasts=outcomes.projections(db,owner,key,1)
        records=[]
        for source,decision in selected["evidence"].items():
            doc=outcomes.document(db,owner,key,source,with_pages=False)
            row=db.execute("SELECT * FROM ob_receipt_decisions WHERE owner=? AND id=? AND digest=?",
                           (owner,source,decision)).fetchone()
            if not row or row["status"]!="confirmed":
                raise ValueError("Cannot trace this record to the evidence selected at the time.")
            proof.check_decision(source,doc["signature"],"confirmed",json.loads(row["decision"]),decision)
            records.append({"id":source,"kind":doc["kind"],"hash":doc["signature"],"current_status":doc["status"],
                            "as_recorded":json.loads(row["decision"]),"decision_hash":decision})
        if not forecasts or forecasts[0]["digest"]!=selected["projection"]:
            raise ValueError("Unmatched forecast.")
        if expected==selected["digest"]:
            docs=proof.documents(db,owner,key)
            proof.active(selected,docs,forecasts[0])
            selected=proof.reviewed(db,owner,key,selected,docs,forecasts[0])
        return {"result":selected,"projection":forecasts[0],"sources":records,"latest":selected["digest"]==expected,
                "scope":"Private evidence reconciliation. Source checks are exporter attestations, not independent certification."}


def _grant(db,request):
    match=re.fullmatch(r"Bearer ([a-zA-Z0-9_-]{43})",request.headers.get("authorization",""))
    if match:
        digest=owner_digest("filing:"+match[1])
        row=db.execute("""SELECT g.* FROM ob_integrations g JOIN ob_workspace w ON g.owner=w.owner
                      JOIN ob_cases c ON c.owner=g.owner AND g.case_id=c.id WHERE token_digest=?
                      AND NOT revoked AND g.expires>unixepoch() AND w.expires>unixepoch()""",(digest,)).fetchone()
        if row:
            return row
    raise PermissionGateError("The deposit permission is invalid or expired.")


@router.post("/api/evidence/deposit")
def deposit(request:Request, file: UploadFile=File(...)):
    """No owner cookie is read. The grant fixes the file role and case, and cannot attest it."""
    with transaction() as db:
        _grant(db,request)
    raw,name,pages=read(file)
    with transaction(write=True) as db:
        grant=_grant(db,request)
        owner,key=grant["owner"],grant["case_id"]
        with business_clock.scope(owner):
            if grant["received"]:
                previous=outcomes.document(db,owner,key,grant["received"],with_pages=False)
                if previous["signature"]!=hashlib.sha256(raw).hexdigest():
                    raise PermissionGateError("This deposit permission has already been used.")
            else:
                case=get_case(key,owner=owner)
                result=outcomes.ingest(db,owner,case,grant["kind"],raw,name,pages,
                                       origin="integration",actor=grant["id"])
                db.execute("UPDATE ob_integrations SET received=? WHERE owner=? AND id=?",(result["id"],owner,grant["id"]))
                st.record(db,owner,"deposit",{"id":grant["id"],"doc":result["id"]},case_id=key)
    return JSONResponse({"received":True,"authority":"deposit only"},status_code=202)
