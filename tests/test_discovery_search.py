"""Product, geography and evidence boundaries. Runs without public network access."""
from datetime import date, timedelta
from hashlib import sha256
from pathlib import Path

import pytest

from cepa.discovery import index
from cepa.discovery.contracts import EMIRATES, LOCATIONS, MARKETS, Record, Source
from cepa.discovery.manifest import DATA
from cepa.discovery.parts import split_parts
from cepa.discovery.review import brief
from cepa.discovery.screening import Screen, UNAVAILABLE
from cepa.discovery.search import Need, run
from cepa.suppliers import SUPPLIER_CATALOG

DAY = date(2026, 12, 30)


def sample(*phrases, name="Example Components Limited", source="test:product", role="manufacturer",
           kind="government", country="AE", on=DAY, scope="product", status="listed", **kwargs):
    link = source.split(":")[1] + ".example"
    src = Source(id=source, url="https://" + link + "/", title="Public product register",
                 checked=on.isoformat(), sha256=sha256(source.encode()).hexdigest(), kind=kind)
    r = Record(source=source, country=country, name=name, role=role, scope=scope, status=status,
               products=phrases, locator="Company entry", **kwargs)
    return src, r


def book(*pairs, screen=UNAVAILABLE):
    return index.Book(sources={s.id: s for s, _ in pairs}, records=[r for _, r in pairs], screen=screen)


def lookup(phrase, *rows, on=DAY, **kw):
    return run(Need(phrase, **kw), book=book(*rows) if rows else None, on=on)


def test_preservation_and_real_geography():
    original = Path(index.__file__).parents[1]/"suppliers.py"
    assert sha256(original.read_bytes().replace(b"\r\n", b"\n")).hexdigest() == (
        "e9bc08c1b689e10aa373656d607256c4a2840e20a2b35f1cfbcad5993ce7c24e")
    assert len(SUPPLIER_CATALOG) == 20
    assert sum(r.country == "AE" for r in SUPPLIER_CATALOG) == 13
    b = index.current()
    assert not b.problems
    assert len(MARKETS) == 20 and len(LOCATIONS) == 25
    assert all(x["current_product"] for x in b.at(DAY).values())
    assert all(x["current_product"] for x in b.emirates(DAY).values())
    assert sum(q["current_product"] for q in b.at(DAY).values()) >= 1200
    # An unavailable archive cannot masquerade as an unsuccessful search
    # across every country. The original register remains accessible.
    b = index._load({"gulf.json": "0" * 64}, None, "")
    r = run(Need("plastic closure", hs="392350"), on=DAY, book=b)
    assert r["searched"] == r["count"] == r["corridors"] == 0
    assert r["scope_size"] == 25 and "no_public_evidence" in r["source_errors"] and r["original"]
    b = index._load({"west.json.gz": DATA["west.json.gz"]}, None, "")
    assert run(Need("cotton"), on=DAY, book=b)["searched"] == 14


@pytest.mark.parametrize("country,component", [
    ("AE", "aluminium aerosol monobloc cans"), ("IN", "solar panel"), ("AU", "iron ore"),
    ("TR", "cable tray"), ("ID", "solar water heater"), ("KR", "HBM high bandwidth memory"),
    ("MY", "sandwich panel"), ("VN", "ball bearing"), ("CL", "glass containers"),
    ("NZ", "aluminium extrusions"), ("JO", "olive oil"), ("RS", "pasta"), ("MU", "sugar sticks"),
    ("CR", "folding carton"), ("GE", "cookies"), ("KH", "nonwoven fabric"), ("AZ", "cotton"),
    ("UA", "office furniture"), ("IL", "plastic pipe"), ("AM", "hosiery"), ("BY", "cable fittings"),
    ("KZ", "power cables"), ("KG", "tomato paste"), ("RU", "animal casings"), ("CD", "specialty coffee")])
