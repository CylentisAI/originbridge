"""Product-level provenance, variant isolation and component-level retrieval."""
from __future__ import annotations

from datetime import date
from html import escape
import json
from pathlib import Path

import pytest

from cepa.discovery.contracts import dataset
from cepa.discovery.screening import Screen
from cepa.discovery.search import Book, Need, run
from tools.discovery.precision import collect, feeds, parse


ROOT = Path(__file__).resolve().parents[1] / "cepa" / "data" / "discovery"
CL = "precision:cl-reachem"
LUXE = "precision:kr-luxe-essence"
RAC = "precision:in-rac"
CARDS = {s["id"]: s for s in feeds()}


@pytest.fixture(scope="module")
def packaged():
    return dataset(json.loads((ROOT / "precision.json").read_bytes()), prefix="precision")


@pytest.fixture(scope="module")
def find(packaged):
    sources, records = packaged
    screen = Screen.load(json.loads((ROOT / "un-entities.json").read_text("utf-8-sig")))
    book = Book(sources=sources, records=records, screen=screen)

    def search(query, country="", manufacturer=False):
        need = Need(query, location=country, manufacturer_only=manufacturer)
        return run(need, book=book, on=date(2026, 12, 30))

    return search


def test_bound_public_sources(packaged):
    sources, rows = packaged
    assert len(CARDS) == len(sources) == 14
    assert len({s.sha256 for s in sources.values()}) == len(sources)
    assert set(CARDS) == {r.source for r in rows} == set(sources)
    assert len({r.name for r in rows}) == 9
    assert {r.country for r in rows} == {"CL", "KR", "AE", "IN"}
    for row in rows:
        assert sources[row.source].kind == "company"
        assert row.name == CARDS[row.source]["publisher"]
        assert row.website == sources[row.source].url == CARDS[row.source]["url"]
        assert CARDS[row.source]["countries"] == [row.country]
        assert row.status == "listed"
        assert row.role == ("manufacturer" if row.source in {RAC, "precision:in-raimac", "precision:in-parikh"}
                            else "unknown")
        assert len(row.products) == int(row.scope == "product")
        assert "@" not in row.locator
        if row.reference:
            assert row.reference in row.locator


def test_assembled_pet_product_is_one_search_result(find):
    result = find("50 mL airless PET bottle with pump")
    assert [lead["name"] for lead in result["leads"]] == ["Reachem"]
    lead = result["leads"][0]
    [item] = lead["matches"]
    assert item["reference"] == "FRA01010001"
    assert item["product"] == "50ml transparent airless PET bottle with dispensing pump and white cap"
    assert item["status"] == "stated"
    assert item["key"] == "bottle"
    assert lead["identity"] == "unconfirmed"
    assert not lead["origin_confirmed"] and not lead["can_contact"]
    assert "size 50cc · variation 37106" in lead["sources"][0]["locator"]
    assert not find("50 mL dispensing pump", "CL")["leads"]
    assert not find("white cap", "CL")["leads"]
    assert not find("50 mL airless PET bottle with pump", "CL", True)["leads"]


@pytest.mark.parametrize("size,code", [(30, "FRA01010000"), (50, "FRA01010001"), (120, "FRA01010002")])
def test_size_selects_one_reference(find, size, code):
    [lead] = find(f"{size} ml airless PET bottle with pump", "CL")["leads"]
    assert lead["matches"][0]["reference"] == code


def test_material_is_attached_to_the_bottle(find):
    petg = find("50 mL airless PETG bottle with pump")["leads"]
    assert len(petg) == 1
    assert petg[0]["matches"][0]["reference"] == "P000CMGD"
    assert "PETG" in petg[0]["matches"][0]["product"]
    pp = find("50 mL airless PP bottle with pump")["leads"]
    assert {(p["name"], p["band"]) for p in pp} == {
        ("LUXEPACK KOREA Co., Ltd.", "stated"), ("DOOCO Co., Ltd.", "partial")
    }
    assert "pump" in next(p for p in pp if "DOOCO" in p["name"])["matches"][0]["unconfirmed"]


