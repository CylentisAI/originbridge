"""OriginBridge public sandbox, isolated case review and read-only APIs."""
from __future__ import annotations

import base64
import html
import io
import json
import os
from pathlib import Path
import re
import secrets
import time
from typing import Any, Literal
from urllib.parse import urlsplit
from zipfile import ZipFile, ZIP_DEFLATED

from fastapi import FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, PlainTextResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from starlette.concurrency import run_in_threadpool

from cepa import __version__
from cepa.agent import apply_swap_plan, resolve_missing_origin, run_cepa_agent
from cepa.agent_runtime import (
    approve_final_pack, approve_supplier_outreach, confirm_evidence, create_rescue_case,
    get_public_seal_verification, ingest_supplier_reply, trigger_supplier_nudge, update_documents,
    return_for_correction, respond_to_correction,
)
from cepa.case_store import (
    InvalidStateTransitionError, PermissionGateError, clear_case, get_case,
    get_case_pack_artifacts, get_quote_pdf, list_cases, owner_digest,
)
from cepa.desk import answer
from cepa.documents import DocumentEdit, DocumentFields, revise_documents
from cepa.reviewer import CorrectionFile, CorrectionImport, ReturnResponse, inspect_request, render_copy
from cepa.engine import evaluate_shipment
from cepa.examples import DEMO_SCENARIOS
from cepa.intake import parse_messy_text_to_shipment, parse_uploaded_file
from cepa.lifecycle import build_audit_response_vault, compute_origin_drift_guard, triage_hs_candidates
from cepa.mcp_server import MCP_RESOURCES, MCP_TOOLS, export_signed_rulepack, handle_mcp_jsonrpc, inspect_schedule
from cepa.models import ShipmentInput
from cepa.receipt import KEY_MODE, PUBLIC_KEY_HEX, verify_origin_receipt
from cepa.schedules import MANIFEST
from cepa.suppliers import RESEARCH_LEADS, SUPPLIER_CATALOG
from cepa.treaties import RESEARCH_ONLY, TREATIES
from cepa.whatsapp_adapter import handle_whatsapp_webhook_payload, verify_meta_signature, verify_whatsapp_challenge

ROOT = Path(__file__).resolve().parent.parent
STATIC = ROOT / "cepa" / "static"
DECK = ROOT / "submission"
COOKIE = "ob_session"
PUBLIC_HOST = "originbridge-web-production.up.railway.app"
MAX_BODY = 5 * 1024 * 1024
app = FastAPI(title="OriginBridge · Shipment review sandbox", version=__version__, redoc_url=None)
app.mount("/static", StaticFiles(directory=str(STATIC)), name="static")

# Only reviewed presentation assets are reachable. A file saved beside them
# (e.g. an original pitch, outtake or private notes) is never published by name.
PUBLIC_MEDIA = frozenset({
    "hero-dubai-port.jpg", "OriginBridge_Demo.mp4", "OriginBridge_Demo.vtt",
    "deck.css", "deck-data.js", "deck.js",
    *(f"slide-{n:02d}.png" for n in range(1, 15)),
})


@app.api_route("/deck/assets/{asset}", methods=["GET", "HEAD"], include_in_schema=False)
def presentation_asset(asset: str):
    if asset not in PUBLIC_MEDIA:
        raise HTTPException(404, "Unknown presentation asset.")
    folder = (DECK / "assets").resolve()
    target = (folder / asset).resolve()
    if target.parent != folder or not target.is_file():
        raise HTTPException(404, "Presentation asset unavailable.")
    mime = {".vtt": "text/vtt", ".js": "text/javascript", ".css": "text/css",
            ".mp4": "video/mp4", ".png": "image/png", ".jpg": "image/jpeg"}
    return FileResponse(target, media_type=mime[target.suffix])


def _base_url(req):
    env = os.getenv("ORIGINBRIDGE_PUBLIC_URL", "").rstrip("/")
    if env:
        return env
    if req.url.hostname in ("localhost", "127.0.0.1", "testserver", "::1"):
        return str(req.base_url).rstrip("/")
    return "https://" + PUBLIC_HOST


