"""Import evidence must support the same product, country and customs entry."""
from copy import deepcopy
from datetime import date

import pytest

from cepa import outcome_evidence as ev, outcome_scope as scope, outcome_proof as proof
from test_actuals import act, example, confirm, receipt, result, room, upload

INDIA = dict(shipment_id="DXB-217", destination_corridor="UAE-IN", product_hs_code="3304.99.90")


@pytest.mark.parametrize("line,key", [
    ("HS code: 8471300000", "hs"), ("رمز النظام المنسق: ٤٨١٩٢٠٠٠", "hs"),
    ("Destination HS: 33049991", "hs"), ("Country of destination: Chile", "destination"),
    ("بلد المقصد: تركيا", "destination"), ("Destination: AU", "destination"),
    ("Shipment: DXB-217 and DXB-218", "shipment"), ("Case ID: OB-OTHER", "case"),
    ("Import entry number: 100\nCustoms entry: 101", "entry"),
    ("رقم البيان الجمركي: ١٩٤\nرقم البيان الجمركي: ٧٢٢", "entry"),
    ("Import entry date: 2026-02-29", "entry_date"),
    ("Currency: USD", "currency"),
])
def test_explicit_mismatch_uses_exact_line_anywhere(line, key):
    _, hold = scope.scan("assessment", ["An amount selected here.", "Source\n" + line], INDIA,
                         case_id="OB-CURRENT", currency="AED")
    assert hold["key"] == "source_" + key and hold["page"] == 2
    assert hold["line"] == 2 + line.count("\n")
    assert len(hold["text"]) == 2 and all(hold["text"])


@pytest.mark.parametrize("line", [
    "HS code: 330499", "Destination HS: 3304.99.90", "HS: ٣٣٠٤٩٩٩٠",
    "Destination country: IN", "بلد المقصد: الهند", "Importing country: India",
    "Case: OB-CURRENT\nShipment: DXB-217", "Material HS: 392330\nCurrency: AED",
    "Statement number: 101\nReference: 193\nInvoice number: 314",
])
def test_ordinary_labels_and_distinct_references_are_permitted(line):
    _, hold = scope.scan("assessment", [line], INDIA, case_id="OB-CURRENT", currency="AED")
    assert hold is None


def test_different_country_and_subdivision_remain_held():
    shipment = dict(INDIA, destination_corridor="UAE-EAEU")
    assert scope.scan("broker", ["Destination: Kazakhstan"], shipment)[1] is None
    assert scope.scan("broker", ["Destination: Russia"], shipment)[1]["key"] == "source_destination"
    assert scope.scan("supplier", ["Material HS: 392330"], shipment)[1] is None
    assert scope.scan("supplier", ["Destination HS: 392330"], shipment)[1]["key"] == "source_hs"


@pytest.mark.parametrize("trial", [
    "HS code: 8471300000\nDestination country: Australia",
    "رمز النظام المنسق: ٤٨١٩٢٠٠٠\nبلد المقصد: تركيا",
])
def test_wrong_lot_cannot_replace_broker_or_contribute_to_impact(room, trial):
    key, _, data = example(room)
    original = next(x["id"] for x in data["receipts"] if x["kind"] == "broker")
    statement = f"RECORD-241\nIdentical entry value: AED 683000\nDuty without preference: AED 999999\n{trial}"
    record = upload(room, "broker", statement.encode())["id"]
    assert receipt(room, key, record)["source_conflict"]["line"] == 4
    confirm(room, key, record, supersedes=[original], note="Revised ordinary assessment", code=400)
    held = result(room)
    assert held["book"]["status"] == "disputed" and held["impact"][0]["converted"] == 0
    assert held["impact"][0]["confirmed_totals"]["documented_duty_reduction_aed"] is None
    assert receipt(room, key, original)["status"] == "confirmed"
    act(room, "outcomes", "withdraw", {"id": record, "confirm": True, "note": "For a different shipment."})
    assert result(room)["book"]["metrics"]["documented_duty_reduction_aed"] == 150260


