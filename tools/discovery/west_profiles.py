"""Public product claims tied to the exact issuer, country and positive page evidence.

Refreshing must still find every marker. A changed page fails closed until reviewed.
"""

# Entry fields: market, publisher, source kind, URL, original date, company claims.
# Each claim: company name, role, location anchor, supporting text anchors, products.
PROFILES = {
    "west:site-am-al": (
        "AM", "CONSTAL", "company",
        "https://constal.am/en_us",
        None, (
            ("CONSTAL", "manufacturer", "Armenia",
             ["Aluminum Profiles Manufacturing", "Aluminum extrusion"],
             ["Extruded aluminium profiles"]),
        ),
    ),
    "west:site-am-cp": (
        "AM", "Amper", "company",
        "https://amper.am/en/home/",
        None, (
            ("Amper", "manufacturer", "Republic of Armenia",
             ["electric conductors made of copper", "aluminum", "insulated wires"],
             ["Copper conductors", "Aluminium conductors", "PVC-insulated wires"]),
        ),
    ),
    "west:site-am-gm": (
        "AM", "Grand Master", "company",
        "https://www.grandmaster.am/en/corrugated-cardboard/",
        None, (
            ("Grand Master", "manufacturer", "Armenia",
             ["Corrugated packaging production", "shipping boxes", "paper bags", "Corrugated cardboard"],
             ["Corrugated cardboard", "Shipping boxes", "Paper bags"]),
        ),
    ),
    "west:site-am-h": (
        "AM", "Hytex Plastic CJSC", "company",
        "https://www.hytex.am/en/about",
        None, (
            ("Hytex Plastic CJSC", "manufacturer", "Yerevan",
             ["producing bottle preforms", "PET preforms"],
             ["PET bottle preforms"]),
        ),
    ),
    "west:site-am-kr": (
        "AM", "KraDan LLC", "company",
        "https://kradanllc.am/en/about-us/",
        None, (
            ("KraDan LLC", "manufacturer", "Armenian manufacturing",
             ["production", "corrugated cardboard and boxes"],
             ["Corrugated cardboard", "Corrugated boxes"]),
        ),
    ),
    "west:site-az-a": (
        "AZ", "AHEC LLC", "company",
        "https://ahec.az/",
        None, (
            ("AHEC LLC", "manufacturer", "Azerbaijan",
             ["hazelnut manufacturing and export", "Hazelnut Meal", "Chopped hazelnuts"],
             ["Chopped hazelnuts", "Hazelnut meal"]),
        ),
    ),
    "west:site-az-al": (
        "AZ", "Altis", "company",
        "https://altis.az/en/altec.html",
        None, (
            ("Altec", "manufacturer", "Azerbaijan",
             ["Aluminium Profile Plant", "extrusion press lines", "6063"],
             ["Extruded aluminium profiles", "6063 aluminium profiles"]),
        ),
    ),
    "west:site-az-ax": (
        "AZ", "Alumex LLC", "company",
        "https://alumex.az/eng",
        None, (
            ("Alumex LLC", "manufacturer", "Azerbaijan",
             ["production of aluminum profiles by extrusion"],
             ["Extruded aluminium profiles"]),
        ),
    ),
    "west:site-az-cs": (
        "AZ", "Caspack", "company",
        "https://caspack.az/en/",
        None, (
            ("Caspack", "unknown", "Baku",
             ["PET cans", "lids", "sealing machines"],
             ["PET cans", "Can lids", "Can sealing machines"]),
        ),
    ),
    "west:site-az-cw": (
        "AZ", "ATEF Group of Companies", "company",
        "https://www.atef.az/cable-manufacturing-plant",
        None, (
            ("ATEF Group of Companies", "manufacturer", "Baku",
             ["cable manufacturing plant", "aluminum and copper winding wires"],
             ["Copper winding wire", "Aluminium winding wire"]),
        ),
    ),
    "west:site-az-gk": (
        "AZ", "Goksan Kablo", "company",
        "https://goksankablo.az/en/haqqimizda",
        None, (
            ("Goksan Kablo", "manufacturer", "Azerbaijan",
             ["cable and wire manufacturer"],
             ["Cables", "Wire"]),
        ),
    ),
    "west:site-az-st": (
        "AZ", "STP Aluminium", "company",
        "https://www.stp.az/en/companies/5",
        None, (
            ("STP Aluminium", "manufacturer", "Made in Azerbaijan",
             ["production of a wide range of aluminum profiles"],
             ["Aluminium profiles"]),
        ),
    ),
    "west:site-az-va": (
        "AZ", "ATEF Group of Companies", "company",
        "https://www.atef.az/metal-casting-factory",
        None, (
            ("ATEF Group of Companies", "manufacturer", "Baku",
             ["Casting Products Plant", "Aluminium, copper and steel castings"],
             ["Aluminium castings", "Copper castings", "Steel castings"]),
        ),
    ),
    "west:site-az-z": (
        "AZ", "Azpack", "company",
        "https://www.azpack.az/en/home/",
        None, (
            ("Azpack", "manufacturer", "Baku, Azerbaijan",
             ["manufacturing PET preforms", "HDPE caps", "IML containers"],
             ["PET preforms", "HDPE caps", "IML containers"]),
        ),
    ),
    "west:site-by-fp": (
        "BY", "ForPET", "company",
        "https://forpet.by/preforms.html",
        None, (
            ("ForPET", "unknown", "Беларуси",
             ["ПЭТ-преформы", "ПЭТ-флаконы", "Крышки и колпачки"],
             ["PET preforms", "PET bottles", "Caps"]),
        ),
    ),
    "west:site-by-m": (
        "BY", "Morozproduct", "company",
        "https://moroz.by/en/",
        None, (
            ("Morozproduct", "unknown", "Belarus",
             ["ice cream", "puff pastry", "frozen food"],
             ["Ice cream", "Puff pastry", "Frozen food"]),
        ),
    ),
    "west:site-cd-bs": (
        "CD", "Bags & Sacks", "company",
        "https://bagsandsacks.net/",
        None, (
            ("Bags & Sacks", "manufacturer", "DRC",
             ["woven polypropylene bags", "Flexible Intermediate Bulk Container", "Agricultural sacks", "Block-bottom sacks"],
             ["Woven polypropylene bags", "Flexible intermediate bulk containers (FIBC)", "Agricultural sacks", "Block-bottom cement sacks"]),
        ),
    ),
    "west:site-cd-c": (
        "CD", "KACCO", "company",
        "https://kacco-rdc.com/en/cooperative",
        None, (
            ("KACCO", "unknown", "Democratic Republic of Congo",
             ["producing quality Arabica", "coffee"],
             ["Arabica coffee"]),
        ),
    ),
    "west:site-cd-cw": (
        "CD", "Agence Congolaise de Presse", "directory",
        "https://acp.cd/economie/industrie-les-entreprises-invitees-a-sapprovisionner-en-cables-electriques-en-rdc/",
        "2024-03-28", (
            ("PROTON/CABELEC", "manufacturer", "RDC",
             ["produit plus de 200 types de câbles", "câbles électriques"],
             ["Electrical cables"]),
        ),
    ),
    "west:site-cd-gp": (
        "CD", "Groupe Rawji", "company",
        "https://www.grouperawji.com/copy-of-financial-services",
        None, (
            ("Marsavco", "manufacturer", "Kinshasa",
             ["food oil refinery", "cooking oil", "soap", "margarine", "detergent", "washing powder"],
             ["Cooking oil", "Soap", "Margarine", "Detergent", "Washing powder"]),
            ("Nyumba", "manufacturer", "DRC",
             ["cement manufacturing company"],
             ["Cement"]),
        ),
    ),
    "west:site-cd-ma": (
        "CD", "Alu Market RDC", "company",
        "https://www.alumarketrdc.com/",
        None, (
            ("Alu Market RDC", "unknown", "Democratic Republic of Congo",
             ["aluminum profiles", "glass sheets"],
             ["Aluminium profiles", "Glass sheets"]),
        ),
    ),
    "west:site-cd-mc": (
        "CD", "Coopérative Agricole Majirane", "company",
        "https://majiranecoffee.org/certifications/?lang=en",
        None, (
            ("Coopérative Agricole Majirane", "unknown", "Lake Kivu, DRC",
             ["washed arabica", "coffee"],
             ["Washed Arabica coffee"]),
        ),
    ),
    "west:site-cd-s": (
        "CD", "Envirium", "company",
        "https://www.envirium.be/subsidiaries/",
        None, (
            ("COPAK", "exporter", "Democratic Republic of Congo",
             ["fermented cocoa beans", "processing and exporting"],
             ["Fermented cocoa beans"]),
        ),
    ),
    "west:site-cdp": (
        "CD", "cPack", "company",
        "https://cpackrdc.com/en",
        None, (
            ("cPack", "manufacturer", "Kinshasa, DR Congo",
             ["manufacturing", "corrugated cartons"],
             ["Corrugated cartons"]),
        ),
    ),
    "west:site-cl-al1": (
        "CL", "Sodal", "company",
        "https://sodal.cl/",
        None, (
            ("Sodal", "distributor", "Chile",
             ["Distribuidor de aluminio", "Perfiles de aluminio", "Perfiles tubulares"],
             ["Aluminium profiles", "Tubular aluminium profiles"]),
        ),
    ),
    "west:site-cl-b": (
        "CL", "Fábrica de Plásticos Beluxa", "company",
        "https://beluxa.cl/",
        None, (
            ("Fábrica de Plásticos Beluxa", "manufacturer", "Chile",
             ["envases plásticos y tapas fabricados"],
             ["Plastic containers", "Plastic caps"]),
        ),
    ),
    "west:site-cl-bi": (
        "CL", "Biopet", "company",
        "https://www.biopet.cl/",
        None, (
            ("Biopet", "manufacturer", "Chile",
             ["producción de envases plásticos"],
             ["Plastic containers"]),
        ),
    ),
    "west:site-cl-tc": (
        "CL", "Total Cables SPA", "company",
        "https://totalcables.cl/",
        None, (
            ("Total Cables SPA", "manufacturer", "Chile",
             ["Cables de Cobre Desnudos", "Fabricamos y distribuimos"],
             ["Bare copper cables"]),
        ),
    ),
    "west:site-cl-v2": (
        "CL", "Fundición Reveco", "company",
        "https://www.fundicionrevecco.cl/fundicion/",
        None, (
            ("Fundición Reveco", "manufacturer", "Chile",
             ["Fundición", "Cuerpos de válvula", "Válvulas especiales"],
             ["Valve body castings", "Special valves"]),
        ),
    ),
    "west:site-cl-vf": (
        "CL", "FUNDICIÓN SFC", "company",
        "https://fundicionsfc.cl/",
        None, (
            ("FUNDICIÓN SFC", "manufacturer", "Chimbarongo",
             ["bronces y aluminio", "Fundición ferrosa", "aceros"],
             ["Bronze castings", "Aluminium castings", "Steel castings"]),
        ),
    ),
    "west:site-cr-al": (
        "CR", "Extralum", "company",
        "https://www.extralum.com/en/aluminum/",
        None, (
            ("Extralum", "manufacturer", "Costa Rica",
             ["Aluminum Profiles", "aluminum extrusion plant"],
             ["Extruded aluminium profiles"]),
        ),
    ),
    "west:site-cr-cw": (
        "CR", "Electroconductores", "company",
        "https://electroconductores.cr/",
        None, (
            ("Electroconductores", "unknown", "Costa Rica",
             ["Cobre Desnudo", "Cables"],
             ["Bare copper conductors"]),
        ),
    ),
    "west:site-ge-el": (
        "GE", "ICCA Georgia", "trade_body",
        "https://icca.ge/en/all-members/elvare/",
        None, (
            ("Elvare", "manufacturer", "Georgia",
             ["producing European-quality copper and aluminum cables"],
             ["Copper cables", "Aluminium cables"]),
        ),
    ),
    "west:site-ge-ni": (
        "GE", "Nika Ltd.", "company",
        "https://nika.ge/en/our-products/polyester-pet",
        None, (
            ("Nika Ltd.", "unknown", "Tbilisi",
             ["Polyethylene terephthalate", "WK801", "JADE CZ-302", "YS-W01"],
             ["Polyethylene terephthalate (PET) resin WK801", "PET resin JADE CZ-302", "PET resin YS-W01"]),
        ),
    ),
    "west:site-jo-b": (
        "JO", "Basics", "company",
        "https://basics.jo/",
        None, (
            ("Basics", "manufacturer", "AMMAN - Jordan",
             ["We Manufacture Preforms", "PET preforms"],
             ["PET preforms"]),
        ),
    ),
    "west:site-jo-cw": (
        "JO", "Cableco", "company",
        "https://cableco.com.jo/about-us/",
        None, (
            ("Cableco", "manufacturer", "manufacturer in Jordan",
             ["Copper Conductor", "Aluminum Conductor", "cables"],
             ["Copper conductors", "Aluminium conductors", "Electric cables"]),
        ),
    ),
    "west:site-jo-g2": (
        "JO", "Tawajod Industrial", "company",
        "https://tawajodindustrial.jo/ptfe-bonded-rubber-gasket/",
        None, (
            ("Tawajod Industrial", "unknown", "AMMAN 11110 JORDAN",
             ["PTFE bonded EPDM rubber gasket"],
             ["PTFE bonded EPDM rubber gaskets"]),
        ),
    ),
    "west:site-jo-gs": (
        "JO", "Tawajod Industrial", "company",
        "https://tawajodindustrial.jo/rubber-gasket/",
        None, (
            ("Tawajod Industrial", "unknown", "AMMAN 11110 JORDAN",
             ["EPDM rubber gasket", "Neoprene rubber gasket", "FKM rubber gasket"],
             ["EPDM rubber gaskets", "Neoprene rubber gaskets", "FKM rubber gaskets"]),
        ),
    ),
    "west:site-jo-p": (
        "JO", "Modern Plastic Industries Co.", "company",
        "https://www.modern-plast.com/",
        None, (
            ("Modern Plastic Industries Co.", "manufacturer", "Amman, Jordan",
             ["manufacturing", "plastic containers and caps"],
             ["Plastic containers", "Plastic caps"]),
        ),
    ),
    "west:site-kg-st": (
        "KG", "National Investment Agency of the Kyrgyz Republic", "government",
        "https://invest.gov.kg/en/news/investicziyalar-boyuncha-uluttuk-agenttiktin-bashchysy-stileks-zhchksynyn-alyuminij-profilderin-chygargan-zavoddun-ishi-menen-taanyshty",
        "2026-03-11", (
            ("'Stilex' LLC", "unknown", "Kyrgyz Republic",
             ["aluminum profiles", "production line"],
             ["Aluminium profiles"]),
        ),
    ),
    "west:site-kz-al": (
        "KZ", "Buy from Kazakhstan", "government",
        "https://export.bgov.kz/exporter/1560/",
        None, (
            ("KAZPROMALUMINUM LLP", "manufacturer", "Kazakhstan",
             ["production of aluminum profiles", "6063", "extrusion press"],
             ["Extruded aluminium profiles", "6063 aluminium profiles"]),
        ),
    ),
    "west:site-kz-ap": (
        "KZ", "Pioneer", "company",
        "https://en.agropioneer.com/about",
        None, (
            ("Pioneer", "manufacturer", "Kazakhstan",
             ["Flour production", "Confectionery production"],
             ["Flour", "Confectionery"]),
        ),
    ),
    "west:site-kz-ek": (
        "KZ", "EK Plast LLP", "company",
        "https://ek-plast.kz/en/",
        None, (
            ("EK Plast LLP", "manufacturer", "Almaty",
             ["PET preforms made in Kazakhstan"],
             ["PET preforms"]),
        ),
    ),
    "west:site-kz-ex": (
        "KZ", "Buy from Kazakhstan", "government",
        "https://export.bgov.kz/exporter/1763/",
        None, (
            ("InterMultiService LLP", "manufacturer", "Almaty",
             ["manufacturer of paper", "paperboard", "corrugated packaging", "corrugated cardboard boxes"],
             ["Paper", "Paperboard", "Corrugated packaging", "Corrugated cardboard boxes"]),
        ),
    ),
    "west:site-kz-ka": (
        "KZ", "Kazakhstan Kagazy Group", "company",
        "https://kazakhstankagazy.com/en/about-us.html",
        None, (
            ("Kazakhstan Kagazy Group", "manufacturer", "Kazakhstan",
             ["producer of paper and corrugated packaging"],
             ["Paper", "Corrugated packaging"]),
        ),
    ),
    "west:site-kz-ke": (
        "KZ", "Buy from Kazakhstan", "government",
        "https://export.bgov.kz/exporter/556/",
        None, (
            ("Kazenergokabel JSC", "manufacturer", "Pavlodar, Kazakhstan",
             ["cable and wire products", "flexible stranded copper wire", "Telephone cables"],
             ["Flexible stranded copper wire", "Telephone cables"]),
        ),
    ),
    "west:site-mu-al": (
        "MU", "Technal Extrusions Ltd", "company",
        "https://technalextrusion.com/",
        None, (
            ("Technal Extrusions Ltd", "manufacturer", "Mauritius",
             ["Aluminium Extrusion", "aluminium profiles"],
             ["Extruded aluminium profiles"]),
        ),
    ),
    "west:site-mu-g": (
        "MU", "Mauritius Ministry of Industry, SME and Cooperatives", "government",
        "https://smesdb.govmu.org/smesdb/index.php/directory-smes_e_direc/listing/junga-ltd/",
        None, (
            ("Junga Ltd", "manufacturer", "Beau Vallon",
             ["manufacture of rubber parts", "bonded seals", "bellows", "sealing membranes"],
             ["Rubber bellows", "Bonded seals", "Sealing membranes"]),
        ),
    ),
    "west:site-mu-i": (
        "MU", "IFFCO", "company",
        "https://iffco.com/brands/iffco-packaging/",
        None, (
            ("EMPAK", "manufacturer", "EMPAK (Mauritius)",
             ["producers of PET preforms and closures"],
             ["PET preforms", "Closures"]),
        ),
    ),
    "west:site-mu-ks": (
        "MU", "Kasa Group", "company",
        "https://www.kasa.mu/en/engineering/",
        None, (
            ("Fotaflex", "manufacturer", "Mauritius",
             ["manufacture and sale", "gaskets", "seals", "flexible couplings"],
             ["Gaskets", "Seals", "Flexible couplings"]),
        ),
    ),
    "west:site-rs-aa": (
        "RS", "MTC NISSAL", "company",
        "https://mtc.co.rs/en/o-nama/",
        None, (
            ("MTC NISSAL", "manufacturer", "Serbia",
             ["Aluminium Extrusion Company", "aluminum profile extrusion"],
             ["Extruded aluminium profiles"]),
        ),
    ),
    "west:site-rs-cw": (
        "RS", "COPTECH doo", "company",
        "https://www.copper.rs/conductors_cables_accessories.html",
        None, (
            ("COPTECH doo", "unknown", "Serbia",
             ["Copper conductors, cables, wire and ropes", "we can supply"],
             ["Copper conductors", "Copper cables", "Copper wire"]),
        ),
    ),
    "west:site-rs-gs": (
        "RS", "PROFIL", "company",
        "https://profilszr.rs/project/rubber-seals-and-gaskets/",
        None, (
            ("PROFIL", "unknown", "Serbia",
             ["Rubber Seals and gaskets"],
             ["Rubber seals", "Rubber gaskets"]),
        ),
    ),
    "west:site-rs-h": (
        "RS", "Jupiter Komerc D.O.O.", "company",
        "https://jupiter-komerc.co.rs/en/",
        None, (
            ("Jupiter Komerc D.O.O.", "manufacturer", "Arilje, West Serbia",
             ["Producing PET preforms", "Plastic caps", "38mm"],
             ["PET preforms", "Plastic caps", "38 mm plastic caps"]),
        ),
    ),
    "west:site-rs-pk": (
        "RS", "Packsol", "company",
        "https://www.packsol.rs/en/o-nama/profil-kompanije/",
        None, (
            ("Packsol", "manufacturer", "Zemun",
             ["manufacturer of plastic packaging", "PET bottles and caps manufacturing", "thermoforming"],
             ["Plastic packaging", "PET bottles", "Plastic caps", "Thermoforming films"]),
        ),
    ),
    "west:site-rs-tv": (
        "RS", "TERMOVENT SC", "company",
        "https://termoventsc.rs/steel-foundry/",
        None, (
            ("TERMOVENT SC", "manufacturer", "Bačka Topola (Serbia)",
             ["Industrial Valves", "All casting product components", "PRODUCTION OF STEEL CASTINGS"],
             ["Industrial valves", "Steel castings", "Steel valve castings"]),
        ),
    ),
    "west:site-rs-v1": (
        "RS", "PAUN PARTS DOO", "company",
        "https://www.paunparts.com/?process=sheet-metal",
        None, (
            ("PAUN PARTS DOO", "unknown", "Serbia",
             ["pump housings", "valve bodies", "Aluminium Extrusion"],
             ["Pump housings", "Valve bodies", "Aluminium extrusion"]),
        ),
    ),
    "west:site-ru-ap": (
        "RU", "AMA-PET", "company",
        "https://ama-pet.ru/about-us/",
        None, (
            ("AMA-PET", "manufacturer", "Краснодар",
             ["Производство ПЭТ-преформ"],
             ["PET preforms"]),
        ),
    ),
    "west:site-ru-g": (
        "RU", "Yug Rusi", "company",
        "https://www.goldenseed.ru/en/about",
        None, (
            ("Yug Rusi", "manufacturer", "Russia",
             ["producer of sunflower oil"],
             ["Sunflower oil"]),
        ),
    ),
    "west:site-ru-ma": (
        "RU", "ООО «Тройка»", "company",
        "https://maslotroyka.ru/maslo-podsolnechnoe/",
        None, (
            ("ООО «Тройка»", "manufacturer", "Россия",
             ["производит масло подсолнечное нерафинированное"],
             ["Unrefined sunflower oil"]),
        ),
    ),
    "west:site-ru-op": (
        "RU", "Оптимум", "company",
        "https://optimumooo.ru/o-kompanii/",
        None, (
            ("Оптимум", "manufacturer", "Москва",
             ["производитель ПЭТ-преформ"],
             ["PET preforms"]),
        ),
    ),
    "west:site-ua-al": (
        "UA", "AL-13", "company",
        "https://al-13.com.ua/fabrication/extrusion",
        None, (
            ("AL-13", "manufacturer", "Україні",
             ["Екструзія алюмінію", "6063", "профілів"],
             ["Extruded aluminium profiles", "6063 aluminium profiles"]),
        ),
    ),
    "west:site-ua-ao": (
        "UA", "Alupol", "company",
        "https://alupol.com.ua/virobnictvo",
        None, (
            ("Alupol", "manufacturer", "Україні",
             ["виробництва алюмінієвого профілю", "6063"],
             ["Aluminium profiles", "6063 aluminium profiles"]),
        ),
    ),
    "west:site-ua-ca": (
        "UA", "Europan", "company",
        "https://europan.ua/en/produkciya/provoda-i-shnury/pv1-pv1ngd/",
        None, (
            ("Europan", "manufacturer", "Kyiv",
             ["Cable Plant Europan", "PV1 copper installation wire"],
             ["PV1 copper installation wire"]),
        ),
    ),
    "west:site-ua-cw": (
        "UA", "Zaporizhzhia Cable Factory", "company",
        "https://ecg.in.ua/",
        None, (
            ("Zaporizhzhia Cable Factory", "manufacturer", "Ukraine",
             ["Cable Producer", "power and telecom cable"],
             ["Power cables", "Telecommunications cables"]),
        ),
    ),
    "west:site-ua-g": (
        "UA", "Kyivguma", "company",
        "https://kyivguma.ua/en/about/",
        None, (
            ("Kyivguma", "manufacturer", "Ukraine",
             ["gaskets", "rubber seals", "rubberized fabric"],
             ["Gaskets", "Rubber seals", "Rubberised fabric"]),
        ),
    ),
    "west:site-ua-p": (
        "UA", "POLY-TRADE", "company",
        "https://poly-trade.com.ua/en/about_us/",
        None, (
            ("POLY-TRADE", "manufacturer", "Ukraine",
             ["PET packaging manufacturer", "PET preform production", "PET bottle"],
             ["PET preforms", "PET bottles"]),
        ),
    ),
    "west:site-ua-v1": (
        "UA", "Promarmatura", "company",
        "https://www.promarmatura.info/en/manufacturing/innovations",
        None, (
            ("Promarmatura", "manufacturer", "Dnepropetrovsk",
             ["manufacture castings for valve bodies"],
             ["Valve body castings"]),
        ),
    ),
    "west:site-ua-v2": (
        "UA", "Western Foundry Group", "company",
        "https://promlit.com.ua/en/home/",
        None, (
            ("Western Foundry Group", "manufacturer", "western Ukraine",
             ["Steel & Iron Casting Manufacturer", "Valve bodies", "gate valves", "flanges"],
             ["Valve body castings", "Gate valves", "Flanges", "Steel castings", "Iron castings"]),
        ),
    ),
}
