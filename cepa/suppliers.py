"""Founder directory and separate, explicitly fictional supplier exercises."""
from __future__ import annotations

from cepa.models import SupplierMatch

# First-party public product descriptions provide leads only. There is no commercial
# relationship, quote, qualification or claim of matching every component in a set.
RESEARCH_LEADS = [
    {"name": "PETCO Gulf", "focus": "PET packaging · Jebel Ali", "url": "https://www.petcogulf.com/about-us/"},
    {"name": "Vista Plastic Industry", "focus": "PET packaging · cosmetics", "url": "https://www.vistaplast.net/"},
    {"name": "Onyx Plastic", "focus": "Cosmetic PET bottles", "url": "https://onyxplastic.com/pet-bottle/"},
]
SUPPLIER_CATALOG: list[SupplierMatch] = [
    # --- UAE RIGID PLASTIC / COSMETIC PACKAGING / CAPS & CLOSURES ---
    SupplierMatch(
        supplier_id="AE-CAPACO-JAFZA",
        name="CAPACO (Caps & Closures Manufacturing)",
        country="AE",
        zone_or_city="JAFZA South, Dubai, UAE",
        make_in_uae=True,
        categories=["cosmetic_packaging", "plastic_caps_closures", "rigid_plastic_bottles"],
        hs_prefixes=["3923"],
        specialties=["Clean-room precision caps & closures", "HEPA-filtered injection molding", "Personal care & food closures"],
        website="https://capaco.ae",
        source_note="Verified JAFZA South manufacturer; indicative cost delta vs East Asia import until RFQ quote.",
        indicative_price_delta_pct=6.0,
        estimated_lead_time_days=14,
        moq_tier="Mid-volume SME (10,000+ units)",
    ),
    SupplierMatch(
        supplier_id="AE-MPI-DIP",
        name="Modern Plastic Industry LLC",
        country="AE",
        zone_or_city="Dubai Investments Park (DIP), Dubai, UAE",
        make_in_uae=True,
        categories=["cosmetic_packaging", "rigid_plastic_bottles", "plastic_caps_closures"],
        hs_prefixes=["3923"],
        specialties=["PET/HDPE cosmetic bottles & jars", "Custom injection-molded caps & closures", "UAE-origin CoO eligible"],
        website="https://www.madeinuae.org",
        source_note="Verified Dubai DIP rigid plastics converter; indicative cost delta until RFQ quote.",
        indicative_price_delta_pct=7.5,
        estimated_lead_time_days=12,
        moq_tier="SME-friendly (5,000+ units)",
    ),
    SupplierMatch(
        supplier_id="AE-BERICAP-JAFZA",
        name="Bericap Middle East FZE",
        country="AE",
        zone_or_city="JAFZA, Dubai, UAE",
        make_in_uae=True,
        categories=["cosmetic_packaging", "plastic_caps_closures", "food_packaging"],
        hs_prefixes=["3923"],
        specialties=["Dispensing closures & flip-top caps", "Tamper-evident beverage & personal care closures"],
        website="https://www.bericap.com",
        source_note="Verified JAFZA closure plant; indicative cost delta until RFQ quote.",
        indicative_price_delta_pct=8.0,
        estimated_lead_time_days=18,
        moq_tier="Commercial / Scale (25,000+ units)",
    ),
    # --- UAE FLEXIBLE / FOOD / CONFECTIONERY PACKAGING ---
    SupplierMatch(
        supplier_id="AE-IPP-NIP",
        name="Integrated Plastics Packaging (Lutfi Group)",
        country="AE",
        zone_or_city="National Industries Park / JAFZA, Dubai, UAE",
        make_in_uae=True,
        categories=["food_packaging", "flexible_barrier_packaging"],
        hs_prefixes=["3920", "3921", "3923", "4819"],
        specialties=["High-barrier flexible laminates & pouches", "Confectionery & food-safe packaging films"],
        website="https://www.ippl.ae",
        source_note="Verified Dubai National Industries Park converter; indicative cost delta until RFQ quote.",
        indicative_price_delta_pct=5.5,
        estimated_lead_time_days=15,
        moq_tier="SME-friendly (5,000+ pouches / rollstock)",
    ),
    SupplierMatch(
        supplier_id="AE-ENPI-DXB",
        name="ENPI Group (Emirates National Plastic Industries)",
        country="AE",
        zone_or_city="Dubai / Sharjah Industrial Corridor, UAE",
        make_in_uae=True,
        categories=["food_packaging", "flexible_barrier_packaging", "rigid_plastic_bottles"],
        hs_prefixes=["3920", "3923"],
        specialties=["PET preforms & thermoformed containers", "Custom printed barrier films & pouches"],
        website="https://enpigroup.com",
        source_note="Verified UAE packaging manufacturer; indicative cost delta until RFQ quote.",
        indicative_price_delta_pct=6.5,
        estimated_lead_time_days=16,
        moq_tier="Mid-volume SME",
    ),
    SupplierMatch(
        supplier_id="AE-NUPLAS-JAFZA",
        name="Nuplas Industries",
        country="AE",
        zone_or_city="JAFZA, Dubai, UAE",
        make_in_uae=True,
        categories=["food_packaging", "flexible_barrier_packaging"],
        hs_prefixes=["3920", "3923", "7607"],
        specialties=["GMP/HACCP certified barrier foils & BOPP films", "Thermoformed food & cosmetic packs"],
        website="https://nuplas-uae.com",
        source_note="Verified JAFZA GMP-certified packaging manufacturer; indicative cost delta until RFQ quote.",
        indicative_price_delta_pct=7.0,
        estimated_lead_time_days=15,
        moq_tier="Mid-volume SME",
    ),
    # --- UAE FRAGRANCE / COSMETIC FORMULATION / GLASS ---
    SupplierMatch(
        supplier_id="AE-STERLING-DIP",
        name="Sterling Perfumes Industries LLC",
        country="AE",
        zone_or_city="Dubai Investments Park 2 (DIP 2), Dubai, UAE",
        make_in_uae=True,
        categories=["fragrance_oils_actives", "cosmetic_formulation"],
        hs_prefixes=["3302", "3303", "3304"],
        specialties=["Fragrance compounding & essential oil blends", "Personal care bulk formulation in UAE"],
        website="https://www.sterlingparfums.com",
        source_note="Verified DIP 2 manufacturer; indicative cost delta until RFQ quote.",
        indicative_price_delta_pct=5.0,
        estimated_lead_time_days=14,
        moq_tier="SME & Mid-market",
    ),
    SupplierMatch(
        supplier_id="AE-RASASI-DIC",
        name="Rasasi Perfumes Manufacturing LLC",
        country="AE",
        zone_or_city="Dubai Industrial City (DIC), Dubai, UAE",
        make_in_uae=True,
        categories=["fragrance_oils_actives", "cosmetic_formulation"],
        hs_prefixes=["3302", "3303"],
        specialties=["Fragrance oil compounding & aromatics", "Dubai Industrial City manufacturing facility"],
        website="https://www.rasasi.com",
        source_note="Verified DIC manufacturer; indicative cost delta until RFQ quote.",
        indicative_price_delta_pct=6.0,
        estimated_lead_time_days=21,
        moq_tier="Commercial",
    ),
    # --- UAE ALUMINIUM / METALS / HVAC / ELECTRICAL ---
    SupplierMatch(
        supplier_id="AE-GULF-EXTRUSIONS",
        name="Gulf Extrusions Co. LLC (Al Ghurair Group)",
        country="AE",
        zone_or_city="Jebel Ali / JAFZA Corridor, Dubai, UAE",
        make_in_uae=True,
        categories=["aluminum_extrusions", "structural_profiles", "metal_enclosures"],
        hs_prefixes=["7604", "7608", "7610"],
        specialties=["Architectural & industrial aluminium profiles", "Anodized & powder-coated extrusions from UAE billet"],
        website="https://www.gulfex.com",
        source_note="Verified Jebel Ali aluminium extruder sourcing UAE primary metal; indicative cost delta until RFQ quote.",
        indicative_price_delta_pct=4.5,
        estimated_lead_time_days=14,
        moq_tier="SME & Industrial (2+ tonnes)",
    ),
    SupplierMatch(
        supplier_id="AE-TALEX-KEZAD",
        name="TALEX (Taweelah Aluminium Extrusion Co.)",
        country="AE",
        zone_or_city="KEZAD (Khalifa Economic Zones Abu Dhabi), UAE",
        make_in_uae=True,
        categories=["aluminum_extrusions", "structural_profiles", "hvac_components"],
        hs_prefixes=["7604", "7608", "7610"],
        specialties=["Precision industrial & automotive extrusions", "Direct EGA UAE hot-metal integration"],
        website="https://www.talex.ae",
        source_note="Verified KEZAD aluminium extruder; indicative cost delta until RFQ quote.",
        indicative_price_delta_pct=5.0,
        estimated_lead_time_days=18,
        moq_tier="Industrial",
    ),
    SupplierMatch(
        supplier_id="AE-DUCAB-JAFZA",
        name="Ducab / Ducab Metals Business (DMB)",
        country="AE",
        zone_or_city="JAFZA & KEZAD, UAE",
        make_in_uae=True,
        categories=["copper_windings_cable", "electrical_components", "aluminum_extrusions"],
        hs_prefixes=["7408", "7413", "7605", "8544"],
        specialties=["EC-grade copper rod & windings", "Aluminium conductors & low/medium voltage cable assemblies"],
        website="https://www.ducab.com",
        source_note="Verified Make-it-in-the-Emirates flagship manufacturer; indicative cost delta until RFQ quote.",
        indicative_price_delta_pct=4.0,
        estimated_lead_time_days=12,
        moq_tier="SME & Industrial",
    ),
    SupplierMatch(
        supplier_id="AE-LEMINAR-DIC",
        name="Leminar Industries / Leminar Coils (Al Shirawi Group)",
        country="AE",
        zone_or_city="Dubai Industrial City (DIC), Dubai, UAE",
        make_in_uae=True,
        categories=["hvac_components", "metal_enclosures", "valve_assemblies"],
        hs_prefixes=["8415", "8419", "8481", "7308"],
        specialties=["HVAC coils, coated heat exchangers & dampers", "Flow-control & sheet-metal HVAC housings"],
        website="https://www.leminarindustries.com",
        source_note="Verified DIC HVAC manufacturer; indicative cost delta until RFQ quote.",
        indicative_price_delta_pct=5.5,
        estimated_lead_time_days=14,
        moq_tier="SME & Project",
    ),
    SupplierMatch(
        supplier_id="AE-HIDAYATH-DIC",
        name="Hidayath Heavy Industry LLC",
        country="AE",
        zone_or_city="Dubai Industrial City (DIC), Dubai, UAE",
        make_in_uae=True,
        categories=["valve_assemblies", "metal_enclosures", "structural_profiles"],
        hs_prefixes=["7307", "7326", "7610", "8481"],
        specialties=["Stainless steel & alloy precision fabrication", "Industrial valve manifolds, flanges & enclosures"],
        website="https://www.hidayath.com",
        source_note="Verified DIC stainless/metal fabricator; indicative cost delta until RFQ quote.",
        indicative_price_delta_pct=6.5,
        estimated_lead_time_days=16,
        moq_tier="SME & Project",
    ),
    # --- INDIA BILATERAL CUMULATION SUPPLIERS (QUALIFY AS ORIGINATING UNDER UAE-INDIA CEPA ART. 3.7!) ---
    SupplierMatch(
        supplier_id="IN-SHUBH-AHM",
        name="Shubh Propack Pvt. Ltd.",
        country="IN",
        zone_or_city="Ahmedabad, Gujarat, India",
        make_in_uae=False,
        categories=["cosmetic_packaging", "rigid_plastic_bottles", "plastic_caps_closures"],
        hs_prefixes=["3923"],
        specialties=["Airless cosmetic pump bottles & lotion dispensers", "PET/HDPE cosmetic jars (counts as originating under UAE–India bilateral cumulation)"],
        website="https://www.shubhpack.com",
        source_note="Verified Gujarat cosmetic packaging exporter; qualifies via UAE–India CEPA Art. 3.7 bilateral cumulation.",
        indicative_price_delta_pct=3.0,
        estimated_lead_time_days=18,
        moq_tier="SME-friendly (5,000+ units)",
    ),
    SupplierMatch(
        supplier_id="IN-RADCOM-MUM",
        name="Radcom Packaging Pvt. Ltd.",
        country="IN",
        zone_or_city="Vasai / Mumbai, Maharashtra, India",
        make_in_uae=False,
        categories=["cosmetic_packaging", "rigid_plastic_bottles", "plastic_caps_closures"],
        hs_prefixes=["3923"],
        specialties=["PET/HDPE skincare bottles, sprayers & lotion pumps", "Direct Nhava Sheva–Jebel Ali sea corridor (3–4 days transit)"],
        website="https://www.radcompackaging.com",
        source_note="Verified Mumbai packaging exporter; qualifies via UAE–India CEPA Art. 3.7 bilateral cumulation.",
        indicative_price_delta_pct=2.5,
        estimated_lead_time_days=15,
        moq_tier="SME-friendly (5,000+ units)",
    ),
    SupplierMatch(
        supplier_id="IN-EPL-MUM",
        name="EPL Limited (formerly Essel Propack)",
        country="IN",
        zone_or_city="Mumbai, Maharashtra, India",
        make_in_uae=False,
        categories=["cosmetic_packaging", "flexible_barrier_packaging"],
        hs_prefixes=["3923"],
        specialties=["Laminated skincare & beauty tubes", "Barrier cosmetic packaging at global quality specs"],
        website="https://www.eplglobal.com",
        source_note="Verified Indian listed tube manufacturer; qualifies via UAE–India CEPA bilateral cumulation.",
        indicative_price_delta_pct=3.5,
        estimated_lead_time_days=21,
        moq_tier="Mid-volume to Enterprise",
    ),
    SupplierMatch(
        supplier_id="IN-LTVALVES-CHN",
        name="L&T Valves Limited",
        country="IN",
        zone_or_city="Chennai / Coimbatore, India",
        make_in_uae=False,
        categories=["valve_assemblies", "brass_steel_castings"],
        hs_prefixes=["8481", "7325", "7419"],
        specialties=["Industrial valve bodies, castings & trim sets", "Qualifies via UAE–India CEPA Art. 3.7 bilateral cumulation"],
        website="https://www.lntvalves.com",
        source_note="Verified Indian valve manufacturer; qualifies via UAE–India CEPA bilateral cumulation.",
        indicative_price_delta_pct=4.0,
        estimated_lead_time_days=21,
        moq_tier="Commercial / Industrial",
    ),
    SupplierMatch(
        supplier_id="IN-UFLEX-NOIDA",
        name="UFlex Limited",
        country="IN",
        zone_or_city="Noida / Gujarat, India",
        make_in_uae=False,
        categories=["food_packaging", "flexible_barrier_packaging"],
        hs_prefixes=["3920", "3923"],
        specialties=["High-barrier chocolate & coffee pouches", "Aseptic & specialty flexible laminates"],
        website="https://www.uflexltd.com",
        source_note="Verified Indian flexible packaging exporter; qualifies via UAE–India CEPA bilateral cumulation.",
        indicative_price_delta_pct=2.0,
        estimated_lead_time_days=18,
        moq_tier="Mid-volume SME",
    ),
    # --- AUSTRALIA BILATERAL CUMULATION SUPPLIERS (FOR AUSTRALIA-UAE CEPA) ---
    SupplierMatch(
        supplier_id="AU-AUSTRALIAN-BOTANICALS",
        name="Native Extracts / Australian Botanical Ingredients",
        country="AU",
        zone_or_city="New South Wales / Queensland, Australia",
        make_in_uae=False,
        categories=["fragrance_oils_actives", "cosmetic_formulation"],
        hs_prefixes=["1302", "3301", "3302"],
        specialties=["Australian botanical skincare actives & essential oils", "Counts as originating under Australia–UAE CEPA bilateral accumulation"],
        website="https://www.austrade.gov.au",
        source_note="Representative Australian botanical export cluster; verify supplier CoO under Australia–UAE CEPA Annex 3B/3C.",
        indicative_price_delta_pct=8.0,
        estimated_lead_time_days=20,
        moq_tier="SME-friendly",
    ),
    SupplierMatch(
        supplier_id="AU-BRADKEN-VALVES",
        name="Bradken / Australian Precision Foundry Cluster",
        country="AU",
        zone_or_city="Newcastle, NSW / Brisbane, QLD, Australia",
        make_in_uae=False,
        categories=["valve_assemblies", "brass_steel_castings", "metal_enclosures"],
        hs_prefixes=["7325", "7419", "8481"],
        specialties=["High-grade alloy valve castings & wear parts", "Qualifies under Australia–UAE CEPA bilateral accumulation"],
        website="https://www.bradken.com",
        source_note="Verified Australian foundry; qualifies under Australia–UAE CEPA bilateral accumulation.",
        indicative_price_delta_pct=9.0,
        estimated_lead_time_days=24,
        moq_tier="Industrial",
    ),
]


