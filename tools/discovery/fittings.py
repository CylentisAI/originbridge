"""First-party flange and instrument manifold listings.

A manifold's instrument port is not a second product. A model with selectable
materials is a lead for those options, never a finished assembly or a quote.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import json
import re

from lxml import html

from cepa.discovery.contracts import Record


@dataclass(frozen=True)
class Page:
    key: str
    firm: str
    url: str
    section: str
    role: str = "unknown"

    @property
    def sid(self):
        return "fittings:" + self.key

    @property
    def country(self):
        return self.key[:2].upper()

    def row(self, products, locator, *, code=None, published=None):
        item = dict(source=self.sid, country=self.country, name=self.firm, website=self.url,
                    role=self.role, products=products, locator=locator, scope="product", status="listed")
        if code:
            item["reference"] = code
        if published:
            item["published"] = published
        return item


_INDUS = "https://indushydraulics.com/p/316-stainless-steel-"
_SS = "S & S Engineering Supplies Pty Ltd"
_SSPATH = "ssengg.com.au/index.php/mechanical/valves/manifold-valves/"
_PAGES = (
    Page("ae-indus-weld", "Indus Hydraulics", _INDUS + "weld-neck-raised-face-flange",
         "Weld neck flange", "distributor"),
    Page("ae-indus-slip", "Indus Hydraulics", _INDUS + "slip-on-raised-face-flange",
         "Slip-on flange", "distributor"),
    Page("ae-indus-threaded", "Indus Hydraulics", _INDUS + "threaded-raised-face-flange",
         "Threaded flange", "distributor"),
    Page("ae-aps", "Arabian Pipeline Supply FZCO", "https://apsfzco.ae/product/flanges/",
         "Forged flanges", "distributor"),
    Page("ae-accutech", "Accutech Middle East FZCO", "https://www.accutech.ae/details/1257",
         "Five valve manifold"),
    Page("ae-belfast", "Belfast Controls Equipment Trading L.L.C",
         "https://belfastcontrols.com/product/5-valve-manifold-5d-series/", "5D series manifold"),
    *(Page(f"au-thornado-{rating}", "Thornado",
           f"https://thornado.com.au/product/ansi-{rating}-r-f-slip-on-flange-ss316/",
           f"ANSI {rating} slip-on flange sizes") for rating in ("150", "300")),
    Page("au-ssengg-direct", _SS, "https://" + _SSPATH + "a-2vm-d-1-manifold-valve",
         "Two valve manifold", "exporter"),
    Page("au-ssengg-gauges", _SS, "https://www." + _SSPATH + "a-3vm-r-dp-3-manifold-valve",
         "DP gauge manifold", "exporter"),
    Page("in-aptek", "Aptek Instrumentation Pvt. Ltd.", "https://aptekvalves.com/manifold-valves.php",
         "Instrument manifold model tables", "manufacturer"),
    Page("in-jps", "JPS Metal & Alloys", "https://www.jpsmetal.in/products/flanges/stainless-steel-flanges/",
         "Stainless flange grades", "manufacturer"),
)
_PUBLISHERS = {p.sid: p for p in _PAGES}


def feeds():
    for p in _PAGES:
        yield dict(id=p.sid, countries=[p.country], kind="company", publisher=p.firm, url=p.url,
                   title=p.firm + " · " + p.section, profile=True)


def _text(el):
    return " ".join(" ".join(el.itertext()).split())


def _one(elements):
    if len(elements) != 1:
        raise ValueError("Missing or ambiguous field.")
    return elements[0]


def _require(value, *terms):
    if any(x.casefold() not in value.casefold() for x in terms):
        raise ValueError("Unsupported publisher or product.")


def _pair(table, name):
    values = []
    for tr in table.xpath(".//tr"):
        cells = tr.xpath("./th|./td")
        if len(cells) == 2 and _text(cells[0]) == name:
            values.append(_text(cells[1]).removeprefix(": ").strip())
    return _one(values)


def _unique(items):
    obj = dict(items)
    if len(obj) != len(items):
        raise ValueError("Duplicate JSON field.")
    return obj


def _indus(p, doc, schemas):
    _require(_text(doc), "Indus Hydraulics", "Dubai HQ", "The UAE's trusted distributor")
    name, code, rating = {
        "ae-indus-weld": ("weld neck", "IH-PF-WNRF-316", "150"),
        "ae-indus-slip": ("slip-on", "IH-PF-SORF-316", "300"),
        "ae-indus-threaded": ("threaded", "IH-PF-THRF-316", "300"),
    }[p.key]
    heading = _text(_one(doc.xpath("//h1")))
    facts = _one([item for item in schemas if isinstance(item, dict) and item.get("@type") == "Product"])
    if (facts.get("name") != heading or facts.get("sku") != code or facts.get("url") != p.url
            or facts["brand"]["name"] != p.firm
            or heading.lower() != f"316 stainless steel {name} raised face flange"
            or _one(doc.xpath('//link[@rel="canonical"]/@href')) != p.url):
        raise ValueError("Changed Indus model.")
    _require(_text(doc), "Product datasheet " + code)
    if (_pair(doc, "Material") != "316 stainless steel" or _pair(doc, "Body Configuration") != name + " flange"
            or _pair(doc, "Flange Face") != "raised face (RF)" or _pair(doc, "Applicable Standards") != "ASME B16.5"
            or _pair(doc, "Pressure Class / Schedule").split(",")[0] != "Class " + rating):
        raise ValueError("Inconsistent flange description.")
    yield p.row([f"316 stainless steel class {rating} {name} raised face flange"],
                f"Product SKU {code} · ASME B16.5 family · size and schedule to confirm", code=code)


def _aps(p, doc, schemas):
    _require(_text(doc), "Arabian Pipeline Supply FZCO, Jebel Ali Free Zone, Dubai, UAE",
             "Stainless Steel, Duplex & Super Duplex Steel Forged Flanges", "Stockists and Distributors")
    if _text(_one(doc.xpath("//h1"))) != "Flanges":
        raise ValueError("Unexpected APS product family.")
    # The dimension and grade table belongs to the carbon steel family.
    yield p.row(["stainless steel forged flanges"], "Flanges · opening supply statement · grade unspecified")


def _jps(p, doc, schemas):
    _require(_text(doc), "JPS Metal & Alloys is a Mumbai-based manufacturer-supplier and exporter of stainless steel flanges",
             "304 / 304L, 316 / 316L, 321, 347, 904L", "flanges forged to ASTM A182")
    table = _one(doc.xpath('//table[.//tr/*[normalize-space(.)="ASTM A182"]]'))
    if [_text(c) for c in table.xpath(".//tr")[0].xpath("./th|./td")] != ["Grade", "ASTM A182", "UNS", "Typical use"]:
        raise ValueError("Changed grade table.")
    for tr in table.xpath(".//tr")[1:]:
        name, standard, _, _ = map(_text, tr.xpath("./td|./th"))
        if not name.startswith("SS "):
            continue
        grades = name[3:].split(" / ")
        if standard.split(" / ") != ["F" + g for g in grades]:
            raise ValueError("Inconsistent stainless steel grade mappings.")
        # Keep the grades claimed in both the supply description and the
        # material table. Do not cross them with size, style or pressure.
        for grade in grades:
            if grade in {"304", "304L", "316", "316L", "321", "347", "904L"}:
                yield p.row([f"{grade} stainless steel forged flanges"],
                            f"Grades table · SS {grade} · ASTM A182 F{grade} · style and size unspecified")


def _thornado(p, doc, schemas):
    rating = p.key.split("-")[-1]
    family = {"150": "7701.02.", "300": "7702.02."}[rating]
    _require(_text(doc), "Thornado is a leading supplier", "industrial hoses and fittings in Australia",
             f"Material: SS316/316L Piping Class: CL{rating} Dimensional: ASME B16.5")
    if _text(_one(doc.xpath("//h1"))) != f"ANSI {rating} R/F Slip On Flange SS316":
        raise ValueError("Changed flange family.")
    stamp = datetime.fromisoformat(_one(doc.xpath('//meta[@property="article:modified_time"]/@content')))
    if not stamp.tzinfo:
        raise ValueError("Missing publisher timezone.")
    options, dimensions = doc.xpath("//table")
    first, *rows = options.xpath(".//tr")
    if [_text(c) for c in first.xpath("./th|./td")][:4] != ["Quantity", "Image", "SKU", "Description"]:
        raise ValueError("Changed flange options table.")
    dim_rows = dimensions.xpath(".//tr")
    if rating == "150":
        _require(_text(dim_rows[0]), "ANSI B16.5 C150 S.O.W Flange")
        _require(_text(dim_rows[1]), "ITEM CODE IMPERIAL SIZE")
        dim_rows = dim_rows[2:]
    else:
        _require(_text(dim_rows[0]), "DN mm Nominal Pipe Size Inch")
        dim_rows = dim_rows[1:]
    # Match independently by item code (Class 150) or DN (Class 300)
    # and confirm the imperial size. Never derive size from an SKU suffix.
    sizes = {}
    for tr in dim_rows:
        key, inch = map(_text, tr.xpath("./td|./th")[:2])
        if key in sizes:
            raise ValueError("Ambiguous dimension key.")
        sizes[key] = inch.removesuffix("″").replace(". ", "-").replace(".", "-").replace("/", "-")
    seen = set()
    for tr in rows:
        sku, label = map(_text, tr.xpath("./td")[2:4])
        parsed = re.fullmatch(r"([1-9][0-9]{0,3})mm-([1-9][0-9]?(?:-[1-9](?:-[1-9])?)?)", label)
        if not parsed or not re.fullmatch(re.escape(family) + r"X?[0-9]{2,3}", sku):
            raise ValueError("Invalid size or SKU.")
        mm, inches = parsed.groups()
        if mm in seen or sizes.pop(sku if rating == "150" else mm) != inches:
            raise ValueError("Inconsistent size mapping.")
        seen.add(mm)
        # Class 150 uses mm option labels only. The Class 300 table explicitly
        # identifies the same metric sizes as DN, a distinct search constraint.
        size = mm + "mm" if rating == "150" else "DN" + mm
        yield p.row([f"316 stainless steel class {rating} slip-on raised face flange {size}"],
                    f"Buying options · SKU {sku} · {mm} mm · ASME B16.5 Class {rating} · SS316/316L",
                    code=sku, published=stamp.date().isoformat())
    if sizes:
        raise ValueError("Incomplete dimension mapping.")


def _instrument(p, count, code, locator, *, grades=("316", "316L", "304"), mounting=""):
    # Each page lists a material choice. Retain one supplier model and
    # multiple alternatives without implying one unit uses all three.
    format_name = f"{mounting}{count} valve instrument manifold"
    return p.row([f"{g} stainless steel {format_name}" for g in grades],
                 f"{locator} · {code} · stainless options {' / '.join(grades)}", code=code)


def _aptek(p, doc, schemas):
    _require(_text(doc), "Aptek Instrumentation Pvt. Ltd.", "Ahmedabad", "Gujarat, [INDIA]",
             "company manufacturing a wide range of Instrumentation valves", "Manifold Valve Manufacturer")
    for h in doc.xpath('//h4[starts-with(normalize-space(.),"Manifold Valve - ")]'):
        model = _text(h).removeprefix("Manifold Valve - ")
        match = re.fullmatch(r"A ([235])VM [DR][A-Z]{0,2}(?: [A-Z]{1,2})?(?: [0-9])?", model)
        if not match:
            continue
        heading = _text(_one(h.xpath("preceding::h3[1]")))
        if heading == "Special Manifolds for DP Gauges" and match[1] == "3":
            mounting = ""
        else:
            family = re.fullmatch(r"([235]) Valve Manifolds? - (Direct|Remote) Mounting", heading)
            if not family or family[1] != match[1]:
                raise ValueError("Unclear manifold model group.")
            mounting = family[2].lower() + " mount "
        card = h.getparent()
        if len(card.xpath(".//h4")) != 1:
            raise ValueError("Ambiguous model boundary.")
        table = _one(card.xpath(".//table"))
        # Abbreviated sibling tables sometimes list only the weight. Do
        # not inherit material or instrument port from a nearby model.
        if not table.xpath('.//tr/*[normalize-space(.)="Material"]'):
            continue
        if _pair(table, "Material") != "316 SS / 316L SS / 304 SS / Carbon Steel":
            raise ValueError("Manifold material changed.")
        port = _pair(table, "Standard instruments connection")
        if port not in {'½" NPT F', '½" NPT M', '¼" NPT F', "Flanged", 'G ½" F Swivel', 'Swivel Nut G ½"'}:
            raise ValueError("Unexpected interface.")
        yield _instrument(p, match[1], model, f"{heading} · instrument port {port}", mounting=mounting)


def _ssengg(p, doc, schemas):
    _require(_text(doc), p.firm, "Sydney, Australia")
    heading = _text(_one(doc.xpath("//title")))
    card = _text(_one(doc.xpath('//div[@class="product-sku"]')))
    sku = card.removeprefix("Product Code: ")
    name, code, count, kind = {
        "au-ssengg-direct": ("A 2VM D 1", "A2VMD1", "2", "direct mount "),
        "au-ssengg-gauges": ("A 3VM R DP 3", "A3VMRDP3", "3", ""),
    }[p.key]
    if sku != code or heading != name + " Manifold Valve":
        raise ValueError("Inconsistent seller SKU.")
    _require(_text(doc), "directly mounted on the static pressure transmitter" if kind
             else "Special Manifolds for DP Gauges")
    table = _one(doc.xpath("//table"))
    if (_pair(table, "Business Type") != "Exporter, Supplier, Retailer"
            or _pair(table, "Material") != "316 SS / 316L SS / 304 SS / Carbon Steel"):
        raise ValueError("Unverified manifold material or seller role.")
    yield _instrument(p, count, sku, f"Mechanical specifications · {name}", mounting=kind)


def _accutech(p, doc, schemas):
    _require(_text(doc), p.firm, "Dubai Silicon Oasis")
    product = _one(doc.xpath('//*[@itemid="#product" and .//*[@itemprop="productID"]]'))
    code = _text(_one(product.xpath('.//*[@itemprop="productID"]'))).removeprefix("Model No. : ")
    if code != "A5VMR2" or _text(_one(product.xpath('.//h3[@itemprop="name"]'))) != "Five Valve Manifold":
        raise ValueError("Unverified model number.")
    _require(_text(_one(product.xpath('.//*[@id="myTabContent"]'))),
             "Material : SS 316/316L, SS 304, Carbon Steel", "remote mounting on instruments",
             'Instrument Connection: 2 x 1/2" NPT F')
    yield _instrument(p, "5", code, "Model number and material tab", mounting="remote mount ")


def _belfast(p, doc, schemas):
    _require(_text(doc), p.firm, "Belfast Controls stock 5D series Manifold Valves in Dubai-U.A.E",
             "direct mount manifold suitable for pressure transmitters")
    table = _one(doc.xpath('//div[@class="product_spec_block" and .//p[starts-with(.,"SERIES:")]]'))
    _require(_text(table), "TYPE: 5 Valve Direct Mount Manifold", "SERIES: MS5D",
             "BODY: Stainless Steel A479 316/316L", "OUTLET: Direct Mount")
    yield p.row(["316 stainless steel direct mount 5 valve instrument manifold"],
                "5D series · MS5D · 316/316L stainless body · direct mount", code="MS5D")


_HANDLERS = dict(indus=_indus, aps=_aps, jps=_jps, thornado=_thornado, aptek=_aptek,
                 ssengg=_ssengg, accutech=_accutech, belfast=_belfast)
_LIMIT = 2_000_000


def parse(sid: str, body: bytes) -> list[dict]:
    if sid not in _PUBLISHERS or not isinstance(body, bytes) or not 0 < len(body) <= _LIMIT:
        raise ValueError("Unknown or oversized public fittings source.")
    p = _PUBLISHERS[sid]
    key = p.key.split("-")[1]
    try:
        doc = html.fromstring(body.decode("utf-8-sig"), parser=html.HTMLParser(no_network=True))
        if doc.tag != "html" or not doc.xpath("./body"):
            raise ValueError("Missing technical page.")
        schemas = []
        if key == "indus":
            for el in doc.xpath('//script[@type="application/ld+json"]'):
                if len(el.text or "") > 150_000:
                    raise ValueError("Oversized machine-readable specification.")
                schemas.append(json.loads(el.text, object_pairs_hook=_unique))
        for el in doc.xpath('//script|//style|//noscript|//iframe|//svg|//template|//dialog'
                            '|//*[@hidden]|//*[@aria-hidden="true"]'):
            if el.getparent() is not None:
                el.drop_tree()
        for el in doc.xpath("//*[@style]"):
            if re.search(r"(?:display\s*:\s*none\b|visibility\s*:\s*hidden\b)", el.get("style"), re.I):
                el.drop_tree()
        rows = list(_HANDLERS[key](p, doc, schemas))
        if not 1 <= len(rows) <= 128:
            raise ValueError("Missing or oversized fittings catalogue.")
        keys = set()
        for item in rows:
            record = Record.model_validate(item)
            keys.add(record.reference or record.products)
        if len(keys) != len(rows):
            raise ValueError("Duplicate model or product.")
        return rows
    except Exception as exc:
        raise ValueError(f"Cannot verify public fittings source {sid}.") from exc


def collect(cache):
    """Offline review only. Keep the receipt's original URL, digest and date."""
    from hashlib import sha256

    from cepa.discovery.contracts import dataset

    receipts = json.loads((cache / "receipts.json").read_bytes(), object_pairs_hook=_unique)
    index = json.loads((cache / "index.json").read_bytes(), object_pairs_hook=_unique)
    if set(receipts) != set(_PUBLISHERS):
        raise ValueError("Incomplete fittings receipt set.")
    output = {"version": 1, "sources": [], "records": []}
    for spec in feeds():
        sid = spec["id"]
        receipt = receipts[sid]
        digest = receipt["sha256"]
        if (receipt["url"] != spec["url"] or not re.fullmatch("[0-9a-f]{64}", digest)
                or index.get(digest) != digest):
            raise ValueError("Incorrect fittings source or raw data location.")
        with (cache / digest).open("rb") as raw:
            body = raw.read(_LIMIT + 1)
        if sha256(body).hexdigest() != digest:
            raise ValueError("Mismatched fittings source digest.")
        source = {k: spec[k] for k in ("id", "url", "kind", "title", "publisher")}
        output["sources"].append(dict(source, checked=receipt["checked"], sha256=digest))
        output["records"].extend(parse(sid, body))
    dataset(output, prefix="fittings")
    return output


if __name__ == "__main__":
    import argparse
    from hashlib import sha256
    from pathlib import Path
    from tempfile import NamedTemporaryFile

    parser = argparse.ArgumentParser(description="Replay captured public fittings listings offline.")
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    payload = collect(args.cache)
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    with NamedTemporaryFile(dir=args.out.parent, delete=False) as temp:
        temp.write(encoded)
    Path(temp.name).replace(args.out)
    print(f"{len(payload['sources'])} sources, {len(payload['records'])} rows, SHA256 {sha256(encoded).hexdigest()}")
