"""Routing between the exporter channels and the same authorised, evidence-bound tools."""
from __future__ import annotations

from cepa.case_store import transaction
import re
from cepa import ops_store as storage


def margin_saved(owner, case_id):
    with transaction() as db:
        return storage.saved(db, owner, "margin", case_id)


def supplier_record(owner, supplier_id):
    from cepa.outcomes import supplier_record as observations
    return observations(owner, supplier_id)


def chat_turn(conv, e):
    """Messages may retrieve decisions or start a new plan. Authority stays with explicit gates."""
    from cepa import commerce, passports, review_service
    if e.action or e.problem:
        return False
    text=e.body
    from cepa import outcomes
    if outcomes.chat(conv,e,as_of_today()):
        return True
    if e.file is not None and not e.voice:
        return False
    day=as_of_today()
    from cepa import intelligence
    if intelligence.chat(conv,e) or passports.chat(conv,e,day):
        return True
    if not text or re.match(r"^(?:approve|accept|reject|stop|revoke|sign|send|pay|order|submit|اعتمد|أرسل|ارسل|ادفع|وافق)\b",text,re.I):
        return False
    kwargs={"owner":conv.owner,"case":conv.c,"day":day}
    answer=review_service.chat(text,**kwargs)
    if answer:
        conv.say(*answer,tool="review_status",read_only=True)
        return True
    saved=storage.saved(conv.db,conv.owner,"margin",conv.key)
    investment=storage.saved(conv.db,conv.owner,"invest")
    reply_context = {}
    answer = commerce.chat(text, **kwargs, saved=saved, investment=investment, context=reply_context,
                           passports=_products(conv.db, conv.owner, day))
    if answer:
        if not conv.c:
            from cepa import channel_store
            channel_store.record(conv.db, conv.owner, conv.key, "exporter", e.display())
        conv.say(*answer, tool="commercial_advice", read_only=True, **reply_context)
        return True
    return False

from datetime import date
from importlib import import_module
import json
from typing import Literal

from fastapi import APIRouter, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field
from pathlib import Path

from cepa import business_clock, ops_access
from cepa.case_store import (InvalidStateTransitionError, PermissionGateError, _fetch, view as case_view,
                             get_case, list_cases)
from cepa.schedules import as_of_today

router = APIRouter()
Tab = Literal["today", "negotiate", "margin", "products", "invest", "review", "outcomes", "intelligence", "studio", "suppliers"]
MODULES = {"negotiate":"negotiation", "margin":"commerce", "invest":"commerce", "review":"review_service",
           "products":"passports", "outcomes":"outcomes", "intelligence":"intelligence",
           "studio":"studio", "today":"objectives", "suppliers":"discovery.api"}


