"""Realistic imports must preserve their units, provenance and uncertainty."""
import io
import json

import pytest
from openpyxl import Workbook

from cepa.intake import (
    parse_bom_csv_or_xlsx,
    parse_uploaded_file,
    parse_messy_text_to_shipment,
)
from cepa.models import BomLine
from cepa.origins import normalize_country


def parse(header, values):
    return parse_bom_csv_or_xlsx(
        (header + "\n" + values + "\n").encode(), "materials.csv"
    )[0]


@pytest.mark.parametrize(
    "header,values",
    [
        ("Item,HS,Origin,Total Cost (QAR)", "Bottle,392330,China,100"),
        ("Item,HS,Origin,Total Cost QAR", "Bottle,392330,China,100"),
        ("Item,HS,Origin,Unit cost", "Bottle,392330,China,10"),
        ("Item,HS,Origin,Cost (USD),Cost (AED)", "Bottle,392330,China,100,10"),
        ("Item,HS,Origin,Total Cost,Currency", "Bottle,392330,China,10,000,USD"),
        (
            "Item,HS,Origin,Total Cost,Unit Price,Currency",
            "Bottle,392330,China,100,EUR 1,USD",
        ),
        ("Item,HS,Origin,Cost,Quantity,Unit Price", "Bottle,392330,China,100,5,19"),
    ],
)
def test_ambiguous_spreadsheet(header, values):
    with pytest.raises(ValueError):
        parse(header, values)


def test_headers_select_manufacturing_location_and_material_identity_only():
    row = parse(
        "Item No,Product name,Country of dispatch,Origin,Origin verified,Supplier ID,Product HS,Total Cost (USD)",
        "2,Red bottle,AE,CN,Yes,SA12,392330,500",
    )
    assert row.line_id == "BOM-02" and row.hs_code == "392330"
    assert row.origin_country == "CN" and row.origin_verified
    assert row.description == "Red bottle"
    assert row.cost_aed == 1836.25 and row.currency == "USD"


def test_origin_evidence_is_separate_from_manufacture():
    row = parse(
        "Part,HS,Origin proof,Country of origin,Cost", "Plastic,392330,Yes,AE,AED 3000"
    )
    assert row.origin_country == "AE" and row.origin_verified
    row = parse(
        "Part,HS,Origin proof,Country of origin,Cost",
        "Plastic,392330,Yes,Dubai,AED 3000",
    )
    assert row.origin_country == "AE" and not row.origin_verified
    row = parse(
        "Part,HS,Origin proof,Supplier country,Cost", "Plastic,392330,Yes,AE,AED 3000"
    )
    assert row.origin_country is None and not row.origin_verified


@pytest.mark.parametrize(
    "name",
    [
        "Not UAE",
        "Made in UAE or India",
        "Dubai",
        "Dubai office, shipped from China",
        "Pending UAE",
        "in Dubai",
        "warehouse France",
        "غير معروف",
        "من دبي",
    ],
)
def test_notes_do_not_establish_manufacture(name):
    assert normalize_country(name, free_text=True) is None


@pytest.mark.parametrize(
    "text",
    [
        "FOB QAR 600,000",
        "FOB 650,000",
        "FOB AED 100-200",
        "FOB AED -3",
        "FOB AED 12,34",
        "FOB USD 600 per piece",
        "FOB AED 1 000",
    ],
)
def test_unusable_export_value_is_not_filled_from_first_number(text):
    with pytest.raises(ValueError):
        parse_messy_text_to_shipment(text + "\nFrance HS 300100 AED 10")


def test_reject_stale_or_unevaluated_formulas():
    workbook = Workbook()
    worksheet = workbook.active
    worksheet.append(["Item", "HS", "Origin", "Total Cost"])
    worksheet.append(["Bottle", "392330", "CN", "=10*50"])
    data = io.BytesIO()
    workbook.save(data)
    with pytest.raises(ValueError):
        parse_bom_csv_or_xlsx(data.getvalue(), "cost.xlsx")


@pytest.mark.parametrize(
    "fields",
    [
        {"cost": False},
        {"cost_aed": True},
        {"cost_aed": -7},
        {"cost": -10},
        {"cost": "USD 12", "currency": "EUR"},
        {"cost": "USD 12", "cost_aed": 12},
        {"cost": 100, "amount": 1000},
        {"cost": 100, "origin_country": "AE", "origin": "CN"},
        {"cost": 200, "swappable": "false"},
        {"cost_foreign": 100},
        {"cost_aed": 100, "currency": "ZZZ"},
    ],
)
def test_component_array_rejects_inconsistent_or_untyped_fields(fields):
    raw = json.dumps([{"description": "Peptide", **fields}]).encode()
    with pytest.raises(ValueError):
        parse_uploaded_file(raw, "parts.json", fob_value_aed=10000)


def test_multiple_material_formats_match_at_the_fils():
    row = parse("Item,HS,Origin,Qty,Unit Price (USD)", "Bottle,392330,CN,100,2.50")
    raw = json.dumps(
        [
            {
                "description": "Bottle",
                "hs_code": "392330",
                "origin": "CN",
                "cost": "USD 250",
            }
        ]
    ).encode()
    ship, _ = parse_uploaded_file(raw, "parts.json", fob_value_aed=5000)
    note, _ = parse_messy_text_to_shipment(
        "Shipment to India FOB AED 5,000\nBottles from China HS 392330 USD 250"
    )
    native = BomLine(
        description="Bottles",
        line_id="B1",
        hs_code="392330",
        origin_country="China",
        currency="USD",
        cost_foreign=250,
    )
    workbook = Workbook()
    workbook.active.append(["Item", "HS", "Origin", "Qty", "Unit Price (USD)"])
    workbook.active.append(["Bottle", "392330", "CN", 100, 2.5])
    stream = io.BytesIO()
    workbook.save(stream)
    (excel,) = parse_bom_csv_or_xlsx(stream.getvalue(), "example.xlsx")
    for item in [row, excel, ship.bom_lines[0], note.bom_lines[0], native]:
        assert (
            item.cost_aed,
            item.cost_foreign,
            item.currency,
            item.origin_country,
        ) == (918.13, 250, "USD", "CN")


def test_original_amount_and_rate_reach_the_desk(client):
    r = client.post(
        "/api/upload-bom",
        files={
            "file": (
                "input.csv",
                b"Item,Origin,Qty,Unit Price (USD)\nBottle,CN,100,2.50\n",
            )
        },
        data={"fob_value_aed": "5000"},
    )
    assert r.status_code == 200
    data = r.json()
    assert data["verdict"]["evidence"]["illustrative_fx_to_aed"] == {"USD": 3.6725}
    assert data["shipment"]["bom_lines"][0]["cost_aed"] == 918.13
