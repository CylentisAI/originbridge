"""Independent controls for printed Indonesian splits and importer procedure gates."""
from datetime import date, datetime
import gzip
from hashlib import sha256
import json

import pytest

from cepa import indonesia_customs as customs, national_data as db
from tools import build_indonesia_customs as builder


def detail(code, day="2026-12-29"):
    return customs.detail(code, date.fromisoformat(day))


def ids(terms):
    return {r["id"] for r in terms["checks"]}


def test_coverage_edition_and_archive_bindings():
    assert customs.coverage() == {
        "identified_lines": 11414, "split_headings": 26, "split_subentries": 54, "split_cells": 594,
        "quota_lines": 89, "trade_lines": 33, "trade_pools": 29, "plastics_lines": 56,
        "plastics_sectors": 34, "temporary_lines": 6, "remedy_checks": 1,
        "ordinary_lines": 11414, "ad_valorem_lines": 11384, "specific_lines": 30,
        "visual_duty_checks": 1001, "nomenclature_lines": 11414, "customs_chapters": 96,
        "searchable_customs_matches": 10090, "changed_ordinary_lines": 3, "general_ev_conditions": 6,
        "scanned_customs_matches": 1251, "contextual_customs_pages": 72, "customs_gaps": 1,
        "shipbuilding_cross_references": 98, "aircraft_cross_references": 311,
        "lpg_cross_references": 2, "chassis_cross_references": 2, "mfn_only": 1065,
        "numeric_series": 10234, "verified_product_rules": 0,
        "safeguard_instruments": 21, "safeguard_schedules": 17, "safeguard_codes": 373,
        "safeguard_period_codes": 239, "safeguard_date_holds": 2,
    }
    raw = (db.DATA / customs.FILE).read_bytes()
    assert {customs.FILE: sha256(raw).hexdigest(),
            "id-law-sources.json": sha256((db.DATA / "id-law-sources.json").read_bytes()).hexdigest(),
            "id-law-chapters.json": sha256((db.DATA / "id-law-chapters.json").read_bytes()).hexdigest(),
            "id-law-measures.json": sha256((db.DATA / "id-law-measures.json").read_bytes()).hexdigest(),
            "id-law-v1.json.gz": sha256(gzip.decompress((db.DATA / "id-law-v1.json.gz").read_bytes())).hexdigest(),
            } == customs.pins()
    data = json.loads(raw)
    assert builder.render(data) == raw
    assert data["quota_sha256"] == db.MANIFEST["checks"]["id-allocations.json"]
    assert data["schedule_sha256"] == db.MANIFEST["markets"]["ID"]["sha256"]
    assert len(customs.references()) == 63
    for source in customs.references():
        assert source["url"].startswith("https://") and len(source["sha256"]) == 64
        assert source["pages"] or source["file"].endswith(".html")
    assert sum(len(v) for v in data["optical_exceptions"].values()) == 27
    assert sum(not choices for v in data["optical_exceptions"].values()
               for _, _, choices in v) == 10


def test_fails_closed_on_another_tariff_or_wrong_quota_edition(monkeypatch):
    original = db.checked
    def replaced(name, expected):
        x = original(name, expected)
        if name == customs.FILE:
            x["quota_sha256"] = "0" * 64
        return x
    customs._edition.cache_clear()
    monkeypatch.setattr(db, "checked", replaced)
    with pytest.raises(RuntimeError, match="Mismatched"):
        detail("30041020")
    monkeypatch.setattr(db, "checked", original)
    monkeypatch.setitem(db.MANIFEST["checks"], customs.FILE, "0" * 64)
    with pytest.raises(RuntimeError, match="checksum"):
        detail("30041020")