@pytest.mark.parametrize("other", [
    "رقم البيان الجمركي: ٧٢٢X\nتاريخ البيان الجمركي: ٢٠٢٦-١٢-٢٩",
    "Bill of entry no.: 194X\nImport entry date: 2026-12-27",
])
def test_payment_and_comparison_must_agree_across_amendments(room, other):
    key, _, data = example(room)
    def replace(role, body, ref, record):
        fresh = upload(room, role, (ref + "\n" + body).encode())["id"]
        confirm(room, key, fresh, ref=ref, supersedes=[record], note="Revised statement with entry")
        return fresh

    prior = {x["kind"]: x["id"] for x in data["receipts"]}
    replace("broker", "Import entry number: 194X\nImport entry date: 2026-12-29\n"
            "Identical entry value: AED 683000\nDuty without preference: AED 150000", "R-1", prior["broker"])
    wrong = replace("payment", other + "\nNet duty paid: AED 0", "R-2", prior["payment"])
    held = result(room)
    assert held["book"]["status"] == "disputed" and not held["book"]["closed"]
    assert held["book"]["metrics"]["documented_duty_reduction_aed"] is None
    assert held["impact"][0]["converted"] == 0
    before = held["book"]["digest"]
    replace("payment", "رقم البيان الجمركي: ١٩٤X\nتاريخ البيان الجمركي: ٢٠٢٦-١٢-٢٩\n"
            "Net duty paid: AED 0", "R-3", wrong)
    corrected = result(room)
    assert corrected["book"]["closed"] and corrected["book"]["digest"] != before
    assert corrected["book"]["metrics"]["documented_duty_reduction_aed"] == 150000
    assert corrected["impact"][0]["converted"] == 1
    assert receipt(room, key, wrong)["status"] == "superseded"


def test_review_existing_books_with_no_source_id_assumption(monkeypatch):
    # Recheck evidence in old read-only editions without rewriting signed bytes.
    docs = []
    for entry, kind in [("242", "payment"), ("117", "assessment")]:
        identifiers, _ = scope.scan(kind, ["Import entry: " + entry], INDIA)
        docs.append(dict(signature=kind, decision={}, status="confirmed", kind=kind,
                         id="EV-" + entry, source_scope=identifiers))
    original = {"digest": "preserved", "status": "reconciled", "issues": [], "closed": True,
                "metrics": {"documented_duty_reduction_aed": 29}}
    frozen = deepcopy(original)
    monkeypatch.setattr(proof, "_overlap", lambda *a: False)
    held = proof.reviewed(None, "owner", "case", original, docs)
    assert original == frozen and held["digest"] == original["digest"]
    assert held["status"] == "disputed" and held["metrics"]["documented_duty_reduction_aed"] is None
    assert not held["purchase_supported"] and not held["supplier_records"]


@pytest.mark.parametrize("kwargs", [dict(rate_source="Example bank 29 Dec"), dict(rate="3.65", rate_source="example bank")])
def test_fx_is_never_guessed_when_a_foreign_total_is_confirmed(kwargs):
    req = ev.Decision.model_validate(dict(
        id="EV-" + "0" * 16, confirm=True, reference="RECORD-241", issued="2026-12-29",
        currency="USD", entries={"paid_aed": {"page": 1, "line": 2, "value": "500"}}, **kwargs))
    doc = dict(kind="payment", pages=["RECORD-241\nNet duty paid: USD 500\nShipment: DXB-217"], signature="test")
    with pytest.raises(ValueError, match="dated source"):
        ev.verify(req, doc, INDIA, date(2026,12,29))


@pytest.mark.parametrize("bank", [
    "Invoice 14857190", "2026-12-29", "Bank 2026-12-30", "Bank 2026-11-31",
    "المصرف ٣١ فبراير ٢٠٢٦", "المصرف ٣٠ ديسمبر ٢٠٢٦",
    "Bank 2026-02-01 and 2026-07-01",
])
def test_exchange_source_is_identified_and_contemporaneous(bank):
    assert scope.conversion_issue("USD", bank, "2026-12-25", date(2026, 12, 29))["key"] == "source_fx"


@pytest.mark.parametrize("bank", [
    "Bank 2026-12-29", "Bank 29 Dec", "Bank 29 December 2026", "المصرف ٢٩ ديسمبر ٢٠٢٦",
])
def test_dated_exchange_source_formats(bank):
    assert scope.conversion_issue("USD", bank, "2026-12-25", date(2026, 12, 29)) is None


def test_yearless_rate_uses_the_payment_year_even_across_new_year():
    today = date(2027, 1, 1)
    issued = today.isoformat()
    assert scope.conversion_issue("USD", "Bank 29 Dec", issued, today)["key"] == "source_fx"
    assert scope.conversion_issue("USD", "Bank 29 Dec 2026", issued, today) is None
    assert scope.conversion_issue("USD", "Bank 29 Dec", "2026-12-30", today) is None
    assert scope.conversion_issue("USD", "Bank 2027-01-01", issued, today) is None


