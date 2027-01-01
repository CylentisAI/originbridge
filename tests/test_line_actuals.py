"""A proposed first contact and a documented purchase are different facts."""
from datetime import date

import pytest

from cepa import outcome_lots, outcomes
from cepa.case_store import transaction
from test_independent_operations import lab, _post_shipment, _post_documents, DOCUMENTS, _upload, _confirm  # noqa: F401
from test_product_operations import state


def test_record_unquoted_cost_without_ever_crediting_a_proposed_supplier(lab):  # noqa: F811
    case = _post_shipment(lab, "shipment")
    key = case["case_id"]
    with transaction() as db:
        owner = db.execute("SELECT owner FROM ob_cases WHERE id=?", (key,)).fetchone()[0]
        record, order, subjects = outcome_lots.context(db, owner, key)
        proposed = record["selected_supplier_id"]
    assert proposed and record["latest_quote"] == {}
    assert not order["supplier_ids"] and not order["quote_hash"]
    assert "supplier a" not in subjects[0].names
    _post_documents(lab, case, DOCUMENTS)
    data = state(lab, "outcomes", key)["data"]
    book = data["book"]
    assert book["closed"] and book["purchase_supported"]
    assert book["metrics"]["supplier_aed"] == 125000
    assert book["metrics"]["additional_uae_procurement_aed"] == 43000
    assert not book["supplier"] and not book.get("supplier_records")
    assert not data["forecast"]["selection"]
    assert not outcomes.supplier_record(owner, proposed)
    decision = next(d["decision"] for d in data["receipts"] if d["kind"] == "supplier")
    assert decision["allocation"] == dict(
        line="BOM-04", order_hash=None, participants=[], mode="line_only", supplier_ids=[]
    )


@pytest.mark.parametrize(
    "claim", ["Supplier: Supplier A", "Partial delivery", "Material: BOM-02", "Shipment: WRONG-123"]
)
def test_unquoted_receipt_is_still_screened_before_confirmation(lab, claim):  # noqa: F811
    case = _post_shipment(lab, "shipment")
    raw = (
        f"Reference: UNQUOTED-001\nShipment: {case['shipment']['shipment_id']}\n"
        f"{claim}\n{DOCUMENTS['supplier']}"
    ).encode()
    uploaded = _upload(lab, case, "supplier", raw)
    assert uploaded.status_code == 200
    assert _confirm(lab, case, uploaded.json()["id"], "UNQUOTED-001").status_code == 400
    view = state(lab, "outcomes", case["case_id"])["data"]["book"]
    assert not view["closed"] and not view["purchase_supported"] and not view["supplier"]


def test_withdrawn_or_malformed_quote_does_not_enable_an_unquoted_line(lab):  # noqa: F811
    case = _post_shipment(lab, "shipment")
    key = case["case_id"]
    with transaction() as db:
        owner = db.execute("SELECT owner FROM ob_cases WHERE id=?", (key,)).fetchone()[0]
        record, _, parties = outcome_lots.context(db, owner, key)
    for change in (
        {"quotes": [{"outcome": "WITHDRAWN"}]},
        {"quote_count": 1},
        {"latest_quote": {"negotiated": {"lines": []}}},
    ):
        existing = {**record, **change}
        order = outcome_lots.purchase_basis(existing)
        assert not order["allocated"]
        _, flag = outcome_lots.screen((existing, order, parties), [DOCUMENTS["supplier"]], date(2026, 12, 29))
        assert flag["key"] == "source_allocation"
