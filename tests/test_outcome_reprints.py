"""One customs entry or expressly identified consignment can support only one shipment result."""
import pytest

from cepa import outcome_scope, outcomes
from test_independent_operations import act, lab, _multi_lot, _payment, _confirm, _upload, _lot_plan, state
from test_outcome_payments import book
from test_actuals import room, example, talk


def bill(ref, scope, amount="822.66"):
    return f"Reference: {ref}\n{scope}\nNet duty paid: AED {amount}"


BASE = "Customs entry number: ME-110029\nImport entry date: 2026-11-02"


@pytest.mark.parametrize("copy", [
    "رقم البيان الجمركي: me-١١٠٠٢٩\nتاريخ البيان الجمركي: ٢٠٢٦-١١-٠٢",
    "Bill of entry no.: ME-110029",
    BASE,
])
def test_reprint_cannot_create_a_second_payment_for_one_customs_line(lab, copy):
    a, b = _multi_lot(lab)
    first, event = _payment(lab, a, bill("DOC-111", BASE), ref="DOC-111")
    assert first.is_success, first.text[:120]
    other, doc = _payment(lab, b, bill("DOC-222", copy, "999"), amount="999", ref="DOC-222")
    assert other.status_code == 400 and "customs entry" in other.text
    assert "110029" not in other.text and a["case_id"] not in other.text
    assert book(lab, a)["metrics"]["paid_aed"] == 822.66
    assert book(lab, b)["metrics"]["paid_aed"] is None
    act(lab, "outcomes", "dispute", {"id": event, "confirm": True, "note": "Review allocation."},
        key=a["case_id"])
    assert _confirm(lab, b, doc, "DOC-222", association="Review new copy.").status_code == 400
    act(lab, "outcomes", "withdraw", {"id": event, "confirm": True, "note": "Wrong previous lot."},
        key=a["case_id"])
    assert _confirm(lab, b, doc, "DOC-222", association="Resolved new copy.").is_success
    assert book(lab, b)["metrics"]["paid_aed"] == 999


def test_a_broker_reprint_cannot_feed_a_second_case_as_evidence_of_a_different_type(lab):
    a, b = _multi_lot(lab)
    ok, _ = _payment(lab, a, bill("DOC-111", BASE), ref="DOC-111")
    assert ok.is_success
    text = "Reference: AGT-222\n" + BASE + "\nIdentical entry value: AED 648000\nDuty without preference: AED 142560"
    rec = _upload(lab, b, "broker", text.encode())
    status = _confirm(lab, b, rec.json()["id"], "AGT-222", association="Original agent statement.")
    assert status.status_code == 400 and "customs entry" in status.text


def test_recheck_legacy_reprint_and_recover_unchanged_first_edition(lab, monkeypatch):
    a, b = _multi_lot(lab)
    ok, _ = _payment(lab, a, bill("DOC-111", BASE), ref="DOC-111")
    assert ok.is_success
    first = book(lab, a)["digest"]
    with monkeypatch.context() as legacy:
        legacy.setattr(outcomes.proof, "unused", lambda *args: None)
        ok, doc = _payment(lab, b, bill("DOC-222", BASE), ref="DOC-222")
        assert ok.is_success
    for lot in (a, b):
        held = book(lab, lot)
        assert held["integrity"] == "allocation" and held["metrics"]["paid_aed"] is None
        assert not held["purchase_supported"] and not held["duty_supported"] and not held["closed"]
        assert "البيان الجمركي" in held["issues"][0]["text"][1]
    act(lab, "outcomes", "withdraw", {"id": doc, "confirm": True, "note": "Wrong case on reprint."},
        key=b["case_id"])
    assert book(lab, a)["digest"] == first and book(lab, a)["metrics"]["paid_aed"] == 822.66


