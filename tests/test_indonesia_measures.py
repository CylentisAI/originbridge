"""Dated legal controls for selected Indonesian safeguards on UAE goods."""
from collections import Counter
from datetime import date, timedelta
from hashlib import sha256
from urllib.parse import urlsplit

import pytest

from cepa import indonesia_customs as customs, indonesia_measures as safeguards, national_data as db


def rows(code, day="2026-12-29"):
    return customs.detail(code, date.fromisoformat(day))["law"]["ordinary"]["measures"]


def one(code, day="2026-12-29"):
    (value,) = rows(code, day)
    return value


def test_source_edition_and_signed_amendments_are_bound_to_the_ordinary_schedule(monkeypatch):
    raw = (db.DATA / safeguards.FILE).read_bytes()
    assert sha256(raw).hexdigest() == safeguards.DIGEST == customs.pins()[safeguards.FILE]
    data = db.checked(safeguards.FILE, safeguards.DIGEST)
    assert data["ordinary_sha256"] == customs.pins()["id-law-v1.json.gz"]
    assert data["direction"] == "AE to ID" and data["checked"] == "2026-12-29"
    assert len(data["orders"]) == 21 and len(data["sources"]) == 44
    assert len(data["tables"]) == 17 and sum(len(v) for v in data["tables"].values()) == 460
    urls = set()
    for src in safeguards.references():
        u = urlsplit(src["url"])
        assert u.scheme == "https" and u.hostname in {
            "jdih.kemenkeu.go.id",
            "peraturan.beacukai.go.id",
            "kppi.kemendag.go.id",
        }
        assert src["retrieved"] == "2026-12-29" and len(src["sha256"]) == 64
        urls.add(src["url"])
    assert len(urls) == 44
    for r in data["orders"].values():
        assert r["publication"] <= r["start"]
        assert r["publication_page"] <= data["sources"][r["document"]]["pages"][1]
        if r["ae_item"]:
            assert 1 <= r["ae_page"] <= data["sources"][r["document"]]["pages"][1]
        assert r["record"].endswith(".html") and r["document"].endswith(".pdf")
    saved = db.checked

    def mismatch(name, expected):
        x = saved(name, expected)
        if name == safeguards.FILE:
            x["ordinary_sha256"] = "0" * 64
        return x

    safeguards._edition.cache_clear()
    monkeypatch.setattr(db, "checked", mismatch)
    with pytest.raises(RuntimeError, match="Mismatched"):
        one("52081200")
    monkeypatch.setattr(db, "checked", saved)
    monkeypatch.setitem(db.MANIFEST["checks"], safeguards.FILE, "0" * 64)
    with pytest.raises(RuntimeError, match="editions"):
        customs.pins()
    safeguards._edition.cache_clear()


@pytest.mark.parametrize(
    "day,expected",
    [
        ("2023-09-01", {"active": 218, "future": 1}),
        ("2023-09-05", {"active": 219}),
        ("2024-11-11", {"active": 326}),
        ("2025-12-31", {"active": 222, "future": 16, "date_review": 2}),
        ("2026-05-21", {"active": 238, "future": 14, "date_review": 2}),
        ("2026-12-29", {"active": 237, "date_review": 2, "future": 2, "closed": 1}),
        ("2027-01-05", {"recheck": 231, "date_review": 2, "closed": 1}),
    ],
)
def test_all_distinct_codes_against_periods_held_and_expired(day, expected):
    today = date.fromisoformat(day)
    codes = safeguards._edition()[1]
    assert len(codes) == 373 and "33049990" not in codes
    issued = Counter()
    origins = Counter()
    for c in codes:
        matches = safeguards.detail(c, today)
        assert sum(m["state"] == "active" for m in matches) <= 1
        for m in matches:
            state = m["state"]
            issued[state] += 1
            assert m["published"] <= day
            assert m["effective_pct_for_case"] is None and m["granted"] is False
            assert m["sources"] and all(len(v["sha256"]) == 64 for v in m["sources"])
            en, ar = m["summary"]
            assert m["order"] in en and m["order"] in ar and any("\u0600" <= x <= "\u06ff" for x in ar)
            if state == "active":
                assert m["from"] <= day <= m["until"]
                origins[m["ae_treatment"]] += 1
                first = date.fromisoformat(m["from"])
                period = sum(first.replace(year=first.year + i) <= today for i in range(len(m["annual"])))
                assert m["period"] == period
                assert m["raw"] == m["annual"][period - 1]
                assert "No charge or exemption applied" in en
                if m["unit"] != "pct":
                    assert "IDR " in en
            else:
                assert m["period"] is None and m["raw"] is None
    assert issued == expected
    if day == "2026-12-29":
        assert origins == {"subject": 26, "all_countries": 8, "conditional_exception": 203}


