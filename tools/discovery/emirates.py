"""Fujairah Chamber factory activities and first-party UAE product catalogues.

These sources describe listed activities and manufacturer statements. Every
dimension belongs to its own product block. Material options, ranges and sizes
do not imply all combinations are available.
"""
from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO
import json
import re

from lxml import html

from cepa.discovery.contracts import Record


@dataclass(frozen=True)
class Page:
    key: str
    firm: str
    city: str
    url: str
    section: str

    @property
    def sid(self):
        return "emirates:" + self.key

    def row(self, labels, locator):
        return dict(source=self.sid, country="AE", name=self.firm, city=self.city,
                    role="manufacturer", website=self.url, products=labels,
                    scope="product", status="listed", locator=locator)


_FU = "Fujairah"
_UQ = "Umm Al Quwain"
_USI = "United Steel Industries"
_USI_BASE = "https://www.usi.ae/"
_EDITION = "e90597480a84b45f737d1d2c6c913c3128e991b606221d0ec3dd9b2411e50126"
_CHAMBER = Page("fu-fcci-2025-26", "Fujairah Chamber of Commerce & Industry", _FU,
                "https://fujairahdirectory.com/directory-2025-2026/Fujairah-Chamber-Business-Directory-2025-2026.pdf",
                "Business Directory 2025–2026 · Factories")
_PAGES = (
    _CHAMBER,
    Page("fu-ahli", "Al Ahli Plastic Industries", _FU,
         "https://www.alahliplastics.com/index.php/products/", "Packaging products and protective films"),
    Page("fu-epi", "Emirates Plastic Industries", _FU, "https://www.epiuae.com/", "Polypropylene bags"),
    Page("fu-iqc", "Industrial Quarry & Cement", _FU, "https://iqc-uae.com/", "Quarry product sizes"),
    Page("fu-usi-rod", _USI, _FU, _USI_BASE + "wire-rod.html", "Wire rod and rebar in coils"),
    Page("fu-usi-bar", _USI, _FU, _USI_BASE + "reinforcement-bar.html", "Reinforcing bars"),
    Page("uq-prime", "Prime Plastic Industry LLC", _UQ,
         "https://primeplasticindustry.com/products.html", "High pressure UPVC pipes and fittings"),
    Page("uq-interpack", "International Plastics Industries & Packing Materials Co. L.L.C.", _UQ,
         "https://www.interpackuae.com/", "Foam packaging"),
    Page("uq-tube", "Mideast Metals FZCO", _UQ, "https://www.mideastmetal.com/tube-mill",
         "INOXIUM TUBI ornamental stainless steel tubes"),
)
_PUBLISHERS = {page.sid: page for page in _PAGES}
_LIMIT = 4_000_000


def feeds():
    for page in _PAGES:
        spec = dict(id=page.sid, countries=["AE"], kind="company", publisher=page.firm,
                    url=page.url, title=page.firm + " · " + page.section, profile=True)
        if page == _CHAMBER:
            # Date of this immutable PDF edition, never reset by a subsequent GET.
            spec.update(kind="trade_body", profile=False, published="2026-11-17")
        yield spec


def _text(node):
    return " ".join(" ".join(node.itertext()).split())


def _one(values):
    if len(values) != 1:
        raise ValueError("Missing or ambiguous catalogue block.")
    return values[0]


def _require(text, *phrases):
    if any(not re.search(r"(?<!\w)" + re.escape(p) + r"(?!\w)", text, re.I) for p in phrases):
        raise ValueError("Publisher, location or product evidence changed.")


def _section(root, tag, title):
    return _one([h.getparent() for h in root.iter(tag) if _text(h) == title])


