"""Direction, strings, independent cent mathematics, exclusions and filing notices."""
from collections import Counter
from datetime import date
from decimal import Decimal
from fractions import Fraction
import gzip
import hashlib

import pytest

from cepa import costa_rica as cr, national, national_data as data, market_chat
from test_product_operations import room, state, talk  # noqa: F401


def read(k, on="2026-12-29"):
    return national.reading("UAE-CR", k, date.fromisoformat(on), value=100000)


def test_pins_and_denominators():
    for key, digest in cr.PINS.items():
        blob = (data.DATA / key).read_bytes()
        assert (
            hashlib.sha256(gzip.decompress(blob) if key.endswith(".gz") else blob).hexdigest()
            == digest
            == data.partner_pins("CR")[key]
        )
    assert len(cr.references()) == 25
    assert len(data.CHECKS["CR"]) == 45
    pack = cr._book()
    assert len(pack["rules"]) == 54
    assert Counter(len(x["rules"]) for x in pack["treaty"].values()) == {0: 4443, 1: 3087, 2: 1}
    assert Counter(len(x) for x in pack["tica"].values()) == {1: 11333, 2: 2}
    assert sum(len(x) for x in pack["families"].values()) == 11390
    assert Counter(x["action"] for x in pack["changes"].values()) == {"I": 44, "S": 47, "M": 1, None: 1}
    assert len(pack["technical"]) == 59
    assert sum(len(x) for x in pack["technical"].values()) == 60
    assert pack["treaty"]["1006109000"]["base"] == "4.5"
    assert all(z["url"].startswith("https://") and len(z["sha256"]) == 64 for z in cr.references())


def test_all_7531_treaty_lines_and_controls():
    status = Counter()
    for code, p, base, cat, _, flag in data._rows("CR"):
        out = read(code)
        item = out["costa_rica"]
        assert item["treaty"]["page"] == p <= 199
        assert item["treaty_code"] == code and not item["filing"] and not item["pair"]
        assert out["line_verified"] and item["cross_checked"] and not out["eligibility_determined"]
        assert out["control_checked"] == ((code, p) in data.CHECKS["CR"])
        status[out["state"]] += 1
        if flag:
            assert code == "2106909900" and out["state"] == "split" and out["preference_pct"] is None
            continue
        assert item["treaty"]["base"] == base and item["treaty"]["category"] == cat
        if out["state"] == "comparison":
            stages = 1 if cat == "A" else int(cat[1:])
            tenths = Fraction(base) * max(0, stages - 2) * 10 // stages
            assert Decimal(str(out["preference_pct"])) * 10 == tenths
            assert out["comparison"]["preference_aed"] == tenths * 100
            assert "general" not in out["comparison"]
        else:
            assert not out["comparison"]
    assert status == {"comparison": 6457, "conditions": 935, "excluded": 138, "split": 1}


def test_every_customs_change_keeps_its_own_authority():
    status = Counter()
    for key, change in cr._book()["changes"].items():
        out = read(key)
        status[out["state"]] += 1
        f = out["costa_rica"]["filing"]
        assert not f["history_is_current"]
        assert f["change"]["action"] == change["action"] and out["page"] == change["page"]
        assert out["source_sha256"] == cr.SOURCES[change["file"]]["sha256"]
        if out["state"] == "comparison":
            amount = out["comparison"]
            assert out["comparison_basis"] == "notice" and amount["difference_aed"] is None
            assert change["action"] in ("I", "M") and change["dai"] is not None
            assert amount["general"]["difference_aed"] == 1000 * (
                int(change["dai"]) + int(change["levy"]) - int(change["uae"])
            )
            assert not amount["general"]["includes_other_charges"]
        else:
            assert out["comparison"] is out["preference_pct"] is None
    assert status == {
        "withdrawn": 42,
        "gazette": 20,
        "comparison": 18,
        "period_review": 10,
        "source_warning": 2,
        "conditions": 1,
    }


