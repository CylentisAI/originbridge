"""One split order, from two supplier handsets to portfolio risk and payment evidence."""
from copy import deepcopy
from datetime import date
from decimal import Decimal

import pytest

from cepa import outcome_lab, outcomes, outcome_lots, supply_lots
from cepa.case_store import transaction
from cepa.models import ShipmentInput
from test_negotiation import A, B, ready as _ready
from test_actuals import upload, receipt, confirm, result
from test_product_operations import state, act

ready = _ready
PRODUCT = {
    "sku": "C50",
    "monitor": True,
    "confirmed": True,
    "components": {
        "BOM-04": {"key": "PET-50ML", "label": "50ml PET pump assembly", "quantity": 1000, "unit": "each"}
    },
}


@pytest.fixture
def order(ready):
    owner = ready
    key = owner.key
    act(owner.web, "products", "create", PRODUCT, key=key)
    owner.start(quantity=1000, unit="units", max_moq=1000, allow_split=True, allow_partial=True)
    owner.handset(A).offer(73000, 4, quantity=600)
    owner.handset(B).offer(49000, 4, quantity=400)
    owner.choose()
    assert owner.execute(owner.inspection()).is_success
    owner.chat(approve=True)
    owner.assert_verified()
    return owner


def preview(owner, cap=None):
    v = state(owner.web, "invest", owner.key)["data"]
    plan = v["plan"]
    plan["controls"].update(
        budget_aed=650000,
        horizon_years=4,
        rate_pct=11,
        max_risk=3,
        renewals=True,
        permit_new_terms=True,
        max_supplier_pct=cap,
    )
    own_cartons = cap is not None
    plan["projects"] = [
        dict(
            id="cell",
            enabled=True,
            name="Hypothetical local line",
            route="in_house",
            key="CARTON-50ML" if own_cartons else "PET-50ML",
            country="AE",
            origin="assumption",
            reference="Exercise facility",
            supplier="",
            capex_aed=2500 if own_cartons else 280000,
            fixed_aed=12000 if own_cartons else 80000,
            unit_cost_aed=1.2 if own_cartons else 85,
            capacity=240000 if own_cartons else 24000,
            hours_per_unit=0.007,
            lead_months=4,
            risk=2,
            material_hs="",
            operation=None,
        )
    ]
    return act(owner.web, "invest", "preview", dict(token=v["token"], plan=plan), key=owner.key)


def test_approved_lots_flow_to_passport_forecast_and_each_portfolio_limit(order):
    p = next(p for p in state(order.web, "products", order.key)["passports"] if p["sku"] == "C50")
    forecast = result(order.web, order.key)["forecast"]
    assert not forecast.get("selection") and forecast["supply"] == p["supply"]
    assert set(p["suppliers"]) == {A, B} and not p.get("supplier_id")
    assert set(p["cases"][0]["supplier_ids"]) == {A, B}
    assert {(r["supplier_id"], r["quantity"], r["amount_aed"]) for r in p["supply"]["lots"]} == {
        (A, 600, 73000),
        (B, 400, 49000),
    }
    assert all(r["declaration_ref"] and r["declaration_hash"] for r in p["supply"]["lots"])
    view = preview(order)
    base = view["result"]["concentration_before"]
    assert base["hhi"] == 2295.38 and base["supplier_count"] == 6 and base["total_aed"] == 6144000
    after = view["result"]["recommended"]["concentration"]
    assert after["hhi"] == 3447.86 and after["supplier_count"] == 4 and after["total_aed"] == 4680000
    act(order.web, "studio", "renewal", key=order.key)
    # 73k in the shared order + 124k in a different product, times 12 shipments.
    for cap in (18, 20):
        combined = preview(order, cap)
        assert "supplier a" in str(combined["inventory"]["common_suppliers"]).lower()
        best = combined["result"]["recommended"]
        assert bool(best) == (cap == 20)
        if best:
            assert best["concentration"]["largest_pct"] == 19.7
            assert best["concentration"]["total_aed"] == 12_000_000
    updated = deepcopy(p)
    b = next(row for row in updated["shipment"]["bom_lines"] if row["line_id"] == "BOM-04")
    b["cost_aed"] += 7000
    updated["supply"] = supply_lots.carried(p, updated)
    assert not updated["supply"]["allocated"]
    changed = next(
        row for row in ShipmentInput.model_validate(updated["shipment"]).bom_lines if row.line_id == "BOM-04"
    )
    assert supply_lots.costs(updated, changed) == [("", 129000)]
    assert supply_lots.carried(p, p) == p["supply"]


