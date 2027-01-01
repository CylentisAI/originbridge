"""Offline checks for the west, Central Asian and African public supplier sources."""
from datetime import date
import gzip
from hashlib import sha256
import json
import socket

import pytest

from cepa.discovery.contracts import dataset
from cepa.discovery.index import Book
from cepa.discovery.search import Need, run
from tools.discovery.west import feeds, parse
from tools.discovery.west_terms import directory_title, english_items, food_items, industrial_items, spanish_items
from tools.discovery.west_verify import PACKAGE, _read_capture

DAY = date(2026, 12, 30)
EXAMPLES = {
    "CL": "plastic caps", "JO": "EPDM gasket", "RS": "copper wire",
    "MU": "PET preforms", "CR": "aluminium profiles", "GE": "PET resin",
    "AZ": "copper winding wire", "UA": "valve body casting", "CD": "corrugated cartons",
    "AM": "PET preforms", "BY": "PET preforms", "KZ": "6063 aluminium profiles",
    "KG": "PET preforms", "RU": "sunflower oil",
}


@pytest.fixture(scope="module")
def evidence():
    with gzip.open(PACKAGE, "rt", encoding="utf-8") as handle:
        return dataset(json.load(handle), prefix="west")


@pytest.fixture(scope="module")
def book(evidence):
    sources, records = evidence
    return Book(sources=sources, records=records)


def test_data_and_dynamic_feeds_agree(evidence):
    sources, records = evidence
    manifest = list(feeds())
    feeds_by_id = {f["id"]: f for f in manifest}
    assert len(manifest) == len(feeds_by_id)
    assert sources.keys() == feeds_by_id.keys() == {r.source for r in records}
    assert {r.country for r in records} == EXAMPLES.keys()
    for key, source in sources.items():
        spec = feeds_by_id[key]
        assert {k: v for k, v in spec.items() if k != "countries"} == source.model_dump(
            exclude_none=True, exclude={"checked", "sha256"})
    for row in records:
        assert row.country in feeds_by_id[row.source]["countries"]
        assert row.status == "listed"
        assert not row.hs  # No HS code inferred from search filters or a website.


@pytest.mark.parametrize(("market", "item"), sorted(EXAMPLES.items()))
def test_suppliers_have_market_specific_product_evidence(book, market, item):
    result = run(Need(item, location=market), book=book, on=DAY)
    assert result["count"] and result["parts"][0]["stated"] > 0
    assert not any(result["controls"].values())
    for firm in result["leads"]:
        assert firm["country"] == market
        assert not firm["origin_confirmed"] and not firm["can_contact"]
        assert any(e["scope"] == "product" and e["freshness"] == "current" for e in firm["sources"])


def test_preforms_resin_and_containers_are_distinct(book):
    for part, market in (("PET preforms", "GE"), ("PET bottles", "KG"), ("PET resin", "KG")):
        result = run(Need(part, location=market), book=book, on=DAY)
        assert not result["count"] and not result["basket"]["suggestions"]
    result = run(Need("6063-T6 aluminium profiles", location="KZ"), book=book, on=DAY)
    assert result["count"] and not result["parts"][0]["stated"]
    assert result["leads"][0]["matches"][0]["unconfirmed"]


@pytest.mark.parametrize(("query", "market"), [
    ("Coffee", "CR"), ("Honey", "CR"), ("Wire", "CR"), ("Paint", "MU"),
])
def test_ingredients_tools_and_end_uses_are_not_supply_offers(book, query, market):
    result = run(Need(query, location=market), book=book, on=DAY)
    for firm in result["leads"]:
        for item in firm["matches"]:
            assert not any(word in item["product"].casefold() for word in (
                "scrub", "porter", "lotion", "dryer", "system", "equipment", "melon", "ducts", "cans"))


@pytest.mark.parametrize("market,english,arabic", [
    ("KZ", "aluminium profiles", "مقاطع ألمنيوم"),
    ("CL", "plastic caps", "أغطية بلاستيكية"),
    ("GE", "copper cables", "كابلات نحاسية"),
    ("CD", "coffee", "قهوة"),
    ("JO", "rubber gasket", "حشية مطاطية"),
])
def test_component_identity_survives_arabic_search(book, market, english, arabic):
    def ids(text):
        answer = run(Need(text, location=market), book=book, on=DAY)
        return {lead["id"] for lead in answer["leads"] if lead["band"] == "stated"}

    en, ar = ids(english), ids(arabic)
    assert en == ar and en