def test_each_country_searches_actual_items(country, component):
    r = lookup(component, location=country)
    assert r["searched"] == 1 and r["leads"]
    assert all(f["country"] == country and f["sources"] and not f["can_contact"] for f in r["leads"])
    assert any(not f["directory_ids"] for f in r["leads"])
    assert not any(r["controls"].values())
    for f in r["leads"]:
        assert all(any(s["source_id"] == h["source_id"] and s["scope"] == "product" and
                       s["freshness"] == "current" and len(s["sha256"]) == 64 and s["locator"]
                       for s in f["sources"]) for h in f["matches"] if not h["reason"])


@pytest.mark.parametrize("code,phrase", [
    ("AE-DU", "printed labels"), ("AE-AZ", "aluminium monobloc cans"), ("AE-SH", "PET preform"),
    ("AE-UQ", "airless pump bottles"), ("AE-AJ", "PVC pipes"), ("AE-RK", "paving blocks"),
    ("AE-FU", "rock wool slabs")])
def test_emirates_require_an_explicit_local_listing(code, phrase):
    r = lookup(phrase, location=code)
    assert r["leads"] and all(f["city"] == EMIRATES[code][0] for f in r["leads"])


@pytest.mark.parametrize("need,offered", [
    ("50 ml PET bottle", "0.05 L PET bottle"), ("سلك نحاسي", "Copper wires"),
    ("مضخة لوشن ٢٤/٤١٠", "24-410 lotion pump"), ("قوارير بلاستيكية", "PET bottles"),
    ("غطاء لولبي من البولي بروبيلين ٢٨ مم", "PP screw cap 28 mm PCO 1881 2-piece"),
    ("زيت دوار الشمس المكرر", "refined sunflower oil"), ("حليب مجفف كامل الدسم", "whole milk powder"),
    ("1/2 inch copper tube", "12.7mm copper tubing"), ("3/4 inch copper tube", "19.05mm copper tube"),
    ("wire harness", "wiring harness"), ("rock wool slab", "rockwool slabs"),
    ("corrugated cardboard", "corrugated cardboard"), ("مسبوكة صمام", "valve casting"),
    ("PET preform 28 mm neck 45g PCO1881 length 141mm", "PET preform 28mm PCO 1881 short neck 0.045kg length 141mm"),
    ("غلاف", "cover"), ("DN80 PN16 ball valve", "Ball valve PN 16 DN 80"),
    ("316L stainless steel bolt", "SS316L bolt"), ("220 nF capacitor", "0.22 uf capacitor"),
    ("EPDM gaskets", "EPDM rubber gasket"), ("HBM interposer", "HBM interposers")])
def test_equivalents(need, offered):
    r = lookup(need, sample(offered))
    assert r["count"] == 1 and r["leads"][0]["band"] == "stated", r["parts"]


@pytest.mark.parametrize("need,offered", [
    ("24/410 lotion pump", "28/410 lotion pump"), ("28 mm stopper", "28mm screw cap"),
    ("PET preform 28mm neck 141mm length", "PET preform 141mm neck 28mm length"),
    ("PET preform, 45g, 144 mm long", "PET preform 45.00g length 141 mm"),
    ("28mm cap PCO1881", "28mm cap PCO1810"), ("PCO 1881 cap 3 piece", "PCO 1881 cap 2-piece"),
    ("PP free screw cap", "PP screw cap"), ("PVC-free pipe", "PVC pipe"),
    ("coconut milk powder", "goat milk powder"), ("non-dairy milk powder", "goat milk powder"),
    ("pea milk", "dairy milk"), ("poultry", "poultry feeds"), ("minced meat", "plant-based minced meat"),
    ("chocolate packaging", "chocolate"), ("milk packaging", "UHT milk"), ("coffee", "coffee scrub"),
    ("sugar", "without sugar"), ("sugar", "sugar free"), ("sugar", "sugar-free cookies"),
    ("pump", "PET bottle with pump and cap"), ("closure", "PET bottle with pump and cap"),
    ("plastic cup", "Plastic-free cup board"), ("PET bottle", "PETG bottle"), ("PET bottle", "PMMA bottle"),
    ("HDPE lid", "HDPE bottle with lid"), ("PET bottle", "PET bottle making machine"),
    ("cable tray", "power cables"), ("plastic bottle", "plastic bottle printing service"),
    ("milk", "milk alternatives"), ("water dispenser", "water pump"), ("PET bottle no pump", "pump"),
    ("NAND flash memory", "NAND flash testing"), ("ceramic gasket", "gasket discontinued"),
    ("6063 T6 aluminium profiles", "6061 T6 aluminium profiles"), ("304 steel tube", "316L steel tube"),
    ("amber glass bottles", "amber PET bottle"), ("lotion pump", "diesel fuel pump"),
    ("nitrile gloves size S", "nitrile gloves size M"), ("raw sugar", "sugar white"),
    ("wire", "cable gland"), ("oil filter", "olive oil"), ("valve body", "valve actuators"),
    ("airless lotion pump only, no bottle", "PET bottle"), ("coat", "coating equipment")])