@app.middleware("http")
async def sandbox_boundary(req: Request, call_next):
    path = req.url.path
    own = urlsplit(_base_url(req))
    if req.method not in ("GET", "HEAD", "OPTIONS"):
        origin = req.headers.get("origin")
        if origin and origin.rstrip("/") not in (_base_url(req), str(req.base_url).rstrip("/")):
            return JSONResponse({"detail": "Use the same OriginBridge origin."}, status_code=403)
        length = req.headers.get("content-length")
        if length is None and req.method == "DELETE":
            length = "0"
        if length is None:
            return JSONResponse({"detail": "Supply a content length."}, status_code=411)
        if not re.fullmatch("[0-9]{1,10}", length) or int(length) > MAX_BODY:
            return JSONResponse({"detail": "Request too large."}, status_code=413)
    token = req.cookies.get(COOKIE, "")
    create_session = path.startswith("/api/cases") and not re.fullmatch("[A-Za-z0-9_-]{43}", token)
    if create_session:
        token = secrets.token_urlsafe(32)
    req.state.owner = owner_digest("web:" + token)
    response = await call_next(req)
    if create_session:
        response.set_cookie(COOKIE, token, max_age=86400, httponly=True, secure=own.scheme == "https",
                            samesite="strict", path="/api/cases")
    if path.startswith(("/api/", "/verify/", "/mcp")):
        response.headers["Cache-Control"] = "no-store"
    else:
        response.headers["Cache-Control"] = "no-cache"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    if "Content-Security-Policy" not in response.headers and not path.startswith("/docs"):
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; "
            "font-src 'self' data:; script-src 'self'; connect-src 'self'; object-src 'none'; "
            "frame-ancestors 'self'; base-uri 'none'; form-action 'self'"
        )
    return response


@app.exception_handler(KeyError)
async def missing(_, exc):
    return JSONResponse({"detail": "Unknown or expired case in this session."}, status_code=404)


@app.exception_handler(PermissionGateError)
async def forbidden(_, exc):
    return JSONResponse({"detail": str(exc)}, status_code=403)


@app.exception_handler(InvalidStateTransitionError)
async def stale(_, exc):
    return JSONResponse({"detail": str(exc)}, status_code=409)


def _intake_message(exc):
    if isinstance(exc, ValidationError):
        err = exc.errors()[0]
        if "fob_value_aed" in err["loc"]:
            return "Confirm the FOB price in AED. It cannot be inferred from the cost total."
        return "Review " + ".".join(map(str, err["loc"])) + ". " + str(err["msg"])[:160]
    return str(exc)[:300]


@app.exception_handler(RequestValidationError)
async def invalid_request(_, exc):
    # Pydantic includes the entire shipment in some errors. Keep field paths
    # and messages only, including for invalid UTF-8 and non-finite JSON.
    problems = []
    for error in exc.errors()[:12]:
        location = [str(p)[:70] for p in error["loc"]]
        problems.append({"loc": location, "msg": str(error["msg"])[:180], "type": error["type"]})
    return JSONResponse({"detail": problems}, status_code=422)


@app.exception_handler(ValueError)
async def invalid(_, exc):
    return JSONResponse({"detail": _intake_message(exc)}, status_code=400)


class Inputs(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False, extra="forbid", strict=True, str_max_length=32000)


class RunRequest(Inputs):
    shipment: ShipmentInput
    reviewer_name: str = ""
    reviewer_note: str = ""


class PreviewDocuments(Inputs):
    shipment: ShipmentInput
    edit: DocumentFields


class SwapRequest(RunRequest):
    plan_id: str
    supplier_overrides: dict[str, str] = Field(default_factory=dict)


class ResolveOriginRequest(RunRequest):
    line_id: str
    origin_country: str
    origin_verified: bool = False
    supplier_name: str | None = None


class ParseNoteRequest(Inputs):
    raw_text: str = Field(min_length=4)
    use_live_llm: bool = False


class VerifyReceiptRequest(Inputs):
    dossier_text: str = Field(max_length=1700000)
    receipt: dict[str, Any]
    public_key_hex: str
    expected_bom_sha256: str | None = None


class DriftTestRequest(RunRequest):
    fx_shock_pct: float = Field(default=0.0, ge=-95.0, le=500.0)


class HsTriageRequest(Inputs):
    product_description: str = Field(min_length=1, max_length=500)
    corridor: str = "UAE-IN"


class AuditVaultRequest(RunRequest):
    supplier_declaration_ref: str = ""


