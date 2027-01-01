"""Offline discovery, source isolation and product-level evidence tests."""
from datetime import date, timedelta
import gzip
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from zipfile import ZipFile

from openpyxl import Workbook
import pytest

from cepa.discovery.contracts import SOURCE_LIMIT, dataset
from cepa.discovery.index import Book
from cepa.discovery.search import Need, run
from tools.discovery import east
from tools.discovery.east_registers import DEFRA_BASE, DEFRA_FILE, HM_BASE


SNAPSHOT = Path(__file__).resolve().parents[1] / "cepa/data/discovery/east.json.gz"
DAY = date(2026, 12, 30)
SAMPLES = {
    "IN": "valve castings", "ID": "PET bottles", "AU": "6063 aluminium extrusion",
    "KH": "precision motors", "KR": "NAND flash", "MY": "smartcard IC",
    "VN": "6063 T6 aluminium extrusion", "IL": "aluminium extrusion",
    "TR": "enamelled copper winding wire", "NZ": "aluminium extrusion",
}


@pytest.fixture(scope="module")
def data():
    return dataset(json.loads(gzip.decompress(SNAPSHOT.read_bytes())), prefix="east")


@pytest.fixture(scope="module")
def book(data):
    sources, rows = data
    return Book(sources=sources, records=rows)


def test_package_and_discovery_contract(data):
    sources, records = data
    specs = list(east.feeds())
    lookup = {s["id"]: s for s in specs}
    assert len(specs) == len(lookup)
    assert lookup.keys() == sources.keys() == {r.source for r in records}
    for key, source in sources.items():
        assert {k: lookup[key][k] for k in ("id", "url", "title", "kind", "publisher")} == (
            source.model_dump(exclude_none=True, exclude={"checked", "sha256", "published"}))
        assert lookup[key].get("published") == source.published
    for row in records:
        assert row.country in lookup[row.source]["countries"]
        assert row.status == "listed" and not row.hs
        assert "@" not in row.name and "@" not in row.locator
    for market in SAMPLES:
        assert any(r.country == market and r.scope == "product" and sources[r.source].kind == "company"
                   for r in records)
        assert any(r.country == market and not lookup[r.source].get("profile") for r in records)


@pytest.mark.parametrize("market,component", sorted(SAMPLES.items()))
def test_real_product_matches_never_authorise_trade(book, market, component):
    result = run(Need(component, location=market), book=book, on=DAY)
    assert result["count"] and result["parts"][0]["stated"]
    assert not any(result["controls"].values())
    for firm in result["leads"]:
        assert firm["country"] == market
        assert not firm["origin_confirmed"] and not firm["can_contact"]
        assert any(s["scope"] == "product" and s["freshness"] == "current" for s in firm["sources"])


def test_alenz_trade_body_and_company_pages_are_independent(book):
    result = run(Need("aluminium extrusion", location="NZ"), book=book, on=DAY)
    names = {f["name"] for f in result["leads"] if f["band"] == "corroborated"}
    assert {"INEX", "McKechnie Aluminium"}.issubset(names)


def test_lotion_pump_neck_finish_is_bound_to_the_actual_article(book):
    for cc, neck in (("IN", "24/410"), ("AU", "28/410")):
        result = run(Need(f"{neck} lotion pump", location=cc), book=book, on=DAY)
        assert result["parts"][0]["stated"]
        for firm in result["leads"]:
            for match in firm["matches"]:
                if match["status"] == "stated":
                    assert neck in match["product"]


def test_old_publications_do_not_regain_freshness_by_being_downloaded_again(data):
    sources, rows = data
    for key in ("east:id-jaya", "east:kh-akp", "east:hm", "east:defra", "east:daff"):
        row = next(r for r in rows if r.source == key)
        later = DAY + timedelta(days=200)
        checked_again = sources[key].model_copy(update={"checked": later.isoformat()})
        assert row.freshness(checked_again, later) == "stale"


def test_directory_activity_alone_is_not_product_or_legal_status(data):
    _, records = data
    for r in records:
        if (r.source.startswith(("east:dot-", "east:mpma-")) or r.source in
                {"east:hm", "east:my-unisem",
                 "east:my-matrade"}):
            assert r.scope == "sector"
        if r.source.startswith("east:dot-"):
            assert r.role == "unknown"
        if r.source == "east:daff" and not r.locator.endswith("Producing"):
            assert r.scope == "sector" and r.role == "unknown"


