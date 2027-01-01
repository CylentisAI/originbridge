"""Private cold-start, upgrade, second startup and rollback drill.

Run with the test interpreter, a build directory from tools/release_context.py,
and the local directory containing the preserved predecessor ZIPs. The
preceding shipment build can also be included as baseline-9651309.zip.
Only isolated, generated temporary databases are used. No service runs on a port.
"""
from __future__ import annotations
from contextlib import closing
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import json
import os
import secrets
import socket
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

VERSIONS = {
    "Full-0bedf1e": "34b5916dba0b433a8539bb08b3bc5a0605dbd082011412b1f7d174e4a53804a5",
    "Improved-2b3cad8": "0c4b3c16dce507eb771dc7f023010d16d23396055b003a5cf6a3da8dcccd8d9a",
    "WhatsApp-b2e3f2a": "b64e2f699bff3f12d4794c98b9272d0e7d89903f89f9a914d0fd6c0318ea384a",
}
SHIPMENT_BUILD = "baseline-9651309"
SHIPMENT_HASH = "11e1b5caee7e70be371fd58066083597a7112703a3ab755e5e43fbdaa5a34ef5"
SAME_RULES = {"Full-0bedf1e", SHIPMENT_BUILD}


def blocked(*args, **kwargs):
    raise AssertionError("Offline rehearsal only")


def check_files(release):
    inventory = (release / "SHA256SUMS").read_text(encoding="utf8").splitlines()
    folder = release / "context"
    files = {}
    for line in inventory:
        h, path = line.split("  ", 1)
        files[path] = h
    assert len(files) == len(inventory)
    assert {path.relative_to(folder).as_posix() for path in folder.rglob("*") if path.is_file()} == set(files)
    for key, h in files.items():
        assert sha256((folder / key).read_bytes()).hexdigest() == h
    print("Verified all", len(files), "context files and no extras", flush=True)