def check_claim(x, label, qualifier, amount, local, lead):
    raw = f"""Reference: {label}
Shipment: {x.read()['shipment']['shipment_id']}
{qualifier}
Material ID: BOM-04.
Final line cost: AED {amount}
UAE purchases for this line: AED {local}
Delivery lead days: {lead} days
Supplier documents complete: Yes"""
    doc = upload(x.web, "supplier", raw.encode(), key=x.key)["id"]
    info = receipt(x.web, x.key, doc)
    assert "source_conflict" not in info, info.get("source_conflict")
    confirm(x.web, x.key, doc, label)
    return doc


def test_separate_bills_control_metrics_learning_and_dispute(order):
    x = order
    case = x.read()
    day = date.fromisoformat(state(x.web)["day"])
    with transaction(write=True) as db:
        for k, values in outcome_lab.entries(case).items():
            if k != "supplier":
                outcome_lab.issue(db, x.owner, case, k, values, day)
        outcomes.reconcile(db, x.owner, case, day)
    first = check_claim(x, "AC-301", "Supplier: Supplier A. Quantity: 600 units.", 73000.20, 71000, 3)
    partial = result(x.web, x.key)["book"]
    assert not partial["closed"] and not partial["purchase_supported"]
    assert partial["supplier_scope"]["missing"] == [B]
    assert partial["metrics"]["supplier_aed"] is None and not outcomes.supplier_record(x.owner, A)
    second = check_claim(x, "BC-158", "المورّد: المورّد ب. الكمية: ٤٠٠ وحدة.", 49499.80, 49499.80, 8)
    done = result(x.web, x.key)["book"]
    assert done["closed"] and done["purchase_supported"]
    assert done["supplier"] is None and len(done["supplier_records"]) == 2
    assert done["metrics"]["supplier_aed"] == 122500
    assert done["metrics"]["uae_spend_aed"] == 120499.80
    assert done["metrics"]["lead_days"] == 8
    assert set(r["id"] for r in done["links"]["supplier_aed"]) == {first, second}
    for sid, delay, paid, bid, proof in [
        (A, False, "73000.20", 73000, first),
        (B, True, "49499.80", 49000, second),
    ]:
        (item,) = outcomes.supplier_record(x.owner, sid)
        assert (
            item["late"] == delay
            and item["quoted_aed"] == bid
            and Decimal(str(item["invoiced_aed"])) == Decimal(paid)
        )
        assert item["evidence"][0]["id"] == proof
    act(
        x.web,
        "outcomes",
        "dispute",
        {"id": second, "note": "The supplier disputed this invoice.", "confirm": True},
        key=x.key,
    )
    after = result(x.web, x.key)["book"]
    assert not after["closed"] and not after["supplier_records"]
    assert not any(outcomes.supplier_record(x.owner, sid) for sid in (A, B))


def test_only_a_complete_consolidated_receipt_can_cover_both(order):
    with transaction() as db:
        ctx = outcome_lots.context(db, order.owner, order.key)

    def matches(text):
        return outcome_lots.screen(ctx, [text], date(2026, 12, 31))

    complete = "Supplier A 600 units + Supplier B 400 units. Consolidated statement. Material ID: BOM-04."
    a, problem = matches(complete)
    assert problem is None and a["mode"] == "combined"
    assert matches("Consolidated statement. Supplier A and Supplier B. Total 1000 units.")[1] is None
    assert matches(complete+" Total quantity: 1,000 units.")[1] is None
    for flaw in (
        "Consolidated statement. Supplier A 1000 units and Supplier B.",
        "Consolidated statement. Supplier A and Supplier B.",
        "Consolidated statement. Supplier A and Supplier B. Total quantity: 1000.",
        "Supplier A. Full quantity.",
        "Supplier B. Quantity: 400.",
        complete + " Supplier A 1,000 units.",
        complete.replace("400", "450"),
        complete.replace("400 units", "400 kg"),
        complete.replace("BOM-04", "BOM-02"),
        complete.replace("600", "400").replace("B 400", "B 600"),
        complete + " Excludes Supplier B.",
        complete + " Supplier: Supplier C.",
        "Consolidated statement. Supplier B 400 units.",
        "Supplier A 600 units plus Supplier B 400 units.",
        "Supplier B. Quantity 500 units.",
        "Supplier A and Supplier B. Consolidated statement 400 units only.",
        "المورد ب. كشف مجمع. لا يشمل المورد أ.",
    ):
        assert matches(flaw)[1], flaw
    check_claim(order, "FULL-01", complete, 122500, 122000, 9)
    combined = result(order.web, order.key)["book"]
    assert combined["metrics"]["supplier_aed"] == 122500 and not combined["supplier_records"]
    assert combined["supplier_scope"]["mode"] == "combined"
    check_claim(order, "A-ONLY", "Supplier A 600 units.", 74000, 73000, 8)
    issue = result(order.web, order.key)["book"]
    assert any(item["key"] == "supplier_overlap" for item in issue["issues"])
    assert not issue["purchase_supported"] and issue["metrics"]["supplier_aed"] is None
