"""Stateless, read-only MCP tools. No supplier messages, approvals or PDF issuance."""
from __future__ import annotations

import json
from typing import Any

from cepa import __version__
from cepa.agent import draft_bilingual_rfq, run_cepa_agent
from cepa.economics import schedule_evidence
from cepa.engine import evaluate_shipment
from cepa.examples import DEMO_SCENARIOS
from cepa.lifecycle import (audit_export_doc_pack, compute_origin_drift_guard, run_multi_cepa_radar, triage_hs_candidates)
from cepa.models import ShipmentInput
from cepa.receipt import sign_manifest, verify_origin_receipt
from cepa.schedules import MANIFEST, as_of_today, lookup_tariff_8digit
from cepa.suppliers import SUPPLIER_CATALOG, find_qualifying_suppliers
from cepa.treaties import TREATIES, lookup_psr

MCP_PROTOCOL_VERSION = "2025-06-18"
SERVER_INFO = {"name": "originbridge-uae-cepa", "version": __version__}
SHIPMENT = {"shipment": {"type": "object", "description": "Structured ShipmentInput. Supply this or scenario_id."},
            "scenario_id": {"type": "string", "enum": list(DEMO_SCENARIOS)}}
CORRIDOR = {"type": "string", "enum": list(TREATIES)}
STRING = {"type": "string"}


def _tool(name, description, properties=None, required=()):
    return {"name": name, "description": description,
            "inputSchema": {"type": "object", "properties": properties or SHIPMENT,
                            "required": list(required), "additionalProperties": False},
            "annotations": {"readOnlyHint": True, "openWorldHint": False, "destructiveHint": False}}


MCP_TOOLS = [
    _tool("check_cepa_origin", "Screen declared facts against India or Australia. No legal determination."),
    _tool("optimize_local_swap", "Rank bounded sourcing scenarios and show conditional economics."),
    _tool("find_uae_suppliers", "Search the simulated sourcing catalogue.",
          {"corridor": CORRIDOR, "category": STRING, "hs_code": STRING}, ["corridor", "hs_code"]),
    _tool("draft_bilingual_rfq", "Draft English and Arabic quote requests. Never sends."),
    _tool("inspect_schedule", "Trace a specific tariff row and its product rule to the agreement snapshot.",
          {"corridor": CORRIDOR, "hs_code": STRING}, ["corridor", "hs_code"]),
    _tool("verify_openorigin_receipt", "Check record integrity against a supplied key, not origin or legal status.",
          {"dossier_text": STRING, "receipt": {"type": "object"}, "public_key_hex": STRING, "expected_bom_sha256": STRING},
          ["dossier_text", "receipt", "public_key_hex"]),
    _tool("scan_all_cepa_corridors", "Compare supported national tariff line candidates, holding unclassified destinations."),
    _tool("audit_export_doc_pack", "Compare submitted document fields and flag review items."),
    _tool("stress_test_origin_drift", "Stress foreign input costs at fixed prices.", {**SHIPMENT, "fx_shock_pct": {"type": "number"}}),
    _tool("triage_hs_code", "Find keyword leads for broker classification.",
          {"corridor": CORRIDOR, "product_description": STRING}, ["product_description", "corridor"]),
]
MCP_RESOURCES = [
    {"uri": "openorigin://rulepacks/manifest", "name": "Schedule version and official source fingerprints", "mimeType": "application/json"},
    {"uri": "openorigin://suppliers/simulation", "name": "Simulated sourcing catalogue", "mimeType": "application/json"},
]


def export_signed_rulepack() -> dict[str, Any]:
    body = {
        "schema": "OriginBridge/RuleManifest-1", "version": MANIFEST["version"], "manifest": MANIFEST,
        "corridors": {key: {"name": t.name, "in_force_date": t.in_force_date, "rule_source": t.chapter_citation,
                            "coverage": t.coverage_tier} for key, t in TREATIES.items()},
        "limits": "Original agreement schedules and restricted rule screens. Consult a broker. Counts include lines held for review.",
        "payload_path": "/api/v1/rulepacks/snapshot",
    }
    proof = sign_manifest(body)
    return {**body, "rulepack_sha256": proof["payload_sha256"], "proof": proof}


def inspect_schedule(corridor, hs_code):
    _, psr = lookup_psr(corridor, hs_code)
    today = as_of_today()
    line = lookup_tariff_8digit(corridor, hs_code, today)
    query = ShipmentInput(exporter_name="Lookup", destination_corridor=corridor, product_name="Lookup",
                          product_hs_code=hs_code, fob_value_aed=1)
    return {"rule": psr.rule_code, "evidence": schedule_evidence(query, line, psr, today),
            "notice": MANIFEST["notice"]}


