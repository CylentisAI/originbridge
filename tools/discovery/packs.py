"""Bounded public packaging catalogues for OriginBridge.

A model can have several explicitly offered variants. Each product string is
self-contained. Drawing details and per-stroke doses stay in its locator.
"""
from __future__ import annotations

from dataclasses import dataclass
import re

from lxml import html

from cepa.discovery.contracts import Record


@dataclass(frozen=True)
class Listing:
    key: str
    name: str
    url: str
    heading: str
    role: str = "manufacturer"

    @property
    def sid(self):
        return "packaging:" + self.key

    def row(self, products, locator, code=""):
        result = dict(source=self.sid, country=self.key[:2].upper(), name=self.name, website=self.url,
                      scope="product" if products else "identity", status="listed", role=self.role,
                      products=products, locator=locator)
        if code:
            result["reference"] = code
        return result


_JAY = "PT Jayatama Selaras"
_ID = "https://www.jayatama.co.id/"
_AA = "A&A Plastic Industries Sdn. Bhd."
_MY = "https://aaplastic.com.my/category/"
_VNP = "Vietnam Plastics Joint Stock Company"
_VN = "https://nhuavietnam.com.vn/"
_LOTION = _VN + "product-category/lotion-pumps-voi-bom-lotion/"
_NZ = "https://www.flexicon.co.nz/catalog/detail/id/"
_ELS = "ELS Plastics 2018 Ltd"
_IL = "https://www.gilplastic.com/product-category/"
_CAPS = _IL + "plastic-caps-and-closures/"
_LISTINGS = (
    Listing("id-jay-about", _JAY, _ID + "about", "Production facilities"),
    Listing("id-jay-pet", _JAY, _ID + "produk/material/pet", "PET bottle cards"),
    Listing("id-jay-tiger", _JAY, _ID + "produk/btl-tiger-50-ml-clear", "Tiger 50 ml"),
    Listing("id-jay-boston", _JAY, _ID + "produk/boston-round-50ml", "Boston Round 50 ml"),
    Listing("my-aa-mini", _AA, _MY + "miniature-bottles/", "Miniature bottles"),
    Listing("my-aa-beauty", _AA, _MY + "beauty-personal-care/", "Beauty and personal care"),
    *(Listing(f"vn-vnp-f00{i}", _VNP, _VN + f"product/f00{i}-airless-cosmetic-bottle/",
              f"F00{i} airless bottle sizes") for i in (2, 6, 9)),
    *(Listing(f"vn-vnp-lotion-{i}", _VNP, _LOTION + ("" if i == 1 else f"page/{i}/"),
              f"Lotion pump models · page {i}") for i in (1, 2, 3)),
    Listing("vn-vnp-caps", _VNP, _VN + "product-category/caps-closures-nap-va-nut-nhua/", "Caps and closures"),
    *(Listing(f"nz-comag-{n}", "Comag", f"https://comag.co.nz/product/standard-pet-bottle-50ml-{n}-410/",
              f"Standard PET 50 ml · {n}/410", "unknown") for n in (20, 24)),
    Listing("nz-flexicon-50", "Flexicon", _NZ + "15", "50 ml stock bottle", "unknown"),
    Listing("nz-flexicon-flip", "Flexicon", _NZ + "39", "Flip-top models", "unknown"),
    Listing("nz-els", _ELS, "https://www.elsplastics.co.nz/caps-and-closures", "Container closure sizes"),
    Listing("nz-els-about", _ELS, "https://www.elsplastics.co.nz/about", "On-site manufacture"),
    Listing("il-gil-pet", "Gil Pack", _IL + "bottles/pet-bottles-for-cosmetics-and-spa-products/",
            "Cosmetic PET bottle dimensions"),
    Listing("il-gil-pe", "Gil Pack", _IL + "bottles/cosmetic-bottles-made-of-pe-ldpe-or-hdpe/",
            "Cosmetic PE bottle dimensions"),
    Listing("il-gil-closures", "Gil Pack", _CAPS + "disc-top-and-flip-top-closures/", "Dispensing closures"),
    Listing("il-gil-overcap", "Gil Pack", _CAPS + "over-cap-for-cosmetic-bottles-closures/", "Cosmetic overcap"),
)
_BY_ID = {e.sid: e for e in _LISTINGS}
_LIMIT = 2_000_000