def run_child(mode, cache):
    socket.create_connection = blocked
    # Windows implements asyncio socketpair() over loopback.
    connect = socket.socket.connect

    def loopback(sock, address):
        if isinstance(address, tuple) and address[0] in ("127.0.0.1", "::1"):
            return connect(sock, address)
        return blocked()

    socket.socket.connect = loopback
    sys.path.insert(0, str(Path.cwd()))
    from fastapi.testclient import TestClient
    from cepa.web_app import app
    from cepa import __file__ as package_file

    assert Path(package_file).resolve().parent.parent == Path.cwd()
    assert os.environ["CEPA_OFFLINE_ONLY"] == "1"

    def act(c, name, **payload):
        r = client.post(
            "/api/cases/" + c["case_id"] + "/" + name, json={"revision": c["revision"], **payload}
        )
        assert r.status_code == 200, (name, r.status_code, r.text[:160])
        return r.json()

    def created():
        response = client.post("/api/cases", json={"bank_lc_max_lead_days": 12})
        assert response.status_code == 200, response.text[:140]
        return response.json()

    def approve(c):
        return act(c, "approve-outreach", supplier_id=c["selected_supplier_id"])

    def quote(c):
        return act(c, "supplier-reply", scenario="supplier_quote", supplier_id=c["selected_supplier_id"])

    def sign(c):
        return act(c, "approve-pack", quote_sha256=c["latest_quote"]["sha256"], acknowledge_cost=True)

    def proof(case_id, seal, key):
        path = "/api/cases/" + case_id
        contents = client.get(path + "/bundle")
        assert contents.status_code == 200
        with ZipFile(BytesIO(contents.content)) as z, TemporaryDirectory() as exercise:
            files = {n: sha256(z.read(n)).hexdigest() for n in z.namelist() if n != "VERIFY.txt"}
            assert files["dossier.json"] == seal
            assert z.read("public-key.txt").decode().strip() == key
            for n in files:
                assert Path(exercise).resolve() in (Path(exercise) / n).resolve().parents
                z.extract(n, exercise)
            verifier = Path.cwd() / "tools" / "verify_origin_receipt.py"
            result = subprocess.run(
                [
                    sys.executable,
                    "-I",
                    str(verifier),
                    "dossier.json",
                    "receipt.json",
                    "public-key.txt",
                    "review.pdf",
                    "--reviewers",
                    "reviewer",
                ],
                cwd=exercise,
                capture_output=True,
                timeout=30,
            )
            assert result.returncode == 0, "Offline verification failed"
        assert sha256(client.get(path + "/pdf").content).hexdigest() == files["review.pdf"]
        verification = "/api/verify-seal/" + case_id + "?seal="
        other = TestClient(app)
        for suffix in ("", "/pdf", "/bundle"):
            assert other.get(path + suffix).status_code == 404
        assert not other.get(verification + seal[:15]).json()["valid"]
        v = other.get(verification + seal).json()
        assert v["valid"] and v["matches_running_key"] and v["dossier_sha256"] == seal
        assert v["pdf_sha256"] == files["review.pdf"]
        assert "126850" not in json.dumps(v)
        return files

    def rpc(name, args, token=None):
        r = client.post(
            "/mcp",
            headers={"Authorization": "Bearer " + token} if token else {},
            json={
                "jsonrpc": "2.0",
                "id": 18,
                "method": "tools/call",
                "params": {"name": name, "arguments": args},
            },
        )
        assert r.status_code == 200
        return r.json()

    with TestClient(app) as client:
        if mode in ("cold", "again"):
            from cepa.agent import apply_swap_plan
            from cepa.models import ShipmentInput
            from cepa.engine import evaluate_shipment
            from cepa.examples import DEMO_SCENARIOS
            from cepa.evidence_reader import extract
            from fpdf import FPDF

            info = client.get("/api/health").json()
            assert info["ok"] and info["whatsapp"] == "local" and not info["outbound"]
            assert len(info["corridors"]) == info["directory_suppliers"] == info["national_indexes"] == 20
            assert info["research_only"] == 6 and info["key_mode"] == "configured"
            from tools.discovery.collect import catalog
            from cepa.discovery.manifest import REFRESH
            # Prove that this isolated build still works with neither the
            # development checkout nor a downloaded public mirror present.
            directory = client.get("/api/suppliers").json()
            coverage = directory["research"]
            assert len(directory["suppliers"]) == coverage["original"] == 20
            assert sum(r["country"] == "AE" for r in directory["suppliers"]) == 13
            assert not coverage["source_errors"] and coverage["location_count"] == 25
            assert len(coverage["emirates"]) == 7 and coverage["corridor_count"] == 20
            assert not coverage["screen"]["clearance"]
            assert catalog().keys() == REFRESH.keys() and len(REFRESH) >= 350
            demand = {"component": "24/410 lotion pump", "location": "IN"}
            lookup = "/api/cases/ops/research"
            result = client.post(lookup, json=demand)
            assert result.status_code == 200, result.status_code
            found = result.json()
            assert not found["controls"]["contacted"]
            assert rpc("find_uae_suppliers", demand)["result"]["structuredContent"]["search_id"] == found["search_id"]
            assert rpc("find_uae_suppliers", {"hs_code": "3923"})["result"]["structuredContent"]
            shipment = created()
            assert shipment["supplier_research"]["lines"][0]["line"] == "BOM-04"
            item = {"case_id": shipment["case_id"], "revision": shipment["revision"], "line": "BOM-04"}
            search = client.post(lookup, json=item).json()
            assert len(search["parts"]) == 3 and not search["controls"]["contacted"]
            assert all(not lead["origin_confirmed"] and not lead["can_contact"] for lead in search["leads"])
            with TestClient(app) as other:
                assert other.post(lookup, json=item).status_code == 404
            for path in (
                "/",
                "/workspace",
                "/desk",
                "/reviewer",
                "/industry",
                "/operations",
                "/markets",
                "/protocol",
                "/whatsapp",
                "/deck/",
                "/deck/OriginBridge_Pitch_Deck.pdf",
                "/docs",
                "/openapi.json",
                "/api/planning/benchmark",
                "/api/planning/rulings",
                "/api/v1/rulings-validation",
                "/static/OriginBridge-shipment.xlsx",
            ):
                r = client.get(path)
                assert r.status_code == 200 and r.content, (path, r.status_code)
            assert client.get("/presenter/").status_code == 404
            assert client.get("/deck/assets/OriginBridge_2Min_Demo_FINAL.mp4").status_code == 404
            pdf = FPDF()
            pdf.add_page()
            pdf.set_font("Helvetica", size=11)
            pdf.cell(100, 9, "Control invoice 12345 for a synthetic test")
            assert "12345" in extract(bytes(pdf.output()), "synthetic.pdf")[0]
            s = ShipmentInput.model_validate(DEMO_SCENARIOS["skincare_india"]["shipment"]).model_copy(
                update={"sourcing_mode": "directory"}
            )
            s = apply_swap_plan(s, evaluate_shipment(s).swap_plans[0].plan_id)
            args = {"reviewer_name": "Local practice", "shipment": s.model_dump()}
            assert rpc("sign_openorigin_dossier", args)["error"]["code"] == -32001
            result = rpc("sign_openorigin_dossier", args, os.environ["ORIGINBRIDGE_MCP_TOKEN"])
            signed = result["result"]["structuredContent"]
            assert signed["signed"] and signed["public_key_hex"] != info["public_key_hex"]
            assert signed["receipt"]["status"] == "planning_draft"
            signed = {k: signed[k] for k in ("public_key_hex", "receipt", "dossier_text")}
            if mode == "cold":
                cache.write_text(json.dumps({"draft": signed, "case_key": info["public_key_hex"]}))
            else:
                prior = json.loads(cache.read_bytes())
                assert prior["case_key"] == info["public_key_hex"]
                assert prior["draft"]["public_key_hex"] != signed["public_key_hex"]
                assert rpc("verify_openorigin_receipt", prior["draft"])["result"]["structuredContent"][
                    "valid"
                ]
            print(
                "PASS",
                mode,
                "packaged app, component checks, owner isolation, PDF reader, 16 URLs, scoped MCP and key continuity",
                flush=True,
            )
            return
        if mode == "seed":
            sealed = sign(quote(approve(quote(approve(created())))))
            assert sealed["state"] == "PACK_GENERATED"
            live = approve(created())
            assert live["state"] == "WAITING_FOR_QUOTES"
            info = client.get("/api/health").json()
            data = dict(
                cookie=client.cookies["ob_session"],
                sealed=sealed["case_id"],
                seal=sealed["seal_hash"],
                live=live["case_id"],
                key=info["public_key_hex"],
                rev=live["revision"],
            )
            if cache.stem in SAME_RULES:
                data["previous_rules"] = live["verdict"]["rulebook_sha256"]
                data["recipients"] = live["approved_recipients"]
            data["files"] = proof(data["sealed"], data["seal"], data["key"])
            cache.write_text(json.dumps(data))
        else:
            data = json.loads(cache.read_bytes())
            client.cookies.set("ob_session", data["cookie"], domain="testserver.local", path="/api/cases")
            assert proof(data["sealed"], data["seal"], data["key"]) == data["files"]
            if mode == "upgrade" and cache.stem == SHIPMENT_BUILD:
                # A shipment opened without a desk session must gain a private
                # notebook on the regular sweep, with no action by the owner.
                from cepa.objectives import sweep
                sweep()
            current = client.get("/api/cases/" + data["live"])
            assert current.status_code == 200
            c = current.json()
            assert client.get("/api/health").json()["public_key_hex"] == data["key"]
            if mode == "restart":
                assert c["state"] == "PACK_GENERATED" and c["seal_hash"] == data["new"]
                proof(data["live"], data["new"], data["key"])
            else:
                assert c["state"] == "WAITING_FOR_QUOTES" and c["revision"] == data["rev"]
                if mode == "upgrade":
                    assert c["original_shipment"]["sourcing_mode"] == "exercise"
                    if cache.stem == SHIPMENT_BUILD:
                        report = c["supplier_research"]
                        assert not report["contacted"] and report["lines"][0]["line"] == "BOM-04"
                    if cache.stem in SAME_RULES:
                        # Unchanged Indian rulebook in the previous private build.
                        # The in-flight inquiry must retain exactly its old scope.
                        from cepa.treaties import rulebook_hash
                        ship = c["original_shipment"]
                        assert ship["destination_corridor"] == "UAE-IN"
                        assert data["previous_rules"] == rulebook_hash("UAE-IN", ship["product_hs_code"])
                        assert c["verdict"]["rulebook_sha256"] == data["previous_rules"]
                        assert not c.get("recheck_rules") and not c["can_attest"]
                        assert c["approved_recipients"] == data["recipients"] == ["AE-SAMPLE-A"]
                        held = pivot = quote(c)
                        assert len(held["quotes"]) == 1 and held["approved_recipients"] == data["recipients"]
                    else:
                        # Earlier checkpoints have replaced evidence. A reply
                        # is preserved, then a new evaluation must revoke authority.
                        assert c.get("recheck_rules") and not c["can_attest"]
                        held = quote(c)
                        assert held["state"] == "ESCALATED" and held["recheck_rules"] and len(held["quotes"]) == 1
                        pivot = act(held, "recheck-rules")
                        assert not pivot.get("recheck_rules") and pivot["approved_recipients"] == []
                    assert held["quotes"][0]["lead_time_days"] == 18 and not held["deal"]
                    assert pivot["ship_by"] == c["ship_by"] and pivot["deliver_by"] == c["deliver_by"]
                    assert pivot["quotes"] == held["quotes"] and pivot["case_id"] == c["case_id"]
                    assert pivot["selected_supplier_id"] == "AE-SAMPLE-B", (
                        pivot["state"],
                        pivot["next_action"],
                    )
                    assert pivot["state"] == "AWAITING_REPLAN_APPROVAL"
                    finished = sign(quote(approve(pivot)))
                    data["new"] = finished["seal_hash"]
                    proof(data["live"], data["new"], data["key"])
                    cache.write_text(json.dumps(data))
    print("PASS", mode, "existing seal, PDF, bundle, reviewer files, permissions, case state", flush=True)


