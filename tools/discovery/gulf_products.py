"""Reviewed UAE business pages. A product claim must still occur in visible page text.

Each page is scoped to one business. Fixed, human-reviewed labels keep menus,
testimonials and unrelated neighbouring products out of technical specifications.
Pipes separate claims. A tilde pairs an editorial label with its evidence anchor.
"""
from __future__ import annotations

from dataclasses import dataclass
from html.parser import HTMLParser
import re
from urllib.parse import urlsplit

from cepa.discovery.contracts import Record, SOURCE_LIMIT, identity
from tools.discovery.gulf_variants import SPECS, variants


@dataclass(frozen=True)
class _Page:
    key: str
    url: str
    name: str
    city: str
    locator: str
    claims: str
    anchors: str
    role: str = "unknown"
    kind: str = "company"
    publisher: str = ""
    alias: str = ""
    published: str = ""


_PAGES = (
    # Airless bottles, pumps and combined pump bottles are different claims.
    # PET and PP modify the jars in the cream section, not its pump bottles.
    _Page("excelcare", "https://excelplastics.ae/Personal-Care-Packaging",
          "Excel Plastics Industry LLC", "Umm Al Quwain",
          "Personal care · cream packaging and foam wash packaging",
          "Airless pump bottles|Foaming pump dispensers|PP jars|PET jars",
          "United Arab Emirates|Cream packaging|PET and PP jars|manufacturing PET", "manufacturer"),
    _Page("excelcos", "https://excelplastics.ae/Cosmetic-Packaging",
          "Excel Plastics Industry LLC", "Umm Al Quwain",
          "Cosmetic packaging · formats offered",
          "Airless bottles|Cream jars|Lotion bottles|Serum bottles|Pump dispensers",
          "United Arab Emirates|Cosmetic packaging|manufacturing PET", "manufacturer"),
    _Page("sgc", "https://sgcinternational.ae/products",
          "SGC International", "Dubai",
          "Cosmetics · airless pumps. Perfume · glass bottles and spray pumps",
          "Cosmetic airless pumps~airless pumps|Glass perfume bottles~glass bottles|Spray pumps|Roll-on applicators",
          "Dubai UAE|cosmetic packaging|perfume packaging"),
    _Page("harfaah", "https://www.harfaahtrading.ae/",
          "Harfaah Plastic Company", "Ajman", "Wholesale range · roll-on bottles and containers",
          "Airless under-eye serum roll-on bottle~airless under eye serum cream roll on bottle|"
          "Acrylic cream jar|Glass jars|PET bottles",
          "Wholesale plastic|United Arab Emirates", "distributor"),
    _Page("vista", "https://www.vistaplast.net/",
          "Vista Plastic Industry", "Dubai", "Products · bottle, jar and closure ranges",
          "PET bottles|PET jars|HDPE bottles|HDPE jars~HDPE bottles and jars|Lotion pumps|Caps|Lids",
          "Dubai UAE|plastic bottles manufacturer", "manufacturer"),
    _Page("onyx-glossy", "https://onyxplastic.com/glossy-pet-bottles/",
          "Onyx Plastic", "Dubai", "Cosmetic PET bottles · glossy bottles",
          "Cosmetic PET bottles|Glossy PET bottles",
          "plastic bottle manufacturers in the UAE|in Dubai", "manufacturer"),
    _Page("onyx-closures", "https://onyxplastic.com/hdpe-bottles-with-closures/",
          "Onyx Plastic", "", "HDPE bottles with closures · supply markets include Dubai and India",
          "HDPE bottles~HDPE bottles with closures",
          "Dubai and the UAE|we supply across India", "unknown"),
    _Page("petco", "https://www.petcogulf.com/about-us/",
          "PetcoGulf", "Dubai", "Jebel Ali · PET packaging and bottle applications",
          "PET bottles|Plastic bottles",
          "Jebel Ali Free Zone|Dubai UAE|manufacturers of PET", "manufacturer"),
    _Page("gulfcans", "https://www.gulfcans.com/about-us/",
          "Gulf Cans Industries Canco LLC", "Abu Dhabi", "ICAD 3 operations · aluminium monobloc cans",
          "Aluminium monobloc cans|Monobloc aerosol cans",
          "Abu Dhabi UAE|manufacturer|cosmetics", "manufacturer",
          alias="Gulf Cans Industries (Canco)"),
    _Page("rakglass", "https://rakghaniglassllc.com/",
          "RAK Ghani Glass LLC", "Ras Al Khaimah", "Pharmaceutical containers · vials",
          "Pharmaceutical glass containers|Type II vials",
          "glass container manufacturer|UAE", "manufacturer"),
    # Direct descriptions for existing founder entries are stored separately
    # from historical capability, quote, HS-code and manufacturing assumptions.
    _Page("mpipack", "https://mpipack.com/about-us/",
          "Modern Plastic Industry LLC", "Dubai", "CAP IT · Dubai Investment Park manufacturing",
          "Packaging crates|Plastic caps|Plastic closures~plastic caps and closures",
          "Dubai Investment Park|manufacturing facilities|cosmetics", "manufacturer", alias="CAP IT"),
    _Page("ipp", "https://www.ipp.ae/",
          "Integrated Plastics Packaging", "Dubai", "Lutfi Group · flexible film and barrier packaging",
          "Flexible packaging|High-barrier packaging|Perforated films|Anti-fog film",
          "United Arab Emirates|Lutfi Group|we manufacture", "manufacturer"),
    _Page("nuplas", "https://nuplas-uae.com/",
          "Nuplas Industries", "Dubai", "Jebel Ali · film, laminates and blister materials",
          "Rigid PVC film|Flexible multilayer laminates|BOPP films|Aluminium foil for blister pack",
          "Jebel Ali Free Zone|Manufacturing in the UAE", "manufacturer"),
    _Page("ducab", "https://ducab.com/",
          "Ducab", "", "Product finder · LV, MV and HV/EHV cables",
          "LV cables|MV cables|HV cables~HV EHV cables|EHV cables",
          "Cable manufacturer|UAE|Product finder", "manufacturer"),
    _Page("dmb-news", "https://dmb.ae/press-releases/ducab-metals-business-advances-the-future-of-energy-infrastructure-with-advanced-conductor-technology/",
          "Ducab Metals Business (DMB)", "Dubai", "Exhibitor release · conductor technology",
          "HTLS conductors",
          "September 1 2026|Dubai UAE|Ducab Group", alias="Ducab Metals",
          published="2026-09-01"),
    _Page("dmb", "https://dmb.ae/",
          "Ducab Metals", "Dubai", "Products · rod, conductor, wire and strip ranges",
          "Copper rods|Aluminum rods|Copper conductor|Aluminum conductor|Copper wire|Aluminum wire|"
          "Copper strips|Aluminum strips", "Dubai UAE|Jebel Ali|wires manufacturer", "manufacturer"),
    _Page("leminar", "https://leminarindustries.com/",
          "Leminar Industries", "Dubai", "Fire and life safety · Dubai Industrial City",
          "Coated fire rated ducts|Non-coated fire rated ducts|Curtain fire dampers|HVAC ductwork",
          "Dubai Industrial City|leading manufacturer", "manufacturer"),
    _Page("vista-caps", "https://www.vistaplast.net/caps-lids",
          "Vista Plastic Industry", "Dubai", "Plastic caps · available styles",
          "Screw caps|Snap caps|Flip-top caps|Disc caps",
          "plastic cap manufacturer|Dubai UAE", "manufacturer"),
    _Page("onyx-caps", "https://onyxplastic.com/flip-top-screw-caps/",
          "Onyx Plastic", "Dubai", "Available sizes · flip-top closures",
          "20mm flip-top cap|24mm flip-top cap|28mm flip-top cap|32mm flip-top cap|"
          "38mm flip-top cap|Screw caps", "based in Dubai|Screw caps manufacturer", "manufacturer"),
    _Page("metro", "https://metrointl.net/",
          "Metro International LLC", "", "Product groups · dispensing and closures",
          "Dispenser pump|Trigger sprayers|Flip-top caps|Push pull caps|Plastic closures|Metal closures",
          "United Arab Emirates|Metro International LLC"),
    _Page("aalmir", "https://aalmirplastic.com/products/molded-products/closures-lids/",
          "Aalmir Plastic Industries", "Sharjah", "Moulded products · lids and closures",
          "Flip top closures|Custom caps|Can lids", "Sharjah|UAE manufacturer", "manufacturer"),
    _Page("malibu", "https://malibuplastic.com/",
          "Malibu Plastic Industries", "Dubai", "Dubai sites · PET preform production",
          "PET preforms", "PET preforms manufacturing|Dubai UAE", "manufacturer"),
    _Page("hcm", "https://harwal.net/our-companies/hcm/",
          "Harwal Container Manufacturing", "Dubai", "Harwal Group · HCM production",
          "PET preforms|PET bottles|HDPE closures",
          "manufacturer in the UAE|Dubai Investments Park|HCM", "manufacturer", publisher="Harwal Group"),
    _Page("frf", "https://frf.ae/",
          "Fujairah Rockwool Factory", "Fujairah", "Rockwool industrial insulation products",
          "Rockwool slabs|Rockwool blankets|Rockwool pipes|Rockwool loose wool",
          "manufacturer of rockwool insulation|UAE", "manufacturer"),
    _Page("fplast-prod", "https://www.fujairahplastic.com/products/",
          "Fujairah Plastic", "Sharjah", "Products · bags and film",
          "PP shrink film|Stretch film|LD frozen food bag|LD bakery bag",
          "Sharjah|Search By Material"),
    _Page("g-extrusions", "https://gulfex.com/?gulfservice=extrusion",
          "Gulf Extrusion", "", "Extrusion · aluminium profiles and available alloys",
          "Aluminium profiles|EN AW 6060 aluminium profile~EN AW 6060|EN AW 6063 aluminium profile~6063|"
          "EN AW 6005A aluminium profile~6005A|EN AW 6061 aluminium profile~6061|"
          "EN AW 6082 aluminium profile~6082",
          "Toll Free in UAE|Aluminium profiles|Alloys including EN AW 6060 6063 6005A 6061 6082",
          "manufacturer"),
    _Page("oils", "https://rawaromatic.com/fragrance-compounds/",
          "Raw Aromatic Perfumes Trading LLC", "Dubai", "Dubai manufacture · fragrance compounds",
          "Fragrance compounds|Fragrance oils|Perfume oils",
          "Fragrance oil manufacturer|made in Dubai|UAE", "manufacturer"),
    _Page("lopaz", "https://lopazperfumes.com/",
          "LOPAZ Perfumes", "Ajman", "Bulk fragrance oil · concentrates",
          "Bulk fragrance oil|Body mist|50 ml perfumes",
          "Perfume manufacturer|Ajman United Arab Emirates", "manufacturer"),
    _Page("oeg", "https://www.oeg.ae/",
          "Olfactory & Essences Global FZC", "Sharjah", "SAIF Zone · aromatherapy portfolio",
          "Essential oils|Diffuser oils", "Sharjah UAE|UAE manufacturer", "manufacturer"),
    _Page("rime", "https://rimegroup.com/products/heat-exchangers-coils/",
          "rime Group FZE", "Dubai", "Heat exchangers · custom finned tube coils",
          "Finned tube heat exchangers|Condenser coils|Evaporator coils",
          "manufacturing|Dubai United Arab Emirates", "manufacturer"),
    _Page("dolphin", "https://dolphinhvac.ae/ac-coils",
          "Dolphin HVAC-R", "Ajman", "A/C coils · refrigerant and liquid applications",
          "HVAC coils|Condenser coils|Evaporator coils|Chilled water coils|Cooling coils",
          "Ajman United Arab Emirates|A C coils|production of comprehensive varieties of HVAC coils",
          "manufacturer"),
    _Page("catalyst", "https://catalystgroup.ae/trading/",
          "Catalyst Group", "Sharjah", "Copper coils and fittings · wholesale and distribution",
          "Copper coils|Copper tubes|AC copper pipe",
          "Sharjah UAE|wholesalers distributors", "distributor"),
    _Page("mueller", "https://leminar.net/products/mueller-industries/",
          "Leminar Global", "Dubai", "Mueller Streamline · copper tubing, fittings and ACR coils",
          "Copper tubes~copper tubing|Copper fittings|Copper ACR coils ASTM B280~ACR coils ASTM B 280",
          "Dubai United Arab Emirates|Mueller Streamline|Leminar offers|copper products", "distributor"),
    # Product, material, neck finish and mass stay within a single table row.
    _Page("rawasy-pet", "https://www.rawasyplastic.com/category/products/pet-preform/",
          "Rawasy", "Sharjah", "PET preform technical specifications",
          "", "Sharjah United Arab Emirates|PET preform manufacturer", "manufacturer"),
    _Page("rawasy", "https://www.rawasyplastic.com/category/products/closure/",
          "Rawasy", "Sharjah", "Bottle closures · screw-cap specifications",
          "", "Sharjah United Arab Emirates|closures are manufactured", "manufacturer"),
    _Page("bluewave", "https://bluewavepack.com/products/pet-preforms",
          "Blue Wave Plastic Packaging", "Sharjah", "PET preforms and HDPE closure · UAE and Indian facilities",
          "", "Sharjah UAE|we produce PET preforms|United Arab Emirates and Indian facilities", "manufacturer"),
    _Page("gulfex-about", "https://gulfex.com/about-us/",
          "Gulf Extrusion LLC", "Dubai", "Al Ghurair Group · aluminium extrusion",
          "Aluminium extrusion", "Al Ghurair Group|United Arab Emirates", "manufacturer"),
    _Page("polyfab-main", "https://www.polyfabonline.com/",
          "Polyfab Plastic Industry LLC", "Ajman", "Product ranges · PVC and HDPE",
          "PVC pipes|PVC fittings|HDPE pipes|HDPE fittings~HDPE pipes fittings",
          "Ajman U A E|plastic pipe manufacturer", "manufacturer"),
    _Page("arabindia-b2b", "https://arabindia.com/arab-india-spices-b2b-sector/",
          "Arab India Spices", "Ajman", "B2B · Ajman headquarters",
          "Bulk pulses|Ground spices", "Ajman United Arab Emirates"),
    _Page("abudhabi-vegoil", "https://advocuae.com/",
          "Abu Dhabi Vegetable Oil Company", "Abu Dhabi", "Our products · cooking oils",
          "Corn oil|Sunflower oil|Canola oil", "Advoc UAE|our products|private label manufacturer",
          "manufacturer", alias="Abu Dhabi Vegetable Oil Company (ADVOC)"),
    # An exhibitor profile is a self-description hosted by its organiser.
    # Treat it as a lead only. Neither site nor free-zone suffix proves a lot's origin.
    _Page("inno-ksa", "https://exhibitor.beautyworldksa.com/exhibitor-search-en/exhibitor-search.detail.html/innovative-group-fze.html",
          "Innovative Group FZE", "", "About us and pump categories · plants named in UAE and China",
          "Plastic bottles|Lotion pumps|Dispenser pumps|Mist sprayer pumps|Trigger pumps|"
          "HDPE bottles~HDPE PET bottles|PET bottles|Flip top caps|Airless pumps",
          "United Arab Emirates|Sharjah|Quwain UAE|Ningbo China|manufacturer",
          "manufacturer", "directory", "Beautyworld Saudi Arabia"),
    _Page("inno-food", "https://www.saudifoodmanufacturing.com/exhibitors/innovative-group-plastic-manufacturing-llc",
          "Innovative Group Plastic Manufacturing LLC", "", "Exhibitor overview · rigid packaging",
          "Plastic food containers|Rigid plastic packaging~plastic rigid packaging",
          "United Arab Emirates|food containers", "unknown", "directory", "SaudiFood Manufacturing"),
    _Page("kimoha-icc", "https://iccuae.ae/member-details/?member_id=124",
          "Kimoha Entrepreneurs FZCO", "Dubai", "ICC UAE membership profile · packaging labels",
          "Printed self adhesive labels|Plain self adhesive labels~plain and printed self adhesive labels",
          "ICC UAE|Dubai|manufacturing and marketing|Enterprise Kimoha in Dubai",
          "manufacturer", "trade_body", "ICC UAE", alias="Kimoha"),
    # Explicitly identity-only. A business name or exhibition sector is not a
    # capability. In particular a company called 'Perfumes' proves no recipe.
    _Page("rasasi-show", "https://beautyworld-dubai.ae.messefrankfurt.com/dubai/en/exhibitor-search.detail.html/rasasi-perfumes-manufacturing-llc.html",
          "Rasasi Perfumes Manufacturing LLC", "", "2026 exhibitor list · address country only",
          "", "2026 exhibitor list|United Arab Emirates|Address Rasasi Perfumes Manufacturing LLC",
          "unknown", "directory", "Beautyworld Dubai"),
    _Page("sterling-show", "https://beautyworld-dubai.ae.messefrankfurt.com/dubai/en/exhibitor-search.detail.html/sterling-perfumes-industries-llc.html",
          "Sterling Perfumes Industries LLC", "", "2026 exhibitor list · address country only",
          "", "2026 exhibitor list|United Arab Emirates|Address Sterling Perfumes Industries LLC",
          "unknown", "directory", "Beautyworld Dubai"),
)


