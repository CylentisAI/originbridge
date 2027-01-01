"""Conservative translations for advertised product phrases, never HS or origin codes."""
from __future__ import annotations

import re
import unicodedata


def _fold(value: str) -> str:
    text = unicodedata.normalize("NFKD", value.casefold())
    return " ".join("".join(c for c in text if not unicodedata.combining(c)).split())


def _words(terms):
    # One longest match per span. "Paper cups" is not an offer for raw paper.
    keys = sorted(terms, key=len, reverse=True)
    return re.compile(r"\b(?:" + "|".join(map(re.escape, keys)) + r")\b")


_EN = {
    term.strip().lower(): term.strip() for term in """
    Tuna fishing|Leather accessories|PU accessories|Sugar sticks|Sugar pouch|Adhesives|
    Industrial detergents|Detergent powders|Detergents|Textile auxiliaries|Poultry|Edible fats|
    Margarine|Ghee|Shortening|Refined oils|Office furniture|Marine furniture|Wooden furniture|
    Furniture|Clothing|Knitwear|Garments|Denim|Wine|Spirits|Beer|PET preforms|HDPE closures|
    Confectionery|Biscuits|Sweets|Diamonds|Jewellery|Insulated panels|Pipe isolation|
    Fruit juices|Grass jelly|Industrial gases|Medical gases|Ship models|Eggs|Chicken|
    Electrical cables|Alcoholic beverages|Packaging equipment|Processing equipment|Cement|
    Plastic packaging|Wrap around labels|Self-adhesive labels|Cake decorations|Roasted coffee|
    Flours|Animal feed|Animal feeds|Aquarium fish flakes|Dairy products|Long life milk|Ice cream|
    Cosmetics|Perfumes|Toothpastes|Toiletries|Edible oil|Spices|Rum|Vinegar|Cans|Mirrors|
    Metal boxes|Filing systems|Envelopes|Shopping bags|Sacks|Paper cups|Carbonated soft drinks|
    Syrup|Glass reinforced plastic mouldings|Boats|Tissue paper|Toilet soaps|Paint|Paints|
    Coatings|Wraparound labels|Shrink sleeves|Laminated flexible packaging|Berries|Pasta|Juices|
    Jams|Acetic acid|Raspberries|Blackberries|Strawberries|Apples|Plums|Mushrooms|Dried fruits|
    Aronia|Chokeberry|Glazed nuts|Flour|Wheat flour|Pasta products|Fruit and nut bars|
    Natural honey|Honey|Bee products|Children’s clothing|Vegetables|Tomato paste|Dried vegetables|
    Frozen vegetables|Dried fruit|Cotton yarn|Cotton fabric|Bed linen|Bed sheets|Curtain fabrics|
    Curtains|Towels|Honey products|Turkey meat|Frozen fruit|Frozen berries|Wheat|Sunflower oil|
    Canned vegetables|Tomato puree|Iced tea|Flavoured milk|Jam|Canned foodstuffs|
    Self-adhesives|Sausages|Burgers|Nuggets|Sauces|Foam|Printed paper|Thermal paper
    """.strip().split("|")
}
_EN_PATTERN = _words(_EN)
_ES = {
    "envases de vidrio": "Glass containers", "envases de metal": "Metal containers",
    "envases de plastico pet": "PET containers", "tubos laminados": "Laminated tubes",
    "envases de carton corrugado": "Corrugated cardboard packaging",
    "envases y embalajes de carton y papel": "Cardboard and paper packaging",
    "cierres plasticos": "Plastic closures", "cierres": "Closures",
    "bolsas al vacio": "Vacuum bags", "bolsas doypack": "Stand-up pouches",
    "empaques flexibles": "Flexible packaging", "sellos": "Seals", "biopolimeros": "Biopolymers",
    "uniones para tuberias": "Pipe joints", "fittings": "Pipe fittings",
    "envases de papel": "Paper packaging", "envases y bolsas de papel": "Paper bags and packaging",
    "envases de carton": "Cardboard packaging", "envases de cartulina": "Paperboard boxes",
    "envases de plastico": "Plastic containers", "envases rigidos": "Rigid packaging",
    "envases plasticos": "Plastic containers", "envases flexibles": "Flexible packaging",
    "envases termoformados": "Thermoformed containers",
    "envases plasticos termoformados": "Thermoformed plastic containers",
    "envases y embalajes": "Packaging", "envases para alimentos": "Food packaging",
    "papel y carton": "Paper and cardboard products", "carton corrugado": "Corrugated cardboard",
    "cajas de carton corrugado": "Corrugated cardboard boxes", "cajas de carton": "Cardboard boxes",
    "cajas plasticas": "Plastic boxes", "cajas de bebida": "Beverage crates",
    "cintas": "Tape", "cintas adhesivas": "Adhesive tape", "adhesivos": "Adhesives",
    "adhesivos industriales": "Industrial adhesives", "hot melt": "Hot melt adhesives",
    "adhesivos pvc": "PVC adhesives", "adhesivos de pvc": "PVC adhesives",
    "selladores": "Sealants", "recubrimientos": "Coatings", "troqueles": "Cutting dies",
    "etiquetas": "Labels", "etiquetas autoadhesivas": "Self-adhesive labels",
    "bolsas reutilizables": "Reusable bags", "bolsas de papel": "Paper bags",
    "bolsas plasticas": "Plastic bags", "bolsas": "Bags", "sacos": "Sacks",
    "resinas de ingenieria": "Engineering resins", "polietileno": "Polyethylene",
    "polipropileno": "Polypropylene", "espuma polietileno": "Polyethylene foam",
    "espuma de polietileno": "Polyethylene foam", "espuma": "Foam",
    "poliestireno expandido": "Expanded polystyrene products", "film": "Film",
    "film stretch": "Stretch film", "stretch film": "Stretch film",
    "film pentacapas": "Five-layer film", "film de polietileno": "Polyethylene film",
    "masterbatch": "Masterbatch", "tapas": "Caps", "tapas plasticas": "Plastic caps",
    "botellas": "Bottles", "botellas plasticas": "Plastic bottles", "bidones": "Drums",
    "botellas de vidrio": "Glass bottles", "botellas pet": "PET bottles",
    "tuberias": "Pipes", "tuberias de polietileno corrugadas": "Corrugated polyethylene pipes",
    "tuberias de polietileno": "Polyethylene pipes", "tuberias de pvc": "PVC pipes",
    "mangueras de pvc": "PVC hoses", "fitting": "Pipe fittings", "cuerdas": "Ropes",
    "tintas de impresion": "Printing inks", "tintas": "Inks", "tintas flexograficas": "Flexographic inks",
    "tinta flexograficas": "Flexographic inks", "muebles reciclados": "Recycled furniture",
    "bandejas termoformadas": "Thermoformed trays", "laminas": "Sheets", "bobinas": "Rolls",
    "hojalata": "Tinplate", "tejidos": "Fabrics", "telas industriales": "Industrial fabrics",
    "productos compostables": "Compostable products", "plasticos inyectados": "Injection moulded plastics",
    "platos": "Plates", "vasos": "Cups", "cafe": "Coffee", "cacao": "Cocoa",
    "pina": "Pineapple", "mango": "Mango", "banano": "Banana",
}
_ES_PATTERN = _words(_ES)