def test_cannot_promote_conflicting_or_unrelated_goods(need, offered):
    result = lookup(need, sample(offered))
    assert not result["leads"], (need, result["parts"], result["leads"][0]["matches"])


@pytest.mark.parametrize("need,offered", [
    ("50ml PET bottle", "PET bottle"), ("CPVC pipe", "PVC pipe"), ("PC bottle", "plastic bottles"),
    ("uPVC pipe", "PVC pipe"), ("raw milk", "milk"), ("raw sugar", "sugar"),
    ("S nitrile gloves", "nitrile gloves"), ("size M gloves", "gloves"), ("size L nitrile gloves", "nitrile gloves"),
    ("500ml PET bottle with 50ml bottle", "500ml PET bottle"),
    ("24/410 bottle with pump", "24/410 bottle with optional pump"),
    ("500ml bottle, black, glass", "500 mL PET bottle"),
    ("50ml PET bottle", "PET bottle 60ml and 50ml glass jar"), ("2.5 mm² copper wire", "2.5 mm copper wire"),
    ("1,500 ml PET bottle", "1.5 ml PET bottle"), ("bulk fragrance oil", "Perfume oils"),
    ("28mm neck", "tubing"), ("delivery equipment", "equipment supplier"),
    ("industrial valve PN16 DN25", "valve DN25"), ("PET bottle made in UAE", "PET bottles")])
def test_absence_of_specification_is_never_equality(need, offered):
    r = lookup(need, sample(offered))
    assert r["counts_by_level"]["stated"] == r["counts_by_level"]["corroborated"] == 0


def test_line_assembly_and_independent_component_ranking():
    r = lookup("50ml airless PET bottles, lotion pumps & outer closures")
    assert len(r["parts"]) == 3 and len(set(item["best"] for item in r["parts"])) >= 2
    lead = next(f for f in r["leads"] if f["name"] == "Reachem")
    assert [m["supplied_with"] for m in lead["matches"]] == [None, 0, 0]
    assert lead["band"] == "partial"
    assert "FRA01010001" in {s["reference"] for s in lead["sources"]}
    assert "FRA01010002" not in {s["reference"] for s in lead["sources"]}
    assert brief(r, lead)["assembled"]
    pump = lookup(r["request"]["component"], focus=1)
    assert all(f["name"] != "Reachem" for f in pump["leads"])
    assert pump["count"] == pump["parts"][1]["leads"]
    assert brief(pump, pump["leads"][0])["parts"] == [1]
    assert "bottle" not in brief(pump, pump["leads"][0])["en"]
    exact = lookup("50ml airless PET bottle with pump")
    assert exact["leads"][0]["name"] == "Reachem" and exact["leads"][0]["band"] == "stated"
    assert "with pump" in brief(exact, exact["leads"][0])["en"]
    assert lookup("24/410 pump and matching 28/410 bottle set")["clarify"] == ["incompatible_assembly"]
    r = lookup("24/410 pump and PET bottle set plus carton", sample("24/410 pump", "28/410 PET bottle", "carton"))
    assert r["leads"][0]["missing_parts"] == [1]
    assert len(split_parts("PET preform, 28 mm neck, 45g, short, PCO 1881")) == 1
    assert lookup("nitrile glove 25-30mm")["clarify"] == ["clarify_measurement"]