class CreateCaseRequest(Inputs):
    early_sample: bool = False
    shipment: ShipmentInput | None = None
    raw_whatsapp_text: str | None = None
    bank_lc_max_lead_days: int = Field(default=12, ge=1, le=180, strict=True)


class Revision(Inputs):
    revision: int | None = Field(default=None, ge=0)


class Question(Inputs):
    question: str = Field(min_length=2, max_length=360)
    language: Literal["ar", "en", "auto"] = "auto"


class PreviewQuestion(Question):
    shipment: ShipmentInput
    days: int = Field(default=12, ge=1, le=180, strict=True)


class ApproveOutreachRequest(Revision):
    approver_name: str = Field(default="Export operations", min_length=1, max_length=90)
    supplier_id: str | None = None


class SupplierReplyRequest(Revision):
    scenario: str | None = None
    supplier_id: str | None = None
    quoted_price_aed: float | None = Field(default=None, ge=0.01, lt=1e12, multiple_of=0.01)
    lead_time_days: int | None = Field(default=None, ge=1, le=365, strict=True)
    origin_declaration_attached: bool | None = Field(default=None, strict=True)
    origin_declaration_valid_until: str | None = None
    raw_text: str = ""


class EvidenceRequest(Revision):
    quote_sha256: str
    reference: str = Field(min_length=3, max_length=140)
    valid_until: str
    checked: bool = Field(strict=True)
    fit_checked: bool = Field(default=False, strict=True)


class ApprovePackRequest(Revision):
    approver_name: str = Field(default="Export operations", min_length=1, max_length=90)
    quote_sha256: str | None = None
    acknowledge_cost: bool = Field(default=False, strict=True)
    transfer_aed: float = Field(default=0.0, ge=0.0, le=1e13, multiple_of=0.01)


@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")


@app.get("/deck")
@app.get("/deck-preview")
@app.get("/deck-preview/")
@app.get("/deck-preview/frames")
def deck_redirect():
    return RedirectResponse("/deck/")


@app.get("/deck/")
@app.get("/deck/frames")
def pitch_deck():
    return FileResponse(DECK / "pitch_deck.html")


@app.get("/deck/OriginBridge_Pitch_Deck.pdf")
def pitch_pdf():
    return FileResponse(DECK / "OriginBridge_Pitch_Deck.pdf", media_type="application/pdf")


@app.get("/teleprompter")
@app.get("/teleprompter/")
def prompts():
    return RedirectResponse("/deck/")


@app.get("/api/health")
def health():
    return {"ok": True, "version": __version__, "corridors": list(TREATIES), "research_only": len(RESEARCH_ONLY),
            "rule_version": MANIFEST["version"], "simulated_suppliers": len(SUPPLIER_CATALOG),
            "schedule_counts": MANIFEST["counts"], "outbound": False, "key_mode": KEY_MODE,
            "public_key_hex": PUBLIC_KEY_HEX, "mcp_tools": len(MCP_TOOLS)}


@app.get("/api/scenarios")
def list_scenarios():
    return {"scenarios": list(DEMO_SCENARIOS.values())}


@app.get("/api/sample-note")
def sample_note():
    return {
        "en": ("Shipment to Mumbai, India. Product HS 33049990\nFOB AED 650,000\nEXW AED 620,000\n"
               "Peptide complex from France HS 293690 | AED 175,000\n"
               "Emulsifier from Germany HS 340242 | AED 135,000\n"
               "Fragrance made in Dubai, UAE HS 330290 | AED 54,000\n"
               "PET bottles and closures HS 392330 | AED 118,000 | origin unknown\n"
               "Printed cartons made in Dubai, UAE HS 481920 | AED 26,000"),
        "ar": ("شحنة إلى مومباي، الهند. رمز المنتج ٣٣٠٤٩٩٩٠\nقيمة التصدير ٦٥٠٬٠٠٠ درهم\nسعر المصنع ٦٢٠٬٠٠٠ درهم\n"
               "مركب من فرنسا الرمز الجمركي ٢٩٣٦٩٠ | ١٧٥٬٠٠٠ درهم\n"
               "مستحلب من ألمانيا الرمز الجمركي ٣٤٠٢٤٢ | ١٣٥٬٠٠٠ درهم\n"
               "عطر صنع في دبي، الإمارات الرمز الجمركي ٣٣٠٢٩٠ | ٥٤٬٠٠٠ درهم\n"
               "عبوات الرمز الجمركي ٣٩٢٣٣٠ | ١١٨٬٠٠٠ درهم | المنشأ غير معروف\n"
               "كرتون صنع في دبي، الإمارات الرمز الجمركي ٤٨١٩٢٠ | ٢٦٬٠٠٠ درهم"),
    }