def _resolve_shipment_arg(args):
    if ("shipment" in args) == ("scenario_id" in args):
        raise ValueError("Choose one named scenario or supply a shipment.")
    if "shipment" in args:
        return ShipmentInput.model_validate(args["shipment"])
    if args["scenario_id"] not in DEMO_SCENARIOS:
        raise ValueError("Unknown scenario.")
    return ShipmentInput.model_validate(DEMO_SCENARIOS[args["scenario_id"]]["shipment"])


def _execute_tool(name, args):
    spec = next((t for t in MCP_TOOLS if t["name"] == name), None)
    if not spec or not isinstance(args, dict):
        raise ValueError("Unknown tool or invalid arguments.")
    schema = spec["inputSchema"]
    if set(args) - schema["properties"].keys() or set(schema["required"]) - set(args):
        raise ValueError("Supply all required parameters and no extra fields.")
    for key, value in args.items():
        field = schema["properties"][key]
        if (field["type"] == "string" and not isinstance(value, str) or
                field["type"] == "object" and not isinstance(value, dict) or
                field["type"] == "number" and type(value) not in (int, float) or
                "enum" in field and value not in field["enum"]):
            raise ValueError(f"Invalid value for {key}.")
    if name == "find_uae_suppliers":
        corridor = args["corridor"]
        matches = find_qualifying_suppliers(category=args.get("category", ""), hs_code=args["hs_code"],
                                            allowed_countries=TREATIES[corridor].allowed_origin_countries)
        return {"corridor": corridor, "simulated": True, "matches": [m.model_dump() for m in matches]}
    if name == "inspect_schedule":
        return inspect_schedule(**args)
    if name == "verify_openorigin_receipt":
        return verify_origin_receipt(**args)
    if name == "triage_hs_code":
        return triage_hs_candidates(**args)
    shipment = _resolve_shipment_arg(args)
    if name == "check_cepa_origin":
        output = run_cepa_agent(shipment)
        return {k: output[k] for k in ("verdict", "trace", "telemetry")}
    v = evaluate_shipment(shipment)
    if name == "optimize_local_swap":
        return {"shipment_id": v.shipment_id, "status": v.status, "duty_at_stake_aed": v.duty_at_stake_per_shipment_aed,
                "swap_plans": [p.model_dump() for p in v.swap_plans]}
    if name == "draft_bilingual_rfq":
        drafts = draft_bilingual_rfq(shipment, v, v.swap_plans[0]) if v.swap_plans else []
        return {"status": v.status, "rfq_drafts": [d.model_dump() for d in drafts]}
    if name == "scan_all_cepa_corridors":
        return run_multi_cepa_radar(shipment, v)
    if name == "audit_export_doc_pack":
        return audit_export_doc_pack(shipment, v)
    if name == "stress_test_origin_drift":
        return compute_origin_drift_guard(shipment, v, fx_shock_pct=float(args.get("fx_shock_pct", 10)))
    raise ValueError("Unknown tool.")


def handle_mcp_jsonrpc(payload: dict[str, Any]):
    base = {"jsonrpc": "2.0", "id": payload.get("id") if isinstance(payload, dict) else None}

    def error(code, message):
        return {**base, "error": {"code": code, "message": message}}

    if not isinstance(payload, dict) or payload.get("jsonrpc") != "2.0" or not isinstance(payload.get("method"), str):
        return error(-32600, "Invalid request.")
    method, params = payload["method"], payload.get("params") or {}
    if "id" not in payload:
        return None
    if not isinstance(params, dict):
        return error(-32602, "Expected named parameters.")
    if method == "initialize":
        result = {"protocolVersion": MCP_PROTOCOL_VERSION,
                  "capabilities": {"tools": {"listChanged": False}, "resources": {"subscribe": False, "listChanged": False}},
                  "serverInfo": SERVER_INFO}
    elif method == "ping":
        result = {}
    elif method == "tools/list":
        result = {"tools": MCP_TOOLS}
    elif method == "tools/call":
        try:
            output = _execute_tool(params.get("name"), params.get("arguments", {}))
            result = {"content": [{"type": "text", "text": json.dumps(output, ensure_ascii=False)}],
                      "structuredContent": output, "isError": False}
        except (TypeError, ValueError, KeyError):
            return error(-32602, "Check the named tool, its required fields and the shipment format.")
    elif method == "resources/list":
        result = {"resources": MCP_RESOURCES}
    elif method == "resources/read":
        uri = params.get("uri")
        if uri == MCP_RESOURCES[0]["uri"]:
            body = export_signed_rulepack()
        elif uri == MCP_RESOURCES[1]["uri"]:
            body = [s.model_dump() for s in SUPPLIER_CATALOG]
        else:
            return error(-32002, "Resource not found.")
        result = {"contents": [{"uri": uri, "mimeType": "application/json", "text": json.dumps(body)}]}
    else:
        return error(-32601, "Method not found.")
    return {**base, "result": result}