def _ahli(p, root):
    _require(_text(root), "Al Ahli Plastic Industries Factory: PO Box 245 Fujairah",
             "The pallet covers we manufacture")
    # Field headings use the issuer's spelling. Maximum widths and thicknesses
    # and the HDPE bag range are deliberately not promoted to individual SKUs.
    for title, heading, label in (
        ("Construction Rolls", "rolls are made up of polyethylene sheets", "Polyethylene construction rolls"),
        ("Barrier Tapes", "range of barrier tapes", "Barrier tapes"),
        ("Ductiles Iron Sleeves", "anti-corrosion sleeves for ductile iron pipes come in blue or black colors "
         "and a standard thickness of 250 microns", "Anti-corrosion sleeves for ductile iron pipes 250 micron"),
        ("Pallet Covers", "stretch, heat shrinkable and UV treated", "UV treated heat shrink pallet covers"),
        ("Lamination Grade Film", "LDPE and LLDPE", "LDPE and LLDPE lamination grade film"),
        ("Aluminium Lids", "aluminum Lids are available", "Aluminium lids"),
        ("Shopping Bags", "printed shopping bags", "Printed shopping bags"),
        ("Courier Bags", "multi-layer printed courier bags", "Multi-layer printed courier bags"),
        ("HD Shopping Bags", "High density polyethylene bags", "HDPE shopping bags"),
        ("Agriculture Film", "UV stabilized agriculture films have a standard thickness of 200 microns",
         "UV stabilized agricultural film 200 micron"),
        ("Fertilizer Bags", "UV stabilized fertilizer bags", "UV stabilized fertilizer bags"),
        ("Multi-Layer Polyethylene Tubes", "multi-layer tubes", "Multi-layer polyethylene tubes"),
    ):
        block = _section(root, "h5", title)
        _require(_text(block), heading)
        yield p.row([label], "Products · " + title + " · description")


def _epi(p, root):
    _require(_text(root), "production of polypropylene products based in Fujairah")
    block = _section(root, "h2", "Our Cutting-Edge Products")
    _require(_text(block), "produce a wide range of polypropylene bags", "polypropylene products with color printing")
    yield p.row(["Polypropylene bags"], "Our Cutting-Edge Products · bag production")


def _iqc(p, root):
    _require(_text(root), "Al Towain - Fujairah", "We produce different sizes of limestone aggregates")
    for title, label in (("AGGREGATES", "Limestone aggregates"), ("Sand", "Sand"), ("Road Base", "Road base")):
        block = _section(root, "h3", title)
        sizes = _text(_one(block.xpath("./div")))
        values = [v.strip() for v in sizes.split(",")]
        if not 1 <= len(values) <= 24 or len(set(values)) != len(values):
            raise ValueError("Ambiguous size list.")
        for value in values:
            m = re.fullmatch(r"(0|[1-9]\d{0,2})-([1-9]\d{0,2}) mm", value)
            if not m or int(m[1]) >= int(m[2]):
                raise ValueError("Invalid quarry grade.")
        yield p.row([label, *(label + " " + v for v in values)],
                    "Products · " + title + " · " + ", ".join(values))


def _rod(p, root):
    section = _section(root, "h1", "Wire Rod and Rebar in Coils")
    _require(_text(section), "carbon steel wire rod", "Wire rods are manufactured equivalent to SAE grades")
    values = _one([_text(row[1]) for row in section.xpath(".//tr")
                   if len(row) == 2 and _text(row[0]) == "Product Size"])
    sizes = re.fullmatch(r"Wire rods - ([\d., ]{1,120}) mm Rebar in coil - ([\d., ]{1,120}) mm", values)
    if not sizes:
        raise ValueError("Unrecognized wire / rebar split.")
    # SAE equivalents are not attached to specific dimensions.
    for col, label in enumerate(("Carbon steel wire rod", "Rebar in coil"), 1):
        options = [s.strip() for s in sizes[col].split(",")]
        if (not 1 <= len(options) <= 32 or len(set(options)) != len(options)
                or not all(re.fullmatch(r"[1-9]\d?(?:\.\d{1,2})?", s) for s in options)):
            raise ValueError("Invalid mill dimensions.")
        yield p.row([label, *(f"{label} {s} mm" for s in options)], "Product Size · " + label)


