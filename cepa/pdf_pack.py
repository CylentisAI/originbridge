"""Bilingual English/Arabic Pre-Filing Evidence Pack PDF Generator with Scannable QR Integrity Seal.

Explicitly stamped: "CERTIFICATE OF ORIGIN PRE-FILING PACK — NOT AN OFFICIAL CERTIFICATE".
The QR code links to the privacy-safe public seal verification page (/verify/{case_id}?seal={prefix})
that proves cryptographic integrity WITHOUT exposing supplier names, unit prices, or margins.
"""
from __future__ import annotations

import io
from pathlib import Path
from typing import Any

import arabic_reshaper
import qrcode
from bidi.algorithm import get_display
from fpdf import FPDF

from cepa.engine import evaluate_shipment
from cepa.models import ShipmentInput

FONT_CANDIDATES: tuple[tuple[str, str], ...] = (
    # Linux (Railway Docker with fonts-dejavu-core)
    ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
    # Windows local dev (Arial supports full Arabic + Latin glyphs cleanly)
    (r"C:\Windows\Fonts\arial.ttf", r"C:\Windows\Fonts\arialbd.ttf"),
    (r"C:\Windows\Fonts\tahoma.ttf", r"C:\Windows\Fonts\tahomabd.ttf"),
    # macOS fallback
    ("/Library/Fonts/Arial Unicode.ttf", "/Library/Fonts/Arial Unicode.ttf"),
)


def _find_unicode_fonts() -> tuple[str | None, str | None]:
    for reg, bold in FONT_CANDIDATES:
        if Path(reg).exists():
            return reg, (bold if Path(bold).exists() else reg)
    return None, None


def _shape_ar(text: str) -> str:
    """Reshape and reorder Arabic text for crisp RTL rendering in fpdf2."""
    reshaped = arabic_reshaper.reshape(text)
    return get_display(reshaped)


