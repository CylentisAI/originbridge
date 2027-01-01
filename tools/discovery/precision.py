"""Narrow technical specifications from public product tables and variants.

Each parser receives just one public response. No quotes, e-mail addresses,
inventory claims, or inferred shipment origin. Replay the public evidence with
python -m tools.discovery.precision --cache PRIVATE_DIR --out proposed.json
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
import re

from lxml import html

from cepa.discovery.contracts import Record, dataset


@dataclass(frozen=True)
class Spec:
    key: str
    country: str
    name: str
    url: str
    section: str

    @property
    def sid(self):
        return "precision:" + self.key

    def feed(self):
        return dict(id=self.sid, countries=[self.country], kind="company", publisher=self.name,
                    title=f"{self.name} · {self.section}", url=self.url, profile=True)

    def row(self, product, locator, *, role="unknown", reference="", published=None):
        row = dict(source=self.sid, country=self.country, name=self.name, website=self.url,
                   scope="product" if product else "identity", products=[product] if product else [],
                   locator=locator, status="listed", role=role)
        if reference:
            row["reference"] = reference
        if published:
            row["published"] = published
        return row


_REACHEM = "https://reachem.cl/"
_LUXE = "https://en.luxepackkorea.com/product/"
_DOOCO = "https://dooco.co.kr/en/product/by%20Packaging?tag=Airless&page={}&limit=16&menu_id=5"
_SPECS = (
    Spec("cl-reachem", "CL", "Reachem", _REACHEM + "producto/frasco-airless-transparente-diferentes-tamanos/",
         "Airless PET · size variants"),
    Spec("cl-reachem-site", "CL", "Reachem", _REACHEM + "quienes-somos/", "Quiénes Somos · Chile"),
    Spec("kr-luxe-essence", "KR", "LUXEPACK KOREA Co., Ltd.",
         _LUXE + "airless-essence-pump-30-50mldc/43423/?cate_no=1465&display_group=1", "Airless essence · 43423"),
    Spec("kr-luxe-foil", "KR", "LUXEPACK KOREA Co., Ltd.",
         _LUXE + "pp-white-n-jumbo-airless-bottle-153050ml-silver-line-foil/213/", "Airless · silver line · 213"),
    Spec("kr-luxe-white", "KR", "LUXEPACK KOREA Co., Ltd.",
         _LUXE + "pp-white-jumbo-airless-bottlewhite-airless-pump-50ml/246/", "Airless · white pump · 246"),
    Spec("kr-luxe-gold", "KR", "LUXEPACK KOREA Co., Ltd.",
         _LUXE + "pp-white-jumbo-airless-bottlegold-line-cap-airless-pump-50ml/245/display/1/",
         "Airless · gold line cap · 245"),
    *(Spec("kr-dooco-" + str(i), "KR", "DOOCO Co., Ltd.", _DOOCO.format(i),
           f"Airless range · PP and PETG bottles · page {i}") for i in (1, 2)),
    Spec("in-rac", "IN", "RAC Extrusions Limited", "https://racextrusions.in/product/aluminium-structural-glazing/",
         "Structural glazing · curtain wall sections"),
    Spec("ae-katco", "AE", "Khalid Al Arabid RT Co LLC", "https://katco.ae/products",
         "KATCO · aluminium system series"),
    Spec("ae-dinco", "AE", "Dinco Trading LLC", "https://dinco.ae/aluminium-extruded-sections/",
         "Extruded sections · alloy designation"),
    Spec("in-magnus", "IN", "Magnus Sourcing LLP", "https://magnussourcing.com/parts/valve-body-castings/",
         "Valve body castings · sourcing network"),
    Spec("in-parikh", "IN", "Parikh Metacast",
         "https://www.parikhmet.com/outlet-valve-body-castings-manufacturer-india.php",
         "Valve body casting examples · size and class"),
    Spec("in-raimac", "IN", "Raimac Technocast", "https://raimactechnocast.com/valve-components/",
         "Valve components · OEM drawing and material"),
)
_LOOKUP = {s.sid: s for s in _SPECS}
_LIMIT = 2_000_000


def feeds():
    for spec in _SPECS:
        yield spec.feed()


def _text(node):
    return " ".join(" ".join(node.itertext()).split())


def _one(nodes):
    if len(nodes) != 1:
        raise ValueError("Missing or ambiguous public catalogue field.")
    return nodes[0]


def _require(value, *terms):
    if not all(term.casefold() in value.casefold() for term in terms):
        raise ValueError("Unrecognised product or publisher.")


def _table(table):
    fields = {}
    for tr in table.xpath(".//tr"):
        cells = tr.xpath("./th|./td")
        if len(cells) != 2:
            raise ValueError("Unexpected public table columns.")
        key, value = map(_text, cells)
        if key in fields:
            raise ValueError("Duplicate public table fields.")
        fields[key] = value
    return fields


def _revision(doc):
    # Use the publisher's dated revision, including on unchanged replays.
    raw = _one(doc.xpath('//meta[@property="og:updated_time" or @property="article:modified_time"]/@content'))
    stamp = datetime.fromisoformat(raw)
    if not stamp.tzinfo:
        raise ValueError("Expected a timezone-aware publisher timestamp.")
    return stamp.date().isoformat()


def _unique_keys(items):
    data = dict(items)
    if len(data) != len(items):
        raise ValueError("Repeated JSON field.")
    return data


def _reachem(spec, doc):
    if _one(doc.xpath('//link[@rel="canonical"]/@href')) != spec.url:
        raise ValueError("Unexpected Reachem product.")
    if spec.key == "cl-reachem-site":
        _require(_text(doc), "Quiénes Somos - Reachem", "proveedor de confianza en Chile")
        yield spec.row(None, "Quiénes Somos · supplier location in Chile")
        return
    revised = _revision(doc)
    product = _one(doc.xpath('//*[@id="product-37104"]'))
    title = _text(_one(product.xpath('.//h1')))
    if title != "Frasco Airless Transparente Diferentes Tamaños":
        raise ValueError("Product has changed.")
    details = _text(_one(product.xpath('.//*[contains(@class,"woocommerce-Tabs-panel--description")]')))
    # Require an explicit material for the bottle and an included pump and
    # cover. "Airless" alone does not prove that either is sold with it.
    _require(details, "El frasco airless transparente", "Material: PET transparente de alta calidad",
             "Tecnología airless:", "Bomba dispensadora: Precisa y de fácil uso",
             "Base y tapa: En color blanco")
    conflicts = r"\b(?:sin (?:tapa|bomba)|por separado|no incluid[oa]s?|opcional(?:es)?|PET-?G|PP|HDPE|ABS|PMMA)\b"
    if re.search(conflicts, details, re.I) or details.casefold().count("material:") != 1:
        raise ValueError("The assembled product is uncertain.")
    capacities = re.search(r"Capacidades disponibles:\s*([\d, cy]+)\.", details, re.I)
    if not capacities:
        raise ValueError("Variant sizes missing.")
    listed = set(re.findall(r"\b[1-9]\d{0,3}cc\b", capacities[1]))
    form = _one(product.xpath('.//form[@data-product_variations and @data-product_id="37104"]'))
    if form.get("action") != spec.url:
        raise ValueError("Unexpected variant form.")
    # Only read the visible model selector and the catalogue data used to
    # populate it. Never submit a form or follow a link in the variant JSON.
    menu = _one(form.xpath('.//select[@name="attribute_tamano"]'))
    options = []
    for option in menu.xpath("./option[@value]"):
        if option.get("value"):
            if option.get("value") != _text(option) or option.get("disabled") is not None:
                raise ValueError("Unconfirmed variant selector.")
            options.append(option.get("value"))
    if not listed or sorted(options) != sorted(listed):
        raise ValueError("Product description and variant selector disagree.")
    value = form.get("data-product_variations")
    if len(value) > 500_000:
        raise ValueError("Product options too large.")
    variants = json.loads(value, object_pairs_hook=_unique_keys)
    if not isinstance(variants, list) or not 1 <= len(variants) <= 50:
        raise ValueError("Missing variation table.")
    sizes, codes, ids = set(), set(), set()
    for entry in variants:
        attributes = entry["attributes"]
        if set(attributes) != {"attribute_tamano"}:
            raise ValueError("Additional variation dimensions require review.")
        size, ref, vid = attributes["attribute_tamano"], entry["sku"], entry["variation_id"]
        if (size not in listed or size in sizes or not re.fullmatch(r"FRA\d{8}", ref) or ref in codes
                or type(vid) is not int or not 0 < vid < 10**10 or vid in ids):
            raise ValueError("Unknown or ambiguous size, SKU or variation.")
        sizes.add(size)
        codes.add(ref)
        ids.add(vid)
        if (entry["variation_is_active"] is not True or entry["variation_is_visible"] is not True
                or entry["is_virtual"] is not False or entry["is_downloadable"] is not False
                or entry["is_purchasable"] is not True or entry["is_in_stock"] is not True
                or entry.get("variation_description", "").strip()):
            continue
        ml = size.removesuffix("cc")
        yield spec.row(f"{ml}ml transparent airless PET bottle with dispensing pump and white cap",
                       f"Frasco Airless Transparente · product 37104 · size {size} · variation {vid} · SKU {ref}",
                       reference=ref, published=revised)
    if sizes != listed:
        raise ValueError("Incomplete size-to-SKU mapping.")


def _luxe(spec, doc):
    _require(_text(doc), "LUXEPACK KOREA Co., Ltd.", "Incheon, Korea")
    table = _one(doc.xpath('//div[contains(@class,"xans-product-detaildesign")]/table'))
    fields = _table(table)
    _require(fields["Product"], "Airless")
    code = fields["Product Code"]
    materials = re.fullmatch(
        r"Bottle : (PP|PET-G|PETG|PET) / Pump : (PP|OTHER) / (?:Overcap|Protective Cap) : (PP|PET-G|PETG|PET)",
        fields["Material"])
    if not (re.fullmatch(r"P[0-9A-Z]{7}", code) and materials
            and re.fullmatch(r"[1-9]\d{0,3}(?:,\d{1,4}){0,9}ml", fields["Capacity(ml)"])):
        raise ValueError("Unrecognised product code, packaging material or capacity.")
    # Do not transfer PP from the pump to the PETG bottle.
    material = materials[1].replace("PET-G", "PETG")
    capacities = fields["Capacity(ml)"][:-2].split(",")
    dimensions = {}
    pattern = r"(?:(\d{1,4})ml - )?D : (\d{1,3}(?:\.\d+)?)mm / H : (\d{1,3}(?:\.\d+)?)mm"
    for matched in re.finditer(pattern, fields["Dimensions"]):
        size, diameter, height = matched.groups()
        size = size or (capacities[0] if len(capacities) == 1 else None)
        if not size or size in dimensions:
            raise ValueError("Unbound product dimensions.")
        dimensions[size] = (diameter, height)
    if sorted(capacities) != sorted(dimensions) or re.sub(pattern, "", fields["Dimensions"]).strip():
        raise ValueError("Capacity and dimensions do not agree.")
    for size, (diameter, height) in dimensions.items():
        product = f"{size}ml {material} airless bottle with pump"
        locator = f"Product {code} · capacity {size}ml · bottle {material} · D {diameter}mm × H {height}mm"
        yield spec.row(product, locator, reference=code)


def _dooco(spec, doc):
    page = int(spec.key.split("-")[-1])
    first, last = 1 + 16 * (page - 1), 16 * page
    _require(_text(doc), "DOOCO Co., Ltd.", "Incheon, South Korea", f"{first} ~ {last} 개 표시")
    cards = doc.xpath('//a[starts-with(@href,"/product_detail/")]')
    if len(cards) != 16:
        raise ValueError("Unexpected DOOCO page size.")
    for card in cards:
        code = _text(_one(card.xpath(".//h3")))
        text = _text(_one(card.xpath(".//p")))
        if not re.fullmatch(r"A\d{2}-\d{4}", code) or not card.xpath('.//span[normalize-space(.)="Airless"]'):
            continue
        # This is a catalogue of assembled containers. The group name alone
        # cannot determine the bottle polymer, pump mechanism or material.
        match = re.fullmatch(
            r"(PP|PETG) Airless (?:Round type )?Bottle(?: \(Disk type, 숄더 A/B형 선택 가능\)| (\d{1,3})ml)",
            text, re.I)
        if not match:
            continue
        volume = re.findall(r"\bVolume\s*:\s*([1-9]\d{0,2}) mL\b", _text(card))
        if len(volume) != 1 or (match[2] and match[2] != volume[0]):
            raise ValueError("Inconsistent product size.")
        yield spec.row(f"{volume[0]}ml {match[1].upper()} airless bottle",
                       f"Airless catalogue · page {page} · {code} · volume {volume[0]}ml", reference=code)


def _rac(spec, doc):
    """Stock section numbers are distinct from made-to-order temper and finish options."""
    _require(_text(doc), "RAC Extrusions Limited", "Sampla, Haryana")
    block = _one(doc.xpath('//div[contains(@class,"woocommerce-Tabs-panel--description")]'))
    _require(_text(block), "RAC Extrusions makes the aluminium sections behind a structural glazing facade",
             "We press them in 6063 alloy", "What RAC supplies")
    table = _one(block.xpath('./h3[normalize-space(.)="What RAC supplies"]/following-sibling::table[1]'))
    controls = _table(table)
    if controls.get("Item") != "RAC supply" or controls.get("Alloy") != "6063":
        raise ValueError("Alloy is ambiguous.")
    _require(controls.get("Temper", ""), "T6 to your specification", "T6 solution treated and artificially aged")
    _require(controls.get("Finish", ""), "Mill finish")
    heading = _one(block.xpath('./h3[starts-with(normalize-space(.),"Curtain wall sections, from the ")]'))
    edition = re.fullmatch(r"Curtain wall sections, from the (20\d\d) catalogue", _text(heading))
    revised = _revision(doc)
    if not edition or edition[1] != revised[:4]:
        raise ValueError("Section catalogue and publisher revision do not agree.")
    # The catalogue offers these options to specification. A section ID is
    # a geometry identifier only. No variant, stock holding or die is assumed.
    yield spec.row("6063 T6 mill finish architectural aluminium extrusion profiles for curtain walls",
                   "What RAC supplies · made-to-drawing alloy, temper and finish options",
                   role="manufacturer", published=revised)
    sections = _one(heading.xpath("./following-sibling::table[1]"))
    rows = sections.xpath(".//tr")
    if not 2 <= len(rows) <= 81 or [_text(x) for x in rows[0].xpath("./th|./td")] != [
            "Section", "Depth and width", "Wall", "Weight"]:
        raise ValueError("Unexpected profile section columns.")
    seen = set()
    num = r"[1-9]\d{0,2}(?:\.\d{1,2})?"
    for tr in rows[1:]:
        code, size, wall, _ = map(_text, tr.xpath("./td"))
        if (not re.fullmatch(r"[0-9]{4,6}", code) or code in seen
                or not re.fullmatch(rf"{num} x {num} mm", size)
                or not re.fullmatch(r"\d{1,2}(?:\.\d{1,2})? mm", wall) or not float(wall.split()[0])):
            raise ValueError("Invalid section number or dimension.")
        seen.add(code)
        yield spec.row(f"architectural aluminium curtain wall extrusion profile {size} wall thickness {wall}",
                       f"Curtain wall table · section {code} · depth × width, wall · drawing approval required",
                       role="manufacturer", reference=code, published=revised)


def _katco(spec, doc):
    _require(_text(doc), "Khalid Al Arabid RT Co LLC", "Sharjah, UAE", "through our partner extruders",
             "Every KATCO profile is extruded")
    section = _one(doc.xpath('//section[@id="sliding"]'))
    _require(_text(section), "Sliding Window Series", "Material: 6063-T5/T6 aluminium", "Finishes: mill,")
    # 6063 T6 mill finish is specific to the sliding-window family. The
    # separate curtain-wall section does not state a specific grade/temper.
    for chip in section.xpath('.//div[@class="series-chip"]'):
        series = _text(chip)
        if not re.fullmatch(r"Sliding Window \d{1,2}(?:\.\d)? cm(?: \(Normal\)| Box Umbrella| \(New Series\))?", series):
            continue
        for temper in ("T5", "T6"):
            yield spec.row(f"6063 {temper} mill finish architectural aluminium extrusion profile {series}",
                           f"Sliding Window Series · {series} · alloy, temper and finish options")
    curtain = _one(doc.xpath('//section[@id="curtain"]'))
    _require(_text(curtain), "Curtain Wall Series", "Mullions", "transoms", "pressure plates")
    for chip in curtain.xpath('.//div[@class="series-chip"]'):
        series = _text(chip)
        if series in {"Curtain Wall Series 50 mm", "Curtain Wall Slim Series"}:
            yield spec.row(f"architectural aluminium extrusion profiles {series}",
                           f"Curtain Wall Series · {series} · specific alloy unconfirmed")


def _dinco(spec, doc):
    title = _text(_one(doc.xpath("//title")))
    _require(title, "Aluminium Profile & Extrusion Supplier in UAE | 6063-T6", "Dinco Trading LLC")
    _require(_text(_one(doc.xpath("//h1"))), "Aluminium Sections & Profiles")
    _require(_text(doc), "at our warehouses in the UAE", "Dubai Industrial City")
    yield spec.row("6063 T6 aluminium extrusion profiles",
                   "Page title · 6063-T6 · exact cross-section unconfirmed")


def _magnus(spec, doc):
    _require(_text(doc), "Magnus Sourcing LLP", "India head office")
    main = _one(doc.xpath("//main"))
    _require(_text(main), "Magnus Sourcing supplies valve body", "castings from Indian foundries",
             "Typical ranges across our supplier network", "Cast and machined valve body")
    fields = _table(_one(main.xpath('.//table[.//tr/*[normalize-space(.)="Valve types"]]')))
    if fields["Supply"] != "Raw, rough or finish machined":
        raise ValueError("Unknown machining stage.")
    _require(fields["Size range"], "DN15–DN600")
    # This is the sourcing network's range, never a claim of a stocked DN80
    # part, a pre-machined assembly or an accepted customer drawing.
    for state in ("raw", "rough machined", "finish machined"):
        yield spec.row(f"{state} valve body castings",
                       f"Spec sheet · {state} · network range about DN15–DN600 · subject to drawing")


def _parikh(spec, doc):
    _require(_text(doc), "Parikh Metacast", "manufacturer of Outlet Valve Body Castings in India",
             "We manufacture Valve Body Casting Set")
    for card in doc.xpath('//li[contains(@class,"card-container")]//div[contains(@class,"dez-info")]'):
        headings = card.xpath("./h5")
        if len(headings) != 1:
            continue
        name = _text(headings[0])
        actual = re.fullmatch(r"DN (\d{2,4}) Valve Body Australia", name)
        gtv = re.fullmatch(r"(\d{1,2})”[xX](\d{2,4})# GTV Valve Body set", name)
        if actual:
            weight = _text(_one(card.xpath("./p")))
            if not re.fullmatch(r"Weight : [0-9]+(?:\.\d+)?\s*(?:kgs|MT)", weight):
                continue
            yield spec.row(f"DN{actual[1]} valve body casting", f"Outlet valve gallery · {name} · {weight}",
                           role="manufacturer")
        elif gtv:
            yield spec.row(f"{gtv[1]} inch {gtv[2]}# GTV valve body casting set",
                           f"Outlet valve gallery · {name}", role="manufacturer")


def _raimac(spec, doc):
    _require(_text(doc), "RAIMAC Technocast is an Indian valve casting manufacturer",
             "valve bodies, bonnets and custom components", "machining and inspection")
    revision = _revision(doc)
    components = {
        "Valve Body Casting": ("Custom Grey Iron and Ductile Iron valve body castings",
                               ["grey iron valve body castings", "ductile iron valve body castings"]),
        "Cast iron butterfly valve body": ("Butterfly valve body castings manufactured to customer drawings",
                                           ["cast iron butterfly valve body castings"]),
        "Y-Type Valve Body Casting": ("Custom Y-type valve body castings manufactured according to customer drawings",
                                      ["Y-type valve body castings"]),
    }
    for title in doc.xpath("//h3"):
        key = _text(title)
        if key not in components:
            continue
        phrase, products = components[key]
        card = title.getparent().getparent()
        if len(card.xpath(".//h3")) != 1 or phrase not in _text(card):
            continue
        for product in products:
            yield spec.row(product, f"Valve components · {key} · custom OEM drawing",
                           role="manufacturer", published=revision)


def parse(sid: str, body: bytes) -> list[dict]:
    if sid not in _LOOKUP or not isinstance(body, bytes) or not 0 < len(body) <= _LIMIT:
        raise ValueError("Unknown or oversized public product source.")
    spec = _LOOKUP[sid]
    try:
        doc = html.fromstring(body.decode("utf-8-sig"), parser=html.HTMLParser(no_network=True))
        if doc.tag != "html" or not doc.xpath("./body"):
            raise ValueError("Expected a complete product page.")
        for el in doc.xpath('//script|//style|//iframe|//noscript|//svg|//template|//dialog|//*[@hidden]'
                            '|//*[@aria-hidden="true"]|//*[@style]'):
            if (el.get("style") and el.get("hidden") is None and el.get("aria-hidden") != "true"
                    and el.tag not in {"script", "style", "iframe", "noscript", "svg", "template", "dialog"}
                    and not re.search(r"(?:display\s*:\s*none\b|visibility\s*:\s*hidden\b)", el.get("style"), re.I)):
                continue
            if el.getparent() is not None:
                el.drop_tree()
        if re.search(r"(?i)\b(?:hacked|defaced) by\b|^access denied", _text(doc)):
            raise ValueError("Product page unavailable.")
        handlers = {
            "cl-reachem": _reachem, "kr-luxe": _luxe, "kr-dooco": _dooco, "in-rac": _rac,
            "ae-katco": _katco, "ae-dinco": _dinco, "in-magnus": _magnus, "in-parikh": _parikh,
            "in-raimac": _raimac,
        }
        handler = handlers["-".join(spec.key.split("-")[:2])]
        rows = list(handler(spec, doc))
        if not 1 <= len(rows) <= 128:
            raise ValueError("Missing or unexpected technical table.")
        unique = set()
        for row in rows:
            record = Record.model_validate(row)
            unique.add((record.products, record.reference))
        if len(unique) != len(rows):
            raise ValueError("Ambiguous catalogue rows.")
        return rows
    except Exception as exc:
        raise ValueError(f"Cannot verify technical source {sid}.") from exc



def collect(cache: Path) -> dict:
    """Replay a reviewed set of receipts. Never assign a new check date."""
    receipts = json.loads((cache / "receipts.json").read_bytes(), object_pairs_hook=_unique_keys)
    index = json.loads((cache / "index.json").read_bytes(), object_pairs_hook=_unique_keys)
    if set(receipts) != set(_LOOKUP):
        raise ValueError("Incomplete technical catalogue receipts.")
    batch = {"version": 1, "sources": [], "records": []}
    for spec in _SPECS:
        receipt = receipts[spec.sid]
        digest = receipt["sha256"]
        if (receipt["url"] != spec.url or not re.fullmatch("[0-9a-f]{64}", digest)
                or index.get(digest) != digest):
            raise ValueError("Incorrect public receipt.")
        with (cache / digest).open("rb") as raw:
            body = raw.read(_LIMIT + 1)
        if sha256(body).hexdigest() != digest:
            raise ValueError("Public evidence digest mismatch.")
        source = spec.feed()
        del source["countries"], source["profile"]
        source.update(checked=receipt["checked"], sha256=digest)
        batch["sources"].append(source)
        batch["records"].extend(parse(spec.sid, body))
    dataset(batch, prefix="precision")
    return batch


def main():
    import os
    from tempfile import NamedTemporaryFile

    parser = argparse.ArgumentParser(description="Replay public specification evidence from a private capture.")
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    payload = collect(args.cache)
    body = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    with NamedTemporaryFile(dir=args.out.parent, delete=False) as out:
        out.write(body)
    os.replace(out.name, args.out)
    print(f"{len(payload['sources'])} sources, {len(payload['records'])} records · sha256 {sha256(body).hexdigest()}")


if __name__ == "__main__":
    main()
