"""A one-page bilingual commercial review. A signed record is not a certificate."""
from __future__ import annotations

from cepa.duration_text import days_en
from cepa.engine import precise_pct

import io
import re
import unicodedata
from pathlib import Path
from typing import Any

import arabic_reshaper
import qrcode
from bidi.algorithm import get_display
from fpdf import FPDF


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


_HANGUL = re.compile(r"[\u1100-\u11ff\u3130-\u318f\ua960-\ua97f\uac00-\ud7ff]")
_HANGUL_PATH = Path(__file__).parent / "fonts" / "hangul" / "HangulEvidence-Regular.ttf"
_RTL = re.compile(r"[\u0590-\u08ff]")
_FORMATTING = re.compile(r"[\u061c\u200e\u200f\u202a-\u202e\u2066-\u2069]")


def _shape_ar(text: str) -> str:
    """Reshape and reorder Arabic text for crisp RTL rendering in fpdf2."""
    reshaped = arabic_reshaper.reshape(text)
    return get_display(reshaped)


def _display(pdf, text):
    """Shape mixed user input once. Never drop unprintable evidence characters silently."""
    clean = unicodedata.normalize("NFC", _FORMATTING.sub("", " ".join(str(text).split())))
    if _RTL.search(clean):
        clean = _shape_ar(clean)
    if _HANGUL.search(clean) and "hangul" not in pdf.fonts:
        pdf.add_font("Hangul", "", _HANGUL_PATH)
        pdf.set_fallback_fonts(["Hangul"], exact_match=False)
    cmap = pdf.current_font.cmap
    return "".join(
        ch if ord(ch) in cmap or pdf.get_fallback_font(ch) else f"[U+{ord(ch):04X}]"
        for ch in clean
    )