@app.get("/api/treaties")
def list_treaties():
    return {"treaties": [{"corridor": k, "name": t.name, "partner_name": t.partner_name,
                           "in_force_date": t.in_force_date, "coverage_tier": t.coverage_tier,
                           "lines": MANIFEST["counts"][t.partner_country]} for k, t in TREATIES.items()],
            "research_only": {k: v.partner_name for k, v in RESEARCH_ONLY.items()}, "notice": MANIFEST["notice"]}


@app.get("/api/suppliers")
def list_suppliers():
    return {"suppliers": [s.model_dump() for s in SUPPLIER_CATALOG], "simulated": True,
            "research_leads": RESEARCH_LEADS, "notice": "Product leads only. All quote scenarios are simulated."}


@app.post("/api/run")
@app.post("/api/v1/check")
def run_agent_endpoint(req: RunRequest):
    return run_cepa_agent(req.shipment)


@app.post("/api/check-documents")
def check_document_edits(req: PreviewDocuments):
    revised, _ = revise_documents(req.shipment, req.edit)
    return run_cepa_agent(revised)


@app.post("/api/apply-swap")
def apply_swap_endpoint(req: SwapRequest):
    return run_cepa_agent(apply_swap_plan(req.shipment, req.plan_id, req.supplier_overrides))


@app.post("/api/resolve-origin")
def resolve_origin_endpoint(req: ResolveOriginRequest):
    ship = resolve_missing_origin(req.shipment, line_id=req.line_id, origin_country=req.origin_country,
                                  origin_verified=req.origin_verified, supplier_name=req.supplier_name)
    return run_cepa_agent(ship)


def _live(opt_in):
    enabled = os.getenv("ORIGINBRIDGE_ALLOW_EXTERNAL_INTAKE", "") == "1"
    if opt_in and not enabled:
        raise ValueError("External extraction is disabled. Submit locally with use_live_llm=false.")
    return enabled and opt_in


@app.post("/api/parse-note")
def parse_note_endpoint(req: ParseNoteRequest):
    start = time.perf_counter()
    shipment, meta = parse_messy_text_to_shipment(req.raw_text, use_live_llm=_live(req.use_live_llm))
    meta["duration_ms"] = round((time.perf_counter() - start) * 1000, 2)
    return {**run_cepa_agent(shipment, intake_meta=meta), "intake": meta}


@app.post("/api/upload-bom")
def upload_bom_endpoint(
    file: UploadFile = File(...), corridor: str = Form("UAE-UNSET"), exporter_name: str = Form("Dubai Exporter"),
    exporter_zone: str = Form("Unconfirmed"), product_name: str = Form("Uploaded Export Product"),
    product_hs_code: str = Form(""), fob_value_aed: float | None = Form(None),
    manufacturing_operation: str = Form("unconfirmed"), use_live_llm: bool = Form(False),
):
    raw = file.file.read(4 * 1024 * 1024 + 1)
    start = time.perf_counter()
    try:
        shipment, meta = parse_uploaded_file(
            raw, file.filename or "cost-sheet.csv", corridor=corridor,
            exporter_name=exporter_name, exporter_zone=exporter_zone, product_name=product_name,
            product_hs_code=product_hs_code, fob_value_aed=fob_value_aed,
            manufacturing_operation=manufacturing_operation, use_live_llm=_live(use_live_llm),
        )
    except (ValueError, ValidationError) as exc:
        raise HTTPException(400, detail=_intake_message(exc)) from exc
    except Exception as exc:
        raise HTTPException(400, detail="Unreadable input. Check the file type, fields and size.") from exc
    meta["mode"] = "file_upload:" + str(meta.get("detected_format", "unknown"))
    meta["duration_ms"] = round((time.perf_counter() - start) * 1000, 2)
    return {**run_cepa_agent(shipment, intake_meta=meta), "intake": meta}


