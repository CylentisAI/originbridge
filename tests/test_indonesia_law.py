"""Independent controls for PMK 26 classification and the IUAE illustration."""
from collections import Counter
from copy import deepcopy
from datetime import date
from decimal import Decimal, ROUND_FLOOR, ROUND_HALF_UP
from hashlib import sha256
from urllib.parse import urlsplit

import pytest

from cepa import indonesia_customs as customs, indonesia_law as law, national_data as db


def terms(code="33049990", day="2026-12-29"):
    return customs.detail(code, date.fromisoformat(day))


def evidence(code="33049990", day="2026-12-29"):
    return terms(code, day)["law"]


def bilingual(summary):
    en, ar = summary
    assert en and ar and en != ar
    assert any("\u0600" <= c <= "\u06ff" for c in ar)


def test_pins_scope_and_failed_closed_on_incompatible_editions(monkeypatch):
    assert sha256((db.DATA / law.REGISTER).read_bytes()).hexdigest() == law.PINS[law.REGISTER]
    registry = db.checked(law.REGISTER, law.PINS[law.REGISTER])
    assert len(registry) == 113
    assert {key for key in registry if key.startswith("chapter")} == {
        f"chapter{k:02}" for k in range(1, 98) if k != 77
    }
    for source in registry.values():
        parsed = urlsplit(source["url"])
        assert parsed.scheme == "https" and parsed.hostname in {
            "jdih.kemenkeu.go.id",
            "www.trade.gov.ae",
            "ekon.go.id",
            "www.beacukai.go.id",
            "repository.beacukai.go.id",
        }
        assert source["retrieved"] == "2026-12-29" and len(source["sha256"]) == 64
    readings = db.checked(law.DATA, law.PINS[law.DATA])
    assert readings["registry_sha256"] == law.PINS[law.REGISTER]
    assert readings["schedule_sha256"] == db.MANIFEST["markets"]["ID"]["sha256"]
    assert len(readings["hierarchy"]) == 16726
    assert len(readings["special"]) == 263
    original = db.checked

    def broken(name, expected):
        value = original(name, expected)
        if name == law.DATA:
            value["rows"][0][0] = "00000000"
        return value

    law._edition.cache_clear()
    monkeypatch.setattr(db, "checked", broken)
    with pytest.raises(RuntimeError, match="Unbound"):
        terms()
    monkeypatch.setattr(db, "checked", original)
    monkeypatch.setitem(db.MANIFEST["checks"], law.DATA, "0" * 64)
    with pytest.raises(RuntimeError, match="editions"):
        terms()
    law._edition.cache_clear()


def test_every_identifier_and_charge_reconciles_to_one_registered_series():
    statuses = Counter()
    units = Counter()
    rates = Counter()
    leads = 0
    for code, where, _, _, series, flag in db._rows("ID"):
        item = terms(code)
        if flag == "locator":
            leads += 1
            assert item is None and customs.label(code) is None
            continue
        info = item["law"]
        ordinary = info["ordinary"]
        assert item["label"] == customs.label(code) and item["label"]
        assert info["classification"]["path"][-1]["code"] == code
        filing = info["classification"]
        assert (filing["customs_match"] == "text") == (code >= "16")
        assert bool(filing["customs_page"]) == (code != "02109300")
        if code < "16" and code != "02109300":
            assert filing["customs_match"] in {"scan", "context"} and filing["customs_row"] >= 1
        assert all(node["en"] and node["id"] and node["pages"] for node in info["classification"]["path"])
        assert all(code.startswith(node["code"]) for node in info["classification"]["path"])
        assert not info["use_for_pricing"] and not item["use_for_pricing"]
        assert not info["origin_verified"] and ordinary["effective_pct_for_case"] is None
        co = info["comparison"]
        assert co["sources"][0]["page"] == where and co["conditional"]
        assert co["printed"] == (series[3] if series else None)
        statuses[co["status"]] += 1
        raw = ordinary["history"][0]["display"]
        if raw.startswith("Rp"):
            units[raw] += 1
            assert co["normal"] is None and co["status"] == "specific"
        else:
            rates[Decimal(raw[:-1].replace(",", "."))] += 1
        if co["available"]:
            assert flag not in ("quota", "split") and "MFN" not in series and not ordinary["alternatives"]
            assert ordinary["pct"] == co["normal"]
            expected = Decimal(ordinary["display"][:-1].replace(",", "."))
            assert co["normal"] == float(expected)
            actual = min(Decimal(series[3]), expected)
            assert co["lower"] == float(actual) and co["spread_pct"] == float(expected - actual)
        else:
            assert co["lower"] is None and co["spread_pct"] is None
    assert leads == 63
    assert statuses == {
        "conditional": 8168,
        "same_rate": 1719,
        "lower_ordinary": 3,
        "mfn_only": 999,
        "overlap": 380,
        "quota": 89,
        "specific": 30,
        "split": 26,
    }
    assert units == {
        "Rp. 450,-/kg": 14,
        "Rp. 790,-/kg": 4,
        "Rp. 550,-/kg": 2,
        "Rp. 14.000,-/liter": 4,
        "Rp. 21.450,-/menit": 6,
    }
    assert rates == {
        0: 1349,
        5: 5476,
        7.5: 138,
        10: 1825,
        12.5: 183,
        15: 866,
        17.5: 36,
        20: 403,
        22.5: 81,
        25: 383,
        30: 64,
        35: 2,
        40: 45,
        50: 473,
        90: 31,
        150: 29,
    }


