"""Independent controls for the Indian social welfare surcharge evidence.

Read only local data. The separate source regeneration is documented in
docs/india-sws.md and uses the original government PDFs.
"""
from collections import Counter
from copy import deepcopy
from datetime import date, timedelta
import gzip
from hashlib import sha256
import json
from pathlib import Path
from urllib.parse import urlparse

import pytest

from tools import in_current as sws


DIRECTORY = Path(__file__).resolve().parents[1] / "cepa" / "data" / "imports"
DAY = "2026-12-29"


@pytest.fixture(scope="module")
def book():
    return sws.verify_book(DIRECTORY / "in-current.json")


def test_offline_source_and_supplement_are_version_pinned(book):
    pins = (DIRECTORY / "in-current-pins.json").read_bytes().replace(b"\r\n", b"\n")
    assert sha256(pins).hexdigest() == "544672bbc8558ce031fdf446f36f1c67f65d8fa2670097df2ae139f5375d796a"
    assert sha256(sws.encode(book)).hexdigest() == "e635e1955187fd1c07d2657374453df236ae8268fb08e7b43576bbc9084cc126"
    assert book["sources"] == json.loads(pins)["sources"]
    assert book["schema"] == "in-sws-1" and book["through"] == DAY
    assert len(book["sources"]) == 26
    for name, source in book["sources"].items():
        url = urlparse(source["url"])
        assert url.scheme == "https" and url.hostname.endswith(".gov.in")
        assert name.endswith(".pdf") and source["bytes"] > 0
        assert len(bytes.fromhex(source["sha256"])) == 32 and min(source["pages"]) >= 1
    chain = book["chain"]
    assert len(chain) == 15
    assert chain[0]["notice"] == "09/2020" and chain[0]["previous"] == "39/2019"
    assert chain[-1]["notice"] == "16/2026"
    assert chain[-2]["notice"] == "14/2026"
    assert chain[-2]["corrigendum"] == {
        "source": "gazette-272715.pdf", "page": 2, "issued": "2026-05-19",
        "locator": "G.S.R. 375(E) item 1 · 14/2026 p. 40 line 15 column 3",
    }
    assert sws.resolve(book["periods"], "08029900", "2026-04-30")["state"] == "conditional"
    assert sws.resolve(book["periods"], "08029900", "2026-05-01")["state"] == "unmatched"
    assert all(a["notice"] == b["previous"] for a, b in zip(chain, chain[1:]))
    assert book["levy"]["statutory_pct_of_eligible_aggregate"] == 10
    assert book["levy"]["effective_pct_for_case"] is None


def test_tampered_source_or_book_fails_before_it_can_be_used(tmp_path, book):
    bad = deepcopy(book)
    bad["priority"]["33049990"]["state"] = "waived"
    target = tmp_path / "copy.json"
    target.write_bytes(sws.encode(bad))
    with pytest.raises(ValueError, match="supplement"):
        sws.verify_book(target)
    with pytest.raises(ValueError, match="manifest"):
        sws.load_sources(tmp_path, tmp_path, target)
    # A file with the right name and PDF header, but the wrong byte content.
    source = next(iter(sorted(book["sources"])))
    (tmp_path / source).write_bytes(b"%PDF-1.7\n")
    with pytest.raises(ValueError, match=source):
        sws.load_sources(tmp_path, tmp_path, DIRECTORY / "in-current-pins.json")


def test_periods_are_contiguous_and_every_rule_has_a_precise_reference(book):
    start = date(2025, 1, 1)
    assert len(book["periods"]) == 9
    for period in book["periods"]:
        assert start.isoformat() == period["start"]
        end = date.fromisoformat(period["through"])
        assert end >= start
        start = end + timedelta(days=1)
        counter = Counter()
        for key, row in period["rows"].items():
            assert len(key) in (4, 6, 8) and key.isascii() and key.isdecimal()
            assert row["page"] in book["sources"][row["source"]]["pages"]
            assert row["state"] in ("waived", "conditional", "review")
            assert ("condition" in row) == (row["state"] != "waived")
            counter[row["state"]] += 1
        assert counter == period["counts"]
    assert start == date(2026, 12, 30)
    assert counter == {"waived": 282, "conditional": 23, "review": 3}


