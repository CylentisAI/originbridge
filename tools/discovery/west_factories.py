"""Structured producer listings in the Kazakhstan and Belarus factory directories."""
from __future__ import annotations

import re

# Both sites use the same sector slugs. These are discovery entry points only.
# Never infer that every factory in a section makes its namesake product.
PAGES = (
    ("cables", "KZ BY", "Cables and wires", "kabelno-provodnikovoe-proizvodstvo"),
    ("valves", "KZ BY", "Pipeline fittings", "proizvodstvo-truboprovodnoy-armatury-i-detaley"),
    ("rubber", "KZ BY", "Technical rubber", "proizvodstvo-rezinotekhnicheskikh-izdeliy"),
    ("polymer", "KZ BY", "Polymer products", "proizvodstvo-izdeliy-iz-polimerov"),
    ("board", "KZ BY", "Paper and board", "proizvodstvo-cellyulozy-kartona-i-bumagi"),
    ("plastics", "KZ BY", "Polymers and plastics", "proizvodstvo-polimerov-plastmass"),
    ("pipes", "KZ", "Pipes and tubing", "proizvodstvo-trub-iz-stali-chuguna-i-splavov"),
    ("dairy", "KZ BY", "Dairy", "proizvodstvo-moloka-i-molochnykh-produktov"),
    ("oils", "KZ BY", "Edible oils", "maslozhirovaya-promyshlennost"),
)

# Only map specific products from the manufacturer's own affirmative clause.
# Splitting on downstream context avoids indexing an application as a supply.
_CLAIM = re.compile(
    r"\b(?:производ(?:ств[оеуам]|ством|ит(?:ел(?:ь|я|ей|ем|ями|и))?|им|ят)|"
    r"выпуск(?:е|а|ает|ают|аем)|изготовлени[еяюи]|изготавлива(?:ем|ет|ют))\s+"
)
_END = re.compile(
    r"[.;:!?]|\b(?:оборудовани\w*|машин\w*|завод\w*|предприяти\w*|применени\w*|"
    r"сырь\w*|поставщик\w*|предназначенн\w*|проект\w*|для|изготовител\w*|импорт\w*|"
    r"закуп\w*|приобрета\w*|использу\w*|изготовленн\w*)\b"
)
_HISTORICAL = re.compile(
    r"\b(?:ранее|первоначально|изначально|начал[аио]?|история|наладить|создавал\w*|"
    r"планировал\w*|в (?:19|20)\d{2} году)\b"
)
_EXCLUDED = re.compile(
    r"(?i)\b(?:ип|кх|оф|фоп|сз|индивидуальн\w*|предпринимател\w*|самозанят\w*|фермерск\w*|"
    r"крестьянск\w*|военн\w*|оборонн\w*|дистрибьютор\w*|импорт[её]р\w*|планиру\w*|"
    r"прекратил\w*|не (?:производ|выпуска|изготавл)\w*|не занима\w*|ликвидирован\w*)\b"
)
_LEGAL = re.compile(r"(?i)\b(?:[оз]?ао|тоо|ооо|одо|тдоо|зао|оао|llc|llp|inc|jsc|ltd|руп|чуп)\b")
_TRADE = re.compile(
    r"(?i)завод|фабрик|пласт|кабел|комбинат|молоч|агро|упак|полимер|сталь|хим|металл|пром|"
    r"труб|электр|резин|cable|pack|гидро|техно|пищ|энерго|арматур|маш|молок|индустр|"
    r"картон|бум|компани|oil|сыр|гофро|групп|автопровод"
)
_CABLE = (
    (r"силов\w+ и контрольн\w+ кабел\w*", ("Power cables", "Control cables")),
    (r"(?:волоконно[ -])?оптическ\w+ кабел\w*", ("Fibre optic cables",)),
    (r"кабельно[- ]+проводников\w+ продукци\w+", ("Cables", "Wires")),
    (r"кабел\w+ и проводов", ("Cables", "Wires")),
    (r"кабельн\w+ арматур\w+", ("Cable fittings",)),
    (r"кабел(?:я|ей)|кабельной продукции", ("Cables",)),
)
_PRODUCTS = (
    (r"запорно[- ]регулирующ\w+ арматур\w+", ("Shut-off control valves",)),
    (r"запорн\w+ и регулирующ\w+ арматур\w+", ("Shut-off valves", "Control valves")),
    (r"трубопроводн\w+ арматур\w+", ("Pipeline valves",)),
    (r"отводов", ("Pipe elbows",)),
    (r"шлангов и трубок", ("Hoses", "Tubing")),
    (r"резинов\w+ смесей", ("Rubber compounds",)),
    (r"резинов\w+ обуви", ("Rubber footwear",)),
    (r"силиконов\w+ резин", ("Silicone rubber products",)),
    (r"уплотнителей", ("Seals",)),
    (r"ппр трубы", ("PPR pipes",)),
    (r"стеклопластиков\w+ труб", ("Fibreglass pipes",)),
    (r"стальн\w+(?: и круглых)? труб", ("Steel pipes",)),
    (r"профилей пвх", ("PVC profiles",)),
    (r"пенополистирола", ("Expanded polystyrene",)),
    (r"стрейч[- ]пленки", ("Stretch film",)),
    (r"полиэтиленов\w+ термоусадочн\w+ пленки", ("Polyethylene shrink film",)),
    (r"полиэтиленов\w+ пленки", ("Polyethylene film",)),
    (r"полиэтиленов\w+ (?:мешков и )?пакетов", ("Polyethylene bags",)),
    (r"упаковки из (?:различных видов )?картона", ("Cardboard packaging",)),
    (r"гофрокартона", ("Corrugated cardboard",)),
    (r"бумаги, кальки", ("Paper", "Tracing paper")),
    (r"полиэфирного гранулята пэт", ("PET granules",)),
    (r"полиэфирных волокон и нитей", ("Polyester fibres", "Polyester yarn")),
    (r"полипропилена", ("Polypropylene",)),
    (r"гибкой упаковки", ("Flexible packaging",)),
    (r"сыров моцарелла и сулугуни", ("Mozzarella cheese", "Sulguni cheese")),
    (r"молока и (?:натуральных )?молочных продуктов", ("Milk",)),
    (r"детского молочного питания", ("Dairy baby food",)),
    (r"растительн\w+ масла", ("Vegetable oil",)),
    (r"подсолнечн\w+ масла", ("Sunflower oil",)),
    (r"растительных жиров", ("Vegetable fats",)),
)


