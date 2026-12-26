"""FastAPI web application for the Open UAE CEPA Origin & Local Sourcing Agent."""
from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, PlainTextResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from cepa.agent import apply_swap_plan, resolve_missing_origin, run_cepa_agent
from cepa.agent_runtime import (
    InvalidStateTransitionError,
    PermissionGateError,
    approve_final_pack,
    approve_supplier_outreach,
    create_rescue_case,
    get_case,
    get_case_pack_artifacts,
    get_public_seal_verification,
    ingest_supplier_reply,
    list_cases,
    make_sample_supplier_quote_pdf,
    trigger_supplier_nudge,
)
from cepa.examples import DEMO_SCENARIOS
from cepa.intake import parse_bom_csv_or_xlsx, parse_messy_text_to_shipment, parse_uploaded_file
from cepa.pdf_pack import render_prefiling_pdf
from cepa.whatsapp_adapter import (
    handle_whatsapp_webhook_payload,
    verify_meta_signature,
    verify_whatsapp_challenge,
)
from cepa.lifecycle import (
    audit_export_doc_pack,
    build_audit_response_vault,
    compute_origin_drift_guard,
    triage_hs_candidates,
)
from cepa.mcp_server import MCP_RESOURCES, MCP_TOOLS, export_signed_rulepack, handle_mcp_jsonrpc
from cepa.models import ShipmentInput
from cepa.receipt import PUBLIC_KEY_HEX, verify_origin_receipt
from cepa.suppliers import SUPPLIER_CATALOG
from cepa.treaties import SIGNED_PENDING_CEPAS, TREATIES

ROOT = Path(__file__).resolve().parent.parent
STATIC_DIR = Path(__file__).resolve().parent / "static"
SUBMISSION_DIR = ROOT / "submission"
BENCHMARK_PATH = ROOT / "results" / "benchmark_results.json"
RULINGS_PATH = ROOT / "results" / "published_rulings_validation.json"

app = FastAPI(
    title="OriginBridge — Open UAE CEPA Origin & Local Sourcing Agent",
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)

if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
if (SUBMISSION_DIR / "deck").exists():
    app.mount("/deck/engine", StaticFiles(directory=str(SUBMISSION_DIR / "deck" / "engine")), name="deck-engine")
    app.mount("/deck/assets", StaticFiles(directory=str(SUBMISSION_DIR / "deck" / "assets")), name="deck-thumb-assets")
    app.mount("/deck/proof", StaticFiles(directory=str(SUBMISSION_DIR / "deck" / "proof")), name="deck-proof")
elif (SUBMISSION_DIR / "assets").exists():
    app.mount("/deck/assets", StaticFiles(directory=str(SUBMISSION_DIR / "assets")), name="deck-assets")


class RunRequest(BaseModel):
    shipment: ShipmentInput
    reviewer_name: str = "Export Operations Manager"
    reviewer_note: str = ""


class SwapRequest(BaseModel):
    shipment: ShipmentInput
    plan_id: str
    supplier_overrides: dict[str, str] = Field(default_factory=dict)
    reviewer_name: str = "Export Operations Manager"


class ResolveOriginRequest(BaseModel):
    shipment: ShipmentInput
    line_id: str
    origin_country: str
    origin_verified: bool = True
    supplier_name: str | None = None
    reviewer_name: str = "Export Operations Manager"


class ParseNoteRequest(BaseModel):
    raw_text: str
    use_live_llm: bool = True


class VerifyReceiptRequest(BaseModel):
    dossier_text: str
    receipt: dict[str, Any]
    public_key_hex: str
    expected_bom_sha256: str | None = None


class DriftTestRequest(BaseModel):
    shipment: ShipmentInput
    fx_shock_pct: float = Field(default=0.0, ge=0.0, le=100.0)


class HsTriageRequest(BaseModel):
    product_description: str
    corridor: str = "UAE-IN"


class AuditVaultRequest(BaseModel):
    shipment: ShipmentInput
    reviewer_name: str = "Export Operations Manager"
    supplier_declaration_ref: str = ""


@app.get("/")
def index():
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/deck")
def deck_redirect():
    return RedirectResponse(url="/deck/")


@app.get("/deck/")
def pitch_deck():
    studio_deck = SUBMISSION_DIR / "deck" / "index.html"
    if studio_deck.exists():
        return FileResponse(studio_deck)
    deck_path = SUBMISSION_DIR / "pitch_deck.html"
    if not deck_path.exists():
        raise HTTPException(status_code=404, detail="Pitch deck not found.")
    return FileResponse(deck_path)


