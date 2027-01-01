"""The private review page must carry legible evidence in the sealed PDF."""
from hashlib import sha256
from io import BytesIO
import unicodedata

import pytest
from fpdf import FPDF
from pypdf import PdfReader

from cepa.pdf_pack import _display, _find_unicode_fonts, _HANGUL_PATH
from tools.release_context import approved


@pytest.mark.parametrize("style", ["", "B"])
def test_korean_label_and_bidirectional_private_reference_round_trip(style, caplog):
    pdf = FPDF()
    pdf.add_page()
    pdf.add_font("OB", style, _find_unicode_fonts()[int(bool(style))])
    pdf.set_font("OB", style, 9)
    label = "협정관세율 · C5839"
    reference = _display(pdf, "Page 6 / ملف المواد 2027")
    assert "hangul" not in pdf.fonts
    # Joining and visual order matter, including the placement of the year.
    assert reference.startswith("Page 6 / 2027 ")
    assert unicodedata.normalize("NFKC", reference) == "Page 6 / 2027 داوملا فلم"
    pdf.cell(text=reference)
    pdf.ln()
    pdf.cell(text=_display(pdf, unicodedata.normalize("NFD", label)))
    result = PdfReader(BytesIO(bytes(pdf.output())))
    assert len(result.pages) == 1 and label in result.pages[0].extract_text()
    assert "missing the following glyphs" not in caplog.text


def test_private_unknown_characters_are_explicit_and_cannot_override_a_label():
    pdf = FPDF()
    pdf.add_font("OB", "", _find_unicode_fonts()[0])
    pdf.set_font("OB", "", 9)
    assert _display(pdf, "Ref \u202eAB-12\u202c") == "Ref AB-12"
    # Outside the supported review alphabets. Keep the code point instead of dropping it.
    assert _display(pdf, "12\U00010408A") == "12[U+10408]A"


def test_hangul_font_is_licensed_pinned_and_packaged_without_allowing_arbitrary_font_files():
    assert approved("cepa/fonts/hangul/HangulEvidence-Regular.ttf")
    assert approved("cepa/fonts/hangul/OFL.txt")
    assert "SIL OPEN FONT LICENSE" in _HANGUL_PATH.with_name("OFL.txt").read_text(encoding="utf-8")
    expected = "ea5dd8b1bfb1c42f1fe4e73f7299c45b35e31e373ff087eaf8e5fd828a1452e4"
    assert sha256(_HANGUL_PATH.read_bytes()).hexdigest() == expected
    with pytest.raises(ValueError):
        approved("cepa/fonts/hangul/other.ttf")
