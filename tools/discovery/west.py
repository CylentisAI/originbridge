"""Public, product-level sourcing feeds. Parsers read bytes only, never follow links."""
from __future__ import annotations

import json
import re
from urllib.parse import urlsplit

from lxml import html

from cepa.discovery.contracts import Record, SOURCE_LIMIT
from tools.discovery import west_factories
from tools.discovery.west_profiles import PROFILES
from tools.discovery.west_terms import directory_title, english_items, food_items, industrial_items, spanish_items


def _feed(code, countries, publisher, title, kind, url, **extra):
    return dict(id="west:" + code, countries=countries.split(), publisher=publisher,
                title=title, kind=kind, url=url, **extra)


def feeds():
    """The allowlist describes the public source, never a shipment or a customer."""
    for key, markets, industry, path in west_factories.PAGES:
        for country in markets.split():
            site = "factories." + country.lower()
            yield _feed(f"factory-{country.lower()}-{key}", country, site,
                        f"{site} — {industry} manufacturers", "directory", f"https://{site}/producers/{path}")
    for src, (country, publisher, kind, url, published, _) in PROFILES.items():
        yield _feed(src.split(":")[1], country, publisher, "Products — " + publisher, kind, url,
                    **({"published": published} if published else {}))
    yield _feed("cd-coffee", "CD", "Kawa Kivu", "Congolese coffee cooperatives", "directory",
                "https://kawakivu.com/")
    yield _feed("ru-honey", "RU", "Roskachestvo", "Honey market charter, production sites",
                "directory", "https://www.roskachestvo.gov.ru/honey/")
    yield _feed("kg-sez-plastic-products", "KG", "Bishkek Free Economic Zone",
                "Production directory — plastic products", "government",
                "https://sez.kg/?lang=en&wpbdp_category=plastic-products")
    for sector in ("building-materials-and-pvc", "cabinet-wooden-furniture", "electric-convectors",
                   "facing-plates", "innovative-technologies", "led-floodlights-and-underwater-lamps",
                   "light-and-textile-industry", "metal-structures", "paint-and-varnish-products",
                   "pipes-and-hoses", "printed-and-packaging-products", "sewing-products",
                   "soap-detergents", "soft-drinks", "twine-and-plastic-wrap"):
        yield _feed("kg-sez-" + sector, "KG", "Bishkek Free Economic Zone",
                    "Production directory — " + sector.replace("-", " "), "government",
                    f"https://sez.kg/?wpbdp_category={sector}&lang=en")
    yield _feed("ua-products", "UA", "Diia.Business", "Ukrainian Exporters Catalogue",
                "government", "https://api.business.diia.gov.ua/api/front/user-export-catalog-profile"
                "?take=120&skip=0&order=%7B%22id%22:%22DESC%22%7D&filter=%7B%22directionTypeId%22:1%7D")
    yield _feed("mu-industry", "MU", "Mauritius Chamber of Commerce and Industry",
                "MCCI members directory, industrial companies", "trade_body",
                "https://mcci.org/en/membership/members-directory/")
    yield _feed("am-garments", "AM", "Made in Armenia", "Garment manufacturers",
                "directory", "https://itcarmenia.github.io/about/")
    yield _feed("az-cotton", "AZ", "Azerbaijan Cotton Producers Association", "Local producers",
                "trade_body", "https://cotton.az/en/uzvl%C9%99rimiz-v%C9%99-t%C9%99r%C9%99fdaslar/")
    yield _feed("az-pomegranates", "AZ", "Azerbaijan Pomegranate Producers and Exporters Association",
                "Members and trading roles", "trade_body", "https://www.aniia.az/en/members/")
    yield _feed("kg-vegetables", "KG", "Association of Fruit and Vegetable Enterprises",
                "Member products by company", "trade_body", "https://afve.org/en/members/")
    yield _feed("cl-packaging", "CL", "Centro de Envases y Embalajes de Chile",
                "CENEM member activities", "trade_body", "https://cenem.cl/socios/")
    yield _feed("cl-plastics", "CL", "ASIPLA", "Chilean plastics converters", "trade_body",
                "https://asipla.cl/transformadores/")
    yield _feed("jo-olive", "JO", "Jordanian Olive Oil", "Find your supplier", "directory",
                "https://jordanianolive.com/find-your-supplier/")
    yield _feed("rs-food", "RS", "Serbian Private Label Association", "Serbian manufacturers",
                "trade_body", "https://serbianpl.rs/en/members/")
    for key, title in (("5565", "Paper and cardboard"), ("5566", "Paper and cardboard wares")):
        yield _feed("by-" + key, "BY", "Business-Inform", "Belarus Export — " + title,
                    "directory", f"https://www.belarus-export.com/catalogue/export/{key}/")
    for slug, pages in (("specialized-industries", 30), ("food-industry", 5), ("agricultural-sector", 5)):
        for page in range(1, pages + 1):
            suffix = f"page/{page}/" if page > 1 else ""
            yield _feed(f"cr-{slug}-{page}", "CR", "PROCOMER Costa Rica",
                        f"Supplier catalogue — {slug.replace('-', ' ')} p. {page}", "government",
                        f"https://suppliers.investincr.com/en/sectores/{slug}/{suffix}")
    # The displayed product, never the search filter, supplies the matching terms.
    for category, title in {
        11: "Hazelnuts", 12: "Processed produce", 13: "Juices", 16: "Tea", 19: "Cheese",
        22: "Bakery", 24: "Honey", 25: "Herbs and spices", 26: "Cereals", 27: "Oils",
        28: "Bags", 30: "Clothing", 31: "Accessories", 32: "Leather", 38: "Industrial products",
        47: "Packaging materials", 48: "Walnuts", 50: "Almonds", 51: "Furniture",
        52: "Cosmetics", 54: "Electronics", 55: "Construction materials",
    }.items():
        yield _feed(f"ge-{category}", "GE", "Enterprise Georgia", f"Trade with Georgia — {title}",
                    "government", f"https://tradewithgeorgia.com/products?category={category}")
    for slug, countries in (("food-industry", "KZ KG"), ("light-industry", "KZ"), ("agriculture", "KZ KG")):
        yield _feed("catf-" + slug, countries, "Central Asia Trade Forum",
                    "Trade exhibition — " + slug.replace("-", " "), "directory",
                    f"https://catradeforum.org/{slug}/", published="2024")