# Exact product anchors alone survive additions such as 'no longer made'.
# Prefer a review of the changed page over renewing withdrawn product evidence.
WITHDRAWAL = re.compile(
    r"\b(?:not (?:manufactur\w*|(?:a )?produc\w*|offer\w*|suppl(?:y|ies|ied)|sell\w*|"
    r"(?:(?:currently|presently) )?available)|discontinued|no longer|out of production|"
    r"cease[ds]? (?:to|production)|out of stock|defunct|shut down|liquidation|"
    r"closed permanently|permanently closed)\b", re.I,
)


class _Text(HTMLParser):
    def __init__(self):
        super().__init__()
        self.fragments = []
        self.hidden = None

    def handle_starttag(self, tag, attrs):
        if not self.hidden and tag in ("script", "style", "template", "svg", "noscript"):
            self.hidden = tag

    def handle_endtag(self, tag):
        if tag == self.hidden:
            self.hidden = None

    def handle_data(self, text):
        if not self.hidden:
            self.fragments.append(text)


def products():
    for p in _PAGES:
        source = {
            "id": f"gulf:{p.key}", "url": p.url, "title": f"{p.name} · {p.locator}",
            "publisher": p.publisher or p.name, "kind": p.kind,
        }
        if p.published:
            source["published"] = p.published
        yield source