def _make_qr_png_bytes(url: str) -> bytes:
    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=8,
        border=4,
    )
    qr.add_data(url)
    qr.make(fit=True)
    img = qr.make_image(fill_color="#080b0f", back_color="#ffffff")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def render_prefiling_pdf(case_pack: dict[str, Any], *, public_base_url: str = "") -> bytes:
    c = case_pack
    base = public_base_url.rstrip("/")
    path = f"/verify/{c['case_id']}?seal={c['seal_hash']}"
    qr = _make_qr_png_bytes(base + path) if base else None
    regular, bold = _find_unicode_fonts()
    if not regular:
        raise RuntimeError("Install fonts-dejavu-core to render Arabic.")
    pdf = FPDF(unit="mm", format="A4")
    pdf.set_auto_page_break(auto=False)
    pdf.add_page()
    pdf.set_title("OriginBridge | Simulation review")
    pdf.set_author("OriginBridge")
    pdf.add_font("OB", "", regular)
    pdf.add_font("OB", "B", bold)
    ink = (22, 49, 51)
    deep = (12, 58, 57)
    mint = (200, 239, 211)
    pale = (239, 246, 240)
    muted = (76, 102, 100)
    line = (202, 220, 213)
    orange = (142, 66, 9)
    white = (255, 255, 255)

    def box(x, y, w, h, color):
        pdf.set_fill_color(*color)
        pdf.rect(x, y, w, h, style="F")

    def put(x, y, w, text, size=10, color=ink, *, strong=False, align="L", link=""):
        pdf.set_font("OB", "B" if strong else "", size)
        clean = _display(pdf, text)
        pdf.set_text_color(*color)
        while size > 8 and pdf.get_string_width(clean) > w - 1:
            size -= 0.25
            pdf.set_font_size(size)
        if pdf.get_string_width(clean) > w - 1:
            while clean and pdf.get_string_width(clean + "...") > w - 1:
                clean = clean[:-1]
            clean += "..."
        pdf.set_xy(x, y)
        pdf.cell(w=w, h=6, text=clean, align=align, link=link)

    def ar(x, y, w, text, size=11, color=muted, strong=False):
        put(x, y, w, text, size, color, strong=strong, align="R")

    def divider(y):
        box(15, y, 180, .28, line)

    s, v, q = c["shipment"], c["verdict"], c["latest_quote"]
    economics, audit = c["deal"], c["doc_audit"]
    first, supplier = c["initial_verdict"], c["selected_supplier"]
    # Never attach a state seal from a counterfactual preview.
    if c["state"] != "PACK_GENERATED" or not c["seal_hash"]:
        raise ValueError("A final case approval is required.")
    box(0, 0, 210, 44, deep)
    box(15, 11, 4, 4, mint)
    box(20, 9, 4, 6, mint)
    put(26, 9, 88, "OriginBridge", 15, white, strong=True)
    ar(131, 9, 64, "محاكاة للمراجعة فقط", 12, mint, True)
    put(14, 22, 111, "Shipment review", 23, white, strong=True)
    ar(120, 21, 75, "مراجعة الشحنة", 17, white, True)
    put(14, 33, 115, f"{c['case_id']}    /    v{c.get('version', 1)}    /    Private", 9, mint)
    put(130, 33, 66, c["events"][-1]["created_at"][:10] + " UTC   /   " + v["corridor"], 9, mint, align="R")

    put(14, 49, 180, s["product_name"], 14, strong=True)
    put(14, 56, 181, f"{s['exporter_name']}    /    HS {s['product_hs_code']}    /    FOB AED {s['fob_value_aed']:,.2f}", 10, muted)
    box(15, 67, 180, 29, pale)
    current = c.get("review_basis") == "current_materials"
    if economics is None and current:
        put(18, 69, 172, "Origin review only   /   No duty benefit or payment established", 12, strong=True)
        ar(18, 77, 172, "مراجعة منشأ فقط. لم يثبت أي وفر جمركي أو سداد.", 11, deep)
        put(18, 86, 172, "Verify the classification, applicable rates and valuation at entry before pricing.", 9, muted)
    else:
        for i, (label, arabic, key) in enumerate((
                ("Conditional duty gap", "فرق الرسوم المشروط", "buyer_gross_aed"),
                ("Factory cost change", "تغير تكلفة المصنع", "switch_cost_aed"),
                ("Combined potential", "صافي الأثر المشترك", "combined_net_aed"))):
            x = 18+i*60
            put(x, 69, 55, label, 9, muted, strong=True)
            put(x, 77, 54, f"AED {economics[key]:,.2f}", 13, orange if i == 1 else deep, strong=True)
            ar(x, 86, 52, arabic, 10)

    from cepa.import_duty import basis_text
    en, arabic = basis_text(v.get("economics", {}).get("comparison_basis"))
    on = v["evidence"].get("as_of") or ""
    put(14, 96, 114, f"{en}   /   {on}", 8.5, orange, strong=True)
    ar(130, 96, 65, arabic, 9, orange)
    if current:
        approval = c["materials_review"]
        put(14, 102, 100, "Existing materials", 12, strong=True)
        ar(119, 102, 77, "المواد الحالية", 12, deep, True)
        divider(109)
        count = len(s['bom_lines'])
        reviewed = '1 input' if count == 1 else f'{count} inputs'
        put(14, 112, 181, f"{reviewed} reviewed. No replacement supplier, new quotation or order.", 10, strong=True)
        ar(14, 119, 181, "راجع المصدّر المدخلات الحالية دون استبدال المورد أو تقديم طلب شراء.", 10, deep)
        put(14, 126, 181, f"Exporter attestation on {approval['checked_on']}   /   Page {approval['page']}   /   {approval['reference']}", 9, muted)
        put(14, 133, 181, "The reference identifies a privately held record. Check provenance and validity with the issuer.", 9, muted)
        put(14, 140, 181, f"Bill SHA-256   {approval['bom_sha256']}", 8.5, muted)
        put(14, 146, 181, f"Evidence SHA-256   {approval['evidence_sha256']}", 8.5, muted)
    else:
        put(14, 102, 100, "Why the plan changed" if c["replan_count"] else "Sourcing decision", 12, strong=True)
        ar(127, 102, 69, "قرار التوريد", 12, deep, True)
        divider(109)
        left = c.get("supply_days", c["bank_lc_max_lead_days"])
        for idx, quote in enumerate(c["quotes"][-3:]):
            top = 111 + 7*idx
            expiry = quote.get("origin_declaration_valid_until")
            if quote["index"] == q["index"]:
                status = "Selected"
            elif quote["outcome"] == "AWAITING_REPLAN_APPROVAL":
                status = "Replanned"
            elif expiry and expiry < c["ship_by"]:
                status = f"Ends early {expiry}"
            elif not quote.get("origin_declaration_attached"):
                status = "No declaration"
            else:
                status = "Superseded"
            price = f"AED {quote['quoted_price_aed']:,.2f}" if quote["quoted_price_aed"] else "No price"
            lead = days_en(quote["lead_time_days"]) if quote['lead_time_days'] else "Days unclear"
            put(14, top, 41, f"#{quote['index']+1}   {quote['supplier_id']}", 9, strong=True)
            put(55, top, 40, price, 9)
            window = quote.get("days_available", left)
            put(96, top, 53, f"{lead}  /  {window} allowed", 9)
            put(149, top, 47, status, 9, deep if status == "Selected" else orange, strong=True, align="R")
        put(14, 134, 181, f"{c['target_line_id']}  /  {supplier['name']}  /  {supplier['zone_or_city']}  /  Delivery deadline {c['deliver_by']}", 9, muted)
        assessment = q["evidence_review"]
        fit = "assumed" if assessment["fit_basis"] == "SIMULATED" else "reviewer confirmed"
        put(14, 140, 181, f"Specification and quantity {fit}    /    Declaration valid to {q['origin_declaration_valid_until']}", 9, muted)
        put(14, 146, 181, f"Reply #{q['index']+1}    /    {assessment['mode']}    /    {assessment['reference']}", 8.5, muted)

    put(14, 152, 100, "Origin screen", 12, strong=True)
    ar(121, 152, 75, "الفحص المبدئي للمنشأ", 12, deep, True)
    divider(160)
    if current:
        put(14, 162, 181, f"{v['psr_rule_code']}   /   {v['headline']}", 10, strong=True)
    else:
        put(14, 162, 181, f"{v['psr_rule_code']}  /  {first['best_rvc_method']} {precise_pct(first['best_rvc_pct'], first['best_rvc_required_pct'])} to {v['best_rvc_method']} {precise_pct(v['best_rvc_pct'], v['best_rvc_required_pct'])}", 10, strong=True)
    put(14, 169, 181, f"{audit['present']}/{audit['required']} document types    /    {audit['checks_passed']}/{audit['checks_total']} field checks agree. Check originals and issuer independently.", 9, muted)
    from cepa.economics import comparison_sources
    refs = comparison_sources(v["evidence"], rules=1, limit=3)
    for i, ref in enumerate(refs[:3]):
        put(14, 175 + 5.5*i, 180, ref["label"] + "   /   Open source", 8.75, deep, link=ref["url"])
    if c.get("post_delivery_days"):
        put(14, 192, 180, f"Inputs by {c['deliver_by']}    /    {days_en(c['post_delivery_days'])} reserved    /    Shipment by {c['ship_by']}", 9, deep, strong=True)
    else:
        put(14, 192, 180, "No production buffer assumed. Confirm time for processing, documents and dispatch.", 9, muted)
    box(15, 199, 180, 27, (253, 243, 224))
    put(18, 201, 94, "Terms still need agreement", 10, orange, strong=True)
    ar(110, 201, 82, "يجب الاتفاق على الشروط التجارية", 10, orange, True)
    if current and economics is None:
        put(18, 209, 173, "This pack records the screen on the declared bill. It does not establish a monetary amount.", 9)
        ar(18, 216, 173, "تحقّق من شروط الاستيراد ومستندات المنشأ مع الجهة المختصة.", 10, deep)
    elif (comparison := v.get("economics", {})).get("lower_duty_aed") is not None:
        ordinary = comparison["comparison_aed"]
        published = comparison["preference_aed"]
        put(18, 209, 173, f"Ordinary AED {ordinary:,.2f}   /   Agreement AED {published:,.2f}   /   "
            f"No extra saving. {comparison.get('lower_duty_rule', '')}", 9)
        ar(18, 216, 173, "الرسم العادي أقل. لا يحقق تطبيق النسبة المنشورة في الاتفاقية أي وفر إضافي.", 10, deep)
    else:
        minimum = economics["transfer_to_preserve_exporter_aed"]
        terms = (f"AED {minimum:,.2f} covers the exporter’s added cost at fixed values."
                 if minimum else "No contribution needed to protect the exporter at fixed values.")
        if economics.get("duty_payer") == "seller":
            terms = "DDP at fixed values. Duty relief accrues to the seller."
        elif minimum is None:
            terms = "Confirm the duty payer before sharing any benefit."
        put(18, 209, 173, f"{terms} Modelled transfer AED {economics['assumed_transfer_aed']:,.2f}.", 9)
        put(18, 216, 173, f"Assumed customs value AED {s['customs_value_aed']:,.2f}. Rate comparison {v['mfn_duty_rate_pct']:g}% to {v['cepa_preferential_rate_pct']:g}%. Assumed surcharge {v['surcharge_rate_pct']:g}% on duty.", 9)
    if qr:
        pdf.image(io.BytesIO(qr), x=14, y=231, w=38, h=38)
    put(55, 232, 74, "Check the review record", 11, strong=True, link=(base + path) if base else "")
    put(129, 232, 66, "See session settings for expiry.", 9, muted, align="R")
    label = ("Open on this computer to compare the signed file hash." if base.startswith(("http://127.0.0.1", "http://localhost"))
             else "Scan to compare the signed file hash. Private inputs are omitted." if base
             else "Compare the PDF against the signed receipt in the private ZIP.")
    put(55, 240, 140, label, 9, muted)
    put(55, 247, 140, "Keep this PDF private. Share one file from the ZIP’s reviewer folder.", 9, deep, strong=True)
    put(55, 254, 140, f"Rule set  {v['evidence']['version']}", 9, muted)
    ar(55, 262, 141, "احتفظ بالملف والتكاليف خاصة وشارك نسخة المراجع فقط.", 10)
    divider(274)
    put(14, 276, 181, "Simulation only. No customs certificate, supplier endorsement, purchase or filing. Confirm current rules with a broker.", 9, deep, strong=True)
    ar(14, 283, 182, "محاكاة فقط. لا تُعدّ هذه الوثيقة شهادة منشأ أو موافقة جمركية أو أمر شراء.", 10, deep)
    return bytes(pdf.output())
