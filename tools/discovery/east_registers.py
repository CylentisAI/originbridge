"""Country and product fields only from open public registers.

These are plant listings. A listing identifies neither a particular consignment's
origin nor a business licence, contact permission or current sale offer.
"""
from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime
from io import BytesIO
import json
import re
from zipfile import ZIP_STORED, ZIP_DEFLATED, ZipFile

from lxml import html
from openpyxl import load_workbook
from pypdf import PdfReader

from cepa.discovery.contracts import LOCATIONS, label, public_url

# Non-unique legal names are retained verbatim. Do not let a name standing
# alone as a person, a holding tank, a ship, or an address become a lead.
_CORPORATE = re.compile(
    r"\b(?:pty|corp(?:oration)?|corporate|co|ltd[a]?|limited|llc|llp|pvt|plc|inc|incorporated|"
    r"company|industr(?:y|ies|ial|ias)|fze|fzco|berhad|bhd|l\.p|jsc|pjsc|ojsc|cjsc|oao|"
    r"llc|ooo|pt|s\.?\s*a|ticaret|sanayi|şti|sti|şirketi|sirketi|a\.?\s*ş|d\.?o\.?o|"
    r"manufacturing|factory|enterprises|cooperative|co-operative|exports|processors|"
    r"обществ[оа]|ооо|оао|зао|пао|ао|тов|тзов|тоо)\b", re.I
)


def plain(value) -> str:
    return " ".join(str(value or "").split())


def company(value) -> str:
    name = plain(value)
    if not _CORPORATE.search(name) or any(x in name for x in ("<", ">", "@")):
        return ""
    try:
        return label(name)
    except ValueError:
        return ""


def evidence(source, country, name, products, locator, *, role="unknown", scope="product", **other):
    return dict(source=source, country=country, name=name, role=role,
                products=list(dict.fromkeys(products)), locator=locator, scope=scope,
                status="listed", **{k: v for k, v in other.items() if v})


PLANT = {1: ("tyres", "tires"), 3: ("automotive brake hoses",),
         13: ("automotive glazing",), 16: ("retreaded tyres", "retreaded tires")}
# Only those codes actually appearing as country values in the federal data.
_PLACES = {
    "UNITED ARAB EMIRATES": "AE", "AUSTRALIA": "AU", "AU": "AU",
    "INDIA": "IN", "IN": "IN", "INDONESIA": "ID", "ID": "ID", "MALAYSIA": "MY",
    "VIETNAM": "VN", "VIET NAM": "VN", "VN": "VN", "CAMBODIA": "KH",
    "NEW ZEALAND": "NZ", "KOREA": "KR", "KR": "KR", "SOUTH KOREA": "KR",
    "KOREA (ROK)": "KR", "KOREA, REPUBLIC OF": "KR", "REPUBLIC OF KOREA": "KR",
    "TURKEY": "TR", "TR": "TR", "TÜRKIYE": "TR", "ISRAEL": "IL", "CHILE": "CL",
    "COSTA RICA": "CR", "SERBIA": "RS", "ARMENIA": "AM", "BELARUS": "BY",
    "KAZAKHSTAN": "KZ", "RUSSIA": "RU", "RU": "RU", "UKRAINE": "UA",
    "JORDAN": "JO", "AZERBAIJAN": "AZ", "MAURITIUS": "MU", "KYRGYZSTAN": "KG",
}


def plants(source: str, body: bytes, code: int):
    obj = json.loads(body)
    rows = obj["Results"]
    if (not re.fullmatch(rf"Year:\d{{4}} \| Equipment Type:{code} \| Report Type: all",
                         obj["SearchCriteria"], re.I)
            or not 0 < len(rows) <= 30000 or len(rows) != obj["Count"]):
        raise ValueError("Unrecognised NHTSA plant report.")
    for row in rows:
        country = _PLACES.get(plain(row["Country"]).upper())
        name = company(row["Name"])
        ref = plain(row["DOTCode"])
        if (not country or not name or not ref or row["Status"] != "Active"
                or re.fullmatch(r"[\w-]+ manufacturing plant", name, re.I)):
            continue
        # 'Active' belongs to the DOT code, never to legal or sales status.
        yield evidence(source, country, name, PLANT[code],
                       f"Equipment type {code} · active code {ref} · plant operations unconfirmed",
                       scope="sector", reference=ref, city=plain(row.get("City")))


