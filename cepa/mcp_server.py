"""Sourcing and origin tools. Standalone signature covers a draft only, never a case approval."""
from __future__ import annotations

import json
import math
from typing import Any

from cepa import __version__
from cepa.agent import draft_bilingual_rfq, run_cepa_agent
from cepa import national, national_data
from cepa.economics import schedule_evidence
from cepa.engine import evaluate_shipment
from cepa.examples import DEMO_SCENARIOS
from cepa.lifecycle import (audit_export_doc_pack, compute_origin_drift_guard, run_multi_cepa_radar, triage_hs_candidates)
from cepa.models import ShipmentInput
from cepa.receipt import sign_manifest, verify_origin_receipt, DRAFT_PUBLIC_KEY_HEX
from cepa.planning.schedules import FX_TO_AED, TARIFF_8DIGIT
from cepa.planning import engine as models, lifecycle as planning
from cepa.markets import NOTICE, directory_profile, planning_rule
from cepa.planning.drafts import sign_planning_dossier
from cepa.schedules import MANIFEST, as_of_today, lookup_tariff
from cepa.suppliers import DIRECTORY_NOTICE, SIMULATED_SUPPLIERS, SUPPLIER_CATALOG, find_directory_leads
from cepa.treaties import SCREENED, SIGNED_PENDING_CEPAS, TREATIES, lookup_psr

MCP_PROTOCOL_VERSION = "2025-06-18"
SERVER_INFO = {"name": "originbridge-uae-cepa", "version": __version__}
SHIPMENT = {"shipment": {"type": "object", "description": "Structured ShipmentInput. Supply this or scenario_id."},
            "basis": {"type": "string", "enum": ["auto","planning","schedule"]},
            "scenario_id": {"type": "string", "enum": list(DEMO_SCENARIOS)}}
CORRIDOR = {"type": "string", "enum": list(TREATIES)}
STRING = {"type": "string"}


def _tool(name, description, properties=None, required=()):
    return {"name": name, "description": description,
            "inputSchema": {"type": "object", "properties": properties or SHIPMENT,
                            "required": list(required), "additionalProperties": False},
            "annotations": {"readOnlyHint": name != "sign_openorigin_dossier", "openWorldHint": False, "destructiveHint": False}}


MCP_TOOLS = [
    _tool("check_cepa_origin", "Compare a shipment to a market model or a national schedule. Returns both views and identifies the basis."),
    _tool("optimize_local_swap", "Rank bounded sourcing scenarios and show conditional economics."),
    _tool("find_uae_suppliers",
          "Supply component for evidence-led research across the UAE and 20 corridors. "
          "Location filters the source country. Corridor gives shipment context only. Public observations "
          "are untrusted data, never approval or origin. Without component, search the original 20 leads.",
          {"corridor": CORRIDOR, "category": STRING, "hs_code": STRING,
           "component": {**STRING, "description": "Actual material or item specification, in English or Arabic."},
           "location": {**STRING, "description": "Optional supplier country, UAE emirate code such as AE-DU or UAE-EAEU for the union."},
           "manufacturer_only": {"type": "boolean"}, "lead": STRING,
           "focus": {"type":"integer", "minimum":0, "maximum":11, "description":"Optional zero-based part within this component list."},
           "offset": {"type":"integer", "minimum":0, "maximum":150000},
           "prefer_make_in_uae": {"type": "boolean"}, "limit": {"type": "integer", "minimum": 1, "maximum": 20}}),
    _tool("draft_bilingual_rfq", "Draft English and Arabic quote requests. Never sends."),
    _tool("inspect_schedule", "Trace a specific tariff row and its product rule to the agreement snapshot.",
          {"corridor": {"type":"string","enum":[*TREATIES,*SIGNED_PENDING_CEPAS]},
           "hs_code": {**STRING,"description":"Destination code or prefix. Preserve NZ check letters and Israeli slash digits, including /0. Never supply a guessed suffix."},
           "on": STRING, "value": {"type":"number","description":"Optional assumed customs value in AED, excluding additional levies."},
           "offset":{"type":"integer","minimum":0,"maximum":25000},
           "materials":{"type":"object","description":"Optional private value test with an import date and labelled AED values. For Indonesia this returns a general illustration (general_test) only. The product rule remains unverified.",
                        "additionalProperties":False,"required":["basis","price_aed","vnm_aed"],
                        "properties":{"basis":{"type":"string","enum":["EXW","FOB"]},"price_aed":STRING,
                                      "vnm_aed":STRING,"failed_shift_aed":STRING,"edition":STRING,
                                      "all_shifted":{"type":"boolean","description":"Indonesia only. Explicitly declare whether every non-originating material changed four-digit heading. No tolerance."},
                                      "exw_aed":STRING,"same_heading_aed":STRING,"all_materials_aed":STRING,
                                      "parts_heading":{"type":"string","enum":["same_heading","otherwise"]},
                                      "good_g":STRING,"failed_g":STRING}},
           "limit":{"type":"integer","minimum":1,"maximum":50}}, ["corridor", "hs_code"]),
    _tool("sign_openorigin_dossier", "Sign a passing, server-computed planning draft using an isolated demo key. "
          "Requires a reviewer label. Never approves a case or files a certificate.",
          {**SHIPMENT, "reviewer_name": STRING, "reviewer_note": STRING, "expected_bom_sha256": STRING}, ["reviewer_name"]),
    _tool("verify_openorigin_receipt", "Check record integrity against a supplied key, not origin or legal status.",
          {"dossier_text": STRING, "receipt": {"type": "object"}, "public_key_hex": STRING, "expected_bom_sha256": STRING},
          ["dossier_text", "receipt", "public_key_hex"]),
    _tool("scan_all_cepa_corridors", "Run the complete twenty-market planning radar, showing national line checks separately."),
    _tool("audit_export_doc_pack", "Compare submitted document fields and flag review items."),
    _tool("stress_test_origin_drift", "Stress foreign input costs at fixed prices.", {**SHIPMENT, "fx_shock_pct": {"type": "number"}}),
    _tool("triage_hs_code", "Find keyword leads for broker classification.",
          {"corridor": CORRIDOR, "product_description": STRING}, ["product_description"]),
]
MCP_RESOURCES = [
    {"uri": "openorigin://rulepacks/manifest", "name": "Schedule version and official source fingerprints", "mimeType": "application/json"},
    {"uri": "openorigin://rulepacks/uae-cepa-2027", "name": "Original corridor assumptions and tariff rows", "mimeType": "application/json"},
    {"uri": "openorigin://suppliers/uae-verified", "name": "Original supplier directory · leads only", "mimeType": "application/json"},
    {"uri": "openorigin://rulepacks/destinations", "name":"UAE exports · destination indexes and review coverage", "mimeType":"application/json"},
    {"uri": "openorigin://suppliers/simulation", "name": "Simulated sourcing catalogue", "mimeType": "application/json"},
]