def feeds():
    for e in _LISTINGS:
        yield dict(id=e.sid, title=e.name + " · " + e.heading, kind="company", url=e.url, publisher=e.name,
                   profile=True, countries=[e.key[:2].upper()])


def _text(element):
    return " ".join(" ".join(element.itertext()).split())


def _require(text, *terms):
    if any(term.casefold() not in text.casefold() for term in terms):
        raise ValueError("Changed publisher, model or technical statement.")


def _one(values):
    if len(values) != 1:
        raise ValueError("Ambiguous specification field.")
    return values[0]


def _field(node, path):
    return _text(_one(node.xpath(path)))


def _pairs(pairs):
    pairs = list(pairs)
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Duplicate specification field.")
    return result


def _table(table):
    return [[_text(x) for x in row.xpath("./td|./th")] for row in table.xpath(".//tr")]


def _jay(e, d):
    _require(_text(d), e.name, "PET, HDPE, and PP plastic packaging manufacturing")
    if e.key == "id-jay-about":
        _require(_text(d), "Indonesia's packaging needs", "production facilities in Bogor and Boyolali")
        yield e.row([], "About · Indonesian production sites in Bogor and Boyolali")
        return
    if e.key == "id-jay-pet":
        _require(_field(d, "//h1"), "PET Bottles and Packaging")
        # The catalogue also contains preforms, untyped formats and
        # non-bottle packaging. Require a bottle noun on the same card.
        for card in d.xpath('//a[.//p[contains(@class,"font-mono")]]'):
            title = _field(card, ".//h2")
            if not re.match(r"^(?:Btl|Botol)\s+", title, re.I):
                continue
            tag, data = map(_text, card.xpath(".//p"))
            if tag == "9B31701CT0":  # separate, richer product drawing below
                continue
            sizes = re.findall(r"\b([1-9][0-9]{0,3})\s*ml\b", title, re.I)
            if len(sizes) != 1 or data != f"PET · {sizes[0]} ML":
                continue
            if not re.fullmatch(r"(?:9B[A-Z0-9]{8,12}|CAT-P[0-9]{2}-[0-9]{2})", tag):
                raise ValueError("Unrecognised bottle code.")
            if re.search(r"\b(?:PP|LDPE|HDPE|PETG|PVC|preform)\b", title, re.I):
                raise ValueError("Conflicting product material.")
            color = re.findall(r"\b(?:clear|white|amber)\b", title.lower())
            prefix = color[0] + " " if color and len(set(color)) == 1 else ""
            yield e.row([f"{sizes[0]}ml {prefix}PET bottle"], f"PET catalogue · {tag} · {sizes[0]} ml", tag)
        return
    name, sku, style = {
        "id-jay-tiger": ("Btl Tiger 50 ml clear", "9B31701CT0", "clear"),
        "id-jay-boston": ("Boston Round 50Ml", "CAT-P25-03", "Boston round"),
    }[e.key]
    if _field(d, "//h1") != name or _field(d, '//p[starts-with(normalize-space(.),"Product ID:")]') != "Product ID: " + sku:
        raise ValueError("Unexpected cosmetic bottle.")
    fields = _pairs((_field(row, "./dt"), _field(row, "./dd")) for row in d.xpath("//dl/div[dt]"))
    dims = re.fullmatch(r"([1-9]\d{1,2}) mm x diameter ([1-9]\d{1,2}) mm", fields["Dimensions"])
    if (not dims or fields["Material"] != "PET" or fields["Volume"] != "50 ML" or fields["Neck size"] != "D24 mm"
            or fields["Application"] != "Cosmetics" or fields["Matching closure"] != "Available on request"
            or (style == "clear" and fields["Color"] != "Clear")):
        raise ValueError("Unconfirmed cosmetic bottle dimensions.")
    # D24 is a diameter. It is not an assertion of a particular thread.
    yield e.row([f"50ml {style} PET cosmetic bottle neck 24mm"],
                f"Product ID {sku} · D24 · {dims[1]}mm × diameter {dims[2]}mm · closure on request", sku)


