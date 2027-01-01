"""Treaty controls for six UAE export corridors.

Read alongside the code-specific tests in origin_math and national_data.
Retail controls assume classification with the finished good under GIR 5.
The examples in this module are exercises. Rates come from dated readings.
"""
_CHAPTER = {
    "CL": "https://www.prochile.gob.cl/docs/default-source/certificaci%C3%B3n-de-origen/certificaci%C3%B3n-por-entidad/emiratos-arabes-unidos/reglas-y-certificacion-origen-eau.pdf?sfvrsn=607bf4_1",
    "CR": "https://www.trade.gov.ae/documents/d/guest/uae_costa_rica_cepa_eng",
    "CD": "https://www.trade.gov.ae/documents/d/guest/uae-drc_cepa_eng",
    "RS": "https://must.gov.rs/extfile/sr/14472/%D0%9E%D1%81%D0%BD%D0%BE%D0%B2%D0%BD%D0%B8%20%D1%82%D0%B5%D0%BA%D1%81%D1%82%20%D0%A1%D0%BF%D0%BE%D1%80%D0%B0%D0%B7%D1%83%D0%BC%D0%B0%20%D0%BD%D0%B0%20%D0%B5%D0%BD%D0%B3%D0%BB%D0%B5%D1%81%D0%BA%D0%BE%D0%BC%20%D1%98%D0%B5%D0%B7%D0%B8%D0%BA%D1%83.pdf",
    "TR": "https://www.trade.gov.ae/documents/d/guest/uae_turkey_cepa_eng",
    "UA": "https://www.trade.gov.ae/documents/d/guest/uae-ukraine-cepa_eng_fully-executed-1",
}
_DAY = "2026-12-29"


def _pages(country, *rows):
    return [{"label": f"{country} · {label} · p. {page}", "url": f"{_CHAPTER[country]}#page={page}"}
            for page, label in rows]


def _example(hs, product, material_hs, material):
    return {"hs": hs, "on": _DAY, "product": product, "material_hs": material_hs, "material": material}


def _hold(hs, reason):
    return {"hs": hs, "on": _DAY, "reason": reason}


def _controls(country, *, origin, cumulation, insufficient, packaging, retail, indirect,
              transit, proof, conditions, sources, example, hold, exclusive=None):
    return {
        "country": country, "origin": origin, "cumulation": cumulation, "bilateral": True,
        "insufficient": insufficient, "packaging": packaging, "retail_shift_exempt": True,
        "retail_value": retail, "transport": "ignore", "indirect": indirect,
        "transit": transit, "proof": proof, "conditions": conditions, "sources": sources,
        "example": example, "hold": hold,
        **({"exclusive": exclusive} if exclusive else {}),
    }