def _bar(p, root):
    block = _section(root, "h1", "Reinforcing Bars")
    _require(_text(block), "Rebar will be manufactured as per BS4449; 2005 Grade Grade B500B",
             "ribbed weldable reinforcing steel")
    yield p.row(["B500B ribbed reinforcing steel bars", "B500B steel rebar"],
                "Reinforcing Bars · Specification · B500B")


def _prime(p, root):
    _require(_text(root), "Prime UPVC high pressure pipes are manufactured", "Prime UPVC Pipes and Fittings")
    block = _section(root, "h4", "Metric Standard (Millimeter Size)")
    _require(_text(block), "High Pressure Pipes : DIN 8061/8062", "High Pressure Fittings : DIN 8063")
    lengths = _text(_section(root, "h4", "Colour & Length"))
    _require(lengths, "all pipes are manufactured in 4mtr, 5.80mtr & 6.00mtr length")
    pipe = "UPVC high pressure pipes"
    yield p.row([pipe, *(f"{pipe} {n} m" for n in ("4", "5.8", "6"))],
                "Metric Standard · pipes DIN 8061/8062 · Colour & Length")
    yield p.row(["UPVC high pressure fittings"], "Metric Standard · fittings DIN 8063")


def _interpack(p, root):
    _require(_text(root), "manufacturing and trading licenses", "As a manufacturer", "Polystyrene foam products",
             "Umm Al Quwain United Arab Emirates")
    # The site also lists paper and film products. Its manufacturing role for
    # these lines is unclear, so only the named foam product groups are used.
    for title in ("FOAM TRAY", "FOAM BOXES", "FOAM PLATE", "FOAM BOWLS", "FOAM CUPS"):
        _section(root, "h4", title)
        yield p.row([title.capitalize()], "Product Categories · " + title)


def _tube(p, root):
    _require(_text(root), "Stainless Steel tubes and pipes making factory",
             "factory with a new brand name of INOXIUM TUBI is located in Umm Al Quwain")
    for shape in ("round", "rectangle", "square"):
        title = f"STAINLESS STEEL {shape.upper()} TUBES (ORNAMENTAL)"
        block = _section(root, "h4", title)
        _require(_text(block), "GRADES: 201, 304, 316L SIZE RANGE")
        label = f"Ornamental {shape} stainless steel tubes"
        yield p.row([label, *(f"{grade} {label}" for grade in ("201", "304", "316L"))],
                    "SS Tube Mill · " + title + " · Grades")


_HANDLERS = {"fu-ahli": _ahli, "fu-epi": _epi, "fu-iqc": _iqc, "fu-usi-rod": _rod, "fu-usi-bar": _bar,
             "uq-prime": _prime, "uq-interpack": _interpack, "uq-tube": _tube}


