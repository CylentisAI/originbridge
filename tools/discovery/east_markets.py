"""Conservative product feeds. No arbitrary text, scripts, phone numbers or emails."""
from __future__ import annotations

from collections import defaultdict
import json
import re
from urllib.parse import quote

from lxml import html

from cepa.discovery.contracts import label, public_url
from .east_registers import company, evidence, plain

# The Malaysian directory assigns membership to product groups, not to every
# product within them. A film-group member is never marked a specific bag maker.
MPMA = {
    4: "Containers and Bottles", 6: "Electrical and Electronics",
    7: "Films and Bags", 8: "Foam", 15: "Mechanical", 18: "Packaging",
}


def page(body):
    if not body or len(body) > 5_000_000:
        raise ValueError("Unexpected public page size.")
    doc = html.fromstring(body.decode("utf-8-sig", "replace"))
    for node in doc.xpath('//script|//style|//noscript|//svg|//template|//*[@hidden]|//*[@aria-hidden="true"]'):
        if node.getparent() is not None:
            node.drop_tree()
    return doc


def malaysia(source, body, category):
    doc = page(body)
    rows = doc.xpath('//input[@name="filter_64" and @checked]')
    if (len(rows) != 1 or rows[0].get("value") != str(category)
            or not rows[0].get("id") or doc.xpath('//a[contains(@href, "start=")]')):
        raise ValueError("Unfiltered, paginated or changed MPMA selection.")
    title = doc.xpath('//label[@for=$field]', field=rows[0].get("id"))
    if len(title) != 1 or plain(title[0].text_content()) != MPMA[category]:
        raise ValueError("MPMA product group changed.")
    for node in doc.xpath('//span[@class="fc_item_title"]/a[starts-with(@href,"/members/")]'):
        if name := company(node.text_content()):
            yield evidence(source, "MY", name, [MPMA[category]],
                           f"Members by product category · {MPMA[category]} · {name}"[:250],
                           scope="sector")


# Cards are keyed by the listed brand. The operating organisation must be
# present in that same card, as must the evidence of its role and product.
_BRANDS = {
    "See Hau Global Sdn Bhd": ("See Hau Global Sdn Bhd", "manufacturer", "manufactures high-quality plastic pallets",
                               ["plastic pallets"]),
    "AVIALITE": ("AVIALITE", "manufacturer", "manufacturer of LED aviation obstruction beacons",
                 ["LED aviation obstruction beacons"]),
    "BEEBEST": ("Beebull Engineering", "manufacturer", "manufacturer of electric water heaters",
                ["electric water heaters"]),
    "VITROX": ("ViTrox", "manufacturer", "ViTrox designs and manufactures", ["automated vision inspection equipment"]),
    "APM": ("Auto Parts Marketing Sdn Bhd", "unknown", "marketing arm",
            ["shock absorber", "coil spring", "leaf spring", "parabolic spring", "u-bolt"]),
    "TFM": ("TFM", "unknown", "offers a wide range of self-clinching fasteners", ["self-clinching fasteners"]),
    "SAM'S": ("Sam’s Aluminium Extrusion Sdn Bhd", "manufacturer", "manufacturer of aluminium extrusion products",
              ["aluminium extrusion products"]),
    "DOMILED": ("DOMINANT Opto Technologies", "manufacturer", "Opto Semiconductors manufacturer",
                ["opto semiconductors"]),
    "MY-MS": ("Malaysia Microelectronic Solutions Sdn. Bhd.", "unknown", "fabless semiconductor company",
              ["smartcard IC"]),
    "HARTALEGA": ("Hartalega", "manufacturer", "nitrile glove producer", ["nitrile glove"]),
}


def brands(source, body):
    doc = page(body)
    for card in doc.xpath('//div[@class="card" and @data-category="products"]'):
        brand = plain(card.xpath("string(./h4)"))
        if brand not in _BRANDS:
            continue
        name, role, anchor, terms = _BRANDS[brand]
        text = plain(card.xpath("string(./p)")).casefold()
        if name.casefold() not in text or anchor.casefold() not in text:
            continue
        products = [term for term in terms if term.casefold() in text]
        if products:
            yield evidence(source, "MY", name, products, f"Malaysian Brands · products · {brand}", role=role)