@app.post("/api/verify-receipt")
def verify_receipt_endpoint(req: VerifyReceiptRequest):
    return verify_origin_receipt(**req.model_dump())


@app.get("/trial")
@app.get("/trial/")
def review_trial():
    return FileResponse(STATIC / "trial.html", headers={
        "Content-Security-Policy": "default-src 'self'; script-src 'self'; style-src 'self'; "
        "font-src 'self'; frame-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'; object-src 'none'"
    })


@app.get("/api/exercises/desk")
def desk_exercise_info():
    from cepa.exercise import desk_exercise
    return desk_exercise()


@app.get("/api/exercises/materials")
def get_material_exercise(control: bool = False):
    from cepa.exercise import material_exercise
    return material_exercise(control)


@app.get("/api/benchmark")
@app.get("/api/v1/rulings-validation")
def get_benchmark():
    from cepa.reference_checks import run_checks
    return run_checks()


@app.get("/api/v1/rulepacks")
def get_signed_rulepacks():
    return export_signed_rulepack()


@app.get("/api/v1/rulepacks/snapshot")
def snapshot():
    return FileResponse(ROOT / "cepa" / "data" / "agreements.json.gz", media_type="application/gzip",
                        filename="originbridge-agreements.json.gz")


@app.get("/api/v1/schedule/{corridor}/{hs_code}")
def schedule_line(corridor: str, hs_code: str):
    return inspect_schedule(corridor, hs_code)


@app.post("/api/drift-test")
def drift_test_endpoint(req: DriftTestRequest):
    return compute_origin_drift_guard(req.shipment, evaluate_shipment(req.shipment), fx_shock_pct=req.fx_shock_pct)


@app.post("/api/triage-hs")
def triage_hs_endpoint(req: HsTriageRequest):
    return triage_hs_candidates(req.product_description, req.corridor)


@app.post("/api/audit-vault")
def audit_vault_endpoint(req: AuditVaultRequest):
    res = run_cepa_agent(req.shipment)
    return build_audit_response_vault(shipment=req.shipment, verdict=evaluate_shipment(req.shipment),
                                      doc_audit=res["doc_audit"], drift_guard=res["drift_guard"],
                                      dossier_text=None, receipt_bundle=None,
                                      supplier_declaration_ref=req.supplier_declaration_ref)


@app.post("/mcp")
async def mcp_streamable_http(request: Request):
    try:
        payload = await request.json()
    except Exception:
        return JSONResponse({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}}, status_code=400)
    result = await run_in_threadpool(handle_mcp_jsonrpc, payload)
    return Response(status_code=202) if result is None else JSONResponse(result)


@app.get("/mcp")
@app.get("/api/mcp")
def mcp_manifest_info(request: Request):
    if "text/event-stream" in request.headers.get("accept", ""):
        return Response(status_code=405, headers={"Allow": "POST"})
    return {"endpoint": "/mcp", "method": "POST", "access": "Read-only JSON-RPC. No approvals.",
            "tools": [t["name"] for t in MCP_TOOLS], "resources": [r["uri"] for r in MCP_RESOURCES]}


@app.get("/api/cases")
def api_list_cases(request: Request):
    return {"cases": list_cases(limit=60, owner=request.state.owner)}


@app.post("/api/cases")
def api_create_case(req: CreateCaseRequest, request: Request):
    return create_rescue_case(**{**req.model_dump(), "shipment": req.shipment}, owner=request.state.owner)


@app.get("/api/cases/{case_id}")
def api_get_case(case_id: str, request: Request):
    return get_case(case_id, owner=request.state.owner)


@app.delete("/api/cases/{case_id}")
def api_clear_case(case_id: str, request: Request):
    return clear_case(case_id, owner=request.state.owner)


@app.post("/api/ask")
def preview_question(req: PreviewQuestion):
    return answer(req.question, shipment=req.shipment, days=req.days, language=req.language)


@app.post("/api/cases/{case_id}/ask")
def case_question(case_id: str, req: Question, request: Request):
    case = get_case(case_id, owner=request.state.owner)
    return answer(req.question, case=case, language=req.language)


@app.post("/api/cases/{case_id}/documents")
def api_documents(case_id: str, req: DocumentEdit, request: Request):
    return update_documents(case_id, req, owner=request.state.owner)


