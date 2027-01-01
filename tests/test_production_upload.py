"""Only the owner's direct answer can support the scoped manufacturing requirement."""
import json
from datetime import date, datetime, timezone

import pytest

from cepa import business_clock, channel_input, collection, intake
from cepa.channel_input import Incoming
from cepa.engine import evaluate_shipment
from cepa.web_app import app
from fastapi.testclient import TestClient
from test_production_review import factory, reviewed


@pytest.mark.parametrize("wrapper", [False, True])
@pytest.mark.parametrize("iso,code", [("MU", "28011000"), ("UA", "2801100000"), ("GE", "33049900000"),
                                      ("CL", "28011000"), ("CD", "28011000")])
def test_imported_production_claim_is_rechecked_before_eligibility(monkeypatch, wrapper, iso, code):
    today = date(2026, 12, 30)
    monkeypatch.setattr(channel_input, "as_of_today", lambda: today)
    monkeypatch.setattr(collection, "as_of_today", lambda: today)
    bill = reviewed(factory(iso, code))
    row = bill.model_dump()
    row.update(expected_shipment_date="2027-01-08", assessment_date=today.isoformat())
    blob = json.dumps({"shipment": row} if wrapper else row).encode()
    parsed, meta = intake.parse_uploaded_file(blob, "lot.json", use_live_llm=False)
    assert meta["production_review_required"] and parsed.process_record is None
    assert evaluate_shipment(parsed).status == "HOLD_EVIDENCE"
    draft = {}
    shipment, question = channel_input.intake(draft, Incoming("f01", file=blob, filename="lot.json"))
    assert shipment is None and draft["pending"]["kind"] == "production_record", question
    assert "PROCESS" in question[0] and "إنتاج" in question[1]
    preliminary = Incoming("f02", text="PROCESS OTHER 7 Memo", forwarded=True)
    assert channel_input.intake(draft, preliminary)[0] is None
    checked, _ = channel_input.intake(draft, Incoming("f03", text="إنتاج آخر ٧ ملف الاختبار"))
    assert checked.process_record.page == 7 and checked.process_record.reference == "ملف الاختبار"
    v = evaluate_shipment(checked)
    assert v.status == "QUALIFIES" and "ملف الاختبار" not in v.model_dump_json()


def test_whatsapp_upload_explicit_check_reload_and_review_boundaries(monkeypatch):
    class Anchor(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2026, 12, 30, 6, tzinfo=timezone.utc).astimezone(tz)
    monkeypatch.setattr(business_clock, "datetime", Anchor)
    monkeypatch.setenv("ORIGINBRIDGE_DEMO", "1")
    c = TestClient(app)
    raw = reviewed(factory("MU", "28011000")).model_dump()
    raw.update(expected_shipment_date="2027-01-08", assessment_date="2026-12-30")
    reply = c.post("/api/cases/chat/attachment", data={"mid":"round-001-abcde"},
                   files={"file": ("test.json", json.dumps(raw).encode(), "application/json")})
    assert reply.is_success, reply.text[:120]
    signed = reply.json()
    assert signed["active"] is None and not signed["gate"] and not signed["external_enabled"]
    assert "PROCESS" in signed["messages"][-1]["en"]
    x = c.post("/api/cases/chat/message", json={"text": "PROCESS OTHER 7 New original 286", "mid":"round-002-abcde", "expected":""})
    assert x.is_success, x.text[:120]
    state = c.get("/api/cases/chat/state").json()
    assert state["case"]["state"] == "SCREEN_COMPLETE", state["messages"][-1]["en"]
    assert not state["gate"] and not state["case"]["has_pack"]
    case = c.get("/api/cases/" + state["active"]).json()
    assert case["shipment"]["process_record"]["reference"] == "New original 286"
    assert case["verdict"]["evidence"]["national"]["process_check"]["reported"]
    assert "New original 286" not in json.dumps(case["verdict"])