def test_product_evidence_and_registered_authority_are_distinct():
    local = sample("PP cap", status="active", hs=("392350",))
    listed = sample("PP cap", source="test:firm", kind="company")
    dual = lookup("PP cap", local, listed, hs="392350")
    f = dual["leads"][0]
    assert f["band"] == "corroborated" and f["identity"] == "registry_active"
    assert f["risk"]["result"] == "unavailable"
    assert not f["can_contact"] and not f["origin_confirmed"]
    one = lookup("PP cap", sample("PP cap", source="test:two", kind="company"), listed)
    assert one["leads"][0]["band"] == "stated"
    assert not lookup("copper wire", local, hs="392350")["count"]
    assert lookup("PP cap", local, hs="820900")["held"][0]["holds"] == ["different_heading"]
    assert not lookup("PP cap", sample("PP cap", scope="sector"))["count"]
    assert not lookup("PP cap", sample("PP cap", role="distributor"), manufacturer_only=True)["count"]
    assert lookup("PP cap", sample("PP cap", country="AM"), location="UAE-EAEU")["searched"] == 1
    assert lookup("PP cap", local, corridor="UAE-IN")["leads"][0]["scope"] == "uae"
    assert lookup("PP cap", sample("PP cap", country="AU"), corridor="UAE-IN")["leads"][0]["scope"] == "other_market"


def test_held_organisations_and_horizon():
    for source in [sample("PP cap", on=DAY-timedelta(days=181)), sample("PP cap", on=DAY+timedelta(days=1)),
                   sample("PP cap", status="inactive"), sample("PP cap", expires=(DAY-timedelta(days=1)).isoformat())]:
        r = lookup("PP cap", source)
        assert not r["count"] and r["hold_count"] == 1 and not brief(r, r["held"][0])
    screen = Screen(DAY.isoformat(), "a"*64, {"examplecomponents": {"TEST.1"}}, 1)
    for name, aliases in (("Example Components", ()), ("Unrelated worksite", ("Example Components",))):
        b = book(sample("PP cap", name=name, aliases=aliases), screen=screen)
        r = run(Need("PP cap"), on=DAY, book=b)
        assert r["held"][0]["holds"] == ["name_match"]
    assert screen.check(["Another firm"], DAY+timedelta(days=8))["result"] == "stale"


def test_exclusions_cross_original_and_new_identifiers_in_both_directions():
    assert any(f["id"] == "AE-CAPACO-JAFZA" and f["excluded"] for f in
               lookup("plastic closure", hs="392350", exclude_names=("CAPACO (Caps & Closures Manufacturing)",))["original"])
    b = index.current()
    checked = 0
    for s in SUPPLIER_CATALOG:
        for lid in b.links[s.supplier_id]:
            r = lookup("plastic closure", hs=s.hs_prefixes[0].ljust(6, "0"), excluded=(lid,))
            assert any(f["id"] == s.supplier_id and f["excluded"] for f in r["original"])
            checked += 1
    assert checked >= 5
    b = book(sample("PP cap", name="CAPACO"))
    lead = run(Need("PP cap", excluded=("AE-CAPACO-JAFZA",)), on=DAY, book=b)["held"][0]
    assert "excluded" in lead["holds"]


@pytest.mark.parametrize("modifier", ["separate pump", "standalone pump", "pump sold separately"])
def test_an_assembled_pack_does_not_supply_a_separate_pump(modifier):
    report = lookup("50 ml airless PET bottle and " + modifier, location="CL")
    lead = next(x for x in report["leads"] if x["name"] == "Reachem")
    assert lead["band"] == "subset" and lead["missing_parts"] == [1]
    assert brief(report, lead)["parts"] == [0]
    assert not brief(report, lead)["assembled"]


def test_rank_functional_evidence_once_without_counting_parent_material_again():
    rows = lookup("50ml airless PET pump bottles", location="AE")
    top = rows["leads"][0]
    assert "Excel Plastics" in top["name"] and top["band"] == "partial"
    assert set(top["matches"][0]["unconfirmed"]) == {"50ml", "pet"}
    r = lookup("50ml airless PET bottles, lotion pumps & outer closures")
    lead = next(f for f in r["leads"] if f["name"] == "Reachem")
    message = brief(r, lead)
    assert message["references"] == ["FRA01010001"]
    for language in ("en", "ar"):
        assert "FRA01010001" in message[language] and "FRA01010002" not in message[language]
    row = sample("28mm PP cap", reference="AUTH-222")
    r = lookup("28mm PP cap", row)
    assert not brief(r, r["leads"][0])["references"]


