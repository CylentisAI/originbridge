"""Rebuild the compact Jordan declaration observations offline.

Pass the public-search receipt directory, never raw portal sessions or
credentials. Default behaviour is byte comparison. See jordan-shipment.md.
"""
from __future__ import annotations

import argparse
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
import re

OUTPUT = Path(__file__).resolve().parents[1] / "cepa/data/partners/jo-shipment.json"
ASY = "https://asytrade.customs.gov.jo/customs/tariff"
CITS = "https://services.customs.gov.jo/JCcits/Search_Cits.aspx?parent=search"
SIM = "https://asytrade.customs.gov.jo/taxation-simulation/"
DAY = "2026-12-30"
HEADINGS = "0901 1515 1806 3302 3303 3304 3305 3306 3307 3401 3402 3901 3907 3923 4805 4819 7010 7604 7610 8481"
# Short English reading aids for the new entries. Customs' Arabic controls.
_GLOSS = """09011100000 Unroasted coffee, not decaffeinated
09011200000 Unroasted decaffeinated coffee
09012200100 Roasted decaffeinated coffee in vacuum portions for coffee machines
09012200900 Other roasted decaffeinated coffee
09019000000 Coffee husks, skins and substitutes containing coffee
15151100100 Crude linseed oil for human use, chemically unmodified
15151100900 Other crude linseed oil, chemically unmodified
15151900000 Other linseed oil and fractions, excluding crude
15152100000 Crude maize oil, chemically unmodified
15152920000 Non-crude maize oil and fractions, chemically unmodified, packs over 16 kg
15152990000 Other non-crude maize oil and fractions, chemically unmodified
15153000000 Castor oil and fractions, chemically unmodified
15155000000 Sesame oil and fractions, chemically unmodified
15156000100 Microbial oils and fractions
15156000900 Other products under 151560
15159000100 Vegetable oils
15159000900 Other products under 151590
18061000000 Cocoa powder containing added sugar or other sweetener
18062010000 Cocoa preparations in bulk over 2 kg, imported for production
18062090000 Other cocoa preparations in bulk over 2 kg
18063100000 Filled chocolate or cocoa preparations in blocks, slabs or bars
18063200000 Unfilled chocolate or cocoa preparations in blocks, slabs or bars
33021000000 Odoriferous preparations used in food or drink industries
33029000000 Other odoriferous preparations under 3302
33030000000 Perfumes and toilet waters
33051000000 Hair shampoo
33052000000 Permanent waving or straightening preparations
33053000000 Hair lacquers
33059000000 Other hair preparations
33061000000 Dentifrices
33062000000 Dental floss in retail packs
33069000000 Other oral or dental preparations
33071000000 Pre-shave, shaving and after-shave preparations
33072000000 Personal deodorants and antiperspirants
33073000000 Perfumed bath salts and other bath preparations
33074100000 Incense and room fragrance or deodorising preparations used by burning
33074900000 Other room fragrance or deodorising preparations
33079010000 Contact lens or artificial eye solutions
33079020000 Eye moistening preparations
33079090000 Other depilatory, perfumery, cosmetic or toilet preparations
34011100000 Toilet soap, cleansing preparations and impregnated articles
34011900100 Traditional soap
34011900900 Other soap, cleansing preparations and impregnated articles
34012000000 Soap in other forms
34013000000 Skin-washing preparations for retail, with or without soap
34023100000 Linear alkylbenzene sulphonic acids and salts
34023900000 Other anionic organic surface-active agents
34024100100 Cationic organic surface-active agents for human use
34024100200 Cationic organic surface-active agents for industrial use
34024100900 Other cationic organic surface-active agents
34024200000 Non-ionic organic surface-active agents
34024900000 Other organic surface-active agents
34025000000 Preparations put up for retail sale
34029000000 Other washing and cleaning preparations
39011000100 Virgin polyethylene in primary forms, specific gravity below 0.94
39011000900 Reprocessed polyethylene in primary forms, specific gravity below 0.94
39012000100 Virgin polyethylene in primary forms, specific gravity at least 0.94
39012000900 Reprocessed polyethylene in primary forms, specific gravity at least 0.94
39013000000 Ethylene-vinyl acetate copolymers in primary forms
39014000000 Ethylene-alpha-olefin copolymers, specific gravity below 0.94
39019000100 Other virgin ethylene polymers in primary forms
39019000200 Other reprocessed ethylene polymers in primary forms
39019000900 Other ethylene polymers in primary forms
39071000000 Polyacetals in primary forms
39072100000 Bis(polyoxyethylene) methylphosphonate
39072900000 Other polyethers, except bis(polyoxyethylene) methylphosphonate
39073000000 Epoxide resins in primary forms
39074000100 Virgin polycarbonates in primary forms
39074000200 Recycled polycarbonates in primary forms
39075000000 Alkyd resins in primary forms
39076100100 Virgin PET with viscosity number at least 78 mL/g
39076100200 Recycled PET with viscosity number at least 78 mL/g
39076900100 Other virgin PET
39076900200 Other recycled PET
39077000000 Polylactic acid
39079100000 Other unsaturated polyesters in primary forms
39079900100 Other virgin polyesters in primary forms
39079900200 Other recycled polyesters in primary forms
39231010000 Plastic boxes and crates for factory use
39231091000 Boxes and crates for agricultural produce
39231099000 Other plastic boxes, crates and similar articles
39232120100 Ethylene polymer bags for food, medicines or medical contact, factory inputs
39232120900 Other ethylene polymer bags for factory inputs
39232190100 Ethylene polymer bags for agricultural produce
39232190200 Ethylene polymer bags for food, medicine or medical contact
39232190900 Other ethylene polymer bags
39232930100 Other plastic bags for food, medicine or medical contact, factory inputs
39232930900 Other plastic bags for factory inputs
39232990100 Plastic bags for hazardous waste disposal
39232990200 Other plastic bags for food, medicine or medical contact
39232990900 Other bags of other plastics
39234010000 Plastic spools, reels and similar supports for factory inputs
39234090000 Other plastic spools, reels and similar supports
39235000000 Plastic stoppers, lids, caps and other closures
39239010000 Other plastic packing or conveyance articles for factory inputs
39239090100 Other single-use plastic packing or conveyance articles
39239090200 Other plastic packing articles for agricultural produce
39239090300 Plastic gas cylinders
39239090900 Other plastic packing or conveyance articles
48051100000 Semi-chemical fluting paper
48051200000 Straw fluting paper
48051900000 Other uncoated fluting paper in rolls or sheets
48052400000 Testliner weighing at most 150 g/m²
48052500000 Testliner weighing over 150 g/m²
48053000000 Uncoated sulphite wrapping paper in rolls or sheets
48054000000 Filter paper and paperboard
48055000000 Uncoated felt paper and paperboard in rolls or sheets
48059100000 Other paper and paperboard weighing at most 150 g/m²
48059200000 Other paper and paperboard weighing over 150 but under 225 g/m²
48059300000 Other paper and paperboard weighing at least 225 g/m²
48191010000 Vented corrugated boxes for carrying chicks
48191090100 Corrugated boxes for agricultural produce
48191090900 Other corrugated boxes
48193010000 Paper sacks for industrial products, base at least 40 cm wide
48193090100 Paper sacks for agricultural produce, base at least 40 cm wide
48193090900 Other paper sacks, base at least 40 cm wide
48194010000 Paper bags for industrial goods
48194030000 Cellulose cones imported as factory inputs
48194090000 Other paper and cellulose bags and cones
48195010000 Paper and paperboard matchboxes
48195020100 Waxed cartons for industrial products, including aluminium coating up to 0.2 mm
48195020900 Waxed cartons for fresh produce, including aluminium coating up to 0.2 mm
48195030000 Round cartons imported by cheese factories for triangular cheese portions
48195090000 Other paper, paperboard and cellulose packaging
48196000000 Office and shop filing and storage boxes of paper and paperboard
70101000000 Glass ampoules
70102000000 Glass stoppers, lids and other closures
70109010000 Glass preserving jars
70109090000 Other glass bottles, flasks and containers for packing or conveyance
76041010100 Unalloyed aluminium bars, rods and profiles for import-licensed factories, locally made products
76041010900 Unalloyed aluminium bars, rods and profiles for import-licensed factories, products not made locally
76041090000 Other unalloyed aluminium bars, rods and profiles
76042110100 Glass panel spacers for factories, locally made products
76042110900 Glass panel spacers for factories, products not made locally
76042120100 Other hollow profiles for factories, locally made products
76042120900 Other hollow profiles for factories, products not made locally
76042190000 Other hollow aluminium alloy profiles
76042910100 Aluminium alloy bars, rods and profiles for import-licensed factories, locally made products
76042910900 Aluminium alloy bars, rods and profiles for import-licensed factories, products not made locally
76042990000 Other aluminium alloy bars, rods and profiles
76109000000 Other aluminium structures, parts and articles for structures
84811020000 Pressure regulators for medical oxygen
84811030000 Pressure-reducing valves imported as factory inputs
84811090000 Other pressure-reducing valves
84812000000 Valves for oil-hydraulic or pneumatic transmission
84813010000 Check or non-return valves imported as factory inputs
84813090000 Other check or non-return valves
84814010000 Safety or relief valves imported as factory inputs
84814090000 Other safety or relief valves
84819010000 Valve parts imported as factory inputs
84819020000 Parts of tap and valve heads for saving water
84819090000 Other parts of heading 8481"""
GLOSS = dict(line.split(" ", 1) for line in _GLOSS.splitlines())


