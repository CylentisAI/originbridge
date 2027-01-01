"""End-to-end KR exporter turn, two simulated supplier phones and a proactive alert.

The transcription is supplied on the same channel boundary as a provider
transcript. The original workbook, new supplier PDFs, case, seal, alert and
independent verification are real local test artifacts. No outside delivery.
"""
from datetime import date, datetime, timedelta, timezone
from hashlib import sha256
from io import BytesIO
from pypdf import PdfReader
from uuid import uuid4
from openpyxl import load_workbook
from test_negotiation import A, B, Exporter, WORKBOOK, CASES, _read
from test_product_operations import state, act
from cepa import business_clock, channel
from cepa.channel_input import Incoming
from cepa.case_store import transaction

NOTE = ("I have an AED 650,000 shipment of skincare products for Seoul, South Korea. "
        "I need to dispatch within 12 days. I can spend another AED 15,000 fixing "
        "the sourcing problem. Don't commit to an order without asking me.")


def workbook(tmp_path):
    book = load_workbook(WORKBOOK)
    buyer = "Fictional botanicals buyer in Seoul"
    hs = "3304991000"
    for cell, value in {"C7":"KR-PRIVATE-01", "C10":"UAE-KR", "C12":hs, "C18":0, "C21":buyer}.items():
        book["Shipment"][cell] = value
    book["Materials"]["C7"] = "Unscented skin cream base for further formulation"
    book["Materials"]["D7"] = "3304.99"
    book["Materials"]["J11"] = 18
    for row in (7, 8, 9):
        book["Documents"][f"D{row}"] = hs
    for row in (7, 8, 9, 10):
        book["Documents"][f"H{row}"] = buyer
    path = tmp_path/"seoul.xlsx"
    book.save(path)
    return path


def test_seoul_rescue_disruption_and_passport_advance(monkeypatch, tmp_path):
    class Anchor(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2026, 12, 30, 6, tzinfo=timezone.utc).astimezone(tz)

    monkeypatch.setattr(business_clock, "datetime", Anchor)
    monkeypatch.setenv("ORIGINBRIDGE_DEMO", "1")
    x = Exporter(create=False)
    bystander = Exporter(create=False)
    x.chat("Demo negotiation")
    first = channel.receive(x.owner, Incoming(uuid4().hex, text=NOTE, voice=True))
    assert first["state"] == "COLLECTING"
    view = x.chat(file=workbook(tmp_path))
    assert view["gate"]["type"] == "mandate" and not view["external_enabled"]
    assert any(m.get("voice") and m["en"] == NOTE for m in view["messages"])
    original = x.read()
    assert original["original_shipment"]["destination_corridor"] == "UAE-KR"
    assert original["ship_by"] == "2027-01-11"
    initial = original["initial_verdict"]
    assert initial["status"] == "DOES_NOT_QUALIFY"
    assert initial["economics"]["comparison_basis"] == "forecast"
    assert initial["duty_at_stake_per_shipment_aed"] == 16900  # 650,000 × (6.5% − 3.9%)
    assert original["target_line_id"] == "BOM-04" and len(initial["swap_plans"]) == 1
    assert x.mandate["terms"]["max_extra_aed"] == 15000
    channel.receive(x.owner, Incoming(uuid4().hex, text=view["gate"]["command"], voice=True))
    assert x.mandate["status"] == "draft" and all(not p["rounds"] for p in x.mandate["peers"].values())
    x.chat(approve=True)
    a, b = x.handset(A), x.handset(B)
    a.say("السعر ١٤٠٠٠٠ درهم، التسليم خلال ١٤ يوما، أطلب دفعة مقدمة.")
    counter = a.state()["messages"][-1]["ar"]
    assert "12" in counter and "الدفع" in counter
    a.attach(a.compose(121000, 5), text="I can supply half of this order, only with a 50% advance.")
    b.offer(123500, 8)
    first, second = x.mandate["options"]
    assert first["names"] == ["Supplier B"] and first["eligible"]
    assert second["names"] == ["Supplier A"] and not second["eligible"]
    assert {"payment", "partial_unknown", "document_conflict"} <= set(second["blocks"])
    stale = x.choice()
    b.say("أسحب عرضي السابق بالكامل. لا يمكنني توريد هذه الكمية.")
    assert x.mandate["peers"][B]["state"] == "withdrawn" and not x.mandate["preferred"]
    assert x.execute(stale).status_code == 409
    expiry = (date.fromisoformat(original["ship_by"]) + timedelta(days=8)).isoformat()
    source = a.offer(122400, 5, amended=True, expiry=expiry)
    best = x.mandate["options"][0]
    assert best["names"] == ["Supplier A"] and best["eligible"]
    assert best["total_aed"] == 122400 and best["extra_aed"] == 4400
    assert best["origin"]["status"] == "QUALIFIES"
    assert best["lines"][0]["sha256"] == sha256(source).hexdigest()
    assert x.chat(approve=True)["case"]["state"] == "AWAITING_EVIDENCE"
    assert not x.read()["has_pack"]
    prompt = _read(x.web.get(CASES + "/chat/state"))["gate"]["command"]
    final = x.chat(f"{prompt} {expiry} Fictional Supplier A declaration page 2")
    assert final["gate"]["type"] == "seal"
    details = final["messages"][-1]["en"]
    assert all(amount in details for amount in ("16,900", "4,400", "12,500"))
    assert "forecast" in details.lower()
    x.chat(approve=True)
    x.assert_verified()
    sealed = x.read()
    pdf = x.web.get(sealed["pdf_url"])
    assert pdf.status_code == 200
    text = PdfReader(BytesIO(pdf.content)).pages[0].extract_text()
    assert "협정관세율" in text and "Annex 17-9" in text
    assert sealed["verdict"]["evidence"]["version"] in text
    assert "[U+" not in text
    x.chat("Save passport KR-07")
    product = state(x.web, "products")
    card, = product["passports"]
    assert card["sku"] == "KR-07" and card["shipment"]["destination_corridor"] == "UAE-KR"
    assert not [m for m in product["data"]["alerts"] if m["kind"] == "declaration"]
    x.advance(24 * 7)
    checked = state(x.web, "products")
    alerts = {m["line_id"]: m for m in checked["data"]["alerts"] if m["kind"] == "declaration"}
    assert set(alerts) == {"BOM-04", "BOM-05"}
    assert all(m["draft"] and m["draft_ar"] and m["exposure_aed"] == m["current_aed"] == 16900
               and m["exposure_basis"] == "forecast" and m["market"] == "UAE-KR" for m in alerts.values())
    assert "13 days" in alerts["BOM-04"]["en"] and "11 days" in alerts["BOM-05"]["en"]
    turns = _read(x.web.get(CASES + "/chat/state"))["messages"]
    assert any(t.get("tool") == "product_alert" and "16,900" in t["en"]
               and "forecast" in t["en"] and t["ar"] for t in turns)
    assert not state(bystander.web, "products")["passports"]
    assert not state(bystander.web, "products")["data"]["alerts"]
    assert not bystander.web.get(CASES + "/" + x.key).is_success
    with transaction() as db:
        assert not db.execute("SELECT 1 FROM ob_tasks WHERE kind IN ('outbound','paired_send')").fetchone()