def _aa(e, d):
    _require(_text(d), e.name, "blow-moulding bottles and containers in Cheras, Selangor", "across Malaysia")
    expected = "Miniature Bottles" if e.key == "my-aa-mini" else "Beauty & Personal Care"
    if _field(d, "//h1") != expected:
        raise ValueError("Changed product range.")
    styles = {
        "Bottle with Screw Cap": "bottle with screw cap",
        "Bottle with Flip Top Cap": "bottle with flip top cap",
        "Bottle with Nozzle Tip Cap": "bottle with nozzle tip cap",
        "Bottle with Comb Applicator": "bottle with comb applicator",
        "Round Bottle with Screw Cap": "round bottle with screw cap",
        "Miniature Bottle": "miniature bottle",
        "Round Miniature Bottle": "round miniature bottle",
        "Cosmetic Bottle": "cosmetic bottle",
    }
    for card in d.xpath('//li[@class="group"]/div[@class="mt-4"]'):
        code, name, fields = map(_text, card.xpath("./p"))
        if name not in styles:
            continue
        details = re.fullmatch(r"(?:(HDPE|LDPE|PVC|PET|PP) · )?([1-9]\d{0,3})ml(?: · (\d{1,3}(?: × \d{1,3}){1,2}mm))?",
                               fields)
        if (not details or not re.fullmatch(r"[A-Z]{1,5}[0-9]{1,4}[A-Z]{0,2}", code)
                or _one(re.findall(r"\d+", code)) != details[2]):
            raise ValueError("Unrecognised A&A product variant.")
        polymer = details[1] + " " if details[1] else ""
        # The same mould code may be offered in different materials or
        # with different caps. Preserve the complete card as one variant.
        yield e.row([f"{details[2]}ml {polymer}{styles[name]}"], f"{code} · {name} · {fields}", code)


def _airless(e, d):
    sku = e.key.split("-")[-1].upper()
    if (_field(d, "//h1") != sku + " Airless cosmetic bottle"
            or _field(d, '//span[@class="sku"]') != sku):
        raise ValueError("Airless model changed.")
    _require(_text(d), "Manufactured in the Vietnam Plastics factory")
    spec = _one(d.xpath('//*[@id="tab-description"]'))
    detail = _pairs(_text(li).split(": ", 1) for li in spec.xpath("./ul[1]/li"))
    diameter = detail["Diameter"]
    if (detail["Material"] != "PP" or detail["Type"] != "Airless cosmetic bottle"
            or detail["Output per stroke"] != "0.25 ml" or not re.fullmatch(r"\d{2} mm", diameter)):
        raise ValueError("Unverified airless specification.")
    attributes = _pairs(_table(_one(d.xpath('//table[contains(@class,"woocommerce-product-attributes")]'))))
    if attributes != {"Output per stroke": detail["Output per stroke"], "Material": detail["Material"]}:
        raise ValueError("Conflicting airless material or dose.")
    header, *lines = _table(_one(spec.xpath(".//table")))
    if header != ["Capacity", "Height", "Print height"]:
        raise ValueError("Changed airless dimensions.")
    for size, height, printable in lines:
        if (not re.fullmatch(r"[1-9]\d{0,2} ml", size)
                or not all(re.fullmatch(r"[1-9]\d{0,2} mm", dim) for dim in (height, printable))
                or int(printable.split()[0]) > int(height.split()[0])):
            raise ValueError("Invalid bottle size.")
        # Output per stroke does not establish the exact contents of a kit.
        yield e.row([size.replace(" ", "") + " PP airless cosmetic bottle"],
                    f"{sku} · {size} · diameter {diameter} · height {height} · print height {printable} · 0.25 ml/stroke", sku)


