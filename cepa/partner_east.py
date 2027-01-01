"""Origin provisions for UAE manufacture entering six partner markets.

The controls below are independent of each dated national code, product rule
and duty observation. Source pages are PDF pages, counted from one. The sample
and hold records exercise the reader and never supply missing shipment facts.
"""

_DOCUMENTS = {
    "ID": (
        "https://www.trade.gov.ae/documents/d/guest/uae_indonesia_cepa_eng",
        "92424175f7e2220281c33577e703d074c60982e4f4d4c53c8ff6cd24e3191c9f",
    ),
    "PMK": (
        "https://jdih.kemenkeu.go.id/api/download/2e1419b5-2419-4629-a7d8-47900e7c065a/2023pmkeuangan088.pdf",
        "1fed6b23de1505d9ddfc1cb08c22e0420de07b01dda7dff3595a3fbc1782440f",
    ),
    "MY": (
        "https://www.customs.gov.my/images/06-prosedur/perintah-kastam/perjanjian/"
        "PUA238_2025_perintah_duti_kastam_barang_di_bawah_perjanjian_perkongsian_ekonomi_"
        "komprehensifmalaysia_emiriah_arab_bersatu.pdf",
        "e8d06dba93e7edde5d878f2130fe4971d139097ffac1901ac60ba1b0ef7c2df2",
    ),
    "KR": (
        "https://fta.motir.go.kr/webmodule/_PSD_FTA/ucp/eng/3.%20RULES%20OF%20ORIGIN_Eng.pdf",
        "8acfbb367fc1366e820b2c9e10d1acbeb884eb02eeecaff2134f248615d7c827",
    ),
    "NZ": (
        "https://www.mfat.govt.nz/assets/Trade-agreements/UAE-CEPA/Chapter-3-Rules-of-Origin.pdf",
        "54f625ae2a55fe734f3d8d3752e14fd57fd9e5a9c7e422a35f528c3371c45adc",
    ),
    "VN": (
        "https://fta.gov.vn/files/Hi%E1%BB%87p%20%C4%91%E1%BB%8Bnh%20CEPA%20%28TV%29/3.%20QTXX%20-%20clean.pdf",
        "cd921159e6fc3186c73feebe60793584efbf1a7405c90d8d616ca8f520649055",
    ),
    "VN49": (
        "https://congbaocdn.chinhphu.vn/180507251028987904/2026/6/19/469723-1781856369_v1_1781864241_signed.pdf",
        "8488d19a7b5ea853f8068fce49370754d98fb0270d19b12b65230fe81df0bd05",
    ),
    "VN26": (
        "https://congbaocdn.chinhphu.vn/CongBaoCP/VanBan/2023/5/39522/45477-1-2023769-77026-2023-nd-cp.pdf",
        "fac8e57b2d221be484a6270af18be35a41d9c7bc5e080401b2ecacc0a9288094",
    ),
    "VN21": (
        "https://congbaocdn.chinhphu.vn/CongBaoCP/VanBan/2025/2/44155/54843-1-2025337-33821-2025-nd-cp.pdf",
        "f2664bbf73567f144b9bec1b865ff642272a1e6f76b0e7a1b1c096ca6d828eb2",
    ),
    "VN448": (
        "https://datafiles.chinhphu.vn/cpp/files/vbpq/2026/12/448_2026_ndcp_18122026-signed.signed.pdf",
        "1af63a31a09070390395f7898900166a5167f1b0f044b14a34f07cd05b1171d5",
    ),
    "MU": (
        "https://www.mauritiustrade.mu/ressources/pdf/UAE-MRU-CEPA-Signed.pdf",
        "4382da3258bf437ee44393eb21207a7e7b1d1e7b5f50c5d5276ecabb7bf6b217",
    ),
}


def _cite(doc, page, title):
    url, sha256 = _DOCUMENTS[doc]
    return {"label": title, "url": f"{url}#page={page}", "page": page, "sha256": sha256}