@pytest.mark.parametrize("request_text,offered", [
    ("316 stainless flange", "904L stainless flange"),
    ("316 stainless class 150 flange", "316 stainless class 300 flange"),
    ("class 150 weld neck flange", "class 150 slip-on flange"),
    ("stainless 5-valve instrument manifold", "stainless 2 valve instrument manifold"),
    ("remote mount manifold", "direct mount manifold"),
])
def test_hold_incompatible_fittings_before_brand_and_other_claims(request_text, offered):
    report = lookup(request_text, sample(offered))
    assert not report["count"] and report["held"][0]["matches"][0]["conflicts"]


def test_shared_material_questions_are_never_invented_on_supplier_products():
    r = lookup("Stainless flange & manifold sub-assembly",
               sample("316 stainless steel manifold"), sample("cast iron manifold", name="Another"))
    assert r["context"]["confirm_shared_material"] and r["count"] == 1 and r["hold_count"] == 1
    assert r["leads"][0]["matches"][0]["unconfirmed"] == ["subassembly"]
    assert "confirm the common assembly material" in brief(r, r["leads"][0])["en"]
    other = lookup("Stainless flange & brass manifold sub-assembly", sample("brass manifold"))
    assert not other["context"] and other["count"] == 1
    cold = lookup("stainless manifold", sample("stainless flange & manifold"))
    assert not cold["counts_by_level"]["stated"]


def test_implicit_quantity_does_not_turn_into_an_approval_or_a_specification():
    report = lookup("5000 28mm screw caps", location="AE-SH")
    assert report["context"] == {"number_to_confirm": 5000}
    assert "5000" not in report["parts"][0]["specifications"]
    ask = brief(report, report["leads"][0])
    assert ask["needs_detail"] and not ask["quantity_requested"] and "5000" not in ask["en"]
    grade = lookup("6063 28mm aluminium profile")
    assert not grade["context"] and "6063" in grade["parts"][0]["specifications"]


@pytest.mark.parametrize("term", [
    "(no PET)", "[no PET]", "(non-PET)", "nonPET", "not PET", "excluding PET", "without PET",
    "(except PET)", "w/o PET", "PET-free", "except for PET", "not made of PET", "(PET not acceptable)",
    "(PET prohibited)", "(PET excluded)", "(بدون PET)", "(لا تحتوي على PET)", "من غير PET",
    "باستثناء PET", "ما عدا PET", "ممنوع PET", "دون PET", "بلا PET",
])
def test_negative_material_cannot_become_a_promoted_product_or_sku(term):
    requested = "50 ml plastic bottle " + term
    r = lookup(requested, sample("50 ml PET bottle", kind="company", reference="TEST-PET1"))
    assert not r["leads"] and not r["basket"]["suggestions"], (term, r["parts"])


@pytest.mark.parametrize(("term","prohibited"), [
    ("non-woven polypropylene bags", "woven polypropylene bags"),
    ("أكياس غير منسوجة من البولي بروبيلين", "woven polypropylene bags"),
    ("woven polypropylene bags", "nonwoven polypropylene bags"),
    ("uncoated carton", "coated carton"), ("unprinted film", "printed film"),
    ("seamless copper tubes", "welded copper tubes"), ("raw hazelnut kernels","roasted hazelnut kernels"),
    ("whole hazelnut kernels", "chopped hazelnut kernels"), ("roasted coffee beans", "green coffee beans"),
    ("ليست HDPE", "HDPE bottle"), ("cable (non-copper)", "copper cable"),
    ("aluminium profile (non-6063)", "6063 aluminium profile"),
    ("plastic caps (non-38 mm)", "38mm plastic caps"), ("plastic caps [no 38 mm]", "38mm plastic caps"),
    ("bottle (no 0.05 litre)", "50ml PET bottle"), ("plastic cap 38mm for 28mm bottles", "38mm plastic cap"),
    ("38 mm caps and matching 28 mm PET preforms","38mm caps"),
    ("50ml PET bottles without pump and cap","50ml PET bottles with pumps and caps"),
    ("50ml bottle (no glass; PET only)", "50ml PET bottle"), ("glass bottle (no PET) with pump", "PET bottle"),
    ("50ml bottle (no PET, with spray pump)", "50ml PET bottle with spray pump"),
])
def test_explicit_construction_exclusions_or_ambiguous_scope_are_not_orders(term, prohibited):
    r = lookup(term, sample(prohibited))
    assert not r["leads"], (term, r["parts"], r["leads"][0]["matches"])