def test_profile_claims_do_not_grant_manufacturer_or_origin_status(book):
    assert run(Need("olive oil", location="JO"), book=book, on=DAY)["count"]
    assert not run(Need("olive oil", location="JO", manufacturer_only=True), book=book, on=DAY)["count"]
    later = run(Need("PET preforms", location="KG"), book=book, on=date(2028, 1, 1))
    assert later["hold_count"] and not later["count"]
    assert not any(later["controls"].values())


def test_aged_sources_are_not_renewed_by_a_fresh_download(evidence):
    sources, records = evidence
    historic = [row for row in records if row.source.startswith("west:catf-")]
    assert historic and all(row.scope == "sector" for row in historic)
    assert all(row.freshness(sources[row.source], DAY) == "stale" for row in historic)
    assert all(row.scope == "sector" for row in records if row.source.startswith("west:by-"))


def test_public_listing_can_discover_new_suppliers_without_a_curated_name(monkeypatch):
    monkeypatch.setattr(socket, "getaddrinfo", lambda *args: pytest.fail("No network in a feed parser"))
    page = b"""
      <script><article class="tease-product" id="tease-1"></article></script>
      <article class="tease-product" id="tease-3">
        <a class="tease-section-vendor" href="https://example.org/page"><p>Example Mill Ltd.</p></a>
        <h4 class="tease-title">Corrugated cardboard boxes</h4>
        <div>Example personal contact info and unrelated printer inks</div>
      </article>
      <article class="tease-product" id="tease-5">
        <a class="tease-section-vendor"><p>Individual seller</p></a>
        <h4 class="tease-title">Cardboard</h4>
      </article>
    """
    items = parse("west:cr-specialized-industries-1", page)
    assert items == [dict(name="Example Mill Ltd.", country="CR", role="exporter",
                          products=["Corrugated cardboard boxes"], source="west:cr-specialized-industries-1",
                          locator="Product 3", scope="product", status="listed")]


@pytest.mark.parametrize("code,place", [("kz", "Казахстане"), ("by", "Беларуси")])
def test_factory_directory_requires_specific_producer_evidence(code, place):
    header = f"<title>Производители в {place}</title>"

    def card(name, role, summary):
        return f"""<div class="item-factory"><div class="desc-factory">
        <div class="tit-factory"><a href="/producers/example">{name}</a></div>
        <div class="manuf">{role}</div><p>{summary}</p>
        <div class="manuf">Производство труб и кабелей</div></div></div>"""

    html = header + "".join((
        card("ТОО Пример", "Производитель", "Завод по производству оптических кабелей для сетей связи."),
        card("Example LLC", "Производитель", "Компания выпускает силовой и контрольный кабель."),
        card("ИП Пример", "Производитель", "Производитель кабельной продукции."),
        card("Компания Пример", "Поставщик", "Производитель кабельной продукции."),
        card("Example Ltd", "Производитель", "Производство оборудования для выпуска кабелей."),
        card("Новый продавец", "Производитель", "Продукция представлена ООО Другой поставщик."),
        card("Example Inc", "Производитель", "Больше не выпускает кабельную продукцию."),
        card("Example JSC", "Производитель", "Изготовление экранов для профилей ПВХ."),
        card("Historical LLC", "Производитель", "История завода началась в 1947 году с производства кабелей."),
        card("Proposal LLC", "Производитель", "Изначально планировалось наладить производство кабелей."),
    ))
    key = f"west:factory-{code}-cables"
    items = parse(key, html.encode())
    assert [(i["country"], i["name"], i["products"]) for i in items] == [
        (code.upper(), "ТОО Пример", ["Fibre optic cables"]),
        (code.upper(), "Example LLC", ["Power cables", "Control cables"]),
    ]
    with pytest.raises(ValueError):
        parse(key, html.replace(place, "Elsewhere").encode())


@pytest.mark.parametrize("country,product", [
    ("KZ", "Power cables"), ("BY", "Fibre optic cables"), ("BY", "Shut-off control valves"),
    ("KZ", "Steel pipes"), ("BY", "Polyethylene bags"), ("KZ", "Polyethylene shrink film"),
])
def test_new_factory_directories_surface_real_products(book, country, product):
    report = run(Need(product, location=country, manufacturer_only=True), book=book, on=DAY)
    assert any(
        match["source_id"].startswith("west:factory-") and match["status"] == "stated"
        for lead in report["leads"] for match in lead["matches"]
    )