# The first column is a factual product index. The prose profiles and opinions
# in the rest of the site are not used. Grouped rows stay grouped.
_CHIPS = {
    "HBM (high-bandwidth memory)": "HBM high bandwidth memory",
    "DRAM and NAND flash": "DRAM and NAND flash memory",
    "Low-power memory for IoT and automotive": "low power memory",
    "Specialty foundry (analog, power, display driver ICs)": "analog, power and display driver IC foundry",
    "Thermo-compression bonders for HBM stacking": "HBM thermocompression bonders",
    "ALD and CVD deposition equipment": "ALD and CVD deposition tools",
    "Dry etch equipment": "dry etching equipment",
    "Photoresist dry strip equipment": "dry resist stripping tools",
    "Wet stations and wet cleaning systems": "wet cleaning systems",
    "CMP equipment": "CMP equipment", "CMP slurry": "CMP slurry",
    "Laser marking, dicing and drilling": "laser marking, dicing and drilling",
    "Probe cards": "probe cards", "Test sockets": "test sockets", "Test pins": "test pins",
    "Fan-out wafer-level packaging (FOWLP)": "fan-out wafer level packaging",
    "FC-BGA package substrates": "FC-BGA substrates",
    "Memory module and package substrates": "memory module and package substrates",
    "High-layer-count PCBs for AI accelerators": "multilayer printed circuit boards (PCBs)",
    "MLCC (multilayer ceramic capacitors)": "multilayer ceramic capacitors (MLCC)",
    "Photoresist": "photoresist", "Blankmasks": "blank photomasks", "EUV pellicles": "EUV pellicles",
    "Process chillers": "process chillers", "Gas scrubbers": "gas scrubbers",
    "Dry vacuum pumps": "dry vacuum pumps",
    "Quartz ware and ceramic chamber parts": "quartz and ceramic chamber components",
    "Silicon electrodes and rings for etch": "silicon etch rings and electrodes",
    "SiC focus rings": "silicon carbide focus rings",
    "OLED emitting materials": "OLED emitter materials",
    "Microcontrollers (MCUs)": "microcontrollers (MCUs)",
    "Automotive infotainment SoCs": "automotive infotainment system on chip (SoC)",
    "Camera auto-focus and haptic driver ICs": "camera autofocus and haptic driver ICs",
    "Camera modules": "camera modules",
    "EV and ESS batteries": "EV and energy storage batteries",
}


def chips(source, body):
    doc = page(body)
    names = {}
    for card in doc.xpath('//div[@class="co" and @id]'):
        key = card.get("id")
        en = plain(card.xpath('string(.//span[@class="en"])'))
        ko = plain(card.xpath('string(.//span[@class="ko"])'))
        if re.fullmatch(r"c-\d{6}", key) and en and ko:
            names[f"#{key}"] = (en, ko)
    groups = defaultdict(list)
    for row in doc.xpath('//table[@class="pidx"]/tbody/tr'):
        product = _CHIPS.get(plain(row.xpath('string(td[1])')))
        if not product:
            continue
        for link in row.xpath("td[2]/a"):
            key = link.get("href")
            if key in names and names[key][0] == plain(link.text_content()):
                groups[key].append(product)
    for key, products in groups.items():
        name, local = names[key]
        for scope in ("product", "sector"):
            services = {"analog, power and display driver IC foundry", "laser marking, dicing and drilling",
                        "fan-out wafer level packaging"}
            relevant = [p for p in products if (p in services) == (scope == "sector")]
            if relevant:
                yield evidence(source, "KR", name, relevant, f"Product index · KRX {key[3:]} · {local}",
                               scope=scope, aliases=[local])


# CC0 structured statements. Restrict to tangible inputs and equipment, never
# derive products from a trading name, industry code or description. Match
# country and headquarters statements and omit items flagged as dissolved.
WIKIDATA = {"AU": 408, "ID": 252, "IL": 801, "IN": 668, "KR": 884, "MY": 833,
            "NZ": 664, "TR": 43, "VN": 881}
