"""A component arriving by the LC date does not guarantee shipment on time."""
import io
import json
from datetime import date, timedelta
from zipfile import ZipFile

import pytest
from pypdf import PdfReader


def create(client, reserve=0, days=12, limit=None):
    ship = client.get("/api/scenarios").json()["scenarios"][0]["shipment"]
    ship["post_delivery_days"] = reserve
    if limit:
        ship["expected_shipment_date"] = limit
    request = client.post(
        "/api/cases", json={"shipment": ship, "bank_lc_max_lead_days": days}
    )
    assert request.status_code == 200, request.text[:200]
    return request.json()


def act(client, c, path, **kwargs):
    res = client.post(
        "/api/cases/" + c["case_id"] + "/" + path,
        json={"revision": c["revision"], **kwargs},
    )
    assert res.status_code == 200, res.text[:200]
    return res.json()


def approve(client, c):
    return act(client, c, "approve-outreach", supplier_id=c["selected_supplier_id"])


def reply(client, c, **kwargs):
    return act(
        client,
        c,
        "supplier-reply",
        supplier_id=c["selected_supplier_id"],
        **(kwargs or {"scenario": "supplier_quote"}),
    )


@pytest.mark.parametrize(
    "reserve,expected",
    [
        (0, "A"),
        (1, "A"),
        (2, "B"),
        (3, "C"),
        (4, "C"),
        (5, None),
        (12, None),
        (40, None),
    ],
)
def test_start_window(client, reserve, expected):
    c = create(client, reserve)
    end = date.fromisoformat(c["shipment"]["expected_shipment_date"])
    assert c["ship_by"] == end.isoformat()
    assert c["deliver_by"] == (end - timedelta(days=reserve)).isoformat()
    assert c["bank_lc_max_lead_days"] == 12
    assert c["supply_days"] == max(0, 12 - reserve)
    assert c["selected_supplier_id"] == ("AE-SAMPLE-" + expected if expected else None)
    if expected:
        assert f"{12-reserve} calendar days" in c["rfq"]["body_en"]
    else:
        assert c["state"] == "ESCALATED"
    if reserve:
        assert c["desk_step"] == "outside_sample"


@pytest.mark.parametrize("value", [-1, 181, 5.5, True, "9"])
def test_requires_calendar_days(client, value):
    ship = client.get("/api/scenarios").json()["scenarios"][0]["shipment"]
    ship["post_delivery_days"] = value
    assert client.post("/api/cases", json={"shipment": ship}).status_code == 422


def test_evidence_must_reach_shipment_not_just_delivery(client):
    c = approve(client, create(client, 2))
    c = reply(
        client,
        c,
        quoted_price_aed=126850,
        lead_time_days=10,
        origin_declaration_attached=True,
        origin_declaration_valid_until=c["deliver_by"],
    )
    assert c["state"] == "AWAITING_EVIDENCE" and not c["can_attest"]
    assert "expire" in c["next_action"].lower()
    assert c["deal"] is None
    c = reply(
        client,
        c,
        quoted_price_aed=126850,
        lead_time_days=10,
        origin_declaration_attached=True,
    )
    body = dict(
        reference="Check AB123",
        checked=True, fit_checked=True,
        quote_sha256=c["latest_quote"]["sha256"],
        revision=c["revision"],
    )
    res = client.post(
        "/api/cases/" + c["case_id"] + "/confirm-evidence",
        json={**body, "valid_until": c["deliver_by"]},
    )
    assert res.status_code == 400
    c = act(client, c, "confirm-evidence", valid_until=c["ship_by"], **body)
    assert c["state"] == "AWAITING_FINAL_APPROVAL"
    assert c["latest_quote"]["remaining_after_delivery_days"] == 2
    assert c["latest_quote"]["unallocated_days"] == 0


