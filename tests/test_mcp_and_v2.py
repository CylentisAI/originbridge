"""Tests for Streamable HTTP MCP server (/mcp) and versioned signed OpenOrigin rule-packs."""
from __future__ import annotations

import json
from fastapi.testclient import TestClient

from cepa.web_app import app

client = TestClient(app)


def test_mcp_initialize_and_tools_list():
    r_init = client.post(
        "/mcp",
        json={"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"clientInfo": {"name": "pytest"}}},
    )
    assert r_init.status_code == 200
    body = r_init.json()
    assert body["result"]["serverInfo"]["name"] == "originbridge-uae-cepa"

    r_list = client.post("/mcp", json={"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
    assert r_list.status_code == 200
    tool_names = [t["name"] for t in r_list.json()["result"]["tools"]]
    assert "check_cepa_origin" in tool_names
    assert "optimize_local_swap" in tool_names
    assert "find_uae_suppliers" in tool_names
    assert "draft_bilingual_rfq" in tool_names
    assert "sign_openorigin_dossier" in tool_names
    assert len(set(tool_names)) == 11
    assert [t["name"] for t in r_list.json()["result"]["tools"] if not t["annotations"]["readOnlyHint"]] == ["sign_openorigin_dossier"]
    assert "inspect_schedule" in tool_names
    assert "verify_openorigin_receipt" in tool_names


def test_mcp_tool_calls_end_to_end():
    r_check = client.post(
        "/mcp",
        json={
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {"name": "check_cepa_origin", "arguments": {"scenario_id": "skincare_india"}},
        },
    )
    assert r_check.status_code == 200
    structured = r_check.json()["result"]["structuredContent"]
    assert structured["verdict"]["status"] == "DOES_NOT_QUALIFY"
    assert structured["verdict"]["duty_at_stake_per_shipment_aed"] == 143000.0

    r_sup = client.post(
        "/mcp",
        json={
            "jsonrpc": "2.0",
            "id": 4,
            "method": "tools/call",
            "params": {
                "name": "find_uae_suppliers",
                "arguments": {"corridor": "UAE-IN", "category": "cosmetic_packaging", "hs_code": "3923.30"},
            },
        },
    )
    assert r_sup.status_code == 200
    matches = r_sup.json()["result"]["structuredContent"]["matches"]
    assert len(matches) >= 3
    assert matches[0]["make_in_uae"] is True

    r_res = client.post(
        "/mcp",
        json={
            "jsonrpc": "2.0",
            "id": 5,
            "method": "resources/read",
            "params": {"uri": "openorigin://rulepacks/manifest"},
        },
    )
    assert r_res.status_code == 200
    rp = json.loads(r_res.json()["result"]["contents"][0]["text"])
    assert rp["schema"] == "OriginBridge/RuleManifest-1"
    assert rp["manifest"]["counts"]["IN"] == 11908 and rp["proof"]["signature_hex"]


def test_rest_v1_rulepacks():
    r = client.get("/api/v1/rulepacks")
    assert r.status_code == 200
    data = r.json()
    assert len(data["rulepack_sha256"]) == 64
    assert "UAE-IN" in data["corridors"]
    assert "UAE-AU" in data["corridors"]