@pytest.mark.parametrize("term", [
    "UAE-made plastic caps", "Jordanian-made plastic caps", "locally manufactured plastic caps",
    "أغطية بلاستيكية إماراتية المنشأ", "أغطية بلاستيكية مصنوعة في الأردن", "أغطية صناعة محلية",
])
def test_supplier_address_never_proves_an_origin_requirement(term):
    r = lookup(term, sample("plastic caps"))
    assert r["clarify"] == ["origin_required"] and not r["leads"] and not r["original"]


def test_drafts_use_a_public_product_vocabulary_and_evidence_only_for_the_selected_goods():
    for loc, item, expected in [("KG", "adhesive tape", "adhesive tape"), ("CL", "bronze castings", "bronze casting"),
                                ("MU","ghee","ghee"), ("AM","copper conductors","copper conductor"),
                                ("CR","liquid soap","liquid soap"), ("BY","PET granules","PET granule")]:
        r = lookup(item, location=loc)
        f = r["leads"][0]
        draft = brief(r, f)
        assert expected in draft["en"] and not draft["needs_detail"], (item, draft["en"])
        assert not draft["sent"]
        if loc == "CR":
            assert all("18318" not in str(s) or s["purpose"] == "identity" for s in f["sources"])
    r = lookup("50 ml bottle (no PET)", sample("50ml glass bottle"), sample("50ml PET bottle", name="Other", source="test:other"))
    assert len(r["leads"]) == 1 and "without PET" in brief(r, r["leads"][0])["en"]


@pytest.mark.parametrize(("phrase","area","name","added","required","focus"), [
    ("24/410 pump & bottle set", "", "Comag", "packaging:nz-comag-24", "24/410", "bottle"),
    ("uPVC pipe", "AE", "Prime Plastic Industry LLC", "emirates:uq-prime", "upvc", "pipe"),
])
def test_specific_new_products_need_the_new_evidence(phrase, area, name, added, required, focus):
    b = index.current()
    old = index.Book(sources={k: v for k,v in b.sources.items() if k != added}, screen=b.screen,
                     records=[r for f in b.firms.values() for r in f.rows if r.source != added])
    need = Need(phrase, location=area)
    former = run(need, book=old, on=DAY, limit=20)
    active = run(need, book=b, on=DAY, limit=20)
    complete = {"stated", "corroborated"}
    assert not any(r["band"] in complete and r["name"] == name for r in former["leads"])
    for report in (former, active):
        for row in report["leads"]:
            if row["band"] in complete:
                assert all(required in h["matched"] for h in row["matches"])
            if "Polyfab" in row["name"]:
                assert row["band"] not in complete
    fresh = next(r for r in active["leads"] if r["name"] == name)
    assert fresh["band"] in complete
    evidence = next(h for h in fresh["matches"] if h["key"] == focus)
    assert evidence["source_id"] == added and required in evidence["matched"]
    assert not fresh["origin_confirmed"] and not fresh["can_contact"]


@pytest.mark.parametrize(("query","expected"), [
    ("أسمنت أبيض", "J.K WHITE CEMENT"), ("White cement", "J.K WHITE CEMENT"),
    ("رمل", "Industrial Quarry"), ("أكياس البولي بروبيلين", "Emirates Plastic"),
    ("lab-grown diamonds", "ECO GROW")
])
def test_new_emirate_product_terms_are_components_not_origin_declarations(query, expected):
    r = lookup(query, location="AE-FU")
    assert any(expected in x["name"] and not x["origin_confirmed"] for x in r["leads"])
