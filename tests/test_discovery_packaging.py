"""Product matching and local catalogue integrity. No network or optional credentials."""
from __future__ import annotations

from collections import Counter
from datetime import date
import json
from pathlib import Path

import pytest

from cepa.discovery import contracts
from cepa.discovery.parts import split_parts
from cepa.discovery.screening import Screen
from cepa.discovery.search import Book, Need, run
from tools.discovery import packs


DATA = Path(contracts.__file__).resolve().parents[1] / "data" / "discovery"
FILE = DATA / "packaging.json"

CARDS = {spec["id"]: spec for spec in packs.feeds()}
AIRLESS = "packaging:vn-vnp-f002"
PUMPS = "packaging:vn-vnp-lotion-1"
BOSTON = "packaging:id-jay-boston"
MINI = "packaging:my-aa-mini"
GIL = "packaging:il-gil-pet"


@pytest.fixture(scope="module")
def packaged():
    return contracts.dataset(json.loads(FILE.read_bytes()), prefix="packaging")


@pytest.fixture(scope="module")
def find(packaged):
    sources, records = packaged
    screen = Screen.load(json.loads((DATA / "un-entities.json").read_bytes()))
    book = Book(sources=sources, records=records, screen=screen)

    def search(query, loc="", maker=False):
        return run(Need(query, location=loc, manufacturer_only=maker), book=book, on=date(2026, 12, 30))

    return search


def test_every_listing_has_a_bound_source(packaged):
    sources, records = packaged
    assert set(CARDS) == {r.source for r in records} == set(sources)
    assert len(CARDS) == len({s.sha256 for s in sources.values()}) == 23
    assert Counter(r.scope for r in records) == {"identity": 2, "product": 137}
    assert sum(bool(r.reference) for r in records) == 127
    assert len({r.name for r in records}) == 7
    assert {r.country for r in records} == {"ID", "VN", "MY", "IL", "NZ"}
    for row in records:
        source, card = sources[row.source], CARDS[row.source]
        assert card["countries"] == [row.country]
        assert row.name == source.publisher == card["publisher"]
        assert row.website == source.url == card["url"]
        assert row.status == "listed" and source.kind == "company"
        assert not row.hs and not row.registration
        assert "@" not in row.locator
        if row.reference:
            assert row.reference in row.locator
        if row.name in {"Comag", "Flexicon"}:
            assert row.role == "unknown"
        for claim in row.products:
            [part] = split_parts(claim)
            assert part.head in {"closure", "bottle", "pump"}


@pytest.mark.parametrize("location,query,ref", [
    ("NZ", "50ml PET bottle 20/410", "A051400100"),
    ("NZ", "50ml PET bottle 24/410", "A051400200"),
    ("NZ", "PP ribbed flip top cap 24/410", "Cp24410FtpRib"),
    ("NZ", "50ml LDPE bottle 20/415", "Bt0050"),
    ("MY", "40ml HDPE bottle with screw cap", "SR40"),
    ("MY", "50ml LDPE miniature bottle", "WS50PE"),
    ("VN", "24/410 flip top cap", "F186"),
    ("VN", "20/415 disc top cap", "F179"),
    ("VN", "38/410 press lotion pump", "F170"),
    ("ID", "50ml clear PET cosmetic bottle neck 24mm", "9B31701CT0"),
    ("ID", "50ml Boston round PET bottle", "CAT-P25-03"),
    ("IL", "250ml PET cosmetic bottle 24/410", "0150-0250-24"),
    ("IL", "300ml LDPE cosmetic bottle 28/410", "0250-0300-28"),
])
def test_component_selects_the_corresponding_code(find, location, query, ref):
    leads = find(query, location)["leads"]
    [lead] = [l for l in leads if l["band"] == "stated"]
    assert lead["matches"][0]["reference"] == ref
    assert lead["sources"][0]["reference"] == ref
    assert not lead["origin_confirmed"] and not lead["can_contact"]