def _clean(s):
    return " ".join(s.replace("\u200b", "").replace("\ufeff", "").split())


def _text(node, path="."):
    matches = node.xpath(path)
    if not matches:
        return ""
    item = matches[0]
    return _clean(item if isinstance(item, str) else item.text_content())


def _website(s):
    """Only return a supplied HTTPS business website, never construct or fetch it."""
    host = urlsplit(s).hostname if s and s.startswith("https://") else ""
    if not host or re.search("instagram|facebook|twitter|linkedin|tiktok|youtube|whatsapp|wa.me", host):
        return None
    if any(mark in s for mark in ("?", "#", "@")):
        return None
    return s


_EXCLUDE = re.compile(
    r"(?i)\b(?:individual entrepreneur|sole proprietor(?:ship)?|private entrepreneur|"
    r"natural person|private enterprise|entrepreneur individuel|ФОП|ФЛП|ФО-П|"
    r"personas? f[ií]sicas?|fop|sp[d]? fop|PE|IE|contact person|contacto|"
    r"телефон|тел\.|phone|mobile|whats\s?app|e-?mail|tel[eé]fono|fax)\b|@|\d{7,}"
)

# Mixed registries can list individuals alongside companies. Prefer omissions to
# exposing a person's name. Business tokens also allow new firms through on refresh.
_BUSINESS = re.compile(
    r"(?i)\b(?:inc|ltd|llp|llc|ltee|ltée|limited|limitada|ltda|plc|jllc|о?jsc|[pcor]?jsc|pjsc|"
    r"co|company|corporation|corporaci[oó]n|coop(?:erative)?|s\.?\s?a|spa|s\.?r\.?l|r\.?l|"
    r"rue|unitary enterprise|factory|fabrica|group|grupo|firm|comercial|industr(?:y|ia|ies)|"
    r"plastics?|pl[aá]sticos|food[s]?|coffee|caf[eé]|agr[ií]cola|agro|farm[s]?|pack|packaging|"
    r"cosm[eé]tic[ao]?s?|textile[s]?|furniture|medical|trading|timber|products?|productos?|"
    r"fabrika|frozen|wood|wine[s]?|honey|tea|organic|technology|t[eé]cnica|international|"
    r"export|exportadora|georgia|ukraine|manufacturing|chocolate|cacao|chile|costa rica|"
    r"enterprise[s]?|[a-zА-Я]{2,8}-trade|cargo|natural|electric|builders?|"
    r"impresores|precision|metal|maquinaria|cable[s]?|suministros|pack[s]?|importadora|"
    r"supplier[s]?|cervecer[ií]a|servicios|tecnolog[ií]a[s]?|studio|socks|tape|laboratorios)\b"
)