@pytest.mark.parametrize("code,day,before,after,serial", [
    ("34060010", "2025-02-02", "unmatched", "waived", "1"),
    ("07134000", "2025-03-08", "unmatched", "conditional", "5A"),
    ("07132020", "2025-04-01", "unmatched", "waived", "1"),
    ("95030010", "2026-02-02", "conditional", "waived", "59"),
    ("95030091", "2026-02-02", "review", "waived", "1"),
    ("21069051", "2026-05-01", "conditional", "waived", "1"),
    ("25041010", "2026-05-01", "unmatched", "waived", "1"),
    ("25062090", "2026-05-01", "unmatched", "waived", "1"),
    ("28112200", "2026-05-01", "unmatched", "waived", "1"),
    ("38019000", "2026-05-01", "unmatched", "waived", "1"),
    ("08029990", "2026-05-01", "unmatched", "waived", "1"),
    ("71070000", "2026-05-13", "conditional", "waived", "1"),
    ("71123000", "2026-05-13", "conditional", "waived", "1"),
    ("71189000", "2026-05-13", "conditional", "waived", "56A"),
])
def test_true_transition_dates(book, code, day, before, after, serial):
    # A missing match here says nothing about a separate 36/2024 exemption.
    prior = date.fromisoformat(day) - timedelta(days=1)
    assert sws.resolve(book["periods"], code, prior)["state"] == before
    row = sws.resolve(book["periods"], code, day)
    assert row["state"] == after and row["serial"] == serial


def test_changed_condition_and_omissions_do_not_produce_blanket_waivers(book):
    def lookup(code, day):
        return sws.resolve(book["periods"], code, day)

    assert lookup("21100000", DAY)["state"] == "unmatched"
    assert lookup("21069099", DAY)["state"] == "unmatched"
    assert lookup("71123000", "2025-10-31")["source"] == "gazette-251556.pdf"
    assert lookup("71123000", "2025-11-01")["source"] == "gazette-267116.pdf"
    assert lookup("71123000", "2026-04-01")["source"] == "in-02-gaz-2026.pdf"
    assert lookup("71123000", "2026-04-01")["state"] == "conditional"
    assert lookup("98049000", "2026-03-31")["serial"] == "8H"
    after = lookup("98049000", "2026-04-01")
    assert after["state"] == "conditional"
    assert [x["serial"] for x in after["supplements"]] == ["8F", "56B"]
    for code in ("39204300", "62079900", "90181100", "90283010", "85414200"):
        assert lookup(code, DAY)["state"] == "conditional"
    for code in ("58023000", "61045300", "61045900"):
        assert lookup(code, DAY)["state"] == "review"


def test_no_equation_of_no_match_with_payment_or_duty_exemption(book):
    for hs in ("33049910", "33049930", "33049990", "33041000", "76101000", "18069010", "18069090"):
        result = sws.resolve(book["periods"], hs, DAY)
        assert result == book["priority"][hs]
        assert result["state"] == "unmatched"
        assert not {"paid", "rate", "sws_aed", "effective_pct"} & result.keys()


def test_direction_and_count_reconciliation_to_opening_agreement_codes(book):
    raw = gzip.decompress((DIRECTORY.parent / "agreements.json.gz").read_bytes())
    assert sha256(raw).hexdigest() == "248960ea5c9e1d50b8b01998859529e424714ce628a7057a8f460d05691a3b2d"
    existing = json.loads(raw)["IN"]
    # A second matcher checks all 11,908 distinct items, including non-ratable,
    # legacy and special items. This is a lexical join, not current code validation.
    latest = book["periods"][-1]["rows"]
    states = Counter()
    for code in existing:
        matching = max((p for p in latest if code.startswith(p)), key=len, default=None)
        actual = sws.resolve(book["periods"], code, DAY)
        assert matching == actual.get("prefix")
        expected = latest[matching]["state"] if matching else (
            "conditional" if code.startswith(("71", "98")) else "unmatched")
        assert actual["state"] == expected
        states[expected] += 1
    assert states == {"waived": 1055, "conditional": 391, "review": 5, "unmatched": 10457}


def test_ambiguity_and_bad_input_never_grant_relief(book):
    for code in (None, 25041010, "2504", "250410", "２５０４１０１０", "2504.10.10"):
        with pytest.raises(ValueError):
            sws.resolve(book["periods"], code, DAY)
    for day in ("2024-12-31", "2026-12-30"):
        assert sws.resolve(book["periods"], "25041010", day)["state"] == "review"
    with pytest.raises(ValueError, match="overlapping"):
        sws.resolve(book["periods"] * 2, "25041010", DAY)
    with pytest.raises(ValueError, match="cell"):
        list(sws.cells("2504, invalid data, 2506"))
    with pytest.raises(ValueError, match="predecessor"):
        sws.amend({}, {"a": {1: 'text after the figure "2504", the figures "2506" shall be inserted;'}},
                  "a", 1, "text ", "", 1)