def test_earlier_date_and_production_days_are_both_applied(client):
    base = create(client, 0)
    end = (date.fromisoformat(base["ship_by"]) - timedelta(days=1)).isoformat()
    c = create(client, 2, limit=end)
    assert (
        c["ship_by"] == end
        and c["supply_days"] == 9
        and c["selected_supplier_id"] == "AE-SAMPLE-C"
    )
    c = reply(client, approve(client, c))
    assert c["state"] == "AWAITING_FINAL_APPROVAL"
    assert c["latest_quote"]["remaining_after_delivery_days"] == 3
    c = act(
        client,
        c,
        "approve-pack",
        quote_sha256=c["latest_quote"]["sha256"],
        acknowledge_cost=True,
    )
    assert c["has_pack"]
    archive = client.get("/api/cases/" + c["case_id"] + "/bundle")
    with ZipFile(io.BytesIO(archive.content)) as z:
        saved = json.loads(z.read("dossier.json"))["case"]
        assert saved["deliver_by"] == c["deliver_by"] and saved["ship_by"] == end
        assert saved["quotes"][-1]["unallocated_days"] == 1
        text = " ".join(
            PdfReader(io.BytesIO(z.read("review.pdf"))).pages[0].extract_text().split()
        )
        assert end in text and c["deliver_by"] in text and "2 days reserved" in text


@pytest.mark.parametrize(
    "text,reserve,lead",
    [
        ("Reserve 3 days for production", 3, "C"),
        ("What if packing needs three days?", 3, "C"),
        ("What if we need 2 days after delivery?", 2, "B"),
        ("احجز ٣ أيام للتصنيع", 3, "C"),
        ("نحتاج يومين بعد التسليم", 2, "B"),
        ("What if the factory needs five days after delivery?", 5, None),
    ],
)
def test_extra_time_changes_only_the_replay(client, text, reserve, lead):
    c = create(client)
    for _ in range(2):
        c = reply(client, approve(client, c))
    route = "/api/cases/" + c["case_id"]
    result = client.post(route + "/ask", json={"question": text}).json()
    p = result["projection"]
    assert p["ship_by"] == c["ship_by"] and p["days"] == 12
    assert p["post_delivery_days"] == reserve and p["available_days"] == 12 - reserve
    assert (p["pick"] and p["pick"]["name"]) == ("Supplier " + lead if lead else None)
    assert result["read_only"] and client.get(route).json() == c


@pytest.mark.parametrize(
    "text",
    [
        "Reserve 3 business days for packing",
        "Production needs 2.5 days",
        "What if we reserve -2 days?",
        "What if we reserve two or three days?",
        "Production in 2 days, delivery takes 9 days",
        "Packing takes 5 hours",
    ],
)
def test_ambiguous_allowance_never_becomes_a_delivery_deadline(client, text):
    c = create(client)
    r = client.post(
        "/api/cases/" + c["case_id"] + "/ask", json={"question": text}
    ).json()
    assert "projection" not in r


def test_quote_late_for_production_causes_replanning(client):
    c = approve(client, create(client, 2))
    c = reply(
        client,
        c,
        quoted_price_aed=126850,
        lead_time_days=11,
        origin_declaration_attached=True,
        origin_declaration_valid_until=c["ship_by"],
    )
    assert c["state"] == "AWAITING_REPLAN_APPROVAL"
    assert (
        c["approved_recipients"] == ["AE-SAMPLE-B"]
        and c["selected_supplier_id"] == "AE-SAMPLE-C"
    )
    assert c["latest_quote"]["unallocated_days"] == -1


def test_refreshes_stale_request_before_acting(client, monkeypatch):
    import cepa.agent_runtime as runtime

    today = runtime.as_of_today()
    case = create(client, 1)
    assert case["selected_supplier_id"] == "AE-SAMPLE-A"
    monkeypatch.setattr(runtime, "as_of_today", lambda: today + timedelta(days=1))
    new = approve(client, case)
    assert new["state"] == "AWAITING_OUTREACH_APPROVAL"
    assert new["events"][-1]["payload"]["calendar_changed"] is True
    assert "10 calendar days" in new["rfq"]["body_en"]
    assert new["selected_supplier_id"] == "AE-SAMPLE-B"
    assert new["approved_recipients"] == []
    assert approve(client, new)["state"] == "WAITING_FOR_QUOTES"


