"""Page-level references for materials in an authorised shipment review.

The issue is pinned by the document URL *and* the original signed chapter
anchor. A reference from a different chapter, implementing measure, edition
or corridor must not be substituted just because it was first in a list.
No pricing, coverage or legal conclusion is taken from this reference map.
"""
from __future__ import annotations


_ANCHOR = {
    "JO": "https://services.customs.gov.jo/JCcits/Agreements/%d8%a7%d9%84%d8%a5%d9%85%d8%a7%d8%b1%d8%a7%d8%aa2.pdf#page=38",
    "KH": "https://www.khmersme.gov.kh/wp-content/uploads/2025/01/Comprehensives-Economic-Partnership-Agreement-between-UAE-and-Cambodia_EN_.pdf#page=19",
    "AZ": "https://www.trade.gov.ae/documents/d/guest/uae_azerbaijan_cepa#page=17",
    "GE": "https://www.economy.ge/uploads/files/sagareo_vachroba/2024/geo_uae_cepa_eng.pdf#page=19",
    "IL": "https://www.trade.gov.ae/documents/d/guest/israel_uae_cepa_eng#page=665",
    "EAEU": "https://eec.eaeunion.org/upload/medialibrary/55b/ql3zzje0crbhq1dftfp6kls8w5rv7pnp/EAEU_UAE-EPA-for-website.pdf#page=457",
    "ID": "https://www.trade.gov.ae/documents/d/guest/uae_indonesia_cepa_eng#page=30",
    "MY": "https://www.customs.gov.my/images/06-prosedur/perintah-kastam/perjanjian/PUA238_2025_perintah_duti_kastam_barang_di_bawah_perjanjian_perkongsian_ekonomi_komprehensifmalaysia_emiriah_arab_bersatu.pdf#page=7",
    "KR": "https://fta.motir.go.kr/webmodule/_PSD_FTA/ucp/eng/3.%20RULES%20OF%20ORIGIN_Eng.pdf#page=2",
    "NZ": "https://www.mfat.govt.nz/assets/Trade-agreements/UAE-CEPA/Chapter-3-Rules-of-Origin.pdf#page=2",
    "VN": "https://fta.gov.vn/files/Hi%E1%BB%87p%20%C4%91%E1%BB%8Bnh%20CEPA%20%28TV%29/3.%20QTXX%20-%20clean.pdf#page=2",
    "MU": "https://www.mauritiustrade.mu/ressources/pdf/UAE-MRU-CEPA-Signed.pdf#page=22",
    "CL": "https://www.prochile.gob.cl/docs/default-source/certificaci%C3%B3n-de-origen/certificaci%C3%B3n-por-entidad/emiratos-arabes-unidos/reglas-y-certificacion-origen-eau.pdf?sfvrsn=607bf4_1#page=4",
    "CR": "https://www.trade.gov.ae/documents/d/guest/uae_costa_rica_cepa_eng#page=22",
    "CD": "https://www.trade.gov.ae/documents/d/guest/uae-drc_cepa_eng#page=277",
    "RS": "https://must.gov.rs/extfile/sr/14472/%D0%9E%D1%81%D0%BD%D0%BE%D0%B2%D0%BD%D0%B8%20%D1%82%D0%B5%D0%BA%D1%81%D1%82%20%D0%A1%D0%BF%D0%BE%D1%80%D0%B0%D0%B7%D1%83%D0%BC%D0%B0%20%D0%BD%D0%B0%20%D0%B5%D0%BD%D0%B3%D0%BB%D0%B5%D1%81%D0%BA%D0%BE%D0%BC%20%D1%98%D0%B5%D0%B7%D0%B8%D0%BA%D1%83.pdf#page=16",
    "TR": "https://www.trade.gov.ae/documents/d/guest/uae_turkey_cepa_eng#page=44",
    "UA": "https://www.trade.gov.ae/documents/d/guest/uae-ukraine-cepa_eng_fully-executed-1#page=1244",
}

_FIELDS = ("origin", "cumulation", "retail", "transport", "indirect")

