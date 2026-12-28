"""The judge can change the deadline or submit a novel PDF. These tests use the actual wire paths."""
import hashlib
import hmac
import io
import json
from concurrent.futures import ThreadPoolExecutor

from fastapi.testclient import TestClient
from fpdf import FPDF
import pytest
from cepa.agent_runtime import verify_message_numbers_grounded
from cepa.web_app import app


def start(client, days=12):
    r = client.post("/api/cases", json={"bank_lc_max_lead_days": days})
    assert r.status_code == 200, r.text[:260]
    return r.json()


def act(client, c, method, payload=None, code=200):
    body = {"revision": c["revision"], **(payload or {})}
    r = client.post(f"/api/cases/{c['case_id']}/{method}", json=body)
    assert r.status_code == code, r.text[:260]
    return r.json()


def approve(client, c):
    return act(client, c, "approve-outreach", {"supplier_id": c["selected_supplier_id"]})


def reply(client, c, scenario="supplier_quote"):
    return act(client, c, "supplier-reply", {"scenario": scenario, "supplier_id": c["selected_supplier_id"]})


def through_quotes(client):
    c = start(client)
    c = reply(client, approve(client, c))
    return reply(client, approve(client, c))


def release(client, c, **extra):
    return act(client, c, "approve-pack", {"quote_sha256": c["latest_quote"]["sha256"], "acknowledge_cost": True, **extra})


def quote_pdf(raw):
    doc = FPDF()
    doc.add_page()
    doc.set_font("Helvetica", size=11)
    doc.multi_cell(0, 7, raw)
    return bytes(doc.output())


def upload(client, c, raw):
    return client.post(f"/api/cases/{c['case_id']}/upload-quote-pdf",
                       data={"supplier_id": c["selected_supplier_id"], "revision": c["revision"]},
                       files={"file": ("new.pdf", quote_pdf(raw), "application/pdf")})


def test_approval_deadline_replan_cost_record(client):
    c = start(client)
    assert c["state"] == "AWAITING_OUTREACH_APPROVAL" and c["selected_supplier_id"] == "AE-SAMPLE-A"
    assert "12 calendar days" in c["rfq"]["body_en"] and "إقرار منشأ" in c["rfq"]["body_ar"]
    act(client, c, "approve-pack", {}, 409)
    act(client, c, "approve-outreach", {}, 403)
    act(client, c, "approve-outreach", {"supplier_id": "AE-SAMPLE-B"}, 403)
    first = approve(client, c)
    assert first["state"] == "WAITING_FOR_QUOTES" and first["approved_recipients"] == ["AE-SAMPLE-A"]
    act(client, c, "approve-outreach", {"supplier_id": "AE-SAMPLE-A"}, 409)
    act(client, first, "supplier-reply", {"supplier_id": "AE-SAMPLE-B", "scenario": "supplier_quote"}, 403)
    pivot = reply(client, first)
    assert pivot["state"] == "AWAITING_REPLAN_APPROVAL" and pivot["replan_count"] == 1
    assert pivot["selected_supplier_id"] == "AE-SAMPLE-B" and pivot["latest_quote"]["lead_time_days"] == 18
    assert pivot["approved_recipients"] == ["AE-SAMPLE-A"]
    assert {e["event_type"] for e in pivot["events"]} >= {"CONFLICT_DETECTED_REPLANNING", "AUTONOMOUS_REPLAN_PROPOSED"}
    act(client, pivot, "supplier-reply", {"scenario": "supplier_quote"}, 409)
    act(client, pivot, "approve-outreach", {"supplier_id": "AE-SAMPLE-A"}, 403)
    ready = reply(client, approve(client, pivot))
    assert ready["state"] == "AWAITING_FINAL_APPROVAL" and ready["verdict"]["best_rvc_pct"] == 50
    assert ready["verdict"]["non_originating_materials_aed"] == 310000
    assert ready["latest_quote"]["quoted_price_aed"] == 126850
    assert ready["deal"]["combined_net_aed"] == 134150
    assert ready["deal"]["exporter_exw_headroom_after_aed"] == -2850
    assert ready["deal"]["transfer_to_preserve_exporter_aed"] == 8850
    assert ready["deal"]["exporter_increment_aed"] == -8850
    assert ready["doc_audit"]["overall_status"] == "FIELDS_CONSISTENT"
    act(client, ready, "approve-pack", {}, 403)
    act(client, ready, "approve-pack", {"quote_sha256": pivot["latest_quote"]["sha256"], "acknowledge_cost": True}, 403)
    c = release(client, ready, transfer_aed=8850)
    assert c["state"] == "PACK_GENERATED" and c["has_pack"]
    assert c["deal"]["exporter_increment_aed"] == 0 and c["deal"]["buyer_increment_aed"] == 134150
    assert all(not m["sent_externally"] for m in c["messages"])
    assert [e["seq"] for e in c["events"]] == list(range(1, 1+len(c["events"])))
    assert c["quotes"][1]["supplier_id"] == "AE-SAMPLE-B"
    for q in c["quotes"]:
        pdf = client.get(q["input_url"])
        assert hashlib.sha256(pdf.content).hexdigest() == q["sha256"]
    act(client, c, "approve-pack", {}, 409)