def test_clock_recheck_preserves_current_quote_outcome(client, monkeypatch):
    import cepa.agent_runtime as runtime

    today = runtime.as_of_today()
    c = reply(client, approve(client, create(client, 2)))
    assert (
        c["state"] == "AWAITING_FINAL_APPROVAL"
        and c["selected_supplier_id"] == "AE-SAMPLE-B"
    )
    monkeypatch.setattr(runtime, "as_of_today", lambda: today + timedelta(days=1))
    c = act(
        client,
        c,
        "approve-pack",
        quote_sha256=c["latest_quote"]["sha256"],
        acknowledge_cost=True,
    )
    assert c["state"] == "AWAITING_REPLAN_APPROVAL" and c["deal"] is None
    assert c["quotes"][-1]["outcome"] == c["state"]
    assert c["quotes"][-1]["days_available"] == 9
    assert c["quotes"][-1]["unallocated_days"] == -1
    c = reply(client, approve(client, c))
    c = act(
        client,
        c,
        "approve-pack",
        quote_sha256=c["latest_quote"]["sha256"],
        acknowledge_cost=True,
    )
    assert c["has_pack"] and c["selected_supplier_id"] == "AE-SAMPLE-C"
    pdf = client.get(c["pdf_url"]).content
    txt = " ".join(PdfReader(io.BytesIO(pdf)).pages[0].extract_text().split())
    assert txt.count("Selected") == 1 and txt.count("Replanned") == 1
    assert "10 days / 9 allowed" in txt


def test_india_service_is_a_separate_manual_step(client):
    c = create(client)
    d = c["doc_audit"]
    assert d["overall_status"] == "FIELDS_CONSISTENT"
    assert d["certificate_service"]["status"] == "NOT_ASSESSED"
    assert d["certificate_service"]["url"].startswith("https://www.moet.gov.ae/")
    s = c["original_shipment"]
    s["destination_corridor"] = "UAE-AU"
    run = client.post("/api/run", json={"shipment": s}).json()
    assert run["doc_audit"]["certificate_service"] is None


@pytest.mark.parametrize("text", [
    "Can our packaging supplier meet a 9-day deadline?",
    "What if the shipping deadline is 9 days for packaged goods?",
    "What if we have a 9 day deadline for all our production?",
])
def test_item_names_do_not_change_the_meaning_of_a_deadline(client, text):
    case = create(client)
    r = client.post("/api/cases/" + case["case_id"] + "/ask", json={"question": text}).json()
    p = r["projection"]
    assert p["days"] == p["available_days"] == 9 and not p["post_delivery_days"]
    assert p["pick"]["name"] == "Supplier C"


@pytest.mark.parametrize("text", [
    "What if the packaging supplier can deliver in 11 days?",
    "What if the manufacturer needs 4 days to deliver the packaging?",
    "What if production lead time is 10 days at the supplier?",
    "What if packaging is delivered in 9 days?",
    "Supplier B can deliver the bottles in 6 days",
    "What if delivery takes 7 days?",
    "Does a 4-day lead time mean the supplier can meet it?",
    "What if we need a buffer of 2 to 4 days?",
    "What if the factory needs more than 3 days after arrival?",
    "What if we reserve 3 days and have ten days total?",
])
def test_never_convert_an_offered_lead_time_or_range_into_a_factory_allowance(client, text):
    case = create(client)
    r = client.post("/api/cases/" + case["case_id"] + "/ask", json={"question": text}).json()
    assert r["tool"] == "clarify_window" and "projection" not in r and r["read_only"]


@pytest.mark.parametrize("price,change", [(116900.25, -1099.75), (118000, 0), (118002.25, 2.25)])
def test_price_direction_from_review_to_seal(client, price, change):
    c = approve(client, create(client))
    held = reply(
        client, c, quoted_price_aed=price, lead_time_days=8,
        origin_declaration_attached=True, origin_declaration_valid_until=c["ship_by"],
    )
    assert held["can_attest"]
    ready = act(
        client, held, "confirm-evidence", checked=True, fit_checked=True, reference="Manual test",
        quote_sha256=held["latest_quote"]["sha256"], valid_until=c["ship_by"],
    )
    summary = ready["events"][-1]["summary"]
    assert "AED -" not in summary
    if change < 0:
        assert "AED 1,099.75 less" in summary
    elif change > 0:
        assert "AED 2.25 more" in summary
    else:
        assert "unchanged" in summary
    d = ready["deal"]
    assert d["switch_cost_aed"] == change and d["combined_net_aed"] == 143000 - change
    assert d["transfer_to_preserve_exporter_aed"] == max(change, 0)
    c = act(client, ready, "approve-pack",
            quote_sha256=ready["latest_quote"]["sha256"], acknowledge_cost=True)
    pdf = client.get(c["pdf_url"])
    text = " ".join(PdfReader(io.BytesIO(pdf.content)).pages[0].extract_text().split())
    assert "Factory cost change" in text and f"AED {change:,.2f}" in text
    if change <= 0:
        assert "No contribution needed" in text