# Pinned member headings, activity checks and reviewed product normalizations.
# Never derive a product or role from a company name or a nearby listing.
_FACTORIES = {
    49: (
        ("ABDUL KHALIQ GLUING MATERIAL INDUSTRY L.L.C",
         "Adhesive materials manufacturing", ["Adhesive materials"]),
        ("AL AMER ELECTRICAL BOARDS MANUFACTRING FUJAIRAH BRANCH LLC - SPC",
         "Electrical distribution boards manufacturing", ["Electrical distribution boards"]),
    ),
    50: (
        ("AL MULLA INDUSTRIES (L.L.C)",
         "Tissues and napkins manufacturing", ["Tissues", "Napkins"]),
        ("AL RAYAN BOATS FACTORY",
         "Inflatable boats and rafts manufacturing", ["Inflatable boats", "Inflatable rafts"]),
        ("AL SAHARA PLASTIC PIPES IND LLC",
         "Plastic pipes manufacturing", ["Plastic pipes"]),
        ("AL SAQR IND . LLC FUJAIRAH BRANCH 1",
         "soap manufacturing - detergents&disinfectants manufacturing", ["Soap", "Detergents"]),
        ("ALFCO METALIC FURNITURE MANUFACTURING",
         "Manufacture of metalic furniture", ["Metal furniture"]),
        ("ALSEEM FISH NET MUNUFACTURING",
         "Fish net munufacturing", ["Fishing nets"]),
        ("ANSAF ABHESIVE MATERIALS MANUFACTURING",
         "Adhesive materials manufacturing", ["Adhesive materials"]),
    ),
    51: (
        ("CHEMCON INTERNATIONAL LLC",
         "Adhesive mateials manufacturing - insulation materials manufacturing",
         ["Adhesive materials", "Insulation materials"]),
        ("DELTA READY MIX",
         "Readymixd concrete manufacturing", ["Ready-mixed concrete"]),
        ("EAST COAST ICE & REFREGIRATION",
         "Dry Ice Manufacturers", ["Dry ice"]),
        ("ECO GROW FZC",
         "Manufacturing lab grown diamond", ["Lab-grown diamonds"]),
        ("EMIRATES ENGINEERING SERVICES & FACTORIES L L C",
         "Steel Structures Manufacturing", ["Steel structures"]),
        ("ENOC LUBRICANTS AND GREASE MANUFACTURING PLANT LLC",
         "Grease manufactring - lubricants manufacturing", ["Grease", "Lubricants"]),
        ("FALCON ROPE & METAL ENGINEERING LLC",
         "Plastic ropes manufacturing/ metal products manufacturing", ["Plastic ropes"]),
    ),
    52: (
        ("G R C DESIGNING FACTORY L.L.C",
         "Fiber glass cement products manufacturing", ["Glass fibre cement products"]),
        ("GARGI INDUSTRIES EMIRATES FZC",
         "Manufacturing & trading of foundry fluxs & resins", ["Foundry fluxes", "Foundry resins"]),
        ("GHADEER MINERAL WATER CO LLC",
         "Paper handkerchiefs , towels , and serviettes manufacturing",
         ["Paper handkerchiefs", "Paper towels", "Paper serviettes"]),
        ("GHOFRAN ARTICIAL STONE LLC",
         "Artificial Bricks Manufacturing", ["Artificial bricks"]),
        ("GULF CONCRETE & BLOCKS (FUJAIRAH BRANCH)",
         "Ready mixed concrete manufacturing", ["Ready-mixed concrete"]),
        ("GULF READY MIX FUJAIRAH LLC",
         "Ready Mixed Concrete Manufacturing", ["Ready-mixed concrete"]),
        ("HOIRH OF THE POTTERY INDUSTRY",
         "Ceramics Ware Manufacturing", ["Ceramic ware"]),
        ("INTERNATIONAL PLASTIC INDUSTRIES LLC",
         "Plastic cover manufacturing", ["Plastic covers"]),
        ("J.K WHITE CEMENT FUJAIRAH LLC",
         "White cement manufacturing", ["White cement"]),
        ("KASIR AL AMWAJ BOATS FACTORY",
         "Building of fiber glass boats", ["Fibreglass boats"]),
        ("LAFARGE EMIRATES CEMENT L.L.C FUJAIRAH BRANCH",
         "Clinkers and hydraulic Cement Manufacturing", ["Cement clinker", "Hydraulic cement"]),
        ("LILIAT ALSHARQ TISSUES INDUSTRY LLC",
         "Paper handkerchiefs , towels , and serviettes , manufacturing",
         ["Paper handkerchiefs", "Paper towels", "Paper serviettes"]),
    ),
    53: (
        ("MARHABANI TRAPENT WORKSHOP",
         "Fish net manufacturing", ["Fishing nets"]),
        ("NATIONAL READYMIX CONCRETE CO LLC FUJAIRAH BRANCH",
         "Ready mixed concrete manufacturing", ["Ready-mixed concrete"]),
        ("NEWTEC CEMENT FACTORY",
         "Clinkers and hydraulic cements manufacturing", ["Cement clinker", "Hydraulic cement"]),
        ("NICO CRAFT L.L.C (FUJ.BRANCH)",
         "Building of metal boats", ["Metal boats"]),
        ("ORYX MIX CONCRETE PRODUCTS LLC BRANCH",
         "Ready-mix and dry-mix concrete and mortars manufacturing",
         ["Ready-mix concrete", "Dry-mix concrete", "Mortars"]),
        ("POWER INTERNATIONAL LLC",
         "Lime manufacturing-exporting", ["Lime"]),
        ("SAYEEDTI KITCHEN LLC - SPC BR 1",
         "KITCHEN Furniture Manufacturing", ["Kitchen furniture"]),
        ("SIJI READY MIX DIBBA BR LLC",
         "Ready mix and dry mix concrete and motars maunfacturing",
         ["Ready-mix concrete", "Dry-mix concrete", "Mortars"]),
        ("SIJI REDY MIX L.L.C.",
         "Ready Mixed Concrete Manufacturing - CONSTRUCTION CHEMICALS MANUFACTURING", ["Ready-mixed concrete"]),
    ),
    54: (
        ("THE FIRECLAY FACTORY LLC",
         "Ceramic tiles and sanitary ware manufacturing", ["Ceramic tiles", "Sanitary ware"]),
        ("UNITED COOLING & HEATING",
         "Water coolers manufacturing - electrical water heaters manufacturing",
         ["Water coolers", "Electric water heaters"]),
    ),
}


