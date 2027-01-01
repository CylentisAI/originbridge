"""Independent controls for Indian time-limited reductions.

The serial-to-item matrix was checked against the English Gazette pages
and national descriptions. Units here are scenario AED, not an Indian
entry assessment. These tests use packaged evidence only.
"""
from collections import Counter
from copy import deepcopy
from datetime import date
from hashlib import sha256
import json

import pytest

from cepa import import_duty as duty, national
from cepa.engine import evaluate_shipment
from cepa.models import ShipmentInput
from test_independent_in_ordinary import scenario


# Gazette 271497, pp. 3–5. The second column can contain headings, groups,
# tariff items and overlaps. Restrict each using the third column.
SERIALS = (
    "28141000",
    "29023000",
    "29025000",
    "29031200",
    "29032100",
    "29051100",
    "29051220",
    "29053100",
    "29071110",
    "29152100",
    "29153200",
    "29173600",
    "29212100",
    "29221110 29221190 29221200",
    "29291020",
    "31023000",
    "38170011",
    "39011010 39011020 39011090 39012000 39013000 39014010 39014090 39019000",
    "39021000 39023000 39029000",
    "39031100 39031910 39031990",
    "39032000",
    "39033000",
    "39041010 39041020 39041090",
    "39046100",
    "39051210 39051220 39051290 39051910 39051920 39051990",
    "39053000",
    "39061010 39061090",
    "39071000",
    "39072910 39072990",
    "39072990",
    "39073010",
    "39074000",
    "39075000",
    "39076110 39076930",
    "39079120",
    "39079150",
    "29121100 39091010 39092010 39094020",
    "39095000",
    "39119090",
    "40021100 40021910 40021920 40021930 40021990 40022000",
)
REVIEW = set(
    "29173600 29212100 29221190 29221200 39023000 39029000 39071000 39072910 "
    "39072990 39076110 39076930 39079120 39119090 40021100 40021930 40021990".split()
)
PETROLEUM = set(" ".join(SERIALS).split())
OILS = set("15071000 15079010 15111000 15119010 15119020 15119030 15119090 15121110 15121910".split())
INTERRUPTED = {"31023000", "39041010", "39041020", "39041090", "39046100"}


def record(code, day):
    return national.reading("UAE-IN", code, date.fromisoformat(day), value=10000)


def digest(obj):
    string = json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n"
    return sha256(string.encode()).hexdigest()


def test_prior_transfer_records_are_fully_preserved_outside_the_waiver():
    pack = duty.pack("IN")
    assert digest(pack["ordinary"]) == "e4a464e3282241226de84217cbc7991f1a43c6eb4fbbc65c1558814499f35375"
    previous = deepcopy(pack["ordinary_history"]["lines"])
    for code in PETROLEUM | OILS | {"28419010", "28419090"}:
        if code in INTERRUPTED:
            first, temporary = previous[code]
            assert first["end"] == temporary["start"] == "2026-04-02"
            assert temporary["end"] == "2026-07-16"
            assert pack["ordinary"]["lines"][code]["start"] == "2026-05-01"
            previous[code] = [dict(first, end="2026-05-01")]
        else:
            del previous[code]
    # Exact byte comparison against all earlier rows, including the five
    # transferred terms rejoined across the separately evidenced override.
    assert len(previous) == 176 and sum(map(len, previous.values())) == 214
    assert digest(previous) == "4ecec8bc7bab011040f522bea1aa77842311d37d4b153e4c7d7766e1a469ae5b"


def test_exact_temporary_coverage_with_independent_boundaries_and_sources():
    h = duty.pack("IN")["ordinary_history"]
    matches = {
        k: v for k, records in h["lines"].items() for v in records if v["source"] == "gazette-271497.pdf"
    }
    assert len(SERIALS) == 40 and len(matches) == 70
    assert set(matches) == PETROLEUM
    assert Counter(x["category"] for x in matches.values()) == {"confirmed_applied": 54, "conditional": 16}
    for code, period in matches.items():
        expected = [i for i, items in enumerate(SERIALS, 1) if code in items.split()]
        assert period["locator"].split(" · ")[1] == ", ".join(map(str, expected))
        assert period["page"] == (3 if expected[0] < 4 else 4 if expected[0] < 30 else 5)
        assert not period["waiver"]  # These instruments do not waive SWS.
        assert period["standard_text"] == "Nil"
        assert period["general_pct"] == (None if code in REVIEW else 0)
        for day in (
            "2026-04-01",
            "2026-04-02",
            "2026-04-30",
            "2026-05-01",
            "2026-06-30",
            "2026-07-01",
            "2026-07-15",
            "2026-07-16",
        ):
            active = "2026-04-02" <= day <= "2026-07-15"
            note = duty.india(code, date.fromisoformat(day), None, None)
            references = {r["url"].rsplit("/", 1)[-1] for r in note["sources"]}
            assert ("273940.pdf#page=2" in references) == active
            assert ("271497.pdf#page=5" in references) == active
            if active:
                assert f"271497.pdf#page={period['page']}" in references
                assert note["ordinary"]["locator"] == period["locator"]
                assert note["ordinary"]["through_exclusive"] == "2026-07-16"
                assert note["general_verified"] is (code not in REVIEW)
                assert note["comparison_pct"] == period["general_pct"]
                assert ("271497.pdf#page=6" in references) == (code == "31023000")
                assert ("273940.pdf#page=3" in references) == (code == "31023000")
                n = record(code, day)
                if code in REVIEW:
                    assert n["comparison"] is None
                if n["comparison"]:
                    assert n["comparison"]["relief_aed"] == 0