def _compile(spec):
    return tuple((re.compile(r"\b(?:" + pattern + r")\b"), labels) for pattern, labels in spec)


_CABLE_CLAIMS = _compile(_CABLE)
_OTHER_CLAIMS = _compile(_PRODUCTS)


def claims(name, summary):
    """Return short product facts only, never a profile description or contacts."""
    if not name or not summary or _EXCLUDED.search(name + " " + summary):
        return []
    if not (_TRADE.search(name) or _LEGAL.search(name)
            or (_LEGAL.search(summary[:72]) and name.casefold() in summary[:100].casefold())):
        return []
    found = []
    text = summary.casefold().replace("ё", "е")
    for hit in _CLAIM.finditer(text):
        if _HISTORICAL.search(re.split(r"[.;!?]", text[:hit.start()])[-1]):
            continue
        # A line or tool "for the production of" a good is not production of that good.
        if re.search(r"\b(?:для|под|без|с целью|планируется)\s+$", text[max(0, hit.start()-24):hit.start()]):
            continue
        phrase = _END.split(text[hit.end():hit.end()+140], maxsplit=1)[0]
        # A specific cable claim must not turn into a second generic match.
        for pattern, products in _CABLE_CLAIMS:
            if pattern.search(phrase):
                found.extend(products)
                break
        for pattern, products in _OTHER_CLAIMS:
            if pattern.search(phrase):
                found.extend(products)
    return list(dict.fromkeys(found))