class Action(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    event_id: str = Field(min_length=12, max_length=96, pattern=r"^[A-Za-z0-9_-]+$")
    tab: Tab
    action: str = Field(min_length=1, max_length=72, pattern=r"^[A-Za-z0-9_\.-]+$")
    room: Literal["window","demo","private"]
    case_id: str | None = Field(default=None, pattern=r"^OB-[A-F0-9]{24}$")
    revision: int | None = Field(default=None, ge=0)
    workspace_revision: int = Field(ge=0)
    payload: dict = Field(default_factory=dict)


def _module(tab):
    return import_module("cepa." + MODULES[tab])


def _facts(db, owner, key):
    return case_view(_fetch(db, key, owner), conn=db, owner=owner) if key else None


def _products(db, owner, day):
    from cepa.passports import current
    return current(db, owner, day)


def _context(db, tab, owner, case):
    day = as_of_today()
    args = {"owner":owner, "case":case, "day":day, "passports":_products(db,owner,day)}
    if tab == "margin":
        args["saved"] = storage.saved(db, owner, tab, case["case_id"]) if case else {}
    elif tab == "invest":
        args["saved"] = storage.saved(db, owner, tab)
    return args


@router.get("/operations")
@router.get("/operations/")
def workspace_page():
    return FileResponse(Path(__file__).with_name("static") / "ops" / "index.html")


@router.get("/api/cases/ops/state")
def state(request: Request, tab: Literal[Tab,"markets","suppliers"] = "today", case_id: str | None = None):
    owner = request.state.owner
    with transaction(write=True) as db:
        # A consistent projection includes any due alerts and unseen changes at most once.
        storage.ensure(db, owner)
        from cepa.objectives import observe
        observe(db, owner)
        cases = list_cases(60, owner=owner)
        if not case_id:
            row = db.execute("SELECT active FROM ob_dialog WHERE owner=?", (owner,)).fetchone()
            case_id = (row and row["active"]) or (cases[0]["case_id"] if cases else None)
        case = _facts(db, owner, case_id)
        args = _context(db, tab, owner, case)
        if tab in {"markets","suppliers"}:
            from cepa.markets import explore_context
            data = explore_context(tab, case)
            if tab == "suppliers":
                from cepa.discovery.api import workspace
                data.update(workspace(db, owner, case))
        else:
            data = _module(tab).view(tab, **args)
        return {"tab":tab, "session":ops_access.describe(db,request), "cases":cases, "case":case,
                "day":args["day"].isoformat(), "passports":args["passports"], "data":data}


def apply(db, req, owner, *, base_url=""):
    space = storage.ensure(db, owner)
    if space["kind"] != req.room:
        raise InvalidStateTransitionError("Workspace changed. Reopen your active case.")
    key, tab = req.case_id, req.tab
    fp = storage.digest(req.model_dump())
    ack = db.execute("SELECT * FROM ob_actions WHERE owner=? AND event_id=?", (owner,req.event_id)).fetchone()
    if ack:
        if ack["fingerprint"] != fp:
            raise PermissionGateError("Use a unique identifier for each decision.")
        return json.loads(ack["answer"])
    case = _facts(db,owner,key)
    if (space["revision"] != req.workspace_revision or (case["revision"] if case else None) != req.revision):
        raise InvalidStateTransitionError("The decision or its evidence changed. Refresh and review again.")
    if len(storage.canonical(req.payload).encode()) > 1_700_000:
        raise ValueError("Reduce the size of the action. Use document intake for attachments.")
    if tab == "margin" and not key:
        raise ValueError("Choose a shipment before modelling terms.")
    args = _context(db, tab, owner, case)
    if tab=="studio":
        args["base_url"]=base_url
    outcome = _module(tab).command(tab, req.action, req.payload, **args)
    if not isinstance(outcome, dict):
        raise TypeError("Command failed to return a receipt.")
    if "_save" in outcome:
        saved = outcome.pop("_save")
        if tab not in {"margin", "invest"} or not isinstance(saved,dict):
            raise PermissionGateError("Configuration cannot be changed by this tool.")
        storage.save(db, owner, tab, saved, key if tab == "margin" else None)
        if tab=="margin":
            from cepa.outcomes import snapshot
            snapshot(db, owner, case, args["day"])
    subject = key if tab in {"margin","negotiate","review","outcomes","suppliers"} else None
    # No pasted text, files, bearer URLs, supplier terms or product material in the event index.
    storage.record(db, owner, "action", {"tool":tab,"action":req.action,"revision":req.revision,
                                         "fingerprint":fp},case_id=subject)
    outcome["_workspace_revision"] = storage.workspace(db,owner)["revision"]
    data = storage.canonical(outcome)
    if len(data.encode()) > 1_500_000:
        raise ValueError("Response exceeds this session’s storage allowance.")
    # High-entropy secret grants are shown once only. A retry cannot turn a past grant into a disclosure.
    sensitive = tab in {"negotiate","review","intelligence","studio"} or outcome.get("sensitive")
    replay = storage.canonical({"replayed":True,"issued":True}) if sensitive else data
    db.execute("""INSERT INTO ob_actions(owner,event_id,fingerprint,at,answer,case_id)
                  VALUES(?,?,?,unixepoch(),?,?)""",(owner,req.event_id,fp,replay,subject))
    return outcome


@router.post("/api/cases/ops/action")
def action(req: Action, request: Request):
    with transaction(write=True) as db:
        return apply(db, req, request.state.owner, base_url=str(request.base_url).rstrip("/") if ops_access.local(request) else "")


@router.get("/api/cases/ops/pulse")
def pulse(request: Request, case_id: str | None = None):
    owner = request.state.owner
    with transaction() as db:
        space = ops_access.describe(db,request)
        case = _facts(db,owner,case_id)
        return {"kind":space["kind"],"revision":space["revision"],"case_revision":case["revision"] if case else None}


@router.get("/api/cases/ops/products/{product}/{version}")
def replay(request: Request,product: str,version: int,other: int | None=None):
    from cepa.passports import inspect
    with transaction() as db:
        return inspect(db,request.state.owner,product,version,other)


@router.get("/api/cases/ops/renewals/{product}/{evidence_id}")
def renewal_source(request: Request, product: str, evidence_id: str, cover: bool = False):
    """Return one checked original to its owner. Do not serve supplier content inline."""
    from fastapi.responses import Response
    from cepa import product_renewal as renew

    with transaction() as db:
        entry, row = renew.evidence(db, request.state.owner, renew.Evidence(id=evidence_id, product=product))
        if cover and not row["cover"]:
            raise KeyError("Cover note unavailable.")
        content = row["cover"].encode("utf-8") if cover else row["original"]
        kind = "txt" if cover or entry["source"] != "supplier_pdf" else "pdf"
        identifier = entry["digest"][:12]
        name = "Cover" if cover else "Original"
        return Response(content=content, media_type="application/octet-stream", headers={
            "Content-Disposition": f'attachment; filename="{name}-{identifier}.{kind}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
            "Content-Security-Policy": "default-src 'none'; sandbox",
        })