def require(test, subject):
    if not test:
        raise ValueError("Check Jordan source " + subject)


def digest(obj):
    return sha256(json.dumps(obj, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode()).hexdigest()


def _receipt(row, url, method):
    require(row["url"] == row["resolved"] == url and row["method"] == method
            and row["http"] == 200 and row["checked"].startswith(DAY)
            and re.fullmatch("[0-9a-f]{64}", row["sha256"]), url)
    return {"sha256": row["sha256"], "observed_at": row["checked"]}


def _tables(root):
    items, sources = {}, []
    for heading in HEADINGS.split():
        a, b = (json.loads((root / f"{prefix}-h{heading}.json").read_bytes()) for prefix in ("asy", "cits"))
        require(a["hs"] == b["hs"] == heading, heading)
        _receipt(a["receipt"], ASY + "/search", "POST")
        if "download" in a:
            url = ASY + f"/export?tariff={heading}&format=csv"
            primary = _receipt(a["download"], url, "GET")
        else:
            require(len(a["rows"]) < 20, heading)
            url = ASY
            primary = _receipt(a["receipt"], ASY + "/search", "POST")
        first = len(sources)
        sources.append({**primary, "title": f"Jordan Customs · ASYCUDA · search {heading}", "url": url})
        coded = {}
        for i, page in enumerate(b["pages"], 1):
            records = page["rows"]
            require(page["number"] == i and 0 < len(records) <= 10
                    and (i == len(b["pages"]) or len(records) == 10), heading)
            idx = len(sources)
            sources.append({**_receipt(page["receipt"], CITS, "POST"), "url": CITS,
                            "title": f"Jordan Customs · Integrated Tariff · search {heading} · result page {i}"})
            for pos, (code, label, duty) in enumerate(records, 1):
                require(code not in coded and duty in {"0", "5", "10", "15", "25"}, code)
                coded[code] = (label, duty, idx, pos)
        for pos, (code, label, unit) in enumerate(a["rows"], 1):
            require(code in coded and code not in items and re.fullmatch(heading + r"[0-9]{7}", code), code)
            other, duty, idx, slot = coded.pop(code)
            require(label and label == other and unit, code)
            items[code] = [label, GLOSS.get(code), unit, duty, first, pos, idx, slot]
        require(not coded, heading)
    require(len(items) == 185 and len(GLOSS) == 152 and set(GLOSS) < set(items), "scope")
    return items, sources


def _simulation(root, name, selected, code, expected):
    packet = json.loads((root / name).read_bytes())
    events = packet["events"]
    require(packet["entry"] == SIM and packet["observed"].startswith(DAY)
            and packet["content_sha256"] == digest(events), name)
    fields, text = events[-2]["state"], events[-1]["result"]
    require(fields["typeOfDeclaration"] == "IM" and fields["itemCountryOfOriginCode"] == "AE"
            and fields["commodityCode"] == code and fields["licenseReferenceCode"] == ""
            and fields["tariffPreferenceCode"] == selected and fields["currencyCode"] == "JOD"
            and fields["netMass"] == "" and fields["supplementaryUnit"] == "100"
            and fields["itemInvoiceCurrencyExchangeRate"] == "1"
            and fields["costInsuranceFreightAmount"] == fields["statValueInForeignCurrency"] == "1,000.00"
            and "approximate" in text and "Results for " + code in text, name)
    if selected:
        require(any(e.get("field") == "tariffPreferenceCode" and e.get("value") == selected
                    and any(s.startswith(selected + "\t") for s in e["parts"]) for e in events), selected)
    lines = []
    for line in text.splitlines():
        if re.match(r"^\d+\t", line):
            _, tax, base, rate, _, label, amount = line.rstrip().split("\t")
            require(amount.endswith(" JOD"), name)
            lines.append([tax, base.replace(",", ""), rate, label, amount[:-4]])
    total = sum(Decimal(row[4]) for row in lines)
    require("Total Item Taxes\t" + str(total) + " JOD" in text and str(total) == expected
            and len(lines) == 5 and lines[0][:3] == ["001", "1000.00", "0.0" if selected else "5.0"], name)
    return dict(selector=selected, taxes=lines, total_jod=str(total),
                source=dict(url=SIM, observed_at=packet["observed"], sha256=packet["content_sha256"],
                            title="Jordan Customs · illustrative calculation · " + (selected or "no preference"),
                            hash_scope="visible controls, suggestions and result"))


def compile_records(root):
    items, sources = _tables(root)
    code = "39233090000"
    detail = json.loads((root / f"cits-{code}.json").read_bytes())["detail"]
    rates = detail["الرسوم و الضرائب"]
    require(rates["tables"][0][1][1] == ["5%", "16%", "0%", "0%"] and items[code][3] == "5", code)
    examples = [_simulation(root, *spec[:2], code, spec[2]) for spec in (
        ("jcap-a7.json", "", "343.00"), ("jcap-a9.json", "م.ت.ح.ع", "260.00"),
        ("jcap-b1.json", "الإمارات", "260.00"),
    )]
    example = dict(
        code=code, cif_jod="1000.00", origin="AE", quantity=100, licence_supplied=False,
        estimates=examples, indicative=True, apply_rate=False, cepa_selected=False,
        check={"title": f"Jordan Customs · rates and taxes · {code}", "url": CITS,
               "sha256": rates["receipt"]["sha256"], "observed_at": rates["receipt"]["checked"]},
    )
    return {"partner": "JO", "direction": "AE exports", "observed": DAY, "schema": 1,
            "items": items, "sources": sources, "illustration": example,
            "effective_on": None, "apply_rate": False, "crosswalk": False}


def encode(register):
    return (json.dumps(register, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
                       allow_nan=False) + "\n").encode("utf8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    report = compile_records(args.directory)
    payload = encode(report)
    print(len(report["items"]), len(report["sources"]), sha256(payload).hexdigest())
    if args.write:
        OUTPUT.write_bytes(payload)
    else:
        require(OUTPUT.read_bytes() == payload, "release differs")


if __name__ == "__main__":
    main()