def test_no_unsupported_section_temper_or_valve_size(packaged, find):
    _, rows = packaged
    curtain = [r for r in rows if "Curtain Wall Series" in r.locator or (r.source == RAC and r.reference)]
    assert len(curtain) == 12
    assert all("6063" not in r.products[0] and "T6" not in r.products[0] for r in curtain)
    section = next(r for r in curtain if r.reference == "2373")
    assert "100 x 50 mm wall thickness 2.00 mm" in section.products[0]
    ae = find("6063 T6 mill finish architectural aluminium extrusion profiles for curtain walls", "AE")
    assert ae["leads"] and all(r["band"] == "partial" for r in ae["leads"])
    valve = find("DN80 valve body casting", "IN")
    assert valve["leads"] and all(r["band"] == "partial" for r in valve["leads"])
    assert all("dn80" in r["matches"][0]["unconfirmed"] for r in valve["leads"])


def _variant(size, code, variant, **changes):
    data = dict(attributes={"attribute_tamano": f"{size}cc"}, sku=code, variation_id=variant,
                variation_is_active=True, variation_is_visible=True, is_virtual=False,
                is_downloadable=False, is_purchasable=True, is_in_stock=True)
    return {**data, **changes}


def _page(variant, details="", extra=""):
    url = CARDS[CL]["url"]
    value = escape(json.dumps([_variant(25, "FRA00000251", 251), variant]))
    return f"""<html><head><link rel="canonical" href="{url}">
      <meta property="og:updated_time" content="2026-11-14T11:22:00+00:00"></head><body>
      <div id="product-37104"><h1>Frasco Airless Transparente Diferentes Tamaños</h1>
      <div class="woocommerce-Tabs-panel--description">El frasco airless transparente
      Capacidades disponibles: 25cc y 65cc. Material: PET transparente de alta calidad
      Tecnología airless: Bomba dispensadora: Precisa y de fácil uso Base y tapa: En color blanco {details}</div>
      <form action="{url}" data-product_id="37104" data-product_variations="{value}">
      <select name="attribute_tamano"><option value="25cc">25cc</option>
      <option value="65cc">65cc</option></select></form>{extra}</div></body></html>""".encode()


def test_new_variant_is_extracted_and_invisible_variant_is_omitted():
    changed = _variant(65, "FRA99000017", 99916, display_price=1811, image={"url": "https://example.invalid/"})
    rows = parse(CL, _page(changed))
    assert [r["reference"] for r in rows] == ["FRA00000251", "FRA99000017"]
    assert rows[1]["products"][0].startswith("65ml ")
    assert rows[1]["published"] == "2026-11-14"
    assert "1811" not in json.dumps(rows) and "example.invalid" not in json.dumps(rows)
    for flag in ("variation_is_active", "variation_is_visible", "is_purchasable", "is_in_stock"):
        assert len(parse(CL, _page({**changed, flag: False}))) == 1


@pytest.mark.parametrize("changes", [
    {"variation_id": 251}, {"sku": "FRA00000251"}, {"sku": ""}, {"sku": "FRA <invalid>"},
    {"attributes": {"attribute_tamano": "25cc"}}, {"attributes": {"attribute_tamano": "85cc"}},
    {"attributes": {"attribute_tamano": "65cc", "attribute_color": "red"}},
])
def test_variant_mapping_must_be_unambiguous(changes):
    variant = {**_variant(65, "FRA99000017", 99916), **changes}
    with pytest.raises(ValueError):
        parse(CL, _page(variant))


@pytest.mark.parametrize("extra", ["Sin bomba", "Material: PP", "Bomba opcional", "tapa por separado", "PETG"])
def test_conflicting_or_separate_components_are_not_an_assembly(extra):
    with pytest.raises(ValueError):
        parse(CL, _page(_variant(65, "FRA99000017", 99916), extra))


def test_assembly_requires_visible_material_and_correct_size_label():
    raw = _page(_variant(65, "FRA99000017", 99916))
    cases = (
        (b"PET transparente", b"PETG transparente"),
        (b"Bomba dispensadora:", b"<script>Bomba dispensadora:</script>"),
        (b"Bomba dispensadora:", b"<span style='display:none'>Bomba dispensadora:</span>"),
        (b"65cc</option>", b"50cc</option>"),
        (b"data-product_id=\"37104\"", b"data-product_id=\"37105\""),
        (b"FRA99000017", b"INVALID"),
        (b"action=\"https:", b"action=\"http:"),
        (b"2026-11-14T11:22:00+00:00", b"2026-11-14T11:22:00"),
    )
    for before, after in cases:
        assert before in raw
        with pytest.raises(ValueError):
            parse(CL, raw.replace(before, after))