def test_published_iu_condition_and_arabic_guidance_are_separate_from_a_claim():
    info = evidence()
    assert info["classification"]["edition"] == "2026-12-01"
    assert [p["code"] for p in info["classification"]["path"]] == ["3304", "", "330499", "33049990"]
    assert "skin" in info["classification"]["path"][0]["en"].lower()
    assert info["classification"]["path"][-1]["en"].endswith("Other")
    rule = info["general"]
    assert rule["status"] == "psr_unresolved" and rule["tolerance"] is None
    assert rule["basis"] == {"FOB": 40, "EXW": 35} and rule["digits"] == 4
    assert rule["source"]["page"] == 8
    assert {x["page"] for x in rule["sources"]} >= {8, 24, 25, 27, 32, 33}
    for text in [
        rule["summary"],
        *rule["assumptions"],
        info["classification"]["summary"],
        info["comparison"]["reason"],
    ]:
        bilingual(text)
    assert info["ordinary"]["source"]["page"] == 338
    assert info["comparison"]["sources"][0]["page"] == 128
    assert info["comparison"]["normal"] == 15 and info["comparison"]["preference"] == 6.4
    assert info["comparison"]["spread_pct"] == 8.6
    assert evidence("84818093")["ordinary"]["pct"] == 5
    assert evidence("72121094")["ordinary"]["pct"] == 12.5
    assert evidence("85121000")["classification"]["path"][-1]["id"].endswith("roda dua")
    assert evidence("33012930")["classification"]["translation_amendment"]
    assert "sereh wangi" in evidence("33012930")["classification"]["path"][-1]["id"]
    assert evidence("18069010")["comparison"]["spread_pct"] == 11.4
    info["classification"]["path"][0]["pages"].clear()
    info["ordinary"]["history"][0]["display"] = "1%"
    info["general"]["assumptions"][0][0] = "wrong"
    assert evidence()["classification"]["path"][0]["pages"]
    assert evidence()["ordinary"]["history"][0]["display"] == "15,00%"
    assert "4(3)" in evidence()["general"]["assumptions"][0][0]


@pytest.mark.parametrize(
    "code,before,after",
    [
        ("85176210", 7, 6),
        ("85176249", 7, 6),
        ("85176269", 4, 2),
    ],
)
def test_exact_telecom_change_while_preference_sequence_is_positive(code, before, after):
    left = evidence(code, "2025-09-14")
    right = evidence(code, "2025-09-15")
    assert left["ordinary"]["pct"] == 10 and left["ordinary"]["source"]["page"] == 573
    assert left["ordinary"]["until"] == "2025-09-14"
    assert right["ordinary"]["pct"] == 0 and right["ordinary"]["source"]["page"] == 223
    assert right["ordinary"]["from"] == "2025-09-15"
    assert left["comparison"]["preference"] == right["comparison"]["preference"] == before
    assert right["comparison"]["lower"] == 0 and right["comparison"]["status"] == "lower_ordinary"
    assert evidence(code)["comparison"]["preference"] == after
    assert customs.trial(terms(code), {"customs_value_aed": "100000"})["duty"]["difference_aed"] == 0


@pytest.mark.parametrize(
    "code,page,early", [("38229090", 142, 8), ("84041020", 316, 5.1), ("84191910", 330, 5.4)]
)
def test_no_negative_reduction_if_normal_is_lower_than_the_concession(code, page, early):
    result = terms(code, "2023-09-01")
    comp = result["law"]["comparison"]
    assert comp["normal"] == 5 and comp["preference"] == early and comp["lower"] == 5
    assert comp["available"] and comp["spread_pct"] == 0
    assert comp["status"] == "lower_ordinary" and comp["sources"][0]["page"] == page
    assert customs.trial(result, {"customs_value_aed": 100})["duty"]["difference_aed"] == 0
    assert evidence(code, "2025-01-01")["comparison"]["spread_pct"] > 0