def rehearse(release, baselines):
    check_files(release)
    package = release / "context"
    keep = ("PATH", "WINDIR", "SYSTEMROOT", "COMSPEC", "TMP", "TEMP", "PATHEXT")
    env = {k: v for k, v in os.environ.items() if k.upper() in keep}
    env.update(
        PYTHON_DOTENV_DISABLED="1",
        ORIGINBRIDGE_DEMO="0",
        CEPA_OFFLINE_ONLY="1",
        ORIGINBRIDGE_ALLOW_EXTERNAL_INTAKE="0",
        ORIGINBRIDGE_SIGNING_KEY_HEX=secrets.token_hex(32),
        ORIGINBRIDGE_MCP_TOKEN=secrets.token_urlsafe(40),
    )
    with TemporaryDirectory(prefix="ob-rehearsal-") as d:
        tmp = Path(d)
        env.update(HOME=d, USERPROFILE=d)

        def phase(folder, db, mode, cache):
            subprocess.run(
                [sys.executable, "-I", "-B", str(Path(__file__).resolve()), "child", mode, str(cache)],
                env=dict(env, ORIGINBRIDGE_DB_PATH=str(db)),
                cwd=folder,
                check=True,
                timeout=100,
            )

        for mode in ("cold", "again"):
            phase(package, tmp / "new.db", mode, tmp / "draft")
        versions = dict(VERSIONS)
        if (baselines / (SHIPMENT_BUILD + ".zip")).is_file():
            versions[SHIPMENT_BUILD] = SHIPMENT_HASH
        for version, expected in versions.items():
            print(version, flush=True)
            raw = (baselines / (version + ".zip")).read_bytes()
            assert sha256(raw).hexdigest() == expected
            old = tmp / version
            with ZipFile(BytesIO(raw)) as z:
                z.extractall(old)
            prev = tmp / (version + "-original.db")
            nextdb = tmp / (version + "-candidate.db")
            cache = tmp / (version + ".json")
            phase(old, prev, "seed", cache)
            before = sha256(prev.read_bytes()).hexdigest()
            args = [sys.executable, "-I", "-B", "tools/prepare_database.py", str(prev), str(nextdb)]
            report = json.loads(subprocess.check_output(args, cwd=package, env=env, timeout=90))
            assert report["verified"] and report["existing_content_preserved"] and report["schema_repeated"]
            assert sha256(nextdb.read_bytes()).hexdigest() == report["sha256"]
            print(
                "Tables",
                report["original_tables"],
                "to",
                report["tables"],
                "with",
                report["original_records"],
                "rows intact",
                flush=True,
            )
            assert subprocess.run(args, capture_output=True, cwd=package, env=env, timeout=30).returncode
            assert sha256(nextdb.read_bytes()).hexdigest() == report["sha256"]
            phase(package, nextdb, "upgrade", cache)
            phase(package, nextdb, "restart", cache)
            assert before == sha256(prev.read_bytes()).hexdigest()
            phase(old, prev, "rollback", cache)
            for file in (prev, nextdb):
                with closing(sqlite3.connect(file.as_uri() + "?mode=ro", uri=True)) as db:
                    assert db.execute("PRAGMA integrity_check").fetchone() == ("ok",)
                    assert not db.execute("PRAGMA foreign_key_check").fetchall()
    print("PASS", len(versions), "upgrades, restarts and restorations. Temporary fixture removed.", flush=True)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Rehearsal assertions must be enabled")
    if len(sys.argv) > 1 and sys.argv[1] == "child":
        run_child(sys.argv[2], Path(sys.argv[3]))
    else:
        if len(sys.argv) != 3:
            raise SystemExit(__doc__)
        rehearse(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve())