def test_luxe_table_keeps_product_family_and_material_bindings():
    raw = b"""<html><body>LUXEPACK KOREA Co., Ltd. Incheon, Korea
      <div class="xans-product-detaildesign"><table>
      <tr><th>Product</th><td>Airless example</td></tr>
      <tr><th>Product Code</th><td>P000NEW1</td></tr>
      <tr><th>Material</th><td>Bottle : PET-G / Pump : PP / Overcap : PP</td></tr>
      <tr><th>Capacity(ml)</th><td>45,62ml</td></tr>
      <tr><th>Dimensions</th><td>45ml - D : 30mm / H : 91mm 62ml - D : 34mm / H : 111mm</td></tr>
      </table></div></body></html>"""
    short, tall = parse(LUXE, raw)
    assert short["reference"] == tall["reference"] == "P000NEW1"
    assert tall["products"] == ["62ml PETG airless bottle with pump"]
    assert "D 34mm × H 111mm" in tall["locator"]
    assert "H 91mm" in short["locator"]
    with pytest.raises(ValueError):
        parse(LUXE, raw.replace(b"62ml - D", b"63ml - D"))
    with pytest.raises(ValueError):
        parse(LUXE, raw.replace(b"Bottle : PET-G", b"Pump : PET-G"))


def test_new_section_specification_is_separate_from_finish_options():
    page = b"""<html><head><meta property="og:updated_time" content="2026-09-07T01:00:00Z"></head>
      <body>RAC Extrusions Limited Sampla, Haryana
      <div class="woocommerce-Tabs-panel--description">
      RAC Extrusions makes the aluminium sections behind a structural glazing facade
      We press them in 6063 alloy <h3>What RAC supplies</h3>
      <table><tr><th>Item</th><th>RAC supply</th></tr>
      <tr><td>Alloy</td><td>6063</td></tr>
      <tr><td>Temper</td><td>T6 to your specification T6 solution treated and artificially aged</td></tr>
      <tr><td>Finish</td><td>Mill finish</td></tr></table>
      <h3>Curtain wall sections, from the 2026 catalogue</h3>
      <table><tr><th>Section</th><th>Depth and width</th><th>Wall</th><th>Weight</th></tr>
      <tr><td>9003</td><td>92 x 47 mm</td><td>1.63 mm</td><td>1.20 kg</td></tr>
      </table></div></body></html>"""
    options, section = parse(RAC, page)
    assert "6063" in options["products"][0] and "reference" not in options
    assert section["reference"] == "9003" and "6063" not in section["products"][0]
    assert "92 x 47 mm wall thickness 1.63 mm" in section["products"][0]
    with pytest.raises(ValueError):
        parse(RAC, page.replace(b"2026 catalogue", b"2025 catalogue"))
    with pytest.raises(ValueError):
        parse(RAC, page.replace(b"1.63 mm", b"1.63 cm"))


def test_dropdown_and_hidden_content_do_not_promote_product_variants():
    raw = b"""<html><head><title>Aluminium Profile &amp; Extrusion Supplier in UAE | 6063-T6
      Dinco Trading LLC</title></head>
      <body><h1>Aluminium Sections &amp; Profiles</h1>
      at our warehouses in the UAE Dubai Industrial City
      <p hidden>6082-T6 extrusions</p><select><option>7075-T6</option></select></body></html>"""
    [row] = parse("precision:ae-dinco", raw)
    assert row["products"] == ["6063 T6 aluminium extrusion profiles"]
    with pytest.raises(ValueError):
        parse("precision:ae-dinco", raw.replace(b"6063", b"6082"))


def test_unknown_offline_or_unbounded_source_rejected():
    for sid, raw in (("precision:unknown", b"<html></html>"), (CL, b"Access denied"),
                     (LUXE, b"x" * 2_000_001), (RAC, b"")):
        with pytest.raises(ValueError):
            parse(sid, raw)


def test_replay_rejects_changed_response_before_parsing(tmp_path):
    fake = "0" * 64
    receipts = {key: {"url": spec["url"], "checked": "2026-12-30", "sha256": fake}
                for key, spec in CARDS.items()}
    (tmp_path / "receipts.json").write_text(json.dumps(receipts))
    (tmp_path / "index.json").write_text(json.dumps({fake: fake}))
    (tmp_path / fake).write_bytes(b"other response")
    with pytest.raises(ValueError, match="digest mismatch"):
        collect(tmp_path)
