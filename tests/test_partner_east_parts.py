"""Independent Vietnamese parts tests. The conditions are on the output good."""

from datetime import date

import pytest

from cepa import national, origin_math, vietnam_parts


DAY = "2026-12-29"
CODE = "84818094"


def reading(code=CODE, day=DAY):
    return national.reading("UAE-VN", code, date.fromisoformat(day))


def trial(code=CODE, day=DAY, **args):
    inputs = dict(basis="EXW", price_aed="100000", vnm_aed="65000")
    return national.material_trial("UAE-VN", code, day, {**inputs, **args})


@pytest.mark.parametrize("code,pages,normal,preferential", [
    ("84011000", [[48], [9], [25], [25]], 0, 0),
    ("85011021", [[48], [9], [25, 26], [25, 26]], 3, 2.6),
    ("87011019", [[48, 49], [10], [26], [26]], 30, 27.3),
    ("90011010", [[49], [10], [26], [26]], 0, 0),
    ("94011000", [[49], [11], [27], [26, 27]], 0, 0),
])
def test_four_publications_back_the_exact_chapter_and_separate_controls_supply_duty(code, pages, normal, preferential):
    row = reading(code)
    menu = origin_math.terms(row)
    assert menu["key"] == "ch" + code[:2]
    assert menu["basis"] == {"EXW": 35}
    assert menu["shift"] is menu["digits"] is None
    assert menu["shift_options"] == {"same_heading": "CTSH", "otherwise": "CTH"}
    assert [s["id"] for s in menu["sources"][:4]] == ["U-VN", "fta3a", "gaz24", "gaz49"]
    assert [s["pages"] for s in menu["sources"][:4]] == pages
    assert all(len(s["sha256"]) == 64 for s in menu["sources"])
    assert any("Annex 3A" in en and "أجزائها" in ar for en, ar in row["guidance"])
    assert row["state"] == "unchecked" and not row["line_verified"]
    assert row["shipment_scope"] == "full"
    assert row["vietnam_shipment"]["pair"] == {"normal": normal, "preference": preferential}
    assert (row["shipment_ordinary_pct"], row["shipment_preference_pct"]) == (normal, preferential)


@pytest.mark.parametrize("code", [CODE, "84818099"])
def test_value_content_independent_of_parts_relationship(code):
    result = trial(code)
    assert result["content"]["within"] and result["content"]["room_aed"] == 0
    assert result["tolerance"] is None
    assert not trial(code, vnm_aed="65000.01")["content"]["within"]
    assert not result["eligibility_determined"] and not result["shipment_changed"]
    with pytest.raises(ValueError, match="parts"):
        trial(code, failed_shift_aed="0")
    for forbidden in ({"parts_heading": "CTSH"}, {"basis": "FOB"}, {"parts_heading": True}):
        with pytest.raises(ValueError):
            trial(code, **forbidden)


@pytest.mark.parametrize("choice,shift,digits", [("same_heading", "CTSH", 6), ("otherwise", "CTH", 4)])
def test_twenty_percent_boundary_always_counts_failing_inputs_in_vnm(choice, shift, digits):
    for failed, passes in (("20000", True), ("20000.01", False)):
        result = trial(parts_heading=choice, vnm_aed="65000.01", failed_shift_aed=failed)
        assert result["terms"]["shift"] == shift and result["terms"]["digits"] == digits
        assert result["tolerance"]["percentage"] == 20
        assert result["tolerance"]["within"] is passes
        assert not result["content"]["within"]
        assert result["content"]["input_aed"] == 65000.01


@pytest.mark.parametrize("code", ["84818083", "84818093"])
@pytest.mark.parametrize("day", [DAY, "2026-12-30", "2027-12-31"])
def test_chapter_98_may_affect_pricing_even_if_annex_3a_is_known(code, day):
    r = reading(code, day)
    assert "chapter98" in r["vietnam"]["general"]["review"]
    assert origin_math.terms(r) and r["shipment_scope"] == "origin_only"
    assert r["shipment_ordinary_pct"] is r["shipment_preference_pct"] is None


def test_decree_window_restricted_assembly_and_reviewed_rate():
    assert reading(day="2026-05-04")["vietnam"]["status"] == "overpayment_review"
    for day in ("2026-02-02", "2026-05-04", "2028-01-01"):
        with pytest.raises(ValueError):
            trial(day=day)
    for day in ("2026-05-05", "2027-12-31"):
        assert trial(day=day)["content"]["within"]
    for code in ("87021010", "848180", "848180941"):
        with pytest.raises(ValueError):
            trial(code)
    for day, scope, pref in [(DAY, "full", 7.5), ("2027-12-31", "forecast", 5)]:
        r = reading(day=day)
        assert r["shipment_scope"] == scope
        assert (r["shipment_ordinary_pct"], r["shipment_preference_pct"]) == (10, pref)


def test_stale_code_or_edition_cannot_stand_in_for_current_control():
    for key, value in (("as_of", "2027-01-01"), ("as_of", "2026-05-04"), ("code", "84818099"),
                       ("country", "MY"), ("line_sha256", "0"*64), ("exact", False)):
        assert vietnam_parts.menu({**reading(), key: value}) is None
    for key in ("term", "gazette", "signed", "path", "edition_sha256"):
        r = reading()
        r["vietnam"][key] = None
        assert origin_math.terms(r) is None
    for key in ("flags", "candidates", "edition_sha256"):
        r = reading()
        r["vietnam"]["origin"][key] = None
        assert origin_math.terms(r) is None