_ITEMS = frozenset("""
adhesive|acrylic resin|air compressor|air conditioner|air filter|alumina|aluminium|arabica coffee bean
ball bearing|bar soap|battery|battery energy storage system|bimetallic strip thermometer|borosilicate glass
brake caliper|busbar|cables|cable tray|cable reel|carbon-fiber-reinforced polymer|cardboard box|carpet
ceiling fan|cement|chain-link fencing|charcoal|chocolate|chocolate bar|chocolate liquor|circuit breaker
coal|coating|cocoa powder|cocoa butter|coconut water|coffee bean|coil spring|compressed air dryer
computer memory|conductive adhesive|conductive ink|conformal coating|conveyor system|copper|cosmetics
cotton bag|cowhide|cutting tool|dark chocolate|data logger|denim|diamond|distribution board|door handle
drawer pull|dried fruit|dynamic random-access memory|edge banding|electrical connector|electrically conductive adhesive
epoxy resins|essential oil|exhaust brake|expansion tank|extruder|fibre-reinforced plastic|fire pump
flange|flash memory|folding carton|food packaging|fuel cell|galvanized steel|gas spring|gasket
hair care product|high-density polyethylene|hinge|hoist|honey|hydraulic motor|iron ore|junction box
juice concentrate|leather bag|light-emitting diode|light fixture|lithium battery|lithium iron phosphate battery
lithium–sulfur battery|masterbatch|mechanical fan|memory card|metal casting|metal roof|milk chocolate
motor controller|multi-core processor|mustard oil|natural rubber|nickel|oat milk|oil-cooler|olive oil
optical filter|packaging machine|paint|palm oil|paper bag|paper cup|perfume|photopolymer
photovoltaic mounting system|pigment|pipe elbow|piston pump|plastic pipe|plant milk|polystyrene
polytetrafluoroethylene|polyurethane|portland cement|power bank|power connector|power tool|printed circuit board
profile steel|pump|recessed light|reciprocating pump|relay valve|rubber glove|sandwich panel|shampoo
sheet steel|silicone|skin care product|slurry pump|soap|sodium–sulfur battery|solar cell|solar cell panel
solar inverter|solar panel|solar water heater|solid-state battery|stainless steel|steam boiler|steel
steel coil|steel pipe|submersible pump|switched-mode power supply|synthetic rubber|system on a chip
temperature sensor|thermal paper|thermoplastic road marking paint|tire|tomato paste|twisted-pair cable
uninterruptible power supply|vegetable oil|wall panel|water pump|welded wire mesh|white chocolate
wind turbine|wood-plastic composite
""".strip().replace("\n", "|").split("|"))


def wikidata_url(cc):
    q = f"wd:Q{WIKIDATA[cc]}"
    query = ("SELECT DISTINCT ?firm ?companyLabel ?productLabel (SAMPLE(?site) AS ?web) WHERE { "
             f"?firm wdt:P17 {q}; wdt:P1056 ?product; wdt:P856 ?site; wdt:P159/wdt:P17 {q} . "
             "FILTER NOT EXISTS { ?firm wdt:P576 ?end. } FILTER NOT EXISTS { ?firm wdt:P31 wd:Q5 . } "
             "?firm rdfs:label ?companyLabel . FILTER(lang(?companyLabel) = 'en') "
             "?product rdfs:label ?productLabel . FILTER(lang(?productLabel) = 'en') } "
             "GROUP BY ?firm ?companyLabel ?productLabel ORDER BY ?firm ?productLabel LIMIT 4000")
    return "https://query.wikidata.org/sparql?format=json&query=" + quote(query, safe="!()*-")


