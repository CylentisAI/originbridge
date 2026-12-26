"""Standards-compliant Streamable HTTP Model Context Protocol (MCP) Server for OriginBridge.

Allows ChatGPT, Claude, Cursor, n8n, Dubai Chamber AI Hub agents, and UAE government CAIO agents
to connect directly via JSON-RPC 2.0 at POST /mcp and invoke deterministic UAE CEPA tools:
  - check_cepa_origin
  - optimize_local_swap
  - find_uae_suppliers
  - draft_bilingual_rfq
  - sign_openorigin_dossier
  - verify_openorigin_receipt
"""
from __future__ import annotations

import hashlib
import json
from typing import Any

from cepa.agent import draft_bilingual_rfq, run_cepa_agent
from cepa.engine import evaluate_shipment
from cepa.examples import DEMO_SCENARIOS
from cepa.lifecycle import (
    audit_export_doc_pack,
    compute_origin_drift_guard,
    run_multi_cepa_radar,
    triage_hs_candidates,
)
from cepa.models import ShipmentInput
from cepa.receipt import PUBLIC_KEY_HEX, build_coo_dossier_text, sign_origin_dossier, verify_origin_receipt
from cepa.schedules import FX_TO_AED, TARIFF_8DIGIT
from cepa.suppliers import SUPPLIER_CATALOG, find_qualifying_suppliers
from cepa.treaties import SIGNED_PENDING_CEPAS, TREATIES

MCP_PROTOCOL_VERSION = "2025-03-26"
SERVER_INFO = {
    "name": "originbridge-uae-cepa",
    "version": "0.2.0",
    "description": "Open-source deterministic UAE CEPA Rules of Origin, 8-digit tariff staging, Make-in-UAE supplier sourcing, and OpenOrigin/0.1 Ed25519 verification server.",
}