@pytest.mark.parametrize(
    "day,relief",
    [
        ("2026-04-01", 24375),
        ("2026-04-02", 0),
        ("2026-04-30", 0),
        ("2026-05-01", 0),
        ("2026-06-30", 0),
        ("2026-07-01", 0),
        ("2026-07-15", 0),
        ("2026-07-16", 24375),
    ],
)
def test_ptfe_scenario_will_not_recommend_spending_more_to_pay_more_duty(day, relief):
    n = record("39046100", day)
    assert n["preference_pct"] == 3.75 and n["annex_base_pct"] == 7.5
    assert n["base_pct"] == (7.5 if relief else 0)
    assert n["comparison"]["difference_aed"] == (375 if relief else -375)
    assert n["comparison"]["relief_aed"] == (375 if relief else 0)
    bill = scenario("IN", "39046100")
    bill.update(assessment_date=day, expected_shipment_date=day)
    v = evaluate_shipment(ShipmentInput.model_validate(bill))
    assert v.economics["comparison_basis"] == "dated"
    assert v.duty_at_stake_per_shipment_aed == v.economics["buyer_gross_aed"] == relief
    assert bool(v.swap_plans) == bool(relief)


def test_item_and_description_limits_do_not_grant_a_quota_or_cover_an_entire_heading():
    day = "2026-05-21"
    for code in ("39041010", "39041020", "39041090"):
        n = record(code, day)
        assert n["comparison"] is None and n["state"] == "quota"
        assert n["import_duty"]["comparison_pct"] == 0
    for code in ("39042100", "39042200", "39049090"):
        assert record(code, day)["import_duty"]["comparison_pct"] == 7.5
    for code in ("39076110", "39076930"):
        for d in ("2026-04-01", day, "2026-07-16"):
            n = record(code, d)
            assert n["comparison"] is None and n["import_duty"]["category"] == "conditional"
            assert ("12/2026" in n["import_duty"]["ordinary"]["locator"]) == (d == day)
    for code in ("39076190", "39076990", "40023100", "40025900"):
        assert not any("271497.pdf" in r["url"] for r in record(code, day)["import_duty"]["sources"])
    assert record("40022000", day)["base_pct"] == 0
    assert record("40021100", day)["comparison"] is None
    assert record("40023100", day)["comparison_basis"] == "historical"
    assert record("31023000", day)["import_duty"]["category"] == "levy"
    assert record("31023000", day)["comparison"] is None


@pytest.mark.parametrize(
    "code,before,after,delta",
    [
        ("15071000", 10, 5, None),
        ("15079010", 32.5, 27.5, 2250),
        ("15111000", 10, 5, None),
        ("15119010", 32.5, 27.5, 2250),
        ("15119020", 32.5, 27.5, 2250),
        ("15119030", None, None, None),
        ("15119090", None, None, None),
        ("15121110", 10, 0, None),
        ("15121910", 32.5, 22.5, 2250),
    ],
)
def test_oil_waivers_retain_the_stearin_carve_out_and_all_other_comparison_limits(
    code, before, after, delta
):
    assert "ordinary" not in record(code, "2025-10-31")["import_duty"]
    for day, expected in (
        ("2025-11-01", before),
        ("2026-09-23", before),
        ("2026-09-24", after),
        ("2026-12-29", after),
    ):
        n = record(code, day)
        note = n["import_duty"]
        assert note["comparison_pct"] == expected
        assert any(x["url"].endswith("/276439.pdf#page=3") for x in note["sources"])
        if code in {"15119030", "15119090"}:
            assert "7.5%" in note["ordinary"]["standard_text"] and "20%" in note["issue"]
        if delta is None:
            assert n["comparison"] is None
        elif day >= "2026-09-24":
            assert n["comparison"]["difference_aed"] == delta


def test_oxometallic_salt_classification_change_has_no_automatic_annex_match():
    assert record("28419000", "2026-04-30")["state"] == "conditions"
    for day in ("2026-05-01", "2026-05-19", "2026-12-29"):
        assert record("28419000", day)["state"] == "withdrawn"
        for code in ("28419010", "28419090"):
            n = record(code, day)
            assert n["state"] == "gazette" and n["comparison"] is None
            note = n["import_duty"]
            if code.endswith("10"):
                assert note["comparison_pct"] == 2.5
            else:
                assert note["comparison_pct"] is None
                assert "solar glass" in note["ordinary"]["reason"]
                assert any(r["url"].endswith("272715.pdf#page=2") for r in note["sources"])
