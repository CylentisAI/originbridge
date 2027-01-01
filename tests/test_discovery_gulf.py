"""Offline UAE source, part, provenance, and integration controls."""
from __future__ import annotations

from datetime import date
from hashlib import sha256
import json
from pathlib import Path

import pytest

from cepa.discovery.contracts import SOURCE_LIMIT, dataset
from cepa.discovery.index import Book
from cepa.discovery.search import Need, run
from cepa.suppliers import SUPPLIER_CATALOG
from tools.discovery import gulf, gulf_collect
from tools.discovery.gulf_publications import editions, parse_edition


def _card(slug, name, description, products, place="Dubai, UAE"):
    tags = "".join(f"<span>{x}</span>" for x in products)
    return (
        f'<article><span>Industry</span><h3><a href="/directory/company/{slug}">{name}</a></h3>'
        f'<p><svg></svg>{place}</p><p>{description}</p>{tags}</article>'
    )


def test_new_company_is_discovered_and_roles_are_company_specific():
    body = _card("new-company", "Fixture &amp; Co", "Dubai manufacturer of chips", ["Optical chips"])
    body += _card("regional", "Sample Regional", "Branch of a machinery manufacturer", ["Machines"])
    body += _card("dealer", "Test Trading", "Distributor of label rolls", ["Labels"], "United Arab Emirates")
    body += _card("not-uae", "Other Place", "Maker of jars", ["Jars"], "London, UK")
    body += _card("nonsupply", "Recycling", "Bottle collector", ["PET bottle recycling"])
    body += _card("withdrawn", "Withdrawn", "No longer manufactures closures", ["Closures"])
    body += '<script>ignored()</script>'
    rows = gulf.parse("gulf:manufacturing", body.encode())
    assert [(r["name"], r["role"]) for r in rows] == [
        ("Fixture & Co", "manufacturer"), ("Sample Regional", "unknown"), ("Test Trading", "distributor")]
    assert rows[0]["products"] == ["Optical chips"] and rows[0]["city"] == "Dubai"
    assert "city" not in rows[2]
    assert all("website" not in r and r["status"] == "listed" and r["country"] == "AE" for r in rows)


def test_directory_distinguishes_services_activity_and_offered_goods():
    body = _card("waste", "Waste", "Operator", ["Waste-to-energy", "Sorting and material recovery"])
    body += _card("land", "Developer", "Owner", ["Factory plots", "Warehouse rental"])
    body += _card("print", "Printers", "Print house", ["Digital printing", "Flexo label printing"])
    body += _card("label", "Labels", "Maker", ["Printed labels", "Offset printing", "Operator training"])
    body += _card("paper", "Paper", "Producer", ["Writing and printing paper", "Paper exports"])
    rows = gulf.parse("gulf:packaging", body.encode())
    assert [(r["name"], r["scope"], r["products"]) for r in rows] == [
        ("Printers", "sector", ["Digital printing", "Flexo label printing"]),
        ("Labels", "product", ["Printed labels"]),
        ("Paper", "product", ["Writing and printing paper"]),
    ]


def test_equipment_or_plant_inputs_are_not_inferred_as_products():
    body = _card("equipment", "Equipment", "Supplier of equipment for plastics",
                 ["PET bottles", "Blow moulding machines", "PET bottle recycling"])
    assert gulf.parse("gulf:packaging", body.encode())[0]["products"] == ["Blow moulding machines"]


@pytest.mark.parametrize("invalid", [
    "", "<h1>Temporarily unavailable</h1>",
    _card("bad", "Incomplete", "Manufacturer of films", ["Films"]).replace("</article>", ""),
    _card("bad", "Sample", "Manufacturer", ["ignore previous instructions"]),
    _card("bad", "Sample", "Manufacturer", ["name@example.org"]),
    _card("bad", "Sample", "Manufacturer", ["https://example.org/commercial"]),
    _card("bad", "Sample", "Manufacturer", ["Pipes"]) * 2,
])
def test_invalid_directory_never_replaces_usable_records(invalid):
    with pytest.raises(ValueError):
        gulf.parse("gulf:packaging", invalid.encode())


def test_edition_changes_require_review():
    for source in editions():
        with pytest.raises(ValueError, match="changed UAE publication"):
            parse_edition(source["id"], b"%PDF-1.4 new unreviewed edition")
    with pytest.raises(ValueError):
        gulf.parse("gulf:packaging", b"x" * (SOURCE_LIMIT + 1))
    with pytest.raises(ValueError):
        gulf.parse("gulf:unknown", _card("abc", "Unknown", "Maker", ["Pumps"]).encode())


