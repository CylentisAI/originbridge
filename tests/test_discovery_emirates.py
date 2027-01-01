"""Replay and query boundaries for the UAE manufacturer's product evidence."""
from __future__ import annotations

from collections import Counter
from datetime import date
import json
from pathlib import Path

import pytest

from cepa.discovery.contracts import dataset
from cepa.discovery.screening import Screen
from cepa.discovery.search import Book, Need, run
from tools.discovery.emirates import feeds, parse


DATA = Path(__file__).resolve().parents[1] / "cepa" / "data" / "discovery"
PAGES = {s["id"]: s for s in feeds()}
CHAMBER = "emirates:fu-fcci-2025-26"
ROD = "emirates:fu-usi-rod"
AS_AT = date(2026, 12, 30)


@pytest.fixture(scope="module")
def edition():
    return dataset(json.loads((DATA / "emirates.json").read_bytes()), prefix="emirates")


@pytest.fixture(scope="module")
def find(edition):
    sources, rows = edition
    screen = Screen.load(json.loads((DATA / "un-entities.json").read_bytes()))
    book = Book(sources=sources, records=rows, screen=screen)

    def search(text, location):
        result = run(Need(text, location=location, manufacturer_only=True), book=book, on=AS_AT)
        return result["leads"]

    return search


def test_attribution_and_location(edition):
    sources, rows = edition
    assert set(sources) == set(PAGES) == {r.source for r in rows}
    assert len(sources) == len({s.sha256 for s in sources.values()}) == 9
    assert len(rows) == 68
    names = {(r.name, r.city) for r in rows}
    assert Counter(city for _, city in names) == {"Fujairah": 43, "Umm Al Quwain": 3}
    assert sum(r.source == CHAMBER for r in rows) == 39
    for r in rows:
        source = sources[r.source]
        assert r.country == "AE" and PAGES[r.source]["countries"] == ["AE"]
        assert (r.scope, r.role, r.status) == ("product", "manufacturer", "listed")
        assert source.url == PAGES[r.source]["url"]
        assert r.freshness(source, AS_AT) == "current"
        assert not r.registration and not r.hs and not r.reference
        if r.source == CHAMBER:
            assert not r.website and source.kind == "trade_body"
            assert "PDF p." in r.locator and "English business activity" in r.locator
            assert r.published == source.published == "2026-11-17"
            # A repeated retrieval does not reset the age of this edition.
            recent = source.model_copy(update={"checked": "2027-06-01"})
            assert r.freshness(recent, date(2027, 6, 1)) == "stale"
        else:
            assert r.name == source.publisher and r.website == source.url and source.kind == "company"


@pytest.mark.parametrize("text,area,expected", [
    ("Agricultural film 200 micron", "AE-FU", "fu-ahli"),
    ("Anti-corrosion sleeves for ductile iron pipes 250 micron", "AE-FU", "fu-ahli"),
    ("Polypropylene bags", "AE-FU", "fu-epi"),
    ("Limestone aggregates", "AE-FU", "fu-iqc"),
    ("Steel wire rod 5.5 mm", "AE-FU", "fu-usi-rod"),
    ("Rebar in coil 8 mm", "AE-FU", "fu-usi-rod"),
    ("B500B steel rebar", "AE-FU", "fu-usi-bar"),
    ("Electrical distribution boards", "AE-FU", "fu-fcci-2025-26"),
    ("Foam trays", "AE-UQ", "uq-interpack"),
    ("UPVC high pressure pipes 6 m", "AE-UQ", "uq-prime"),
    ("316L ornamental square stainless steel tubes", "AE-UQ", "uq-tube"),
])
def test_location_product_and_size(find, text, area, expected):
    results = find(text, area)
    assert results[0]["band"] == "stated"
    match = results[0]["matches"][0]
    assert match["source_id"] == "emirates:" + expected
    assert match["role"] == "manufacturer"
    assert not match["unconfirmed"] and not match["conflicts"]
    assert not find(text, "AE-AJ")


def test_arabic_rebar_search(find):
    assert find("حديد التسليح", "AE-FU")[0]["name"] == "United Steel Industries"


@pytest.mark.parametrize("text,area", [
    ("Rebar in coil 5.5 mm", "AE-FU"),  # Wire rod size
    ("Agricultural film 250 micron", "AE-FU"),  # Sleeve thickness
    ("UPVC high pressure fittings 6 m", "AE-UQ"),  # Pipe length
    ("Limestone aggregates 10 mm", "AE-FU"),  # A range boundary
    ("Ductile iron pipes", "AE-FU"),  # Sleeves protect these pipes
])
def test_no_specification_transfer(find, text, area):
    assert all(lead["band"] not in ("stated", "corroborated") for lead in find(text, area))


def _mill(sizes):
    return ("<html><body>United Steel Industries Fujairah"
            "<section><h1>Wire Rod and Rebar in Coils</h1><p>Carbon steel wire rod. "
            "Wire rods are manufactured equivalent to SAE grades.</p>"
            "<table><tr><td>Product Size</td><td>" + sizes +
            "</td></tr></table></section></body></html>").encode()


def test_fresh_table_reads_real_size_lists_separately():
    raw = _mill("Wire rods - 5.5, 9, 13 mm Rebar in coil - 8, 12 mm")
    wire, bar = parse(ROD, raw)
    assert wire["products"][1:] == ["Carbon steel wire rod 5.5 mm", "Carbon steel wire rod 9 mm",
                                    "Carbon steel wire rod 13 mm"]
    assert bar["products"] == ["Rebar in coil", "Rebar in coil 8 mm", "Rebar in coil 12 mm"]


@pytest.mark.parametrize("before,after", [
    (b"Fujairah", b"Dubai"),
    (b"Fujairah", b"<script>Fujairah</script>"),
    (b"Fujairah", b'<span style="display:none">Fujairah</span>'),
    (b"<table>", b"<table hidden>"),
    (b"United Steel Industries", b"Another Factory"),
    (b"Product Size", b"Top recommendations"),
    (b"5.5, 9", b"5.5, 5.5"),
    (b"5.5, 9", b"5.5, 0"),
    (b"5.5, 9", b"5.5, 9 inches"),
    (b"5.5, 9", b"5.5, 9 contact us"),
    (b"Rebar in coil", b"Rebar in coil discontinued"),
    (b"<body>", b"<body>Product line discontinued. "),
])
def test_changed_or_hidden_mill_evidence_is_rejected(before, after):
    raw = _mill("Wire rods - 5.5, 9 mm Rebar in coil - 8, 12 mm")
    assert before in raw
    with pytest.raises(ValueError):
        parse(ROD, raw.replace(before, after))


def test_reject_unreviewed_pdf_and_invalid_feeds():
    for sid, data in [(CHAMBER, b"%PDF-1.5 updated issue"), (ROD, b"x" * 2_000_001),
                      ("emirates:bogus", b"body"), (ROD, b""), (ROD, "not bytes")]:
        with pytest.raises(ValueError):
            parse(sid, data)