def _business_name(country, name):
    if re.search(r"(?i)\b(?:i/?e|sole trader|individual|self[- ]employed|private person)\b", name):
        return False
    if country in {"GE", "UA", "CL", "CR", "BY"}:
        if re.search(r"(?i)\sby [a-zà-ÿ]+ [a-zà-ÿ]+\b|^enterprise\b", name):
            return False
        return bool(_BUSINESS.search(name) or re.fullmatch(r"[A-Z]{5,30}", name))
    return True


def _row(src, country, name, products, where, *, role="unknown", website=None, scope="product", native=()):
    name = _clean(name)
    products = list(dict.fromkeys(_clean(item) for item in products if item and _clean(item)))
    if not products or not name or _EXCLUDE.search(" ".join([name, *products, *native])):
        return
    # Factory cards already require a corporate marker and affirmative manufacturing clause.
    if src not in PROFILES and not src.startswith("west:factory-") and not _business_name(country, name):
        return
    if name.casefold() in {"unknown", "n/a", "private", "individual", "company", "-", "na"}:
        return
    record = dict(source=src, country=country, name=name, role=role, products=products, locator=where,
                  scope=scope, status="listed")
    if native:
        record["native"] = list(native)
    if website := _website(website):
        record["website"] = website
    yield Record.model_validate(record).model_dump(exclude_defaults=True, mode="json")


def _ukraine(src, body):
    obj = json.loads(body)
    if not isinstance(obj.get("data"), list) or len(obj["data"]) < obj["count"]:
        raise ValueError("Ukrainian catalogue needs a new page or changed format.")
    for item in obj["data"]:
        if item["country"]["code"] != "UA" or item["directionTypeId"] != 1:
            continue
        titles = [tr["title"] for entry in item["exportProfileProducts"]
                  for tr in entry["exportProduct"]["translations"] if tr.get("locale") == "en"]
        yield from _row(src, "UA", item["companyName"], titles, f'Export profile {int(item["id"])}',
                        role="exporter")


def _georgia(src, page):
    cards = page.xpath('//a[@class="wrap" and contains(@href,"/products/")]')
    for number, product in enumerate(cards, 1):
        name = _text(product, './/div[@class="produced"]/div')
        title = _text(product, './/h1')
        if not title or title.casefold() == name.casefold():
            continue
        # The English catalogue also accepts free-form local-language titles,
        # including contact names. Do not expose unreviewed text or its slug.
        if re.search(r"[\u10a0-\u10ff]", title):
            if not re.fullmatch(r"გარჩეული მზესუმზირა(?: \d{1,4} გრ)?", title):
                continue
            title = "Shelled sunflower seeds"
        if title.casefold() in {"weekend in georgia", "product and visual branding"}:
            continue
        if _text(product, './/div[@class="produced"]/small') != "Produced by":
            continue
        yield from _row(src, "GE", name, directory_title(title), f"Product card {number}, Produced by",
                        role="manufacturer")


def _factories(src, page):
    code = src.split("-")[1].upper()
    country = {"KZ": "Казахстане", "BY": "Беларуси"}[code]
    if f"в {country}" not in _text(page, "//title"):
        return
    for number, card in enumerate(page.xpath('//div[@class="item-factory"]/div[@class="desc-factory"]'), 1):
        if _text(card, './div[@class="manuf"][1]') != "Производитель":
            continue
        name = _text(card, './div[@class="tit-factory"]/a[starts-with(@href,"/producers/")]')
        items = west_factories.claims(name, _text(card, "./p[1]"))
        yield from _row(src, code, name, items, f"Producer card {number}, manufacturing description",
                        role="manufacturer")


def _costa_rica(src, page):
    for article in page.xpath('//article[contains(@class,"tease-product")]'):
        name = _text(article, './/a[@class="tease-section-vendor"]//p')
        title = _text(article, './/h4[@class="tease-title"]')
        if title and re.fullmatch("tease-[0-9]+", article.get("id", "")):
            labels = directory_title(title)
            if labels == [title] and re.match(r"(?i)^(?:tapas|envases|botellas|bolsas|cajas|"
                                               r"bandejas|café|espuma|productos en espuma)\b", title):
                labels.extend(spanish_items(title))
            yield from _row(src, "CR", name, labels,
                            "Product " + article.get("id")[6:], role="exporter")


