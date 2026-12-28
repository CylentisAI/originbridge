"""The portable handoff is a signed projection, never a bearer link to the case."""
import base64
import hashlib
import io
import json
from zipfile import ZipFile

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from fastapi.testclient import TestClient

from cepa.web_app import app
from cepa.schedules import as_of_today


def post(client, c, route, status=200, **payload):
    r = client.post(f"/api/cases/{c['case_id']}/{route}", json={"revision": c["revision"], **payload})
    assert r.status_code == status, r.text[:280]
    return r.json()


def sample(client):
    c = client.post("/api/cases", json={}).json()
    for scenario in ("supplier_quote", "expired_declaration", "supplier_quote"):
        if c["state"] != "AWAITING_EVIDENCE":
            c = post(client, c, "approve-outreach", supplier_id=c["selected_supplier_id"])
        c = post(client, c, "supplier-reply", scenario=scenario)
    return seal(client, c)


def seal(client, c):
    return post(
        client,
        c,
        "approve-pack",
        acknowledge_cost=True,
        quote_sha256=c["latest_quote"]["sha256"],
        approver_name="PRIVATE_APPROVER",
        transfer_aed=8850.0,
    )


def base(c):
    return "/api/cases/" + c["case_id"]


def read_copy(client, c, scope):
    result = client.get(f"{base(c)}/reviewer/{scope}?download=json")
    assert result.status_code == 200 and result.headers["cache-control"] == "no-store"
    envelope = result.json()
    proof = envelope["proof"]
    key = Ed25519PublicKey.from_public_bytes(
        bytes.fromhex(client.get("/api/health").json()["public_key_hex"])
    )
    raw = base64.b64decode(envelope["data"])
    key.verify(bytes.fromhex(proof["signature_hex"]), raw)
    assert hashlib.sha256(raw).hexdigest() == c["reviewer_hashes"][scope] == proof["payload_sha256"]
    for token in (
        b"PRIVATE_APPROVER",
        b"126850",
        b"118000",
        b"8850.0",
        b"650000",
        b"extra_note",
        b"quoted_price",
        b"transfer_aed",
        b"quote_valid_until",
        b"bom_lines",
        b"credit",
        b"case_record",
        c["seal_hash"].encode(),
        b"/api/cases",
    ):
        assert token not in raw
    parsed = json.loads(raw)
    assert parsed["case_id"] == c["case_id"] and parsed["scope"] == scope
    assert parsed["version"] == c["version"]
    return parsed


def request(c, scope="chamber", items=None):
    return dict(
        format="OriginBridge/return/1",
        scope=scope,
        case_id=c["case_id"],
        version=c["version"],
        copy_sha256=c["reviewer_hashes"][scope],
        items=items or ["d0.issuer", "d0.date", "d0.origin"],
        note="Please check the invoice. PRIVATE_NOTE",
    )


def test_role_separation_and_sources(client):
    c = sample(client)
    assert c["version"] == 1 and not c["history"]
    for scope in ("chamber", "origin"):
        with ZipFile(io.BytesIO(client.get(base(c) + "/bundle").content)) as pack:
            dossier = json.loads(pack.read("dossier.json"))
            assert dossier["case"]["reviewer_hashes"] == c["reviewer_hashes"]
            assert (
                pack.read("reviewer/" + scope + ".html")
                == client.get(base(c) + "/reviewer/" + scope + "?download=html").content
            )
            assert (
                json.loads(pack.read("reviewer/" + scope + ".json"))
                == client.get(base(c) + "/reviewer/" + scope + "?download=json").json()
            )
    chamber = read_copy(client, c, "chamber")
    assert "change" not in chamber and "registration" not in {x["id"] for x in chamber["checks"]}
    assert all(
        d["kind"] not in ("letter_of_credit", "packing_list") and not d["page"] for d in chamber["documents"]
    )
    assert not any(x in json.dumps(chamber) for x in ("SAMPLE-B", "India", "sample_pdf", "declaration"))
    assert {r["id"] for r in chamber["checks"] if r["source"] is not None and r["status"] == "needed"} == set(
        request(c)["items"]
    )
    origin = read_copy(client, c, "origin")
    assert "membership" not in {x["id"] for x in origin["checks"]}
    assert {"registration", "purchase", "declaration"} <= {x["id"] for x in origin["checks"]}
    offers = origin["change"]["offers"]
    assert [o["status"] for o in offers] == ["expired", "selected"] and offers[0]["same_terms"]
    for n, offer in enumerate(offers, 1):
        assert offer["number"] == n + 1 and offer["citation"]["page"] == 2
        assert offer["sha256"] == c["quotes"][n]["sha256"]
        assert c["quotes"][n]["origin_declaration_valid_until"] in offer["citation"]["excerpt"]
    assert "connect-src 'none'" in client.get(base(c) + "/reviewer/origin").headers["content-security-policy"]
    assert c["case_id"] not in client.get("/reviewer").text