def english_items(text: str) -> list[str]:
    text = re.split(r"\b(?:import of|import and distribution|(?<!and )distributor of|for packing|inputs?|"
                    r"raw materials?|other than|except|does not|without|no longer|purchasing of|"
                    r"purchase of|buying|excluding|supplied by)\b", _fold(text), 1)[0]
    return [_EN[m[0]] for m in _EN_PATTERN.finditer(text)]


def spanish_items(text: str) -> list[str]:
    text = re.split(r"\b(?:excepto|sin|no fabrica|no produce|residuos|reciclaje de|compra de|"
                    r"recoleccion|valorizacion|control de calidad|instrumentos para|"
                    r"materias primas para|insumos para|maquinas para)\b", _fold(text), 1)[0]
    # The end use of an ink, closure or machine does not supply that end product.
    text = re.split(r" para (?!tuberias\b)", text, 1)[0]
    return [_ES[m[0]] for m in _ES_PATTERN.finditer(text)]


def directory_title(title: str) -> list[str]:
    """Keep named industrial goods separate from ingredients and end uses."""
    text = _fold(title)
    for pattern, item in (
        (r"coffee (?:processing )?system\b", "Coffee processing equipment"),
        (r"\b(?:body )?scrub\b", "Body scrub"),
        (r"\bmoisturizer\b", "Moisturizer"),
        (r"\bcocoa (?:body )?cream\b", "Body cream"),
        (r"\bcocoa lotion\b", "Body lotion"),
        (r"\bhoney dew melon\b", "Honeydew melon"),
        (r"\bcoffee porter\b", "Porter beer"),
        (r"\b(?:coffee|mint) .*soap\b", "Soap"),
        (r"\bwater storage tank\b", "Storage tank"),
        (r"\bwashing machine cleaner\b", "Cleaning agent"),
        (r"\btravel fabric suitcases\b", "Travel suitcases"),
        (r"\bsweets in chocolate\b", "Chocolate-coated sweets"),
        (r"\bblanks for pet preform plastic bottles\b", "PET preforms"),
    ):
        if re.search(pattern, text):
            return [item]
    return [title]