# Count qualifying imports from the other Party only with origin evidence
# and sufficient further manufacture. No diagonal cumulation is assumed.
POLICIES = {
    "CL": _controls(
        "CL",
        exclusive="Article 3.2(1)(c)",
        origin="Chapter 3 · Articles 3.2–3.5 and Annex 3A",
        cumulation="Article 3.6",
        insufficient="Article 3.8",
        packaging="Articles 3.9, 3.11–3.12",
        retail="count", indirect="originating",
        transit="Article 3.17 · transit and transshipment",
        proof="Articles 3.20–3.24 · paper certificate, electronic exchange or approved exporter declaration",
        conditions=[
            "Confirm the Chilean item and any relief. Only the dated Customs checks establish a separate ordinary rate.",
            "Use import CIF/customs value or the first ascertainable domestic purchase price less local carriage costs.",
            "Carry non-shifting inputs into the value test even when 15% EXW tolerance applies.",
            "Review sets, outward processing and chemical process alternatives separately.",
            "Use proof in English within one year. Verify activation before relying on electronic exchange or self-certification.",
        ],
        sources=_pages("CL", (4, "Art. 3.2(1)(c) · exclusively originating inputs"),
                       (6, "Art. 3.4 · origin and valuation"),
                       (10, "Arts. 3.9–3.12 · material and packing rules"),
                       (15, "Arts. 3.17–3.24 · transit, free zones and proof")),
        example=_example("76101000", "Fabricated aluminium window frames", "760421", "Hollow aluminium alloy profiles"),
        hold=_hold("33049960", "Check the make-up set and its non-originating articles under Article 3.14."),
    ),
    "CR": _controls(
        "CR",
        exclusive="Article 3.2(1)(c)",
        origin="Chapter 3 · Articles 3.2–3.5 and Annex 3A",
        cumulation="Article 3.6",
        insufficient="Article 3.8",
        packaging="Articles 3.9, 3.11–3.12",
        retail="count", indirect="ignore",
        transit="Article 3.16 · transit and transshipment",
        proof="Articles 3.19–3.22 · certificate, electronic exchange or approved exporter declaration",
        conditions=[
            "Distinguish the ten-digit offer from the twelve-digit filing item. Check current technical requirements.",
            "Use customs value with inward freight and insurance. For domestic purchases exclude supplier-to-plant charges.",
            "The 10% EXW tolerance applies to tariff changes. Include those inputs in QVC.",
            "Check non-party storage evidence, free-zone production and sets. Use proof in English within one year.",
        ],
        sources=_pages("CR", (22, "Art. 3.2(1)(c) · exclusively originating inputs"),
                       (24, "Art. 3.4 · origin and valuation"),
                       (26, "Arts. 3.9–3.12 · material and packing rules"),
                       (29, "Arts. 3.16–3.22 · transit, free zones and proof")),
        example=_example("950510000010", "Illuminated Christmas ornaments rated 110 V",
                         "390120", "High-density polyethylene resin for the moulded ornament"),
        hold=_hold("7610100000", "This aluminium door and window item is excluded from the Costa Rican offer."),
    ),
    "CD": _controls(
        "CD",
        exclusive="Article 3.2(c)",
        origin="Chapter 3 · Articles 3.2–3.5 and Annex 3A",
        cumulation="Article 3.6",
        insufficient="Article 3.8",
        packaging="Articles 3.9, 3.12–3.13",
        retail="ignore", indirect="ignore",
        transit="Article 3.18 · direct transport, transit and transshipment",
        proof="Articles 3.21–3.25 · paper certificate, electronic exchange or approved exporter declaration",
        conditions=[
            "Use customs value with inward freight and insurance or the first ascertainable domestic price net of local carriage.",
            "Disregard retail packaging classified with the goods for origin. The 15% EXW tolerance cannot increase a value ceiling.",
            "Check the single consignment, transit evidence, free-zone processing and any outward processing.",
            "Use proof in English within one year and check whether Customs requires an official translation.",
        ],
        sources=_pages("CD", (277, "Art. 3.2(c) · exclusively originating inputs"),
                       (276, "Arts. 3.1–3.8 · origin and valuation"),
                       (281, "Arts. 3.9–3.13 · material and packing rules"),
                       (284, "Arts. 3.18–3.25 · transit, free zones and proof")),
        example=_example("48191000", "Manufactured corrugated shipping cartons", "480411", "Unbleached kraftliner"),
        hold=_hold("71181000", "The printed dash needs a scope check. Do not substitute a zero rate."),
    ),
    "RS": _controls(
        "RS",
        exclusive="Article 3.2(c)",
        origin="Chapter 3 · Articles 3.2–3.5 and Appendix 3A",
        cumulation="Article 3.6",
        insufficient="Article 3.8",
        packaging="Articles 3.9, 3.11–3.12",
        retail="count", indirect="originating",
        transit="Article 3.16 · unchanged goods and transit evidence",
        proof="Articles 3.19–3.22 · paper certificate, electronic exchange or approved exporter declaration",
        conditions=[
            "Confirm all manufacturing costs in EXW and the subcontracting basis. Deduct refundable internal taxes.",
            "Use customs value with inward freight and insurance or verified first domestic price excluding local delivery.",
            "Inputs tolerated under the 20% EXW shift test remain in the value calculation.",
            "Check transit, any splitting under customs supervision and free-zone evidence. Use proof in English within one year.",
        ],
        sources=_pages("RS", (16, "Art. 3.2(c) · exclusively originating inputs"),
                       (17, "Arts. 3.4–3.8 · origin and valuation"),
                       (19, "Arts. 3.9–3.12 · material and packing rules"),
                       (22, "Arts. 3.16–3.22 · transit, free zones and proof")),
        example=_example("7610100000", "Fabricated aluminium window frames", "760421", "Hollow aluminium alloy profiles"),
        hold=_hold("8481801100", "Resolve the incomplete signed English exception for headings 8401–8487."),
    ),
    "TR": _controls(
        "TR",
        origin="Chapter 7 · Articles 7.2–7.7 and Annexes 7-1, 7-2",
        cumulation="Article 7.3",
        insufficient="Article 7.7",
        packaging="Articles 7.12–7.14",
        retail="count", indirect="ignore",
        transit="Article 7.17 · direct consignment",
        proof="Articles 7.22–7.25 and 7.29 · TR-UAE paper proof, electronic exchange or approved exporter declaration",
        conditions=[
            "Use the last manufacturer's EXW price net of refundable taxes and actual import customs values.",
            "If import value cannot be established, obtain the first verifiable price in the exporting Party.",
            "A 10% EXW tolerance cannot increase a specific maximum. Check special textile and process requirements.",
            "Verify separate origin quotas, allocation, additional duties and safeguards. Normal proof validity is one year.",
        ],
        sources=[*_pages("TR", (44, "Arts. 7.1–7.7 · origin and valuation"),
                        (51, "Arts. 7.12–7.14 · packing and neutral elements"),
                        (53, "Arts. 7.17–7.25 · direct consignment, free zones and proof")),
                 {"label": "Türkiye · Implementing regulation, Art. 4",
                  "url": "https://www.resmigazete.gov.tr/eskiler/2023/07/20230723-1.htm"}],
        example=_example("848180400000", "Machined pneumatic tyre valves", "740721", "Brass bar stock"),
        hold=_hold("180690110000", "A separate origin quota needs allocation and proof checks."),
    ),
    "UA": _controls(
        "UA",
        exclusive="Article 3.2(c)",
        origin="Chapter 3 · Articles 3.2–3.5 and Annex 3A",
        cumulation="Article 3.6",
        insufficient="Article 3.8",
        packaging="Articles 3.9, 3.12",
        retail="count", indirect="originating",
        transit="Article 3.17 · transit and transshipment",
        proof="Articles 3.21–3.24 · UAE Annex 3B paper certificate, electronic exchange or approved exporter declaration",
        conditions=[
            "Use the last manufacturer's EXW price net of refundable taxes and import customs value of non-originating inputs.",
            "Use the first ascertainable price in a Party only when import value cannot be established.",
            "The 15% EXW tolerance excludes Chapters 50–63 and cannot increase any applicable maximum.",
            "Check the applicable stage, domestic relief, processing and evidence of customs control. Proof is in English for 12 months.",
        ],
        sources=_pages("UA", (1244, "Art. 3.2(c) · exclusively originating inputs"),
                       (1242, "Arts. 3.1–3.8 · origin and valuation"),
                       (1247, "Arts. 3.9–3.12 · neutral elements and packing"),
                       (1250, "Arts. 3.17–3.24 · transit, free zones and proof")),
        example=_example("8418102010", "Domestic refrigerator-freezers over 340 litres with separate external doors",
                         "841430", "Refrigeration compressors"),
        hold=_hold("8112411000", "The printed parent heading conflicts with the national code. Check classification."),
    ),
}