def test_correction_round_trip_same_case_distinct_seal(client):
    c = sample(client)
    old_pdf = client.get(base(c) + "/pdf").content
    old = read_copy(client, c, "chamber")
    form = request(c)
    preview = client.post(base(c) + "/corrections/preview", json=form)
    assert preview.status_code == 200 and preview.json()["issues"][0]["original_ref"] == "INV-DXB-3304"
    assert client.get(base(c)).json()["revision"] == c["revision"]
    revised = post(client, c, "corrections", request=form, confirmed=True)
    assert revised["state"] == "AWAITING_DOCUMENTS" and revised["version"] == 2
    assert not revised["has_pack"] and not revised["seal_hash"] and not revised.get("reviewer_hashes")
    assert revised["history"][0]["seal"] == c["seal_hash"]
    assert client.get(base(c) + "/pdf").status_code == 409
    assert client.get(base(c) + "/reviewer/chamber").status_code == 409
    assert client.get(base(c) + "/pdf?seal=" + c["seal_hash"]).content == old_pdf
    post(client, revised, "respond", 400, confirmed=True)
    post(
        client, revised, "approve-pack", 409, quote_sha256=c["latest_quote"]["sha256"], acknowledge_cost=True
    )
    doc = dict(
        kind="commercial_invoice",
        index=0,
        doc_id="INV-DXB-3304-R2",
        evidence_status="issued",
        doc_issue_date=as_of_today().isoformat(),
        doc_issuer_name=c["shipment"]["exporter_name"],
        doc_origin_country="AE",
    )
    pending = post(client, revised, "documents", declared_origin_country="AE", changes=[doc])
    post(client, pending, "respond", 400, confirmed=True)
    pending = post(
        client,
        pending,
        "documents",
        changes=[dict(doc, source_page=2, field_pages={"doc_origin_country": 3})],
    )
    assert pending["state"] == "AWAITING_DOCUMENTS"
    post(client, pending, "respond", 400, confirmed=False)
    ready = post(client, pending, "respond", confirmed=True)
    assert ready["state"] == "AWAITING_FINAL_APPROVAL"
    post(client, c, "approve-pack", 409, quote_sha256=c["latest_quote"]["sha256"], acknowledge_cost=True)
    newer = seal(client, ready)
    assert newer["case_id"] == c["case_id"] and newer["seal_hash"] != c["seal_hash"]
    post(client, newer, "corrections", 400, request=form, confirmed=True)
    record = read_copy(client, newer, "chamber")
    assert record["previous"]["copy_sha256"] == form["copy_sha256"]
    assert "PRIVATE_NOTE" not in str(record)
    assert not any(x.get("answer") for x in old["checks"])
    assert not any(x.get("answer") for x in read_copy(client, newer, "origin")["checks"])
    answers = [row for row in record["checks"] if row.get("answer")]
    assert {row["id"] for row in answers} == set(form["items"])
    assert [row["answer"]["page"] for row in answers] == [2, 2, 3]
    assert all(row["answer"]["reference"] == "INV-DXB-3304-R2" for row in answers)
    assert next(x for x in answers if x["field"] == "doc_origin_country")["status"] == "match"
    for edition in (c, newer):
        proof = client.get("/api/verify-seal/" + c["case_id"] + "?seal=" + edition["seal_hash"]).json()
        assert proof["valid"] and proof["pdf_sha256"] == edition["pdf_sha256"]
        assert proof["historical"] == (edition == c) and proof["version"] == edition["version"]
        assert "reviewer" not in proof and "shipment" not in proof
    with ZipFile(io.BytesIO(client.get(base(c) + "/bundle?seal=" + c["seal_hash"]).content)) as pack:
        assert pack.read("review.pdf") == old_pdf
    assert client.delete(base(c)).status_code == 200
    for edition in (c, newer):
        assert not client.get("/api/verify-seal/" + c["case_id"] + "?seal=" + edition["seal_hash"]).json()[
            "valid"
        ]


def test_external_sources_are_bound_and_edits_need_confirmation(client):
    c = sample(client)
    fields = ["registration", "declaration"]
    active = post(client, c, "corrections", request=request(c, "origin", fields), confirmed=True)
    sources = [{"item": i, "reference": "EXAMPLE-" + i, "page": 3} for i in fields]
    post(client, active, "respond", 400, confirmed=True, sources=sources[:1])
    post(client, active, "respond", 400, confirmed=True, sources=sources + sources)
    post(client, active, "respond", 422, confirmed=True, sources=[dict(sources[0], page=0)])
    ready = post(client, active, "respond", confirmed=True, sources=sources)
    changed = post(client, ready, "documents", declared_origin_country="AE")
    assert changed["state"] == "AWAITING_DOCUMENTS" and changed["correction"]["pending"] == fields
    updated = post(client, changed, "respond", confirmed=True, sources=sources)
    nr = seal(client, updated)
    result = read_copy(client, nr, "origin")
    assert "EXAMPLE-registration" in str(result)
    assert "EXAMPLE-registration" not in str(read_copy(client, nr, "chamber"))


def test_bad_requests_and_private_routes(client):
    c = sample(client)
    with TestClient(app) as other:
        for url in ("/reviewer/chamber", "/reviewer/origin?download=json", "/bundle?seal=" + c["seal_hash"]):
            assert other.get(base(c) + url).status_code == 404
        post(other, c, "corrections", 404, request=request(c), confirmed=True)
    form = request(c)
    for override in (
        {"scope": "origin"},
        {"items": ["membership", "membership"]},
        {"items": ["quoted_price"]},
        {"version": 2},
        {"case_id": "OB-" + "A" * 24},
        {"copy_sha256": "b" * 64},
    ):
        post(client, c, "corrections", 400, request={**form, **override}, confirmed=True)
    for override in (
        {"items": []},
        {"version": "1"},
        {"status": "approved"},
        {"scope": "customs"},
        {"note": "x" * 501},
    ):
        post(client, c, "corrections", 422, request={**form, **override}, confirmed=True)
    post(client, c, "corrections", 400, request=form, confirmed=False)
    post(client, c, "corrections", 422, request=form, confirmed=1)
    assert client.get(base(c)).json()["revision"] == c["revision"]
    post(client, c, "corrections", request=form, confirmed=True)
    post(client, c, "corrections", 409, request=form, confirmed=True)
