"""Exercise the template boundary without relying on how Excel rewrites its styles."""
from datetime import date, datetime
from io import BytesIO
from pathlib import Path
from xml.etree.ElementTree import fromstring
from zipfile import ZipFile

import pytest
from cepa import workbook_input as wb
from cepa.intake import infer_category
from cepa.treaties import SCREENED, SIGNED_PENDING_CEPAS


@pytest.fixture(params=("planning", "shipment"))
def data(request):
    asset = "OriginBridge-" + request.param + ".xlsx"
    return (Path(__file__).parents[1] / "cepa/static" / asset).read_bytes()


def change(rows, n, val, index=1):
    cells = list(rows[n])
    cells[index] = val
    rows[n] = tuple(cells)


def test_destination_choice_reaches_every_route(data):
    with ZipFile(BytesIO(data)) as z:
        root = fromstring(z.read("xl/worksheets/sheet1.xml"))
        validations = {n.get("sqref"): n.findtext("{*}formula1") for n in root.findall(".//{*}dataValidation")}
    countries = validations["C10"].strip('"').split(",")
    assert len(countries) == len(set(countries)) == 26
    assert set(countries) == set(SCREENED) | set(SIGNED_PENDING_CEPAS)
    assert validations["C33"].strip('"').split(",") == ["same_heading", "otherwise"]
    fields, materials, _ = wb._read(data)
    assert "eight-digit" not in fields[12][-1] and "leading zeros" in fields[12][-1]
    assert materials[6][-1] == "Weight (kg)"


def test_date_and_weight_and_optional_valuation(data, monkeypatch):
    rows = wb._read(data)
    monkeypatch.setattr(wb, "_read", lambda _: rows)
    for i, v in enumerate([datetime(2027, 1, 8), "2027-01-11", "kz", "otherwise", 1155.1, 110, 200], 30):
        change(rows[0], i, v)
    change(rows[0], 10, "UAE-EAEU")
    change(rows[0], 12, "0101210000")
    change(rows[1], 7, 123.789, -1)
    s, _ = wb.read_template(data, infer_category)
    assert (s.expected_shipment_date, s.import_day()) == ("2027-01-08", date(2027, 1, 11))
    assert (s.import_country, s.product_hs_code, s.parts_heading) == ("KZ", "0101210000", "otherwise")
    assert s.material_weight_kg == 1155.1 and s.bom_lines[0].weight_kg == 123.789
    assert (s.au_profit_aed, s.au_other_export_costs_aed) == (110, 200)


def test_previous_template_finishes_without_optional_rows(data, monkeypatch):
    original = wb.read_template(data, infer_category)
    fields, materials, docs = wb._read(data)
    change(materials, 6, None, -1)
    monkeypatch.setattr(wb, "_read", lambda _: ({n: v for n, v in fields.items() if n <= 28}, materials, docs))
    assert wb.read_template(data, infer_category) == original
    change(materials, 7, 5, -1)
    with pytest.raises(ValueError, match="L6"):
        wb.read_template(data, infer_category)


@pytest.mark.parametrize("n,value", [(30, 20300111), (31, "31/12/2026"), (31, "2027-02-29"),
                                    (30, datetime(2026, 12, 30, 18)), (32, "UAE"), (33, "maybe"),
                                    (34, 0), (35, -1), (36, 5.555)])
def test_reject_ambiguous_optional_fields(data, n, value, monkeypatch):
    rows = wb._read(data)
    change(rows[0], n, value)
    monkeypatch.setattr(wb, "_read", lambda _: rows)
    with pytest.raises(ValueError, match="Shipment C" + str(n)):
        wb.read_template(data, infer_category)
