"""Printed UAE chamber directories and municipal certificates, vetted by edition.

PDF coordinates, merged product cells and editorial conflicts were reviewed
against these exact editions. New editions require review before inclusion.
These PDFs are never parsed as part of a shipment or a live HTML refresh.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from hashlib import sha256
from io import BytesIO
import re

from pypdf import PdfReader

from cepa.discovery.contracts import Record

_EDITIONS = {
    "gulf:ajman-exports": {
        "url": "https://stajmancmsprod.blob.core.windows.net/uploads/assets/exports_directory_caa827b521.pdf",
        "kind": "trade_body", "title": "Ajman Exports Directory 2021",
        "publisher": "Ajman Chamber of Commerce and Industry", "published": "2021",
        "sha256": "61741d42dc90cf1341ce4ca4affac326281199317574b17fd9b9d3c97fd12f10",
    },
    "gulf:rak-certified": {
        "url": "https://mun.rak.ae/wp-content/uploads/List-of-Certified-Manufacturers-Oct.pdf",
        "kind": "government", "title": "List of Certified Manufacturers · 27 October 2026",
        "publisher": "Ras Al Khaimah Municipality", "published": "2026-10-27",
        "sha256": "f4a533a1e218b2fb4db9b5a897922d21d646db08272a9fe6acd80b6c6b6cde20",
    },
}


def editions():
    for key, item in _EDITIONS.items():
        yield {"id": key, **item}


@dataclass(frozen=True)
class _Cell:
    x: int
    y: int
    text: str
    font: str
    size: int


def _cells(page):
    cells = []

    def capture(text, cm, tm, font, size):
        text = " ".join(text.split())
        if text:
            # PDF text coordinates projected through the page transform.
            x = tm[4] * cm[0] + tm[5] * cm[2] + cm[4]
            y = tm[4] * cm[1] + tm[5] * cm[3] + cm[5]
            cells.append(_Cell(round(x), round(y), text, (font or {}).get("/BaseFont", ""),
                               round(abs(size * tm[0] * cm[0]))))

    page.extract_text(visitor_text=capture)
    return cells


def _ajman(pdf: PdfReader):
    if len(pdf.pages) != 119:
        raise ValueError("Unexpected Ajman directory layout.")
    for number, page in enumerate(pdf.pages, 1):
        # Copy errors in this edition: the clothing and fish profiles say
        # yachts; an oil profile repeats a boat builder; another repeats text
        # from a different supplier. Never infer alternative products.
        if number < 7 or number > 117 or number in {37, 65, 92, 100}:
            continue
        cells = _cells(page)
        fields = [c for c in cells if c.text == "Products Types" and c.y == 454]
        if not fields:
            continue
        name = " ".join(c.text for c in cells if c.x >= 600 and 465 < c.y < 530
                        and c.size > 15 and c.font.endswith("DaxBlack"))
        product = " ".join(c.text for c in cells if c.x == fields[0].x and 370 < c.y < 450
                           and c.font.endswith("DaxMedium") and c.size == 8)
        if not name or not product or len(product) > 220:
            continue
        # Keep only what the product field actually supports. Broad fields
        # and unspecified machines cannot establish a specific part.
        items = [x.strip(" .") for x in product.split(",") if x.strip(" .")]
        if not items or product in {"Machines", "Cards", "Jacket furry", "Chocolatre"}:
            continue
        broad = {"Filtration Solutions", "Packaging Products", "Electrical products",
                 "Personal care, medical & detergents", "Clothing", "Nonwoven Agricultural Solutions"}
        yield {
            "name": name, "role": "exporter", "country": "AE",
            "source": "gulf:ajman-exports", "products": items,
            "scope": "sector" if product in broad else "product", "status": "listed",
            "locator": f"2021 directory · PDF page {number} · Products Types",
        }


def _rak(pdf: PdfReader):
    cells = _cells(pdf.pages[0])
    if len(pdf.pages) != 1 or not any(c.text == "27/10/2026" and c.y == 528 for c in cells):
        raise ValueError("Unexpected Ras Al Khaimah publication date.")
    references = [c for c in cells if 332 < c.x < 380 and re.fullmatch(r"T[14]COC\d{8}", c.text)]
    if len(references) != 8:
        raise ValueError("Ras Al Khaimah certificate count changed.")
    for ref in references:
        # The merged 'Plants and Transit Agitators' scope is an activity,
        # not an offer to sell machinery, cement or a specific concrete mix.
        name, = [c.text for c in cells if 170 < c.x < 330 and 0 < c.y - ref.y <= 8
                 and c.font.endswith("Gothic-Bold")]
        expiry, = [c.text for c in cells if 650 < c.x < 685 and c.y == ref.y]
        state, = [c.text for c in cells if c.x > 690 and c.y == ref.y]
        sector = ref.text.startswith("T4")
        tag = "Ready-mix Plants and Transit Agitators" if sector else "Concrete and Paving Blocks"
        if state != "Valid" or not any(c.text == tag for c in cells):
            raise ValueError("Unreviewed Ras Al Khaimah certificate scope.")
        yield {
            "name": name, "country": "AE", "city": "Ras Al Khaimah",
            "source": "gulf:rak-certified", "role": "manufacturer", "products": [tag],
            "scope": "sector" if sector else "product", "status": "listed",
            "reference": ref.text, "expires": datetime.strptime(expiry, "%d/%m/%Y").date().isoformat(),
            "locator": f"PDF page 1 · manufacturer certificate {ref.text} · published 27 October 2026",
        }


def parse_edition(source_id: str, body: bytes):
    if source_id not in _EDITIONS or sha256(body).hexdigest() != _EDITIONS[source_id]["sha256"]:
        raise ValueError("Unknown or changed UAE publication. Review before importing new editions.")
    parser = {"gulf:ajman-exports": _ajman, "gulf:rak-certified": _rak}[source_id]
    rows = list(parser(PdfReader(BytesIO(body))))
    for row in rows:
        Record.model_validate(row)
    return rows
