"""Values-only shipment exchange template for the public simulation.

Keep evidence fields independent. A typed amount on the invoice must never
silently follow an edit to the bill or to the shipment price.
"""
from __future__ import annotations

from datetime import timedelta
from decimal import Decimal
from io import BytesIO
import math

from openpyxl import load_workbook

from cepa.models import BomLine, ShipmentInput, SupportingDoc
from cepa.schedules import as_of_today
from cepa.origins import COUNTRY_CODES

TABS = ("Shipment", "Materials", "Documents")
FIELDS = ("Shipment ID", "Exporter", "Manufacturing site", "Destination", "Product", "Product HS code",
          "Manufacturing", "Final production in UAE", "FOB price (AED)", "Ex-works price (AED)",
          "Assumed customs value (AED)", "Surcharge on duty", "Direct labour (AED)", "Direct overhead (AED)",
          "Buyer", "Net weight (kg)", "Incoterm")
ITEM_HEADERS = ("Line ID", "Description", "Input HS", "Cost (AED)", "Country", "Origin proof", "Can switch",
                "Packaging", "Valid days", "Reference")
DOC_HEADERS = ("Document", "Reference", "HS code", "Amount (AED)", "Net weight (kg)", "Incoterm", "Buyer", "Valid days")
DOCUMENTS = {"Commercial invoice": "commercial_invoice", "Packing list": "packing_list",
             "Bill of lading": "bill_of_lading", "Letter of credit": "letter_of_credit"}


def _text(value, location, required=True):
    if value is None or (isinstance(value, str) and not value.strip()):
        if required:
            raise ValueError(f"{location} is required.")
        return ""
    if not isinstance(value, (str, int)) or isinstance(value, bool):
        raise ValueError(f"Use plain text for {location}. Keep HS codes as text.")
    return str(value).strip()


def _number(value, location, *, required=True, digits=2, least=0, greatest=1e13):
    if value is None and not required:
        return None
    if type(value) not in (int, float) or not math.isfinite(value) or not least <= value <= greatest:
        raise ValueError(f"Check {location}. Supply a number between {least} and {greatest:g}.")
    if Decimal(str(value)).normalize().as_tuple().exponent < -digits:
        raise ValueError(f"Use at most {digits} decimals for {location}.")
    return value


def _flag(value, location):
    label = _text(value, location, False).casefold()
    if label not in ("yes", "no", ""):
        raise ValueError(f"Use Yes or No at {location}.")
    return label == "yes"


def _expiry(today, value, location):
    n = _number(value, location, required=False, digits=0, least=-3650, greatest=3650)
    return (today+timedelta(days=int(n))).isoformat() if n is not None else None


def _sheet(sheet, width, maximum):
    # Some publishers omit Excel's optional dimension tag. Read an explicit bounded rectangle.
    if (sheet.max_column or 0) > 120 or (sheet.max_row or 0) > 2000:
        raise ValueError(f"Remove unused rows or columns on {sheet.title}.")
    rows = {}
    for i, row in enumerate(sheet.iter_rows(max_row=2000, max_col=120), 1):
        values = [cell.value for cell in row]
        if not any(v is not None for v in values):
            continue
        if any(c.data_type in {"f", "e"} for c in row):
            raise ValueError(f"Use plain values in {sheet.title} row {i}. Clear formulas and errors.")
        if i > maximum or any(v is not None for v in values[width:]):
            raise ValueError(f"Unexpected content outside the input area of {sheet.title} at row {i}.")
        rows[i] = tuple(values[1:width])
    return rows


def _read(data):
    workbook = load_workbook(BytesIO(data), data_only=False, keep_links=False, read_only=True)
    try:
        if len(workbook.sheetnames) > 20:
            raise ValueError("Use a workbook with at most 20 sheets.")
        # Only the explicit template takes this path. Never identify the data by filename.
        titles = {name: workbook[name]["B2"].value for name in workbook.sheetnames if name in TABS}
        typed = ("OriginBridge shipment input" in titles.values() or "Materials for one shipment" in titles.values()
                 or "Shipment document fields" in titles.values() or set(TABS).issubset(titles))
        if not typed:
            return None
        if set(workbook.sheetnames) not in (set(TABS), {"Shipment", "Materials"}):
            raise ValueError("Use Shipment and Materials, with an optional Documents tab. Remove other sheets.")
        return (_sheet(workbook["Shipment"], 4, 28), _sheet(workbook["Materials"], 11, 260),
                _sheet(workbook["Documents"], 9, 12) if "Documents" in workbook.sheetnames else None)
    finally:
        workbook.close()


