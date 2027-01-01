"""Commercial exceptions in real offer text, signed attachments and dialogue."""
from hashlib import sha256
from uuid import uuid4

import pytest

from cepa import quotes
from test_negotiation import A, B, CASES, Exporter


@pytest.fixture
def active(monkeypatch):
    monkeypatch.setenv("ORIGINBRIDGE_DEMO", "1")
    monkeypatch.setenv("CEPA_OFFLINE_ONLY", "1")
    for key in ("ORIGINBRIDGE_VOICE_PYTHON", "ORIGINBRIDGE_MODEL_FILE", "ORIGINBRIDGE_LLAMA_MODULE"):
        monkeypatch.delenv(key, raising=False)
    x = Exporter()
    x.start()
    return x


@pytest.mark.parametrize("condition,code", [
    ("Please wire half the money before we start production.", "payment"),
    ("لازم تحولوا نص المبلغ قبل ما نبدأ.", "payment"),
    ("الباقي عند التسليم. نسدد نصف المبلغ يوم التوقيع.", "payment"),
    ("We can release stock on transfer of funds.", "payment"),
    ("Our courier will bill you separately.", "charges"),
    ("Delivery to the factory is for your account.", "charges"),
    ("Any transport charges are at your expense.", "charges"),
    ("An extra administration charge applies.", "charges"),
    ("تستلمون من المصنع، والنقل على حسابكم.", "charges"),
    ("التأمين منفصل عن السعر.", "charges"),
    ("تضاف رسوم التحميل لاحقا.", "charges"),
    ("السعر ما يشمل التوصيل، عليكم أجرة الشحن.", "charges"),
    ("المدة المذكورة تخص العينة فقط.", "partial_unknown"),
    ("نقدر نسلم الربع الآن والباقي الشهر الجاي.", "partial_unknown"),
    ("This date applies to the first pallet only.", "partial_unknown"),
    ("The cartons are Turkish. We simply distribute them here.", "origin_conflict"),
    ("البضاعة منشأها تركيا ونبيعها هنا.", "origin_conflict"),
    ("نحن مجرد موزعين.", "origin_conflict"),
    ("The stock is in Dubai for distribution only.", "origin_conflict"),
    ("لا تعتمدوا هذا العرض، ما نقدر نوفرها.", "refusal_unclear"),
    ("The buyer must sign a three-year exclusivity contract.", "rider"),
    ("يلتزم المشتري بطلبات لاحقة.", "rider"),
    ("Supplier note: Our unrelated package policy 8 applies.", "rider"),
])
def test_an_affirmative_header_does_not_erase_an_exception(condition, code):
    document = (
        "AED 124500 delivered. Delivery in 6 calendar days. Signed UAE origin declaration attached. "
        "Declaration valid until 2030-01-01. " + condition
    )
    terms = quotes.extract_terms(document)
    assert quotes.COMMERCIAL_ISSUES[code] in terms["issues"]
    assert any(span["field"] == code for span in terms["evidence_spans"])


@pytest.mark.parametrize("condition", [
    "The price includes freight and there is no advance payment.",
    "There is no handling fee. Price and delivery as signed.",
    "Delivery is included. No separate charges.",
    "Full test quantity and agreed test specification confirmed.",
    "All requested units and the approved specifications are confirmed.",
    "كامل الكمية والمواصفات المعتمدة مؤكدة.",
    "التوصيل شامل. لا نطلب أي دفعة مقدمة.",
    "السعر يشمل التوصيل. الدفع كما هو.",
])
def test_clear_affirmations_do_not_create_a_fictitious_exception(condition):
    result = quotes.commercial_conditions(condition, cover=True)
    assert result and all(row["disposition"] == "verified" and not row.get("code") for row in result)