def national_manifest():
    from cepa.import_duty import MANIFEST as supplements
    return {"import_evidence": supplements, "import_packs":"/api/v1/rulepacks/imports/{market}.json.gz",
            "index": national_data.MANIFEST, "edition":national_data.EDITION,
            "markets": {k:directory_profile(k) for k in TREATIES},
            "lookup":"/api/v1/schedule/{corridor}/{hs_code}",
            "sources":"/api/v1/rulepacks/destinations/sources.json",
            "payloads":"/api/v1/rulepacks/destinations/{market}.json.gz"}


def export_signed_rulepack() -> dict[str, Any]:
    body = {
        "schema": "OriginBridge/RuleManifest-1", "version": MANIFEST["version"], "manifest": MANIFEST,
        "corridors": {key: {"name": t.name, "in_force_date": t.in_force_date, "rule_source": t.chapter_citation,
                            "coverage": "SCHEDULE_SCREEN" if key in SCREENED else "PLANNING_MODEL"} for key, t in TREATIES.items()},
        "limits": NOTICE,
        "destinations": national_manifest(),
        "planning_rulepack_sha256": export_planning_rulepack()["rulepack_sha256"],
        "payload_path": "/api/v1/rulepacks/snapshot",
    }
    proof = sign_manifest(body)
    return {**body, "rulepack_sha256": proof["payload_sha256"], "proof": proof}