def _example(hs, product, component, material):
    return {"hs": hs, "on": "2026-12-29", "product": product, "material_hs": component, "material": material}


def _hold(hs, reason):
    return {"hs": hs, "on": "2026-12-29", "reason": reason}


# The manufacturer's ex-works price includes all materials and excludes
# refundable internal taxes. Exempting an input from the heading-change test
# does not remove its value from the value-content calculation.
_COMMON = {
    "bilateral": True,
    "retail_shift_exempt": True,
    "retail_value": "count",
    "transport": "ignore",
    "indirect": "originating",
    "exw_all_materials": True,
}


POLICIES = {
    "ID": {
        **_COMMON,
        "country": "ID",
        "origin": "IUAE-CEPA Chapter 3, Arts. 3.2–3.4 and PMK 88/2023 Art. 4",
        "exclusive": "Art. 3.2(c) and PMK 88/2023 Art. 4(1)(c)",
        "cumulation": "Art. 3.7",
        "insufficient": "Art. 3.6",
        "packaging": "Arts. 3.5 and 3.12",
        "transit": "Art. 3.13 and PMK 88/2023 Arts. 5–6",
        "proof": "PMK 88/2023 Art. 7 · signed English Form IUAE, normally valid for 12 months",
        "conditions": [
            "Confirm UAE production beyond minimal operations and each material's origin under this agreement.",
            "For non-originating inputs check the operative product rule under PMK 88 Art. 4(3) before using the general tests.",
            "For third-country transit document transport necessity, no sale or consumption and permitted handling only.",
            "Check Form IUAE issue and filing dates, third-party invoices and the customs lane. Do not assume a declaration is accepted.",
        ],
        "sources": [
            _cite("PMK", 8, "Indonesia · PMK 88 Art. 4 · separate production routes"),
            _cite("ID", 30, "IUAE-CEPA Art. 3.2 · originating goods"),
            _cite("ID", 32, "Arts. 3.4–3.5 · product rules, valuation and indirect materials"),
            _cite("ID", 34, "Arts. 3.6–3.9 · operations, accumulation and tolerance"),
            _cite("ID", 37, "Arts. 3.12–3.13 · packing and consignment"),
            _cite("PMK", 9, "PMK 88 Arts. 5–7 · shipment and certificate"),
            _cite("PMK", 30, "Form IUAE · origin criteria and declarations"),
        ],
        "example": {**_example("33049990", "Skin care cream", "290545", "Glycerol"), "sample_origin": "AE"},
        "hold": _hold("76101010", "Aluminium doors are excluded from the concession."),
    },
    "MY": {
        **_COMMON,
        "country": "MY",
        "origin": "P.U. (A) 238/2025 First Schedule, Arts. 2–4 and Annex A",
        "exclusive": "First Schedule Art. 2(1)(b)",
        "cumulation": "First Schedule Art. 6",
        "insufficient": "First Schedule Art. 8",
        "packaging": "First Schedule Arts. 9, 11 and 13",
        # Article 9 disregards origin. It does not deem the input originating.
        "indirect": "ignore",
        "transit": "First Schedule Art. 17",
        "proof": "Arts. 20–23 · English certificate, accepted e-certificate or recognised approved-exporter declaration, one year",
        "conditions": [
            "Apply Annex A where listed. Include failing materials in non-originating value even if the 20% ex-works tolerance applies.",
            "Count retail packaging classified with the good under HS Rule 5 for value content. Disregard it for tariff shift.",
            "Check sufficient UAE processing and controlled transit. Verify the proof route is operating before dispatch.",
        ],
        "sources": [
            _cite("MY", 7, "Malaysia · First Schedule Art. 2 · originating goods"),
            _cite("MY", 8, "Arts. 4–8 · valuation, accumulation, tolerance and insufficient working"),
            _cite("MY", 10, "Arts. 9–13 · indirect inputs, retail and transport packaging"),
            _cite("MY", 13, "Arts. 17–19 · transit, free zones and invoicing"),
            _cite("MY", 14, "Arts. 20–23 · proof and approval"),
        ],
        "example": _example("8481807100", "Plastic ball valve, 2 cm bore", "390210", "Polypropylene resin"),
        "hold": _hold("8409991300", "Resolve the domestic scope or unit conflict before relying on this cylinder liner line."),
    },
    "KR": {
        **_COMMON,
        "country": "KR",
        "origin": "Korea CEPA Chapter 3, Arts. 3.2–3.4 and Annex 3-A",
        "exclusive": "Art. 3.2(1)(c)",
        "cumulation": "Art. 3.6",
        "insufficient": "Art. 3.8",
        "packaging": "Arts. 3.9, 3.11 and 3.13",
        "transit": "Art. 3.17",
        "proof": "Arts. 3.19–3.22 · English authority certificate or recognised approved-exporter declaration, one year",
        "conditions": [
            "Apply the exact Annex 3-A selector. Textile tolerance is 10% by weight or ex-works value, never the sum.",
            "Verify material value including import freight and insurance and check related-party or self-produced inputs.",
            "Check production beyond insufficient operations, controlled transit and any active electronic or declaration arrangements.",
        ],
        "sources": [
            _cite("KR", 2, "Korea · Art. 3.2 · originating goods"),
            _cite("KR", 4, "Arts. 3.4–3.6 · valuation and accumulation"),
            _cite("KR", 6, "Arts. 3.7–3.8 · tolerance and insufficient operations"),
            _cite("KR", 8, "Arts. 3.9–3.13 · indirect inputs and packaging"),
            _cite("KR", 12, "Arts. 3.17–3.19 · transit, free zones and proof"),
            _cite("KR", 16, "Art. 3.22 · declarations by approved exporters"),
        ],
        "example": _example("3304991000", "Skin care cream", "290545", "Glycerol"),
        "hold": _hold("8481802000", "The former tariff item split. Confirm the current national classification."),
    },
    "NZ": {
        **_COMMON,
        "country": "NZ",
        "origin": "New Zealand CEPA Chapter 3, Arts. 3.2–3.4 and Annex 3A",
        "exclusive": "Art. 3.2(b)",
        "cumulation": "Art. 3.6",
        "insufficient": "Art. 3.8",
        "packaging": "Arts. 3.9, 3.11 and 3.13",
        "transit": "Art. 3.17 · non-alteration",
        "proof": "Arts. 3.20–3.23 · English paper or exchanged e-certificate, or approved-exporter declaration, one year",
        "conditions": [
            "Apply Annex 3A. The 15% tariff-shift tolerance uses the relevant FOB or ex-works basis. Keep failing inputs in value content.",
            "Disregard HS Rule 5 retail packs for process, tariff shift or wholly obtained tests. Count them for value content.",
            "Confirm sufficient production, non-alteration and accepted proof. Recheck the national statistical key and any check letter.",
        ],
        "sources": [
            _cite("NZ", 2, "New Zealand · Art. 3.2 · originating goods"),
            _cite("NZ", 4, "Arts. 3.4–3.7 · value, accumulation and tolerance"),
            _cite("NZ", 6, "Arts. 3.8–3.9 · insufficient operations and indirect inputs"),
            _cite("NZ", 8, "Arts. 3.11–3.13 · retail and transport packing"),
            _cite("NZ", 11, "Arts. 3.17–3.19 · non-alteration and invoicing"),
            _cite("NZ", 12, "Arts. 3.20–3.23 · proof and approved exporters"),
        ],
        "example": _example("3304990019D", "Non-aerosol skin care cream", "290545", "Glycerol"),
        "hold": _hold("9605000000", "The travel set lacks a unique matching product rule."),
    },
    "VN": {
        **_COMMON,
        "country": "VN",
        "origin": "Vietnam CEPA Chapter 3, Arts. 3.2–3.4 and Annex 3-A",
        "exclusive": "Art. 3.2(1)(c)",
        "cumulation": "Art. 3.6",
        "insufficient": "Art. 3.8",
        "packaging": "Arts. 3.9, 3.11 and 3.13",
        "transit": "Art. 3.17",
        "proof": "49/VBHN-BCT Arts. 22–24 · Form UAE-VN or qualifying exporter declaration in English, one year",
        "conditions": [
            "Check Annex 3-A and the domestic rule. Include non-shifting foreign materials in value content even within 20% of ex works.",
            "Check sufficient working and controlled transit with no commercial use. Count Rule 5 retail packing for value content.",
            "Check Form UAE-VN or approved-exporter status. Other exporters may declare under Annex IV only for originating "
            "consignments up to USD 500 without suspected artificial splitting.",
            "Have the importer confirm the entry classification and end use against Chapter 98, especially 9819, "
            "9820 and 9822, and any industry relief. The ordinary tariff assumes no special regime.",
        ],
        "sources": [
            _cite("VN", 2, "Vietnam · Art. 3.2 · originating goods"),
            _cite("VN", 3, "Arts. 3.4–3.6 · product rule, valuation and accumulation"),
            _cite("VN", 5, "Arts. 3.7–3.9 · tolerance, insufficient operations and indirect inputs"),
            _cite("VN", 7, "Arts. 3.11–3.13 · retail and transport packing"),
            _cite("VN", 8, "Arts. 3.16–3.17 · transit and territoriality"),
            _cite("VN", 9, "Arts. 3.20–3.23 · proof and approval"),
            _cite("VN49", 11, "49/VBHN-BCT Arts. 22–24 · UAE exports entering Viet Nam"),
            _cite("VN26", 12, "Decree 26/2023 · Appendix II · 9819 and 9820 · machinery and aircraft use"),
            _cite("VN26", 14, "Decree 26/2023 · Appendix II · 9822 · qualified production"),
            _cite("VN21", 1, "Decree 21/2025 · Art. 1 · automotive support programme"),
            _cite("VN448", 32, "Decree 448/2026 · Appendix II · Chapter 98 from 1 February 2027"),
        ],
        "example": _example("76101010", "Aluminium door frame", "760421", "Hollow aluminium alloy profiles"),
        "hold": _hold("04072100", "Eggs are excluded. Check the separate quota instrument."),
    },
    "MU": {
        **_COMMON,
        "country": "MU",
        "origin": "Mauritius CEPA Chapter 3, Arts. 3.2–3.4 and Annex 3A",
        "exclusive": "Art. 3.2(c)",
        "cumulation": "Art. 3.6",
        "insufficient": "Art. 3.8",
        "packaging": "Arts. 3.9 and 3.11",
        # Unlike a shift-only exemption, Article 3.11(1) disregards packs for
        # origin generally. Paragraph 2 still counts them in value content.
        "retail_exclusive_exempt": True,
        "transit": "Art. 3.14",
        "proof": "Arts. 3.18–3.21 · English certificate, accepted e-certificate or recognised approved-exporter declaration, normally one year",
        "conditions": [
            "Confirm Annex 3A and Appendix I. Chapters 28–38 have a separate ceiling on all same-heading materials.",
            "Count HS Rule 5(b) retail packing for value content. Confirm sufficient processing and any transit necessity and customs control.",
            "Verify import-day duties, excise, permits and quotas with the importer. Verify proof before or at shipment.",
        ],
        "sources": [
            _cite("MU", 22, "Mauritius · Art. 3.2 · originating goods"),
            _cite("MU", 24, "Arts. 3.4–3.6 · valuation and accumulation"),
            _cite("MU", 25, "Arts. 3.7–3.8 · tolerance and insufficient operations"),
            _cite("MU", 27, "Arts. 3.9–3.11 · indirect inputs and packaging"),
            _cite("MU", 29, "Arts. 3.14–3.15 · transport and free zones"),
            _cite("MU", 32, "Arts. 3.18–3.21 · proof and approval"),
        ],
        "example": _example("46021900", "Handwoven palm leaf basket", "140190", "Palm leaves for plaiting"),
        "hold": _hold("76101000", "Confirm the import allocation for the UAE door and window tariff quota."),
    },
}
