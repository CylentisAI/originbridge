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
    assert data["simulated_suppliers"] >= 18 and data["outbound"] is False
    assert client.get("/").status_code == 200
    assert len(client.get("/api/scenarios").json()["scenarios"]) >= 5
    assert len(client.get("/api/treaties").json()["treaties"]) == 20
    assert len(client.get("/api/treaties").json()["research_only"]) == 6
    directory = client.get("/api/treaties").json()
    assert len(directory["screened"]) == 20
    assert set(directory["screened"]) == {row["corridor"] for row in directory["treaties"]}
    assert all(row["national"]["shipment_screen"] for row in directory["treaties"])
    assert not set(directory["screened"]).intersection(directory["research_only"])
    assert len(client.get("/api/suppliers").json()["suppliers"]) == 20
    assert len(client.get("/api/suppliers").json()["research_leads"]) == 3


def test_full_flagship_swap_and_cli_receipt_verification(tmp_path):
    import hashlib
    import io
    from zipfile import ZipFile
    from cepa.receipt import verify_origin_receipt

    def send(path, **req):
        r = client.post(path, json=req)
        assert r.status_code == 200, r.text[:210]
        return r.json()

    ship = DEMO_SCENARIOS["skincare_india"]["shipment"]
    original = send("/api/run", shipment=ship)
    plan = original["verdict"]["swap_plans"][0]["plan_id"]
    what_if = send("/api/apply-swap", shipment=ship, plan_id=plan)
    assert what_if["verdict"]["status"] == "QUALIFIES"
    assert not what_if["receipt_bundle"] and not what_if["dossier_text"]
    c = send("/api/cases", shipment=ship)
    key = "/api/cases/" + c["case_id"]
    for _ in range(2):
        c = send(key+"/approve-outreach", supplier_id=c["selected_supplier_id"])
        c = send(key+"/supplier-reply", scenario="supplier_quote")
    c = send(key+"/approve-pack", quote_sha256=c["latest_quote"]["sha256"], acknowledge_cost=True)
    with ZipFile(io.BytesIO(client.get(key+"/bundle").content)) as archive:
        assert set(archive.namelist()) == {"review.pdf", "dossier.json", "receipt.json", "public-key.txt",
                                           "VERIFY.txt", "sample-inputs/quote-1.pdf", "sample-inputs/quote-2.pdf",
                                           "reviewer/chamber.html", "reviewer/chamber.json",
                                           "reviewer/origin.html", "reviewer/origin.json"}
        archive.extractall(tmp_path)
    pdf = tmp_path/"review.pdf"
    dossier = tmp_path/"dossier.json"
    receipt = tmp_path/"receipt.json"
    pub = tmp_path/"public-key.txt"
    args = {"dossier_text": dossier.read_text(encoding="utf-8"), "receipt": json.loads(receipt.read_text()),
            "public_key_hex": pub.read_text()}
    assert client.post("/api/verify-receipt", json=args).json()["valid"] is True
    assert not verify_origin_receipt(**args, expected_bom_sha256="0"*64)["valid"]
    assert not verify_origin_receipt(**args, pdf_bytes=b"another PDF")["valid"]
    assert hashlib.sha256(pdf.read_bytes()).hexdigest() == c["pdf_sha256"]
    assert json.loads(args["dossier_text"])["case"]["deal"]["combined_net_aed"] == 134150
    verifier = Path(__file__).resolve().parents[1]/"tools"/"verify_origin_receipt.py"
    def run(*extra):
        return subprocess.run([sys.executable, str(verifier), str(dossier), str(receipt), str(pub), str(pdf), *extra],
                              capture_output=True, text=True, check=False)
    ok = run()
    assert ok.returncode == 0 and "INTEGRITY VERIFIED" in ok.stdout
    extra = ("--reviewers", str(tmp_path/"reviewer"))
    assert "All four reviewer files match" in run(*extra).stdout
    for name in ("origin.html", "chamber.json"):
        item = tmp_path/"reviewer"/name
        data = item.read_bytes()
        item.write_bytes(data + b" ")
        result = run(*extra)
        assert result.returncode == 1 and name in result.stdout
        item.write_bytes(data)
    before = dossier.read_bytes()
    dossier.write_bytes(before + b" ")
    bad = run()
    assert bad.returncode == 1 and "TAMPER DETECTED" in bad.stdout
    dossier.write_bytes(before)
    pdf.write_bytes(pdf.read_bytes()+b" ")
    assert run().returncode == 1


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



def test_missing_fob_or_country_cannot_use_fixture_defaults():
    r = client.post("/api/parse-note", json={"raw_text": "Bottles AED 4000 from Dubai"})
    assert r.status_code == 400 and "FOB" in r.json()["detail"]
    unknown = client.post("/api/parse-note", json={"raw_text": "FOB AED 100000\nBottles AED 4000 from Dubai"}).json()
    assert unknown["verdict"]["status"] == "HOLD_SCOPE"
    assert unknown["shipment"]["product_hs_code"] == ""
    assert not unknown["shipment"]["bom_lines"][0]["origin_verified"]


def test_origin_sandbox_and_notification_transport():
    assert client.post("/api/cases", json={}, headers={"Origin":"https://outside.invalid"}).status_code == 403
    assert client.post("/mcp", json={"jsonrpc":"2.0","method":"notifications/initialized"}).status_code == 202
    assert client.get("/mcp", headers={"Accept":"text/event-stream"}).status_code == 405
    assert client.post("/mcp", json={"jsonrpc":"2.0","id":14,"method":"tools/call","params":{
        "name":"sign_openorigin_dossier","arguments":{"scenario_id":"skincare_india"}}}).json()["error"]["code"] == -32602
    assert client.post("/api/cases",json={"owner":"other"}).status_code == 422