def test_mixed_request_does_not_promote_an_unverified_kit(find):
    single = find("50 mL airless PET bottle with pump")
    assert single["leads"] and all(l["band"] == "partial" for l in single["leads"])
    for lead in single["leads"]:
        assert {"pump", "airless"} <= set(lead["matches"][0]["unconfirmed"])
    result = find("50ml Airless PET Bottles, Lotion Pumps & Outer Closures")
    assert all(l["missing_parts"] for l in result["leads"])
    vn = next(l for l in result["leads"] if l["country"] == "VN")
    items = {m["key"]: m for m in vn["matches"]}
    assert items["pump"]["status"] == "stated"
    assert items["bottle"]["status"] == "hold"
    assert "polypropylene" in items["bottle"]["conflicts"]


def test_neck_and_capacity_separation(find):
    [bottle] = find("50ml PET bottle 24/410", "ID")["leads"]
    assert "24/410" in bottle["matches"][0]["unconfirmed"]
    assert not find("50ml PET bottle", "NZ", True)["leads"]
    assert not find("screw cap", "MY")["leads"]
    cap = find("PP outer closure", "IL")["leads"][0]["matches"][0]
    assert "for 250ml cosmetic bottle" in cap["product"]


def _page(sid, inner):
    url = CARDS[sid]["url"]
    return f'<html><head><link rel="canonical" href="{url}"></head><body>{inner}</body></html>'.encode()


def _vietnam(sid, card):
    return _page(sid, f"""custom plastic manufacturing for the cosmetics
      Factory Vietnam Plastics Joint Stock Company Ho Chi Minh City, Vietnam {card}""")


def _pump(model="F999", size="Ø24/410 | Ø28/410"):
    url = "https://nhuavietnam.com.vn/product/" + model.lower() + "-lotion-pump/"
    return f"""<div class="box-text box-text-products">
      <p class="product-cat">Lotion pumps</p><p class="product-title"><a href="{url}">{model} Lotion pump</a></p>
      <p class="nvn-pc-m">{size} · 1.50–1.80 ml</p><a class="nvn-pc-more" href="{url}">Details</a>
      </div>"""


def test_new_model_keeps_each_thread_separate_and_dose_out_of_volume():
    [row] = packs.parse(PUMPS, _vietnam(PUMPS, _pump()))
    assert row["reference"] == "F999"
    assert row["products"] == ["24/410 lotion pump", "28/410 lotion pump"]
    assert "1.50–1.80 ml" in row["locator"]


@pytest.mark.parametrize("card", [
    _pump() + _pump(), _pump(size="Ø24/410 | Ø24/410"), _pump(size="Ø24/410 | Ø28/999"),
    _pump().replace("f999-lotion", "f998-lotion", 1), _pump().replace("Lotion pumps", "Caps"),
    _pump().replace('<p class="nvn-pc-m">', '<p hidden class="nvn-pc-m">'),
    _pump().replace("1.50–1.80", "No dose supplied"),
])
def test_incoherent_or_invisible_pump_cards_are_rejected(card):
    with pytest.raises(ValueError):
        packs.parse(PUMPS, _vietnam(PUMPS, card))


def _airless():
    return _vietnam(AIRLESS, """<h1>F002 Airless cosmetic bottle</h1>
      Manufactured in the Vietnam Plastics factory <span class="sku">F002</span>
      <div id="tab-description"><ul><li>Type: Airless cosmetic bottle</li>
      <li>Output per stroke: 0.25 ml</li><li>Material: PP</li><li>Diameter: 31 mm</li></ul>
      <table><tr><th>Capacity</th><th>Height</th><th>Print height</th></tr>
      <tr><td>60 ml</td><td>151 mm</td><td>69 mm</td></tr></table></div>
      <table class="woocommerce-product-attributes">
      <tr><td>Material</td><td>PP</td></tr>
      <tr><td>Output per stroke</td><td>0.25 ml</td></tr></table>""")


