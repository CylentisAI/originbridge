"""Exact Jordan declaration numbers, source agreement and conditional duty boundaries."""
from collections import Counter
from datetime import date
from decimal import Decimal
from hashlib import sha256
import json

import pytest

from cepa import jordan_shipment as js, national_data as db, jordan_gazette as gazette


DAY = date(2026, 12, 29)


def test_public_register_pin_and_independent_coverage():
    data = (db.DATA / "jo-shipment.json").read_bytes()
    assert sha256(data).hexdigest() == js.SHA256 == "3826972321d67fff2b5e557a070f9753624326a3adf27ae919833f1a17e33ee6"
    raw = json.loads(data)
    assert len(raw["items"]) == 185 and len({k[:4] for k in raw["items"]}) == 20
    assert sum(v[1] is None for v in raw["items"].values()) == 33
    assert Counter(v[3] for v in raw["items"].values()) == {"0": 82, "5": 53, "10": 17, "15": 7, "25": 26}
    codes = js.codes()
    assert len(codes) == len(set(codes)) == 245
    status = Counter()
    for key in codes:
        row = js.lookup(key, DAY)
        status[row["origin_only"]] += 1
        item = row["declaration"]
        assert row["format"] == "declaration" and row["code"] == item["code"] == key
        assert not row["agreement"] and not row["apply_rate"] and not row["crosswalk"]
        assert row["selected_code"] is row["pair"] is item["effective_on"] is None
        assert not item["apply_rate"] and item["label_ar"] and item["label_en"]
        refs = item["sources"]
        assert "asytrade.customs.gov.jo" in refs[0]["url"]
        assert "services.customs.gov.jo" in refs[1]["url"]
        assert all(len(r["sha256"]) == 64 and r["observed_at"] for r in refs)
        if row["origin_only"]:
            assert row["rule"] and not row["rule"]["partial"] and row["related"]
            assert "ordinary_duty_on_declaration" in row["holds"]
            assert "independent_gafta_eligibility" in row["holds"]
            heading = [k for k in gazette._index() if k.startswith(key[:4])]
            assert all(gazette.detail(k, DAY)["rule"] == row["rule"] for k in heading)
    assert status == {True: 188, False: 57}


def test_no_suffix_conversion_even_for_shared_rule():
    nine = js.lookup("721310000", DAY)
    assert nine["agreement"][0]["mfn"] == "25%" and not nine["origin_only"]
    printed = js.lookup("3304990000", DAY)
    assert printed["format"] == "agreement" and printed["declaration"] is None
    assert len(printed["related"]) == 5 and printed["origin_only"]
    for code in printed["related"]:
        obs = js.lookup(code, DAY)
        assert obs["rule"] == printed["rule"] and not obs["agreement"] and obs["pair"] is None
    assert js.lookup("33049900000", DAY) is None
    assert js.lookup("39233090001", DAY) is None
    assert js.lookup("392330", DAY) is None
    assert js.lookup(39233090000, DAY) is None


def test_chemicals_filing_timing_and_no_stacked_preference():
    for day, phase in (("2025-05-14", "before_entry"), ("2025-05-15", "implementation_gap"),
                       ("2025-07-12", "implementation_gap"), ("2025-07-13", "observed"),
                       ("2026-12-29", "observed"), ("2026-12-30", "future_review")):
        record = js.lookup("39233090000", day)
        claim = record["claim"]
        assert record["origin_only"] == (phase == "observed")
        assert (claim["classification_field"], claim["origin_field"], claim["field"]) == (33, 34, 36)
        assert claim["timing"] == phase and claim["code_ar"] == "الإمارات2"
        assert record["pair"] is None and record["declaration"]["display_duty"] == "5"
    demo, = js.lookup("39233090000", DAY)["illustrations"]
    assert demo["indicative"] and not demo["cepa_selected"] and not demo["apply_rate"]
    assert demo["origin"] == "AE" and demo["cif_jod"] == "1000.00" and not demo["licence_supplied"]
    ordinary, arab, older = demo["estimates"]
    assert [r["selector"] for r in demo["estimates"]] == ["", "م.ت.ح.ع", "الإمارات"]
    assert ordinary["taxes"][0][0:3] == ["001", "1000.00", "5.0"]
    assert arab["taxes"] == older["taxes"] and arab["taxes"][0][2] == "0.0"
    assert [x["total_jod"] for x in demo["estimates"]] == ["343.00", "260.00", "260.00"]
    assert all(sum(Decimal(t[4]) for t in r["taxes"]) == Decimal(r["total_jod"]) for r in demo["estimates"])
    assert not js.lookup("3923309000", DAY)["illustrations"]
    assert not js.lookup("39233030000", DAY)["illustrations"]


def test_held_duplicates_displaced_labels_and_non_ad_valorem():
    assert len(js.lookup("0303570000", DAY)["agreement"]) == 2
    for code in ("0303570000", "03035700000", "8441590000", "2102209000", "2203000000", "22030010000"):
        row = js.lookup(code, DAY)
        assert row["rule"] is None and row["pair"] is None and not row["origin_only"]
    assert js.lookup("2203000000", DAY)["agreement"][0]["gafta"] == "0.85 JD/Liter"
    assert js.lookup("22030010000", DAY)["declaration"]["display_duty"] == "0"


def test_rate_text_differences_do_not_become_prices_or_shared_mutations():
    coffee = js.lookup("09012100100", DAY)
    assert coffee["declaration"]["display_duty"] == "25"
    agreement = js.lookup("0901210000", DAY)
    assert agreement["agreement"][0]["mfn"] == "0.05"
    assert coffee["pair"] is agreement["pair"] is None
    coffee["declaration"]["sources"][0]["url"] = ""
    coffee["rule"]["alternatives"].clear()
    assert js.lookup("09012100100", DAY)["declaration"]["sources"][0]["url"].startswith("https://")
    assert js.lookup("09012100100", DAY)["rule"]["alternatives"]
    with pytest.raises(ValueError):
        js.lookup("09012100100", "12-29-2026")