def wikidata(source, body, cc):
    data = json.loads(body)
    rows = data["results"]["bindings"]
    if (data["head"]["vars"] != ["firm", "companyLabel", "productLabel", "web"]
            or not 0 < len(rows) < 4000):
        raise ValueError("Unexpected or truncated Wikidata response.")
    entries = defaultdict(list)
    sites = defaultdict(set)
    for row in rows:
        name, product = (plain(row[field]["value"]) for field in ("companyLabel", "productLabel"))
        qid = row["firm"]["value"].removeprefix("http://www.wikidata.org/entity/")
        if (product.casefold() not in _ITEMS or not re.fullmatch(r"Q\d{1,12}", qid)
                or len(name) < 2 or any(c in name for c in ("<", ">", "@", "|"))
                or not (company(name) or re.search(
                    r"(?i)\b(?:aluminium|alumina|adhesive|cabling|cement|chemicals?|chocolates?|"
                    r"coatings|composites|construction|controls|cosmetics|devices|electric|electronic[s]?|"
                    r"equipment|extrusion|fencing|foods|glass|holdings|hydraulic|instrument[s]?|"
                    r"lighting|metals?|motors?|paints|plantations|plastics|polymers|power|"
                    r"pumps|resources|rubber|semiconductor|solar|springs|steel|technolog(?:y|ies)|"
                    r"tyres|wires?|a\.ş|otomotiv)\b", name))):
            continue
        key = (qid, label(name))
        entries[key].append(product)
        url = plain(row["web"]["value"])
        try:
            sites[key].add(public_url(url))
        except ValueError:
            pass  # Do not upgrade plain HTTP or invent the official site.
    for key, products in entries.items():
        qid, name = key
        yield evidence(source, cc, name, products, f"{qid} · headquarters P159 · product P1056",
                       website=next(iter(sites[key])) if len(sites[key]) == 1 else None)



def aluminium_nz(source, body):
    doc = page(body)
    if "aluminium extruded products manufactured in New Zealand" not in plain(" ".join(doc.itertext())):
        raise ValueError("ALENZ scope changed.")
    for heading in doc.xpath("//h2"):
        block = heading.getparent().getparent()
        name = plain(heading.text_content())
        text = plain(" ".join(block.itertext()))
        if not re.search(r"\bVisit website\b", text, re.I):
            continue
        if "metals distributor" in text:
            role = "distributor"
        elif re.search(r"\b(?:extruder|manufacturer)\b|aluminium extrusion|aluminium extrusions", text, re.I):
            role = "manufacturer"
        else:
            continue
        # Preserve the official alias in a single unambiguous member card.
        aliases = []
        if name == "INEX (INDEPENDENT EXTRUSIONS Ltd)" and "INEX (Independent Extrusions Limited)" in text:
            aliases = [name, "Independent Extrusions Limited"]
            name = "INEX"
        yield evidence(source, "NZ", name, ["aluminium extrusions"], f"Who we are · {name}",
                       aliases=aliases, role=role)


# The two industrial zones explicitly distinguish nationality from the site
# location and export from domestic, support, construction and stopped sites.
# Keep only directly named export items. New names come from the table, and
# a new activity is not promoted until its product meaning is reviewed.
PHNOM_PENH = "https://rgppsez.com.kh/en/about/customer"
KOH_KONG = "https://kksez.org/about-us/our-customers"
_KH_PRODUCTS = {
    "Car assembly and wiring harnesses": ["wiring harnesses"],
    "Vehicle wiring harnesses assembly": ["assembled vehicle wiring harnesses"],
    "Miniature Motors and Electronic Parts": ["miniature motors"],
    "Wire Harness": ["wire harnesses"],
    "Wire Harness for Automobiles": ["automotive wire harnesses"],
    "Shock Absorber for Shoes": ["shoe shock absorbers"],
    "Flexible Container Bags": ["flexible container bags"],
    "Non-woven Fabric": ["nonwoven fabric"],
    "Automobile Interior Trim": ["automotive interior trim"],
    "Thread": ["thread"],
    "Shoes": ["shoes"],
    "Leather Bags and Wallets": ["leather bags", "leather wallets"],
    "Garment (Jeans)": ["jeans"],
    "Solar Photovoltaic Cells": ["solar photovoltaic cells"],
    "Metal Parts and Metal Molds": ["metal moulds"],
    "Fiber Optic Wire": ["fibre optic wire"],
}
_BUSINESS = re.compile(
    r"(?i)\b(?:cambodia|phnom penh|apparel|footwear|technology|tech|energy|electronics?|"
    r"textiles?|cotton|plastic|cable|wiring|motors?|kogyo|precision|materials?|packaging)\b"
)
_COMMENCED = re.compile(
    r"Start(?:ed)? operation in (?:(?:January|February|March|April|May|June|July|August|"
    r"September|October|November|December) )?(?:19|20)\d{2}"
)