@app.post("/api/cases/{case_id}/approve-outreach")
def api_approve_outreach(case_id: str, req: ApproveOutreachRequest, request: Request):
    return approve_supplier_outreach(case_id, **req.model_dump(), owner=request.state.owner)


@app.post("/api/cases/{case_id}/supplier-reply")
def api_supplier_reply(case_id: str, req: SupplierReplyRequest, request: Request):
    return ingest_supplier_reply(case_id, **req.model_dump(), owner=request.state.owner)


@app.post("/api/cases/{case_id}/upload-quote-pdf")
def api_upload_supplier_quote_pdf(case_id: str, request: Request, file: UploadFile = File(...),
                                  supplier_id: str | None = Form(None), revision: int | None = Form(None)):
    data = file.file.read(2 * 1024 * 1024 + 1)
    if len(data) > 2 * 1024 * 1024:
        raise HTTPException(413, "PDF exceeds 2 MB.")
    return ingest_supplier_reply(case_id, pdf_bytes=data, filename=file.filename or "supplier.pdf",
                                 supplier_id=supplier_id, owner=request.state.owner, revision=revision)


@app.post("/api/cases/{case_id}/confirm-evidence")
def approve_evidence(case_id: str, req: EvidenceRequest, request: Request):
    return confirm_evidence(case_id, **req.model_dump(), owner=request.state.owner)


@app.post("/api/cases/{case_id}/approve-pack")
def api_approve_pack(case_id: str, req: ApprovePackRequest, request: Request):
    return approve_final_pack(case_id, **req.model_dump(), public_base_url=_base_url(request), owner=request.state.owner)


@app.post("/api/cases/{case_id}/nudge")
def api_nudge_supplier(case_id: str, request: Request):
    return trigger_supplier_nudge(case_id, owner=request.state.owner)


@app.get("/api/cases/{case_id}/input/{index}")
def quote_input(case_id: str, index: int, request: Request):
    data = get_quote_pdf(case_id, index, owner=request.state.owner)
    return Response(base64.b64decode(data), media_type="application/pdf",
                    headers={"Content-Disposition": f'inline; filename="OriginBridge-quote-{index+1}.pdf"'})


@app.get("/api/cases/{case_id}/pdf")
def api_download_case_pdf(case_id: str, request: Request, inline: bool = False, seal: str | None = None):
    pack = get_case_pack_artifacts(case_id, owner=request.state.owner, seal=seal)
    mode = "inline" if inline else "attachment"
    return Response(base64.b64decode(pack["pdf_b64"]), media_type="application/pdf",
                    headers={"Content-Disposition": f'{mode}; filename="OriginBridge-{case_id}-review.pdf"'})


@app.post("/api/cases/{case_id}/corrections/preview")
def api_preview_corrections(case_id: str, req: CorrectionFile, request: Request):
    pack = get_case_pack_artifacts(case_id, owner=request.state.owner)
    return inspect_request(pack, pack["reviewer_copies"], req)


@app.post("/api/cases/{case_id}/corrections")
def api_corrections(case_id: str, req: CorrectionImport, request: Request):
    return return_for_correction(case_id, req, owner=request.state.owner)


@app.post("/api/cases/{case_id}/respond")
def api_respond(case_id: str, req: ReturnResponse, request: Request):
    return respond_to_correction(case_id, req, owner=request.state.owner)


@app.get("/reviewer", response_class=HTMLResponse)
def review_reader():
    # No case or session data. File reading and verification happen in the browser only.
    html, policy = render_copy(None, trusted_key=PUBLIC_KEY_HEX)
    return HTMLResponse(html, headers={"Content-Security-Policy": policy})


@app.get("/api/cases/{case_id}/reviewer/{scope}")
def api_reviewer(case_id: str, scope: Literal["chamber", "origin"], request: Request,
                 download: Literal["html", "json"] | None = None, seal: str | None = None):
    pack = get_case_pack_artifacts(case_id, owner=request.state.owner, seal=seal)
    copy = pack["reviewer_copies"][scope]
    name = f"OriginBridge-{case_id}-v{pack['version']}-{scope}"
    if download:
        mime = "application/json" if download == "json" else "text/html"
        return Response(pack["reviewer_files"][f"{scope}.{download}"], media_type=mime,
                        headers={"Content-Disposition": f'attachment; filename="{name}.{download}"'})
    html, policy = render_copy(copy, trusted_key=PUBLIC_KEY_HEX)
    return HTMLResponse(html, headers={"Content-Security-Policy": policy})