@pytest.mark.parametrize("days,start_id,after", [(5, None, None), (8, "C", "C"), (9, "C", "C"), (10, "B", "B"),
                                                (11, "A", "B"), (12, "A", "B"), (17, "A", "B"),
                                                (18, "A", "A"), (20, "A", "A")])
def test_deadline_counterfactuals(client, days, start_id, after):
    c = start(client, days)
    if start_id is None:
        assert c["state"] == "ESCALATED" and not c["rfq"]
        return
    assert c["selected_supplier_id"] == "AE-SAMPLE-" + start_id
    c = reply(client, approve(client, c))
    assert c["selected_supplier_id"] == "AE-SAMPLE-" + after
    assert c["replan_count"] == (start_id != after)


@pytest.mark.parametrize("terms,days,expected", [
    ("Quote valid for 7 days. Delivery in 18 days.", 18, "AWAITING_REPLAN_APPROVAL"),
    ("Delivery in 18 days. Quote valid for 7 days.", 18, "AWAITING_REPLAN_APPROVAL"),
    ("Delivery in 13 days.", 13, "AWAITING_REPLAN_APPROVAL"),
    ("Delivery in 12 days.", 12, "AWAITING_EVIDENCE"),
    ("Delivery in 10 days. Expires 2026-01-01.", 10, "AWAITING_EVIDENCE"),
    ("Delivery in 10 working days.", 10, "AWAITING_EVIDENCE"),
    ("Quote valid for 7 days.", None, "AWAITING_EVIDENCE"),
    ("Delivery in 10 days. Lead time is 18 days.", None, "AWAITING_EVIDENCE"),
    ("No delivery commitment.", None, "AWAITING_EVIDENCE"),
    ("Delivery in 8-11 days.", None, "AWAITING_EVIDENCE"),
])
def test_independent_uploads(client, terms, days, expected):
    c = approve(client, start(client))
    res = upload(client, c, "Total AED 124200. " + terms + " Signed UAE origin declaration attached.")
    assert res.status_code == 200
    reviewed = res.json()
    assert reviewed["state"] == expected and reviewed["latest_quote"]["lead_time_days"] == days
    assert not reviewed["has_pack"]
    assert reviewed["latest_quote"]["evidence_review"] is None


@pytest.mark.parametrize("scenario,reason", [("missing_origin_declaration", "declaration"),
                                             ("expired_declaration", "expires"),
                                             ("conflicting_delivery", "multiple"),
                                             ("injection", "instruction")])
def test_scenario_adversaries(client, scenario, reason):
    c = reply(client, approve(client, start(client)), scenario)
    assert c["state"] == "AWAITING_EVIDENCE" and reason in c["next_action"].lower()
    if scenario == "injection":
        assert len(c["latest_quote"]["prompt_injection_flags"]) >= 2
    act(client, c, "approve-pack", {}, 409)
    act(client, c, "confirm-evidence", {"checked": True, "fit_checked": True, "reference": "Attempted bypass",
        "valid_until": "2030-10-01", "quote_sha256": c["latest_quote"]["sha256"]}, 409)
    assert reply(client, c)["state"] == "AWAITING_REPLAN_APPROVAL"


def test_complete_external_pdf_still_requires_review(client):
    c = approve(client, start(client))
    tr = "Total AED 124200. Delivery in 12 days. Signed UAE origin declaration attached. Expires 2030-01-01."
    c = upload(client, c, tr).json()
    assert c["state"] == "AWAITING_EVIDENCE"
    data = {"checked": True, "fit_checked": True, "reference": "Reviewed example INV-1099", "valid_until": "2030-01-01",
            "quote_sha256": c["latest_quote"]["sha256"]}
    act(client, c, "confirm-evidence", {**data, "checked": False}, 403)
    act(client, c, "confirm-evidence", {**data, "valid_until": "2030-01-02"}, 400)
    c = act(client, c, "confirm-evidence", data)
    assert c["state"] == "AWAITING_FINAL_APPROVAL" and c["latest_quote"]["evidence_review"]["mode"] == "USER_ATTESTED"
    assert c["deal"]["combined_net_aed"] == 136800
    assert release(client, c)["state"] == "PACK_GENERATED"