def test_active_dot_code_is_not_a_supplier_authorisation():
    reports = [{"Country": where, "Name": name, "Status": status, "DOTCode": "A2"}
               for where, name, status in (
                   ("ARMENIA", "Example Industries CJSC", "Active"),
                   ("AUSTRALIA", "Former Tyres Pty Ltd", "Closed"),
                   ("AUSTRALIA", "Unknown Status Pty Ltd", None),
                   ("NEW ZEALAND", "Test Plant", "Active"),
                   ("FRANCE", "Foreign Plant Inc", "Active"))]
    obj = dict(Results=reports, Count=len(reports), SearchCriteria="Year:2026 | Equipment Type:1 | Report Type: all")
    rows = east.parse("east:dot-1", json.dumps(obj).encode())
    assert len(rows) == 1 and rows[0]["country"] == "AM"
    assert (rows[0]["scope"], rows[0]["status"], rows[0]["role"]) == ("sector", "listed", "unknown")
    with pytest.raises(ValueError):
        east.parse("east:dot-3", json.dumps(obj).encode())
    obj["Count"] += 1
    with pytest.raises(ValueError):
        east.parse("east:dot-1", json.dumps(obj).encode())


def _workbook(sheet, rows):
    f = BytesIO()
    wb = Workbook()
    ws = wb.active
    ws.title = sheet
    for row in rows:
        ws.append(row)
    wb.save(f)
    wb.close()
    return f.getvalue()


def test_defra_discovers_new_processing_plant_and_excludes_ineligible_activities():
    header = ("Country", "SectorSection", "AuthorisationNumber", "FacilityName", "City",
              "Region", "Activities", "Remarks", "DateOfRequest")
    section = "Food_Section XIV_Gelatine"
    records = [header]
    for name, activity, remark in (
            ("New Gelatine Ltd", "PP", ""), ("Storage Ltd", "CS", ""),
            ("New Transport Ltd", "PP, CS", ""), ("Delisted Ltd", "PP", "Delisted"),
            ("On Hold Ltd", "PP", "Suspended"), ("Person", "PP", "")):
        records.append(("IN_India", section, 123, name, "City", None, activity, remark, None))
    records.append(("IN_India", "Food_Section VIII_Fishery products", 456,
                    "Fresh Fish Ltd", "City", None, "PP", None, None))
    rows = east.parse("east:defra", _workbook("Data", records))
    assert [(r["name"], r["scope"]) for r in rows] == [("New Gelatine Ltd", "product"), ("Fresh Fish Ltd", "sector")]
    assert rows[0]["products"] == ["gelatine", "gelatin"] and rows[0]["reference"] == "123"
    assert "valid_from" not in rows[0]


def test_factory_location_and_activity_are_separate_from_contracting_supplier():
    header = ("Country", "Factory Name", "Factory Address", "Supplier Name", "Relation with Factory",
              "No of Years With H&M", "Factory Type", "Product Type")
    entry = ("Cambodia", "New Textile Manufacturing Ltd", "Example road",
             "Different Supplier Ltd", "Independent", 1)
    body = _workbook("SUPPLIER LIST", [header, (*entry, "Manufacturing unit", "Woven"),
                                       (*entry, "Processing unit", "Knitting")])
    rows = east.parse("east:hm", body)
    assert len(rows) == 1
    assert rows[0]["name"] == "New Textile Manufacturing Ltd" and rows[0]["country"] == "KH"
    assert rows[0]["scope"] == "sector" and rows[0]["products"] == ["Woven"]
    assert "Example road" not in str(rows) and "Different Supplier Ltd" not in str(rows)


def test_mpma_new_company_is_eligible_only_for_the_checked_group():
    payload = (b'<main><input id="cat" name="filter_64" value="4" checked>'
               b'<label for="cat">Containers and Bottles</label>'
               b'<span class="fc_item_title"><a href="/members/42">New Packaging Sdn Bhd</a></span></main>')
    row, = east.parse("east:mpma-4", payload)
    assert row["name"] == "New Packaging Sdn Bhd" and row["scope"] == "sector" and row["role"] == "unknown"
    assert row["products"] == ["Containers and Bottles"]
    for bad in (payload.replace(b"checked", b""), payload.replace(b'value="4"', b'value="7"'),
                payload.replace(b"Containers and Bottles", b"Films and Bags"),
                payload.replace(b"</main>", b'<a href="/members?start=200"></a></main>')):
        with pytest.raises(ValueError):
            east.parse("east:mpma-4", bad)


def test_brand_directory_cannot_transfer_claims_between_profiles():
    def card(key, text):
        return f'<div class="card" data-category="products"><h4>{key}</h4><p>{text}</p></div>'
    body = (card("APM", "Auto Parts Marketing Sdn Bhd is the marketing arm for coil spring")
            + card("HARTALEGA", "Unrelated profile") + card("OTHER", "Hartalega is a nitrile glove producer"))
    row, = east.parse("east:my-brands", body.encode())
    assert row["role"] == "unknown" and row["products"] == ["coil spring"]