def _chile(src, page):
    query = ('//div[@class="bdt-gallery-content-inner"]' if src.endswith("packaging")
             else '//div[contains(@class,"wpb_text_column")]/div[@class="wpb_wrapper"]')
    for n, node in enumerate(page.xpath(query), 1):
        text = _text(node)
        name = re.search(r"(?i)raz[oó]n social\s*:\s*(.+?)\s+(?:tel[eé]fono|direcci[oó]n|web|p[aá]gina web|"
                         r"[aá]rea (?:de )?trabajo)\s*:", text)
        details = re.search(r"(?i)[aá]rea (?:de )?trabajo\s*:\s*(.+)", text)
        if not name or not details:
            continue
        activity = details[1]
        if re.search(r"(?i)\b(?:reciclaje de|gesti[oó]n de residuos|compra de)\b", activity):
            continue
        items = spanish_items(activity)
        maker = re.search(r"(?i)^(?:fabricaci[oó]n|manufactura|producci[oó]n|fabricantes?)\b", activity)
        sector = bool(items) and set(items) <= {"Packaging", "Compostable products"}
        yield from _row(src, "CL", name[1], items, f"Member {n}, Área de trabajo",
                        role="manufacturer" if maker else "unknown", scope="sector" if sector else "product")


def _kyrgyzstan(src, page):
    if src.startswith("west:kg-sez-"):
        for node in page.xpath('//div[contains(@class,"wpbdp-listing-excerpt")]'):
            name = _text(node, './/div[@class="listing-title"]/a')
            details = _text(node, './/div[contains(@class,"wpbdp-field-excerpt")]/div[@class="value"]')
            key = re.search(r"\bwpbdp-listing-(\d+)\b", node.get("class"))
            if not key or not name or not re.search(r"\b(?:LLC|OJSC|CJSC|JSC)\b", name):
                continue
            yield from _row(src, "KG", name, industrial_items(details), f"Business {key[1]}, Production",
                            role="manufacturer")
        return
    for node in page.xpath('//article[@data-filter-text]'):
        name = _text(node, './/p[@class="member__name"]/a')
        region = _text(node, './/p[@class="member__meta"]')
        sector = " ".join(_text(tag) for tag in node.xpath('.//span[@class="tag--sector"]'))
        value = _clean(node.get("data-filter-text"))
        suffix = _clean(region + " " + sector)
        if not name or not suffix or not value.startswith(name + " ") or not value.endswith(suffix):
            continue
        fields = value[len(name):-len(suffix)].strip()
        key = _text(node, './/p[@class="member__name"]/a/@href').rstrip("/").split("/")[-1]
        yield from _row(src, "KG", name, food_items(fields), "Member " + key + ", product filter")


def _azerbaijan(src, page):
    if src.endswith("cotton"):
        for node in page.xpath('//*[@id="local-producers-panel"]//div[@class="pm-card-info"]'):
            if _text(node, "./span") == "Manufacturer":
                yield from _row(src, "AZ", _text(node, "./h3"), ["Cotton"], "Local Producers, Manufacturer",
                                role="manufacturer")
    else:
        for node in page.xpath('//div[@class="member_card"]'):
            name = _text(node, './div[@class="member_company"]')
            roles = _text(node, './span[@class="member_type"]').split("/")
            role = "exporter" if "Exporter" in roles else "unknown"
            yield from _row(src, "AZ", name, ["Pomegranate"], "Members, " + "/".join(roles),
                            role=role, website=_text(node, './/a[@class="member_link"]/@href'))


def _industry(src, page):
    if src == "west:mu-industry":
        for n, node in enumerate(page.xpath('//div[@class="offer"]'), 1):
            if _text(node, './div[@class="offercat"]') != "Industry":
                continue
            name = _text(node, './/div[@class="offertxtt"]/strong')
            activity = _text(node, './/div[@class="alltxt"]/p[@class="linwidth"]')
            maker = re.match(r"(?i)^(?:manufactur(?:e|ers?|ing)|production)\b", activity)
            if re.search("(?i)cutting and polishing|jewellery setting", activity):
                continue
            yield from _row(src, "MU", name, english_items(activity), f"Member {n}, Lines",
                            role="manufacturer" if maker else "unknown")
    elif src == "west:rs-food":
        for heading in page.xpath('//h3'):
            activity = heading.xpath('ancestor::*[.//p[strong[normalize-space(.)="Manufacturing activity"]]][1]')
            if activity and len(activity[0].xpath(".//h3")) == 1:
                text = _text(activity[0], './/p[strong[normalize-space(.)="Manufacturing activity"]]')
                yield from _row(src, "RS", _text(heading), english_items(text), "Manufacturing activity",
                                role="manufacturer")
    elif src.startswith("west:catf-"):
        country = None
        for node in page.xpath("//h2 | //h4"):
            if node.tag == "h2":
                country = {"Kazakhstan": "KZ", "Kyrgyzstan": "KG"}.get(_text(node))
            elif country and re.search(r"\bLL[CP]\b", _text(node)):
                group = node.xpath("ancestor::*[.//p[not(b or strong)]][1]")
                if group and len(group[0].xpath(".//h4")) == 1:
                    text = " ".join(_text(tag) for tag in group[0].xpath(".//p[not(b or strong)]"))
                    yield from _row(src, country, _text(node), english_items(text),
                                    "Exhibitor activity, " + country, scope="sector")