def _rows(body: bytes, sheet: str, header: tuple[str, ...]) -> Iterable[tuple]:
    """Reject expansion, dimensions and unexpected columns before table use."""
    with ZipFile(BytesIO(body)) as archive:
        entries = archive.infolist()
        if (len(entries) > 96 or len({i.filename for i in entries}) != len(entries)
                or sum(i.file_size for i in entries) > 45_000_000
                or any(i.file_size > 23_000_000 or i.flag_bits & 1
                       or i.compress_type not in {ZIP_STORED, ZIP_DEFLATED} for i in entries)):
            raise ValueError("Unsupported or oversized public workbook.")
        for item in entries:
            if item.filename.lower().endswith((".xml", ".rels")):
                data = archive.read(item)
                if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
                    data = data.decode("utf-16").encode("utf-8")
                if (b"<!DOCTYPE" in data or b"<!ENTITY" in data or b"\x00" in data
                        or data.count(b"<row ") > 45000 or data.count(b"<c ") > 500000
                        or data.count(b"<si>") > 125000):
                    raise ValueError("Unsupported XML or table size.")
    wb = load_workbook(BytesIO(body), read_only=True, data_only=True, keep_links=False)
    try:
        ws = wb[sheet]
        if not ws.max_row or ws.max_row > 45000 or not ws.max_column or ws.max_column > 32:
            raise ValueError("Unexpected public worksheet dimensions.")
        it = ws.iter_rows(values_only=True, max_col=len(header), max_row=ws.max_row)
        if next(it, None) != header:
            raise ValueError("Public catalogue columns changed.")
        yield from it
    finally:
        wb.close()


# In particular, the broad dairy/fishery categories do not show the plant makes
# milk powder, salmon etc. The government table's raw-material row is excluded:
# a renderer of raw materials is not a seller of finished collagen or gelatine.
_FOOD = {
    "Food_Section VIII_Fishery products": ("sector", ["fishery products"]),
    "Food_Section IX_raw milk or dairy products or colostrum and colostrum-based products":
        ("sector", ["raw milk or dairy products or colostrum and colostrum-based products"]),
    "Food_Section VI_Meat products": ("sector", ["meat products"]),
    "Food_Section XV_Collagen": ("product", ["collagen"]),
    "Food_Section XIV_Gelatine": ("product", ["gelatine", "gelatin"]),
    "Food_Section X_Eggs and egg products": ("sector", ["eggs and egg products"]),
    "Food_Section XII_Rendered animal fats and greaves": ("sector", ["rendered animal fats and greaves"]),
    "Food_Section XIII_Treated stomachs or bladders and intestines - casing only":
        ("product", ["animal casings"]),
}


def defra(source, body):
    rows = _rows(body, "Data", ("Country", "SectorSection", "AuthorisationNumber", "FacilityName",
                                "City", "Region", "Activities", "Remarks", "DateOfRequest"))
    for n, (where, section, ref, facility, city, _, activity, remarks, _) in enumerate(rows, 2):
        country = plain(where).partition("_")[0]
        if (country not in LOCATIONS or section not in _FOOD
                or re.search(r"\b(?:de[- ]?listed|suspended|withdrawn|inactive|cancelled|revoked|closed)\b",
                             plain(remarks), re.I)
                or activity != "PP" or not plain(ref) or not (name := company(facility))):
            continue
        scope, products = _FOOD[section]
        # PP = processing plant. Do not import storage, vessels, delisted entries
        # or convert a request date into an approval/expiry date.
        yield evidence(source, country, name, products,
                       f"Data row {n} · {section.split('_')[1]} · PP processing plant",
                       role="unknown", scope=scope, reference=plain(ref), city=plain(city))


_HM_MARKETS = {"India": "IN", "Türkiye": "TR", "Vietnam": "VN", "Indonesia": "ID",
               "Cambodia": "KH", "South Korea": "KR", "Republic of Serbia": "RS"}


def factories(source, body):
    rows = _rows(body, "SUPPLIER LIST", ("Country", "Factory Name", "Factory Address", "Supplier Name",
                                         "Relation with Factory", "No of Years With H&M", "Factory Type",
                                         "Product Type"))
    for n, (where, factory, _, _, _, _, kind, category) in enumerate(rows, 2):
        country = _HM_MARKETS.get(where)
        if (not country or "Manufacturing unit" not in plain(kind).split(", ")
                or not plain(category) or not (name := company(factory))):
            continue
        # Report the actual facility, never the overseas contracting supplier.
        # 'Woven' or 'Jersey' does not imply this facility can sell woven fabric.
        yield evidence(source, country, name, [plain(category)],
                       f"SUPPLIER LIST row {n} · manufacturing unit · product type",
                       role="manufacturer", scope="sector")