# PDF page numbers, not the printed page numbers. Originating goods,
# cumulation, retail packing, shipment packing, then indirect materials.
# JO 7.7 addresses insufficient processing. IL 3.11(2) addresses the unit
# of qualification. Neither supplies a blanket waiver for transport packs.
_PAGES = {
    "JO":   (("7.1", 38), ("7.5", 40), ("7.7", 41), ("7.7", 41), ("7.8", 42)),
    "KH":   (("3.2", 19), ("3.6", 21), ("3.11", 24), ("3.12", 25), ("3.9", 23)),
    "AZ":   (("3.2", 17), ("3.6", 20), ("3.11", 22), ("3.12", 23), ("3.9", 21)),
    "GE":   (("3.2", 19), ("3.6", 21), ("3.11", 23), ("3.12", 24), ("3.9", 23)),
    "IL":   (("3.2", 665), ("3.8", 667), ("3.11(2)", 669), ("3.11(2)", 669), ("3.7", 667)),
    "EAEU": (("3.3", 457), ("3.7", 459), ("3.12", 462), ("3.13", 462), ("3.10", 461)),
    "ID":   (("3.2", 30), ("3.7", 35), ("3.12(1)–(2)", 37), ("3.12(3)", 37), ("3.5", 33)),
    "MY":   (("2", 7), ("6", 9), ("11", 11), ("13", 12), ("9", 10)),
    "KR":   (("3.2", 2), ("3.6", 5), ("3.11", 9), ("3.13", 10), ("3.9", 8)),
    "NZ":   (("3.2", 2), ("3.6", 5), ("3.11", 8), ("3.13", 9), ("3.9", 7)),
    "VN":   (("3.2", 2), ("3.6", 4), ("3.11", 7), ("3.13", 7), ("3.9", 6)),
    "MU":   (("3.2", 22), ("3.6", 24), ("3.11(1)–(2)", 28), ("3.11(3)", 28), ("3.9", 27)),
    "CL":   (("3.2", 3), ("3.6", 7), ("3.11", 11), ("3.12", 12), ("3.9", 10)),
    "CR":   (("3.2", 22), ("3.6", 24), ("3.11", 27), ("3.12", 27), ("3.9", 26)),
    "CD":   (("3.2", 277), ("3.6", 279), ("3.12", 282), ("3.13", 282), ("3.9", 281)),
    "RS":   (("3.2", 15), ("3.6", 18), ("3.11", 20), ("3.12", 20), ("3.9", 19)),
    "TR":   (("7.2", 45), ("7.3", 45), ("7.12", 51), ("7.13", 51), ("7.14", 51)),
    "UA":   (("3.2", 1243), ("3.6", 1245), ("3.12(1)", 1248), ("3.12(2)", 1248), ("3.9", 1247)),
}


def _entry(iso):
    return {
        "anchor": _ANCHOR[iso],
        "fields": {
            key: {"article": article, "page": page}
            for key, (article, page) in zip(_FIELDS, _PAGES[iso], strict=True)
        },
    }


def _market(iso, policy):
    return iso in _PAGES and policy.get("country") == ("KZ" if iso == "EAEU" else iso)


def material_locators(iso, policy):
    """Return JSON data for inclusion in a new signed assessment."""
    if not _market(iso, policy) or not any(
        s.get("url") == _ANCHOR[iso] for s in policy.get("sources", ())
    ):
        raise ValueError(f"Check the source edition of the material references for {iso}.")
    return _entry(iso)


def review_locators(corridor, policy, sources):
    """Resolve signed locators, or label a new annotation on an older document.

    The same document can appear as "rule" after evidence link deduplication.
    Never link a changed or unrecognised source edition to an old page map.
    """
    iso = corridor.removeprefix("UAE-")
    if corridor != f"UAE-{iso}" or not _market(iso, policy):
        return {}
    if not any(s.get("kind") in ("chapter", "rule") and s.get("url") == _ANCHOR[iso] for s in sources):
        return {}
    expected = _entry(iso)
    recorded = "material_locators" in policy
    locator = policy["material_locators"] if recorded else expected
    if locator != expected:
        return {}
    document = locator["anchor"].split("#", 1)[0]
    prefix = "First Schedule · " if iso == "MY" else ""
    result = {}
    for key, ref in locator["fields"].items():
        page = ref["page"]
        result[key] = {
            "reference": f"{prefix}Art. {ref['article']} · p. {page}",
            "url": f"{document}#page={page}", "page": page,
            "locator_basis": "signed_locator" if recorded else "review_annotation",
        }
    return result