# Names, location, product, price, timing and MOQ are original research inputs.
# Keep the historical notes intact. Label them as leads at every decision boundary.
DIRECTORY_NOTICE = (
    "Original supplier leads. Confirm identity, product fit, availability, origin, minimum order, "
    "delivered price and timing with each supplier. No relationship or offer is implied."
)
DIRECTORY_BY_ID = {s.supplier_id: s for s in SUPPLIER_CATALOG}
_SCENARIOS = [
    ("AE-SAMPLE-A", "Jebel Ali · A", ["cosmetic_packaging","plastic_caps_closures","rigid_plastic_bottles"], ["3923"], 6, 11),
    ("AE-SAMPLE-B", "Dubai Investments Park · B", ["cosmetic_packaging","rigid_plastic_bottles","plastic_caps_closures"], ["3923"], 7.5, 10),
    ("AE-SAMPLE-C", "Dubai Industrial City · C", ["cosmetic_packaging","plastic_caps_closures","food_packaging"], ["3923"], 9, 8),
    ("AE-SAMPLE-D", "UAE · D", ["food_packaging","flexible_barrier_packaging"], ["3920","3921","3923","4819"], 5.5, 15),
    ("AE-SAMPLE-E", "UAE · E", ["food_packaging","flexible_barrier_packaging","rigid_plastic_bottles"], ["3920","3923"], 6.5, 16),
    ("AE-SAMPLE-F", "UAE · F", ["food_packaging","flexible_barrier_packaging"], ["3920","3923","7607"], 7, 15),
    ("AE-SAMPLE-G", "UAE · G", ["fragrance_oils_actives","cosmetic_formulation"], ["3302","3303","3304"], 5, 14),
    ("AE-SAMPLE-H", "UAE · H", ["fragrance_oils_actives","cosmetic_formulation"], ["3302","3303"], 6, 21),
    ("AE-SAMPLE-I", "UAE · I", ["aluminum_extrusions","structural_profiles","metal_enclosures"], ["7604","7608","7610"], 4.5, 14),
    ("AE-SAMPLE-J", "UAE · J", ["aluminum_extrusions","structural_profiles","hvac_components"], ["7604","7608","7610"], 5, 18),
    ("AE-SAMPLE-K", "UAE · K", ["copper_windings_cable","electrical_components","aluminum_extrusions"], ["7408","7413","7605","8544"], 4, 12),
    ("AE-SAMPLE-L", "UAE · L", ["hvac_components","metal_enclosures","valve_assemblies"], ["8415","8419","8481","7308"], 5.5, 14),
    ("AE-SAMPLE-M", "UAE · M", ["valve_assemblies","metal_enclosures","structural_profiles"], ["7307","7326","7610","8481"], 6.5, 16),
    ("IN-SAMPLE-N", "India · N", ["cosmetic_packaging","rigid_plastic_bottles","plastic_caps_closures"], ["3923"], 3, 18),
    ("IN-SAMPLE-O", "India · O", ["cosmetic_packaging","rigid_plastic_bottles","plastic_caps_closures"], ["3923"], 2.5, 15),
    ("IN-SAMPLE-P", "India · P", ["cosmetic_packaging","flexible_barrier_packaging"], ["3923"], 3.5, 21),
    ("IN-SAMPLE-Q", "India · Q", ["valve_assemblies","brass_steel_castings"], ["8481","7325","7419"], 4, 21),
    ("IN-SAMPLE-R", "India · R", ["food_packaging","flexible_barrier_packaging"], ["3920","3923"], 2, 18),
    ("AU-SAMPLE-S", "Australia · S", ["fragrance_oils_actives","cosmetic_formulation"], ["1302","3301","3302"], 8, 20),
    ("AU-SAMPLE-T", "Australia · T", ["valve_assemblies","brass_steel_castings","metal_enclosures"], ["7325","7419","8481"], 9, 24),
]
SIMULATED_SUPPLIERS = [
    SupplierMatch(
        supplier_id=key, name=f"Supplier {key[-1]}", country=key[:2], zone_or_city=location.split(" · ")[0],
        make_in_uae=key.startswith("AE"), categories=categories, hs_prefixes=prefixes,
        specialties=[category.replace("_", " ") for category in categories],
        website="", source_note="Simulated supplier. Confirm capability, delivered price, lead time and origin.",
        indicative_price_delta_pct=premium, estimated_lead_time_days=days, moq_tier="Confirm by RFQ",
    )
    for key, location, categories, prefixes, premium, days in _SCENARIOS
]