DEFRA_BASE = "https://s3.eu-west-1.amazonaws.com/data.defra.gov.uk/Food/cert/auth_establishments/"
DEFRA_FILE = "List+of+Establishments+in+non-EU+countries+approved+to+export+animal+products+to+GB+-+"
HM_BASE = "https://hmgroup.com/wp-content/uploads/spur/"


def child_feed(source_id: str, body: bytes):
    """Resolve a single dated resource from the publisher's public index."""
    if not body or len(body) > 2_000_000:
        raise ValueError("Unexpected directory index size.")
    if source_id == "east:defra":
        suffix = r"(\d{1,2}\+[A-Za-z]+\+\d{4})\.xlsx"
        pattern = re.escape(DEFRA_BASE + DEFRA_FILE) + suffix
        fmt = "%d+%B+%Y"
    elif source_id == "east:hm":
        pattern = re.escape(HM_BASE) + r"HM-Group-Supplier-List-([A-Za-z]+-\d{4})\.xlsx"
        fmt = "%b-%Y"
    else:
        raise ValueError("Unknown landing page.")
    matches = {}
    for link in html.fromstring(body).xpath("//a/@href"):
        if match := re.fullmatch(pattern, link):
            matches[public_url(link)] = datetime.strptime(match.group(1), fmt).date().isoformat()
    if len(matches) != 1:
        raise ValueError("Expected one dated public workbook.")
    return next(iter(matches.items()))


def _dairy_blocks(lines):
    """Extract the establishment and operation columns. Never infer from the address."""
    header = next((line for line in lines if "Establishment Name" in line
                   and "Dairy Registered Operations" in line), None)
    if not header:
        raise ValueError("DAFF register layout changed.")
    ref_end, name_end, ops_start = (header.index(key) - 2 for key in
                                    ("Establishment Name", "Address", "Dairy Registered Operations"))
    if not 3 < ref_end < name_end < ops_start < 500:
        raise ValueError("DAFF register columns changed.")
    entry = None
    for line in lines:
        if "Department of Agriculture, Fisheries and Forestry" in line:
            break
        if line[:ref_end].strip().isdigit():
            if entry:
                yield entry
            entry = [line[:ref_end].strip(), "", ""]
        if entry:
            entry[1] += " " + line[ref_end:name_end].strip()
            entry[2] += " " + line[ops_start:].strip()
    if entry:
        yield entry


def dairy(source, body):
    if len(body) > 1_500_000 or not body.startswith(b"%PDF"):
        raise ValueError("Unexpected DAFF document.")
    pdf = PdfReader(BytesIO(body))
    if not 1 <= len(pdf.pages) <= 40:
        raise ValueError("Unexpected DAFF register length.")
    for number, page in enumerate(pdf.pages, 1):
        text = page.extract_text(extraction_mode="layout")
        if not (edition := re.search(r"Current as at (\d{1,2}/\d{1,2}/\d{4})", text)):
            raise ValueError("Missing DAFF edition.")
        published = datetime.strptime(edition[1], "%d/%m/%Y").date().isoformat()
        for ref, facility, operations in _dairy_blocks(text.splitlines()):
            if not (name := company(facility)):
                continue
            for kind, values in re.findall(r"(Producing|Blending|Freeze dry|Cutting|Furth proc) \{([^{}]+)\}",
                                           plain(operations)):
                terms = [plain(s).replace("produ cts", "products") for s in values.split(",") if plain(s)]
                # Registration for handling someone else's materials does not
                # make that operator a supplier of the underlying ingredient.
                activities = {"thermal processing dairy", "dairy products", "dairy products - non bovine",
                              "cheese & cheese products (cut and wrap)"}
                for scope in ("product", "sector"):
                    products = [term for term in terms
                                if (kind == "Producing" and term not in activities) == (scope == "product")]
                    if products:
                        yield evidence(source, "AU", name, products,
                                       f"Page {number} · establishment {ref} · {kind}",
                                       role="manufacturer" if scope == "product" else "unknown",
                                       scope=scope, reference=ref, published=published)