def cambodia(source, body, number):
    """Read only an operating export tenant's product on the selected public page."""
    doc = page(body)
    tables = doc.xpath("//table")
    if len(tables) != 1:
        raise ValueError("Unexpected industrial zone layout.")
    table, = tables
    text = plain(" ".join(doc.itertext()))
    columns = [plain(e.text_content()) for e in table.xpath("./thead/tr/th")]
    if columns != ["No." if not number else "", "Company", "Nationality", "Industry", "Type", "Status"]:
        raise ValueError("Unexpected tenant directory columns.")
    if number:
        pages = doc.xpath('//li[contains(concat(" ",normalize-space(@class)," ")," paginate-custom ")'
                          ' and contains(concat(" ",normalize-space(@class)," ")," active ")]')
        if (len(pages) != 1 or plain(pages[0].text_content()) != str(number)
                or "Customers at Royal Group Phnom Penh SEZ" not in text
                or "Cambodian operations" not in text):
            raise ValueError("Expected a specific Phnom Penh tenant directory page.")
        zone = f"Phnom Penh SEZ · page {number}"
        # The directory uses one tbody per company and a th for its name.
        rows = table.xpath("./tbody")
    else:
        if "Neang Kok Koh Kong Special Economic Zone" not in text or "Cambodian operations" not in text:
            raise ValueError("Expected the Koh Kong tenant directory.")
        zone = "Koh Kong SEZ"
        rows = table.xpath("./tbody/tr")
    if not 1 <= len(rows) <= (20 if number else 250):
        raise ValueError("Unexpected number of public tenants.")
    for i, row in enumerate(rows, 1):
        fields = [plain(cell.text_content()) for cell in row.xpath("./th|./td")]
        if len(fields) != 6 or fields[0] != (str(i) if number else f"{i:02}"):
            raise ValueError("Unexpected tenant row.")
        _, name, _, activity, business, status = fields
        if (business.replace(" ", "") not in {"Export", "Export/Domestic"}
                or not _COMMENCED.fullmatch(status) or activity not in _KH_PRODUCTS
                or not (company(name) or _BUSINESS.search(name) or re.fullmatch(r"[A-Z]{3,9}", name))):
            continue
        yield evidence(source, "KH", label(name), _KH_PRODUCTS[activity],
                       f"{zone} · {fields[0]} · {business} · {status}", role="exporter")



def electech(source, body):
    """Match operating plants, countries and products within the same group section."""
    doc = page(body)
    sites = {"menu-Cam": ("KH", "Phnom Penh Special Economic Zone"), "menu-Indo": ("ID", "West Java")}
    for card in doc.xpath('//div[@id="branches-Detail"]//section[@id]'):
        if card.get("id") not in sites:
            continue
        country, marker = sites[card.get("id")]
        headings = card.xpath("./p//strong")
        if len(headings) != 1:
            continue
        name = company(headings[0].text_content())
        if not name or "ELECTECH" not in name.upper():
            continue
        fields = {}
        for tr in card.xpath(".//tr"):
            cells = tr.xpath("./td")
            if len(cells) != 2:
                continue
            key = plain(cells[0].text_content()).rstrip(":")
            if key in {"Address", "Description of business"}:
                if key in fields:
                    raise ValueError("Ambiguous plant block.")
                fields[key] = plain(cells[1].text_content())
        if marker not in fields.get("Address", ""):
            continue
        products = {
            "Manufacturing of wire harness and lead wire": ["wire harnesses", "lead wire"],
            "Sales and Manufacturing of wire harness": ["wire harnesses"],
            "Manufacturing of wire harness": ["wire harnesses"],
        }.get(fields.get("Description of business"))
        if not products:
            continue
        # The SEZ directory lists the operating plant without punctuation or
        # the legal suffix. The specific corporate name and site both match.
        aliases = (["GS Electech Cambodia"] if country == "KH" and name == "G.S. ELECTECH (CAMBODIA), INC."
                   else [])
        yield evidence(source, country, name, products, f"{marker} · description of business",
                       role="manufacturer", aliases=aliases)
