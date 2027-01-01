"""Refresh UAE industry listings from public HTML without sending a case or search term.

Only extract company, UAE location and labelled product facts from each card.
A directory's product tags are leads, never proof of manufacture or origin.
"""
from __future__ import annotations

from html.parser import HTMLParser
import re

from cepa.discovery.contracts import Record, SOURCE_LIMIT
from tools.discovery.gulf_products import WITHDRAWAL, parse_product, products

_DIRECTORIES = {
    "packaging": "Packaging",
    "manufacturing": "Manufacturing & Industry",
    "food-manufacturing": "Food Manufacturing",
}
_PUBLISHER = "UAE Industry Insider"
_EMIRATES = frozenset({
    "Dubai", "Abu Dhabi", "Ras Al Khaimah", "Sharjah", "Ajman", "Umm Al Quwain", "Fujairah",
})


def feeds():
    """Open category indexes discover companies. Reviewed product pages corroborate claims."""
    for slug, name in _DIRECTORIES.items():
        yield {
            "id": f"gulf:{slug}", "kind": "directory", "countries": ["AE"],
            "url": f"https://www.uaeindustryinsider.com/directory/{slug}",
            "publisher": _PUBLISHER, "title": f"{_PUBLISHER} · {name}",
        }
    for source in products():
        yield {**source, "countries": ["AE"]}


# Product tags can also name services and materials *used* by equipment.
# Avoid presenting collection, machinery inputs or services as available stock.
_SERVICE = re.compile(
    r"(?i)\b(?:recycling|reclaim|collection|trade|trading|services?|consultancy|repair|"
    r"(?:contract|private label|toll) manufacturing|inspection|real estate|factory units|"
    r"private labell?ing|private label|rental|processing services|maintenance|"
    r"(?:reverse )?logistics|support|commissi[o]ning|installation|distribution|"
    r"investments?|warehouses?|land|partnerships?|disposition|consulting|"
    r"industrial space|engineering design|r&d|design|marketing|management|"
    r"training|material recovery|waste-to-energy|waste treatment|landfill diversion|"
    r"(?:alternative fuel )?co-processing|sourcing|material specifications|collaborations?|"
    r"factory plots?|(?:product|application) development|commercial shipping|"
    r"(?:material|scrap) handling|innovation and learning centres?|turnkey projects?|"
    r"testing|relocation|employment|brand|delivery|retail boutiques|bakery retail|"
    r"pilot-scale processing|(?:^| )export supply|foodservice supply|horeca supply)\b"
)
# A process (e.g. cutting or printing) is not a claim of stocked sheet or labels.
# Keep it as sector evidence only when no actual product tags are available.
_ACTIVITY = re.compile(
    r"(?i)\b(?:printing(?: and (?:finishing|coating))?|coding|marking|binding|gluing|"
    r"die-making|stamping|converting|die-cutting|finishing|labelling|lamination|"
    r"decoration|shaping|anodising|coating|co-packing|re-?packing|capping|sealing|wrapping|"
    r"bottling|blending|manufacturing|refurbishment|production|processing|packing|"
    r"sorting|milling|refining|portioning|breeding|farming|storage|conveying|"
    r"assembly|batching|fabrication|welding|palletising|laser cutting|bending|rolling|"
    r"engineering|technology|automation|embellishment|solutions|building|construction|"
    r"exports?|shipbuilding|steelmaking|injection moulding|catering|pre-press|"
    r"contract packaging|filling|fill and finish|recirculating aquaculture(?: \(ras\))?)$"
)
_EQUIPMENT = re.compile(r"(?i)\b(?:machines?|machinery|equipment|presses|systems?|lines)\b")
_MATERIAL = re.compile(r"(?i)\b(?:plastic|glass|pet|hdpe|pvc|aluminium|paper|steel|bottles?|cans?|film|labels?)\b")
_CARD = re.compile(r"/directory/company/([a-z0-9][a-z0-9-]{1,150})")
_TAG = frozenset({"p", "h3", "span"})
_SKIP = frozenset({"script", "style", "svg", "template", "noscript"})


