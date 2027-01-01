"""Offline product-table replay and evidence boundaries for industrial fittings."""
from __future__ import annotations

from collections import Counter
from datetime import date
import json
from pathlib import Path

import pytest

from cepa.discovery.contracts import dataset
from cepa.discovery.parts import split_parts
from cepa.discovery.screening import Screen
from cepa.discovery.search import Book, Need, run
from tools.discovery.fittings import feeds, parse


DATA = Path(__file__).resolve().parents[1] / "cepa" / "data" / "discovery"
CARDS = {spec["id"]: spec for spec in feeds()}
APTEK = "fittings:in-aptek"
INDUS = "fittings:ae-indus-weld"
THORNADO = "fittings:au-thornado-300"


@pytest.fixture(scope="module")
def packaged():
    return dataset(json.loads((DATA / "fittings.json").read_bytes()), prefix="fittings")


@pytest.fixture(scope="module")
def find(packaged):
    sources, records = packaged
    screen = Screen.load(json.loads((DATA / "un-entities.json").read_bytes()))
    book = Book(sources=sources, records=records, screen=screen)

    def search(text, country="", manufacturer=False):
        return run(Need(text, location=country, manufacturer_only=manufacturer),
                   book=book, on=date(2026, 12, 30))["leads"]

    return search


def test_source_and_item_attribution(packaged):
    sources, rows = packaged
    assert len(CARDS) == len(sources) == 12
    assert len({s.sha256 for s in sources.values()}) == len(sources)
    assert set(CARDS) == {r.source for r in rows} == set(sources)
    assert len(rows) == 63
    assert sum(bool(r.reference) for r in rows) == 55
    for row in rows:
        assert sources[row.source].kind == "company"
        assert row.name == CARDS[row.source]["publisher"]
        assert row.website == sources[row.source].url == CARDS[row.source]["url"]
        assert CARDS[row.source]["countries"] == [row.country]
        assert row.status == "listed" and row.scope == "product"
        assert not row.hs and not row.registration
        assert (row.role == "manufacturer") == (row.source in {APTEK, "fittings:in-jps"})
        assert "@" not in row.locator
        if row.reference:
            assert row.reference in row.locator
        for line in row.products:
            [part] = split_parts(line)
            assert part.head in {"flange", "manifold"}
            assert "stainless" in part.tokens
            assert not ({"assembly", "subassembly"} & part.tokens)
            if part.head == "manifold":
                assert "instrument" in part.tokens
                assert "flange" not in part.tokens


def test_demo_never_promotes_a_complete_assembly(find):
    leads = find("Stainless Flange & Manifold Sub-Assembly")
    assert Counter(lead["matches"][0]["key"] for lead in leads) == {"flange": 4, "manifold": 4}
    assert Counter(lead["country"] for lead in leads) == {"AE": 4, "IN": 2, "AU": 2}
    for lead in leads:
        assert lead["band"] == "subset" and len(lead["missing_parts"]) == 1
        assert not lead["origin_confirmed"] and not lead["can_contact"]
        [match] = lead["matches"]
        if match["key"] == "manifold":
            assert match["status"] == "partial"
            assert "subassembly" in match["unconfirmed"]


@pytest.mark.parametrize("query,country,expected", [
    ("316 stainless steel class 150 weld neck raised face flange", "AE", "IH-PF-WNRF-316"),
    ("316 stainless steel class 300 threaded raised face flange", "AE", "IH-PF-THRF-316"),
    ("316 stainless steel remote mount 5 valve instrument manifold", "AE", "A5VMR2"),
    ("316 stainless steel direct mount 5 valve instrument manifold", "AE", "MS5D"),
    ("316 stainless steel class 150 slip-on raised face flange 80mm", "AU", "7701.02.80"),
    ("316 stainless steel class 300 slip-on raised face flange DN80", "AU", "7702.02.80"),
    ("316 stainless steel class 300 slip-on raised face flange DN100", "AU", "7702.02.94"),
    ("316 stainless steel direct mount 2 valve instrument manifold", "AU", "A2VMD1"),
    ("316 stainless steel 3 valve instrument manifold", "AU", "A3VMRDP3"),
])
def test_specific_reference_follows_component_and_size(find, query, country, expected):
    matches = [lead for lead in find(query, country) if lead["band"] == "stated"]
    assert len(matches) == 1
    [match] = matches[0]["matches"]
    assert match["reference"] == expected
    assert matches[0]["sources"][0]["reference"] == expected


def test_explicitly_offered_models_only(packaged, find):
    _, rows = packaged
    aptek = {r.reference: r for r in rows if r.source == APTEK}
    assert "A 3VM D 1" in aptek and "A 3VM D 2" not in aptek
    assert "A 2VM RF 1" in aptek and "A 2VM RF 2" not in aptek
    assert "304 stainless steel direct mount 3 valve instrument manifold" in aptek["A 3VM D 1"].products
    assert find("316L stainless steel forged flanges", "IN", True)[0]["band"] == "stated"
    assert not find("316 stainless steel instrument manifold", "AU", True)
    assert not find("316 stainless steel flange", "AE", True)


def _page(content, head=""):
    return f"<html><head>{head}</head><body>{content}</body></html>".encode()