def test_foreign_source_can_be_checked_directly_in_arabic():
    doc = dict(kind="payment", pages=["RECORD-241\nصافي الرسم المدفوع: USD ٥٠٠\nShipment: DXB-217"],
               signature="test")
    req = ev.Decision.model_validate(dict(
        id="EV-" + "0" * 16, confirm=True, reference="RECORD-241", issued="2026-12-29",
        currency="USD", rate="٣٫٦٧٢٥", rate_source="المصرف ٢٩ ديسمبر ٢٠٢٦",
        entries={"paid_aed": {"page": 1, "line": 2, "value": "٥٠٠"}}))
    outcome = ev.verify(req, doc, INDIA, date(2026, 12, 29))
    assert outcome["rate"] == "3.6725" and outcome["facts"]["paid_aed"]["amount"] == 1836.25


def test_currency_suggestion_requires_one_consistent_printed_unit_and_never_guesses_a_rate():
    original = "Reference: PM-2026\nShipment: DXB-217\nصافي الرسم المدفوع: USD ٥٠٠"
    code, anchors = ev.readings("payment", [original])
    assert code == "USD" and anchors == {"paid_aed": [{"page": 1, "line": 3, "value": "500"}]}
    assert ev.readings("payment", [original, "Net duty paid: EUR 500"]) == (None, {})
    assert ev.readings("payment", ["Net duty paid: 500"]) == (None, {})
    assert ev.suggest("payment", [original]) == {}


@pytest.mark.parametrize("label", [
    "Import entry date: 2026-12-30", "تاريخ البيان الجمركي: ٢٠٢٦-١٢-٣٠",
])
def test_future_entry_is_not_an_actual(label):
    doc = dict(kind="payment", pages=["RECORD-241\nNet duty paid: AED 500\nShipment: DXB-217\n" + label],
               signature="test")
    req = ev.Decision.model_validate(dict(
        id="EV-" + "0" * 16, confirm=True, reference="RECORD-241", issued="2026-12-29",
        entries={"paid_aed": {"page": 1, "line": 2, "value": "500"}}))
    with pytest.raises(ValueError, match="entry date"):
        ev.verify(req, doc, INDIA, date(2026, 12, 29))


@pytest.mark.parametrize("footer", [
    "Non-binding price forecast only", "Scenario only. For training purposes.",
    "Fictional evidence only", "Illustrative payment", "Projected net amount",
    "محاكاة فقط. عرض غير ملزم.", "هذه الأرقام تقديرية فقط", "ليست إثباتاً للدفع",
])
def test_projections_and_exercise_exports_never_evidence_actual_cash(footer):
    source = "Reference: RECORD-241\nNet duty paid: AED 500\nShipment: DXB-217\n" + footer
    doc = dict(kind="payment", pages=[source], signature="test")
    req = ev.Decision.model_validate(dict(
        id="EV-" + "0" * 16, confirm=True, reference="RECORD-241", issued="2026-12-29",
        entries={"paid_aed": {"page": 1, "line": 2, "value": "500"}}))
    with pytest.raises(ValueError, match="scenario"):
        ev.verify(req, doc, INDIA, date(2026,12,29))


def test_uncommitted_projection_never_reaches_actuals(room):
    key = act(room, "studio", "signed")["case_id"]
    first = result(room)
    assert first["forecast"]["original"]["gross_aed"] == 143000
    assert first["impact"][0]["confirmed_totals"]["net_combined_aed"] is None
    pending = upload(room, "payment", b"RECORD-241\nNet duty paid: AED 123\nScenario only")
    confirm(room, key, pending["id"], code=400)
    last = result(room)
    assert last["book"]["metrics"]["paid_aed"] is None
    assert last["impact"][0]["converted"] == 0 and not last["book"]["closed"]


@pytest.mark.parametrize("statement", [
    "The source declaration was issued in error.", "The signature was copied.",
    "We supplied a different lot.", "الوثيقة مزورة", "ألغينا الإقرار", "هذه شحنة مختلفة",
])
def test_explicit_wrong_lot_or_authenticity_blocks_later_reliance(statement):
    flag = ev.status_conflict("payment", ["Reference: AA-119\nNet duty paid: AED 123", statement])
    assert flag["page"] == 2 and flag["line"] == 1


def test_a_foreign_manufacturer_may_supply_a_verified_cost():
    assert not ev.status_conflict("supplier", ["Country of production: Poland\nFinal line cost: AED 123"])