def test_different_entry_days_are_distinguishable_and_coincidental_amounts_are_insufficient(lab):
    a, b, c = _multi_lot(lab, count=3)
    for i, (lot, fields) in enumerate(zip((a, b, c), (BASE, BASE.replace("11-02", "11-03"),
                                                       BASE.replace("ME-11", "AA-11")))):
        ref = f"R-{i}-DISTINCT"
        ok, _ = _payment(lab, lot, bill(ref, fields), ref=ref)
        assert ok.is_success, ok.text[:180]
        assert book(lab, lot)["metrics"]["paid_aed"] == 822.66


def test_one_statement_can_name_different_national_lines(lab):
    _, _, fields = _lot_plan(lab, overseas=True, facts=False)
    a = state(lab, "products", act(lab, "products", "start", fields)["case_id"])["case"]
    fields.update(market="UAE-IN", hs="33049990", shipment_id="FICT-LOT-083")
    b = state(lab, "products", act(lab, "products", "start", fields)["case_id"])["case"]
    assert a["shipment"]["product_hs_code"] != b["shipment"]["product_hs_code"] or (
        a["shipment"]["destination_corridor"] != b["shipment"]["destination_corridor"])
    for lot, ref in ((a, "DOC-AAA"), (b, "DOC-BBB")):
        ok, _ = _payment(lab, lot, bill(ref, BASE), ref=ref)
        assert ok.is_success


def test_explicit_consignment_overrides_changed_customs_reference():
    a = {("ship-01", "me-110029", "2026-11-02")}
    assert outcome_scope.same_consignment(a, "payment", ["Shipment: SHIP-01\nCustoms entry: ME-99"])
    assert outcome_scope.same_consignment(a, "invoice", ["رقم الشحنة: SHIP-٠١"])
    assert not outcome_scope.same_consignment(a, "invoice", ["Journal entry: ME-110029"])
    assert not outcome_scope.same_consignment(a, "payment", ["Shipment: SHIP-011"])


def test_earnings_are_exporter_margin_and_scope_is_visible(room):
    key, case, record = example(room)
    margin = record["book"]["metrics"]["actual_exporter_margin_aed"]
    for text in ("How much did I actually make on the last shipment?", "كم ربحت فعلاً من آخر شحنة؟",
                 "How much did we earn?", "كم كسبنا من هذه الشحنة؟"):
        reply = talk(room, text)["messages"][-1]
        assert reply["tool"] == "outcome_summary" and reply["read_only"], reply
        assert reply["measures"] == ["actual_exporter_margin_aed"]
        assert all(f"{margin:,.2f}" in reply[lang] for lang in ("en", "ar"))
        if "last" in text or "آخر" in text:
            assert case["shipment"]["shipment_id"] in reply["en"]
    assert book(room, case)["digest"] == record["book"]["digest"]
    for text in ("How much would I actually make if I raise my price?", "لو رفعت السعر كم سأربح؟"):
        reply = talk(room, text)["messages"][-1]
        assert reply.get("tool") != "outcome_summary"
    act(room, "studio", "signed")
    other = state(room)["case"]
    _upload(room, other, "payment", b"New payment record.\nNet duty paid: AED 500")
    reply = talk(room, "How much did I actually make on the last shipment?")["messages"][-1]
    assert reply["tool"] == "outcome_summary" and "several shipment" in reply["en"]
    assert f"{margin:,.2f}" not in reply["en"] and key not in reply["en"]


@pytest.mark.parametrize("corridor,code,other", [
    ("UAE-IN", "33049990", "3304.99.90"),
    ("UAE-IN", "33049990", "٣٣٠٤.٩٩.٩٠"),
    ("UAE-IL", "1234567890", "1234567890/1"),
    ("UAE-NZ", "1234567890", "1234567890 A"),
])
def test_control_format_is_not_a_new_customs_line(corridor, code, other):
    assert outcome_scope.same_line(corridor, code, other)
    assert not outcome_scope.same_line(corridor, code, code[:-1] + "3")
