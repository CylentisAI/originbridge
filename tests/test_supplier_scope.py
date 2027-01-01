"""An approved supplier can still return a valid-looking document for the wrong order."""
from datetime import timedelta
import hashlib
import json

import pytest
from fpdf import FPDF

from cepa import quotes, evidence_reader
from cepa.pdf_pack import _find_unicode_fonts, arabic_reshaper, get_display

from cepa import evidence_scope as binding, review_intake, negotiation_terms
from cepa.channel_input import Incoming
from cepa.case_store import transaction
from cepa.schedules import as_of_today
from test_agent_runtime import act, start, approve, upload
from test_negotiation_terms import SCOPE, LOT, OFFER, TODAY, SID, LINE, CASE
from test_product_conversation import cycle
from test_product_operations import room as _room
from test_product_renewal import current, request_link, declaration, proceed, decision
from test_review_service import _pdf

room = _room
CODE = "LAB-GF50"
BOM = dict(
    line_id=LINE, description="50ml Airless PET Bottles, Lotion Pumps & Outer Closures", hs_code="3923.30"
)
SHIPMENT = {"shipment_id": CODE, "bom_lines": [BOM]}
ORDER = binding.subject(shipment=SHIPMENT, line=LINE, supplier=SID, case=CASE, sku="GF50")
BASE = "Signed origin declaration for BOM-04. Made in UAE. Reference DOC-100. Page 1. Valid until 2028-03-25."


def document(main, detail, visual=True):
    if detail.isascii():
        return _pdf(main + " " + detail)
    pdf = FPDF()
    pdf.add_font("test", fname=_find_unicode_fonts()[0])
    pdf.set_font("test", size=11)
    pdf.add_page()
    pdf.multi_cell(170, 7, main, new_x="LMARGIN")
    pdf.multi_cell(
        170, 7, get_display(arabic_reshaper.reshape(detail)) if visual else detail, new_x="LMARGIN"
    )
    return bytes(pdf.output())


@pytest.mark.parametrize(
    "detail,hold",
    [
        ("Issuer: Supplier B.", "wrong_supplier"),
        ("Issued by Supplier C.", "wrong_supplier"),
        ("Signed on behalf of Gulf Example LLC.", "wrong_supplier"),
        ("جهة الإصدار: المورد ب.", "wrong_supplier"),
        ("إقرار صادر عن المورد B.", "wrong_supplier"),
        ("Shipment: LAB-HX71.", "wrong_shipment"),
        ("For shipment K-442.", "wrong_shipment"),
        ("رقم الشحنة: LAB-HX71.", "wrong_shipment"),
        ("SKU: HX71.", "wrong_sku"),
        ("كود الصنف: الآخر.", "wrong_sku"),
        ("Lot: L-33.", "wrong_lot"),
        ("Production batch number: HARY-44.", "wrong_lot"),
        ("رقم الدفعة: ٣٤٢١.", "wrong_lot"),
        ("Line ID: INPUT-Y.", "wrong_material"),
        ("Material ID: OTHER123.", "wrong_material"),
        ("HS code: 7308.90.", "wrong_classification"),
        ("البند الجمركي: ٧٣٠٨٩٠.", "wrong_classification"),
        ("Covered goods: Amber glass bottles 200ml.", "spec"),
        ("الكمية تخص عبوات زجاجية بنية سعة ٢٠٠ مل.", "spec"),
        ("Size 0.1 litre.", "spec"),
        ("Size ١٥ سنتيلتر، عبوات زجاجية.", "spec"),
        ("Covered goods: Door fittings.", "unmatched_goods"),
        ("Covered goods: steel bottles.", "spec"),
        ("Effective 2027-01-02.", "future_start"),
        ("Valid from 2028-02-04.", "future_start"),
        ("تاريخ الاصدار ٢٠٢٨-٠٢-٠٣.", "future_start"),
        ("يسري اعتبارًا من ٢٠٢٨-٠٢-٠٣.", "future_start"),
        ("Date of issue: 2027-11-01.", "future_start"),
        ("Issued on 02/01/27.", "unreadable_start"),
        ("Valid from 2026-15-08.", "unreadable_start"),
        ("Effective 2026-01-01. Valid from 2026-02-04.", "multiple_start"),
    ],
)
def test_each_fact_alone_blocks_body_and_cover(detail, hold):
    assert hold in ORDER.conflicts(detail, TODAY)
    for text, doc in [(BASE + " " + detail, None), (detail, _pdf(BASE)), ("", document(BASE, detail))]:
        info, _ = review_intake.inspect_declaration(
            text=text,
            pdf_bytes=doc,
            supplier_id=SID,
            case_id=CASE,
            line=LINE,
            quote=None,
            minimum_date=TODAY,
            binding=ORDER,
            day=TODAY,
        )
        assert info["status"] == "conflict" and hold in info["conflicts"]
    # The earlier negotiation sees the same control on the paper itself.
    event = Incoming("novel-supplier-quote", file=document(OFFER, detail), filename="paper.pdf")
    q = negotiation_terms.parse_reply(event, mandate=LOT, binding=ORDER, **SCOPE)
    assert hold in q["scope_conflicts"] and not q["declaration_pdf"]
    assert set(binding.negotiation_issues([hold])) <= set(q["issues"])
    # The correction may name a field, never another supplier, private SKU or cross-order value.
    message = " ".join(binding.explanation([hold]))
    assert (
        "Supplier B" not in message
        and CODE not in message
        and "GF50" not in message
        and "HX71" not in message
    )