@app.get("/api/cases/{case_id}/bundle")
def api_download_bundle(case_id: str, request: Request, seal: str | None = None):
    pack = get_case_pack_artifacts(case_id, owner=request.state.owner, seal=seal)
    bundle = pack["receipt_bundle"]
    result = io.BytesIO()
    with ZipFile(result, mode="w", compression=ZIP_DEFLATED) as archive:
        archive.writestr("review.pdf", base64.b64decode(pack["pdf_b64"]))
        archive.writestr("dossier.json", pack["dossier_text"])
        archive.writestr("receipt.json", json.dumps(bundle["receipt"], indent=2))
        archive.writestr("public-key.txt", bundle["public_key_hex"])
        archive.writestr("VERIFY.txt",
                         "OriginBridge simulation record. Keep private. No certificate or filing.\n"
                         "This ZIP and review.pdf contain private costs. Do not forward the whole archive.\n"
                         "Review the appropriate file in reviewer/ before sharing only that copy.\n"
                         "chamber = non-preferential invoice review. origin = preferential origin review.\n"
                         "HTML works offline. The matching JSON opens locally in /reviewer on OriginBridge.\n"
                         "A recipient can save a request for the exporter. No automatic delivery.\n"
                         "Confirm your trusted public-key fingerprint independently.\n"
                         "Use tools/verify_origin_receipt.py from a trusted OriginBridge checkout with cryptography installed.\n"
                         "python verify_origin_receipt.py dossier.json receipt.json public-key.txt review.pdf --reviewers reviewer\n"
                         "This checks file integrity for the record, PDF and reviewer files. Identity, eligibility and rates require separate checks.\n"
                         "The session QR can expire. Offline verification does not depend on this service.\n")
        for filename, data in pack["reviewer_files"].items():
            archive.writestr("reviewer/" + filename, data)
        for q in pack["quotes"]:
            if q.get("input_url"):
                data = pack["sample_pdfs"][str(q["index"])]
                archive.writestr(f"sample-inputs/quote-{q['index']+1}.pdf", base64.b64decode(data))
    return Response(result.getvalue(), media_type="application/zip",
                    headers={"Content-Disposition": f'attachment; filename="OriginBridge-{case_id}-evidence.zip"'})


@app.get("/api/verify-seal/{case_id}")
def api_verify_seal(case_id: str, seal: str = Query(default="", max_length=96)):
    return get_public_seal_verification(case_id, seal_prefix=seal)


