"""Match the item being bought, including its qualifiers, in one product statement.

The lexicon improves bilingual matching, but is not a catalogue of allowed
products. Unseen parts and part numbers still match by their own words.
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
import re

from cepa.discovery.contracts import normalize
from cepa.discovery import measures

_GROUPS = {
    # Each value is a set of equivalent nouns, not a list of related industries.
    "bottle": "bottles flacon flacons botella botellas زجاجة زجاجات قنينة قناني عبوة عبوات قارورة قوارير",
    "flask": "flasks دورق دوارق",
    "stopper": "stoppers سدادة سدادات",
    "lid": "lids",
    "closure": "closures cap caps tapas غطاء اغطية",
    "pump": "pumps bomba bombas مضخة مضخات",
    "dispenser": "dispensers موزع موزعات",
    "sprayer": "sprayers atomizer atomizers spritzers spritzer بخاخ بخاخات",
    "dropper": "droppers قطارة قطارات",
    "container": "containers حاوية حاويات",
    "jar": "jars برطمان برطمانات مرطبان مرطبانات",
    "tube": "tubes tubing تيوب انبوب انابيب",
    "carton": "cartons كرتون كرتونة كراتين",
    "box": "boxes cajas علبة علب صندوق صناديق",
    "service": "services خدمة خدمات",
    "accessory": "accessories ملحق ملحقات",
    "insulation": "عزل عازل",
    "slab": "slabs",
    "blanket": "blankets بطانية بطانيات",
    "cup": "cups اكواب كوب",
    "cover": "covers غلاف اغلفة",
    "spring": "springs نابض نوابض",
    "packaging": "packing تعبئة تغليف",
    "label": "labels stickers sticker etiquetas ملصق ملصقات",
    "film": "films افلام اغشية",
    "pouch": "pouches اكياس كيس",
    "bag": "bags حقيبة حقائب",
    "preform": "preforms قوالب_اولية",
    "valve": "valves valvula valvulas صمام صمامات محبس محابس",
    "flange": "flanges فلنجة فلنجات شفة شفاه",
    "manifold": "manifolds مشعب مشعبات",
    "actuator": "actuators مشغل مشغلات",
    "profile": "profiles extrusions extrusion extruded extruidos مقطع مقاطع قطاع قطاعات بثق مبثوق مبثوقة بروفيل بروفيلات",
    "casting": "castings cast مسبوك مسبوكة مسبوكات سباكة",
    "tray": "trays صينية صواني حامل حوامل مجرى مجاري",
    "filter": "filters فلتر فلاتر مرشح مرشحات",
    "rebar": "rebars armaturna تسليح",
    "oring": "orings",
    "gasket": "gaskets حشية حشيات جوان جوانات",
    "seal": "seals اختام مانع موانع",
    "glazing": "تزجيج",
    "conductor": "conductors موصل موصلات",
    "granule": "granules حبيبات",
    "ghee": "سمن سمنة",
    "cement": "اسمنت", "sand": "رمل رمال",
    "tape": "tapes شريط اشرطة",
    "kernel": "kernels لب لباب",
    "cable": "cables كابل كابلات كوابل",
    "wire": "wires wiring سلك اسلاك",
    "harness": "harnesses ضفيرة ضفائر",
    "gland": "glands جلاند",
    "motor": "motors محرك محركات",
    "winding": "windings ملفات",
    "capacitor": "capacitors مكثف مكثفات",
    "resistor": "resistors مقاومة مقاومات",
    "transformer": "transformers محول محولات",
    "battery": "batteries بطارية بطاريات",
    "tyre": "tyres tire tires اطار اطارات",
    "pharmaceutical": "pharmaceuticals دواء ادوية",
    "module": "modules وحدة وحدات",
    "connector": "connectors موصل موصلات",
    "sensor": "sensors حساس حساسات مستشعر مستشعرات",
    "switch": "switches مفتاح مفاتيح",
    "pcb": "pcbs لوحة_دوائر",
    "semiconductor": "semiconductors اشباه_الموصلات",
    "chip": "chips microchip microchips رقاقة رقائق",
    "circuit": "circuits دوائر دائرة",
    "housing": "housings",
    "duct": "ducts قناة قنوات",
    "spare": "spares",
    "nozzle": "nozzles فوهة فوهات",
    "shaft": "shafts عمود اعمدة",
    "motorcycle": "motorcycles",
    "wheel": "wheels عجلة عجلات",
    "rim": "rims",
    "scrub": "scrubs مقشر",
    "balm": "balms مرهم",
    "moisturizer": "moisturizers moisturiser moisturisers مرطب",
    "shampoo": "shampoos شامبو",
    "serum": "serums مصل_تجميل",
    "beer": "beers porter cerveza lager ipa بيرة",
    "melon": "melons شمام",
    "biscuit": "biscuits cookies cookie بسكويت",
    "candy": "candies حلوى",
    "cake": "cakes كعكة",
    "beverage": "beverages drinks drink مشروبات",
    "juice": "juices عصير",
    "sauce": "sauces صلصة",
    "extract": "extracts خلاصة مستخلص",
    "capsule": "capsules كبسولة كبسولات",
    "bearing": "bearings محمل محامل",
    "enclosure": "enclosures حاويات_معدنية",
    "gear": "gears ترس تروس",
    "bolt": "bolts براغي",
    "screw": "screws برغي",
    "washer": "washers وردة وردات",
    "fastener": "fasteners مثبتات",
    "board": "boards boardstock",
    "sheet": "sheets لوح الواح",
    "foil": "foils رقاقة_معدنية",
    "pipe": "pipes piping ماسورة مواسير",
    "fitting": "fittings وصلة وصلات",
    "coating": "coatings طلاء دهان دهانات",
    "machine": "machines machinery ماكينة مكينة الات آلة",
    "equipment": "معدات",
    "lubricant": "lubricants مزلقات",
    "oil": "oils aceite aceites زيت زيوت",
    "mesh": "meshes شبك",
    "rod": "rods قضيب قضبان",
    "yacht": "yachts يخت يخوت",
    "suitcase": "suitcases",
    "system": "systems انظمة نظام",
    "spread": "spreads",
    "date": "dates تمر تمور",
    "yoghurt": "yogurt زبادي",
    "concentrate": "concentrates مركزات",
    "tea": "شاي",
    "snack": "snacks",
    "fragrance": "fragrances perfume perfumes عطر عطور عطرية عطري",
    "peptide": "peptides ببتيد ببتيدات",
    "emulsifier": "emulsifiers مستحلب مستحلبات",
    "polymer": "polymers بوليمر بوليمرات",
    "resin": "resins راتنج راتنجات",
    "soap": "soaps صابون",
    "cream": "creams كريم كريمات",
    "alternative_milk": "",
    "milk": "leche حليب لبن",
    "powder": "powders مسحوق بودرة",
    "chocolate": "chocolates شوكولاتة شوكولاته شوكولا شيكولاتة",
    "cocoa": "cacao كاكاو",
    "butter": "زبدة",
    "coffee": "café قهوة بن",
    "bean": "beans حبوب",
    "sugar": "سكّر سكر",
    "salt": "ملح",
    "egg": "eggs بيض",
    "fish": "fishes pescado سمك اسماك",
    "salmon": "salmones سلمون",
    "shrimp": "shrimps prawns prawn روبيان جمبري",
    "tuna": "تونة",
    "beef": "بقري بقر",
    "chicken": "chickens دجاج",
    "glove": "gloves قفاز قفازات",
    "feed": "feeds علف اعلاف",
    "poultry": "دواجن",
    "meat": "meats لحوم لحم",
    "cheese": "cheeses جبن اجبان جبنة",
    "honey": "عسل",
    "gelatin": "gelatine جيلاتين",
    "whey": "مصل",
    "flour": "دقيق طحين",
    "fabric": "fabrics نسيج اقمشة قماش",
    "yarn": "yarns خيوط خيط",
    "fibre": "fiber fibers fibres الياف",
    "thread": "threads",
    "button": "buttons زر ازرار",
    "zipper": "zippers سحاب سحابات",
    "sole": "soles نعل نعال",
}
_ALIASES = {
    "aluminium": "aluminum aluminium-based aluminio المنيوم الومنيوم المونيوم",
    "brass": "نحاس_اصفر",
    "copper": "cobre نحاس نحاسية نحاسي",
    "metal": "metals metalic metallic معدن معدني معدنية معادن",
    "glass": "زجاج زجاجية زجاجي",
    "wood": "wooden خشب خشبي خشبية",
    "rubber": "مطاط مطاطي مطاطية",
    "steel": "acero فولاذ فولاذية فولاذي صلب",
    "stainless": "ستانلس ستانليس ستينلس",
    "iron": "حديد حديدية",
    "paper": "ورق ورقية ورقي",
    "cardboard": "paperboard مقوى",
    "plastic": "plastics بلاستيك بلاستيكي بلاستيكية لدائن",
    "silicone": "سيليكون سليكون",
    "cotton": "قطن قطنية",
    "polyester": "بوليستر",
    "polypropylene": "pp بوليبروبيلين",
    "polyethylene": "pe polythene بوليثيلين",
    "pvc": "", "upvc": "", "cpvc": "", "pc": "polycarbonate بوليكربونات",
    "petg": "", "pmma": "acrylic", "hdpe": "", "ldpe": "", "bopp": "", "pbt": "", "abs": "",
    "imported": "مستورد مستوردة", "bulk": "سائب سائبة", "sunflower": "عباد_الشمس",
    "pushon": "", "snapon": "", "narrow": "ضيق ضيقة", "wide": "عريض عريضة",
    "threaded": "ملولب ملولبة",
    "plantbased": "نباتي نباتية", "vegan": "",
    "nitrile": "نتريل", "latex": "لاتكس",
    "separate": "standalone separately individual individually منفصل منفصلة مستقلة مستقل",
    "origin": "originating", "pure": "نقي نقية", "sterile": "معقم معقمة",
    "left": "يسار", "right": "يمين", "handed": "", "cane": "قصب",
    "rockwool": "stonewool", "amber": "بنية بني", "opaque": "معتم معتمة", "clear": "transparent شفاف شفافة",
    "black": "اسود سوداء", "white": "ابيض بيضاء", "blue": "ازرق زرقاء", "red": "احمر حمراء",
    "green": "اخضر خضراء", "yellow": "اصفر صفراء", "long": "طويل طويلة", "short": "قصير قصيرة",
    "neck": "عنق رقبة", "finish": "", "grade": "درجة", "foodgrade": "", "size": "مقاس سعة",
    "whole": "fullcream كامل كاملة", "skimmed": "skim منزوع", "goat": "ماعز", "refined": "مكرر مكررة",
    "unrefined": "خام_نباتي", "nondairy": "", "coconut": "", "dairy": "البان",
    "fliptop": "flipcap", "alternative": "alternatives بديل بدائل",
    "silicon": "سيليسيوم",
    "pet": "بولي_ايثيلين_تيريفثالات",
    "electric": "electrical كهربائي كهربائية كهرباء",
    "electronic": "electronics الكتروني الكترونية الكترونيات",
    "airless": "ايرلس ايرليس",
    "lotion": "لوشن",
    "cosmetic": "cosmetics تجميل تجميلي تجميلية",
    "outer": "external خارجي خارجية",
    "tempered": "toughened مقسى",
    "woven": "منسوج منسوجة", "nonwoven": "", "uncoated": "", "unprinted": "", "nonsterile": "",
    "seamless": "", "welded": "ملحوم ملحومة", "insulated": "معزول معزولة", "uninsulated": "",
    "printed": "مطبوع مطبوعة",
    "coated": "مطلي مطلية",
    "architectural": "معمارية معماري",
    "rigid": "صلبة",
    "flexible": "مرن مرنة",
    "rotary": "دوار دوارة",
    "industrial": "صناعي صناعية",
    "powdered": "مجفف مجففة dried",
    "frozen": "مجمد مجمدة",
    "organic": "عضوي عضوية",
    "virgin": "بكر",
    "recycled": "معاد",
    "food": "foods غذائية غذائي اغذية",
    "oud": "عود",
    "rose": "ورد",
    "olive": "olives زيتون",
    "body": "bodies جسم اجسام",
    "assembly": "assemblies تجميع", "subassembly": "subassemblies", "premachined": "", "rough": "",
    "machined": "machining", "instrument": "instrumentation", "remote": "", "direct": "", "mount": "mounted mounting",
    "raised": "", "face": "", "flat": "", "slipon": "", "weld": "welding", "forged": "", "blind": "",
    "hand": "hands يد يدين ايدي اياد",
    "raw": "خام نيء نيئة",
    "bronze": "برونز برونزي برونزية", "liquid": "سائل سائلة", "solid": "",
    "hazelnut": "hazelnuts بندق", "roasted": "roast محمص محمصة", "chopped": "مفروم مفرومة مجروش مجروشة",
    "unroasted": "", "adhesive": "لاصق لاصقة", "ground": "مطحون مطحونة",
    "epdm": "ايبدم", "ceramic": "ceramics خزف خزفي خزفية سيراميك",
    "ball": "كروي كروية", "globe": "كروي_المقعد", "butterfly": "فراشة",
    "gate": "بوابي بوابية", "check": "منع_الرجوع", "needle": "ابري ابرية",
    "corrugated": "مموج مموجة", "soft": "ناعمة ناعم لين",
    "coiled": "ملفوف ملفوفة", "sealing": "احكام", "dose": "dosage جرعة",
    "carbon": "كربون كربوني", "solenoid": "كهرومغناطيسي", "screwtop": "لولبي لولبية",
}
_WORDS = {normalize(x): k for groups in (_GROUPS, _ALIASES)
          for k, words in groups.items() for x in (k, *words.split())}
_STOP = frozenset(normalize("""a an the of to on at with by and or from in for made make how it its new from to as only
                    type s x unit units item items no per piece pieces pcs piece product products component
                    components materials material supplies supply supplier suppliers manufacturers manufacturer
                    trading production parts part goods general other etc industry manufacturing factory
                    company enterprises export exports limited ltd llc kit kits set sets some
                    retail proprietary formula size sizes distributor
                    من هذا هذه علي على في ضمن الى مع ل و او او ما شركة شركات مصانع مصنع منتج منتجات مستلزمات
                    مكونات مكون قطعة قطع نوع مواد مادة المورد الموردين الموردون مورد موردين""").split())
# A requested origin cannot be satisfied by the location of a seller.
# Keep this test ahead of place parsing as well as technical tokenization.
_ORIGIN = re.compile(
    r"\b(?:(?:made|manufactured|produced|fabricated|grown|assembled)[\s-]+(?:in|within)|"
    r"(?!(?:custom|ready|factory|machine|purpose|man|hand|tailor|home|well|specially|pre|self|lab|laboratory)[\s-])"
    r"[a-z][a-z.]{1,28}[\s-]+(?:made|manufactured|produced|grown)(?![\s-]+(?:of|from|by|using|with|to|for|out))|"
    r"of (?:[a-z.]+ )?origin|country of origin|locally (?:sourced|manufactured)|"
    r"(?:ال)?منشا|(?:تصنيع|انتاج|صناع[ةه]) (?:محلي[ةه]?|اماراتي[ةه]?)|"
    r"(?:(?:ال)?مصنوع[ةه]?|صنع|يصنع|تصنع|مصنع[ةه]? محليا?)(?:\s+(?:في|ب[\u0621-\u064a]+|محليا?))|"
    r"(?:ال)?مصنع[ةه]?\s+(?:في|محليا?)|ذات منشا)\b")


def requires_origin(text):
    return bool(_ORIGIN.search(normalize(text).translate(_DASHES)))


_DASHES = str.maketrans({c: "-" for c in "‐‑‒–—−"})
_PHRASES = (
    (r"\b(?:غير (?:ال)?مكرر[ةه]?)\b", "unrefined"),
    (r"\bnon[\s-]*return(?=\s+valve)\b", "check"),
    (r"\b(?:non[\s-]*woven|(?:ال)?غير (?:ال)?منسوج[ةه]?)\b", "nonwoven"),
    (r"\b(?:(?:non|un)[\s-]*coated|(?:ال)?غير (?:ال)?مطلي[ةه]?)\b", "uncoated"),
    (r"\b(?:(?:non|un)[\s-]*printed|(?:ال)?غير (?:ال)?مطبوع[ةه]?)\b", "unprinted"),
    (r"\b(?:non[\s-]*sterile|(?:ال)?غير (?:ال)?معقم[ةه]?)\b", "nonsterile"),
    (r"\b(?:(?:non|un)[\s-]*insulated|(?:ال)?غير (?:ال)?معزول[ةه]?)\b", "uninsulated"),
    (r"\b(?:seam[\s-]*less|بدون لحام|غير ملحوم[ةه]?)\b", "seamless"),
    (r"\bslip[\s-]+on\b", "slipon"),
    (r"\bsub[\s-]+assembl(y|ies)\b", "subassembly"),
    (r"\bpre[\s-]+machined\b", "premachined"),
    (r"\b(?:بدون هواء|خالي[ة]? من الهواء|مفرغ[ة]? من الهواء|محكم[ة]? التفريغ|air[\s-]+less)\b", "airless"),
    (r"\b(?:بولي ايثيلين تيريفثالات|polyethylene terephthalate|p\.e\.t\.)\b", "pet"),
    (r"\bss\s*[- ]?(\d{3}l?)\b", r"stainless steel \1"),
    (r"\b(?:stainless[\s-]+steel|ss(?=\s*\d{3}\b)|(?:ال)?(?:فولاذ|صلب|حديد) (?:ال)?مقاوم (?:ل(?:ل)?صدا|الصدا)|ستانل(?:ي)?س ستيل)\b", "stainless steel "),
    (r"\b(?:chlorinated[\s-]+(?:polyvinyl chloride|pvc)|pvc[\s-]+c)\b", "cpvc"),
    (r"\b(?:unplasticised[\s-]+(?:polyvinyl chloride|pvc)|unplasticized[\s-]+(?:polyvinyl chloride|pvc)|pvc[\s-]+u)\b", "upvc"),
    (r"\b(?:(?:ال)?بولي (?:بروبلين|بروبيلين))\b", "polypropylene"),
    (r"\b(?:left|right)[-\s]+hand(?:ed)?\s+thread(?:s|ed)?\b", lambda m: m[0].split("-")[0].split(" ")[0] + " handed threaded"),
    (_ORIGIN, "origin "),
    (r"\b(?:rock[\s-]+wool|stone[\s-]+wool|(?:ال)?صوف (?:ال)?صخري)\b", "rockwool"),
    (r"\b(?:الواح|الوح) rockwool\b", "slab rockwool"),
    (r"\b(?:non[\s-]+dairy|dairy[\s-]+free)\b", "nondairy"),
    (r"\b(?:full[\s-]+cream|كامل (?:ال)?دسم)\b", "whole"),
    (r"\b(?:منزوع (?:ال)?دسم|خالي (?:ال)?دسم)\b", "skimmed"),
    (r"\b(?:batter(?:y|ies)[\s-]+packs?)\b", "battery pack"),
    (r"\b(?:plant[\s-]+based|meat[\s-]+free|meatless)\b", "plantbased"),
    (r"\b(?:stand[\s-]+alone|sold separately|separately supplied|على حدة|علي حدة|كل علي حدة)\b", "separate"),
    (r"\b(?:flip[\s-]+top)\b", "fliptop"),
    (r"\b(?:دوار|عباد) (?:ال)?شمس\b", "sunflower"),
    (r"\b(?:push[\s-]+on)\b", "pushon"),
    (r"\b(?:snap[\s-]+on)\b", "snapon"),
    (r"\b(?:pump[\s-]+dispensers?|dispensing[\s-]+pumps?)\b", "pump"),
    (r"\b(?:polyvinyl chloride)\b", "pvc"),
    (r"\b(?:high[\s-]+density polyethylene)\b", "hdpe"),
    (r"\b(?:low[\s-]+density polyethylene)\b", "ldpe"),
    (r"\b(?:علب|علبة|صناديق|صندوق) (?:ال)?كرتون(?:ية|ي)?\b", "carton"),
    (r"\b(?:semiconductor chips?|electronic chips?)\b", "semiconductor"),
    (r"\b(?:printed circuit boards?|لوح(?:ة|ات) (?:ال)?دوائر (?:ال)?مطبوعة)\b", "pcb"),
    (r"\b(?:اشباه الموصلات)\b", "semiconductor"),
    (r"\b(?:نحاس اصفر)\b", "brass"),
    (r"\b(?:screw[\s-]+caps?)\b", "screwtop closure"),
    (r"\b(?:o[\s-]*rings?|حلقة (?:مانعة|مطاطية) للتسرب)\b", "oring"),
    (r"\b(?:reinforcing (?:steel )?bars?|حديد (?:ال)?تسليح)\b", "steel rebar"),
    (r"\b(?:pumps?[\s-]+bottles?)\b", "pump bottle"),
    (r"\b(?:pet (?:food|care|toys?|accessories))\b", "petcare"),
)
_FOLD = tuple((re.compile(p), v) for p, v in _PHRASES)
_TOKENS = re.compile(r"[^\W_]+")
_SPLIT = re.compile(r"(?<!\d)[,،]|[,،](?!\d)|[;+&\n•|؛]|\s+/\s+|\b(?:and|plus|و)\b")
_GENERIC = _STOP | frozenset(_ALIASES) | frozenset(
    "grade standard quality range certified continuous standard assembly main base finished packaging hdpe ldpe pvc".split())
_MATERIALS = (
    frozenset("pet petg pmma hdpe ldpe pvc cpvc upvc polypropylene abs ps pla pc tritan pbt".split()),
    frozenset("aluminium copper iron steel brass bronze zinc plastic glass rubber wood silicone cotton polyester".split()),
    frozenset("316 304 316l 304l 317 317l 321 347 410 430 904l 6061 6063 6082 7075".split()),
    frozenset("t4 t5 t6".split()),
    frozenset("essential sunflower olive palm canola coconut lubricant mineral engine fragrance fish sesame".split()),
    frozenset("epdm nbr hnbr fkm viton polyurethane silicone".split()),
    frozenset("ball gate globe butterfly solenoid check needle".split()),
    frozenset("beef goat poultry chicken pork lamb".split()),
    frozenset("plastic metal glass wood silicone rubber".split()),
    frozenset("refined unrefined raw".split()), frozenset("skimmed whole".split()),
    frozenset("black white amber clear red blue green yellow".split()),
    frozenset("short long".split()), frozenset("screwtop fliptop".split()),
    frozenset("organic synthetic".split()), frozenset("virgin recycled".split()),
    frozenset("rigid flexible".split()), frozenset("ac dc".split()),
    frozenset({"woven","nonwoven"}), frozenset({"coated","uncoated"}),
    frozenset({"printed","unprinted"}), frozenset({"sterile","nonsterile"}),
    frozenset({"seamless","welded"}), frozenset({"insulated","uninsulated"}),
    frozenset({"liquid", "solid"}), frozenset({"whole", "chopped", "ground", "sliced"}),
    frozenset({"raw", "roasted"}), frozenset({"unroasted", "roasted"}),
)
_PLASTIC = _MATERIALS[0] | {"polyethylene", "plastic"}


@dataclass(frozen=True, slots=True)
class Part:
    text: str
    tokens: frozenset[str]
    head: str
    sizes: tuple[tuple[str, str], ...]
    included: tuple["Part", ...] = ()
    shared: tuple[str, ...] = ()

    @property
    def primary(self):
        return self.head in _GROUPS

    def fields(self):
        return {"item": self.text, "key": self.head, "specifications": sorted(self.tokens - {self.head}),
                "included": [p.fields() for p in self.included], "shared": list(self.shared)}


def _word(w: str) -> str:
    if w in _WORDS:
        return _WORDS[w]
    if w.startswith(("ب", "ل")) and w[1:].removeprefix("ال") in _WORDS:
        return _WORDS[w[1:].removeprefix("ال")]
    if w.startswith("ال"):
        return _WORDS.get(w[2:], w[2:])
    if len(w) > 4 and w.endswith("s") and not w.endswith(("ss", "us", "is", "ous", "ics", "gas")):
        return w[:-1] if w.isascii() and w.isalpha() else w
    return w


def _clean(text: str):
    s = normalize(text).translate(_DASHES).replace("_", " ")
    for pattern, replacement in _FOLD:
        s = pattern.sub(replacement, s)
    return s


_NEGATIVE = (r"(?:without|w\s*/\s*o|free of|excluding|exclude|except(?: for)?|excl\.?|never|other than|anything but|no|not|minus|بدون|من دون|دون|بلا|"
             r"غير(?: شامل)?|خالي[ةه]? من|باستثناء|عدا|ليس(?:ت)?|ممنوع|لا [يت]حتوي علي)")
_EXCEPT = re.compile(r"(?:[\s,،:;·/(\[{]+|^)" + _NEGATIVE + r"[\s:-]+")
_BRACKET = re.compile(r"[\(\[\{]([^()\[\]{}]{1,300})[)\]}]")
# Bind a negated material to its own item before treating surrounding
# conjunctions as new items. Information after the closing bracket stays
# positive, e.g. a neck size or a separately requested component.
_PROPERTY = (r"(?:\d+(?:[.,]\d+)?(?:\s*/\s*\d{3}|\s*(?:ml|mm|cm|kg|mg|g|l|litres?|liters?|"
             r"microns?|µm|مم|مل|كغ|لتر))|[^\W_]+)")
_NEGATED_MATERIAL = re.compile(r"\bnon(?:[\s-]+|(?=pet|pvc|hdpe|ldpe|metal|plastic|glass))(" + _PROPERTY + r")\b")


_POST_NEGATION = re.compile(
    r"\b(?:banned|prohibited|excluded|forbidden|not (?:acceptable|permitted|allowed|required|to be used)|"
    r"غير (?:مقبول[ةه]?|مسموح[ةه]?|مطلوب[ةه]?)|محظور[ةه]?)\b")
_MIXED_CLAUSE = re.compile(r"[,;،؛+&]|\b(?:only|but|instead|with|must|then|including|prefer|required|"
                           r"withstand|فقط|لكن|مع|يتضمن|يجب)\b")


def ambiguous_exclusion(text, parts):
    """Do not guess the scope when a negative spans several requirements."""
    text = _clean(text)
    if _POST_NEGATION.search(text):
        return True
    for clause in _BRACKET.findall(text):
        if _EXCEPT.search(clause) and _MIXED_CLAUSE.search(clause):
            return True
    remaining = _BRACKET.sub(" ", text)
    if match := _EXCEPT.search(remaining):
        tail = remaining[match.end():]
        if (_SPLIT.search(tail) or _MIXED_CLAUSE.search(tail)
                or not remaining[:match.start()].strip() or not tail.strip()
                or (measures.extract(tail)[1] and re.search(r"[a-zء-ي]\s+\d",tail))):
            return True
    for part in parts:
        positive = set(part.tokens) | {v.split(":")[-1] for _, v in part.sizes}
        if any(k.startswith("exclude:") and k[8:] in positive for k in part.tokens):
            return True
        if not part.head and any(k.startswith("exclude:") for k in part.tokens):
            return True
    return False


def _forbidden(clause):
    residual, sizes = measures.extract(clause)
    return ({"exclude:" + _word(w) for w in _TOKENS.findall(residual)
             if _word(w) not in _STOP and w not in {"and", "nor", "or", "و", "او"}}
            | {"exclude:" + value for _, value in sizes})


def _negative_clause(text):
    return _EXCEPT.match(text.strip()) is not None
_ANCILLARY = re.compile(r"\s+(?:for use (?:on|in|with)|used (?:on|in|for)|designed for|suitable for|for)\s+")
_SERVICE = re.compile(r"\b(?:repair|maintenance|servicing|service|services|making|inspection|rental|installation|"
                      r"خدمة|خدمات|صيانة|اصلاح|فحص|تركيب)\b")


def _analyse(raw: str) -> Part:
    folded = _clean(raw)
    remove = []
    def bracket(m):
        clause = m[1].strip()
        if _negative_clause(clause):
            remove.append(_EXCEPT.sub(" ", clause))
            return " "
        return m[0]
    def material(m):
        remove.append(m[1])
        return " "
    cleaned = _NEGATED_MATERIAL.sub(material, _BRACKET.sub(bracket, folded))
    if remove:
        main = _analyse(cleaned.strip())
        forbidden = set().union(*(_forbidden(s) for s in remove))
        return Part(raw, main.tokens | forbidden, main.head, main.sizes, main.included, main.shared)
    # Material-free and ingredient-free describe absences. Do not treat
    # the prohibited item as the component being sold or requested.
    free = re.compile(r"\b(" + _PROPERTY + r")(?:\s*-\s*|\s+)free\b")
    if free.search(folded):
        negatives = set().union(*(_forbidden(m[1]) for m in free.finditer(folded)))
        main = _analyse(free.sub(" ", folded).strip())
        return Part(raw, main.tokens | negatives, main.head, main.sizes, main.included, main.shared)
    # Positive items, prohibited materials, optional accessories and the
    # application of a component play distinct roles in evidence matching.
    pieces = _EXCEPT.split(folded)
    if len(pieces) > 1:
        main = _analyse(pieces[0])
        forbidden = set().union(*(_forbidden(piece) for piece in pieces[1:]))
        return Part(raw, main.tokens | forbidden, main.head, main.sizes, main.included, main.shared)
    usage = _ANCILLARY.split(folded, maxsplit=1)
    if len(usage) > 1 and usage[0]:
        main = _analyse(usage[0])
        if main.head:
            application = {"use:" + _word(x) for x in _TOKENS.findall(usage[1]) if _word(x) not in _STOP}
            _, dependent_sizes = measures.extract(usage[1])
            application.update("use:" + value for _, value in dependent_sizes)
            return Part(raw, main.tokens | application, main.head, main.sizes, main.included, main.shared)
    # A bottle with a pump is described as a bottle. Keep the accessory
    # in that statement without transferring its resin or dimensions.
    segments = re.split(r"\s+(?:with|supplied with|complete with|including|containing|مع)\s+", raw, flags=re.I)
    if len(segments) > 1:
        main = _analyse(segments[0])
        if main.head and main.head in _GROUPS:
            tokens = set(main.tokens)
            sizes = list(main.sizes)
            included = []
            for extra in (x for clause in segments[1:] for x in _SPLIT.split(clause) if x.strip()):
                addon = _analyse(extra)
                if addon.head in _GROUPS:
                    if addon.head == main.head:
                        tokens.add("additional:" + addon.head)
                    tokens.add(addon.head)
                    if re.search(r"(?i)\b(?:optional|option|available separately)\b", extra):
                        tokens.add("optional:" + addon.head)
                    elif addon.head != main.head:
                        included.append(addon)
                    tokens.update(addon.head + "-" + a for a in addon.tokens if a != addon.head)
                else:
                    sizes.extend(addon.sizes)
                    tokens.update(addon.tokens)
                    tokens.update(v for _, v in addon.sizes)
            return Part(raw, frozenset(tokens), main.head, tuple(sizes), tuple(included))
    text, sizes = measures.extract(folded)
    # "Water bottle making machine" is machinery, not bottle supply.
    machine = bool(re.search(r"\b(?:machines?|machinery|equipment|machines?\s+for|ماكينة|معدات)\b", text))
    words = [_word(w) for w in _TOKENS.findall(text)]
    words = [w for w in words if w not in _STOP and (len(w) > 1 or w.isdigit())]
    if "glove" in words:
        group = re.search(r"\b(?:size\s*|مقاس\s*)?(xxs|xs|s|m|l|xl|xxl|xxxl)\b", text)
        if group:
            sizes = (*sizes, ("size", "size:" + group[1]))
            words = [w for w in words if w != group[1]]
    if "finish" in words and any(k in {"thread", "finish", "neck"} for k, _ in sizes):
        words.remove("finish")
    if {"cup", "board"} <= set(words):
        words = ["board" if x == "cup" else x for x in words]
    if "milk" in words and "powdered" in words:
        words = ["powder" if w == "powdered" else w for w in words]
    if "milk" in words and "alternative" in words:
        words.append("alternative_milk")
    if "raw" in words and "sugar" in words and "unrefined" in words:
        words.remove("unrefined")
    if "threaded" in words and "closure" in words:
        words[words.index("threaded")] = "screwtop"
    if not words or not any(not w.isdigit() for w in words):
        return Part(raw, frozenset(), "", tuple(sizes))
    if {"woven", "nonwoven", "polypropylene", "hdpe", "ldpe"}.intersection(words) and ("اكياس" in folded or "كيس" in folded):
        words = ["bag" if k == "pouch" else k for k in words]
    family = [k for k in words if k in _GROUPS]
    specific = [k for k in words if k not in _GENERIC and not k.isdecimal()]
    arabic = re.search(r"[\u0600-\u06ff]", raw) is not None
    head = ""
    if _SERVICE.search(text):
        head = "service"
        words.append(head)
    elif machine and any(x in family for x in ("machine", "equipment")):
        head = "machine" if "machine" in family else "equipment"
    elif family:
        head = family[0 if arabic else -1]
        # Shape and process terms describe these parts, not a second product.
        if any(x in family for x in ("valve", "body", "flange", "gear")) and head == "casting":
            head = next(k for k in family if k != "casting")
        if "cable" in family and "tray" in family and head == "cable":
            head = "tray"
        if "milk" in family and "powder" in family and head in {"milk", "powder"}:
            head = "milk"
        if "alternative_milk" in family:
            head = "alternative_milk"
        if "glazing" in family and "glass" in words:
            head = "glass"
        if "profile" in family and "aluminium" in words and head == "sheet":
            head = "sheet"
        if "oil" in family and "fragrance" in family:
            head = "oil"
    elif specific:
        head = specific[0 if arabic else -1]
    elif len(words) == 1 or any(k in _PLASTIC | _MATERIALS[1] | {"paper", "cardboard", "cotton"} for k in words):
        head = next((k for k in words if k in _PLASTIC | _MATERIALS[1] | {"paper", "cardboard", "cotton"}), words[0])
    if any(k in words for k in ("nand", "dram", "sram", "sdram", "ddr4", "ddr5", "cmos")):
        if not family or head == "semiconductor":
            head = "semiconductor"
            words.append("semiconductor")
    if head == "chip" and set(words) & {"soc", "electronic", "memory", "semiconductor", "mcp"}:
        words.append("semiconductor")
        head = "semiconductor"
    if head in {"casting", "valve"} and "valve" in family:
        if "body" in words:
            head = "valve_body"
        elif "casting" in words:
            head = "valve_casting"
    if "glazing" in words:
        words.append("glass")
        head = "glass" if head == "glazing" else head
    if head in {"closure", "stopper"} and not any(u == "neck" for u, v in sizes) and len(
            [u for u, _ in sizes if u == "mm"]) == 1:
        sizes = tuple(("neck", "neck:" + n) if unit == "mm" else (unit, n) for unit, n in sizes)
    if head == "preform" and (set(words) & {"pushon", "snapon"} or (
            any(u == "length" for u, _ in sizes) and any(u == "mm" for u, _ in sizes))):
        sizes = tuple(("neck", "neck:" + n) if unit == "mm" else (unit, n) for unit, n in sizes)
    if "premachined" in words:
        words.append("machined")
    if "stainless" in words:
        words.append("steel")
    if "epdm" in words or "nbr" in words:
        words.append("rubber")
    if "upvc" in words or "cpvc" in words:
        words.append("pvc")
    if "hdpe" in words or "ldpe" in words:
        words.append("polyethylene")
    if set(words) & _PLASTIC:
        words.append("plastic")
    if set(words) & {"steel", "iron", "aluminium", "zinc", "brass", "copper", "bronze"}:
        words.append("metal")
    return Part(raw, frozenset(words + [n for _, n in sizes]), head, tuple(sizes))


def split_parts(description: str) -> tuple[Part, ...]:
    # Keep the original part text for the exporter. An attached Arabic
    # conjunction is a separator only when followed by a known item noun.
    def separate(m):
        word = normalize(m[1])
        if (word.removeprefix("ال") in _WORDS and word.removeprefix("ال") not in _STOP
                and normalize(m[0]) not in _WORDS):
            return "و " + m[1]
        return m[0]

    description = re.sub(r"(?<=\d)\s*\+\s*/-\s*(?=\d)", "±", description)
    raw = re.sub(r"(?<=\s)و([ء-ي]{3,})\b", separate, description)
    # A single assembly with multiple accessories must remain one item,
    # even when the accessories are separated by "and".
    main = re.split(r"\s+(?:with|including|containing|مع)\s+", raw, flags=re.I)
    if len(main) > 1 and not _SPLIT.search(main[0]):
        whole = _analyse(raw)
        if whole.included:
            return (whole,)
    def protect(match):
        # Do not turn "(no pump and cap)" into a positive cap request.
        return _SPLIT.sub(" ", match[0]) if _negative_clause(_clean(match[1])) else match[0]
    fragments = [v.strip(" -\t\r") for v in _SPLIT.split(_BRACKET.sub(protect, raw)) if v.strip(" -\t\r")]
    combined = []
    prefix = ""
    for frag in fragments:
        part = _analyse(frag)
        if not part.head or (part.head in _GENERIC and not part.primary) or (
                combined and not part.primary and part.head not in {"valve_body", "valve_casting"} and
                re.search(r"[,،]\s*" + re.escape(frag), raw)):
            if combined:
                combined[-1] += ", " + frag
            else:
                prefix += frag + " "
        else:
            combined.append(prefix + frag)
            prefix = ""
    if prefix.strip():
        combined.append(prefix.strip())
    parts = tuple(_analyse(x) for x in combined)
    return _pair_threads(parts)


def request_context(text, line):
    """Separate purchasing context from technical evidence. Keep the
    original description in the request for the exporter's own reference.
    """
    context = {}
    if line:
        # Parenthetical incumbent role in an existing bill is not a location
        # instruction. Never infer that the selected product is locally made.
        label = re.search(r"\s*\((?:local distributor|local reseller|موز[ّ]?ع محلي)\)\s*$", text, re.I)
        if label:
            text = text[:label.start()].strip()
            context["incumbent_local"] = True
    else:
        value = normalize(text)
        count = re.fullmatch(r"([1-9]\d{0,8})\s+(?:units?(?: of)?|pieces of|pcs(?: of)?|وحدة|قطعة)\s+(.+)", value)
        if count:
            text, context["units"] = count[2], int(count[1])
        else:
            # A bare number next to a size may be a quantity, article code
            # or grade. Do not include it in the enquiry or assume capacity.
            possible = re.fullmatch(r"([1-9]\d{3,8})\s+(\d+(?:\.\d+)?\s*(?:ml|mm|مل|مم)\b.+)", value)
            if possible and _analyse(possible[2]).head in {"closure", "bottle", "preform", "sprayer", "pump"}:
                text, context["number_to_confirm"] = possible[2], int(possible[1])
    return text, context


def request_parts(description):
    """A shared material is a question for a connected assembly only.

    Never propagate this from one catalogue product to another. Do not
    apply a grade, DN, rating or dimension to an unspecified part.
    """
    parts = split_parts(description)
    if len(parts) < 2 or not any(p.tokens & {"assembly", "subassembly"} for p in parts):
        return parts
    metalwork = {"manifold", "flange", "fitting", "pipe", "valve", "valve_body", "valve_casting"}
    if not all(p.head in metalwork for p in parts):
        return parts
    material = set().union(*(p.tokens & _MATERIALS[1] for p in parts))
    if len(material) != 1 or "stainless" not in parts[0].tokens:
        return parts
    return tuple(Part(p.text, p.tokens | {"stainless", "steel", "metal"}, p.head, p.sizes,
                      p.included, ("stainless",)) if not p.tokens & (
                          _MATERIALS[0] | _MATERIALS[1] | _MATERIALS[2] | {"carbon", "castiron", "ceramic"})
                 else p for p in parts)


def _pair_threads(parts):
    # A shared finish constrains a bottle and its closure. Other measures
    # such as the bottle's capacity do not constrain the pump.
    joint = {"bottle", "preform", "closure", "sprayer", "dropper", "pump", "lid"}
    if sum(p.head in joint for p in parts) < 2:
        return parts
    shared = {(k, token) for p in parts if p.head in joint for k, token in p.sizes if k in {"thread", "finish", "neck"}}
    inherited = tuple(sorted((k, t) for k, t in shared if sum(a == k for a, _ in shared) == 1))
    if not inherited:
        return parts
    updated = []
    for p in parts:
        # A bare millimetre value could be a body dimension or neck. An
        # inherited connection must not silently override an explicit size.
        if p.head not in joint or any(k in {"neck", "mm", "finish", "thread"} for k, _ in p.sizes):
            updated.append(p)
        else:
            updated.append(Part(p.text, p.tokens | {t for _, t in inherited}, p.head,
                                p.sizes + inherited, p.included, p.shared))
    return tuple(updated)


@lru_cache(maxsize=32000)
def products(phrase: str) -> tuple[Part, ...]:
    # Public evidence only. Never retain private component descriptions here.
    # An included closure or ingredient is not on sale separately.
    # Head terms in "coffee and coconut scrub" describe a finished cosmetic.
    terms = _analyse(phrase)
    if (terms.head in {"date", "spread", "scrub", "shampoo", "soap", "balm", "moisturizer", "serum", "melon", "beer",
                       "biscuit", "cake", "beverage", "juice", "sauce", "candy"}
            and terms.tokens & {"coffee", "cocoa", "honey", "chocolate", "milk", "sugar", "salt"}):
        return (terms,)
    if re.search(r"\b(?:no longer (?:suppl\w*|manufactur\w*|sell\w*|available)|discontinued|"
                 r"not (?:for sale|available|supplied|sold)|we (?:need|buy|seek)|wanted|buyer of|"
                 r"طلب شراء|نشتري|غير متوفر|توقف الانتاج)\b", normalize(phrase)):
        return ()
    if re.search(r"\b(?:preforms?|blanks?)\s+for\b", normalize(phrase)):
        return (_analyse(re.split(r"\s+for\s+", phrase, flags=re.I)[0]),)
    primary = phrase
    # Products used as inputs for a service, equipment or a different
    # finished good do not establish that the input can be supplied.
    if re.search(r"\b(?:milling|fishing|packaging|processing|servi[cs]es?|machining|probing|bumping|"
                 r"backgrinding|fabrication|recycling|testing|repairs?|maintenance|printing|rental)\b"
                 r"(?:\s*\([^)]*\))?$", normalize(primary)) and terms.head not in {"container", "box"}:
        return ()
    if re.search(r"\b(?:servi[cs]es?|processing)\s+(?:of|for|on)\b", normalize(primary)):
        return ()
    if re.search(r"\b(?:coated|sweets?|enrobed|dipped)\s+(?:in|with)\s+\w+", normalize(phrase)):
        return ()
    return tuple(p for p in split_parts(primary) if p.head)


def conflicts(want: Part, offered: Part) -> tuple[str, ...]:
    differences = set()
    for group in _MATERIALS:
        a, b = want.tokens & group, offered.tokens & group
        if a and b and a.isdisjoint(b):
            differences.update(b)
    if want.tokens & _MATERIALS[0] and len(offered.tokens & _MATERIALS[0] - {"pvc"}) > 1:
        differences.add("ambiguous_material")
    differences.update(measures.discrepancies(want.sizes, offered.sizes))
    if want.head in {"manifold", "flange"}:
        coupling = ({"direct", "remote"},) if want.head == "manifold" else (
            {"weld", "slipon", "threaded", "blind"}, {"raised", "flat"})
        for styles in coupling:
            a, b = want.tokens & styles, offered.tokens & styles
            if a and b and a.isdisjoint(b):
                differences.update(b)
    offered_values = set(offered.tokens) | {value.split(":")[-1] for _, value in offered.sizes}
    for term in want.tokens:
        if term.startswith("exclude:") and term[8:] in offered_values:
            differences.add(term[8:])
        if "exclude:" + term in offered.tokens:
            differences.add("exclude:" + term)
    if want.tokens & {"upvc", "cpvc"} and offered.tokens & {"upvc", "cpvc"} and (
            (want.tokens & {"upvc", "cpvc"}).isdisjoint(offered.tokens)):
        differences.update(offered.tokens & {"upvc", "cpvc"})
    if "polyethylene" in want.tokens and offered.tokens & (_MATERIALS[0] - {"hdpe", "ldpe"}):
        differences.update(offered.tokens & (_MATERIALS[0] - {"hdpe", "ldpe"}))
    if want.head in {"meat", "poultry", "beef", "chicken", "fish", "cheese", "milk", "egg"}:
        if offered.tokens & {"plantbased", "vegan"} and not want.tokens & {"vegan", "plantbased"}:
            differences.add("plantbased")
        if want.tokens & {"plantbased", "vegan"} and not offered.tokens & {"vegan", "plantbased"}:
            differences.add("animal")
    if want.head == "milk":
        plant = {"almond", "coconut", "soy", "soya", "oat", "pea", "rice", "hemp", "hazelnut", "cashew", "nondairy", "plant"}
        animal = {"goat", "cow", "buffalo", "animal", "camel", "sheep", "dairy", "bovine"}
        if want.tokens & plant and (offered.tokens & animal or not offered.tokens & plant):
            differences.update(offered.tokens & animal or {"dairy"})
        if not want.tokens & plant and offered.tokens & plant:
            differences.update(offered.tokens & plant)
        if "raw" in want.tokens:
            differences.update(offered.tokens & {"uht", "pasteurized", "pasteurised", "sterilized"})
    if want.head in {"coffee", "bean"}:
        if "roasted" in want.tokens:
            differences.update(offered.tokens & {"green", "raw", "unroasted"})
        if "green" in want.tokens:
            differences.update(offered.tokens & {"roasted"})
    if want.head == "soap":
        if "liquid" in want.tokens:
            differences.update(offered.tokens & {"bar", "bars", "powder", "powdered", "solid"})
        if want.tokens & {"bar", "bars", "powder", "powdered", "solid"}:
            differences.update(offered.tokens & {"liquid"})
    if want.head == "sugar" and "raw" in want.tokens:
        differences.update(offered.tokens & {"refined", "white"})
    if want.head in {"preform", "closure", "bottle", "stopper"}:
        if any(u == "neck" for u, _ in want.sizes):
            requested = {t.split(":")[-1] for u, t in want.sizes if u == "neck"}
            differences.update(t for u, t in offered.sizes if u == "mm" and t not in requested)
        if any(unit in {"finish", "thread"} for unit, _ in want.sizes):
            differences.update(offered.tokens & {"pushon", "snapon", "cork"})
    if want.head == "butter":
        plant = {"cocoa", "almond", "coconut", "peanut", "shea", "cashew", "pistachio", "vegan", "nondairy", "plantbased", "sunflower"}
        if want.tokens & plant and not want.tokens & offered.tokens & plant:
            differences.add("butter_type")
        if not want.tokens & plant:
            differences.update(offered.tokens & plant)
    for required in want.included:
        options = [p for p in offered.included if p.head == required.head]
        if options and all(conflicts(required, p) for p in options):
            differences.add("incompatible_accessory")
    if want.head == "flour" and "bone" in offered.tokens and "bone" not in want.tokens:
        differences.add("bone")
    if want.head == "milk" and not want.tokens & {"powder", "powdered", "dried"}:
        differences.update(offered.tokens & {"powder", "powdered", "dried"})
    if want.head == "pump":
        industrial = {"fire", "water", "hydrant", "hvac", "fuel", "motor", "vacuum", "piston",
                      "hydraulic", "fluid", "heat", "concrete", "oil", "centrifugal", "sewage", "slurry"}
        cosmetic = {"lotion", "cosmetic", "airless", "cream", "perfume", "fragrance", "bottle", "soap"}
        if "dispenser" in want.tokens and "dispenser" not in offered.tokens and offered.tokens & industrial:
            differences.update(offered.tokens & industrial)
        if want.tokens & cosmetic and offered.tokens & industrial and not offered.tokens & cosmetic:
            differences.update(offered.tokens & industrial)
        if want.tokens & industrial and offered.tokens & cosmetic and not offered.tokens & industrial:
            differences.update(offered.tokens & cosmetic)
    if want.head == "bottle" and (want.tokens & {"cosmetic", "airless", "lotion", "cream", "fragrance"}):
        differences.update(offered.tokens & {"beverage", "wine", "juice", "water", "beer", "milk", "soda", "beer"})
    if want.head == "closure" and "outer" in want.tokens:
        differences.update(offered.tokens & {"cup", "foodservice", "can", "peel"})
    if ("stainless" in want.tokens and "carbon" in offered.tokens and "stainless" not in offered.tokens
            and "steel" in offered.tokens):
        differences.add("carbon")
    return tuple(sorted(differences))


def compatible(want: Part, offered: Part) -> bool:
    # Do not use product names embedded in different components (e.g. a
    # bottle cap is a closure), in company names, in a HS family or sector.
    if "separate" in want.tokens and offered.included:
        return False
    if want.head in {"service", "accessory"} or "origin" in want.tokens:
        return False
    if want.head == "valve_casting" and offered.head == "valve_body" and "casting" in offered.tokens:
        return True
    if not want.head or want.head != offered.head:
        return False
    if want.head in _GENERIC and not want.primary:
        return want.tokens.issubset(offered.tokens) and bool(want.tokens - {"product", "material"})
    return True


def _specific(tokens):
    # Keep the hierarchy for recall and conflicts but do not count PET as
    # both PET and plastic, or stainless as three different requirements.
    result = set(tokens)
    for specific, general in (
        ({"stainless"}, {"steel", "metal"}), ({"steel", "iron", "aluminium", "zinc", "brass", "copper", "bronze"}, {"metal"}),
        ({"hdpe", "ldpe"}, {"polyethylene", "plastic"}), ({"cpvc", "upvc"}, {"pvc", "plastic"}),
        (_PLASTIC - {"plastic"}, {"plastic"}), ({"epdm", "nbr"}, {"rubber"}),
        ({"premachined"}, {"machined"}),
    ):
        if specific & result:
            result.difference_update(general)
    return result


def qualities(want: Part, offered: Part):
    matched = sorted(_specific(want.tokens & offered.tokens))
    unknown = sorted(_specific((want.tokens - offered.tokens) |
                               {t for t in want.tokens if "optional:" + t in offered.tokens}))
    matched = [w for w in matched if w not in unknown]
    return {"matched": matched, "unconfirmed": unknown, "conflicts": list(conflicts(want, offered))}


def ambiguities(parts):
    """Stop where a notation could require buying incompatible goods."""
    tokens = set().union(*(p.tokens for p in parts))
    flags = []
    if any(re.match(r"^(?:range|ambiguous|tolerance)[0-9]", token) for token in tokens):
        flags.append("clarify_measurement")
    for part in parts:
        if part.head in {"closure", "pump", "dropper", "sprayer", "lid"} and part.tokens & {"use:bottle", "use:preform"}:
            target_sizes = {x[4:] for x in part.tokens if x.startswith("use:") and x.endswith("mm")}
            neck = {v.removeprefix("neck:") for k, v in part.sizes if k in {"neck", "mm"}}
            if neck and target_sizes and not neck.intersection(target_sizes):
                flags.append("incompatible_assembly")
                break
    if tokens.intersection({"matching", "compatible", "تناسب", "متوافق", "متطابق", "متطابقة"}):
        connections = {"bottle", "preform", "closure", "sprayer", "dropper", "pump", "lid"}
        diameters = {v.split(":")[-1] for p in parts if p.head in connections
                     for k, v in p.sizes if k in {"mm", "neck"}}
        if len(diameters) > 1 and "incompatible_assembly" not in flags and any(k == "neck" for p in parts for k, _ in p.sizes):
            flags.append("incompatible_assembly")
        for tag in ("thread", "neck", "finish"):
            values = {v for p in parts for k, v in p.sizes if k == tag}
            if len(values) > 1 and "incompatible_assembly" not in flags:
                flags.append("incompatible_assembly")
                break
    if any("origin" in p.tokens or requires_origin(p.text) for p in parts):
        flags.append("origin_required")
    return flags
