"""Independent observations generated offline by the unmodified b63f6c4 checkout."""
import json
from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from cepa.agent import apply_swap_plan
from cepa.engine import evaluate_shipment
from cepa.examples import DEMO_SCENARIOS
from cepa.models import ShipmentInput
from cepa.planning.engine import evaluate_shipment as model
from cepa.planning.examples import DEMO_SCENARIOS as ORIGINALS
from cepa.receipt import PUBLIC_KEY_HEX
from cepa.suppliers import SUPPLIER_CATALOG
from cepa.web_app import app

ORIGINAL = json.loads((Path(__file__).parent / "fixtures/restore-b63f6c4.json").read_text(encoding="utf8"))
client = TestClient(app)


def rpc(method, params, conn=client, **kwargs):
    r = conn.post("/mcp", json={"jsonrpc": "2.0", "id": 18, "method": method, "params": params}, **kwargs)
    assert r.status_code == 200
    return r.json()


def call(name, args, conn=client, **kwargs):
    r = rpc("tools/call", {"name": name, "arguments": args}, conn, **kwargs)
    assert "result" in r, r
    assert not r["result"]["isError"]
    return r["result"]["structuredContent"]


def scenario():
    return ShipmentInput.model_validate(DEMO_SCENARIOS["skincare_india"]["shipment"]).model_copy(
        update={"sourcing_mode": "directory"})


def after_swap():
    s = scenario()
    return apply_swap_plan(s, evaluate_shipment(s).swap_plans[0].plan_id)


def test_historical_inventory():
    assert [s.model_dump() for s in SUPPLIER_CATALOG] == ORIGINAL["suppliers"]
    for k, old in ORIGINAL["scenarios"].items():
        assert ShipmentInput.model_validate(old) == ShipmentInput.model_validate(ORIGINALS[k]["shipment"])
    directory = client.get("/api/suppliers").json()
    assert directory["suppliers"] == ORIGINAL["suppliers"] and not directory["simulated"]
    assert len(directory["exercises"]) == 20
    register = client.get("/api/treaties").json()
    assert [x["corridor"] for x in register["treaties"]] == ORIGINAL["markets"]
    assert [x["corridor"] for x in register["signed_pending"]] == ORIGINAL["pending"]
    assert all(t["psrs"] and t["de_minimis_article"] for t in register["treaties"])


@pytest.mark.parametrize("key", list(ORIGINAL["evidence"]))
def test_offline_planning_regression(key):
    name, market = key.split("@")
    s = ShipmentInput.model_validate(ORIGINALS[name]["shipment"]).model_copy(update={"destination_corridor": market})
    v = model(s)
    assert [
        v.status, v.best_rvc_pct, v.best_rvc_required_pct, v.duty_at_stake_per_shipment_aed,
        v.rulebook_sha256, v.bom_sha256,
        [[p.plan_id, p.net_savings_per_shipment_aed,
          [[r.supplier_id for r in z.recommended_suppliers] for z in p.swaps]] for p in v.swap_plans],
    ] == ORIGINAL["evidence"][key]


def test_protocol_resources_and_inputs():
    for version in ("2025-03-26", "2025-06-18"):
        assert rpc("initialize", {"protocolVersion": version})["result"]["protocolVersion"] == version
    tools = rpc("tools/list", {})["result"]["tools"]
    assert {t["name"] for t in tools} == set(ORIGINAL["tools"]) | {"inspect_schedule"}
    uris = rpc("resources/list", {})["result"]["resources"]
    assert set(ORIGINAL["resources"]).issubset({r["uri"] for r in uris})
    out = {uri: json.loads(rpc("resources/read", {"uri": uri})["result"]["contents"][0]["text"])
           for uri in ORIGINAL["resources"]}
    assert out["openorigin://suppliers/uae-verified"] == ORIGINAL["suppliers"]
    pack = out["openorigin://rulepacks/uae-cepa-2027"]
    assert len(pack["corridors"]) == 20 and len(pack["tariff_8digit_schedules"]) == 32
    assert pack["proof"]["signature_hex"]
    assert len(pack["signed_pending_ratification"]) == 6
    leads = call("find_uae_suppliers", {"category": "cosmetic_packaging", "prefer_make_in_uae": True})
    assert not leads["simulated"] and leads["matches"][0]["supplier_id"] == "AE-CAPACO-JAFZA"
    assert len(leads["matches"]) == 5
    assert "CAPACO" in call("draft_bilingual_rfq", {"scenario_id": "skincare_india"})["rfq_drafts"][0]["body_en"]
    assert len(call("scan_all_cepa_corridors", {"scenario_id": "skincare_india"})["corridors"]) == 20


def test_mcp_signs_and_verifies_both_profiles_and_rejects_tampering():
    assert call("verify_openorigin_receipt", ORIGINAL["legacy_signature"])["valid"]
    args = {"reviewer_name": "Offline review", "shipment": scenario().model_dump()}
    assert not call("sign_openorigin_dossier", args)["signed"]
    after = after_swap()
    args.update(shipment=after.model_dump())
    signed = call("sign_openorigin_dossier", args)
    assert signed["signed"] and signed["receipt"]["status"] == "planning_draft"
    assert signed["public_key_hex"] != PUBLIC_KEY_HEX and signed["receipt"]["pdf_sha256"] is None
    proof = {key: signed[key] for key in ("public_key_hex", "receipt", "dossier_text")}
    assert call("verify_openorigin_receipt", proof)["valid"]
    assert not call("verify_openorigin_receipt", {**proof, "dossier_text": proof["dossier_text"]+" "})["valid"]
    assert not call("verify_openorigin_receipt", {**proof, "expected_bom_sha256": "changed"})["valid"]
    assert not call("sign_openorigin_dossier", {**args, "expected_bom_sha256": "changed"})["signed"]


def test_signing_boundary(monkeypatch):
    args = {"reviewer_name": "Private demo", "shipment": after_swap().model_dump()}
    name = "sign_openorigin_dossier"
    payload = {"name": name, "arguments": args}
    remote = TestClient(app, base_url="https://demo.invalid")
    assert rpc("tools/call", payload, remote)["error"]["code"] == -32001
    monkeypatch.setenv("ORIGINBRIDGE_MCP_TOKEN", "offline-fake-token-for-policy-test")
    assert rpc("tools/call", payload)["error"]["code"] == -32001
    auth = {"Authorization": "Bearer offline-fake-token-for-policy-test"}
    assert call(name, args, remote, headers=auth)["signed"]
    rejected = {"name": name, "arguments": {**args,"dossier_text": "Do not sign arbitrary content"}}
    assert rpc("tools/call", rejected, headers=auth)["error"]["code"] == -32602