@app.get("/verify/{case_id}", response_class=HTMLResponse)
def public_qr_verify_page(case_id: str, seal: str = Query(default="", max_length=96)):
    result = get_public_seal_verification(case_id, seal_prefix=seal)
    valid = result["valid"]
    title = "Stored record matches" if valid else "Record unavailable"
    arabic = "السجل المحفوظ مطابق" if valid else "تعذّر التحقق من السجل"
    if not valid:
        area = """<div class="notes">
          <p>The link may be incorrect, expired or deleted. Check the original ZIP offline using a trusted copy of the public key.</p>
          <p lang="ar" dir="rtl">قد يكون الرابط غير صحيح أو منتهي الصلاحية أو محذوفاً. افحص الأرشيف الأصلي دون اتصال باستخدام نسخة موثوقة من المفتاح العام.</p>
          </div>"""
    else:
        rows = ""
        if result["historical"]:
            title, arabic = "Earlier record matches", "نسخة سابقة مطابقة"
            rows = ('<dt>Version <span lang="ar" dir="rtl">الإصدار</span></dt>'
                    f'<dd>v{result["version"]} · A later revision was opened. '
                    '<span lang="ar" dir="rtl">فُتح إصدار أحدث.</span></dd>')
        for label, label_ar, key in [
            ("Case", "الملف", "case_id"), ("Issued at UTC", "وقت الإصدار بالتوقيت العالمي", "issued_at_utc"),
            ("Signed PDF · SHA-256", "بصمة ملف المراجعة", "pdf_sha256"),
            ("Decision record · SHA-256", "بصمة سجل القرار", "dossier_sha256"),
            ("Public key · SHA-256", "بصمة المفتاح العام", "key_sha256"),
        ]:
            rows += (f'<dt>{label} <span lang="ar" dir="rtl">{label_ar}</span></dt>'
                     f'<dd>{html.escape(result[key])}</dd>')
        area = f"""<div class="notes">
          <p>We checked the signature on the stored review. A copied QR can appear on a different file. Compare your PDF here.</p>
          <p lang="ar" dir="rtl">تحقّقنا من توقيع السجل المحفوظ. قد يُنسخ الرمز على ملف مختلف. قارن ملف المراجعة هنا.</p>
          </div>
          <section data-digest="{html.escape(result['pdf_sha256'])}">
            <label for="local-file">Check your PDF <span lang="ar" dir="rtl">تحقق من ملفك</span></label>
            <input type="file" accept="application/pdf,.pdf" id="local-file" aria-describedby="local-only">
            <div id="file-result" role="status" aria-live="polite" aria-atomic="true"></div>
            <p id="local-only">Your file stays in this browser. <span lang="ar" dir="rtl">يبقى الملف في متصفحك.</span></p>
            <noscript>Enable JavaScript for local comparison, or compare the full SHA-256 below.</noscript>
          </section>
          <details><summary>Inspect signed hashes <span lang="ar" dir="rtl">عرض البصمات</span></summary>
          <dl>{rows}</dl></details>"""
    return HTMLResponse(f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
    <meta name="viewport" content="width=device-width,initial-scale=1">
    <meta name="robots" content="noindex,nofollow"><title>{title} · OriginBridge</title>
    <link rel="icon" href="/static/logo.svg" type="image/svg+xml">
    <link rel="stylesheet" href="/static/seal.css">
    <script type="module" src="/static/seal.js"></script></head>
    <body><main>
    <header><a href="/"><img src="/static/logo.svg" width="34" height="34" alt="">OriginBridge</a>
      <span>Simulation · <span lang="ar" dir="rtl">محاكاة</span></span></header>
    <h1>{title} <span lang="ar" dir="rtl">{arabic}</span></h1>
    {area}
    <footer class="notes"><p>This checks integrity only. No supplier authentication, certificate of origin or customs approval.</p>
    <p lang="ar" dir="rtl">يتعلق التحقق بسلامة السجل فقط. لا يُثبت هوية المورّد ولا يُعد شهادة منشأ أو موافقة جمركية.</p></footer></main></body></html>""",
                        status_code=200 if valid else 404,
                        headers={"Content-Security-Policy": "default-src 'none'; img-src 'self'; font-src 'self'; "
                                 "style-src 'self'; script-src 'self'; base-uri 'none'; form-action 'none'; "
                                 "frame-ancestors 'self'; connect-src 'none'"})


@app.get("/api/webhooks/whatsapp")
def whatsapp_webhook_verify(
    hub_mode: str | None = Query(default=None, alias="hub.mode"),
    hub_verify_token: str | None = Query(default=None, alias="hub.verify_token"),
    hub_challenge: str | None = Query(default=None, alias="hub.challenge"),
):
    """Meta WhatsApp Cloud API webhook verification handshake."""
    challenge = verify_whatsapp_challenge(hub_mode, hub_verify_token, hub_challenge)
    if challenge is None:
        raise HTTPException(status_code=403, detail="WhatsApp webhook verify token mismatch.")
    return PlainTextResponse(content=challenge)


@app.post("/api/webhooks/whatsapp")
async def whatsapp_webhook_receive(request: Request):
    """Receive inbound Meta WhatsApp Cloud API messages with HMAC-SHA256 signature verification."""
    raw = await request.body()
    sig = request.headers.get("X-Hub-Signature-256")
    if not verify_meta_signature(raw, sig):
        raise HTTPException(status_code=403, detail="Invalid X-Hub-Signature-256 webhook signature.")
    try:
        payload = json.loads(raw.decode("utf-8"))
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Invalid webhook JSON.") from exc
    try:
        return await run_in_threadpool(handle_whatsapp_webhook_payload, payload)
    except (AttributeError, TypeError) as exc:
        raise HTTPException(400, detail="Malformed webhook.") from exc
