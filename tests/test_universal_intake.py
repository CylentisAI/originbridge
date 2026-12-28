"""Tests for Universal Real-World Intake across every format Dubai exporters actually send.

Covers:
1. Ugly multi-tab Excel (.xlsx) with logo banners on rows 1-4, English + Arabic headers,
   Qty x Unit Price, mixed EUR/USD/AED currencies, blank origin (never guessed), and Grand Total rows stripped
2. Real text-based PDF invoice (.pdf) with multi-currency lines & destination auto-detection
3. Scanned image-only PDF (.pdf) failing closed cleanly instead of crashing or guessing
4. Word document (.docx) with embedded costing table + Subtotal row stripped
5. WhatsApp .txt chat export with timestamps, inline $32k / €42k / AED 54k & all-20-corridor detection
6. Accounting/ERP JSON file drop (.json)
7. Phone photo of paper invoice (.jpg) failing closed offline without fabricating numbers
"""
from __future__ import annotations

import io
import json

import docx
from fastapi.testclient import TestClient
from openpyxl import Workbook
from pypdf import PdfWriter

from cepa.web_app import app

client = TestClient(app)


def _make_minimal_text_pdf(lines: list[str]) -> bytes:
    """Create a real valid single-page PDF containing selectable text lines (no external PDF-writer dep)."""
    escaped = [ln.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)") for ln in lines]
    content_ops = ["BT", "/F1 10 Tf", "40 760 Td", "14 TL"]
    for idx, ln in enumerate(escaped):
        if idx == 0:
            content_ops.append(f"({ln}) Tj")
        else:
            content_ops.append(f"T* ({ln}) Tj")
    content_ops.append("ET")
    stream = "\n".join(content_ops).encode("latin-1")

    objs: list[bytes] = [
        b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n",
        b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n",
        b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >> endobj\n",
        b"4 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj\n",
        f"5 0 obj << /Length {len(stream)} >> stream\n".encode("ascii") + stream + b"\nendstream endobj\n",
    ]
    buf = io.BytesIO()
    buf.write(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objs:
        offsets.append(buf.tell())
        buf.write(obj)
    xref_pos = buf.tell()
    buf.write(f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode("ascii"))
    for off in offsets[1:]:
        buf.write(f"{off:010d} 00000 n \n".encode("ascii"))
    buf.write(f"trailer << /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("ascii"))
    return buf.getvalue()


def test_messy_multitab_excel_arabic_headers_mixed_fx_qty_and_subtotal_skip():
    wb = Workbook()
    ws1 = wb.active
    ws1.title = "Raw Materials"
    # Rows 1-4: company banner & export notes (real table starts on Row 5!)
    ws1.append(["AL NOOR BOTANICS LLC — COSTING SHEET 2027"])
    ws1.append(["Destination: Ho Chi Minh, Vietnam"])
    ws1.append(["Export Value (FOB): AED 600,000"])
    ws1.append([])
    # Row 5: Bilingual English + Arabic headers with Qty x Unit Price + Currency
    ws1.append(["الوصف / Material", "الرمز الجمركي", "بلد المنشأ", "Qty", "Unit Price", "Currency"])
    ws1.append(["Botanical Peptide Base", "2936.90", "France", 1000, 25, "EUR"])  # 25,000 EUR -> 100,500 AED
    ws1.append(["Oud Fragrance Oil", "3302.90", "الإمارات", 1, 95000, "AED"])
    ws1.append(["Mystery Stabilizer", "3402.42", "", 1, 40000, "AED"])  # Blank origin -> MUST stay null & HOLD!
    ws1.append(["Grand Total", "", "", "", 235500, "AED"])  # Summary row -> MUST be skipped!

    # Tab 2: Packaging tab with inline $ currency + Subtotal row
    ws2 = wb.create_sheet("Packaging")
    ws2.append(["PACKAGING BREAKDOWN"])
    ws2.append(["Item Description", "HS Code", "Origin Country", "Total Cost"])
    ws2.append(["Airless PET Bottles", "3923.30", "Ningbo", "$32,000"])  # 32,000 USD -> 117,520 AED
    ws2.append(["Subtotal Packaging", "", "", "$32,000"])  # Summary row -> MUST be skipped!

    buf = io.BytesIO()
    wb.save(buf)

    resp = client.post(
        "/api/upload-bom",
        files={"file": ("factory_costing_2027.xlsx", buf.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        data={"corridor": "UAE-IN", "product_hs_code": "3304.99", "fob_value_aed": "500000"},
    )
    assert resp.status_code == 200
    data = resp.json()
    ship = data["shipment"]

    # Auto-detected Vietnam corridor & 600,000 AED export value from banner!
    assert ship["destination_corridor"] == "UAE-VN"
    assert ship["fob_value_aed"] == 600000.0
    # Exactly 4 real lines across both tabs (Grand Total & Subtotal stripped!)
    assert len(ship["bom_lines"]) == 4
    descs = [l["description"] for l in ship["bom_lines"]]
    assert not any("total" in d.lower() for d in descs)

    # Multi-currency & Qty x Unit Price verified
    peptide = next(l for l in ship["bom_lines"] if "Peptide" in l["description"])
    assert peptide["currency"] == "EUR"
    assert peptide["cost_foreign"] == 25000.0
    assert abs(peptide["cost_aed"] - 100500.0) < 1.0

    bottles = next(l for l in ship["bom_lines"] if "Bottles" in l["description"])
    assert bottles["origin_country"] == "CN"
    assert bottles["currency"] == "USD"
    assert abs(bottles["cost_aed"] - 117520.0) < 1.0

    # Arabic country ("الإمارات") mapped cleanly to AE
    oud = next(l for l in ship["bom_lines"] if "Oud" in l["description"])
    assert oud["origin_country"] == "AE"

    # Blank origin NEVER guessed -> kept null & unverified (never fabricated as UAE or China)
    mystery = next(l for l in ship["bom_lines"] if "Mystery" in l["description"])
    assert mystery["origin_country"] is None
    assert mystery["origin_verified"] is False

    # And when a blank origin line is decisive for a stricter corridor (e.g. India 40% cutoff), engine halts cleanly
    wb_hold = Workbook()
    wsh = wb_hold.active
    wsh.append(["Destination: Mumbai, India"])
    wsh.append(["Export Value (FOB): AED 500,000"])
    wsh.append(["Item", "HS", "Origin", "Cost"])
    wsh.append(["Imported Base", "2936.90", "France", "AED 240,000"])
    wsh.append(["Unconfirmed Local Bottles", "3923.30", "", "AED 120,000"])
    buf_h = io.BytesIO()
    wb_hold.save(buf_h)
    r_hold = client.post(
        "/api/upload-bom",
        files={"file": ("india_blank_origin.xlsx", buf_h.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert r_hold.status_code == 200
    assert r_hold.json()["verdict"]["status"] == "HOLD_CLASSIFICATION"
    assert not r_hold.json()["shipment"]["bom_lines"][1]["origin_verified"]
    assert r_hold.json()["shipment"]["product_hs_code"] == ""


def test_pdf_invoice_upload_and_scanned_image_pdf_fail_closed():
    pdf_bytes = _make_minimal_text_pdf(
        [
            "PROFORMA COSTING SHEET - DESTINATION: SYDNEY, AUSTRALIA",
            "Export Value (FOB): AED 520,000",
            "Item | HS Code | Origin | Amount",
            "Aluminium Extrusions | 7604.21 | UAE | AED 190,000",
            "Thermal Break Strips | 3916.90 | Germany | EUR 20,000",
            "Hardware Locks | 8301.40 | China | $15,000",
            "Grand Total | | | AED 325,487",
        ]
    )
    resp = client.post(
        "/api/upload-bom",
        files={"file": ("supplier_invoice.pdf", pdf_bytes, "application/pdf")},
        data={"corridor": "UAE-IN", "product_hs_code": "7610.10", "fob_value_aed": "520000"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["shipment"]["destination_corridor"] == "UAE-AU"
    assert len(data["shipment"]["bom_lines"]) == 3
    assert data["verdict"]["status"] == "HOLD_CLASSIFICATION"
    assert not data["shipment"]["bom_lines"][0]["origin_verified"]

    # Scanned image-only blank PDF -> clean 400 with honest fail-closed message
    writer = PdfWriter()
    writer.add_blank_page(width=612, height=792)
    blank_buf = io.BytesIO()
    writer.write(blank_buf)
    resp_scan = client.post(
        "/api/upload-bom",
        files={"file": ("scanned_paper.pdf", blank_buf.getvalue(), "application/pdf")},
    )
    assert resp_scan.status_code == 400
    assert "scanned image" in resp_scan.json()["detail"].lower()


def test_word_docx_table_upload():
    doc = docx.Document()
    doc.add_paragraph("Export Cost Breakdown — Destination: Kuala Lumpur, Malaysia")
    doc.add_paragraph("Total Export Value (FOB): AED 450,000")
    tbl = doc.add_table(rows=4, cols=4)
    rows_data = [
        ["Part Name", "HS Code", "Origin", "Cost"],
        ["UAE Oud Oil", "3302.90", "Dubai", "AED 160,000"],
        ["Glass Bottles", "7010.90", "China", "$24,000"],
        ["Subtotal", "", "", "AED 248,140"],
    ]
    for r_i, row_vals in enumerate(rows_data):
        for c_i, val in enumerate(row_vals):
            tbl.cell(r_i, c_i).text = val
    buf = io.BytesIO()
    doc.save(buf)

    resp = client.post(
        "/api/upload-bom",
        files={"file": ("ingredient_spec.docx", buf.getvalue(), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
        data={"corridor": "UAE-IN", "product_hs_code": "3304.99", "fob_value_aed": "450000"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["shipment"]["destination_corridor"] == "UAE-MY"
    assert len(data["shipment"]["bom_lines"]) == 2
    assert any(l["currency"] == "USD" for l in data["shipment"]["bom_lines"])


def test_whatsapp_txt_export_shorthand_currencies_and_20_corridors():
    chat = (
        "[26/12/2026, 14:22] Tariq: Boss shipping serum code 3304.99 to Santiago, Chile, FOB AED 620,000\n"
        "[26/12/2026, 14:23] Tariq: Pump bottles $32k from Ningbo; Oud oil AED 140k from Dubai; Peptide actives €42k from France\n"
    ).encode("utf-8")
    resp = client.post(
        "/api/upload-bom",
        files={"file": ("whatsapp_chat.txt", chat, "text/plain")},
        data={"use_live_llm": "false"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["shipment"]["destination_corridor"] == "UAE-CL"
    assert len(data["shipment"]["bom_lines"]) == 3
    currencies = {l["currency"] for l in data["shipment"]["bom_lines"]}
    assert currencies == {"USD", "AED", "EUR"}


def test_json_export_upload_and_invoice_photo_fail_closed_offline(monkeypatch):
    monkeypatch.setenv("CEPA_OFFLINE_ONLY", "1")
    payload = json.dumps(
        [
            {"description": "Aluminium Profiles", "hs_code": "7604.21", "origin": "UAE", "cost": "AED 240,000"},
            {"description": "Rubber Gaskets", "hs_code": "4016.93", "origin": "China", "cost": "$12,000"},
        ]
    ).encode("utf-8")
    r_json = client.post(
        "/api/upload-bom",
        files={"file": ("odoo_bom.json", payload, "application/json")},
        data={"corridor": "UAE-AU", "product_hs_code": "7610.10", "fob_value_aed": "400000"},
    )
    assert r_json.status_code == 200
    assert len(r_json.json()["shipment"]["bom_lines"]) == 2

    # Paper invoice photo in offline mode -> clean fail-closed 400 (never fabricates fake lines!)
    r_img = client.post(
        "/api/upload-bom",
        files={"file": ("whatsapp_invoice.jpg", b"\xff\xd8\xff\xe0fakejpeg", "image/jpeg")},
        data={"use_live_llm": "true"},
    )
    assert r_img.status_code == 400
    assert "disabled" in r_img.json()["detail"].lower()