def read_template(data, infer_category):
    source = _read(data)
    if source is None:
        return None
    fields, materials, docs = source
    if (materials.get(6) != ITEM_HEADERS or (docs is not None and docs.get(6) != DOC_HEADERS) or
            tuple(fields.get(idx, ("",))[0] for idx in range(7, 24)) != FIELDS):
        raise ValueError("Template header or field names changed. Restore the original labels and column order.")
    read_tabs = list(TABS) if docs is not None else ["Shipment", "Materials"]
    docs = {} if docs is None else docs
    as_of = as_of_today()
    inputs = {i: fields[i][1] for i in range(7, 24)}
    lines = []
    for idx, cells in materials.items():
        if idx < 7:
            continue
        key, description, hs, amount, origin, proof, swap, packing, days, reference = cells
        row = f"Materials row {idx}"
        country = _text(origin, row, False).upper()
        if country and country not in COUNTRY_CODES:
            raise ValueError(f"Use a two-letter country code at Materials F{idx} or leave it blank.")
        hs = _text(hs, row, False)
        description = _text(description, f"Materials C{idx}")
        evidence = _text(reference, f"Materials K{idx}", False)
        verified = _flag(proof, f"Materials G{idx}")
        can_replace = _flag(swap, f"Materials H{idx}")
        role = _text(packing, f"Materials I{idx}").lower()
        if role not in ("retail", "transport", "none"):
            raise ValueError(f"Choose retail, transport or none at Materials I{idx}.")
        lines.append(BomLine(
            line_id=_text(key, f"Materials B{idx}"), description=description,
            category=infer_category(description, hs), hs_code=hs, origin_country=country or None,
            cost_aed=_number(amount, f"Materials E{idx}", least=0.01), packaging_role=role,
            origin_verified=bool(verified and country and evidence), swappable=can_replace,
            declaration_expiry_date=_expiry(as_of, days, f"Materials J{idx}"),
            source_reference=f"{row} · {evidence or 'reference missing'}",
        ))
    if not lines:
        raise ValueError("Enter at least one material.")
    sources = []
    if any(idx > 10 and any(row[1:]) for idx, row in docs.items()):
        raise ValueError("Use the four document rows provided in this template.")
    for idx in range(7, 11):
        row = docs.get(idx)
        if not row:
            continue
        title, ref, hs, price, weight, term, buyer, remaining = row
        if title not in DOCUMENTS:
            raise ValueError(f"Restore the document type at Documents B{idx}.")
        if not any(x is not None for x in row[1:]):
            continue
        sources.append(SupportingDoc(
            doc_id=_text(ref, f"Documents C{idx}"), doc_type=DOCUMENTS[title],
            text=f"{title} · user-entered fields in Documents row {idx}. Issuer not authenticated.",
            doc_hs_code=_text(hs, f"Documents D{idx}", False) or None,
            doc_value_aed=_number(price, f"Documents E{idx}", required=False, least=0.01),
            doc_net_weight_kg=_number(weight, f"Documents F{idx}", required=False, least=0.001, digits=3),
            doc_incoterm=_text(term, f"Documents G{idx}", False) or None,
            doc_consignee=_text(buyer, f"Documents H{idx}", False) or None,
            doc_expiry_date=_expiry(as_of, remaining, f"Documents I{idx}"),
        ))
    shipment = ShipmentInput(
        shipment_id=_text(inputs[7], "Shipment C7"), exporter_name=_text(inputs[8], "Shipment C8"),
        exporter_zone=_text(inputs[9], "Shipment C9"), destination_corridor=_text(inputs[10], "Shipment C10"),
        product_name=_text(inputs[11], "Shipment C11"), product_hs_code=_text(inputs[12], "Shipment C12", False),
        manufacturing_operation=_text(inputs[13], "Shipment C13"),
        confirmed_final_manufacture_uae=_flag(inputs[14], "Shipment C14"),
        fob_value_aed=_number(inputs[15], "Shipment C15", least=0.01),
        ex_works_value_aed=_number(inputs[16], "Shipment C16", required=False, least=0.01),
        customs_value_aed=_number(inputs[17], "Shipment C17", required=False, least=0.01),
        assumed_surcharge_pct=round(100 * _number(inputs[18], "Shipment C18", greatest=1, digits=5), 4),
        direct_labor_aed=_number(inputs[19], "Shipment C19"), direct_overhead_aed=_number(inputs[20], "Shipment C20"),
        consignee_name=_text(inputs[21], "Shipment C21", False),
        declared_net_weight_kg=_number(inputs[22], "Shipment C22", least=0.001, digits=3, required=False),
        incoterm=_text(inputs[23], "Shipment C23"), bom_lines=lines, supporting_docs=sources,
        scenario_kind="submitted",
    )
    return shipment, {"detected_format": "originbridge_workbook", "sheets_read": read_tabs,
                      "validity_from": as_of.isoformat(), "source": "Typed fields. Original documents are not attached.",
                      "rows_read": len(lines), "documents_read": len(sources)}