def test_conditional_caption_overrides_clean_attachment_until_explicit_replacement(active):
    x = active
    a, b = x.handset(A), x.handset(B)
    a.offer(123900, 6)
    b.offer(127000, 8)
    x.choose()
    old_check = x.inspection()
    rejected = "السعر ما يشمل التوصيل، عليكم أجرة الشحن."
    original = a.compose(123900, 6, note="The price includes freight.")
    a.attach(original, text=rejected)
    spec = x.mandate
    assert not spec["selected"] and not x.execute(old_check).is_success
    assert next(o["names"] for o in spec["options"] if o["option_id"] == spec["preferred"]) == ["Supplier B"]
    findings = spec["commercial_review"][A]
    assert len(findings) == 2 and all(r["status"] == "contradicted" for r in findings)
    cover = next(r for r in findings if r["cover"])
    assert cover["sha256"] == sha256(rejected.encode()).hexdigest()
    assert x.web.get(CASES + "/" + x.key + "/negotiation/evidence/" + cover["sha256"]).content == rejected.encode()
    assert "أجرة الشحن" in cover["text"]
    assert all("commercial_review" not in p.state() for p in (a, b))
    assert "أجرة الشحن" not in repr(b.state())
    for question in ("Show Supplier A’s conditions.", "هل تتحملون الرسوم الإضافية للمورد أ؟", "اعرض شروط المورد أ"):
        result = x.chat(question)["messages"][-1]
        assert result["tool"] == "supplier_conditions"
        assert "Cover note" in result["en"] and "النص المرافق" in result["ar"]
        assert "أجرة الشحن" in x.desk(question, "ar")["answer"]
    # A missing caption, a conversational fragment and an unmarked PDF all
    # leave the same underlying risk outstanding, even across multiple turns.
    a.attach(original)
    a.say("Nothing else to say.")
    a.offer(123900, 6)
    held = x.mandate
    assert "document_conflict" in held["peers"][A]["latest"]["issues"]
    assert held["commercial_review"][A][0]["earlier"]
    assert not any(o["eligible"] for o in held["options"] if o["names"] == ["Supplier A"])
    a.offer(123900, 6, amended=True, note="The price includes freight. No extra charges.")
    renewed = x.mandate
    assert not renewed["selected"] and not x.read()["selected_supplier_id"]
    assert all(r["status"] == "verified" and not r["earlier"] for r in renewed["commercial_review"][A])
    assert next(o["names"] for o in renewed["options"] if o["option_id"] == renewed["preferred"]) == ["Supplier A"]


def test_unknown_rider_stays_held_even_when_a_confirmation_precedes_it(active):
    x = active
    a = x.handset(A)
    original = a.compose(124500, 7)
    note = "Delivery is included. Our plant ledger clause 17 applies."
    event = uuid4().hex
    a.attach(original, text=note, event_id=event)
    before = x.read()["revision"]
    a.attach(original, text=note, event_id=event)
    assert x.read()["revision"] == before
    assert not x.mandate["preferred"]
    findings = x.mandate["commercial_review"][A]
    assert any(i["status"] == "incomplete" and "clause 17" in i["text"] for i in findings)
    assert "conditions" in x.mandate["peers"][A]["rounds"][-1]["reasons"]
    assert not any("clause 17" in line["en"] for line in a.state()["messages"] if line["sender"] == "agent")


def test_explicit_payment_schedule_needs_review_even_without_a_deposit(active):
    a = active.handset(A)
    a.offer(124000, 6, note="We accept payment in full after delivery. No deposit required.")
    spec = active.mandate
    row = spec["options"][0]
    assert not row["eligible"] and row["blocks"] == ["payment"]
    assert {item["status"] for item in spec["commercial_review"][A]} == {"incomplete", "verified"}


def test_selected_supplier_colloquial_withdrawal_stops_all_chasing(active):
    x = active
    a = x.handset(A)
    a.offer(121100, 8)
    x.choose()
    old_approval = x.inspection()
    before = len(x.mandate["peers"][A]["rounds"])
    a.say("سامحونا، اسحبوا عرضنا الأخير. المصنع وقف.")
    assert not x.execute(old_approval).is_success
    spec = x.mandate
    assert not spec["selected"] and not spec["preferred"]
    assert spec["peers"][A]["state"] == "withdrawn"
    assert len(spec["peers"][A]["rounds"]) == before