def _make_qr_png_bytes(url: str) -> bytes:
    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=8,
        border=2,
    )
    qr.add_data(url)
    qr.make(fit=True)
    img = qr.make_image(fill_color="#080b0f", back_color="#ffffff")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def render_prefiling_pdf(case_pack: dict[str, Any], *, public_base_url: str = "https://originbridge-web-production.up.railway.app") -> bytes:
    """Generate a crisp executive-grade Bilingual English/Arabic Pre-Filing Evidence Pack PDF with QR Seal."""
    case_id = case_pack["case_id"]
    seal_hash = str(case_pack.get("seal_hash") or "")
    verify_url = f"{public_base_url.rstrip('/')}/verify/{case_id}?seal={seal_hash[:16]}"
    qr_png = _make_qr_png_bytes(verify_url)

    orig_ship = ShipmentInput(**case_pack["original_shipment"])
    final_ship = ShipmentInput(**case_pack["shipment"])
    orig_v = evaluate_shipment(orig_ship)
    final_v = evaluate_shipment(final_ship)
    latest_quote = case_pack.get("latest_quote") or {}
    events = case_pack.get("events") or []

    pdf = FPDF(orientation="P", unit="mm", format="A4")
    pdf.set_auto_page_break(auto=True, margin=14)
    pdf.add_page()

    reg_font, bold_font = _find_unicode_fonts()
    if reg_font:
        pdf.add_font("Uni", "", reg_font)
        pdf.add_font("Uni", "B", bold_font or reg_font)
        F = "Uni"
        has_arabic = True
    else:
        F = "Helvetica"
        has_arabic = False

    def safe(s: str) -> str:
        if has_arabic:
            return s
        return s.encode("latin-1", errors="replace").decode("latin-1")

    # === TOP BANNER (Obsidian Header + Official Notice + Live QR Code) ===
    pdf.set_fill_color(12, 17, 23)
    pdf.rect(0, 0, 210, 44, style="F")

    # Emerald accent bar
    pdf.set_fill_color(16, 185, 129)
    pdf.rect(0, 44, 210, 1.5, style="F")

    pdf.set_xy(14, 9)
    pdf.set_text_color(52, 211, 153)
    pdf.set_font(F, "B", 8.5)
    pdf.cell(140, 5, safe(f"ORIGINBRIDGE  |  CASE {case_id}  |  PRE-FILING EVIDENCE PACK"))

    pdf.set_xy(14, 15)
    pdf.set_text_color(255, 255, 255)
    pdf.set_font(F, "B", 15.5)
    pdf.cell(142, 7.5, safe("Certificate of Origin Pre-Filing Pack"))

    if has_arabic:
        pdf.set_xy(14, 23.5)
        pdf.set_text_color(212, 224, 235)
        pdf.set_font(F, "", 10.5)
        pdf.cell(142, 6, _shape_ar("ملف أدلة ما قبل التقديم لشهادة المنشأ التفضيلية — ليس شهادة رسمية"))

    pdf.set_xy(14, 32)
    pdf.set_text_color(250, 204, 21)
    pdf.set_font(F, "B", 7.3)
    pdf.cell(146, 5, safe("NOT AN OFFICIAL CERTIFICATE — Lodge final CoO via UAE MoE / Dubai Chamber"))

    # Scannable QR Seal box on right side of header
    pdf.set_fill_color(255, 255, 255)
    pdf.rect(166, 6, 32, 32, style="F")
    pdf.image(io.BytesIO(qr_png), x=167.5, y=7.5, w=29, h=29)
    pdf.set_xy(162, 38.5)
    pdf.set_text_color(203, 213, 225)
    pdf.set_font(F, "", 6.2)
    pdf.cell(40, 4, safe("Scan QR to Verify Seal"), align="C")

    # === SECTION 1: SHIPMENT & BEFORE/AFTER RESCUE SUMMARY ===
    pdf.set_xy(14, 51)
    pdf.set_text_color(17, 20, 24)
    pdf.set_font(F, "B", 11)
    pdf.cell(182, 6, safe("1. Before-and-After Trade Rescue Summary"))
    pdf.ln(7)

    # Exporter & Corridor metadata box
    pdf.set_fill_color(248, 246, 242)
    pdf.set_draw_color(220, 216, 208)
    pdf.rect(14, pdf.get_y(), 182, 24, style="DF")
    y0 = pdf.get_y() + 3
    pdf.set_font(F, "B", 8.5)
    pdf.set_text_color(100, 110, 120)
    pdf.set_xy(18, y0)
    pdf.cell(90, 4.5, safe("EXPORTER"))
    pdf.set_xy(112, y0)
    pdf.cell(80, 4.5, safe("TRADE CORRIDOR & PRODUCT"))

    pdf.set_font(F, "B", 9.5)
    pdf.set_text_color(17, 20, 24)
    pdf.set_xy(18, y0 + 5)
    pdf.cell(90, 5, safe(final_ship.exporter_name[:46]))
    pdf.set_xy(112, y0 + 5)
    pdf.cell(80, 5, safe(f"{final_ship.destination_corridor}  |  HS {final_ship.product_hs_code}"))

    pdf.set_font(F, "", 8.5)
    pdf.set_text_color(70, 80, 90)
    pdf.set_xy(18, y0 + 10.5)
    pdf.cell(90, 4.5, safe(final_ship.exporter_zone[:48]))
    pdf.set_xy(112, y0 + 10.5)
    pdf.cell(80, 4.5, safe(f"{final_ship.product_name[:28]} (AED {final_ship.fob_value_aed:,.0f})"))

    pdf.set_xy(18, y0 + 15.5)
    pdf.set_text_color(4, 120, 87)
    pdf.set_font(F, "B", 8.5)
    pdf.cell(174, 4.5, safe(f"Bank LC Deadline: {case_pack.get('bank_lc_max_lead_days', 12)} days  |  Confirmed Delivery: {latest_quote.get('lead_time_days', 'N/A')} days  |  Verdict: {final_v.status}"))

    pdf.set_y(y0 + 25)

    # Before vs After KPI Cards (3 columns)
    orig_line = next((l for l in orig_ship.bom_lines if l.line_id == case_pack.get("target_line_id")), None)
    final_line = next((l for l in final_ship.bom_lines if l.line_id == case_pack.get("target_line_id")), None)
    switch_cost = max(0.0, (final_line.cost_aed - orig_line.cost_aed)) if (orig_line and final_line) else 0.0
    net_saved = max(0.0, final_v.duty_at_stake_per_shipment_aed - switch_cost)

    cards = [
        ("BEFORE RESCUE", f"{orig_v.best_rvc_pct:.1f}% UAE Content", f"Import Tax: AED {orig_v.mfn_duty_aed:,.0f} ({orig_v.effective_mfn_rate_pct:.1f}%)", (254, 242, 242), (185, 28, 28)),
        ("AFTER UAE FACTORY SWAP", f"{final_v.best_rvc_pct:.1f}% UAE Content", f"Import Tax: AED {final_v.cepa_duty_aed:,.0f} ({final_v.effective_cepa_rate_pct:.1f}%)", (236, 253, 245), (4, 120, 87)),
        ("CONFIRMED NET SAVINGS", f"+AED {net_saved:,.0f} / box", f"+AED {(net_saved * final_ship.annual_shipments)/1e6:.2f}M/yr (swap: AED {switch_cost:,.0f})", (236, 253, 245), (4, 120, 87)),
    ]
    cy = pdf.get_y()
    for i, (k, big, sub, bg, fg) in enumerate(cards):
        cx = 14 + i * 62
        pdf.set_fill_color(*bg)
        pdf.set_draw_color(210, 220, 215)
        pdf.rect(cx, cy, 58, 22, style="DF")
        pdf.set_xy(cx + 3, cy + 2.5)
        pdf.set_font(F, "B", 7)
        pdf.set_text_color(90, 100, 110)
        pdf.cell(52, 4, safe(k))
        pdf.set_xy(cx + 3, cy + 7.5)
        pdf.set_font(F, "B", 11)
        pdf.set_text_color(*fg)
        pdf.cell(52, 6, safe(big))
        pdf.set_xy(cx + 3, cy + 14.5)
        pdf.set_font(F, "", 7)
        pdf.set_text_color(60, 70, 80)
        pdf.cell(52, 4.5, safe(sub[:40]))

    pdf.set_y(cy + 27)

    # === SECTION 2: VERIFIED BILL OF MATERIALS & LOCAL SOURCING CHANGE ===
    pdf.set_text_color(17, 20, 24)
    pdf.set_font(F, "B", 11)
    pdf.cell(182, 6, safe("2. Verified Parts, Origin Proof & Local UAE Sourcing"))
    pdf.ln(7)

    # Table header
    pdf.set_fill_color(20, 27, 36)
    pdf.set_text_color(255, 255, 255)
    pdf.set_font(F, "B", 8)
    col_w = [18, 66, 20, 16, 28, 34]
    headers = ["Line", "Component / Supplier", "HS Code", "Origin", "Cost (AED)", "Origin Proof"]
    pdf.set_x(14)
    for w, h in zip(col_w, headers):
        pdf.cell(w, 6.5, safe(h), border=0, fill=True)
    pdf.ln()

    pdf.set_font(F, "", 7.8)
    for idx, ln in enumerate(final_ship.bom_lines):
        pdf.set_x(14)
        is_swapped = ln.line_id == case_pack.get("target_line_id")
        if is_swapped:
            pdf.set_fill_color(236, 253, 245)
        elif idx % 2 == 1:
            pdf.set_fill_color(248, 249, 251)
        else:
            pdf.set_fill_color(255, 255, 255)
        pdf.set_text_color(17, 20, 24)
        label = f"{ln.description[:32]} ({ln.supplier_name[:20]})" if ln.supplier_name else ln.description[:44]
        proof = f"Verified ({ln.declaration_expiry_date})" if (ln.origin_verified and ln.declaration_expiry_date) else ("Verified UAE" if ln.origin_verified and ln.origin_country == "AE" else ("Imported" if ln.origin_country != "AE" else "Pending"))
        row_vals = [
            ln.line_id,
            label[:44],
            ln.hs_code,
            ln.origin_country or "??",
            f"{ln.cost_aed:,.0f}",
            proof[:24],
        ]
        for w, val in zip(col_w, row_vals):
            pdf.cell(w, 6, safe(val), border="B", fill=True)
        pdf.ln()

    pdf.ln(4)

    # === SECTION 3: AUTONOMOUS AGENT AUDIT TRAIL & CONFLICT RECOVERY ===
    pdf.set_text_color(17, 20, 24)
    pdf.set_font(F, "B", 10.5)
    pdf.cell(182, 5.5, safe("3. Autonomous Trade-Rescue Audit Log (Human Gates & Conflict Recovery)"))
    pdf.ln(6)

    SHORT_STATE = {
        "RECEIVED": "RECEIVED",
        "ANALYSED": "ANALYSED",
        "AWAITING_OUTREACH_APPROVAL": "GATE 1",
        "RFQ_SENT": "SENT",
        "WAITING_FOR_QUOTES": "WAITING",
        "QUOTE_RECEIVED": "QUOTE IN",
        "REVALIDATING": "CHECKING",
        "REPLANNING": "CONFLICT",
        "AWAITING_REPLAN_APPROVAL": "REPLAN",
        "AWAITING_EVIDENCE": "EVIDENCE",
        "AWAITING_FINAL_APPROVAL": "VERIFIED",
        "PACK_GENERATED": "SEALED",
        "ESCALATED": "ESCALATED",
    }
    key_events = [
        ev for ev in events
        if ev["event_type"] not in ("CASE_RECEIVED", "WAITING_FOR_SUPPLIER_QUOTE", "REVALIDATION_STARTED")
    ][-7:]
    for ev in key_events:
        pdf.set_x(14)
        is_conflict = "CONFLICT" in ev["event_type"] or "REPLAN" in ev["event_type"]
        pdf.set_text_color(185, 28, 28) if is_conflict else pdf.set_text_color(4, 120, 87)
        pdf.set_font(F, "B", 7.3)
        tag = f"#{ev['seq']:02d} [{SHORT_STATE.get(ev['to_state'], ev['to_state'][:10])}]"
        pdf.cell(28, 4.4, safe(tag))
        pdf.set_text_color(40, 48, 56)
        pdf.set_font(F, "", 7.3)
        pdf.multi_cell(154, 4.4, safe(ev["summary"][:155]))

    pdf.ln(2.5)

    # === SECTION 4: OFFICIAL PORTAL FILING CODES & DIGITAL INTEGRITY SEAL ===
    pdf.set_text_color(17, 20, 24)
    pdf.set_font(F, "B", 10.5)
    pdf.cell(182, 5.5, safe("4. Customs Portal Filing Codes & Tamper-Proof Digital Seal"))
    pdf.ln(6)

    pdf.set_fill_color(245, 247, 250)
    pdf.set_draw_color(210, 215, 222)
    sy = pdf.get_y()
    pdf.rect(14, sy, 182, 32, style="DF")
    pdf.set_xy(18, sy + 2.5)
    pdf.set_font(F, "", 7.2)
    pdf.set_text_color(30, 40, 50)
    portal_str = final_v.customs_filing_codes.get("portal", "")
    agree_str = final_v.customs_filing_codes.get("agreement_code", final_v.customs_filing_codes.get("preference_scheme_type", ""))
    pdf.cell(174, 4.3, safe(f"Portal: {portal_str}  |  Scheme: {agree_str[:68]}"))
    pdf.ln(4.4)
    pdf.set_x(18)
    pdf.cell(174, 4.3, safe(f"Document SHA-256: {seal_hash}"))
    pdf.ln(4.4)
    pdf.set_x(18)
    pdf.cell(174, 4.3, safe(f"Cost-Sheet Fingerprint: {final_v.bom_sha256[:44]}...  |  Rulebook: {final_v.rulebook_sha256[:18]}..."))
    pdf.ln(4.4)
    pdf.set_x(18)
    pdf.set_text_color(4, 120, 87)
    pdf.set_font(F, "B", 7.1)
    pdf.cell(174, 4.3, safe(f"QR Integrity Check (No Prices Exposed): {verify_url}"))
    if has_arabic:
        pdf.ln(4.6)
        pdf.set_x(18)
        pdf.set_text_color(70, 80, 90)
        pdf.set_font(F, "", 7.3)
        pdf.cell(174, 4.4, _shape_ar("تنبيه: هذه الوثيقة ملف تحضيري للأدلة فقط، ويتم إصدار شهادة المنشأ الرسمية عبر وزارة الاقتصاد أو غرفة دبي."))

    out = pdf.output()
    return bytes(out)