def _declared_role(description: str) -> str:
    """Only use a direct leading role, never the role of a client or overseas parent."""
    heading = re.match(
        r"(?i)^((?:[a-z-]+,? ){0,8}?)(manufacturer|maker|producer|distributor|wholesaler)\b",
        description,
    )
    if not heading or re.search(
        r"(?i)\b(of|for|by|to|from|with|not|no|former|serving|exhibitor|entry|site|"
        r"subsidiary|regional|sales|office|brand|retailer|agent|representative|partner|branch)\b",
        heading[1],
    ):
        return "unknown"
    return "distributor" if heading[2].lower() in {"distributor", "wholesaler"} else "manufacturer"


class _Listings(HTMLParser):
    """Read structured fields only. Mixed pages, missing company IDs or tags fail closed."""

    def __init__(self, source: str):
        super().__init__()
        self.source = source
        self.rows = []
        self._visited = set()
        self._card = None
        self._skip = None
        self._tag = None

    def handle_starttag(self, tag, attrs):
        if self._skip:
            return
        if tag in _SKIP:
            self._skip = tag
            return
        if tag == "article":
            if self._card is not None:
                raise ValueError("Nested UAE directory listings.")
            self._card = {"p": [], "h3": [], "span": [], "ids": set()}
            self._tag = None
            return
        if self._card is None:
            return
        if tag == "a":
            url = dict(attrs).get("href") or ""
            m = _CARD.fullmatch(url)
            if m:
                self._card["ids"].add(m[1])
        if tag in _TAG:
            if tag == "span" and not self._card["p"]:
                return  # category and decorative badges before the heading
            self._tag = tag
            self._text = []

    def handle_data(self, data):
        if not self._skip and self._tag:
            self._text.append(data)

    def handle_endtag(self, tag):
        if self._skip:
            if self._skip == tag:
                self._skip = None
            return
        if self._card is None:
            return
        if tag == self._tag:
            field = " ".join("".join(self._text).split())
            if field:
                self._card[tag].append(field)
            self._tag = None
        if tag == "article":
            self._finish(self._card)
            self._card = None
            self._tag = None

    def _finish(self, card):
        if not card["ids"]:
            return
        if len(card["ids"]) != 1 or len(card["h3"]) != 1 or len(card["p"]) < 2 or not card["span"]:
            raise ValueError("Unknown UAE company card layout.")
        slug, = card["ids"]
        if slug in self._visited:
            raise ValueError("Repeated UAE company card.")
        self._visited.add(slug)
        loc = card["p"][0]
        row = {
            "source": self.source, "country": "AE", "name": card["h3"][0],
            "role": _declared_role(card["p"][1]), "status": "listed", "scope": "product",
            "locator": f"Company profile /directory/company/{slug} · product tags",
        }
        if loc.endswith(", UAE") and loc[:-5] in _EMIRATES:
            row["city"] = loc[:-5]
        elif loc not in {"United Arab Emirates", "UAE"}:
            return  # e.g. overseas exhibitors
        labels = card["span"]
        if WITHDRAWAL.search(" ".join([*card["p"], *labels])):
            return
        equipment = any(_EQUIPMENT.search(s) for s in labels)
        row["products"] = list(dict.fromkeys(
            s for s in labels
            if not _SERVICE.search(s) and not (
                equipment and _MATERIAL.search(s) and not _EQUIPMENT.search(s)
            )
        ))
        if not row["products"]:
            return
        goods = [label for label in row["products"] if not _ACTIVITY.search(label)]
        if goods:
            row["products"] = goods
        else:
            row["scope"] = "sector"
        # Do not infer a plant, country of origin or website from the profile URL.
        Record.model_validate(row)
        self.rows.append(row)


def parse(source_id: str, body: bytes):
    """Parse one bounded UTF-8 page. Empty or changed pages cannot clear the index."""
    if source_id not in {f"gulf:{slug}" for slug in _DIRECTORIES}:
        return parse_product(source_id, body)
    if not body or len(body) > SOURCE_LIMIT:
        raise ValueError("Invalid UAE source size.")
    parser = _Listings(source_id)
    parser.feed(body.decode("utf-8-sig"))
    parser.close()
    if parser._card is not None or not parser.rows:
        raise ValueError("Empty or incomplete UAE directory.")
    return parser.rows