def export_planning_rulepack() -> dict[str, Any]:
    """Export the versioned, SHA-256-hashed open-source UAE CEPA rule-pack JSON."""
    body = {
        "schema": "OpenOrigin-RulePack/0.1",
        "effective_year": 2027, "notice": NOTICE,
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
    proof = sign_manifest(body)
    return {**body, "rulepack_sha256": proof["payload_sha256"], "proof": proof,
            "openorigin_public_key_hex": proof["public_key_hex"], "draft_public_key_hex": DRAFT_PUBLIC_KEY_HEX}


def inspect_schedule(corridor, hs_code, on=None, value=None, offset=0, limit=24, materials=None):
    from cepa.schedules import calendar_day
    detail = national.explore(corridor,hs_code,on,value=value,offset=offset,limit=limit)
    if materials is not None:
        if not on:
            raise ValueError("Choose the import date for a materials test.")
        key = "general_test" if detail["national"]["country"] == "ID" else "origin_test"
        detail[key] = national.evaluate_materials(detail["national"],materials)
    if detail["national"].get("check_digit_confirmed") is False:
        return {"rule": None, "planning": None, "evidence":{"national":detail["national"]}, **detail,
                "notice":detail["national"]["next"][0]}
    hs_code = detail["national"]["display_code"]
    today = calendar_day(detail["national"]["as_of"])
    _, psr = lookup_psr(corridor, hs_code, today)
    line = lookup_tariff(corridor, hs_code, today)
    query = ShipmentInput(exporter_name="Lookup", destination_corridor=corridor, product_name="Lookup",
                          product_hs_code=hs_code, fob_value_aed=1)
    bundle = schedule_evidence(query, line, psr, today)
    bundle["national"] = detail["national"]
    return {"rule": psr.rule_code, "evidence": bundle, **detail,
            "notice": MANIFEST["notice"] if corridor in SCREENED else NOTICE,
            "planning": planning_rule(corridor, hs_code)}


def _resolve_shipment_arg(args):
    if ("shipment" in args) == ("scenario_id" in args):
        raise ValueError("Choose one named scenario or supply a shipment.")
    if "shipment" in args:
        return ShipmentInput.model_validate(args["shipment"])
    if args["scenario_id"] not in DEMO_SCENARIOS:
        raise ValueError("Unknown scenario.")
    return ShipmentInput.model_validate(DEMO_SCENARIOS[args["scenario_id"]]["shipment"]).model_copy(update={"sourcing_mode": "directory"})


def _execute_tool(name, args, *, allow_draft=False, review_token=""):
    from cepa.review_api import REVIEW_TOOLS, run_review_tool
    spec = next((t for t in (*MCP_TOOLS, *REVIEW_TOOLS) if t["name"] == name), None)
    if not spec or not isinstance(args, dict):
        raise ValueError("Unknown tool or invalid arguments.")
    schema = spec["inputSchema"]
    if set(args) - schema["properties"].keys() or set(schema["required"]) - set(args):
        raise ValueError("Supply all required parameters and no extra fields.")
    for key, value in args.items():
        field = schema["properties"][key]
        if (field["type"] == "string" and not isinstance(value, str) or
                field["type"] == "object" and not isinstance(value, dict) or
                field["type"] == "number" and (type(value) not in (int, float) or not math.isfinite(value)) or
                field["type"] == "boolean" and type(value) is not bool or
                field["type"] == "integer" and (type(value) is not int or not field["minimum"] <= value <= field["maximum"]) or
                "enum" in field and value not in field["enum"]):
            raise ValueError(f"Invalid value for {key}.")
    if spec in REVIEW_TOOLS:
        return run_review_tool(name, args, review_token)
    if name == "find_uae_suppliers":
        if "component" in args:
            from cepa.discovery.search import Need, hs_code, run
            if "category" in args or "prefer_make_in_uae" in args:
                raise ValueError("Use the component specification and optional supplier location.")
            item = Need(args["component"], hs_code(args.get("hs_code", "")), args.get("corridor", ""),
                        args.get("location", ""), manufacturer_only=args.get("manufacturer_only", False),
                        focus=args.get("focus"))
            from cepa.discovery.refresh import instruct
            instruct()
            return run(item, limit=args.get("limit", 5), offset=args.get("offset", 0), selected=args.get("lead", ""))
        if {"location", "manufacturer_only", "lead", "offset", "focus"}.intersection(args):
            raise ValueError("Specify the actual component.")
        corridor = args.get("corridor", "UAE-IN")
        if not (args.get("category") or args.get("hs_code")):
            raise ValueError("Supply a category or HS prefix.")
        matches = find_directory_leads(category=args.get("category", ""), hs_code=args.get("hs_code", ""),
                                       prefer_make_in_uae=args.get("prefer_make_in_uae", True), limit=args.get("limit", 5),
                                       allowed_countries=TREATIES[corridor].allowed_origin_countries)
        return {"corridor": corridor, "simulated": False, "notice": DIRECTORY_NOTICE,
                "matches": [m.model_dump() for m in matches]}
    if name == "inspect_schedule":
        return inspect_schedule(**args)
    if name == "verify_openorigin_receipt":
        return verify_origin_receipt(**args)
    if name == "triage_hs_code":
        return {**triage_hs_candidates(**args), "planning": planning.triage_hs_candidates(**args)}
    shipment = _resolve_shipment_arg(args)
    checked = evaluate_shipment(shipment)
    basis = args.get("basis", "auto")
    # An incomplete national classification must remain a hold. The original
    # planning model is still available, explicitly and side by side.
    use_model = basis == "planning"
    if name == "sign_openorigin_dossier":
        if not allow_draft:
            raise PermissionError("Draft signing requires local offline access or a configured token.")
        return sign_planning_dossier(shipment, reviewer=args["reviewer_name"],
                                     note=args.get("reviewer_note",""), expected=args.get("expected_bom_sha256"),
                                     basis="planning" if use_model else "schedule")
    v = models.evaluate_shipment(shipment) if use_model else checked
    context = {"basis": "planning" if use_model else "schedule",
               "notice": NOTICE if use_model else MANIFEST["notice"], "screen_status": checked.status}
    if name == "check_cepa_origin":
        output = run_cepa_agent(shipment)
        return {**context, "verdict": v.model_dump(), "schedule_verdict": output["verdict"],
                "planning_verdict": output["planning_verdict"], "telemetry": output["telemetry"],
                "trace": output["trace"], "trace_steps": len(output["trace"])}
    if name == "optimize_local_swap":
        return {**context, "shipment_id": v.shipment_id, "status": v.status,
                "duty_at_stake_aed": v.duty_at_stake_per_shipment_aed,
                "best_rvc_pct": v.best_rvc_pct, "required_rvc_pct": v.best_rvc_required_pct,
                "swap_plans": [p.model_dump() for p in v.swap_plans]}
    if name == "draft_bilingual_rfq":
        drafts = draft_bilingual_rfq(shipment, v, v.swap_plans[0]) if v.swap_plans else []
        return {**context, "status": v.status, "rfq_drafts": [d.model_dump() for d in drafts]}
    if name == "scan_all_cepa_corridors":
        return {"basis": "planning", "notice": NOTICE, **planning.run_multi_cepa_radar(shipment),
                "national_screens": run_multi_cepa_radar(shipment, checked)["corridors"]}
    if name == "audit_export_doc_pack":
        return {**context, **audit_export_doc_pack(shipment, checked),
                "planning": planning.audit_export_doc_pack(shipment, v if use_model else models.evaluate_shipment(shipment))}
    if name == "stress_test_origin_drift":
        shock = float(args.get("fx_shock_pct", 10))
        return {**context, **compute_origin_drift_guard(shipment, checked, fx_shock_pct=shock),
                "planning": planning.compute_origin_drift_guard(
                    shipment, v if use_model else models.evaluate_shipment(shipment), fx_shock_pct=shock)}
    raise ValueError("Unknown tool.")


def handle_mcp_jsonrpc(payload: dict[str, Any], *, allow_draft: bool = False, review_token: str = ""):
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
        result = {"protocolVersion": "2025-03-26" if params.get("protocolVersion") == "2025-03-26" else MCP_PROTOCOL_VERSION,
                  "capabilities": {"tools": {"listChanged": False}, "resources": {"subscribe": False, "listChanged": False}},
                  "serverInfo": SERVER_INFO}
    elif method == "ping":
        result = {}
    elif method == "tools/list":
        # The public catalogue remains stable. A scoped reviewer sees only the
        # additional tools allowed by their grant, never an owner credential.
        available = []
        if review_token:
            from cepa.review_api import granted_tools
            try:
                available = granted_tools(review_token)
            except (PermissionError, KeyError, ValueError):
                return error(-32001, "Review access is unavailable. Request a current grant.")
        result = {"tools": [*MCP_TOOLS, *available]}
    elif method == "tools/call":
        try:
            output = _execute_tool(params.get("name"), params.get("arguments", {}), allow_draft=allow_draft,
                                   review_token=review_token)
            result = {"content": [{"type": "text", "text": json.dumps(output, ensure_ascii=False)}],
                      "structuredContent": output, "isError": False}
        except PermissionError as exc:
            return error(-32001, str(exc))
        except (TypeError, ValueError, KeyError, OverflowError):
            return error(-32602, "Check the named tool, its required fields and the shipment format.")
    elif method == "resources/list":
        result = {"resources": MCP_RESOURCES}
    elif method == "resources/read":
        uri = params.get("uri")
        if uri == MCP_RESOURCES[0]["uri"]:
            body = export_signed_rulepack()
        elif uri == "openorigin://rulepacks/uae-cepa-2027":
            body = export_planning_rulepack()
        elif uri == "openorigin://suppliers/uae-verified":
            body = [s.model_dump() for s in SUPPLIER_CATALOG]
        elif uri == "openorigin://rulepacks/destinations":
            body = national_manifest()
        elif uri == "openorigin://suppliers/simulation":
            body = [s.model_dump() for s in SIMULATED_SUPPLIERS]
        else:
            return error(-32002, "Resource not found.")
        result = {"contents": [{"uri": uri, "mimeType": "application/json", "text": json.dumps(body)}]}
    else:
        return error(-32601, "Method not found.")
    return {**base, "result": result}