def test_georgian_free_text_and_url_slug_cannot_replace_an_item():
    def card(title):
        return f"""<a class="wrap" href="/products/opaque-private-slug">
        <h1>{title}</h1><div class="produced"><small>Produced by</small>
        <div>Example Foods LLC</div></div></a>"""
    content = card("მაგალითი ტექსტი") + card("Shelled walnuts") + card("გარჩეული მზესუმზირა 60 გრ")
    items = parse("west:ge-48", content.encode())
    assert [i["products"] for i in items] == [["Shelled walnuts"], ["Shelled sunflower seeds"]]
    assert all("opaque-private-slug" not in item["locator"] for item in items)


def test_free_zone_production_field_takes_precedence_over_category():
    page = b"""
        <div class="wpbdp-listing-87 wpbdp-listing-excerpt">
            <div class="listing-title"><a>Example Converter LLC</a></div>
            <div>Category: bottles, valves, gaskets</div>
            <div class="wpbdp-field-excerpt"><div class="value">PET preforms, caps</div></div>
        </div>
    """
    [item] = parse("west:kg-sez-plastic-products", page)
    assert item["country"] == "KG"
    assert item["role"] == "manufacturer"
    assert item["products"] == ["PET preforms", "caps"]
    with pytest.raises(ValueError):
        parse("west:kg-sez-plastic-products", page.replace(b"wpbdp-field-excerpt", b"other"))


def test_catalogue_scope_market_filter_and_truncation():
    listing = {
        "id": 5, "companyName": "Sample Manufacturing LLC", "country": {"code": "UA"},
        "directionTypeId": 1, "exportProfileProducts": [
            {"exportProduct": {"translations": [{"title": "Cabinet hinges", "locale": "en"}]}}],
    }

    def read(count, data):
        return parse("west:ua-products", json.dumps(dict(count=count, data=data)).encode())

    [row] = read(2, [listing, dict(listing, country={"code": "GE"})])
    assert row["products"] == ["Cabinet hinges"]
    assert row["country"] == "UA"
    with pytest.raises(ValueError):
        read(2, [listing])
    with pytest.raises(ValueError):
        read(1, [dict(listing, directionTypeId=2)])


def test_unsupported_source_wrong_page_changed_or_withdrawn_claims():
    page = b"cPack in Kinshasa, DR Congo. Manufacturing corrugated cartons."
    [row] = parse("west:site-cdp", page)
    assert row["products"] == ["Corrugated cartons"]
    for body in (b"", b"<html>Access denied</html>", page.replace(b"DR Congo", b"Elsewhere"),
                 page.replace(b"cartons", b"other packaging"), page + b" Production discontinued.",
                 b"<script>" + page + b"</script><p>Page unavailable</p>"):
        with pytest.raises(ValueError):
            parse("west:site-cdp", body)
    with pytest.raises(ValueError):
        parse("west:unrecognised-source", page)


def test_context_sensitive_product_extraction():
    assert english_items("Manufacture of electrical cables. Import of copper rods.") == ["Electrical cables"]
    assert english_items("Manufacture of cans for packing paint.") == ["Cans"]
    assert spanish_items("Recolección y valorización de envases y embalajes") == []
    assert spanish_items("Tintas de impresión para envases flexibles") == ["Printing inks"]
    assert industrial_items("blanks for PET preform plastic bottles") == ["PET preforms"]
    assert directory_title("Coffee and Coconut body Scrub") == ["Body scrub"]
    assert food_items("Natural potato crisps, Flavours: 1. salt, 2. cheese") == ["Natural potato crisps"]
    assert food_items("Dried berries:, Strawberry, Blackberry")[1:] == ["Dried Strawberry", "Dried Blackberry"]


def test_capture_verification_rejects_a_changed_file_or_outside_path(tmp_path):
    folder = tmp_path / "evidence"
    folder.mkdir()
    payload = b"<html>public evidence</html>"
    digest = sha256(payload).hexdigest()
    file = folder / "evidence.bin"
    file.write_bytes(payload)
    index = {digest: file.name}
    assert _read_capture(folder, index, digest) == payload
    file.write_bytes(b"changed")
    with pytest.raises(ValueError):
        _read_capture(folder, index, digest)
    (tmp_path / "other.bin").write_bytes(payload)
    with pytest.raises(ValueError):
        _read_capture(folder, {digest: "../other.bin"}, digest)