def _vnp(e, d):
    _require(_text(d), "Factory Vietnam Plastics Joint Stock Company", "Ho Chi Minh City, Vietnam",
             "custom plastic manufacturing for the cosmetics")
    if "-vnp-f" in e.key:
        yield from _airless(e, d)
        return
    caps = e.key == "vn-vnp-caps"
    kinds = ({"Disc-top cap": "disc top cap", "Flip-top cap": "flip top cap", "Push-pull cap": "push pull cap"}
             if caps else {"Lotion pump": "lotion pump", "Lock-down lotion pump": "lock-down lotion pump",
                           "Lock-down lotion pump, external spring": "external spring lock-down lotion pump",
                           "4 cc press pump": "press lotion pump"})
    codes = set()
    for card in d.xpath('//div[@class="box-text box-text-products"]'):
        link = _one(card.xpath('.//p[contains(@class,"product-title")]/a'))
        sku, name = _text(link).split(" ", 1)
        details = _field(card, './/p[@class="nvn-pc-m"]')
        href = link.get("href", "")
        category = _field(card, './/p[contains(@class,"product-cat")]')
        if category != ("Caps & closures" if caps else "Lotion pumps"):
            raise ValueError("Unexpected catalogue category.")
        if (name not in kinds or not re.fullmatch(r"F[0-9]{3}", sku) or sku in codes
                or not href.startswith(_VN + "product/" + sku.lower() + "-")
                or _one(card.xpath('.//a[@class="nvn-pc-more"]/@href')) != href):
            raise ValueError("Product card or code changed.")
        codes.add(sku)
        measurement, sep, dose = details.partition(" · ")
        if caps and sep:
            raise ValueError("Additional cap specification requires review.")
        if not caps and (not re.fullmatch(r"[0-9]\.\d{2}(?:–[0-9]\.\d{2})? ml", dose)
                         or (name == "4 cc press pump" and dose != "4.00 ml")):
            raise ValueError("Inconsistent pump output.")
        if dose and "–" in dose:
            lower, upper = dose.removesuffix(" ml").split("–")
            if float(lower) > float(upper):
                raise ValueError("Inverted pump output range.")
        threads = measurement.split(" | ")
        if (len(threads) != len(set(threads)) or len(threads) > 4
                or not all(re.fullmatch(r"Ø[1-9]\d/(?:400|410|415)", t) for t in threads)):
            raise ValueError("Unconfirmed cap or pump finish.")
        yield e.row([f"{t[1:]} {kinds[name]}" for t in threads],
                    f"{e.heading} · {sku} · {name} · {details}", sku)


def _comag(e, d):
    _require(_text(d), "Comag Agencies", "Mangere, Auckland")
    thread = e.key.split("-")[-1] + "/410"
    sku = {"20/410": "A051400100", "24/410": "A051400200"}[thread]
    if (_field(d, "//h1") != "Standard PET Bottle 50ml " + thread
            or {_text(x) for x in d.xpath('//span[@class="sku"]')} != {sku}):
        raise ValueError("Unconfirmed bottle SKU.")
    # Use the seller's labelled product fields. The unrelated generic
    # shipping-dimensions table contains placeholder values.
    needed = {"Volume", "Material", "Neck Finish", "Height (mm)"}
    facts = _pairs((_text(label), _text(label.getparent()).removeprefix(_text(label)).strip())
                   for label in d.xpath('//span[@class="elementor-price-list-title"]') if _text(label) in needed)
    if (facts["Material"] != "PET" or facts["Volume"] != "50ml" or facts["Neck Finish"] != thread
            or not re.fullmatch(r"[1-9]\d{1,2}(?:mm)?", facts["Height (mm)"])):
        raise ValueError("Inconsistent neck, polymer or volume.")
    height = facts["Height (mm)"].removesuffix("mm")
    yield e.row([f"50ml PET bottle {thread}"], f"SKU {sku} · 50ml · {thread} · height {height}mm", sku)


def _flexicon(e, d):
    _require(_text(d), "Flexicon", "Auckland, New Zealand")
    table = _table(_one(d.xpath("//table")))
    if e.key.endswith("-50"):
        _require(_text(d), "50ml Stock bottle", "Item code: Bt0050", "closures optional extras")
        fields = {}
        for row in table:
            if len(row) % 3:
                raise ValueError("Unrecognised stock bottle field.")
            for i in range(0, len(row), 3):
                key, sep, value = row[i:i + 3]
                if key in fields or sep != ":":
                    raise ValueError("Ambiguous stock bottle details.")
                fields[key] = value
        if (fields["Height"], fields["Diameter"], fields["Neck Size"], fields["Material"]) != (
                "85mm", "31.5mm", "20-415", "HDPE / LDPE"):
            raise ValueError("Stock bottle specification changed.")
        yield e.row(["50ml HDPE bottle 20/415", "50ml LDPE bottle 20/415"],
                    "Bt0050 · 50ml · 85mm height · 31.5mm diameter · 20-415 · closures optional", "Bt0050")
        return
    _require(_text(d), "Fliptop Cap")
    if table[0][:5] != ["Item Code", "Neck Size", "Material", "Orifice", "Finishing"]:
        raise ValueError("Changed flip-top fields.")
    for code, finish, polymer, aperture, texture, _ in table[1:]:
        if (not re.fullmatch(r"Cp[1-9]\d4(?:10|15)Ftp(?:Sm|Rib)", code)
                or not re.fullmatch(r"[1-9]\d-4(?:10|15)", finish)
                or not code.startswith("Cp" + finish.replace("-", "") + "Ftp")
                or polymer != "PP" or not re.fullmatch(r"\d(?:\.\d{1,2})?mm", aperture)
                or texture != ("Ribbed" if code.endswith("Rib") else "Smooth")):
            raise ValueError("Unconfirmed flip-top variant.")
        yield e.row([f"{texture.lower()} PP flip top cap {finish.replace('-', '/')}"],
                    f"{code} · {finish} · PP · orifice {aperture}", code)