@app.get("/deck/frames")
def pitch_deck_frames():
    p = SUBMISSION_DIR / "deck" / "frames.html"
    if not p.exists():
        raise HTTPException(status_code=404, detail="Deck frames viewer not found.")
    return FileResponse(p)


@app.get("/deck/OriginBridge_Pitch_Deck.pdf")
def pitch_deck_pdf():
    p = SUBMISSION_DIR / "OriginBridge_Pitch_Deck.pdf"
    if not p.exists():
        raise HTTPException(status_code=404, detail="Pitch deck PDF not found.")
    return FileResponse(p, media_type="application/pdf", filename="OriginBridge_Pitch_Deck.pdf")


@app.get("/deck/{filename}")
def pitch_deck_file(filename: str):
    if filename not in ("scenes.js", "deck-assets.js", "index.html", "frames.html"):
        raise HTTPException(status_code=404, detail="File not found.")
    p = SUBMISSION_DIR / "deck" / filename
    if not p.exists():
        raise HTTPException(status_code=404, detail="File not found.")
    return FileResponse(p)


@app.get("/deck-preview")
@app.get("/deck-preview/")
@app.get("/deck-preview/frames")
def deck_preview_redirect():
    return RedirectResponse(url="/deck/frames")


@app.get("/api/health")
def health():
    offline_only = os.getenv("CEPA_OFFLINE_ONLY", "0") == "1"
    live_llm = bool(os.getenv("OPENAI_API_KEY")) and not offline_only
    return {
        "ok": True,
        "service": "originbridge-cepa-agent",
        "version": "0.1.0",
        "corridors": list(TREATIES.keys()),
        "signed_pending_corridors": list(SIGNED_PENDING_CEPAS.keys()),
        "verified_suppliers": len(SUPPLIER_CATALOG),
        "offline_only": offline_only,
        "live_llm_available": live_llm,
        "openorigin_public_key_hex": PUBLIC_KEY_HEX,
    }


@app.get("/api/scenarios")
def list_scenarios():
    return {"scenarios": list(DEMO_SCENARIOS.values())}


@app.get("/api/treaties")
def list_treaties():
    return {
        "treaties": [
            {
                "corridor": t.corridor,
                "name": t.name,
                "partner_country": t.partner_country,
                "partner_name": t.partner_name,
                "in_force": t.in_force,
                "in_force_date": t.in_force_date,
                "coverage_tier": t.coverage_tier,
                "region": t.region,
                "dest_city": t.dest_city,
                "dest_code": t.dest_code,
                "chapter_citation": t.chapter_citation,
                "free_zone_article": t.free_zone_article,
                "psrs": [
                    {
                        "hs_heading": p.hs_heading,
                        "label": p.label,
                        "rule_code": p.rule_code,
                        "logic": p.logic,
                        "mfn_bcd_pct": p.mfn_bcd_pct,
                        "surcharge_on_bcd_pct": p.surcharge_on_bcd_pct,
                        "cepa_pref_pct": p.cepa_pref_pct,
                    }
                    for p in t.psrs.values()
                ],
            }
            for t in TREATIES.values()
        ],
        "signed_pending": [
            {
                "corridor": t.corridor,
                "name": t.name,
                "partner_country": t.partner_country,
                "partner_name": t.partner_name,
                "in_force": False,
                "in_force_date": t.in_force_date,
                "coverage_tier": t.coverage_tier,
                "region": t.region,
                "dest_city": t.dest_city,
                "dest_code": t.dest_code,
            }
            for t in SIGNED_PENDING_CEPAS.values()
        ],
    }


@app.get("/api/suppliers")
def list_suppliers():
    return {"suppliers": [s.model_dump() for s in SUPPLIER_CATALOG]}


@app.post("/api/run")
def run_agent_endpoint(req: RunRequest):
    return run_cepa_agent(
        req.shipment,
        reviewer_name=req.reviewer_name,
        reviewer_note=req.reviewer_note,
    )


@app.post("/api/apply-swap")
def apply_swap_endpoint(req: SwapRequest):
    try:
        updated = apply_swap_plan(req.shipment, req.plan_id, req.supplier_overrides)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return run_cepa_agent(
        updated,
        intake_meta={"mode": "local_swap_applied", "plan_id": req.plan_id, "duration_ms": 0.4},
        reviewer_name=req.reviewer_name,
        reviewer_note=f"Applied verified local supplier swap plan {req.plan_id} (indicative quotes pending RFQ).",
    )