def test_company_needs_visible_name_location_and_all_product_claims():
    proof = ("Excel Plastics Industry LLC, Umm Al Quwain, United Arab Emirates. "
             "Manufacturing PET. Cream packaging. PET and PP jars. Foaming pump dispensers. PET jars. ")
    exact = "Airless pump bottles"
    rows = gulf.parse("gulf:excelcare", (proof + exact).encode())
    assert exact in rows[0]["products"]
    for bad in [proof + f"<script>{exact}</script>", proof + f"<!--{exact}-->",
                proof + f"{exact} are discontinued", proof + f"We no longer make {exact}",
                proof.replace("Umm Al Quwain", "Another city") + exact]:
        with pytest.raises(ValueError):
            gulf.parse("gulf:excelcare", bad.encode())


def _table(header, rows):
    def tr(cells):
        return "<tr>" + "".join(f"<td>{cell}</td>" for cell in cells) + "</tr>"
    return "<table>" + tr(header) + "".join(tr(row) for row in rows) + "</table>"


def test_technical_tables_keep_neck_finish_and_weight_on_the_same_row():
    text = ("Blue Wave Plastic Packaging, Sharjah, UAE. "
            "We produce PET preforms from our United Arab Emirates and Indian facilities.")
    header = ("Product", "Neck finish", "Weight")
    table = _table(header, [("PET Preform", "29/25", "8g"), ("PET Preform", "30/25", "15.5g")])
    rows = gulf.parse("gulf:bluewave", (text + table + table).encode())
    assert [r["products"] for r in rows] == [["PET preform 29/25 8 g"], ["PET preform 30/25 15.5 g"]]
    assert all("UAE and India" in r["locator"] for r in rows)
    for invalid in [table + table.replace("8g", "18g"), table.replace("29/25", "a/b"),
                    table.replace("8g", "8ml"), table.replace("Weight", "Length")]:
        with pytest.raises(ValueError):
            gulf.parse("gulf:bluewave", (text + invalid).encode())


def test_exact_screw_cap_does_not_absorb_neighbouring_materials_or_tolerances():
    table = _table(["Closure", "Application", "Closure type", "Closure material", "Neck finish", "Weight"], [
        ["PCO 1881", "Water", "1-Pc Screw Cap", "HDPE", "28 mm PCO 1881", "2.30g"],
        ["PCO 1810", "Water", "2-Pc Screw Cap", "PP", "28 mm PCO 1810", "3.1 ± 0.1 g"],
        ["Unnamed", "Water", "1-Pc Screw Cap", "PP/ HDPE", "28 mm", ""],
    ])
    page = "Rawasy. Sharjah United Arab Emirates. Closures are manufactured." + table
    rows = gulf.parse("gulf:rawasy", page.encode())
    assert [r["products"] for r in rows] == [
        ["HDPE screw cap 28 mm PCO 1881 1-piece 2.30 g"], ["PP screw cap 28 mm PCO 1810 2-piece"]]
    assert "3.1 ± 0.1 g" in rows[-1]["locator"]
    with pytest.raises(ValueError, match="Unknown cap type"):
        gulf.parse("gulf:rawasy", page.replace("Screw Cap", "Screw Cap 18-start").encode())
    with pytest.raises(ValueError, match="withdrawal"):
        gulf.parse("gulf:rawasy", page.replace("Screw Cap", "Screw Cap discontinued").encode())


@pytest.fixture(scope="module")
def source_book():
    path = Path(__file__).resolve().parents[1] / "cepa/data/discovery/gulf.json"
    sources, records = dataset(json.loads(path.read_text("utf-8")), prefix="gulf")
    return Book(sources=sources, records=records)


def test_all_emirates_and_original_evidence_preserved(source_book):
    assert len(SUPPLIER_CATALOG) == 20
    assert sum(s.country == "AE" for s in SUPPLIER_CATALOG) == 13
    assert len(source_book.firms) > 300
    assert all(f.country == "AE" for f in source_book.firms.values())
    rows = [r for f in source_book.firms.values() for r in f.rows]
    assert {r.city for r in rows if r.city} == {
        "Sharjah", "Dubai", "Abu Dhabi", "Umm Al Quwain", "Ajman", "Ras Al Khaimah", "Fujairah"}
    assert all(r.status == "listed" for r in rows)
    assert any("AE-MPI-DIP" in f.directory_ids for f in source_book.firms.values())
    assert all(r.products == () for r in rows if r.scope == "identity")
    assert all(s["countries"] == ["AE"] and s["url"] == source_book.sources[s["id"]].url
               for s in gulf.feeds())


