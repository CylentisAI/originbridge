"""PMK 88 Article 4(1)(c) must never behave as a CTH/QVC fallback."""

from collections import Counter
from datetime import date, datetime

import pytest

from cepa import indonesia_origin, market_shipment, national, national_data, origin_math
from cepa.engine import evaluate_shipment


DAY = date(2026, 12, 29)


def test_pe_uses_the_signed_item_and_the_separate_production_clause():
    pins = indonesia_origin.pins()
    assert pins["PMK-88"] == "1fed6b23de1505d9ddfc1cb08c22e0420de07b01dda7dff3595a3fbc1782440f"
    assert pins["IUAE-CEPA"] == "92424175f7e2220281c33577e703d074c60982e4f4d4c53c8ff6cd24e3191c9f"
    assert pins["id-periods.json.gz"] == "c49e867cfb48960b2bc6267367676e2c099c26a0887d2f411514f17da5eb4a74"
    r = indonesia_origin.lookup("33049990", DAY)
    assert (r["serial"], r["published"], r["period"]) == (3015, "6.4%", "2026")
    assert r["comparison"] == {"normal": 15, "preference": 6.4, "published": 6.4, "basis": "dated"}
    assert r["supported"] and r["criterion"] == "PE" and not r["foreign_input_supported"]
    assert r["product_rule"] is None and r["status"] == "exclusive_only"
    assert r["sources"][0]["url"].endswith("2023pmkeuangan088.pdf#page=8")
    assert any(s["url"].endswith("2023pmkeuangan087.pdf#page=128") for s in r["sources"])
    assert len(r["origin_sha256"]) == 64
    r["sources"].clear()
    assert indonesia_origin.lookup("33049990", DAY)["sources"]
    observed = national.reading("UAE-ID", "33049990", DAY)
    assert not origin_math.terms(observed) and not observed["rule_verified"]
    assert observed["exclusive_only"] and observed["shipment_scope"] == "full"


@pytest.mark.parametrize("raw", [None, 33049990, "330499", "٣٣٠٤٩٩٩٠", "3304.99.90", "033049990", "33049990 "])
def test_reader_requires_national_ascii_key_and_calendar_day(raw):
    assert not indonesia_origin.lookup(raw, DAY)["supported"]
    for value in (DAY.isoformat(), datetime(2026, 12, 29)):
        with pytest.raises(ValueError):
            indonesia_origin.lookup("33049990", value)


@pytest.mark.parametrize("code,reason", [
    ("76101010", "mfn_only"), ("01052020", "classification"), ("30041020", "description_check"),
    ("39011012", "certificate"), ("32071000", "first_come"), ("84818099", "separate_measure"),
])
def test_no_pricing_on_split_quota_mfn_or_unresolved_ordinary_scope(code, reason):
    r = indonesia_origin.lookup(code, DAY)
    assert r["status"] == reason and not r["supported"] and r["comparison"] is None
    assert national.reading("UAE-ID", code, DAY)["shipment_scope"] == "held"


def test_replay_timing_does_not_invent_later_general_rates():
    def check(y, m, d, code="33049990"):
        return indonesia_origin.lookup(code, date(y, m, d))
    assert check(2023, 8, 31)["status"] == "before_entry"
    assert check(2023, 9, 1)["comparison"]["published"] == 12.9
    assert check(2024, 12, 31, "39011012")["status"] == "first_come"
    assert check(2025, 1, 1, "39011012")["status"] == "certificate"
    later = check(2027, 1, 1)
    assert later["planning"] and later["published"] == "4.3%" and later["comparison"] is None


@pytest.mark.parametrize("raw", [
    {"origin_country": "CN", "origin_verified": False, "cost_aed": .01},
    {"origin_country": "ID", "origin_verified": False},
    {"origin_country": "AE", "origin_verified": True, "declaration_expiry_date": "2026-12-28"},
    {"is_indirect_material": True}, {"packaging_role": "transport"},
])
def test_positive_production_requires_qualifying_direct_inputs(raw):
    sh = market_shipment.example("UAE-ID")
    v = evaluate_shipment(sh.model_copy(update={"bom_lines": [sh.bom_lines[0].model_copy(update=raw)]}))
    assert v.status != "QUALIFIES" and v.duty_at_stake_per_shipment_aed is None
    assert not v.evidence["material_test"]["exclusive_met"]


def test_all_signed_items_with_no_pref_overstatement_or_unsupported_product_rules():
    counts = Counter()
    lower = {}
    for code, _, _, _, _, flag in national_data._rows("ID"):
        if flag == "locator":
            assert not indonesia_origin.lookup(code, DAY)["supported"]
            counts["locator"] += 1
            continue
        r = indonesia_origin.lookup(code, DAY)
        assert r["product_rule"] is None and not r["foreign_input_supported"]
        assert r["supported"] == (r["status"] == "exclusive_only")
        counts[r["status"]] += 1
        if pair := r["comparison"]:
            assert r["supported"] and pair["preference"] == min(pair["normal"], pair["published"])
            if pair["normal"] < pair["published"]:
                lower[code] = (pair["normal"], pair["published"])
    assert counts == {
        "exclusive_only": 9085, "mfn_only": 1065, "separate_measure": 1076, "classification": 73,
        "certificate": 56, "first_come": 33, "description_check": 26, "locator": 63,
    }
    assert lower == {"85176210": (0, 6), "85176249": (0, 6), "85176269": (0, 2)}
