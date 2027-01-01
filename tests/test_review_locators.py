"""An authorised material citation must resolve to the correct recorded document."""
from copy import deepcopy
from datetime import date

import pytest

from cepa import partner_screen
from cepa.material_locators import material_locators, review_locators
from cepa.review_sources import material_notes


# Independently read opening or operative PDF pages. KR transport starts on
# the preceding page, with the operative sentence at the top of p. 10.
_EXPECTED = {
    "JO": (38, 40, 41, 41, 42), "KH": (19, 21, 24, 25, 23),
    "AZ": (17, 20, 22, 23, 21), "GE": (19, 21, 23, 24, 23),
    "IL": (665, 667, 669, 669, 667), "EAEU": (457, 459, 462, 462, 461),
    "ID": (30, 35, 37, 37, 33), "MY": (7, 9, 11, 12, 10),
    "KR": (2, 5, 9, 10, 8), "NZ": (2, 5, 8, 9, 7),
    "VN": (2, 4, 7, 7, 6), "MU": (22, 24, 28, 28, 27),
    "CL": (3, 7, 11, 12, 10), "CR": (22, 24, 27, 27, 26),
    "CD": (277, 279, 282, 282, 281), "RS": (15, 18, 20, 20, 19),
    "TR": (45, 45, 51, 51, 51), "UA": (1243, 1245, 1248, 1248, 1247),
}


@pytest.mark.parametrize("iso", _EXPECTED)
def test_release_records_exact_material_pages_even_after_source_deduplication(iso):
    corridor = "UAE-" + iso
    v = partner_screen.policies()[iso]["example"]
    screen = partner_screen.screen(corridor, v["hs"], date.fromisoformat(v["on"]))
    links = partner_screen.source_links(screen.national, screen.terms, screen.policy)
    controls = {k: val for k, val in screen.policy.items() if k not in ("sources", "example", "hold")}
    assert controls["material_locators"] == material_locators(iso, screen.policy)
    assert not any(k in controls["material_locators"] for k in ("example", "hold"))
    # A newspaper, form or implementing decree must never become the chapter.
    chapter = screen.policy["sources"][int(iso == "ID")]["url"].split("#")[0]
    prior = deepcopy((links, controls))
    origin, bilateral, retail, transport, indirect = _EXPECTED[iso]
    for role, expected in (("retail", retail), ("transport", transport)):
        line = {"origin_country": controls["country"], "packaging_role": role}
        notes = material_notes(corridor, line, policy=controls, sources=links[::-1])
        assert [n["page"] for n in notes] == [origin, bilateral, expected]
        assert all(n["en"] and n["ar"] and n["reference"] and n["locator_basis"] == "signed_locator"
                   and n["url"] == chapter + "#page=" + str(n["page"]) for n in notes)
    notes = material_notes(corridor, {"origin_country": "AE", "is_indirect_material": True},
                           policy=controls, sources=links)
    assert [n["page"] for n in notes] == [origin, indirect]
    assert notes[1]["reference"] != notes[0]["reference"]
    assert prior == (links, controls)


def test_legacy_signed_document_allows_only_separately_labelled_annotation():
    policy = deepcopy(partner_screen.policies()["KR"])
    locator = policy.pop("material_locators")
    links = [{"kind": "rule", "url": locator["anchor"], "label": "Same source reused for a rule"}]
    notes = material_notes("UAE-KR", {"packaging_role": "retail"}, policy=policy, sources=links)
    assert notes[1]["locator_basis"] == "review_annotation"
    assert "during this review" in notes[1]["en"] and "أثناء هذه المراجعة" in notes[1]["ar"]
    assert "3.11" in notes[1]["reference"] and notes[1]["url"].endswith("#page=9")
    assert "material_locators" not in policy
    assert not review_locators("UAE-KR", policy, [])
    assert not review_locators("UAE-KR", policy, [{**links[0], "kind": "schedule"}])
    assert not review_locators("UAE-KR", policy, [{**links[0], "url": "https://example.invalid/p"}])
    assert not review_locators("UAE-TR", policy, links)
    assert not review_locators("KR", policy, links)
    policy["material_locators"] = locator
    locator["fields"]["retail"]["page"] = 2
    # No fallback to a plausible but unrelated first chapter.
    assert not material_notes("UAE-KR", {"packaging_role": "retail"}, policy=policy, sources=links)
    with pytest.raises(ValueError):
        material_locators("KR", {**policy, "sources": []})
    with pytest.raises(ValueError):
        material_locators("KR", {**policy, "country": "US"})


@pytest.mark.parametrize("iso", ["AU", "IN"])
def test_original_material_authorities_remain_available(iso):
    notes = material_notes("UAE-" + iso, {
        "origin_country": iso, "packaging_role": "retail", "is_indirect_material": True,
    })
    assert len(notes) == 4 and all(n["en"] and n["ar"] and n["url"].startswith("https://") for n in notes)
    assert "3.8" in notes[-1]["reference"] if iso == "AU" else "3.10" in notes[-1]["reference"]
    assert "3.5" in notes[1]["reference"] if iso == "AU" else "3.7" in notes[1]["reference"]