def test_woven_cotton_is_subject_while_other_segments_are_conditional_even_on_the_same_order():
    item = one("52081200")
    assert item["order"] == "PMK 48/2024" and item["from"] == "2024-08-09" and item["until"] == "2027-08-08"
    assert item["annual"] == ["1.657", "1.599", "1.542"] and item["raw"] == "1.542" and item["unit"] == "m"
    assert item["segment"] == "A" and item["ae_item"] == 117 and item["ae_treatment"] == "subject"
    assert {3, 4, 5, 6, 15} <= {src["page"] for src in item["sources"]}
    assert one("52081200", "2025-08-08")["raw"] == "1.657"
    assert one("52081200", "2025-08-09")["raw"] == "1.599"
    assert one("52081200", "2026-08-08")["raw"] == "1.599"
    assert one("52081200", "2026-08-09")["raw"] == "1.542"
    assert one("52081200", "2027-08-08")["state"] == "recheck" and rows("52081200", "2027-08-09") == []
    branch = one("54071020")
    assert branch["ex"] and branch["segment"] == "B" and "unbleached" in branch["scope"][0]
    assert branch["ae_treatment"] == "conditional_exception" and branch["ae_item"] == 117
    assert one("55122900")["segment"] == "C"
    assert one("58043000")["unit"] == "kg" and one("58109200")["unit"] == "m"
    assert one("58109200")["segment"] == "D" and one("60012100")["segment"] == "E"
    assert one("52082100")["order"] == "PMK 98/2025" and one("52082100")["raw"] == "3.300"
    assert one("52091190")["annual"] == ["3.000", "2.800", "2.600"] == one("52122100")["annual"]


def test_apparel_exception_is_only_for_eight_headwear_and_neckwear_lines():
    assert one("61171010", "2023-11-11")["raw"] == "18.810,00"
    assert one("61171010", "2023-11-12")["raw"] == "17.870,00"
    assert one("62149090", "2024-11-11")["ae_treatment"] == "conditional_exception"
    assert rows("62149090", "2024-11-12") == []
    for c in ["62033300", "62033900"]:
        garment = one(c, "2024-11-11")
        assert garment["serial"] == 77 and garment["unit"] == "piece" and garment["ae_item"] == 115
        assert garment["ae_treatment"] == "subject" and garment["raw"] == "56.858,00"
        assert any("38/2022" in s["title"] and s["page"] == 9 for s in garment["sources"])
        assert any("142/2021" in s["title"] and s["page"] == 7 for s in garment["sources"])
    assert one("62034210", "2023-11-11")["raw"] == "55.575,00"


def test_renewal_changes_country_treatment_with_no_double_charge():
    prior, future = rows("63031200", "2026-05-21")
    assert prior["order"] == "PMK 45/2023" and prior["period"] == 3 and prior["raw"] == "10.473,00"
    assert prior["ae_item"] == 114 and prior["ae_treatment"] == "conditional_exception"
    assert future["state"] == "future" and future["published"] == "2026-05-21" and future["raw"] is None
    current = one("63031200", "2026-05-22")
    assert current["order"] == "PMK 36/2026" and current["from"] == "2026-05-22"
    assert current["ae_treatment"] == "all_countries" and current["ae_item"] is None
    assert current["annual"] == ["9.841", "9.248"] and "IDR 9,841/kg" in current["summary"][0]
    assert one("55092200", "2026-05-20")["raw"] == "340,00"
    assert one("55092200", "2026-05-22")["ae_item"] == 117 and one("55092200")["raw"] == "324"
    assert one("52041110", "2026-10-29")["raw"] == "7.500"
    assert one("52041110", "2026-10-30")["raw"] == "7.388"