def _members(page):
    # The edition has three columns. Contact details and the Arabic text
    # layer use different fonts. Use only adjacent English activity lines
    # within a bounded vertical interval in the same column as each heading.
    cards = []

    def visitor(text, cm, tm, font, size):
        value = " ".join(text.split())
        if not value or not value.isascii() or re.search(r"\d{3}|@|www\.", value, re.I):
            return
        family = font.get("/BaseFont", "") if font else ""
        x = round(tm[4] * cm[0] + tm[5] * cm[2] + cm[4], 1)
        y = round(tm[4] * cm[1] + tm[5] * cm[3] + cm[5], 1)
        if y < 45:
            return
        prev = cards[-1] if cards and abs(cards[-1]["x"] - x) < 1 else None
        if family.endswith("BarlowSemiCondensed-Bold") and round(size, 2) == 10.13:
            if prev and not prev["activity"] and 0 < prev["y"] - y < 12:
                prev["name"] += " " + value
            else:
                cards.append(dict(x=x, y=y, name=value, activity=[]))
        elif (family.endswith("BarlowSemiCondensed-SemiBold") and round(size, 2) == 8.39
              and prev and 10 < prev["y"] - y < 70):
            prev["activity"].append(value)

    text = page.extract_text(visitor_text=visitor)
    _require(text, "Factories")
    return cards


def _factories(body):
    if sha256(body).hexdigest() != _EDITION:
        raise ValueError("Unreviewed Chamber issue.")
    from pypdf import PdfReader

    pdf = PdfReader(BytesIO(body))
    if len(pdf.pages) != 64 or pdf.metadata.creation_date.date().isoformat() != "2026-11-17":
        raise ValueError("Unexpected directory layout.")
    for pg, expected in _FACTORIES.items():
        cards = _members(pdf.pages[pg - 1])
        for name, activity, labels in expected:
            card = _one([c for c in cards if c["name"] == name])
            _require(" ".join(card["activity"]), activity)
            locator = f"Factories · PDF p. {pg} · English business activity"
            yield dict(source=_CHAMBER.sid, country="AE", city=_FU, name=card["name"],
                       role="manufacturer", scope="product", status="listed", products=list(labels),
                       locator=locator, published="2026-11-17")


