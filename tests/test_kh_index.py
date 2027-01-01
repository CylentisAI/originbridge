"""Individual transcriptions remain distinct from a legal and commercial assessment."""
from datetime import date
from collections import Counter

import pytest

from cepa import national, national_data as data

DAY = date(2026, 12, 29)


def details(code):
    return national.explore("UAE-KH", code, DAY.isoformat(), value=10000)


def test_first_print_run_all_annual_cells_and_printed_serials():
    rows = data._rows("KH")
    assert len(rows) == len({r[0] for r in rows}) == 11414
    assert {r[1] for r in rows} == set(range(18, 688))
    assert all(len(r[4]) == 15 and all(r[4]) for r in rows)
    assert sum(len(r[4]) for r in rows) == 171210
    assert Counter(r[3] for r in rows) == {
        "A0": 8137,
        "A5": 451,
        "A10": 1096,
        "A15": 772,
        "EX": 957,
        "": 1,
    }
    assert Counter(r[5] for r in rows) == {"scan": 11373, "unit": 14, "stage_unclear": 1, "checked_scan": 26}
    for k, r in enumerate(rows, 1):
        assert data.cambodia_serial(r[0]) == k
    with pytest.raises(ValueError):
        data.cambodia_serial("180631")
    assert details("180631")["national"]["state"] == "classification"


@pytest.mark.parametrize(
    "serial,code,category,page,first,flag,state",
    [
        (1451, "18063100", "EX", 93, "EX", "checked_scan", "excluded"),
        (1982, "27101211", "EX", 122, "EX", "unit", "conditions"),
        (2013, "27101971", "EX", 124, "EX", "unit", "conditions"),
        (5061, "55152100", "A0", 302, "0.00", "scan", "unchecked"),
        (5062, "55152200", "A0", 302, "0.00", "scan", "unchecked"),
        (6504, "72159091", "A15", 378, "6.53", "scan", "unchecked"),
        (7233, "82078000", "", 418, "0.00", "stage_unclear", "stage_review"),
        (8176, "84538010", "A10", 473, "0.00", "scan", "unchecked"),
        (8177, "84538020", "A10", 473, "0.00", "scan", "unchecked"),
        (8178, "84539000", "A10", 473, "0.00", "scan", "unchecked"),
        (11414, "97069000", "A0", 687, "0.00", "scan", "unchecked"),
    ],
)
def test_mixed_terms_missing_category_and_zeroes_in_the_printed_cells(
    serial, code, category, page, first, flag, state
):
    answer = details(code)
    row = answer["results"][0]
    entry = answer["national"]
    assert entry["exact"] and entry["original_state"] == state
    assert entry["serial"] == row["serial"] == serial
    assert row["source_url"].endswith(f"#page={page}")
    assert row["raw_category"] == entry["raw_category"] == category
    assert row["category"] == entry["category"] == (category or "A0")
    assert row["periods"][0] == first and row["flag"] == flag
    dated = {5061: 7, 5062: 7, 7233: 7, 8176: 0, 8177: 0, 8178: 0}
    if serial in dated:
        assert entry["state"] == "comparison"
        assert entry["preference_pct"] == 0 and entry["base_pct"] == dated[serial]
        assert entry["comparison"]["difference_aed"] == dated[serial] * 100
    else:
        assert entry["state"] == {6504: "period_review", 11414: "conditions"}.get(serial, state)
        assert entry["comparison"] is None and entry["preference_pct"] is None and entry["base_pct"] is None
    if flag == "unit":
        assert row["printed_base"] == ("15 / 0.02$/l" if serial == 1982 else "0 / 0.04$/l")
    assert entry["control_checked"] is (flag == "checked_scan")
    assert entry["line_verified"] and not entry["eligibility_determined"]


def test_exported_periods_do_not_mutate_the_source_index():
    answer = details("72159091")
    answer["results"][0]["periods"][0] = "2.50"
    assert details("72159091")["results"][0]["periods"] == [
        "6.53",
        "6.07",
        "5.60",
        "5.13",
        "4.67",
        "4.20",
        "3.73",
        "3.27",
        "2.80",
        "2.33",
        "1.87",
        "1.40",
        "0.93",
        "0.47",
        "0.00",
    ]
