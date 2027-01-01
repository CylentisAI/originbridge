"""Actual alternate conditions must not be converted into a definitive refusal."""
import pytest

from cepa import market_shipment, formula_labels

CASES = {
    "AZ": "1512191000 1511909100 1701991000",
    "CD": "15071000 17011200 71069110 09041100 71021000",
    "CL": "09011100 15071000 61012000",
    "CR": "2008200000",
    "GE": "15071010000 61012010000 62031100000 71069100000",
    "IL": "1507109000 6301100000",
    "KR": "2106901010 2710192030",
    "MY": "0811100000 3204190000",
    "RS": "0901110000 1507101000 6101201000 6201200000",
    "UA": "1508101000 1509200000",
}


def trial(iso, product, on, cost, material):
    shipment = market_shipment.example("UAE-" + iso)
    shipment.product_hs_code = product
    shipment.expected_import_date = shipment.assessment_date = shipment.expected_shipment_date = on
    line = shipment.bom_lines[0]
    line.hs_code = material
    line.cost_aed = cost
    line.origin_country = "CN"
    line.origin_verified = False
    return market_shipment.preview(shipment.destination_corridor, shipment=shipment)


@pytest.mark.parametrize("on", ["2026-12-29", "2027-01-11"])
@pytest.mark.parametrize("iso,code", [(k, code) for k, values in CASES.items() for code in values.split()])
def test_alternative_stays_open_but_does_not_imply_origin(iso, code, on):
    missing = trial(iso, code, on, 79000, code[:6])
    v = missing["result"]
    assert v["status"] == "HOLD_EVIDENCE" and not v["swap_plans"]
    assert v["duty_at_stake_per_shipment_aed"] is None
    proof = v["evidence"]["material_test"]
    assert not proof["routes_met"]
    en, ar = proof["manual_review"]
    assert en in proof["omitted_routes"] and en in v["plain_english_summary"]
    assert en in missing["summary"]["en"] and ar in missing["summary"]["ar"]
    assert ar in formula_labels.materials_answer(v, ar=True)
    other = trial(iso, code, on, 10000, "392330")["result"]
    assert other["status"] == "QUALIFIES" and not other["swap_plans"]
    evidence = other["evidence"]["material_test"]
    assert evidence["routes_met"] and not evidence.get("manual_review")
    assert proof["policy_sha256"] == evidence["policy_sha256"]


def test_no_value_only_pass_when_ctsh_and_value_are_both_required():
    r = trial("MU", "94036010", "2026-12-29", 57200, "940360")
    v = r["result"]
    assert v["status"] == "DOES_NOT_QUALIFY"
    assert v["best_rvc_pct"] == v["best_rvc_required_pct"] == 35
    assert "required CTSH failed" in r["summary"]["en"] and "unavailable" in r["summary"]["en"]
    assert "CTSH لم يتحقق" in r["summary"]["ar"]
    assert "required CTSH failed" in formula_labels.materials_answer(v)
    assert "CTSH لم يتحقق" in formula_labels.materials_answer(v, ar=True)
    eligible = trial("MU", "94036010", "2026-12-29", 57200, "392330")
    assert eligible["result"]["status"] == "QUALIFIES"
    assert "CTSH failed" not in eligible["summary"]["en"]


def test_kz_amount_carries_member_scope_into_forwarded_summary():
    record = market_shipment.preview("UAE-EAEU", hs="7315119000", on="2027-01-11", value=173825.43,
                                     exw=93500, input_cost=36125, sample_material="imported")
    for lang, marker in (("en", "Kazakhstan (KZ)"), ("ar", "كازاخستان (KZ)")):
        assert marker in record["summary"][lang]
        assert "26,073.81" in record["summary"][lang]


@pytest.mark.parametrize("member", ["AM", "BY", "KG", "RU", None])
@pytest.mark.parametrize("on", ["2026-12-29", "2027-01-11"])
def test_union_member_hold_cannot_retain_kazakhstan_pricing(member, on):
    case = market_shipment.example("UAE-EAEU")
    case.import_country = member
    case.product_hs_code = "7315119000"
    case.expected_import_date = case.assessment_date = case.expected_shipment_date = on
    x = market_shipment.preview("UAE-EAEU", shipment=case)
    result = x["result"]
    assert result["status"] == "HOLD_EVIDENCE" and not result["swap_plans"]
    assert not result["economics"]["available"] and result["duty_at_stake_per_shipment_aed"] is None
    source = result["evidence"]
    assert not source["schedule"] and not source["exact_tariff_line"]
    assert result["treaty_name"] == "UAE → EAEU"
    assert source["legal_controls"] == {"scope": "member_review", "country": member}
    n = source["national"]
    assert n["member_hold"] and n["importing_member"] == member
    assert not n["calculation_supported"] and not n["origin_test_supported"]
    for k in ("shipment_notice", "shipment_outlook", "eaeu", "import_duty", "line_sha256"):
        assert k not in n
    for lang, word in (("en", "Kazakhstan"), ("ar", "كازاخستان")):
        reply = x["summary"][lang]
        assert word in reply and ("KZ" in reply) and (not member or member in reply)
        assert "%" not in reply and "٪" not in reply and "AED" not in reply
    # A different or newly specified member needs fresh entry facts. Neither
    # a held member nor an unpriced trial may poison the cached original.
    with pytest.raises(ValueError, match="import date"):
        market_shipment.preview("UAE-EAEU", shipment=case, member="KZ")
    unpriced = market_shipment.preview("UAE-EAEU", shipment=case, member="KZ", hs=case.product_hs_code, on=on)
    assert unpriced["changed_market"] and not unpriced["result"]["economics"]["available"]
    assert unpriced["result"]["duty_at_stake_per_shipment_aed"] is None
    yes = market_shipment.preview("UAE-EAEU", shipment=case, member="KZ", hs=case.product_hs_code, on=on,
                                  value=case.customs_value_aed)
    assert yes["result"]["economics"]["available"]
    assert case.import_country == member


def test_unknown_serbian_knit_suffix_still_requires_classification():
    assert trial("RS", "6101200000", "2026-12-29", 79000, "610120")["result"]["status"] == "HOLD_CLASSIFICATION"
