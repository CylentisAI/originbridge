"""Preserve the meaning of material inputs across typed, tabular and free text sources."""
from copy import deepcopy
import json

import pytest

from cepa.agent import resolve_missing_origin
from cepa.examples import DEMO_SCENARIOS
from cepa.intake import parse_bom_csv_or_xlsx, _extract_inline_money
from cepa.models import ShipmentInput


def sheet(fields, values):
    csv = "Item,HS Code,Origin," + fields + "\nBottle,392330,China," + values + "\n"
    return parse_bom_csv_or_xlsx(csv.encode("utf8"), "sample.csv")[0]


@pytest.mark.parametrize(
    "quantity,unit,currency,local,converted",
    [
        ("100000", "0.01", "USD", 1000, 3672.50),
        ("25000", "0.0012", "EUR", 30, 120.60),
        ("25000", "0.0006", "AED", None, 15),
        ("80000", "3", "JPY", 240000, 5880),
        ("100000", "10", "VND", 1000000, 145),
        ("١٠٠", "٢٫٥٠", "USD", 250, 918.13),
    ],
)
def test_extend_before_rounding(quantity, unit, currency, local, converted):
    line = sheet("Qty,Unit Price,Currency", f"{quantity},{unit},{currency}")
    assert (line.cost_aed, line.currency, line.cost_foreign) == (
        converted,
        currency,
        local,
    )


@pytest.mark.parametrize(
    "fields,values",
    [
        ("Qty,Unit Price,Currency", "-3,100,USD"),
        ("Qty,Unit Price,Currency", "2 to 5,100,USD"),
        ("Qty,Unit Price,Currency", "2x5,100,USD"),
        ("Qty,Unit Price,Currency", "5,EUR 12,USD"),
        ("Total Cost,Currency", "USD 11,AED"),
        ("Total Cost (EUR),Currency", "12,USD"),
        ("Total Cost", "GBP 32 or AED 130"),
        ("Total Cost", "AUD 32 / pack"),
        ("Total Cost", "QAR 200"),
        ("Total Cost", "10-15"),
        ("Total Cost", "approx 10"),
        ("Total Cost", '"12,34"'),
        ("Qty,Unit Price,Total Cost,Currency", "100,5,400,USD"),
    ],
)
def test_conflicting_or_incomplete_table_values(fields, values):
    with pytest.raises(ValueError):
        sheet(fields, values)


def test_unit_total_can_be_reconciled():
    line = sheet("Qty,Unit Price,Total Cost,Currency", "100,5,500,USD")
    assert line.cost_aed == 1836.25 and line.cost_foreign == 500


def test_currency_symbol_and_ambiguous_price():
    assert sheet("Total Cost", "A$100").currency == "AUD"
    assert _extract_inline_money("Bottles HS 392330 from China USD 32k") == (
        117520,
        "USD",
        32000,
    )
    for sample in ["Bottle USD 2 or AED 9", "Bottle AED 10-15", "Bottles USD 7 each"]:
        with pytest.raises(ValueError):
            _extract_inline_money(sample)


@pytest.mark.parametrize(
    "name,expected",
    [
        ("United Arab Emirates", "AE"),
        ("UAE", "AE"),
        (" ae ", "AE"),
        ("India", "IN"),
        ("NA", "NA"),
        ("Unknown", None),
        ("N/A", None),
        ("ZZ", None),
        ("TBD", None),
        ("AE or IN", None),
        ("Not UAE", None),
        ("Dubai office. Factory in China", None),
    ],
)
def test_unknown_origin_never_becomes_foreign_by_default(client, name, expected):
    s = deepcopy(DEMO_SCENARIOS["skincare_india"]["shipment"])
    s["bom_lines"][3].update(origin_country=name, origin_verified=True)
    response = client.post("/api/run", json={"shipment": s})
    assert response.status_code == 200
    data = response.json()
    row = data["shipment"]["bom_lines"][3]
    assert row["origin_country"] == expected
    if expected is None:
        assert row["origin_verified"] is False
        assert data["verdict"]["status"] == "HOLD_MISSING_ORIGIN_FACTS"
        assert not data["verdict"]["swap_plans"]


def test_cannot_confirm_unassigned_code():
    s = deepcopy(DEMO_SCENARIOS["skincare_india"]["shipment"])
    s["bom_lines"][3].update(origin_country=None, origin_verified=False)
    with pytest.raises(ValueError):
        resolve_missing_origin(
            ShipmentInput(**s),
            line_id="BOM-04",
            origin_country="ZZ",
            origin_verified=True,
        )


@pytest.mark.parametrize(
    "edits",
    [
        dict(currency="EUR", cost_foreign=1.00),
        dict(currency="QQQ", cost_foreign=1.00),
        dict(currency="USD", cost_foreign=0.0),
        dict(cost_foreign=118001, currency="AED"),
    ],
)
def test_dual_currency_disagreements_are_not_silently_overridden(client, edits):
    s = deepcopy(DEMO_SCENARIOS["skincare_india"]["shipment"])
    s["bom_lines"][3].update(edits)
    with pytest.raises(ValueError):
        ShipmentInput(**s)
    assert client.post("/api/run", json={"shipment": s}).status_code == 422
    uploaded = client.post(
        "/api/upload-bom",
        files={"file": ("x.json", json.dumps(s).encode(), "application/json")},
    )
    assert uploaded.status_code == 400