MCP_TOOLS: list[dict[str, Any]] = [
    {
        "name": "check_cepa_origin",
        "description": (
            "Deterministically adjudicate UAE CEPA Rules of Origin (UAE-IN, UAE-AU, UAE-TR, UAE-ID). "
            "Checks official 8-digit 2027 tariff staging, Exclusion Lists, DGFT TRQ gates, Chapter 3 "
            "Roll-Up/Absorption, Neutral/Indirect Materials, De Minimis, Insufficient Operations, and "
            "CAROTAR 2020 cross-document origin contradictions. Accepts either a full shipment object or scenario_id."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "scenario_id": {
                    "type": "string",
                    "description": "Optional built-in Dubai sample scenario id: skincare_india, valves_australia, chocolate_trap, aluminum_india, carotar_audit.",
                },
                "shipment": {
                    "type": "object",
                    "description": "Full ShipmentInput JSON (corridor, product_hs_code, fob_value_aed, bom_lines, optional supporting_docs).",
                },
            },
        },
    },
    {
        "name": "optimize_local_swap",
        "description": (
            "Run exact 0-1 Knapsack optimization over a non-qualifying UAE export BOM to find the "
            "minimum-switch-cost subset of components to source locally from verified UAE ('Make it in the Emirates') "
            "or CEPA-partner plants, maximizing Net Profit (Tariff Saved minus Estimated Switch Cost)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "scenario_id": {"type": "string"},
                "shipment": {"type": "object"},
            },
        },
    },
    {
        "name": "find_uae_suppliers",
        "description": (
            "Search verified operating UAE industrial manufacturers (JAFZA, Dubai Industrial City, DIP, KEZAD, Sharjah) "
            "and bilateral-cumulation plants in India/Australia by component category, HS prefix, and CEPA corridor."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "corridor": {"type": "string", "description": "Active UAE CEPA corridor (all 20 in force, e.g. UAE-IN, UAE-AU, UAE-MY, UAE-VN, UAE-CL, UAE-KR, UAE-EAEU, UAE-TR, UAE-ID)", "default": "UAE-IN"},
                "category": {"type": "string", "description": "e.g. cosmetic_packaging, aluminum_extrusions, valve_assemblies, food_packaging, copper_windings_cable"},
                "hs_code": {"type": "string", "description": "4- or 6-digit HS code, e.g. 3923.30"},
                "prefer_make_in_uae": {"type": "boolean", "default": True},
            },
            "required": ["category"],
        },
    },
    {
        "name": "draft_bilingual_rfq",
        "description": (
            "Generate a held-unsent bilingual English & Arabic Supplier RFQ and mandatory CEPA Supplier "
            "Origin Declaration request bound to the shipment's BOM SHA-256 hash."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "scenario_id": {"type": "string"},
                "shipment": {"type": "object"},
            },
        },
    },
    {
        "name": "sign_openorigin_dossier",
        "description": (
            "Compile a Dubai Chamber Certificate-of-Origin Evidence Dossier for a qualifying shipment "
            "and emit an offline-verifiable OpenOrigin/0.1 Ed25519 cryptographic receipt."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "shipment": {"type": "object"},
                "reviewer_name": {"type": "string", "default": "Export Compliance Officer"},
            },
            "required": ["shipment"],
        },
    },
    {
        "name": "verify_openorigin_receipt",
        "description": (
            "Independently verify an OpenOrigin/0.1 Ed25519 cryptographic CoO receipt against dossier bytes, "
            "issuer public key, and optional current BOM SHA-256 (detects tampering and stale approvals)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "dossier_text": {"type": "string"},
                "receipt": {"type": "object"},
                "public_key_hex": {"type": "string"},
                "expected_bom_sha256": {"type": "string"},
            },
            "required": ["dossier_text", "receipt", "public_key_hex"],
        },
    },
    {
        "name": "scan_all_cepa_corridors",
        "description": (
            "Multi-CEPA 0% Market Radar: evaluates a single Dubai exporter BOM simultaneously across ALL active "
            "UAE CEPA corridors (UAE-IN, UAE-AU, UAE-TR, UAE-ID) to show where the product qualifies for 0% duty today."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "scenario_id": {"type": "string"},
                "shipment": {"type": "object"},
            },
        },
    },
    {
        "name": "audit_export_doc_pack",
        "description": (
            "Pre-flight UCP 600 & CAROTAR cross-document discrepancy audit across Commercial Invoice, Packing List, "
            "Bill of Lading, Letter of Credit, and CoO (catches HS, weight, value, incoterm, consignee & carton origin conflicts)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "scenario_id": {"type": "string"},
                "shipment": {"type": "object"},
            },
        },
    },
    {
        "name": "stress_test_origin_drift",
        "description": (
            "Compute break-even foreign FX/cost headroom, test a live foreign-cost shock %, and flag expiring "
            "UAE supplier origin declarations before silent CEPA disqualification occurs."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "scenario_id": {"type": "string"},
                "shipment": {"type": "object"},
                "fx_shock_pct": {"type": "number", "default": 10.0},
            },
        },
    },
    {
        "name": "triage_hs_code",
        "description": (
            "Suggest candidate 8-digit HS codes from a plain product description with 2027 UAE CEPA tariff treatment "
            "and adjacent Exclusion List / TRQ / 10-year staging trap warnings (requires broker confirmation)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "product_description": {"type": "string"},
                "corridor": {"type": "string", "default": "UAE-IN"},
            },
            "required": ["product_description"],
        },
    },
]

MCP_RESOURCES: list[dict[str, Any]] = [
    {
        "uri": "openorigin://rulepacks/uae-cepa-2027",
        "name": "UAE CEPA 2027 Signed Open Rule-Pack (4 Corridors + 8-Digit Schedules)",
        "mimeType": "application/json",
        "description": "Versioned, SHA-256-hashed treaty PSRs, 2027 staging rates, Exclusion Lists, TRQ gates, and FX reference rates.",
    },
    {
        "uri": "openorigin://suppliers/uae-verified",
        "name": "Verified Make-in-UAE & CEPA-Partner Manufacturer Registry",
        "mimeType": "application/json",
        "description": "20 verified operating plants across JAFZA, DIC, DIP, KEZAD, Sharjah, India, and Australia.",
    },
]