@app.post("/api/resolve-origin")
def resolve_origin_endpoint(req: ResolveOriginRequest):
    try:
        updated = resolve_missing_origin(
            req.shipment,
            line_id=req.line_id,
            origin_country=req.origin_country,
            origin_verified=req.origin_verified,
            supplier_name=req.supplier_name,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return run_cepa_agent(
        updated,
        intake_meta={"mode": "human_origin_confirmed", "line_id": req.line_id, "duration_ms": 0.3},
        reviewer_name=req.reviewer_name,
        reviewer_note=f"Confirmed origin={req.origin_country.upper()} (verified={req.origin_verified}) for {req.line_id}.",
    )


@app.post("/api/parse-note")
def parse_note_endpoint(req: ParseNoteRequest):
    if not req.raw_text.strip():
        raise HTTPException(status_code=400, detail="Input text cannot be empty.")
    t0 = time.perf_counter()
    shipment, meta = parse_messy_text_to_shipment(req.raw_text, use_live_llm=req.use_live_llm)
    meta["duration_ms"] = round((time.perf_counter() - t0) * 1000.0, 1)
    return run_cepa_agent(shipment, intake_meta=meta)


@app.post("/api/upload-bom")
async def upload_bom_endpoint(
    file: UploadFile = File(...),
    corridor: str = Form("UAE-IN"),
    exporter_name: str = Form("Dubai Exporter"),
    exporter_zone: str = Form("Jebel Ali Free Zone, Dubai, UAE"),
    product_name: str = Form("Uploaded Export Product"),
    product_hs_code: str = Form("3304.99"),
    fob_value_aed: float = Form(500000.0),
    manufacturing_operation: str = Form("substantial_manufacturing"),
    use_live_llm: bool = Form(True),
):
    raw = await file.read()
    if len(raw) > 10 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Uploaded file exceeds 10 MB limit.")
    t0 = time.perf_counter()
    try:
        shipment, meta = parse_uploaded_file(
            raw,
            file.filename or "cost-sheet.csv",
            corridor=corridor,
            exporter_name=exporter_name,
            exporter_zone=exporter_zone,
            product_name=product_name,
            product_hs_code=product_hs_code,
            fob_value_aed=fob_value_aed,
            manufacturing_operation=manufacturing_operation,
            use_live_llm=use_live_llm,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    meta["mode"] = f"file_upload:{meta.get('detected_format', 'unknown')}"
    meta["filename"] = file.filename
    meta["duration_ms"] = round((time.perf_counter() - t0) * 1000.0, 1)
    return run_cepa_agent(shipment, intake_meta=meta)


@app.post("/api/verify-receipt")
def verify_receipt_endpoint(req: VerifyReceiptRequest):
    return verify_origin_receipt(
        dossier_text=req.dossier_text,
        receipt=req.receipt,
        public_key_hex=req.public_key_hex,
        expected_bom_sha256=req.expected_bom_sha256,
    )


@app.get("/api/benchmark")
def get_benchmark():
    if not BENCHMARK_PATH.exists():
        return JSONResponse({"available": False, "message": "Benchmark results not yet generated."})
    data = json.loads(BENCHMARK_PATH.read_text(encoding="utf-8"))
    return {"available": True, **data}


# --- Open-Source Protocol Surfaces: Streamable HTTP MCP (/mcp) & Versioned Open Rule-Packs ---

@app.post("/mcp")
async def mcp_streamable_http(request: Request):
    """Streamable HTTP Model Context Protocol (MCP) JSON-RPC 2.0 endpoint."""
    try:
        payload = await request.json()
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Invalid JSON-RPC payload: {exc}") from exc
    if isinstance(payload, list):
        return JSONResponse([handle_mcp_jsonrpc(item) for item in payload])
    return JSONResponse(handle_mcp_jsonrpc(payload))


@app.get("/mcp")
def mcp_manifest_info():
    """Human & client discovery descriptor for the Streamable HTTP MCP endpoint."""
    return {
        "protocol": "Model Context Protocol (Streamable HTTP JSON-RPC 2.0)",
        "endpoint": "/mcp",
        "method": "POST",
        "tools": [t["name"] for t in MCP_TOOLS],
        "resources": [r["uri"] for r in MCP_RESOURCES],
        "open_source_license": "MIT",
    }


@app.get("/api/v1/rulepacks")
def get_signed_rulepacks():
    """Export versioned, SHA-256-hashed open UAE CEPA rule-packs."""
    return export_signed_rulepack()


@app.get("/api/v1/rulings-validation")
def get_rulings_validation():
    """Return auditable validation results against 6 real published official customs rulings (2022-2026)."""
    if not RULINGS_PATH.exists():
        return JSONResponse({"available": False, "message": "Published rulings validation not yet generated."})
    data = json.loads(RULINGS_PATH.read_text(encoding="utf-8"))
    return {"available": True, **data}


@app.post("/api/v1/check")
def v1_check_origin(req: RunRequest):
    """Versioned stateless REST endpoint for ERP / TMS / Dubai Trade integrations."""
    return run_cepa_agent(req.shipment, reviewer_name=req.reviewer_name, reviewer_note=req.reviewer_note)


@app.post("/api/drift-test")
def drift_test_endpoint(req: DriftTestRequest):
    """Live break-even FX/cost shock simulator for Silent Origin Drift Guard."""
    from cepa.engine import evaluate_shipment

    v = evaluate_shipment(req.shipment)
    return compute_origin_drift_guard(req.shipment, v, fx_shock_pct=req.fx_shock_pct)


@app.post("/api/triage-hs")
def triage_hs_endpoint(req: HsTriageRequest):
    """Upstream 8-digit HS code triage with adjacent Exclusion / TRQ / staging trap warnings."""
    return triage_hs_candidates(req.product_description, corridor=req.corridor)


@app.post("/api/audit-vault")
def audit_vault_endpoint(req: AuditVaultRequest):
    """Assemble 5-year CAROTAR / CEPA 30-day customs audit response vault JSON."""
    res = run_cepa_agent(req.shipment, reviewer_name=req.reviewer_name)
    from cepa.engine import evaluate_shipment

    v = evaluate_shipment(req.shipment)
    return build_audit_response_vault(
        shipment=req.shipment,
        verdict=v,
        doc_audit=res["doc_audit"],
        drift_guard=res["drift_guard"],
        dossier_text=res["dossier_text"],
        receipt_bundle=res["receipt_bundle"],
        supplier_declaration_ref=req.supplier_declaration_ref,
    )


# =====================================================================
# AUTONOMOUS TRADE-RESCUE AGENT RUNTIME, WHATSAPP CLOUD API & QR PDF
# =====================================================================

class CreateCaseRequest(BaseModel):
    shipment: ShipmentInput | None = None
    raw_whatsapp_text: str | None = None
    exporter_phone: str = "+971-50-000-0101"
    channel: str = "whatsapp_simulator"
    bank_lc_max_lead_days: int = Field(default=12, ge=1, le=180)


class ApproveOutreachRequest(BaseModel):
    approver_name: str = "Export Operations Manager"
    supplier_id: str | None = None


class SupplierReplyRequest(BaseModel):
    scenario: str | None = None  # "capaco_deadline_conflict" | "mpi_fast_verified" | "missing_origin_declaration"
    supplier_id: str | None = None
    quoted_price_aed: float | None = None
    lead_time_days: int | None = None
    origin_declaration_attached: bool | None = None
    origin_declaration_valid_until: str = "2027-12-31"
    raw_text: str = ""
    external_message_id: str | None = None


class ApprovePackRequest(BaseModel):
    approver_name: str = "Export Operations Manager"


@app.get("/api/cases")
def api_list_cases():
    return {"cases": list_cases()}


@app.post("/api/cases")
def api_create_case(req: CreateCaseRequest):
    return create_rescue_case(
        shipment=req.shipment,
        raw_whatsapp_text=req.raw_whatsapp_text,
        exporter_phone=req.exporter_phone,
        channel=req.channel,
        bank_lc_max_lead_days=req.bank_lc_max_lead_days,
    )


@app.get("/api/cases/{case_id}")
def api_get_case(case_id: str):
    try:
        return get_case(case_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.post("/api/cases/{case_id}/approve-outreach")
def api_approve_outreach(case_id: str, req: ApproveOutreachRequest):
    try:
        return approve_supplier_outreach(
            case_id,
            approver_name=req.approver_name,
            supplier_id=req.supplier_id,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except (InvalidStateTransitionError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/cases/{case_id}/supplier-reply")
def api_supplier_reply(case_id: str, req: SupplierReplyRequest):
    """Ingest a supplier PDF quote reply (real generated PDF for simulator scenarios or custom values)."""
    try:
        case_now = get_case(case_id)
        sup = case_now.get("selected_supplier") or {"name": "UAE Supplier", "zone_or_city": "Dubai, UAE"}
        target_line = next(
            (l for l in case_now["shipment"]["bom_lines"] if l["line_id"] == case_now.get("target_line_id")),
            case_now["shipment"]["bom_lines"][-1],
        )
        pdf_bytes: bytes | None = None
        fname = "supplier_quote.pdf"

        if req.scenario == "capaco_deadline_conflict":
            fname = "CAPACO-Quote-2027-Q1.pdf"
            pdf_bytes = make_sample_supplier_quote_pdf(
                supplier_name=sup["name"],
                zone=sup.get("zone_or_city", "JAFZA South, Dubai, UAE"),
                case_id=case_id,
                item_desc=target_line["description"],
                quoted_price_aed=124200.0,
                lead_time_days=18,
                origin_declaration_attached=True,
                valid_until="2027-12-31",
                extra_note="Clean-room molding queue full this week; earliest dispatch 18 days from PO.",
            )
        elif req.scenario == "mpi_fast_verified":
            fname = "ModernPlastic-DIP-Quote-SignedDecl.pdf"
            pdf_bytes = make_sample_supplier_quote_pdf(
                supplier_name=sup["name"],
                zone=sup.get("zone_or_city", "Dubai Investments Park (DIP), Dubai, UAE"),
                case_id=case_id,
                item_desc=target_line["description"],
                quoted_price_aed=126850.0,
                lead_time_days=10,
                origin_declaration_attached=True,
                valid_until="2027-12-31",
                extra_note="In-stock resin; 10-day rush dispatch from DIP ready before bank LC deadline.",
            )
        elif req.scenario == "missing_origin_declaration":
            fname = "Supplier-PriceOnly-NoOriginDecl.pdf"
            pdf_bytes = make_sample_supplier_quote_pdf(
                supplier_name=sup["name"],
                zone=sup.get("zone_or_city", "Dubai, UAE"),
                case_id=case_id,
                item_desc=target_line["description"],
                quoted_price_aed=125500.0,
                lead_time_days=10,
                origin_declaration_attached=False,
            )

        return ingest_supplier_reply(
            case_id,
            supplier_id=req.supplier_id,
            pdf_bytes=pdf_bytes,
            filename=fname,
            raw_text=req.raw_text,
            quoted_price_aed=req.quoted_price_aed,
            lead_time_days=req.lead_time_days,
            origin_declaration_attached=req.origin_declaration_attached,
            origin_declaration_valid_until=req.origin_declaration_valid_until,
            external_message_id=req.external_message_id,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionGateError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except (InvalidStateTransitionError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/cases/{case_id}/upload-quote-pdf")
async def api_upload_supplier_quote_pdf(
    case_id: str,
    file: UploadFile = File(...),
    supplier_id: str | None = Form(None),
):
    """Upload a real PDF quotation directly from a UAE supplier into the durable runtime."""
    raw = await file.read()
    if len(raw) > 5 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="PDF file exceeds 5 MB limit.")
    try:
        return ingest_supplier_reply(
            case_id,
            supplier_id=supplier_id,
            pdf_bytes=raw,
            filename=file.filename or "supplier_quote.pdf",
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionGateError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except (InvalidStateTransitionError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/cases/{case_id}/approve-pack")
def api_approve_pack(case_id: str, req: ApprovePackRequest):
    try:
        return approve_final_pack(case_id, approver_name=req.approver_name)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except InvalidStateTransitionError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/cases/{case_id}/nudge")
def api_nudge_supplier(case_id: str):
    try:
        return trigger_supplier_nudge(case_id, elapsed_hours=48)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except InvalidStateTransitionError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/cases/{case_id}/pdf")
def api_download_case_pdf(case_id: str, request: Request):
    """Render and download the Bilingual English/Arabic Certificate of Origin Pre-Filing PDF + QR Seal."""
    try:
        pack = get_case_pack_artifacts(case_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except InvalidStateTransitionError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    base_url = str(request.base_url).rstrip("/")
    if "127.0.0.1" in base_url or "testserver" in base_url:
        base_url = "https://originbridge-web-production.up.railway.app"
    elif base_url.startswith("http://") and "localhost" not in base_url:
        base_url = "https://" + base_url[len("http://"):]
    pdf_bytes = render_prefiling_pdf(pack, public_base_url=base_url)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="OriginBridge-{case_id}-PreFiling-Pack.pdf"'},
    )


@app.get("/api/verify-seal/{case_id}")
def api_verify_seal(case_id: str, seal: str = Query(default="")):
    return get_public_seal_verification(case_id, seal_prefix=seal)


@app.get("/verify/{case_id}", response_class=HTMLResponse)
def public_qr_verify_page(case_id: str, seal: str = Query(default="")):
    """Privacy-safe public QR landing page scanned by Dubai Chamber officers or customs auditors."""
    v = get_public_seal_verification(case_id, seal_prefix=seal)
    ok = bool(v.get("valid"))
    color = "#047857" if ok else "#dc2626"
    bg = "#ecfdf5" if ok else "#fef2f2"
    badge = "✓ AUTHENTIC DIGITAL SEAL VERIFIED" if ok else "✕ SEAL VERIFICATION FAILED"
    details = (
        f"""
        <div class="row"><span>Case Reference</span><strong>{v['case_id']}</strong></div>
        <div class="row"><span>Trade Corridor</span><strong>{v['corridor']}</strong></div>
        <div class="row"><span>Product Code (HS)</span><strong>{v['product_hs_code']}</strong></div>
        <div class="row"><span>Eligibility Status</span><strong>{v['verdict_status']} ({v['local_uae_content_pct']:.1f}% / {v['required_pct']:.1f}%)</strong></div>
        <div class="row"><span>Sealed At (UTC)</span><strong>{v['sealed_at_utc']}</strong></div>
        <div class="row"><span>Document SHA-256</span><strong class="mono">{v['dossier_sha256'][:28]}…</strong></div>
        <div class="row"><span>Cost-Sheet Fingerprint</span><strong class="mono">{v['bom_sha256'][:28]}…</strong></div>
        """
        if ok
        else f"<p style='color:#991b1b;font-weight:500;'>{v.get('reason') or 'Signature or seal mismatch.'}</p>"
    )
    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>OriginBridge — Digital Seal Verification ({case_id})</title>
  <style>
    body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; background:#0b0f14; color:#111418; margin:0; padding:24px; display:flex; justify-content:center; align-items:center; min-height:100vh; box-sizing:border-box; }}
    .card {{ background:#fff; max-width:520px; width:100%; border-radius:14px; padding:26px; box-shadow:0 24px 60px rgba(0,0,0,0.45); }}
    .pill {{ display:inline-block; background:{bg}; color:{color}; border:1px solid {color}44; padding:6px 12px; border-radius:999px; font-weight:700; font-size:12px; letter-spacing:0.05em; }}
    h1 {{ margin:14px 0 6px; font-size:22px; }}
    .sub {{ color:#525b66; font-size:13.5px; margin:0 0 18px; line-height:1.5; }}
    .row {{ display:flex; justify-content:space-between; gap:12px; padding:9px 0; border-bottom:1px solid #eceae4; font-size:13px; }}
    .row span {{ color:#68707a; }}
    .mono {{ font-family: ui-monospace, monospace; font-size:12px; }}
    .notice {{ margin-top:16px; background:#f8f6f2; border:1px solid #e4e0d8; border-radius:8px; padding:11px 13px; font-size:12px; color:#4b5563; line-height:1.45; }}
  </style>
</head>
<body>
  <div class="card">
    <span class="pill">{badge}</span>
    <h1>OriginBridge Seal Check</h1>
    <p class="sub">Privacy-safe integrity check for Certificate of Origin Pre-Filing Packs. Supplier names, unit prices, and margins are never disclosed here.</p>
    {details}
    <div class="notice"><strong>Official Notice:</strong> Pre-Filing Evidence Pack only — not an official Certificate of Origin. Final certificates are issued through the UAE Ministry of Economy / Dubai Chamber portal.</div>
  </div>
</body>
</html>"""
    return HTMLResponse(content=html, status_code=200 if ok else 404)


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
        raise HTTPException(status_code=400, detail=f"Invalid webhook JSON: {exc}") from exc
    return handle_whatsapp_webhook_payload(payload)