def test_all_identifiers_and_excluded_locator_leads():
    expected = 0
    for code, page, _, _, _, kind in db._rows("ID"):
        x = detail(code, "2023-08-31")
        if kind == "locator":
            assert x is None
            continue
        expected += 1
        assert x["serial"] == expected and x["sources"][0]["page"] == page
        assert x["phase"] == "before_entry" and x["period"] is None
        assert x["splits"] == [] and ids(x) == {"before_entry"}
        assert x["allocation_confirmed"] is False and x["use_for_pricing"] is False
    assert expected == 11414
    for code in ("", None, 94054140, "94054140a", "9405", "９４０５４１４０"):
        assert detail(code) is None
    for day in (datetime(2026, 12, 1), "2026-12-01", None):
        with pytest.raises(ValueError):
            customs.detail("94054140", day)


# Independent visual control groups. Integers are tenths of a percentage point.
GROUPS = {
    "A": (0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0),
    "B": (43, 36, 29, 21, 14, 7, 0, 0, 0, 0, 0),
    "C": (40, 30, 20, 10, 0, 0, 0, 0, 0, 0, 0),
    "D": (80, 60, 40, 20, 0, 0, 0, 0, 0, 0, 0),
    "E": (60, 45, 30, 15, 0, 0, 0, 0, 0, 0, 0),
    "F": (129, 107, 86, 64, 43, 21, 0, 0, 0, 0, 0),
    "G": (48, 36, 24, 12, 0, 0, 0, 0, 0, 0, 0),
    "H": (50, 50, 50, 50, 50, 50, 50, 50, 50, 50, 35),
}
BRANCHES = {
    "AB": "30041020 84451200 84451300 84859090",
    "CD": "38085911 38085919",
    "DA": "38221200 38221900",
    "EC": "84193310",
    "BF": "84622290 84622900",
    "FB": "84625100 84625900 84626199 84626990 84629090",
    "BGB": "84798300",
    "ABG": "84858000",
    "CB": "85480000",
    "BC": "90261050 90261090 90262050 90273000 90311000 90312000",
    "BH": "94054140",
}


def test_all_split_subentries_and_annual_cells():
    seen = set()
    cells = 0
    for pattern, codes in BRANCHES.items():
        for code in codes.split():
            assert code not in seen
            seen.add(code)
            for n in range(11):
                day = "2023-09-01" if n == 0 else f"{2023+n}-01-01"
                r = detail(code, day)
                assert r["kind"] == "split" and r["phase"] == "description_check"
                assert r["period"] == (str(2023+n) if n < 10 else "2033+")
                assert r["use_for_pricing"] is False and "rate_pct" not in r
                assert len(r["splits"]) == len(pattern)
                for j, (alt, group) in enumerate(zip(r["splits"], pattern)):
                    assert alt["serial"] == str(r["serial"]) + "abc"[j]
                    assert alt["rate_pct"] == alt["rates"][n] == GROUPS[group][n] / 10
                    assert alt["source"] in r["sources"] and alt["source"]["page"] == alt["page"]
                    assert alt["source"]["url"].endswith("#page=" + str(alt["page"]))
                    assert len(alt["description"]) == 2 and all(alt["description"])
                    cells += 1
    assert seen == set(db.ID_VISUAL["split"]) and cells == 594
    assert [s["rate_pct"] for s in detail("94054140", "2041-09-21")["splits"]] == [0, 3.5]
    on_two_pages = detail("38085919")
    assert on_two_pages["sources"][0]["page"] == 138
    assert [x["page"] for x in on_two_pages["splits"]] == [139, 139]
    assert "3223a" in on_two_pages["splits"][0]["description"][0]


def test_all_quota_routes_and_temporal_boundaries_preserve_unknown_allocations():
    for code, legal in db.ID_TERMS["lines"].items():
        trade = legal["group"] == 2
        for day in ("2023-09-01", "2024-12-31", "2025-01-01", "2032-12-31", "2033-01-01"):
            x = detail(code, day)
            pool = db.indonesia_quota(code, date.fromisoformat(day))
            assert x["quota_group"] == legal["group"] and x["serial"] == legal["serial"]
            assert x["period"] == pool["period"]
            assert x["allocation_confirmed"] is False and x["use_for_pricing"] is False
            assert "available_kg" not in x and "allocated_kg" not in x
            if trade:
                assert x["kind"] == "trade_quota" and x["phase"] == "first_come"
                assert "trade" in ids(x) and not pool["quota_removed"]
                assert 1 <= x["trade_serial"] <= 33
                assert not any(k.startswith("plastics") for k in ids(x))
            elif day < "2025":
                assert x["phase"] == "first_come" and "plastics_initial" in ids(x)
                assert "plastics_certificate" not in ids(x)
            elif day < "2033":
                assert x["phase"] == "certificate" and not pool["quota_removed"]
                assert {"plastics_certificate", "plastics_expiry", "plastics_sector"} <= ids(x)
            else:
                assert x["phase"] == "quota_removed" and pool["quota_removed"]
                assert "plastics_certificate" not in ids(x) and "removed" in ids(x)