def industrial_items(text: str) -> list[str]:
    """The free-zone Production field sometimes includes marketing text or examples."""
    if "baby diapers" in text.casefold() and "paints and varnishes" in text.casefold():
        return ["Baby diapers", "Paints", "Varnishes"]
    corrections = {
        "adhesive tape-adhesive tape": "Adhesive tape",
        "cabinet furnute": "Cabinet furniture",
        "tea and juice-containing drink": "Juice drink",
        "for mattress pads": "", "sticky bum": "", "bimetallic": "", "black": "",
        "bone flour": "Bone meal", "other plastic products": "",
    }
    result = []
    for value in re.split("[,;]", text):
        value = re.sub(r" in the assortment$", "", value.strip(" ."))
        value = corrections.get(value.casefold(), value)
        if 2 < len(value) <= 130:
            result.extend(directory_title(value))
    return result


def food_items(text: str) -> list[str]:
    """Ingredient lists, dietary examples and flavour variants aren't product offers."""
    text = re.split(r"(?i)\b(?:flavou?rs?|ingredients?|fruit additives)\s*:", text, 1)[0]
    text = re.sub(r"\([^()]*\)", "", text).split("(", 1)[0]
    if re.match(r"^\d+[.)] ", text):
        # Subordinate variants under numbered headings are not independent supplies.
        return [item.strip(" .:") for item in re.findall(r"\b\d+[.)] ([^,;]+)", text)
                if " in " not in item and len(item) < 70]
    result = []
    group = None
    for item in re.split("[,;]", text):
        if item.strip().endswith(":"):
            group = item.strip(" :")
            result.append(group)
            continue
        if item.lstrip().startswith("-"):
            continue
        item = re.sub(r"^(?:\d+[.)]\s*|/ *)", "", item.strip(" .:"))
        if re.search(r"(?i)\b(?:flavou?r|with jam|pureed|various|assorted|duo|kinds|dessert|"
                     r"puréed|ingredients?|convenience foods)\b", item) or item.lower() == "fruit":
            continue
        if group and item:
            group_key = group.casefold()
            if group_key in {"dried berries", "dried fruit"}:
                result.append("Dried " + item)
            elif group_key in {"fruit compotes", "preserve", "juices"}:
                result.append(item + " " + group_key.rstrip("s").removeprefix("fruit "))
            continue
        if re.match(r'(?i)^(?:mayonnaise|ketchup|vinegar)\b', item):
            item = item.split()[0]
        if 2 < len(item) < 90:
            result.append(item)
    return result