def test_registration_boundaries_and_known_future_schedule():
    for day in ("2022-03-31", "2022-04-01", "2023-08-31", "2026-12-30", "2033-01-01"):
        doc = terms(day=day)
        fiscal = doc["law"]["ordinary"]
        assert not doc["law"]["comparison"]["available"] and not doc["law"]["general"]["available"]
        if day == "2022-04-01":
            assert fiscal["pct"] == 15 and fiscal["source"]["page"] == 338
        if day > "2026-12-29" or day < "2022-04-01":
            assert fiscal["pct"] is None and not fiscal["display"]
        if day == "2033-01-01":
            assert doc["law"]["comparison"]["preference"] == 0
        with pytest.raises(ValueError, match="registration date"):
            customs.trial(doc, {"customs_value_aed": 100})
    assert evidence(day="2023-09-01")["comparison"]["spread_pct"] == 2.1
    assert evidence(day="2023-12-31")["comparison"]["preference"] == 12.9
    assert evidence(day="2024-01-01")["comparison"]["preference"] == 10.7
    assert evidence(day="2026-12-29")["comparison"]["available"]


def test_vehicle_chapter_98_and_exception_overlap_not_granted():
    for tail in ("17", "18", "19", "97", "98", "99"):
        key = "870380" + tail
        assert not evidence(key, "2024-02-14")["ordinary"]["alternatives"]
        for day in ("2024-02-15", "2025-09-14", "2025-09-15", "2025-12-31"):
            info = evidence(key, day)
            (grant,) = info["ordinary"]["alternatives"]
            assert grant["pct"] == 0 and not grant["granted"] and grant["kind"] == "ev"
            assert not info["comparison"]["available"]
        assert not evidence(key, "2026-01-01")["ordinary"]["alternatives"]
    for k, j in [
        ("27111200", "98451000"),
        ("27111300", "98452000"),
        ("76101090", "98346000"),
        ("84818094", "98372500"),
        ("38229090", "98179000"),
    ]:
        assert not evidence(k, "2026-07-27")["ordinary"]["alternatives"]
        info = evidence(k, "2026-07-28")
        assert info["ordinary"]["alternatives"][0]["code"] == j
        assert not info["comparison"]["available"]
    assert evidence("27111200", "2027-01-28")["ordinary"]["alternatives"][0]["pct"] is None
    assert evidence("87060023")["ordinary"]["alternatives"][0]["code"] == "98018020"
    both = evidence("40169959")
    assert {v["code"] for v in both["ordinary"]["alternatives"]} == {"98112000", "98195000"}
    assert {v["id"] for v in both["ordinary"]["checks"]} == {"ship", "mro"}
    for alternative in both["ordinary"]["alternatives"]:
        assert not alternative["granted"] and alternative["sources"]
    for check in both["ordinary"]["checks"]:
        bilingual(check["summary"])
        assert all(ref in both["sources"] for ref in check["sources"])
    assert {v["code"] for v in evidence("84212960")["ordinary"]["alternatives"] if v["kind"] == "ship"} == {
        "98087530",
        "98087540",
        "98087550",
    }


def test_plastics_temporary_rate_does_not_release_quota_or_an_illustration():
    for code in ("39011012", "39011019", "39011099", "39021030", "39021090", "39023030"):
        assert evidence(code, "2026-10-08")["ordinary"]["pct"] > 0
        info = terms(code, "2026-10-09")
        duty = info["law"]["ordinary"]
        assert duty["pct"] == 0 and duty["status"] == "temporary_zero"
        assert duty["history"][-1]["recheck"] == "2027-04-09"
        assert not info["allocation_confirmed"]
        assert info["law"]["comparison"]["status"] == "quota"
        assert not info["law"]["comparison"]["available"]
        assert evidence(code, "2027-04-09")["ordinary"]["pct"] is None
    assert evidence("39023090")["ordinary"]["status"] != "temporary_zero"


@pytest.mark.parametrize(
    "code,reason",
    [
        ("76101010", "mfn_only"),
        ("10063099", "specific"),
        ("30041020", "split"),
        ("39011099", "quota"),
        ("40169959", "overlap"),
    ],
)
def test_no_duty_arithmetic_for_non_numeric_or_ambiguous_treatment(code, reason):
    t = terms(code)
    x = customs.trial(t, {"customs_value_aed": 1000, "basis": "FOB", "price_aed": 900, "vnm_aed": 100})
    assert x["content"]["within"] and x["duty"] is None and not x["origin_verified"]
    assert x["comparison"]["status"] == reason and not x["comparison"]["available"]
    bilingual(x["comparison"]["reason"])