def test_airless_table_uses_capacity_without_inferring_pump_or_bottle_resin():
    raw = _airless()
    [row] = packs.parse(AIRLESS, raw)
    assert row["products"] == ["60ml PP airless cosmetic bottle"]
    assert row["reference"] == "F002" and "151 mm" in row["locator"]
    for old, changed in [(b">PP</td>", b">PET</td>"), (b">F002</span>", b">F003</span>"),
                         (b"69 mm", b"690 mm"), (b"<li>Material: PP", b"<li>Material: AS+PP")]:
        with pytest.raises(ValueError):
            packs.parse(AIRLESS, raw.replace(old, changed))


def test_neck_diameter_does_not_add_threads_or_closure():
    raw = _page(BOSTON, """PT Jayatama Selaras PET, HDPE, and PP plastic packaging manufacturing
      <h1>Boston Round 50Ml</h1><p>Product ID: CAT-P25-03</p><dl>
      <div><dt>Material</dt><dd>PET</dd></div><div><dt>Volume</dt><dd>50 ML</dd></div>
      <div><dt>Neck size</dt><dd>D24 mm</dd></div><div><dt>Application</dt><dd>Cosmetics</dd></div>
      <div><dt>Dimensions</dt><dd>123 mm x diameter 41 mm</dd></div>
      <div><dt>Matching closure</dt><dd>Available on request</dd></div></dl>""")
    [item] = packs.parse(BOSTON, raw)
    assert item["products"] == ["50ml Boston round PET cosmetic bottle neck 24mm"]
    assert "123mm" in item["locator"] and "closure on request" in item["locator"]
    with pytest.raises(ValueError):
        packs.parse(BOSTON, raw.replace(b"D24 mm", b"D28 mm"))


def test_gil_card_conflicting_material_or_code_is_rejected():
    labels = ["Capacity", "Neck Finish", "Height", "Body Diameter", "Material"]
    values = ["125 ml", "24-410", "120 mm", "48 mm", "PET"]
    table = "".join(f'<div class="col labels">{key}</div>' for key in labels)
    table += "".join(f'<div class="col properties">{item}</div>' for item in values)
    raw = _page(GIL, f"""Gil Pack producers of pharma plastic bottles &amp; caps
      <h1>PET Bottles for Cosmetics</h1><div class="box-products-by-cat">
      <a class="product-link"><div class="code">0120-0125-24</div>{table}</a></div>""")
    [item] = packs.parse(GIL, raw)
    assert item["products"] == ["125ml PET cosmetic bottle 24/410"]
    for old, changed in [(b">PET</div>", b">HDPE</div>"), (b"125 ml", b"120 ml"), (b"24-410", b"28-410")]:
        with pytest.raises(ValueError):
            packs.parse(GIL, raw.replace(old, changed))


def test_malaysian_model_preserves_separate_material_options():
    card = '<li class="group"><div class="mt-4"><p>UF25</p><p>Bottle with Screw Cap</p><p>{} · 25ml</p></div></li>'
    raw = _page(MINI, """A&amp;A Plastic Industries Sdn. Bhd. blow-moulding bottles and containers in
          Cheras, Selangor across Malaysia <h1>Miniature Bottles</h1>""" + card.format("HDPE") + card.format("PVC"))
    left, right = packs.parse(MINI, raw)
    assert left["reference"] == right["reference"] == "UF25"
    assert left["products"] == ["25ml HDPE bottle with screw cap"]
    assert right["products"] == ["25ml PVC bottle with screw cap"]
    with pytest.raises(ValueError):
        packs.parse(MINI, raw.replace(b"PVC", b"HDPE"))


def test_nz_filter_does_not_treat_flip_and_disc_as_interchangeable():
    listing = "packaging:nz-els"
    rows = packs.parse(listing, _page(listing, """ELS Plastics 2018 Ltd Made in New Zealand
         Tamper Evident and Disc top standard cap sizes for plastic jars and bottles
         <h2>24-410 or 28-410 flip top / disc top</h2>"""))
    assert [r["products"] for r in rows] == [["24/410 bottle closure"], ["28/410 bottle closure"]]


def test_source_integrity_bounds():
    for sid, body in [("packaging:unknown", _airless()), (PUMPS, _airless()),
                      (AIRLESS, b"Access denied"), (MINI, b"Z" * 2_000_001)]:
        with pytest.raises(ValueError):
            packs.parse(sid, body)
