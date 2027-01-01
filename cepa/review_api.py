"""Reviewer HTTP and MCP routes. Exporter sessions never confer guest access."""
from __future__ import annotations

from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from pydantic import Field, ValidationError

from cepa.case_store import InvalidStateTransitionError, PermissionGateError
from cepa.models import SourceInput

router = APIRouter(tags=["Scoped review"])
STATIC = Path(__file__).parent / "static"
TOKEN_HEADER = "x-originbridge-review"
DENIED = "Review access is unavailable. Request a current grant."


class Edition(SourceInput):
    version: int = Field(ge=1, le=10)


class Question(Edition):
    question: str = Field(min_length=1, max_length=600)
    line_id: str | None = Field(default=None, min_length=1, max_length=80)
    compare_to: int | None = Field(default=None, ge=1, le=10)
    language: Literal["ar", "en", "auto"] = "auto"


class Trial(Edition):
    change: dict


class Comparison(Edition):
    compare_to: int = Field(ge=1, le=10)


class Determination(Edition):
    event_id: str = Field(pattern=r"^[A-Za-z0-9_-]{16,80}$")
    decision: Literal["request_evidence", "dispute", "satisfied"]
    item: str = Field(min_length=1, max_length=100)
    line_id: str | None = Field(default=None, min_length=1, max_length=80)
    responds_to: str | None = Field(default=None, pattern=r"^[A-F0-9]{20}$")
    note: str = Field(min_length=3, max_length=500)
    # Bind the action to the inspected copy in addition to its version.
    copy_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")


_MODELS = {
    "evidence": Edition, "explain": Question, "calculation": Edition,
    "counterfactual": Trial, "changes": Comparison, "verify": Edition,
    "draft": Edition, "determine": Determination,
}
_NAMES = {
    "retrieve_review_evidence": ("evidence", "Read the evidence fields and citations in one shared signed edition."),
    "explain_submission": ("explain", "Ask an English or Arabic question about the selected edition. No decisions."),
    "inspect_review_calculation": ("calculation", "Inspect origin arithmetic, document checks and conditional economics."),
    "test_review_counterfactual": ("counterfactual", "Recalculate one supported change on a private copy. Non-binding."),
    "review_submission_changes": ("changes", "Compare two specifically shared editions, from compare_to to version."),
    "verify_submission_version": ("verify", "Check the signed edition, PDF and scoped reader. Return viewing proofs only."),
    "prepare_review_draft": ("draft", "Assemble an unsigned draft review memo from shared evidence. No sign-off or filing."),
}


def _tool(name, method, description):
    from cepa.mcp_server import _tool as build
    schema = _MODELS[method].model_json_schema()
    props = schema["properties"]
    for attr in ("line_id", "compare_to"):
        if attr in props and "anyOf" in props[attr]:
            props[attr] = props[attr]["anyOf"][0]
    if method == "counterfactual":
        from cepa.review_evidence import Change
        props["change"] = Change.model_json_schema()
    return build(name, description, props, schema["required"])


REVIEW_TOOLS = [_tool(name, *entry) for name, entry in _NAMES.items()]


def granted_tools(token):
    from cepa.review_service import grant_scope
    role = grant_scope(token)
    return [tool for tool in REVIEW_TOOLS
            if role == "calculation" or _NAMES[tool["name"]][0] not in {"calculation", "counterfactual"}]


def run_review_tool(name, args, token):
    if not token:
        raise PermissionGateError(DENIED)
    method = _NAMES[name][0]
    from cepa.review_service import guest
    return guest(token, method, _MODELS[method].model_validate(args).model_dump(exclude_none=True), via="mcp")


@router.get("/review", include_in_schema=False)
@router.get("/review/", include_in_schema=False)
def review_page():
    return FileResponse(STATIC / "review-room.html", media_type="text/html", headers={
        "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self'; font-src 'self'; "
                                   "img-src 'self'; connect-src 'self'; object-src 'none'; frame-ancestors 'none'; "
                                   "form-action 'none'; base-uri 'none'",
        "X-Frame-Options": "DENY",
    })


@router.get("/api/review")
def review_summary(request: Request):
    from cepa.review_service import guest
    return guest(request.headers.get(TOKEN_HEADER, ""), "summary", {})


@router.post("/api/review/{method}")
def review_operation(method: Literal["evidence", "explain", "calculation", "counterfactual", "changes", "verify",
                                     "draft", "determine"], payload: dict, request: Request):
    from cepa.review_service import guest
    token = request.headers.get(TOKEN_HEADER, "")
    if not token:
        raise PermissionGateError(DENIED)
    try:
        data = _MODELS[method].model_validate(payload).model_dump(exclude_none=True)
        return guest(token, method, data)
    except InvalidStateTransitionError:
        raise
    except ValidationError:
        return JSONResponse({"detail": "Check the edition and the supplied review fields."}, status_code=422)
    except (KeyError, PermissionError):
        raise PermissionGateError(DENIED) from None


@router.get("/api/review/authorities")
def roles():
    """Public institutional route notes only. No session or participant data."""
    from cepa.review_sources import directory
    return {"corridors": directory()}


@router.get("/api/cases/{case_id}/review-source/{request_id}/{evidence_id}")
def original(case_id: str, request_id: str, evidence_id: str, request: Request,
             part: Literal["file", "cover"] = "file"):
    """A reviewer grant cannot retrieve the private original or select the filename."""
    from cepa.case_store import get_case, transaction
    from cepa.review_intake import replies, source_bytes
    from cepa.review_store import init
    owner = request.state.owner
    with transaction(write=True) as db:
        init(db)
        get_case(case_id, owner=owner)
        replies(db, owner, case_id, request_id)
        source, raw = source_bytes(db, owner, case_id, request_id, evidence_id, cover=part == "cover")
    pdf = source == "supplier_pdf"
    filename = "declaration.pdf" if pdf else "cover.txt" if source == "cover" else "declaration.txt"
    return Response(raw, media_type="application/pdf" if pdf else "text/plain",
                    headers={"Content-Disposition": f'attachment; filename="{filename}"',
                             "Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff",
                             "Content-Security-Policy": "default-src 'none'; sandbox"})