def test_temporary_general_zero_distinct_from_trade_remedy_and_bottles():
    for code in ("39011012", "39011019", "39011099", "39021030", "39021090", "39023030"):
        assert "ordinary_zero" not in ids(detail(code, "2026-10-08"))
        for day in ("2026-10-09", "2027-04-08"):
            r = detail(code, day)
            assert {"ordinary_zero", "plastics_certificate"} <= ids(r)
            assert "anti_dumping" not in ids(r)
            assert "0%" in customs.guidance(r)[0]
        end = detail(code, "2027-04-09")
        assert "ordinary_zero" not in ids(end) and "ordinary_recheck" in ids(end)
    other = detail("39023090")
    assert "anti_dumping" in ids(other) and "ordinary_zero" not in ids(other)
    assert "SKVI" in customs.guidance(other)[0]
    assert "consultation" not in ids(detail("39023090", "2026-08-07"))
    assert "consultation" in ids(detail("39023090", "2026-08-08"))
    bottles = [r[0] for r in db._rows("ID") if r[0].startswith("392330") and r[-1] != "locator"]
    assert bottles
    for code in bottles:
        obj = detail(code)
        assert obj["kind"] == "ordinary" and "ordinary_zero" not in ids(obj)
        assert "anti_dumping" not in ids(obj)


def test_english_arabic_checks_and_immutable_sources():
    for code in ("39023090", "94054140", "57032990", "76101010", "39011099"):
        info = detail(code)
        assert {"origin", "filing", "certificate_of_origin", "declaration", "transit"} <= ids(info)
        by_id = {s["id"]:s for s in info["checks"]}
        assert "74" in by_id["declaration"]["summary"][0]
        assert "SPJM" in by_id["filing"]["summary"][1] and "SPPB" in by_id["filing"]["summary"][0]
        for check in info["checks"]:
            en, ar = check["summary"]
            assert en != ar and any("\u0600" <= x <= "\u06ff" for x in ar)
            assert check["sources"] and all(s in info["sources"] for s in check["sources"])
        assert len(customs.guidance(info)) == 2
    branch = detail("84798300")["splits"][0]
    branch["rates"][0] = -999
    branch["description"][0] = "changed"
    assert detail("84798300")["splits"][0]["rates"][0] == 4.3
    assert detail("84798300")["splits"][0]["description"][0] != "changed"
    assert customs.sector("22220")["sources"][0]["page"] == 21
    assert [s["page"] for s in customs.sector("13930")["sources"]] == [20, 21]
    assert customs.sector("2222") is None and customs.sector("39023090") is None


def test_builder_refuses_reassignment_of_shared_pools_or_silently_changed_cells(monkeypatch):
    data = json.loads((db.DATA / "id-allocations.json").read_bytes())
    controls = builder.allocation_checks(data)
    assert len(controls["trade"]) == 33 and len(controls["plastics"]) == 56
    pool = data["pools"][data["lines"]["57032100"]["pool"]]
    pool["kg"][0] += 1
    with pytest.raises(ValueError, match="linked quotas"):
        builder.allocation_checks(data)
    rows = [r for r in db._rows("ID") if r[-1] != "locator"]
    monkeypatch.setattr(builder, "readings", lambda *_: [])
    with pytest.raises(ValueError, match="alternatives"):
        builder.split_checks(db.DATA, rows)