def _visible(body):
    doc = html.fromstring(body.decode("utf-8-sig"), parser=html.HTMLParser(no_network=True))
    if doc.tag != "html":
        raise ValueError("Missing document.")
    for el in doc.xpath('//script|//style|//noscript|//iframe|//svg|//template|//dialog'
                        '|//*[@hidden]|//*[@aria-hidden="true"]'):
        if el.getparent() is not None:
            el.drop_tree()
    for el in doc.xpath("//*[@style]"):
        if re.search(r"display\s*:\s*none\b|visibility\s*:\s*hidden\b", el.get("style"), re.I):
            el.drop_tree()
    return _one(doc.xpath("./body"))


def parse(sid: str, body: bytes) -> list[dict]:
    if (not isinstance(sid, str) or sid not in _PUBLISHERS or not isinstance(body, bytes)
            or not 0 < len(body) <= (_LIMIT if sid == _CHAMBER.sid else 2_000_000)):
        raise ValueError("Unknown or oversized Emirates source.")
    page = _PUBLISHERS[sid]
    try:
        if page == _CHAMBER:
            rows = list(_factories(body))
        else:
            root = _visible(body)
            text = _text(root)
            _require(text, page.firm, page.city)
            if re.search(r"\b(?:withdrawn|discontinued|no longer|ceased|out of business|"
                         r"do not manufacture|temporarily unavailable|permanently closed)\b", text, re.I):
                raise ValueError("Review changed product availability.")
            rows = list(_HANDLERS[page.key](page, root))
        if not 1 <= len(rows) <= 128:
            raise ValueError("Empty or oversized catalogue.")
        keys = set()
        for item in rows:
            record = Record.model_validate(item)
            keys.add((record.name, record.products))
        if len(keys) != len(rows):
            raise ValueError("Duplicate listing.")
        return rows
    except Exception as exc:
        raise ValueError(f"Cannot verify public Emirates source {sid}.") from exc


def _unique(items):
    obj = dict(items)
    if len(obj) != len(items):
        raise ValueError("Duplicate JSON field.")
    return obj


def collect(cache):
    """Offline review only. Keep the receipt's original URL, digest and date."""
    from cepa.discovery.contracts import dataset

    receipts = json.loads((cache / "receipts.json").read_bytes(), object_pairs_hook=_unique)
    index = json.loads((cache / "index.json").read_bytes(), object_pairs_hook=_unique)
    if set(receipts) != set(_PUBLISHERS):
        raise ValueError("Incomplete emirates receipt set.")
    output = {"version": 1, "sources": [], "records": []}
    for spec in feeds():
        sid = spec["id"]
        receipt = receipts[sid]
        digest = receipt["sha256"]
        if (receipt["url"] != spec["url"] or not re.fullmatch("[0-9a-f]{64}", digest)
                or index.get(digest) != digest):
            raise ValueError("Incorrect emirates source or raw data location.")
        with (cache / digest).open("rb") as raw:
            body = raw.read(_LIMIT + 1)
        if sha256(body).hexdigest() != digest:
            raise ValueError("Mismatched emirates source digest.")
        source = {k: spec[k] for k in ("id", "url", "kind", "title", "publisher", "published") if k in spec}
        output["sources"].append(dict(source, checked=receipt["checked"], sha256=digest))
        output["records"].extend(parse(sid, body))
    dataset(output, prefix="emirates")
    return output


if __name__ == "__main__":
    import argparse
    from pathlib import Path
    from tempfile import NamedTemporaryFile

    parser = argparse.ArgumentParser(description="Replay captured public Emirates listings offline.")
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    payload = collect(args.cache)
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    with NamedTemporaryFile(dir=args.out.parent, delete=False) as temp:
        temp.write(encoded)
    Path(temp.name).replace(args.out)
    print(f"{len(payload['sources'])} sources, {len(payload['records'])} rows, SHA256 {sha256(encoded).hexdigest()}")