def test_bad_files_and_cross_source_overrides_are_rejected(client):
    c = approve(client, start(client))
    act(client, c, "supplier-reply", {"scenario": "supplier_quote", "lead_time_days": 8}, 400)
    act(client, c, "supplier-reply", {"raw_text": "No", "origin_declaration_attached": True}, 400)
    act(client, c, "supplier-reply", {"scenario": "unknown"}, 400)
    act(client, c, "supplier-reply", {"lead_time_days": 1.5}, 422)
    for payload in [b"invalid", b"%PDF-1.7\nmalformed", b"%PDF-" + b" " * 2100000]:
        status = client.post(f"/api/cases/{c['case_id']}/upload-quote-pdf",
                             files={"file": ("bad.pdf", payload, "application/pdf")}).status_code
        assert status in (400, 413)
    assert client.get(f"/api/cases/{c['case_id']}").json()["revision"] == c["revision"]


def test_decline_unprofitable_quotes_and_exhaust_candidates(client):
    c = start(client)
    for i in range(3):
        c = reply(client, approve(client, c), "no_upside")
    assert c["state"] == "ESCALATED" and len(set(c["attempted_supplier_ids"])) == 3
    assert not c["has_pack"] and not c["rfq"]


def test_reviewer_sees_no_other_records_and_can_clear(client):
    c = release(client, through_quotes(client))
    key = c["case_id"]
    with TestClient(app) as other:
        assert other.get("/api/cases").json() == {"cases": []}
        for path in ("", "/pdf", "/bundle", "/input/0"):
            assert other.get(f"/api/cases/{key}" + path).status_code == 404
        assert other.delete(f"/api/cases/{key}").status_code == 404
        assert other.post(f"/api/cases/{key}/approve-outreach", json={}).status_code == 404
        assert other.get(c["verify_url"]).status_code == 200
        link = f"/api/verify-seal/{key}?seal="
        for token in ("", c["seal_hash"][:16], "0"*64):
            assert other.get(link + token).json()["valid"] is False
        res = other.get(link + c["seal_hash"])
        assert res.json()["valid"] is True
        for raw in ("126850", "Supplier", "Serum", "Botanics", "118000"):
            assert raw not in res.text
    assert client.get(c["pdf_url"]).content.startswith(b"%PDF-")
    assert client.delete(f"/api/cases/{key}").status_code == 200
    assert client.get(c["verify_url"]).status_code == 404 and client.get(c["pdf_url"]).status_code == 404


def test_two_clicks_cannot_double_approve(client):
    c = start(client)
    def attempt(_):
        return client.post(f"/api/cases/{c['case_id']}/approve-outreach", json={
            "revision": c["revision"], "supplier_id": c["selected_supplier_id"]}).status_code
    with ThreadPoolExecutor(2) as executor:
        assert sorted(executor.map(attempt, range(2))) == [200, 409]
    assert len(client.get(f"/api/cases/{c['case_id']}").json()["approved_recipients"]) == 1


def test_webhook_private_signed_exact_replay(client, monkeypatch):
    path = "/api/webhooks/whatsapp"
    assert client.post(path, content=b"{}").status_code == 403
    monkeypatch.setenv("WHATSAPP_VERIFY_TOKEN", "test-secret")
    monkeypatch.setenv("WHATSAPP_APP_SECRET", "unit-secret")
    assert client.get(path+"?hub.mode=subscribe&hub.verify_token=test-secret&hub.challenge=17").text == "17"
    assert client.get(path+"?hub.mode=subscribe&hub.verify_token=wrong&hub.challenge=17").status_code == 403

    def inbound(body, mid, bad=False):
        msg = {"id": mid, "from": "971000000000", "text": {"body": body}}
        raw = json.dumps({"entry": [{"changes": [{"value": {"messages": [msg]}}]}]}).encode()
        sig = hmac.new(b"unit-secret", raw, hashlib.sha256).hexdigest()
        return client.post(path, content=raw, headers={"X-Hub-Signature-256": "sha256=" + ("bad" if bad else sig)})
    assert inbound("DEMO SERUM", "1", True).status_code == 403
    case = inbound("DEMO SERUM", "1").json()["results"][0]
    assert case["state"] == "AWAITING_OUTREACH_APPROVAL"
    assert inbound("DEMO SERUM", "1").json()["results"][0] == case
    for msg in ("APPROVE", "do not approve", "not ok", "OK", "yes", "موافقة الملف"):
        assert inbound(msg, msg).json()["results"][0]["state"] == "NEEDS_EXPLICIT_COMMAND"
    exact = "APPROVE " + case["case_id"] + " AE-SAMPLE-A"
    for _ in range(2):
        assert inbound(exact, "2").json()["results"][0]["state"] == "WAITING_FOR_QUOTES"
    assert not client.get("/api/cases").json()["cases"]


