"""Authoritative payment IDs follow an event across separately exported statements."""
from datetime import date, timedelta

import pytest

from cepa import outcome_scope, outcomes
from test_independent_operations import (
    _confirm, _from_passport, _payment, _upload, act, lab, state,
)


def products(lab):
    act(lab, "studio", "portfolio")
    home = state(lab, "products")
    date0 = date.fromisoformat(home["day"])
    items = home["passports"][:2]
    lots = [_from_passport(lab, p, date0 + timedelta(days=6+i), f"FICT-PAYMENT-{i}")
            for i, p in enumerate(items)]
    assert items[0]["sku"] != items[1]["sku"]
    return items, lots


def book(lab, lot):
    return state(lab, "outcomes", lot["case_id"])["data"]["book"]


def advice(index, identifier="TRX-7755-19", *, label="Bank transaction ID", value="822.66"):
    return f"Reference: EXPORT-{index}\n{label}: {identifier}\nNet duty paid: AED {value}"


@pytest.mark.parametrize("label,identifier,value", [
    ("Payment reference", "TRX-7755-19", "822.66"),
    ("رقم التحويل المصرفي", "trx-٧٧٥٥-١٩", "822.66"),
    ("Receipt number", "TRX-7755-19", "861.66"),
    ("Bank transaction ID", "TRX-7755-19", "0"),
])
def test_one_bank_transaction_cannot_feed_two_products(lab, label, identifier, value):
    _, (first, second) = products(lab)
    ok, event = _payment(lab, first, advice(1), ref="EXPORT-1")
    assert ok.is_success
    conflict = advice(2, identifier, label=label, value=value)
    blocked, receipt = _payment(lab, second, conflict, amount=value, ref="EXPORT-2")
    assert blocked.status_code == 400 and "another shipment" in blocked.text
    assert first["case_id"] not in blocked.text and "7755" not in blocked.text
    assert book(lab, first)["metrics"]["paid_aed"] == 822.66
    assert book(lab, second)["metrics"]["paid_aed"] is None
    act(lab, "outcomes", "dispute", {"id": event, "confirm": True, "note": "Confirm original lot."},
        key=first["case_id"])
    again = _confirm(lab, second, receipt, "EXPORT-2", association="Checked with the source.")
    assert again.status_code == 400
    act(lab, "outcomes", "withdraw", {"id": event, "confirm": True, "note": "Correcting original lot."},
        key=first["case_id"])
    corrected = _confirm(lab, second, receipt, "EXPORT-2", association="Checked with the source.")
    assert corrected.is_success
    assert book(lab, second)["metrics"]["paid_aed"] == float(value)


def test_a_sale_settlement_cannot_reuse_a_duty_payment(lab):
    _, (first, second) = products(lab)
    ok, _ = _payment(lab, first, advice(1), ref="EXPORT-1")
    assert ok.is_success
    moved = "Reference: CREDIT-552\nUTR: TRX-7755-19\nPrice settled: AED 1822.66"
    upload = _upload(lab, second, "settlement", moved.encode())
    decision = _confirm(lab, second, upload.json()["id"], "CREDIT-552", association="Original payment statement.")
    assert decision.status_code == 400 and "another shipment" in decision.text
    assert book(lab, second)["metrics"]["settled_aed"] is None


def test_distinct_identifiers_and_equal_amounts_can_coexist(lab):
    _, (first, second) = products(lab)
    for i, lot in enumerate([first, second]):
        accepted, _ = _payment(lab, lot, advice(i, f"TX-{i}"), ref=f"EXPORT-{i}")
        assert accepted.is_success
        assert book(lab, lot)["metrics"]["paid_aed"] == 822.66


def test_rechecked_legacy_event_freezes_both_books_without_editing_their_sources(lab, monkeypatch):
    _, (first, second) = products(lab)
    ok, _ = _payment(lab, first, advice(1), ref="EXPORT-1")
    assert ok.is_success
    before = book(lab, first)["digest"]
    with monkeypatch.context() as legacy:
        legacy.setattr(outcomes.proof, "unused", lambda *args: None)
        other, receipt = _payment(lab, second, advice(2), ref="EXPORT-2")
        assert other.is_success
    for lot in (first, second):
        held = book(lab, lot)
        assert not held["closed"] and held["integrity"] == "allocation"
        assert held["metrics"]["paid_aed"] is None and not held["purchase_supported"]
    act(lab, "outcomes", "withdraw", {"id": receipt, "confirm": True, "note": "Wrong product allocation."},
        key=second["case_id"])
    assert book(lab, first)["digest"] == before and book(lab, first)["metrics"]["paid_aed"] == 822.66


def test_explicit_wrong_product_or_version_cannot_be_overridden_by_a_note(lab):
    (a, b), (lot, _) = products(lab)
    for i, row in enumerate([f"SKU: {b['sku']}", f"رمز المنتج: {b['sku']}", f"Product passport ID: {b['id']}",
                             f"Passport version: v{a['version'] + 1}", "إصدار جواز المنتج: ٩٩"]):
        bad, _ = _payment(lab, lot, advice(i)+"\n"+row, ref=f"EXPORT-{i}")
        assert bad.status_code == 400 and b["id"] not in bad.text
    good = f"SKU: {a['sku']}\nProduct passport ID: {a['id']}\nPassport version: v{a['version']}"
    response, _ = _payment(lab, lot, advice(877)+"\n"+good, ref="EXPORT-877")
    assert response.is_success


def test_explicit_event_conflicts_within_a_single_report_do_not_collapse_to_one_amount(lab):
    _, (lot, _) = products(lab)
    for i in (1, 2):
        ok, _ = _payment(lab, lot, advice(i, f"DEBIT-{i}"), ref=f"EXPORT-{i}")
        assert ok.is_success
    now = book(lab, lot)
    assert now["status"] == "disputed" and now["metrics"]["paid_aed"] is None
    assert "source_event" in {p["key"] for p in now["issues"]}


def test_supplier_own_sku_is_distinct_from_finished_product_identity():
    linked = {"sku": "CARE-01"}
    assert not outcome_scope.scan("supplier", ["SKU: PACK-04"], {}, passport=linked)[1]
    assert outcome_scope.scan("supplier", ["Finished product SKU: PACK-04"], {}, passport=linked)[1]