def parse_product(source_id: str, body: bytes):
    page = next((p for p in _PAGES if source_id == f"gulf:{p.key}"), None)
    if not page or not body or len(body) > SOURCE_LIMIT:
        raise ValueError("Unexpected UAE product page.")
    parser = _Text()
    parser.feed(body.decode("utf-8-sig"))
    parser.close()
    words = " " + identity(" ".join(parser.fragments)) + " "
    if WITHDRAWAL.search(words):
        raise ValueError(f"Review possible product withdrawal at {source_id}.")
    products = [c.split("~") for c in page.claims.split("|") if c]
    required = [page.name, page.city, page.alias, *page.anchors.split("|"), *(x[-1] for x in products)]
    for fact in required:
        if fact and " " + identity(fact) + " " not in words:
            raise ValueError(f"Review {source_id}: missing anchor {fact!r}.")
    row = {
        "source": source_id, "country": "AE", "name": page.name,
        "products": [x[0] for x in products], "role": page.role,
        "scope": "product", "status": "listed", "locator": page.locator,
    }
    if page.city:
        row["city"] = page.city
    if page.alias:
        row["aliases"] = [page.alias]
    if page.kind == "company":
        row["website"] = "https://" + urlsplit(page.url).hostname + "/"
    if page.key in SPECS:
        return variants(page.key, body, row)
    if not products and page.kind == "directory":
        row["scope"] = "identity"
    Record.model_validate(row)
    return [row]