def _aptek_model(code, material=True):
    field = "<tr><td>Material</td><td>: 316 SS / 316L SS / 304 SS / Carbon Steel</td></tr>" if material else ""
    return f"""<div><h4>Manifold Valve - {code}</h4><table>{field}
      <tr><td>Standard instruments connection</td><td>: Flanged</td></tr>
      </table></div>"""


def _aptek_page(*models):
    return _page("""Aptek Instrumentation Pvt. Ltd. Ahmedabad Gujarat, [INDIA]
                 company manufacturing a wide range of Instrumentation valves Manifold Valve Manufacturer
                 <h3>3 Valve Manifold - Direct Mounting</h3>""" + "".join(models))


def test_publisher_can_add_a_model_without_leaking_a_siblings_material():
    [item] = parse(APTEK, _aptek_page(_aptek_model("A 3VM D 7"), _aptek_model("A 3VM D 8", False)))
    assert item["reference"] == "A 3VM D 7"
    assert len(item["products"]) == 3
    assert all("flange" not in line for line in item["products"])


@pytest.mark.parametrize("model", ["A 2VM D 7", "A 5VM D 7", "A 3VM D 7"])
def test_duplicate_or_misplaced_model_rejected(model):
    with pytest.raises(ValueError):
        parse(APTEK, _aptek_page(_aptek_model("A 3VM D 7"), _aptek_model(model)))


def test_invisible_material_or_missing_product_not_accepted():
    raw = _aptek_page(_aptek_model("A 3VM D 7"))
    for opening in (b"<table hidden>", b'<table aria-hidden="true">', b'<table style="display:none">'):
        with pytest.raises(ValueError):
            parse(APTEK, raw.replace(b"<table>", opening))
    for key, body in (("fittings:unknown", raw), (APTEK, b"x" * 2_000_001), (APTEK, b"Access denied")):
        with pytest.raises(ValueError):
            parse(key, body)


def _indus_page():
    url = CARDS[INDUS]["url"]
    name = "316 Stainless Steel Weld Neck Raised Face Flange"
    schema = {"@type": "Product", "sku": "IH-PF-WNRF-316", "name": name, "url": url,
              "brand": {"name": "Indus Hydraulics"}}
    head = f"""<link rel="canonical" href="{url}">
              <script type="application/ld+json">{json.dumps(schema)}</script>"""
    return _page(f"""<h1>{name}</h1>Indus Hydraulics Dubai HQ The UAE's trusted distributor
        Product datasheet IH-PF-WNRF-316
        <table><tr><td>Material</td><td>316 stainless steel</td></tr>
        <tr><td>Body Configuration</td><td>weld neck flange</td></tr>
        <tr><td>Flange Face</td><td>raised face (RF)</td></tr>
        <tr><td>Applicable Standards</td><td>ASME B16.5</td></tr>
        <tr><td>Pressure Class / Schedule</td><td>Class 150, Sch 10</td></tr></table>""", head)


@pytest.mark.parametrize("old,new", [
    (b'"sku": "IH-PF-WNRF-316"', b'"sku": "IH-PF-THRF-316"'),
    (b"316 stainless steel", b"304 stainless steel"),
    (b"Class 150", b"Class 300"),
    (b"weld neck flange", b"blind flange"),
    (b"Product datasheet IH-PF-WNRF-316", b"Product datasheet IH-PF-SORF-316"),
])
def test_indus_family_requires_structured_and_visible_agreement(old, new):
    raw = _indus_page()
    [row] = parse(INDUS, raw)
    assert row["reference"] == "IH-PF-WNRF-316" and row["role"] == "distributor"
    assert old in raw
    with pytest.raises(ValueError):
        parse(INDUS, raw.replace(old, new))


def _thornado_page():
    return _page("""<h1>ANSI 300 R/F Slip On Flange SS316</h1>
      Thornado is a leading supplier industrial hoses and fittings in Australia
      Material: SS316/316L Piping Class: CL300 Dimensional: ASME B16.5
      <table><tr><th>Quantity</th><th>Image</th><th>SKU</th><th>Description</th><th>Price</th></tr>
      <tr><td></td><td></td><td>7702.02.X44</td><td>350mm-14</td><td>1500.22</td></tr>
      <tr><td></td><td></td><td>7702.02.45</td><td>400mm-16</td><td>880.98</td></tr></table>
      <table><tr><th>DN mm</th><th>Nominal Pipe Size Inch</th></tr>
      <tr><td>400</td><td>16</td></tr><tr><td>350</td><td>14</td></tr></table>""",
      '<meta property="article:modified_time" content="2026-10-11T01:30:00+10:00">')


def test_new_sku_is_bound_by_dimension_not_position_or_code_suffix():
    raw = _thornado_page()
    first, second = parse(THORNADO, raw)
    assert first["reference"] == "7702.02.X44" and "DN350" in first["products"][0]
    assert second["reference"] == "7702.02.45" and "DN400" in second["products"][0]
    assert first["published"] == "2026-10-11"
    assert "1500.22" not in json.dumps(first)
    for old, changed in [(b"400mm-16", b"400mm-18"), (b"Class: CL300", b"Class: CL150"),
                         (b"7702.02.45", b"7702.02.X44"), (b"7702.02.45", b"7701.02.45")]:
        with pytest.raises(ValueError):
            parse(THORNADO, raw.replace(old, changed))