def _listings(src, page):
    if src == "west:cd-coffee":
        if "Congolese specialty coffee producers" not in _text(page):
            return
        for node in page.xpath('//div[@class="text-content"]//h2/a'):
            if "specialty coffee" in _text(node.getparent().getparent()).casefold():
                yield from _row(src, "CD", _text(node), ["Specialty coffee"],
                                "Congolese coffee cooperatives, " + _text(node))
    elif src == "west:ru-honey":
        if "рынка мёда" not in _text(page, "//title"):
            return
        for node in page.xpath('//div[@class="partner__info"]'):
            # The charter also lists retailers, trade bodies and private individuals.
            for name in re.findall(r"Производство:\s*(ООО «[^»]+»)", _text(node)):
                yield from _row(src, "RU", name, ["Honey"], "Charter participants, Производство",
                                role="manufacturer", native=["мёд"])
    elif src == "west:am-garments":
        for card in page.xpath("//article[@data-cats]"):
            items = [c for c in card.get("data-cats").split(",") if c != "Sustainable / Recycled"]
            yield from _row(src, "AM", _text(card, ".//h3"), items, "Garment manufacturer, product tags",
                            role="manufacturer", website=_text(card, './/a[starts-with(@href,"https://")]/@href'))
    elif src == "west:jo-olive":
        for node in page.xpath('//h2[@class="eael-entry-title"]/a'):
            if node.get("href", "").startswith("https://jordanianolive.com/"):
                yield from _row(src, "JO", _text(node), ["Olive oil"], "Olive oil supplier, " +
                                node.get("href").rstrip("/").split("/")[-1])
    elif src.startswith("west:by-"):
        rubric = "Paper and cardboard" if src.endswith("5565") else "Paper and cardboard wares"
        if rubric not in _text(page, "//title"):
            return
        for node in page.xpath('//table[@class="list"]//tr/td/a[@id]'):
            key = node.get("id")
            if re.fullmatch("s[0-9]+", key):
                yield from _row(src, "BY", _text(node), [rubric], "Company " + key[1:], scope="sector")


def _profile(src, page):
    country, publisher, kind, url, _, claims = PROFILES[src]
    text = _clean(" ".join(page.itertext())).casefold()
    if re.search(r"\b(?:no longer (?:produce|suppl|manufactur|sell)|ceased (?:operation|production)|"
                 r"discontinued|permanently closed|domain for sale|site suspended|access denied)", text):
        raise ValueError(f"Review changed or unavailable product page {src}.")
    for name, role, location, anchors, products in claims:
        if not all(piece.casefold() in text for piece in (name, location, *anchors)):
            raise ValueError(f"Product or business evidence changed in {src}.")
        link = url if kind == "company" and name == publisher else None
        yield from _row(src, country, name, products, f"{name} — {anchors[0]}",
                        role=role, website=link)


def parse(source_id: str, body: bytes):
    """Fail closed for malformed responses. Empty results are not a valid refresh."""
    feed = next((feed for feed in feeds() if feed["id"] == source_id), None)
    if not feed or not body or len(body) > SOURCE_LIMIT:
        raise ValueError("Invalid source or response size.")
    code = source_id.split(":")[1].split("-")[0]
    if code == "ua":
        rows = list(_ukraine(source_id, body))
    else:
        parser = html.HTMLParser(encoding="utf-8", no_network=True, remove_comments=True)
        page = html.fromstring(body, parser=parser)
        for node in page.xpath("//script|//style|//noscript|//template"):
            node.drop_tree()
        handler = {"ge": _georgia, "cr": _costa_rica, "kg": _kyrgyzstan, "az": _azerbaijan,
                   "cl": _chile, "mu": _industry, "rs": _industry, "catf": _industry,
                   "site": _profile, "factory": _factories}.get(code, _listings)
        rows = list(handler(source_id, page))
    if not rows or any(row["country"] not in feed["countries"] for row in rows):
        raise ValueError(f"No usable evidence or market mismatch for {source_id}.")
    return rows
