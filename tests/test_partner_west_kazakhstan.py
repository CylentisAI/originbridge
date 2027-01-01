"""Kazakhstan is the importing member. CET expiry must follow the entry day."""
from copy import deepcopy
from datetime import date, timedelta

import pytest

from cepa import market_shipment, national, partner_projection, partner_screen
from cepa.engine import evaluate_shipment
from cepa.models import ShipmentInput


def at(code, day):
    return national.reading("UAE-EAEU", code, date.fromisoformat(day), value=112000)


@pytest.mark.parametrize("codes,note,page,last,normal,preference", [
    ("0801110000", 97, 6, "2027-07-31", 0, 0),
    ("2007995004 2007995005", 103, 6, "2027-06-30", 0, 0),
    ("2710124110 2710124120 2710124130 2710124190 2710124500 "
     "2710124900 2710125100 2710125900 2710192100", 128, 8, "2027-06-30", 0, 0),
    ("6506101000 8476810000", 806, 8, "2027-09-30", 15, 7.5),
    ("9006300000", 804, 8, "2027-09-30", 5, 0),
])
def test_inclusive_cet_expiry_stops_the_comparison_only(codes, note, page, last, normal, preference):
    after = (date.fromisoformat(last) + timedelta(days=1)).isoformat()
    for code in codes.split():
        for day in ("2027-01-11", last, after, "2027-12-31"):
            case = at(code, day)
            expired = day > last
            projected = case["shipment_outlook"]
            assert projected["edition"] == partner_projection.edition("EAEU") != partner_projection.VERSION
            assert case["shipment_policy"] == partner_screen.policy_digest("EAEU")
            assert projected["cet_window"] == dict(number=note, through=last, expired=expired)
            ref = case["eaeu"]["statutory"]["note"]["source"]
            assert ref["page"] == page and ref["url"] in [s["url"] for s in projected["sources"]]
            assert all(last in line and f"{note}C" in line for line in case["shipment_notice"])
            assert case["origin_test_supported"] and projected["recheck_required"]
            assert case["shipment_scope"] == ("origin_only" if expired else "forecast")
            assert case["shipment_ordinary_pct"] == projected["comparison_pct"] == (None if expired else normal)
            assert case["shipment_preference_pct"] == projected["preference_pct"] == (None if expired else preference)


def test_changed_or_missing_note_and_election_cannot_supply_an_ordinary_rate():
    previous = at("6506101000", "2026-12-29")["eaeu"]
    current = at("6506101000", "2027-01-11")["eaeu"]
    assert not previous.get("wto") and previous["statutory"]["note"]["applied"]
    for patch in ({"end": "2027-12-31"}, {"temporary_term": "10"}, {"source": {}}, {"scope": "past"}):
        changed = deepcopy(current)
        changed["statutory"]["note"].update(patch)
        assert partner_projection._kazakh_ordinary(previous, changed, 15, "2027-01-11") == (None, None)
    assert partner_projection._kazakh_ordinary(previous, current, 10, "2027-01-11") == (None, None)
    assert partner_projection._kazakh_ordinary(previous, {**current, "wto": {"note": 1}}, 15, "2027-01-11") == (None, None)
    for patch in ({"end": ""}, {"start": None}, {"start": "2027-01-01"}, {"end": "2026-12-28"}):
        old, new = deepcopy(previous), deepcopy(current)
        for item in (old, new):
            item["statutory"]["note"].update(patch)
        assert partner_projection._kazakh_ordinary(old, new, 15, "2027-01-11") == (None, None)
    assert at("3304990000", "2027-01-11")["shipment_ordinary_pct"] is None
    assert at("4819300001", "2027-01-11")["shipment_ordinary_pct"] == 10


def test_longer_running_temporary_zeroes_remain_in_scope_at_horizon():
    for code in ("2007995007", "2616100000", "2616900000", "3823700000", "7106100000", "7108110000"):
        r = at(code, "2027-12-31")
        assert r["shipment_scope"] == "forecast" and r["shipment_ordinary_pct"] == 0
        assert not r["shipment_outlook"]["cet_window"]["expired"]
        assert r["shipment_outlook"]["cet_window"]["through"] >= "2027-12-31"


@pytest.mark.parametrize("entry,amount", [("2027-09-30", 8400), ("2027-10-01", None)])
def test_helmet_shipment_keeps_origin_but_stops_pricing_at_entry(entry, amount):
    data = market_shipment.example("UAE-EAEU").model_dump()
    data.update(product_name="Protective plastic helmets", product_hs_code="6506101000",
                assessment_date="2027-09-23", expected_shipment_date="2027-09-28", expected_import_date=entry)
    data["bom_lines"][0].update(hs_code="390120", description="High-density polyethylene")
    case = evaluate_shipment(ShipmentInput.model_validate(data))
    assert case.status == "QUALIFIES" and case.duty_at_stake_per_shipment_aed == amount
    assert case.economics["available"] is (amount is not None)
    if amount is None:
        assert case.economics["preference_aed"] is case.economics["comparison_aed"] is None
        assert "806C" in case.economics["reason"] and "2027-09-30" in case.economics["reason"]
