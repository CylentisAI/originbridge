"""Check the live reader independently of the import compilers."""
from datetime import date
from decimal import Decimal
import gzip
from hashlib import sha256
import json

import pytest

from cepa import import_duty as duty, national, market_chat, national_data
from cepa.engine import evaluate_shipment
from cepa.mcp_server import national_manifest
from cepa.schedules import TABLES, active_row, lookup_tariff_8digit
from cepa.treaties import rulebook_hash
from conftest import fixture


def record(code, day="2026-12-29", market="IN", value=10000):
    return national.reading("UAE-" + market, code, date.fromisoformat(day), value=value)


def test_preserve_original_and_pin_new_packs_to_public_manifest(client):
    data = national_manifest()
    assert data["import_evidence"] == duty.MANIFEST
    for iso, pin in duty.MANIFEST["packs"].items():
        res = client.get("/api/v1/rulepacks/imports/" + pin["file"])
        assert res.status_code == 200
        raw = gzip.decompress(res.content)
        assert sha256(raw).hexdigest() == pin["sha256"]
        assert json.loads(raw) == duty.pack(iso)
        with pytest.raises(RuntimeError, match="checksum"):
            duty._read(iso, raw[:-1] + b"!")
        assert data["markets"]["UAE-" + iso]["version"] == national_data.version(iso)
    assert client.get("/api/v1/rulepacks/imports/dummy.txt").status_code == 404
    assert json.loads(gzip.decompress(client.get("/api/v1/rulepacks/snapshot").content)) == TABLES
    assert TABLES["IN"]["39076110"][2] == "QUOTA"
    assert active_row("IN", "39076110")[2] == "TR"


def test_changing_one_supplement_changes_only_its_signed_rulebook(monkeypatch):
    before = {m: rulebook_hash("UAE-" + m, "33049900") for m in ("IN", "AU", "MY")}
    monkeypatch.setitem(duty.MANIFEST["packs"]["AU"], "sha256", "0" * 64)
    for m, old in before.items():
        assert (rulebook_hash("UAE-" + m, "33049900") == old) is (m != "AU")


@pytest.mark.parametrize(
    "day,active,paired",
    [
        ("2025-04-01", 11075, 9454),
        ("2025-05-01", 11180, 9401),
        ("2026-04-01", 11179, 9401),
        ("2026-05-01", 11261, 9360),
        ("2026-12-29", 11261, 9360),
    ],
)
def test_distinct_live_items_and_exact_annex_matches_at_each_change(day, active, paired):
    when = date.fromisoformat(day)
    all_codes, rows, retired = duty._india_book(duty._edition(day))
    assert len(all_codes) == len(rows) == active
    assert set(rows).isdisjoint(retired)
    seen = 0
    for code in TABLES["IN"]:
        line = lookup_tariff_8digit("UAE-IN", code, when)
        observations = line.import_note["notices"]
        if line.import_note["preference_checked"]:
            assert len(observations) == 1
            observation = observations[0]
            assert observation["table"] == "I" and observation["description"].lower() == "all goods"
            assert code in observation["codes"]
            assert Decimal(observation["bcd"]) == Decimal(str(line.preferential_pct))
            seen += 1
        if line.priced:
            assert line.import_note["preference_checked"]
    assert seen == paired


@pytest.mark.parametrize(
    "code, before, after",
    [
        ("48239090", 20, 10),
        ("32050000", 5, 0),
        ("25051011", 2.5, 0),
    ],
)
def test_ordinary_changes_do_not_rewrite_historical_annex(code, before, after):
    au = code == "32050000"
    # The earlier concessions already applied before the 2026 statutory transfer.
    old_day = {"48239090": "2025-10-31", "25051011": "2024-07-23", "32050000": "2026-06-30"}[code]
    old = record(code, old_day, "AU" if au else "IN")
    new = record(code, "2026-07-01" if au else "2026-05-01", "AU" if au else "IN")
    assert old["annex_base_pct"] == new["annex_base_pct"] == old["base_pct"] == before
    assert new["base_pct"] == after and new["import_duty"]["general_verified"]
    assert old["comparison"]["difference_aed"] == 100 * before
    assert new["comparison"]["difference_aed"] == 100 * after