def _els(e, d):
    _require(_text(d), e.name, "Made in New Zealand")
    if e.key.endswith("-about"):
        _require(_text(d), "production tooling and on-site manufacture")
        yield e.row([], "About ELS Plastics · on-site manufacture in New Zealand")
        return
    _require(_text(d), "Tamper Evident and Disc top", "standard cap sizes for plastic jars and bottles")
    headings = {_text(el) for el in d.xpath("//h2")}
    if "24-410 or 28-410 flip top / disc top" in headings:
        # The combined heading does not map every design to every thread.
        for thread in ("24/410", "28/410"):
            yield e.row([f"{thread} bottle closure"], f"Cap range · {thread} · confirm flip or disc design")
    if "63mm TE cap ratchet break" in headings:
        yield e.row(["63mm tamper evident ratchet cap"], "63mm TE cap · ratchet break")


def _gil(e, d):
    _require(_text(d), "Gil Pack", "producers of pharma plastic bottles & caps")
    if e.key.endswith("-overcap"):
        _require(_text(d), "An Overcap for our 250ml Cosmetic Bottle",
                 "Gilplastic manufactures Over Caps for Cosmetic Bottle Closures",
                 "PP (Polypropylene)", "shoulder where the overcap")
        yield e.row(["PP outer closure overcap for 250ml cosmetic bottle"],
                    "Overcap FAQ · PP · specific 250ml bottle shoulder required")
        return
    if e.key.endswith("-closures"):
        _require(_text(d), "Flip Top Closures for bottles for neck finish of 20 mm, 24 mm, 28 mm",
                 "Disc Top Closure for bottles with neck finish of 20 mm, 24 mm, 28 mm",
                 "Gil Pack manufacturers Disc Top and Flip Top Closures using high-quality PP")
        for style in ("flip top", "disc top"):
            for size in ("20", "24", "28"):
                yield e.row([f"{size}mm PP {style} cap"],
                            f"{style} closure range · {size}mm neck · confirm thread series")
        return
    pet = e.key.endswith("-pet")
    _require(_field(d, "//h1"), "PET Bottles for Cosmetics" if pet else "PE Bottles for Cosmetics")
    table = _one(d.xpath('//div[@class="box-products-by-cat"]'))
    for card in table.xpath('.//a[@class="product-link"]'):
        code = _field(card, './/div[@class="code"]')
        headers = [_text(x) for x in card.xpath('.//div[@class="col labels"]')]
        if headers != ["Capacity", "Neck Finish", "Height", "Body Diameter", "Material"]:
            raise ValueError("Cosmetic bottle columns changed.")
        volume, neck, height, diameter, polymer = map(_text, card.xpath('.//div[@class="col properties"]'))
        size = volume.removesuffix(" ml")
        if (not re.fullmatch(r"\d{4}-\d{4}-\d{2}", code) or not re.fullmatch(r"[1-9]\d{0,3} ml", volume)
                or code.split("-")[1] != size.zfill(4)
                or not re.fullmatch(r"\d{2}-4(?:00|10|15)", neck) or code[-2:] != neck[:2]
                or not re.fullmatch(r"\d{2,3}(?:\.\d{1,2})? mm", height)
                or not re.fullmatch(r"\d{2,3}(?:\.\d{1,2}|X\d{2,3})? mm", diameter)):
            raise ValueError("Ambiguous bottle size.")
        materials = polymer.replace(" ", "").split(",")
        if materials != (["PET"] if pet else ["HDPE", "LDPE"]):
            raise ValueError("Polymer and category disagree.")
        yield e.row([f"{size}ml {mat} cosmetic bottle {neck.replace('-', '/')}" for mat in materials],
                    f"SKU {code} · {volume} · {neck} · height {height} · body {diameter}", code)


