"""End-to-end FastAPI & standalone CLI verifier tests for OriginBridge."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from fastapi.testclient import TestClient

from cepa.examples import DEMO_SCENARIOS
from cepa.web_app import app

client = TestClient(app)


def test_health_and_catalog_routes():
    r = client.get("/api/health")
    assert r.status_code == 200
    data = r.json()
    assert data["ok"] is True
    assert "UAE-IN" in data["corridors"]
    assert "UAE-AU" in data["corridors"]
    assert data["verified_suppliers"] >= 18

    assert client.get("/").status_code == 200
    assert len(client.get("/api/scenarios").json()["scenarios"]) >= 4
    assert len(client.get("/api/treaties").json()["treaties"]) == 20
    assert len(client.get("/api/treaties").json()["signed_pending"]) == 6
    assert len(client.get("/api/suppliers").json()["suppliers"]) >= 18


def test_full_flagship_swap_and_cli_receipt_verification(tmp_path: Path):
    ship = DEMO_SCENARIOS["skincare_india"]["shipment"]
    r1 = client.post("/api/run", json={"shipment": ship})
    assert r1.status_code == 200
    d1 = r1.json()
    assert d1["verdict"]["status"] == "DOES_NOT_QUALIFY"
    plan_id = d1["verdict"]["swap_plans"][0]["plan_id"]

    # Apply recommended local UAE supplier swap
    r2 = client.post("/api/apply-swap", json={"shipment": ship, "plan_id": plan_id})
    assert r2.status_code == 200
    d2 = r2.json()
    assert d2["verdict"]["status"] == "QUALIFIES"
    assert d2["receipt_bundle"] is not None

    # Verify via API
    vr = client.post(
        "/api/verify-receipt",
        json={
            "dossier_text": d2["dossier_text"],
            "receipt": d2["receipt_bundle"]["receipt"],
            "public_key_hex": d2["receipt_bundle"]["public_key_hex"],
            "expected_bom_sha256": d2["verdict"]["bom_sha256"],
        },
    ).json()
    assert vr["valid"] is True

    # Verify via zero-app-dependency standalone CLI verifier!
    dossier_file = tmp_path / "dossier.txt"
    receipt_file = tmp_path / "receipt.openorigin.json"
    key_file = tmp_path / "issuer-key.txt"
    dossier_file.write_text(d2["dossier_text"], encoding="utf-8")
    receipt_file.write_text(json.dumps(d2["receipt_bundle"]["receipt"]), encoding="utf-8")
    key_file.write_text(d2["receipt_bundle"]["public_key_hex"], encoding="utf-8")

    verifier_script = Path(__file__).resolve().parent.parent / "tools" / "verify_origin_receipt.py"
    ok_proc = subprocess.run(
        [sys.executable, str(verifier_script), str(dossier_file), str(receipt_file), str(key_file)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert ok_proc.returncode == 0
    assert "VERIFIED AUTHENTIC" in ok_proc.stdout

    # Tamper 1 character -> CLI verifier MUST reject with non-zero exit code
    dossier_file.write_text(d2["dossier_text"].replace("0.0%", "0.1%"), encoding="utf-8")
    bad_proc = subprocess.run(
        [sys.executable, str(verifier_script), str(dossier_file), str(receipt_file), str(key_file)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert bad_proc.returncode == 1
    assert "TAMPER DETECTED" in bad_proc.stdout


def test_resolve_missing_origin_api():
    ship = DEMO_SCENARIOS["valves_australia"]["shipment"]
    r1 = client.post("/api/run", json={"shipment": ship}).json()
    assert r1["verdict"]["status"] == "HOLD_MISSING_ORIGIN_FACTS"

    r2 = client.post(
        "/api/resolve-origin",
        json={"shipment": ship, "line_id": "BOM-03", "origin_country": "AE", "origin_verified": True},
    )
    assert r2.status_code == 200
    assert r2.json()["verdict"]["status"] == "QUALIFIES"


def test_parse_note_and_csv_upload_api():
    r_note = client.post(
        "/api/parse-note",
        json={
            "raw_text": (
                "Exporting skincare HS 3304.99 to India FOB AED 500,000.\n"
                "- Active base HS 2936.90 from France AED 200,000\n"
                "- Bottles HS 3923.30 from China AED 120,000\n"
            ),
            "use_live_llm": False,
        },
    )
    assert r_note.status_code == 200
    assert r_note.json()["verdict"]["corridor"] == "UAE-IN"

    csv_payload = (
        b"line_id,description,hs_code,origin_country,supplier_name,cost_aed\n"
        b"L1,PET Bottles,3923.30,China,Ningbo Pack,115000\n"
        b"L2,Peptides,2936.90,France,Provence,210000\n"
        b"L3,Oud Oil,3302.90,UAE,Sterling DIP,55000\n"
    )
    r_up = client.post(
        "/api/upload-bom",
        files={"file": ("bom.csv", csv_payload, "text/csv")},
        data={"corridor": "UAE-IN", "product_hs_code": "3304.99", "fob_value_aed": "500000"},
    )
    assert r_up.status_code == 200
    assert len(r_up.json()["shipment"]["bom_lines"]) == 3


def test_benchmark_endpoint():
    r = client.get("/api/benchmark")
    assert r.status_code == 200
    data = r.json()
    assert data["available"] is True
    assert data["total_cases"] >= 10