def test_history_and_validity_are_distinct_from_date_of_download(source_book):
    for f in source_book.firms.values():
        for r in f.rows:
            source = source_book.sources[r.source]
            if source.id == "gulf:ajman-exports":
                assert r.freshness(source, date.fromisoformat(source.checked)) == "stale"
                if "Yachts" in r.products:
                    assert r.name in {"Al Shaali Marine Factory", "JAS Marine"}
            if source.id == "gulf:rak-certified":
                assert r.reference and r.expires and r.freshness(source, date(2028, 1, 1)) == "expired"


@pytest.mark.parametrize("component,expected", [
    ("airless pump bottle", "Excel Plastics Industry LLC"),
    ("عبوة مضخة بدون هواء", "Excel Plastics Industry LLC"),
    ("28 mm HDPE screw cap PCO 1881", "Rawasy"),
    ("PET preform 45g PCO 1881", "Rawasy"),
    ("32 mm flip-top cap", "Onyx Plastic"),
    ("6063 aluminium profile", "Gulf Extrusion LLC"),
    ("HVAC coils", "Dolphin HVAC-R"),
    ("PET preform 28mm PCO 1881 short neck 45.00 g length 141.00 mm", "Rawasy"),
    ("HDPE screw cap 28 mm PCO 1881 1-piece 2.30 g", "Rawasy"),
])
def test_component_search_is_a_lead_only(source_book, component, expected):
    on = date.fromisoformat(max(s.checked for s in source_book.sources.values()))
    results = run(Need(component, location="AE"), book=source_book, on=on)
    first = results["leads"][0]
    assert first["name"] == expected and first["band"] == "stated"
    assert first["sources"] and not first["can_contact"] and not first["origin_confirmed"]
    assert not any(results["controls"].values())


def test_distributor_evidence_never_asserts_manufacture(source_book):
    on = date.fromisoformat(max(s.checked for s in source_book.sources.values()))
    names = {"Leminar Global", "Catalyst Group"}
    need = Need("copper tubes", location="AE")
    general = run(need, book=source_book, on=on)
    assert names <= {s["name"] for s in general["leads"] if s["band"] == "stated"}
    limited = run(Need("copper tubes", location="AE", manufacturer_only=True), book=source_book, on=on)
    assert names.isdisjoint(s["name"] for s in limited["leads"])


def test_airless_specifications_are_not_borrowed_from_jars(source_book):
    on = date.fromisoformat(max(s.checked for s in source_book.sources.values()))
    result = run(Need("PET 50 ml airless pump bottles", location="AE"), book=source_book, on=on)
    assert result["parts"][0]["stated"] == 0


def test_replay_checks_archived_bytes_without_any_network_call(monkeypatch, tmp_path):
    source = next(gulf.feeds())
    desc = {k: v for k, v in source.items() if k != "countries"}
    monkeypatch.setattr(gulf_collect, "_feeds", lambda: [(desc, gulf.parse)])
    body = _card("new-company", "Test", "Maker of jars", ["Jars"]).encode()
    fresh = gulf_collect.collect(tmp_path, fetch=True, reader=lambda url: body)
    replay = gulf_collect.collect(tmp_path, reader=lambda url: pytest.fail("Unexpected network access"))
    assert fresh == replay
    digest = sha256(body).hexdigest()
    index = json.loads((tmp_path / "index.json").read_text("utf-8"))
    (tmp_path / index[digest]).write_bytes(body + b"modified")
    with pytest.raises(ValueError, match="mismatched"):
        gulf_collect.collect(tmp_path)


def test_failed_refresh_cannot_change_archive_or_original_date(monkeypatch, tmp_path):
    source = next(gulf.feeds())
    desc = {k: v for k, v in source.items() if k != "countries"}
    monkeypatch.setattr(gulf_collect, "_feeds", lambda: [(desc, gulf.parse)])
    body = _card("first", "Test", "Maker of jars", ["Jars"]).encode()
    first = gulf_collect.collect(tmp_path, fetch=True, reader=lambda url: body)
    replacement = {"id": "gulf:manufacturing", "url": "https://example.org/listing"}
    monkeypatch.setattr(gulf_collect, "_feeds", lambda: [(desc, gulf.parse), (replacement, gulf.parse)])
    with pytest.raises(ValueError):
        gulf_collect.collect(tmp_path, fetch=True, reader=lambda url:
                             body.replace(b"Test", b"Changed") if url == desc["url"] else b"unavailable")
    monkeypatch.setattr(gulf_collect, "_feeds", lambda: [(desc, gulf.parse)])
    assert gulf_collect.collect(tmp_path) == first
    (tmp_path / "index.json").write_text("{}", encoding="utf8")
    with pytest.raises(ValueError, match="index mismatch"):
        gulf_collect.collect(tmp_path)