@pytest.mark.parametrize(
    "code,on,expected",
    [
        ("3304100000", "2025-03-31", None),
        ("3304100000", "2025-04-01", 12),
        ("3304100000", "2025-12-31", 12),
        ("3304100000", "2026-01-01", 9),
        ("3304100000", "2027-01-01", 6),
        ("3304100000", "2029-01-01", 0),
        ("7610100000", "2029-01-01", None),
        ("330499000030", "2026-03-10", None),
        ("330499000030", "2026-03-11", 0),
        ("330499000030", "2026-12-30", None),
        ("380869000099", "2026-09-23", None),
        ("380869000099", "2026-09-24", 0),
    ],
)
def test_cuts_and_business_days(code, on, expected):
    assert read(code, on)["preference_pct"] == expected


@pytest.mark.parametrize(
    "code,expected",
    [
        ("330499", "classification"),
        ("330499000011", "unknown"),
        ("2106909900", "split"),
        ("210690990070", "conditions"),
        ("330499000090", "gazette"),
        ("330499000010", "gazette"),
        ("293333000000", "source_warning"),
        ("900659100000", "source_warning"),
        ("290362000010", "source_warning"),
        ("380859320010", "source_warning"),
        ("280430000000", "gazette"),
        ("1701990000", "excluded"),
        ("0904111000", "conditions"),
    ],
)
def test_no_padding_or_implicit_zero(code, expected):
    out = read(code)
    assert out["state"] == expected
    assert out["base_pct"] is out["preference_pct"] is out["comparison"] is None
    assert "origin_terms" not in national.explore("UAE-CR", code, "2026-12-29")


def test_tax_components_and_cardinalities():
    line = read("380869000091")
    assert line["costa_rica"]["treaty"]["base"] == "6"
    assert line["general_pct"] == 1 and line["comparison"]["general"]["difference_aed"] == 1000
    sun = read("330499000030")["costa_rica"]
    assert sun["filing"]["change"]["vat"] == "1"
    assert sun["pair"]["normal"] == 15 and sun["declaration"] == {
        "C13": "0017",
        "C14": "22",
        "C15": "784",
        "G5": ["0432", "0433"],
        "select": 1,
    }
    assert not read("280430000000")["costa_rica"]["filing"]["change"]["dai"]
    assert read("380899300000")["costa_rica"]["filing"]["technical"][1]["note"] == "Incluir NT 0267"
    assert read("210690990070")["costa_rica"]["psr"]["except_from"] == ["17"]


def test_timed_controls_are_separate_from_eligibility():
    k = "950510000010"
    for day, controlled in (
        ("2026-07-26", "listed"),
        ("2026-07-27", "suspended"),
        ("2026-12-31", "suspended"),
        ("2027-01-01", "restored"),
    ):
        assert read(k, day)["costa_rica"]["technical_status"] == controlled
    d = "2027-01-01"
    assert read("090121000040")["state"] == "period_review"
    assert read("090121000040", d)["state"] == "withdrawn"
    assert read("090121000041", d)["costa_rica"]["filing"]["state"] == "introduced"
    assert read("090121000041", d)["trace_required"] and read("090121000041", d)["comparison"] is None
    answer = market_chat.query("Tariff CR 090121000040 on " + d, None)
    assert "090121000041" in answer[1][0] and "090121000049" in answer[1][1]


def test_reference_results_cannot_mutate_the_store():
    x = read("330499000030")["costa_rica"]
    x["filing"]["change"]["dai"] = "500"
    x["treaty"]["label"] = "changed"
    x["sources"].clear()
    y = read("330499000030")["costa_rica"]
    assert y["filing"]["change"]["dai"] == "14" and y["treaty"]["label"] != "changed" and y["sources"]


def test_follow_up_request_is_scoped_read_only(room):  # noqa: F811 - pytest fixture
    before = state(room)
    a = talk(room, "Market CR 3304990000 2026-12-29")["messages"][-1]
    assert a["read_only"] and "12-digit" in a["en"]
    b = talk(room, "3304.99.00.00.30")["messages"][-1]
    assert b["read_only"] and "6946" in b["en"] and "15٪" in b["ar"]
    assert any(r["url"].endswith("0279-2026.pdf#page=5") for r in b["sources"])
    assert state(room)["case"] == before["case"]