def test_fob_exw_limits_are_evaluated_before_rounding():
    t = terms()
    for basis, required in [("FOB", 40), ("EXW", 35)]:
        for cents in (1, 10, 99, 100, 101, 9999, 10000, 10001, 127653023, 99999999999998):
            boundary = (100 - required) * cents // 100
            for observed in (boundary, boundary + 1):
                x = customs.trial(
                    t,
                    {
                        "basis": basis,
                        "price_aed": str(Decimal(cents) / 100),
                        "vnm_aed": str(Decimal(observed) / 100),
                        "all_shifted": False,
                    },
                )
                assert not x["origin_verified"] and x["illustration_only"] and not x["use_for_pricing"]
                assert x["shift"] == {"basis": "declared", "within": False, "digits": 4, "tolerance": None}
                assert x["duty"] is None
                check = x["content"]
                assert check["within"] is (observed <= boundary)
                assert check["limit_aed"] == boundary / 100
                assert check["room_aed"] == max(0, boundary - observed) / 100
                assert check["excess_aed"] == max(0, observed - boundary) / 100
                expected = (Decimal(cents - observed) * 100 / cents).quantize(
                    Decimal("0.0001"), rounding=ROUND_FLOOR
                )
                assert Decimal(check["displayed_pct"]) == expected
    assert customs.trial(t, {"all_shifted": True})["shift"]["within"]
    assert customs.trial(t, {"basis": "FOB", "price_aed": "10", "vnm_aed": 0})["shift"] is None


def test_declared_value_stays_separate_and_source_control_is_rechecked():
    t = terms()
    control = t["law"]["control"]
    x = customs.trial(t, {"edition": control, "customs_value_aed": 100000})
    bilingual(x["summary"])
    assert not x["origin_verified"] and not x["use_for_pricing"] and x["content"] is None
    assert x["duty"]["normal_aed"] == 15000 and x["duty"]["lower_aed"] == 6400
    assert x["duty"]["difference_aed"] == 8600 and x["duty"]["conditional"]
    bilingual(x["duty"]["summary"])
    t["law"]["comparison"]["normal"] = 99
    for val in ("0.01", "0.04", "1.50", "128.33", "196711.19"):
        x = customs.trial(
            t, {"basis": "FOB", "price_aed": 100000, "vnm_aed": 99800, "customs_value_aed": val}
        )
        assert not x["content"]["within"] and x["duty"]["conditional"]
        a, b = [
            (Decimal(val) * Decimal(rate)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            for rate in ("0.15", "0.064")
        ]
        assert x["duty"]["normal_aed"] == float(a)
        assert x["duty"]["lower_aed"] == float(b)
        assert x["duty"]["difference_aed"] == float(a - b)
    with pytest.raises(ValueError, match="changed"):
        customs.trial(t, {"customs_value_aed": 1000, "edition": "unrelated"})
    for bad in (None, {}, {"law": {}}, {**t, "code": "33049999"}, {**t, "date": "2025-10-19"}):
        with pytest.raises(ValueError):
            customs.trial(bad, {"customs_value_aed": 1000})


@pytest.mark.parametrize(
    "bad",
    [
        {},
        None,
        [],
        {"all_shifted": 1},
        {"all_shifted": "true"},
        {"price_aed": 100},
        {"basis": "CIF", "price_aed": 100, "vnm_aed": 90},
        {"basis": "FOB", "price_aed": 100, "vnm_aed": 101},
        {"basis": "EXW", "price_aed": True, "vnm_aed": 1},
        {"basis": "EXW", "price_aed": 1, "vnm_aed": None},
        {"customs_value_aed": 100, "failed_shift_aed": 0},
        {"customs_value_aed": 100, "approved": True},
        {"customs_value_aed": 100, "pct": 0},
        {"customs_value_aed": 0},
        {"customs_value_aed": float("inf")},
        {"customs_value_aed": float("nan")},
        {"customs_value_aed": "1e2"},
        {"customs_value_aed": -5},
        {"customs_value_aed": 1.005},
        {"customs_value_aed": "1000000000000"},
        {"customs_value_aed": False},
    ],
)
def test_rejects_rate_overrides_and_invalid_inputs_without_mutating_the_reading(bad):
    t = terms()
    snapshot = deepcopy(t)
    with pytest.raises(ValueError):
        customs.trial(t, bad)
    assert snapshot == t
