"""Owner-scoped supplier research through the established operations session."""
from __future__ import annotations

from dataclasses import replace

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict, Field, model_validator

from cepa.case_store import _fetch, transaction, InvalidStateTransitionError, PermissionGateError
from cepa.discovery import casework
from cepa.discovery.index import current
from cepa.discovery.review import brief, inspect_reply
from cepa.discovery.search import Need, hs_code, run
from cepa.schedules import as_of_today
from cepa.ops_store import canonical

router = APIRouter()


class Research(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    case_id: str | None = Field(default=None, pattern=r"^OB-[A-F0-9]{24}$")
    revision: int | None = Field(default=None, ge=0, le=10000)
    line: str = Field(default="", max_length=80)
    component: str = Field(default="", max_length=640)
    component_hs: str = Field(default="", max_length=30)
    corridor: str = Field(default="", max_length=10)
    location: str = Field(default="", max_length=10)
    manufacturer_only: bool = False
    focus: int | None = Field(default=None, ge=0, le=11)
    limit: int = Field(default=8, ge=1, le=20)
    offset: int = Field(default=0, ge=0, le=150000)
    selected: str = Field(default="", pattern=r"^(?:OBR-[A-Z]{2}-[0-9A-F]{12})?$")
    reply: str = Field(default="", max_length=5000)
    search_id: str = Field(default="", pattern=r"^(?:[0-9a-f]{64})?$")

    @model_validator(mode="after")
    def mode(self):
        if self.case_id and (not self.line or self.revision is None or self.component or self.corridor or self.component_hs):
            raise ValueError("A case enquiry uses the actual bill line and its current revision.")
        if not self.case_id and (not self.component or self.line or self.revision is not None or self.reply):
            raise ValueError("Describe the component, or choose a replaceable line from your shipment.")
        if self.reply and not (self.selected and self.search_id):
            raise ValueError("Choose a lead for a response check.")
        return self


def enquiry(need, *, case=None, decisions=None, day=None, offset=0, limit=8, selected="", search_id="", reply=""):
    report = run(need, on=day, offset=offset, limit=limit, selected=selected)
    if search_id and report["search_id"] != search_id:
        raise InvalidStateTransitionError("The line, supplier evidence or exclusions changed. Refresh your search.")
    report["choices"] = (decisions or {}).get(need.line, {})
    if selected:
        lead = report["selected"]
        report["draft"] = brief(report, lead, case)
        if reply:
            report["response"] = inspect_reply(case=case, need=need, lead=lead, text=reply, day=day or as_of_today())
    return report


@router.post("/api/cases/ops/research")
def research(req: Research, request: Request):
    owner = request.state.owner
    case, picked = None, {}
    if req.case_id:
        with transaction() as conn:
            case = _fetch(conn, req.case_id, owner)
            if req.revision != len(case["events"]):
                raise InvalidStateTransitionError("The shipment changed. Reopen its current bill before comparing firms.")
            if casework._paused(conn, owner, req.case_id) or case.get("seal_hash"):
                raise InvalidStateTransitionError("This shipment is paused or sealed. Use a separate component query.")
            picked = casework.choices(conn, owner, req.case_id)
        need = casework.for_line(case, req.line, picked, location=req.location, manufacturer_only=req.manufacturer_only)
    else:
        need = Need(req.component.strip(), hs_code(req.component_hs), req.corridor, req.location,
                    manufacturer_only=req.manufacturer_only)
    if req.focus is not None:
        need = replace(need, focus=req.focus)
    if not req.selected and not req.offset:
        from cepa.discovery.refresh import instruct
        instruct()
    return enquiry(need, case=case, decisions=picked, offset=req.offset, limit=req.limit, selected=req.selected,
                   search_id=req.search_id, reply=req.reply)


class Pick(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    line: str = Field(min_length=1, max_length=80)
    lead: str = Field(pattern=r"^OBR-[A-Z]{2}-[0-9A-F]{12}$")
    evidence: str = Field(pattern=r"^[0-9a-f]{64}$")
    edition: str = Field(pattern=r"^[0-9a-f]{64}$")
    location: str = Field(default="", max_length=10)
    manufacturer_only: bool = False
    focus: int | None = Field(default=None, ge=0, le=11)
    search_id: str = Field(default="", pattern=r"^(?:[0-9a-f]{64})?$")

    def options(self):
        return {"location": self.location, "manufacturer_only": self.manufacturer_only, "focus": self.focus}


def decide(db, *, owner, case, action, choice, day):
    key = case["case_id"]
    if (case.get("seal_hash") or case.get("correction") or casework._paused(db, owner, key)
            or action not in ("shortlist", "exclude", "clear")):
        raise PermissionGateError("Review an open shipment before changing its research list.")
    decisions = casework.choices(db, owner, key)
    need = replace(casework.for_line(case, choice.line, decisions), **choice.options())
    prior = decisions.get(need.line, {}).get(choice.lead)
    if action == "clear":
        if not prior or choice.evidence != prior["evidence"]:
            raise InvalidStateTransitionError("The research note changed. Check the latest evidence.")
        db.execute("""DELETE FROM ob_supplier_choices WHERE owner=? AND case_id=? AND line=? AND lead=?""",
                   (owner, key, need.line, choice.lead))
    else:
        report = run(need, selected=choice.lead, on=day)
        lead = report["selected"]
        if (report["edition"] != choice.edition or lead["fingerprint"] != choice.evidence
                or choice.search_id and report["search_id"] != choice.search_id):
            raise InvalidStateTransitionError("The public evidence changed. Review it again.")
        if action == "shortlist" and lead["holds"]:
            raise PermissionGateError("This supplier has an unresolved research hold.")
        if not prior and sum(len(v) for v in decisions.values()) >= 100:
            raise ValueError("A shipment can keep up to 100 research decisions.")
        db.execute("""INSERT INTO ob_supplier_choices(case_id,owner,line,lead,reviewed,decision,evidence,view_options)
            VALUES (?,?,?,?,?,?,?,?)
            ON CONFLICT(case_id,owner,line,lead) DO UPDATE SET reviewed=excluded.reviewed,
            decision=excluded.decision,evidence=excluded.evidence,view_options=excluded.view_options""",
                   (key, owner, need.line, choice.lead, day.isoformat(), action, choice.evidence, canonical(choice.options())))
    casework.reconsider(db, owner, case, on=day)
    return {"action": action, "lead": choice.lead, "line": need.line, "contacted": False, "approved": False}


def command(tab, action, payload, *, owner, case, passports, day):
    if tab != "suppliers" or not case:
        raise PermissionGateError("Choose an active bill of materials.")
    with transaction(write=True) as db:
        original = _fetch(db, case["case_id"], owner)
        if case.get("revision") != len(original["events"]):
            raise InvalidStateTransitionError("The bill changed. Open the current shipment.")
        return decide(db, owner=owner, case=original, action=action, choice=Pick.model_validate(payload), day=day)


def workspace(db, owner, case):
    book = current()
    answers = {"research": book.register, "research_lines": [], "research_choices": {}}
    if case and not case.get("seal_hash") and not casework._paused(db, owner, case["case_id"]):
        answers["research_lines"] = [
            {"id": r["line_id"], "description": r["description"], "hs": r["hs_code"]}
            for r in casework.permitted_lines(case)]
        answers["research_choices"] = casework.choices(db, owner, case["case_id"])
        for line_choices in answers["research_choices"].values():
            for sid, decision in line_choices.items():
                f = book.firms.get(sid)
                decision["name"] = f.name if f else sid
    return answers