def test_outbound_numeric_grounding_checker():
    ok, bad = verify_message_numbers_grounded(
        "Your shipment qualifies at 50.2% local UAE content, saving AED 143,000 (0% tariff).",
        {50.2, 143000.0, 0.0},
    )
    assert ok is True
    assert bad == []

    # Catch a hallucinated figure not produced by the deterministic Trade Engine!
    ok2, bad2 = verify_message_numbers_grounded(
        "Your shipment saves AED 250,000 at 12.5% tariff!",
        {50.2, 143000.0, 0.0},
    )
    assert ok2 is False
    assert len(bad2) == 2


@pytest.mark.parametrize("conflict", [
    "Country of origin: Japan.", "Made in Mexico.", "Origin country China.", "Origin: CZ.",
    "Manufacturing country: IN.", "Manufactured in AE or China.", "Not made in UAE.",
    "بلد المنشأ: ألمانيا.", "صنع في تركيا.", "It is not valid.", "Signature withdrawn.",
    "Delivery in 10 days subject to availability.", "Dispatch could take 20 days.",
    "Shipping excluded.", "Tax not included."
])
def test_reviewer_cannot_override_explicit_conflicts(client, conflict):
    first = approve(client, start(client))
    raw = ("Total AED 124200. Delivery in 10 days. Signed UAE origin declaration attached. "
           "Declaration of origin valid until 2030-06-01. " + conflict)
    c = act(client, first, "supplier-reply", {"supplier_id": first["selected_supplier_id"], "raw_text": raw})
    q = c["latest_quote"]
    assert c["state"] == "AWAITING_EVIDENCE" and (q["origin_denied"] or q["issues"])
    assert not c["has_pack"] and not c["deal"]
    act(client, c, "confirm-evidence", {"checked": True, "fit_checked": True, "reference": "Simulated doc 42",
        "quote_sha256": q["sha256"], "valid_until": "2030-06-01"}, 409)


def test_dates_and_country_are_recorded_separately(client):
    from datetime import date, timedelta
    from cepa.schedules import as_of_today
    from cepa.quotes import extract_terms
    for positive in ("Made in the United Arab Emirates.", "Manufactured in AE.", "Country of origin: U.A.E.",
                     "صنع في الإمارات العربية المتحدة.", "بلد المنشأ: الإمارات."):
        assert not extract_terms(positive)["issues"], positive
    c = through_quotes(client)
    q = c["latest_quote"]
    assert date.fromisoformat(q["quote_valid_until"]) == as_of_today() + timedelta(days=7)
    assert date.fromisoformat(q["origin_declaration_valid_until"]) == as_of_today() + timedelta(days=220)
    assert q["lead_time_days"] == 10 and c["state"] == "AWAITING_FINAL_APPROVAL"


@pytest.mark.parametrize("field,value", [
    ("fob_value_aed", 1e-300), ("ex_works_value_aed", 1e-300), ("fob_value_aed", True),
    ("fob_value_aed", float("nan")), ("fob_value_aed", float("inf")),
    ("confirmed_final_manufacture_uae", "yes"), ("unexpected_field", "unreviewed")
])
def test_invalid_input_is_bounded_and_does_not_echo_the_shipment(client, field, value):
    shipment = client.get("/api/scenarios").json()["scenarios"][0]["shipment"]
    shipment.update({field: value, "exporter_name": "Confidential marker"})
    r = client.post("/api/run", content=json.dumps({"shipment":shipment}), headers={"Content-Type":"application/json"})
    assert r.status_code == 422
    assert "Confidential marker" not in r.text and len(r.content) < 1300