def test_different_dates_different_gazettes_no_retroactive_split_or_gold_duty():
    april = record("71081200", "2025-04-30")
    assert april["state"] == "quota"
    assert "180 tonnes" in april["import_duty"]["notices"][0]["quantity"]
    change = record("71081200", "2025-05-01")
    assert change["state"] == "withdrawn"
    assert change["import_duty"]["withdrawn"]["codes"] == [
        "71081100",
        "71081210",
        "71081290",
        "71081310",
        "71081390",
    ]
    assert not change["comparison_supported"]
    for date_, rate, levy in [("2026-05-12", "4", "1"), ("2026-05-13", "10", "4")]:
        answer = record("71081210", date_)
        assert answer["state"] == "gazette" and not answer["exact"]
        assert not answer["calculation_supported"] and answer["comparison"] is None
        trq = answer["import_duty"]["notices"][0]
        assert "200 tonnes" in trq["quantity"] and trq["condition"] == "1 and 2"
        assert trq["bcd"] == rate and trq["aidc"] == levy
        assert ("amendment" in trq) == (rate == "10")


def test_pvc_has_one_shared_quantity_but_different_basic_rates():
    items = [
        "39041010",
        "39041020",
        "39041090",
        "39042100",
        "39043010",
        "39043090",
        "39046910",
        "39049010",
        "39049090",
    ]
    for hs in items:
        a = record(hs)
        assert a["state"] == "quota" and a["comparison"] is None
        q = a["import_duty"]["notices"][0]
        assert q["pool_codes"] == items and q["pool"] == "8–11"
        assert q["quantity"] == "60,000 MT for all goods combined"
        assert q["bcd"] == ("3.75" if hs in ("39046910", "39049090") else "5")


@pytest.mark.parametrize(
    "code,why",
    [
        ("87041010", "levy"),
        ("39076110", "conditional"),
        ("60063100", "mixed"),
        ("76109020", "obsolete"),
        ("85299030", "scope"),
        ("71081200", "withdrawn"),
    ],
)
def test_special_or_conflicting_terms_never_price_or_auto_select(code, why):
    n = record(code)
    check = n["import_duty"]
    assert why in {check["category"], (check.get("ordinary") or {}).get("category")}
    assert not n["comparison_supported"] and n["comparison"] is None
    v = evaluate_shipment(
        fixture("C03").model_copy(
            update={
                "assessment_date": "2026-12-29",
                "expected_shipment_date": "2026-12-29",
                "product_hs_code": code,
            }
        )
    )
    assert v.status.startswith("HOLD_")
    assert v.economics["buyer_gross_aed"] is None and not v.swap_plans
    if code == "87041010":
        assert [r["serial"] for r in check["notices"]] == ["145", "146", "147"]
        assert len(check["notices"][0]["options"]) == 3
        assert "Refrigerated" in check["notices"][2]["options"][0]["description"]


def test_date_and_alternative_treatment_remain_explicit_in_both_languages():
    for code, day, token, arabic in [
        ("71081210", "2026-05-13", "AIDC 4%", "الحصة"),
        ("71081200", "2026-12-28", "71081290", "71081290"),
        ("60063100", "2026-12-29", "INR 115", "115"),
        ("72081000", "2026-12-29", "DCS", "DCS"),
        ("32050000", "2027-01-01", "Planning", "للتخطيط"),
    ]:
        country = "AU" if code in {"72081000", "32050000"} else "IN"
        _, (en, ar), data = market_chat._resolve("UAE-" + country, code, date.fromisoformat(day))
        assert token in en and arabic in ar and "tariff" in data
        assert data["sources"][0]["url"].startswith("https://")
    for hs in ("72081000", "32050000"):
        f = record(hs, "2027-01-01", "AU")
        assert f["import_duty"]["forecast"] and not f["import_duty"]["general_verified"]
        assert not f["line_verified"]
    assert record("72081000", "2027-01-01", "AU")["preference_pct"] == 2
    assert record("32050000", "2027-01-01", "AU")["comparison"]["difference_aed"] == 0