def _rank(
    suppliers: list[SupplierMatch],
    strict: bool,
    *,
    category: str,
    hs_code: str,
    allowed_countries: set[str],
    prefer_make_in_uae: bool = True,
    limit: int = 3,
) -> list[SupplierMatch]:
    """Discovery can start with a product or HS match. A case requires both when supplied."""
    hs_digits = "".join(ch for ch in hs_code if ch.isdigit())
    hs4 = hs_digits[:4]
    cat_low = (category or "").strip().lower()

    scored: list[tuple[int, float, SupplierMatch]] = []
    for sup in suppliers:
        if sup.country not in allowed_countries:
            continue
        score = 0
        if cat_low and cat_low in sup.categories:
            score += 10
        if hs4 and any(hs4.startswith(p) or p.startswith(hs4) for p in sup.hs_prefixes):
            score += 5
        if not score or (strict and (score == 10 or (cat_low not in ("", "general_industrial") and score != 15))):
            continue
        if prefer_make_in_uae and sup.make_in_uae:
            score += 3
        scored.append((score, -sup.indicative_price_delta_pct, sup))

    scored.sort(key=lambda item: (item[0], item[1]), reverse=True)
    return [s[2] for s in scored[:limit]]

def find_directory_leads(*, category: str, hs_code: str, allowed_countries: set[str],
                         prefer_make_in_uae: bool = True, limit: int = 3) -> list[SupplierMatch]:
    """Original search for planning and discovery, including category-only leads."""
    return _rank(SUPPLIER_CATALOG, False, category=category, hs_code=hs_code,
                 allowed_countries=allowed_countries, prefer_make_in_uae=prefer_make_in_uae, limit=limit)


def find_qualifying_suppliers(*, category: str, hs_code: str, allowed_countries: set[str],
                             prefer_make_in_uae: bool = True, limit: int = 3,
                             exercise: bool = False) -> list[SupplierMatch]:
    """Use named leads by default. Exercise traffic never uses company names."""
    return _rank(SIMULATED_SUPPLIERS if exercise else SUPPLIER_CATALOG, True, category=category,
                 hs_code=hs_code, allowed_countries=allowed_countries,
                 prefer_make_in_uae=prefer_make_in_uae, limit=limit)


def short_id(supplier_id: str) -> str:
    """Letters belong only to the exercise. Named suppliers retain unique identifiers."""
    return supplier_id[-1] if is_sample(supplier_id) else supplier_id


def supplier_label(supplier_id: str) -> str:
    entry = DIRECTORY_BY_ID.get(supplier_id)
    return entry.name if entry else short_id(supplier_id)


def is_sample(supplier_id: str) -> bool:
    return supplier_id in SAMPLE_IDS


SAMPLE_IDS = frozenset(row.supplier_id for row in SIMULATED_SUPPLIERS)