def export_signed_rulepack() -> dict[str, Any]:
    """Export the versioned, SHA-256-hashed open-source UAE CEPA rule-pack JSON."""
    body = {
        "schema": "OpenOrigin-RulePack/0.1",
        "effective_year": 2027,
        "fx_to_aed": FX_TO_AED,
        "corridors": {
            cid: {
                "name": t.name,
                "partner_country": t.partner_country,
                "in_force": t.in_force,
                "in_force_date": t.in_force_date,
                "coverage_tier": t.coverage_tier,
                "region": t.region,
                "chapter_citation": t.chapter_citation,
                "de_minimis_fob_pct": t.de_minimis_fob_pct,
                "de_minimis_exw_pct": t.de_minimis_exw_pct,
                "free_zone_eligible": t.free_zone_eligible,
                "psrs": {
                    hs: {
                        "label": p.label,
                        "rule_code": p.rule_code,
                        "logic": p.logic,
                        "ctc_level": p.ctc_level,
                        "rvc_fob_pct": p.rvc_fob_build_down_pct,
                        "rvc_exw_or_buildup_pct": p.rvc_exw_or_buildup_pct,
                    }
                    for hs, p in t.psrs.items()
                },
            }
            for cid, t in TREATIES.items()
        },
        "signed_pending_ratification": {
            cid: {"name": t.name, "status": t.in_force_date, "in_force": False, "region": t.region}
            for cid, t in SIGNED_PENDING_CEPAS.items()
        },
        "tariff_8digit_schedules": [
            {
                "corridor": t.corridor,
                "hs8": t.hs8,
                "description": t.description,
                "mfn_bcd_pct": t.mfn_bcd_pct,
                "surcharge_on_bcd_pct": t.surcharge_on_bcd_pct,
                "cepa_2027_pct": t.cepa_2027_pct,
                "treatment": t.treatment,
                "staging_label": t.staging_label,
                "source_citation": t.source_citation,
            }
            for t in TARIFF_8DIGIT.values()
        ],
    }
    canonical = json.dumps(body, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return {
        "rulepack_sha256": hashlib.sha256(canonical).hexdigest(),
        "openorigin_public_key_hex": PUBLIC_KEY_HEX,
        **body,
    }


def _resolve_shipment_arg(args: dict[str, Any]) -> ShipmentInput:
    if args.get("shipment"):
        return ShipmentInput(**args["shipment"])
    sid = args.get("scenario_id") or "skincare_india"
    if sid not in DEMO_SCENARIOS:
        raise ValueError(f"Unknown scenario_id '{sid}'. Valid: {sorted(DEMO_SCENARIOS)}")
    return ShipmentInput(**DEMO_SCENARIOS[sid]["shipment"])


def _execute_tool(name: str, args: dict[str, Any]) -> dict[str, Any]:
    if name == "check_cepa_origin":
        ship = _resolve_shipment_arg(args)
        res = run_cepa_agent(ship)
        return {
            "verdict": res["verdict"],
            "telemetry": res["telemetry"],
            "trace_steps": len(res["trace"]),
        }
    if name == "optimize_local_swap":
        ship = _resolve_shipment_arg(args)
        v = evaluate_shipment(ship)
        return {
            "shipment_id": v.shipment_id,
            "status": v.status,
            "best_rvc_pct": v.best_rvc_pct,
            "required_rvc_pct": v.best_rvc_required_pct,
            "duty_at_stake_aed": v.duty_at_stake_per_shipment_aed,
            "swap_plans": [p.model_dump() for p in v.swap_plans],
        }
    if name == "find_uae_suppliers":
        corridor = args.get("corridor", "UAE-IN")
        partner = TREATIES[corridor].partner_country if corridor in TREATIES else "IN"
        matches = find_qualifying_suppliers(
            category=args.get("category", "cosmetic_packaging"),
            hs_code=args.get("hs_code", ""),
            allowed_countries={"AE", partner},
            prefer_make_in_uae=bool(args.get("prefer_make_in_uae", True)),
            limit=5,
        )
        return {"corridor": corridor, "matches": [m.model_dump() for m in matches]}
    if name == "draft_bilingual_rfq":
        ship = _resolve_shipment_arg(args)
        v = evaluate_shipment(ship)
        if not v.swap_plans:
            return {"status": v.status, "rfq_drafts": [], "message": "No local swap plan required for this shipment."}
        drafts = draft_bilingual_rfq(ship, v, v.swap_plans[0])
        return {"status": v.status, "rfq_drafts": [d.model_dump() for d in drafts]}
    if name == "sign_openorigin_dossier":
        ship = _resolve_shipment_arg(args)
        v = evaluate_shipment(ship)
        if v.status != "QUALIFIES":
            return {"signed": False, "status": v.status, "reason": f"Cannot sign CoO dossier unless status is QUALIFIES (got {v.status})."}
        reviewer = str(args.get("reviewer_name") or "Export Compliance Officer")
        dossier = build_coo_dossier_text(shipment=ship.model_dump(), verdict=v.model_dump(), reviewer_name=reviewer)
        bundle = sign_origin_dossier(
            dossier_text=dossier,
            bom_sha256=v.bom_sha256,
            rulebook_sha256=v.rulebook_sha256,
            verdict_status=v.status,
            corridor=v.corridor,
            reviewer_name=reviewer,
        )
        return {"signed": True, "dossier_text": dossier, **bundle}
    if name == "verify_openorigin_receipt":
        return verify_origin_receipt(
            dossier_text=str(args["dossier_text"]),
            receipt=dict(args["receipt"]),
            public_key_hex=str(args["public_key_hex"]),
            expected_bom_sha256=args.get("expected_bom_sha256"),
        )
    if name == "scan_all_cepa_corridors":
        ship = _resolve_shipment_arg(args)
        return run_multi_cepa_radar(ship)
    if name == "audit_export_doc_pack":
        ship = _resolve_shipment_arg(args)
        v = evaluate_shipment(ship)
        return audit_export_doc_pack(ship, v)
    if name == "stress_test_origin_drift":
        ship = _resolve_shipment_arg(args)
        v = evaluate_shipment(ship)
        return compute_origin_drift_guard(ship, v, fx_shock_pct=float(args.get("fx_shock_pct", 10.0)))
    if name == "triage_hs_code":
        return triage_hs_candidates(
            product_description=str(args.get("product_description", "")),
            corridor=str(args.get("corridor", "UAE-IN")),
        )
    raise ValueError(f"Unknown MCP tool: {name}")


def handle_mcp_jsonrpc(payload: dict[str, Any]) -> dict[str, Any]:
    """Process a single MCP Streamable HTTP JSON-RPC 2.0 request."""
    req_id = payload.get("id")
    method = payload.get("method", "")
    params = payload.get("params") or {}

    try:
        if method == "initialize":
            result = {
                "protocolVersion": MCP_PROTOCOL_VERSION,
                "capabilities": {
                    "tools": {"listChanged": False},
                    "resources": {"subscribe": False, "listChanged": False},
                },
                "serverInfo": SERVER_INFO,
            }
        elif method == "notifications/initialized":
            return {"jsonrpc": "2.0", "id": req_id, "result": {"ok": True}}
        elif method == "ping":
            result = {}
        elif method == "tools/list":
            result = {"tools": MCP_TOOLS}
        elif method == "tools/call":
            tool_name = params.get("name", "")
            tool_args = params.get("arguments") or {}
            out = _execute_tool(tool_name, tool_args)
            result = {
                "content": [{"type": "text", "text": json.dumps(out, indent=2)}],
                "structuredContent": out,
                "isError": False,
            }
        elif method == "resources/list":
            result = {"resources": MCP_RESOURCES}
        elif method == "resources/read":
            uri = params.get("uri", "")
            if uri == "openorigin://rulepacks/uae-cepa-2027":
                txt = json.dumps(export_signed_rulepack(), indent=2)
            elif uri == "openorigin://suppliers/uae-verified":
                txt = json.dumps([s.model_dump() for s in SUPPLIER_CATALOG], indent=2)
            else:
                raise ValueError(f"Unknown MCP resource URI: {uri}")
            result = {"contents": [{"uri": uri, "mimeType": "application/json", "text": txt}]}
        else:
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {"code": -32601, "message": f"Method not found: {method}"},
            }
        return {"jsonrpc": "2.0", "id": req_id, "result": result}
    except Exception as exc:
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "error": {"code": -32602, "message": str(exc)},
        }