def test_broad_foundry_and_packaging_services_are_held_separately_from_chips():
    def row(caption):
        return f'<tr><td>{caption}</td><td><a href="#c-123456">Example Semiconductor</a></td></tr>'
    card = ('<div class="co" id="c-123456"><span class="en">Example Semiconductor</span>'
            '<span class="ko">반도체</span></div>')
    html = (card + '<table class="pidx"><tbody>' + row("Test sockets")
            + row("Specialty foundry (analog, power, display driver ICs)") + "</tbody></table>")
    products, sectors = east.parse("east:kr-semiconductors", html.encode())
    assert products["scope"] == "product" and products["products"] == ["test sockets"]
    assert sectors["scope"] == "sector" and sectors["products"] == ["analog, power and display driver IC foundry"]


def test_component_disappearance_removes_the_claim():
    head = b"<main>Ganesh PET Ahmedabad India "
    actual = b"Lotion Pump 24/410"
    row, = east.parse("east:in-ganesh", head + actual + b"</main>")
    assert row["products"] == ["24/410 lotion pump"] and row["role"] == "unknown"
    for bad in (b"", b"<script>" + actual + b"</script>", b"<span hidden>" + actual + b"</span>",
                b"<select><option>" + actual + b"</option></select>", b"hacked by fixture " + actual):
        with pytest.raises(ValueError):
            east.parse("east:in-ganesh", head + bad + b"</main>")


def test_only_unambiguous_same_path_dated_workbooks_can_refresh():
    def link(url):
        return f'<a href="{url}">Download</a>'.encode()
    defra = DEFRA_BASE + DEFRA_FILE + "8+January+2027.xlsx"
    hm = HM_BASE + "HM-Group-Supplier-List-Feb-2027.xlsx"
    assert east.child_feed("east:defra", link(defra)) == (defra, "2027-01-08")
    assert east.child_feed("east:hm", link(hm)) == (hm, "2027-02-01")
    for invalid in (link("https://example.org/" + hm), link(hm + "?token=hidden"),
                    link(hm) + link(hm.replace("Feb", "Apr")), link(hm.replace("Feb", "Invalid")),
                    link(hm.replace(HM_BASE, HM_BASE + "../")), link(defra)):
        with pytest.raises(ValueError):
            east.child_feed("east:hm", invalid)


def test_malformed_oversized_or_active_content_never_becomes_supplier_data():
    for data in (b"", b"x" * (SOURCE_LIMIT + 1), _workbook("Data", [("Unknown", "Columns")])):
        with pytest.raises(ValueError):
            east.parse("east:defra", data)
    for value in (b'<!DOCTYPE test [<!ENTITY foo "body">]>', b"<row " * 45001):
        f = BytesIO()
        with ZipFile(f, "w") as zipped:
            zipped.writestr("xl/worksheets/sheet1.xml", value)
        with pytest.raises(ValueError) as error:
            east.parse("east:defra", f.getvalue())
        assert "Unsupported XML" in str(error.value.__cause__)
    with pytest.raises(ValueError):
        east.parse("east:unknown", b"{}")


def test_replay_checks_the_original_bytes_and_hash(tmp_path):
    before = b"fixed test evidence"
    digest = east._save_blob(tmp_path, before)
    assert digest == sha256(before).hexdigest() and east._read_blob(tmp_path, digest) == before
    (tmp_path / digest).write_bytes(b"changed")
    for ref in (digest, "../unsafe"):
        with pytest.raises(ValueError):
            east._read_blob(tmp_path, ref)


def test_wikidata_discovers_new_supplier_without_promoting_unrelated_products():
    def binding(qid, company, product, website):
        return {key: {"value": value} for key, value in
                zip(("firm", "companyLabel", "productLabel", "web"),
                    ("http://www.wikidata.org/entity/" + qid, company, product, website))}
    rows = [
        binding("Q123", "New Cable Ltd", "power connector", "https://example.org/"),
        binding("Q123", "New Cable Ltd", "turnkey EPC services", "https://example.org/"),
        binding("Q123", "New Cable Ltd", "electrical connector", "https://example.org/"),
        binding("Q456", "Example Steel Ltd", "steel pipe", "https://127.0.0.1/"),
        binding("Q789", "Example Person", "power connector", "https://example.org/"),
    ]
    payload = {"head": {"vars": list(rows[0])}, "results": {"bindings": rows}}
    first, second = east.parse("east:wd-IN", json.dumps(payload).encode())
    assert first["products"] == ["power connector", "electrical connector"]
    assert first["role"] == "unknown" and first["website"] == "https://example.org/"
    assert second["name"] == "Example Steel Ltd" and "website" not in second
    assert second["country"] == "IN" and "Q456" in second["locator"]
    payload["head"]["vars"] = ["unexpected"]
    with pytest.raises(ValueError):
        east.parse("east:wd-IN", json.dumps(payload).encode())