@pytest.mark.parametrize(
    "facts",
    [
        "Issuer: Supplier A. Shipment: LAB-GF50. SKU: GF50. Covered goods: 50 ml PET bottles.",
        "جهة الإصدار: المورد أ. رقم الشحنة: LAB-GF50. رمز المنتج: GF50. عبوات ٥٠ مل.",
        "Effective 2026-12-29. HS code: 392330. Size 0.05 litre.",
        "Issued by Supplier A. Valid from 2026-02-23. Lot: LAB-GF50.",
        "Made in UAE. 50 millilitres. Shipment date 2027-05-24.",
        "Production lot: LAB-GF50. Material ID: BOM-04. Valid from 2026/09/15.",
        "تم التوقيع في ٢٠٢٦-١٢-٢٩. رقم البند: BOM-04. سعة العبوة ٥٠ مل.",
        "An existing order. Suppliers agree. Covered goods: PET bottles.",
    ],
)
def test_positive_controls(facts):
    assert not ORDER.conflicts(BASE + " " + facts, TODAY)
    info, _ = review_intake.inspect_declaration(
        text=BASE + " " + facts,
        pdf_bytes=None,
        supplier_id=SID,
        case_id=CASE,
        line=LINE,
        quote=None,
        minimum_date=TODAY,
        binding=ORDER,
        day=TODAY,
    )
    assert info["status"] == "review", info
    for visual in (True, False):
        copy = document(BASE, facts, visual)
        info, _ = review_intake.inspect_declaration(
            text="",
            pdf_bytes=copy,
            supplier_id=SID,
            case_id=CASE,
            line=LINE,
            quote=None,
            minimum_date=TODAY,
            binding=ORDER,
            day=TODAY,
        )
        assert info["status"] == "review", info


def test_an_independently_linked_lot_can_differ_from_shipment():
    observations = [
        {"property": "lot", "line_id": "BOM-04", "value": "P-200"},
        {"property": "lot", "line_id": "BOM-05", "value": "P-500"},
    ]

    def allowed(mode):
        shipment = {**SHIPMENT, "supporting_docs": [{"evidence_status": mode, "observations": observations}]}
        return binding.subject(shipment=shipment, line=LINE, supplier=SID)

    assert not allowed("issued").conflicts("Shipment: LAB-GF50. Production lot: P-200.", TODAY)
    assert "wrong_lot" in allowed("issued").conflicts("Lot: P-500", TODAY)
    assert "wrong_lot" in allowed("draft").conflicts("Lot: P-200", TODAY)
    assert "wrong_lot" in allowed("issued").conflicts("Lot: LAB-GF50", TODAY)


@pytest.mark.parametrize(
    "text",
    [
        "Issuer: Supplier B.",
        "Shipment: ABC001.",
        "Covered goods: glass bottles.",
        "SKU: EXTERNAL.",
        "Lot: L-2201.",
    ],
)
def test_classic_quote_cannot_be_confirmed_despite_conflicting_source(client, text):
    opening = approve(client, start(client))
    assert opening["selected_supplier_id"] == "AE-SAMPLE-A"
    expiry = (as_of_today() + timedelta(days=290)).isoformat()
    paper = (
        f"Total AED 124200. Delivery in 12 days. Signed UAE origin declaration attached. Expires {expiry}. "
        + text
    )
    result = upload(client, opening, paper).json()
    assert result["state"] == "AWAITING_EVIDENCE"
    assert any("Evidence conflict" in s for s in result["latest_quote"]["issues"])
    act(
        client,
        result,
        "confirm-evidence",
        {
            "checked": True,
            "fit_checked": True,
            "reference": "Signed p. 1",
            "valid_until": expiry,
            "quote_sha256": result["latest_quote"]["sha256"],
        },
        409,
    )


def test_re_read_before_application_even_when_the_journal_is_consistent(room, monkeypatch):
    owner, k = cycle(room)
    a = current(room)
    request_link(room, "manual")
    text = declaration(a) + " Issuer: Supplier B."
    # A candidate classified under an older parser must be reassessed on acceptance.
    with monkeypatch.context() as m:
        m.setattr(binding.Subject, "conflicts", lambda *args: [])
        assert proceed(room, "file", text=text)["status"] == "review"
    ok = decision(room)
    proceed(room, "accept", 403, **ok)
    with transaction() as db:
        record = db.execute(
            "SELECT details FROM ob_renewal_replies WHERE owner=? AND id=?", (owner, ok["receipt"])
        ).fetchone()
        assert json.loads(record["details"])["file_hash"] == hashlib.sha256(text.encode()).hexdigest()
        assert not db.execute("SELECT 1 FROM ob_versions WHERE owner=? AND version>1", (owner,)).fetchone()


@pytest.mark.parametrize("visual", [True, False])
def test_worker_and_terms_read_the_same_digits(visual):
    row = "رقم الشحنة: LAB-GF50. عبوات ٥٠ مل. المبلغ ١٢٤٬٢٠٠ درهم. تاريخ الإصدار ٢٠٢٦-١٢-٢٨."
    copy = document(BASE, row, visual)
    result = quotes.pdf_text(copy)
    assert row in result
    assert evidence_reader.extract(copy, "statement.pdf") == [result]
    assert not ORDER.conflicts(result, TODAY)


@pytest.mark.parametrize("layout", ["جهة الإصدار", "تاريخ الإصدار ٣٢١"])
def test_no_partial_read_or_silently_dropped_fields(layout):
    from cepa.pdf_script import page_text

    class Page:
        def extract_text(self, **kwargs):
            return layout if kwargs else "جهة الإصدار: المورد أ. رقم الشحنة: ١٢٣"

    with pytest.raises(ValueError, match="reading order"):
        page_text(Page())