_EXTRACTORS = dict(jay=_jay, aa=_aa, vnp=_vnp, comag=_comag, flexicon=_flexicon, els=_els, gil=_gil)


def parse(sid: str, body: bytes) -> list[dict]:
    if sid not in _BY_ID or not isinstance(body, bytes) or not 0 < len(body) <= _LIMIT:
        raise ValueError("Unknown or oversized public packaging source.")
    page = _BY_ID[sid]
    try:
        d = html.fromstring(body.decode("utf-8-sig"), parser=html.HTMLParser(no_network=True))
        if d.tag != "html" or not d.xpath("./body"):
            raise ValueError("Expected a complete public catalogue.")
        for el in d.xpath('//script|//style|//noscript|//iframe|//svg|//template|//dialog'
                          '|//*[@hidden]|//*[@aria-hidden="true"]'):
            if el.getparent() is not None:
                el.drop_tree()
        for el in d.xpath("//*[@style]"):
            if re.search(r"(?:display\s*:\s*none\b|visibility\s*:\s*hidden\b)", el.get("style"), re.I):
                el.drop_tree()
        canonical = d.xpath('//link[@rel="canonical"]/@href')
        provider = page.key.split("-")[1]
        if provider not in {"flexicon", "els"} and canonical != [page.url]:
            raise ValueError("Unexpected canonical listing.")
        rows = list(_EXTRACTORS[provider](page, d))
        if not 1 <= len(rows) <= 128:
            raise ValueError("Unexpected packaging catalogue size.")
        keys = set()
        for row in rows:
            r = Record.model_validate(row)
            multiple = provider == "aa" or "-vnp-f" in page.key
            keys.add((r.reference, r.products if multiple or not r.reference else ()))
        if len(keys) != len(rows):
            raise ValueError("Duplicate model or ambiguous option.")
        return rows
    except Exception as exc:
        raise ValueError(f"Cannot verify packaging source {sid}.") from exc


def collect(cache):
    """Replay original public receipts with their check dates and URLs."""
    from hashlib import sha256
    import json

    from cepa.discovery.contracts import dataset

    receipts = json.loads((cache / "receipts.json").read_bytes(), object_pairs_hook=_pairs)
    index = json.loads((cache / "index.json").read_bytes(), object_pairs_hook=_pairs)
    if set(receipts) != set(_BY_ID):
        raise ValueError("Incomplete packaging source receipts.")
    payload = {"version": 1, "sources": [], "records": []}
    for feed in feeds():
        sid = feed["id"]
        receipt = receipts[sid]
        digest = receipt["sha256"]
        if (receipt["url"] != feed["url"] or not re.fullmatch("[0-9a-f]{64}", digest)
                or index.get(digest) != digest):
            raise ValueError("Unexpected public receipt source.")
        with (cache / digest).open("rb") as raw:
            body = raw.read(_LIMIT + 1)
        if sha256(body).hexdigest() != digest:
            raise ValueError("Incorrect public source digest.")
        source = {key: feed[key] for key in ("id", "url", "title", "kind", "publisher")}
        payload["sources"].append(dict(source, checked=receipt["checked"], sha256=digest))
        payload["records"].extend(parse(sid, body))
    dataset(payload, prefix="packaging")
    return payload


if __name__ == "__main__":
    import argparse
    from hashlib import sha256
    import json
    from pathlib import Path
    from tempfile import NamedTemporaryFile

    args = argparse.ArgumentParser(description="Offline replay of reviewed packaging catalogues.")
    args.add_argument("--cache", type=Path, required=True)
    args.add_argument("--out", type=Path, required=True)
    opts = args.parse_args()
    data = collect(opts.cache)
    encoded = json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    with NamedTemporaryFile(dir=opts.out.parent, delete=False) as out:
        out.write(encoded)
    Path(out.name).replace(opts.out)
    print(f"{len(data['sources'])} sources, {len(data['records'])} rows, SHA256 {sha256(encoded).hexdigest()}")