def test_calendar_exceptions_and_ex_scope_do_not_supply_an_actual_charge():
    assert rows("68061000", "2025-02-09") == []
    for code in ("68061000", "68069000"):
        wool = one(code)
        assert wool["state"] == "date_review" and wool["date_disputed"] and wool["ex"]
        assert wool["period"] is None and wool["raw"] is None and wool["from"] == "2025-02-22"
        assert any(urlsplit(s["url"]).hostname == "peraturan.beacukai.go.id" for s in wool["sources"])
    assert rows("39219070", "2026-12-28") == []
    for code in ("39219070", "39269099"):
        tarpaulin = one(code)
        assert tarpaulin["published"] == "2026-12-29" and tarpaulin["from"] == "2027-01-05"
        assert tarpaulin["state"] == "future" and tarpaulin["ex"] and tarpaulin["ae_item"] == 117
        assert tarpaulin["raw"] is None and tarpaulin["annual"] == ["13.400", "12.391", "11.458"]
        assert one(code, "2027-01-05")["state"] == "recheck"
    assert "eyelets" in one("39269099")["scope"][0] and "sheets" in one("39219070")["scope"][0]
    eve = one("84189910", "2026-09-04")
    assert eve["unit"] == "pct" and eve["raw"] == "9,5" and eve["ex"]
    after = one("84189910", "2026-09-05")
    assert after["state"] == "closed" and after["raw"] is None
    assert any(urlsplit(s["url"]).hostname == "kppi.kemendag.go.id" for s in after["sources"])


def test_quota_balance_and_safeguard_proof_are_independent():
    for code, unit in [("39031110", "kg"), ("57032100", "m2")]:
        t = customs.detail(code, date(2026, 12, 29))
        assert t["kind"].endswith("_quota") and t["allocation_confirmed"] is False
        assert t["law"]["ordinary"]["measures"][0]["unit"] == unit
        trial = customs.trial(t, {"customs_value_aed": 100000, "all_shifted": True})
        assert trial["duty"] is None and trial["comparison"]["status"] == "quota"
        assert trial["measures"][0]["granted"] is False and trial["effective_pct_for_case"] is None
    assert one("57032100", "2023-09-04")["ae_item"] == 116
    assert one("57032100", "2023-09-05")["ae_item"] == 115
    assert one("57032100", "2024-02-16")["raw"] == "78.027,00"
    assert rows("57032100", "2024-02-17") == []
    assert one("57032100", "2024-08-20")["raw"] == "74.461"
    assert one("39031110", "2024-12-23")["unit"] == "tonne" and rows("39031110", "2024-12-24") == []
    assert one("39031110")["raw"] == "2.328,473" and "IDR 2,328.473/kg" in one("39031110")["summary"][0]
    assert one("48132032", "2023-11-29")["raw"] == "3.961.950"
    assert rows("48132032", "2023-11-30") == []
    assert one("48132032")["ex"] and one("48132032")["raw"] == "3.847.800"
    assert not one("48132021")["ex"]


def test_remedies_never_modify_the_ordinary_charge_and_cannot_be_approved_by_trial():
    t = customs.detail("63031200", date(2026, 5, 22))
    law = t["law"]
    co = law["comparison"]
    normal, lower = co["normal"], co["lower"]
    assert co["available"] and co["basic_only"] and co["safeguards_included"] is False
    assert "safeguard" in co["reason"][0] and "الحماية" in co["reason"][1]
    check = next(k for k in law["ordinary"]["checks"] if k["id"] == "safeguard")
    assert all(src in law["sources"] for src in check["sources"])
    assert law["ordinary"]["measures"][0]["summary"] == check["summary"]
    law["ordinary"]["measures"][0].update(raw="0", annual=[], granted=True)
    result = customs.trial(t, {"customs_value_aed": 10000})
    assert result["duty"]["normal_aed"] == 100 * normal and result["duty"]["lower_aed"] == 100 * lower
    assert result["duty"]["basic_only"] and not result["duty"]["safeguards_included"]
    assert result["measures"][0]["raw"] == "9.841" and not result["measures"][0]["granted"]
    assert not result["origin_verified"] and not result["use_for_pricing"]
    for field in ("safeguard_aed", "ae_exception", "quantity", "effective_pct_for_case"):
        with pytest.raises(ValueError):
            customs.trial(t, {"customs_value_aed": 10000, field: 0})


def test_period_turns_for_every_printed_intersection():
    data = db.checked(safeguards.FILE, safeguards.DIGEST)
    for n, batch in data["tables"].items():
        order = data["orders"][n]
        start = date.fromisoformat(order["start"])
        for key, row in batch.items():
            for year, amount in enumerate(row[-1]):
                anniversary = start.replace(year=start.year + year)
                for offset in (0, -1):
                    day = anniversary + timedelta(days=offset)
                    if not date(2023, 9, 1) <= day <= date(2026, 12, 29):
                        continue
                    active = [
                        x
                        for x in safeguards.detail(key, day)
                        if x["state"] == "active" and x["order"].startswith(f"PMK {n}/")
                    ]
                    if n == "8" or year + offset < 0:
                        assert not active
                        continue
                    (item,) = active
                    assert item["period"] == year + offset + 1
                    assert item["raw"] == (amount if not offset else row[-1][year - 1])