@pytest.mark.parametrize("clause,charges", [
    ("Freight and insurance are included.", {}),
    ("The total includes freight AED 400 and insurance AED 500.", {"freight": 400, "insurance": 500}),
    ("No advance required, no additional delivery charges.", {}),
    ("لا نطلب عربون، السعر شامل النقل والتأمين.", {}),
    ("السعر يشمل الشحن ٤٠٠ درهم والتأمين ٣٠٠ درهم.", {"freight": 400, "insurance": 300}),
    ("VAT is already included.", {}),
    ("All-inclusive price, including shipping.", {}),
    ("Express shipping included for free.", {}),
])
def test_clear_inclusions_in_a_cover_cannot_become_a_second_price(active, clause, charges):
    a = active.handset(A)
    a.attach(a.compose(124000, 8), text=clause)
    spec = active.mandate
    latest = spec["peers"][A]["latest"]
    assert latest["charges"] == charges and not latest["issues"]
    assert spec["preferred"] and spec["options"][0]["total_aed"] == 124000
    assert all(row["status"] == "verified" for row in spec["commercial_review"][A])


def test_a_fee_ceiling_applies_to_verified_attachment_and_cover_lines(monkeypatch):
    monkeypatch.setenv("ORIGINBRIDGE_DEMO", "1")
    monkeypatch.setenv("CEPA_OFFLINE_ONLY", "1")
    x = Exporter()
    x.start(allow_expedite=True, max_expedite_aed=900, max_tooling_aed=100)
    a, b = x.handset(A), x.handset(B)
    a.attach(a.compose(124000, 8, note="Rush fee AED 900 included."),
             text="The total includes rush fee AED 900 and tooling AED 100.")
    b.offer(122000, 6, note="Priority fee AED 901 included. Moulds AED 101 included.")
    spec = x.mandate
    choice = next(row for row in spec["options"] if row["option_id"] == spec["preferred"])
    assert choice["names"] == ["Supplier A"] and choice["total_aed"] == 124000
    assert choice["one_off_aed"] == 100 and choice["expedite_aed"] == 900
    assert spec["peers"][A]["latest"]["charges"] == {"expedite": 900, "tooling": 100}
    rejected = next(row for row in spec["options"] if row["names"] == ["Supplier B"])
    assert not rejected["eligible"] and {"expedite", "tooling"}.issubset(rejected["blocks"])
    x.choose()
    assert x.read()["latest_quote"]["negotiated"]["one_off_aed"] == 100


@pytest.mark.parametrize("note,cover,block,status", [
    ("Freight AED 600 included.", "Freight AED 700 included.", "document_conflict", "contradicted"),
    ("Freight AED 120,000 included.", "Insurance AED 5,000 included.", "charges", "contradicted"),
    ("", "Insurance AED 125,000 included.", "charges", "contradicted"),
    ("", "Priority fee included.", "expedite_unknown", "incomplete"),
    ("Moulds included.", "Shipping at no extra cost.", "tooling_unknown", "incomplete"),
    ("Shipping AED 400. Insurance AED 500 included.", "", "charges", "contradicted"),
    ("", "Freight and insurance included except loading.", "charges", "contradicted"),
])
def test_contradictions_and_unpriced_fees_do_not_inherit_an_inclusion(active, note, cover, block, status):
    a = active.handset(A)
    a.attach(a.compose(124000, 8, note=note), text=cover)
    spec = active.mandate
    assert not spec["preferred"] and block in spec["options"][0]["blocks"]
    assert status in {i["status"] for i in spec["commercial_review"][A]}
    if note.startswith("Shipping AED 400."):
        assert spec["peers"][A]["latest"]["charges"] == {"insurance": 500}
