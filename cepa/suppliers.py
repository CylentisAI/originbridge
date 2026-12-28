"""Sourcing scenarios. A simulated quote is never attributed to a real company."""
from __future__ import annotations

from cepa.models import SupplierMatch

# First-party public product descriptions provide leads only. There is no commercial
# relationship, quote, qualification or claim of matching every component in a set.
RESEARCH_LEADS = [
    {"name": "PETCO Gulf", "focus": "PET packaging · Jebel Ali", "url": "https://www.petcogulf.com/about-us/"},
    {"name": "Vista Plastic Industry", "focus": "PET packaging · cosmetics", "url": "https://www.vistaplast.net/"},
    {"name": "Onyx Plastic", "focus": "Cosmetic PET bottles", "url": "https://onyxplastic.com/pet-bottle/"},
]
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
SUPPLIER_CATALOG = [
    SupplierMatch(
        supplier_id=key, name=f"Supplier {key[-1]}", country=key[:2], zone_or_city=location.split(" · ")[0],
        make_in_uae=key.startswith("AE"), categories=categories, hs_prefixes=prefixes,
        specialties=[category.replace("_", " ") for category in categories],
        website="", source_note="Simulated supplier. Confirm capability, delivered price, lead time and origin.",
        indicative_price_delta_pct=premium, estimated_lead_time_days=days, moq_tier="Confirm by RFQ",
    )
    for key, location, categories, prefixes, premium, days in _SCENARIOS
]


def find_qualifying_suppliers(
    *,
    category: str,
    hs_code: str,
    allowed_countries: set[str],
    prefer_make_in_uae: bool = True,
    limit: int = 3,
) -> list[SupplierMatch]:
    """Return scenario candidates. A category match alone is insufficient."""
    hs_digits = "".join(ch for ch in hs_code if ch.isdigit())
    hs4 = hs_digits[:4]
    cat_low = (category or "").strip().lower()

    scored: list[tuple[int, float, SupplierMatch]] = []
    for sup in SUPPLIER_CATALOG:
        if sup.country not in allowed_countries:
            continue
        score = 0
        if cat_low and cat_low in sup.categories:
            score += 10
        if hs4 and any(hs4.startswith(p) or p.startswith(hs4) for p in sup.hs_prefixes):
            score += 5
        if score not in (5, 15) or (cat_low not in ("", "general_industrial") and score != 15):
            continue
        if prefer_make_in_uae and sup.make_in_uae:
            score += 3
        scored.append((score, -sup.indicative_price_delta_pct, sup))

    scored.sort(key=lambda item: (item[0], item[1]), reverse=True)
    return [s[2] for s in scored[:limit]]