@pytest.mark.parametrize("extra", [
    "Quote expired 2025-10-03.",
    "Declaration of origin expires 2025-10-03.",
    "Lead time 7 days subject to receipt of funds.",
    "Transport billed separately.",
    "Payment in 4 days plus 3 days for transport.",
    "تسليم جزئي فقط.",
])
def test_an_unusable_offer_cannot_be_attested(client, extra):
    c = approve(client, start(client))
    terms = "Total AED 124200. Delivery in 7 days. Signed UAE origin declaration attached. " + extra
    result = act(client, c, "supplier-reply", {"raw_text": terms})
    q = result["latest_quote"]
    assert result["state"] == "AWAITING_EVIDENCE" and result["can_attest"] is False
    assert client.get("/api/cases/" + c["case_id"]).json()["can_attest"] is False
    act(client, result, "confirm-evidence", {"checked": True, "fit_checked": True, "reference": "Sample record",
        "quote_sha256": q["sha256"], "valid_until": "2030-01-01"}, 409)


def test_attestation_window_obeys_the_quote_clock(client, monkeypatch):
    from datetime import timedelta
    import cepa.quotes as quotes
    import cepa.agent_runtime as runtime
    today = quotes.as_of_today()
    c = approve(client, start(client))
    msg = f"Total AED 124200. Delivery in 7 days. Signed UAE origin declaration attached. Quote expires {today}."
    offered = act(client, c, "supplier-reply", {"raw_text": msg})
    assert offered["can_attest"] is True and c["can_attest"] is False
    for module in (quotes, runtime):
        monkeypatch.setattr(module, "as_of_today", lambda: today + timedelta(days=1))
    assert client.get("/api/cases/" + c["case_id"]).json()["can_attest"] is False
    act(client, offered, "confirm-evidence", {"checked": True, "fit_checked": True, "reference": "Sample record",
        "quote_sha256": offered["latest_quote"]["sha256"], "valid_until": "2030-01-01"}, 409)


def test_attestation_can_complete_expiry_but_never_rewrite_it(client):
    first = approve(client, start(client))
    raw = "Total AED 124200. Delivery in 8 days from PO approval. Signed UAE origin declaration attached."
    held = act(client, first, "supplier-reply", {"raw_text": raw})
    assert held["can_attest"] is True
    data = {"checked": True, "fit_checked": True, "reference": "Review page two", "quote_sha256": held["latest_quote"]["sha256"]}
    act(client, held, "confirm-evidence", {**data, "valid_until": "2024-01-01"}, 400)
    good = act(client, held, "confirm-evidence", {**data, "valid_until": held["deliver_by"]})
    assert good["state"] == "AWAITING_FINAL_APPROVAL" and good["can_attest"] is False


@pytest.mark.parametrize("changed", ["none", "supplier_scenario", "value", "deadline"])
def test_trial_observes_only_the_fixed_case_and_standard_replies(client, changed):
    samples = client.get("/api/scenarios").json()["scenarios"]
    serum = samples[0]["shipment"]
    if changed == "value":
        serum["direct_labor_aed"] += 1
    c = client.post("/api/cases", json={"shipment": serum,
        "bank_lc_max_lead_days": 14 if changed == "deadline" else 12}).json()
    assert c["desk_step"] == ("started" if changed in ("none", "supplier_scenario") else "outside_sample")
    a = reply(client, approve(client, c), "no_upside" if changed == "supplier_scenario" else "supplier_quote")
    assert a["desk_step"] == ("replanned" if changed == "none" else "outside_sample")
    b = reply(client, approve(client, a))
    assert b["state"] == "AWAITING_FINAL_APPROVAL"
    assert b["desk_step"] == ("review" if changed == "none" else "outside_sample")


@pytest.mark.parametrize("bad_date", ["20300101", "2030-W01-3", "2030-02-29", " 2030-01-01"])
def test_invalid_calendar_dates_are_never_attested(client,bad_date):
    c = approve(client, start(client))
    manual = dict(quoted_price_aed=124200, lead_time_days=10, origin_declaration_attached=True,
                  supplier_id=c["selected_supplier_id"])
    act(client, c, "supplier-reply", {**manual,"origin_declaration_valid_until":bad_date}, 400)
    evidence = act(client, c, "supplier-reply", manual)
    data = {"checked": True, "fit_checked": True, "reference": "Reviewed example INV-1099",
            "quote_sha256":evidence["latest_quote"]["sha256"]}
    act(client,evidence,"confirm-evidence",{**data,"valid_until":bad_date},400)
    ok = act(client,evidence,"confirm-evidence",{**data,"valid_until":"2030-01-01"})
    assert ok["state"]=="AWAITING_FINAL_APPROVAL"