def test_site_specific_profiles_do_not_borrow_other_factory_products(data):
    _, rows = data
    record, = [row for row in rows if row.source == "east:kh-sing"]
    assert record.role == "manufacturer"
    assert set(record.products) == {"plastic pallets", "5-gallon containers", "PET preforms", "PE caps"}
    assert "PET bottles" not in record.products



def test_every_market_discovers_product_firms_outside_fixed_company_profiles(data):
    _, records = data
    dynamic = {f["id"] for f in east.feeds() if not f.get("profile")}
    for cc in SAMPLES:
        companies = {r.name for r in records if r.scope == "product" and r.source in dynamic and r.country == cc}
        assert len(companies) >= 2, cc


def test_export_directory_new_company_and_operating_status_are_bound_to_the_same_row():
    def row(i, title, item, market="Export", status="Started operation in April 2025"):
        return (f"<tbody><td>{i}</td><th>{title}</th><td>Japan</td><td>{item}</td><td>{market}</td>"
                f"<td>{status}</td></tbody>")
    payload = (
        '<h5>Customers at Royal Group Phnom Penh SEZ</h5><p>Cambodian operations</p>'
        '<li class="active paginate-custom"><span>2</span></li><table>'
        '<thead><tr><th></th><th>Company</th><th>Nationality</th><th>Industry</th>'
        '<th>Type</th><th>Status</th></tr></thead>'
        + row(1, "New Supplier Ltd", "Wire Harness")
        + row(2, "Previous Manufacturer Ltd", "Wire Harness", status="Operation Stopped")
        + row(3, "Location Pending Ltd", "Solar Photovoltaic Cells", status="Preparing factory operation")
        + row(4, "Different Market Ltd", "Solar Photovoltaic Cells", market="Domestic")
        + row(5, "Trade Agent Ltd", "Electronic Parts")
        + row(6, "Warehouse Operator Ltd", "Bonded Warehouse")
        + row(7, "Another Firm Ltd", "Solar Photovoltaic Cells", market="Export/Domestic")
        + "</table>").encode()
    results = east.parse("east:kh-ppsez-2", payload)
    assert [(r["name"], r["country"], r["role"], r["products"]) for r in results] == [
        ("New Supplier Ltd", "KH", "exporter", ["wire harnesses"]),
        ("Another Firm Ltd", "KH", "exporter", ["solar photovoltaic cells"]),
    ]
    with pytest.raises(ValueError):
        east.parse("east:kh-ppsez-1", payload)
    with pytest.raises(ValueError):
        east.parse("east:kh-ppsez-2", payload.replace(b"<td>3</td>", b"<td>4</td>"))


def test_plant_uses_its_own_product_statement_and_manufacturer_role():
    def branch(key, name, place, business):
        return (f'<section id="{key}"><p><strong>{name}</strong></p><table>'
                f'<tr><td>Address</td><td>{place}</td></tr>'
                f'<tr><td>Description of business:</td><td>{business}</td></tr></table></section>')
    site = '<div id="branches-Detail">'
    site += branch("menu-Cam", "Electech Example Inc.", "Phnom Penh Special Economic Zone",
                   "Manufacturing of wire harness and lead wire")
    site += branch("menu-Indo", "PT. Electech Test", "West Java", "Sales and Manufacturing of wire harness")
    site += branch("menu-Indo", "Electech Supply Ltd", "West Java", "Sales of wire harness")
    site += branch("menu-Cam", "Electech Foreign Ltd", "West Java", "Manufacturing of wire harness")
    first, second = east.parse("east:electech", (site + "</div>").encode())
    assert first["country"] == "KH" and first["products"] == ["wire harnesses", "lead wire"]
    assert second["country"] == "ID" and second["products"] == ["wire harnesses"]
    assert first["role"] == second["role"] == "manufacturer"
    assert "aliases" not in first and "aliases" not in second


def test_real_cambodian_export_directory_and_plant_search(book):
    for part, minimum in (("wire harness", 3), ("solar photovoltaic cells", 3), ("nonwoven fabric", 1)):
        result = run(Need(part, location="KH"), book=book, on=DAY)
        assert result["parts"][0]["stated"] >= minimum
    matches = run(Need("wire harness", location="KH", manufacturer_only=True), book=book, on=DAY)["leads"]
    assert any("ELECTECH" in firm["name"].upper() for firm in matches)
    assert not any("Marunix" in firm["name"] for firm in matches)
