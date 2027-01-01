"""A second publication and an independently read national scope must agree."""
from collections import Counter
from copy import deepcopy
from datetime import date, timedelta
from decimal import Decimal

import pytest

from cepa import azerbaijan as az, national_data as data


def read(code, when=az.LAST):
    return az.detail(code, when)


def test_source_seals_and_complete_scope():
    assert data.partner_pins("AZ") == az.PINS
    assert len(az.references()) == 20
    assert {x.get("pages") and tuple(x["pages"]) for x in az.references()} == {(1, 1269), (1, 222), None}
    c = az.coverage()
    assert c["national"] == 10727 and c["shared_codes"] == 10458 and c["items"] == 10842
    assert c["treaty"] == c["immediate"] + c["agreement_exclusions"] == 10573
    assert c["original_controls"] == 41
    assert c["comparisons"] == 6304 and c["zero_difference"] == 2475
    assert c["ordinary"]["export_annotation"] == 272
    assert c["ordinary"]["temporary"] == 387 and c["ordinary"]["expired_annotation"] == 4
    assert c["ordinary"]["unreadable"] == 1 and c["future_notices"] == 16
    assert c["issues"]["truncated"] == 1117 and c["issues"]["residual"] == 1346
    assert sum(c["rules"].values()) == sum(c["ordinary"].values()) == c["national"]
    assert sum(c["statuses"].values()) == c["items"]


def test_whole_register_invariants():
    all_issues = Counter()
    for k, row in az._book().items():
        r = read(k)
        t = r["treaty"]
        n = r["national"]
        psr = r["psr"]
        assert r["on"] == az.LAST.isoformat()
        assert r["declaration_selected"] is False and psr["shipment_verified"] is False
        assert bool(row[1]) == bool(t) and bool(row[2]) == bool(n)
        assert all(x["url"].startswith("https://") and len(x["sha256"]) == 64 for x in r["sources"])
        if t:
            assert t["reference_date"] == "2024-01-01" and 429 <= t["source"]["page"] <= 1269
            assert t["category"] in ("E(0)", "EX")
        if n:
            assert n["row"] > 0 and 4 <= n["table"] <= 95
            assert r["statutory"]["source"]["sha256"] != az.REG["sources"]["annex"]["sha256"]
        if pair := r["pair"]:
            assert t and not t["exclusion"] and n and not r["controls"]
            assert r["status"] == "comparison" and r["origin_trial"]
            assert 0 == pair["preference"] <= pair["normal"] == r["general_pct"]
            assert pair["normal"] in (0, 5, 15) and pair["on"] == r["on"]
            assert pair["edition"] <= pair["on"] <= pair["through"]
            assert (
                pair["preference_source"] == t["source"] and pair["normal_source"] == r["statutory"]["source"]
            )
            assert not psr["issue"] and not r["trace_required"] and r["cross_checked"]
        else:
            assert az.illustration(r, 100000) is None and r["status"] != "comparison"
            assert not r["origin_trial"] or r["status"] == "rate_only"
        if r["origin_trial"]:
            assert r["structured"] and (psr["ctc"] or psr["exw"])
        if r["issue"]:
            all_issues[r["issue"]] += 1
    assert {
        "blending",
        "trace_inputs",
        "residual",
        "truncated",
        "exclusion",
        "minimum",
        "specific",
        "precious_process",
        "worked_scope",
        "no_annex_link",
        "not_in_edition",
    } <= all_issues.keys()


@pytest.mark.parametrize("change", ["code", "category", "scope", "table", "base", "missing"])
def test_tampering_with_inbound_data_fails_closed(change):
    rows = list(az._book().values())
    if change == "missing":
        rows.pop()
    else:
        row = rows[0] = deepcopy(rows[0])
        if change == "code":
            row[0] = "010121000"
        if change == "category":
            row[1][4] = "EX" if row[1][4] == "E(0)" else "E(0)"
        if change == "scope":
            row[3].append("no_annex_link")
        if change == "table":
            row[2][0] = 97
        if change == "base":
            row[1][3] = "9"
    with pytest.raises(RuntimeError):
        az._verified(rows)


@pytest.mark.parametrize(
    "unknown", [None, True, 123, "", "330499", "33049900000", "3304990000 ", "٣٣٠٤٩٩٠٠٠٠", "9999999999"]
)
def test_exact_ascii_reader_rejects_bad_inputs(unknown):
    assert read(unknown) is None and az.label(unknown) is None


def test_dated_scope_and_exact_columns():
    assert az.matches("330499", az.FIRST) == (["3304990000"], 1)
    assert az.matches("330499", az.LAST + timedelta(days=1)) == ([], 0)
    assert az.matches("33049?", az.LAST) == ([], 0)
    assert az.matches("848180", az.LAST, 0)[0] == []
    terms = read("3304990000", az.FIRST)
    assert terms["treaty"]["source"]["page"] == 722
    assert (terms["national"]["table"], terms["national"]["row"]) == (33, 148)
    assert terms["pair"]["normal"] == 15 and terms["pair"]["preference"] == 0
    assert az.illustration(terms, 100000)["difference_aed"] == 15000
    assert az.stage(terms)[:3] == ("comparison", Decimal(15), Decimal(0))
    assert az.check(terms)["rule_verified"]
    assert terms["proof"]["validity_years"] == 1 and terms["proof"]["retention_years_minimum"] == 3
    assert terms["proof"]["language"] == "English"
    outside = terms["psr"]["outward_processing"]
    assert outside == dict(
        article="3.14",
        maximum_added_value_exw_pct=15,
        tolerance_on_exported_materials=False,
        separate_review=True,
    )
    assert {19, 20, 21, 22, 23, 24, 25} <= {r["page"] for r in terms["psr"]["sources"]}
    assert all("3.14" in s for s in terms["psr"]["exceptions"][1])
    for d, state in ((date(2026, 4, 14), "before_entry"), (date(2026, 12, 30), "period_review")):
        u = read("3304990000", d)
        assert u["status"] == state and not u["date_in_scope"] and u["treaty"]["category"] == "E(0)"
        assert not u["origin_trial"] and u["pair"] is None and u["statutory"] is None
        assert u["general_pct"] is None and u["preference_pct"] is None


def test_all_original_controls_retained():
    result = [read(k) for k, _ in data.CHECKS["AZ"]]
    assert len(result) == 41 and all(r["individually_checked"] for r in result)
    assert Counter(r["status"] for r in result) == {"comparison": 35, "conditions": 2, "excluded": 4}
    assert all(
        r["treaty"]["source"]["page"] == p for (k, p), r in zip(data.CHECKS["AZ"], result, strict=True)
    )


def test_copy_isolation_for_stored_documents():
    q = read("3304990000")
    q["national"]["parents"][0][1] = "tampered"
    q["pair"]["normal_source"]["url"] = ""
    q["psr"]["summary"][0] = ""
    q["psr"]["sources"][0]["title"] = ""
    q["statutory"]["changes"].append("-")
    stable = read("3304990000")
    assert stable["national"]["parents"][0][1] != "tampered"
    assert stable["pair"]["normal_source"]["url"] and stable["psr"]["summary"][0]
    assert stable["psr"]["sources"][0]["title"] and "-" not in stable["statutory"]["changes"]


@pytest.mark.parametrize(
    "code,status,control",
    [
        ("1806905000", "excluded", "truncated"),
        ("1806907000", "source_warning", "truncated"),
        ("1806909000", "excluded", "residual"),
        ("3923309010", "source_warning", "truncated"),
        ("3923309090", "source_warning", "residual"),
        ("2523100001", "source_warning", "annex_star"),
        ("2523100009", "source_warning", "annex_star"),
        ("8703800002", "source_warning", "base_conflict"),
        ("4804119000", "source_warning", "base_conflict"),
    ],
)
def test_do_not_extend_clipped_or_ambiguous_scopes(code, status, control):
    r = read(code)
    assert r["status"] == status and control in r["controls"]
    assert not r["cross_checked"] and not r["pair"] and not r["origin_trial"]
    assert all(az.guidance(r))
    if r["category"] == "EX":
        assert r["treaty"]["exclusion"] and r["preference_pct"] is None


def test_peer_items_and_conditions_are_distinct():
    x = read("1806901100")
    y = read("1806901900")
    assert x["base_pct"] == y["base_pct"] == 15 and x["pair"]["preference"] == 0
    assert y["status"] == "excluded" and y["pair"] is None
    assert all(read(k)["pair"] for k in ("3923301010", "3923301090"))
    a = read("4819200000")
    assert a["status"] == "excluded" and a["statutory"]["general_pct"] == 0
    assert a["treaty"]["base_raw"].startswith("15 (") and a["pair"] is None
    for k in ("8481807100", "8481807390", "8481808500", "8481809900"):
        v = read(k)
        assert v["treaty"]["base_raw"].startswith("5 (")
        assert v["base_pct"] is None and v["statutory"]["annotation_end"] == "2030-12-31"
        assert az.illustration(v, 100000)["difference_aed"] == 0


def test_superseded_oils_on_day_before_and_day_of_split():
    old = date(2026, 4, 30)
    new = date(2026, 5, 1)
    assert az.matches("151190", old)[1] == 4 and az.matches("151190", new)[1] == 6
    assert read("1511909900", old)["pair"]["normal"] == 15
    for k in az.EARLY:
        prior = read(k, old)
        assert prior["general_pct"] == 15 and "endnote" in prior["national"]["source"]["title"]
        assert prior["statutory"]["through"] == "2026-04-30"
        retired = read(k, new)
        assert retired["status"] == "withdrawn" and retired["pair"] is None
        assert retired["split"]["previous"] == k and not retired["split"]["automatic_link"]
        assert len(retired["split"]["successors"]) == 2
        for fresh in retired["split"]["successors"]:
            assert read(fresh, old)["status"] == "classification"
            u = read(fresh, new)
            assert u["status"] == "normal_only" and u["treaty"] is None and u["pair"] is None
            assert u["general_pct"] == (0 if fresh.endswith("1") else 15)


@pytest.mark.parametrize("code,old", [("5903101000", 5), ("5903109000", 0)])
def test_fabric_amendment_begins_thirty_days_after_publication(code, old):
    prior = read(code, date(2026, 12, 12))
    v = read(code, date(2026, 12, 13))
    assert prior["pair"]["normal"] == old and prior["pair"]["through"] == "2026-12-12"
    assert v["pair"]["normal"] == 15 and v["statutory"]["start"] == "2026-12-13"
    assert v["pair"]["normal_source"]["sha256"] == az.REG["sources"]["law381"]["sha256"]
    assert v["base_pct"] == old and az.illustration(v, 100000)["difference_aed"] == 15000


def test_forward_notices_never_overwrite_current_rates():
    for k, (n, d) in az.REG["future"].items():
        now = read(k)
        later = read(k, date.fromisoformat(d))
        assert now["statutory"]["future"] == {"decision": n, "effective": d}
        assert d in az.guidance(now)[0] and d in az.guidance(now)[1]
        assert later["status"] == "period_review" and later["pair"] is None
    assert read("7217103100")["pair"]["normal"] == 5
    assert read("1604310000")["statutory"]["general_pct"] == 15


@pytest.mark.parametrize(
    "code,kind,normal",
    [
        ("1006302100", "other_origin", 15),
        ("4401110000", "export_annotation", 5),
        ("4102101000", "export_annotation", 15),
        ("7415330000", "export_annotation", 15),
        ("4101201000", "export_annotation", 0),
        ("0102213000", "expired_annotation", 15),
        ("2812110000", "unreadable", None),
        ("2201101100", "specific", None),
        ("2009120000", "minimum", None),
        ("2710124130", "quota", None),
    ],
)
def test_only_authorised_measurement_and_direction(code, kind, normal):
    v = read(code)
    assert v["statutory"]["kind"] == kind and v["general_pct"] == normal
    if normal is None:
        assert az.illustration(v, 100000) is None
    if kind in ("specific", "minimum"):
        assert v["status"] == "rate_only" and v["origin_trial"] and v["preference_pct"] == 0
    if kind == "export_annotation":
        assert v["statutory"]["export_annotation"] and "*" in v["national"]["raw"]


@pytest.mark.parametrize(
    "bad", ["15 dollars", "5 (unknown)", "0?", "15% + 30", "15 (31.12.2030-cu il tarixinədək 0%) and 5", ""]
)
def test_no_percentage_shortcut_for_unrecognised_terms(bad):
    assert az._treatment(bad, az.LAST)[0] is None


@pytest.mark.parametrize(
    "k,kind,shift,p",
    [
        ("3304990000", "general", "CTH", 18),
        ("1806901100", "general", "CTH", 18),
        ("3923301090", "general", "CTH", 18),
        ("7610100000", "general", "CTH", 18),
        ("0910910500", "mixture", "CTSH", 37),
        ("1511909100", "palm", "CTH", 38),
        ("1512199000", "oil", None, 38),
        ("1515299000", "oil", None, 38),
        ("1701991000", "sugar", None, 38),
        ("6109100000", "textile", "CC", 38),
        ("7103910000", "stone", "CTSH", 38),
        ("8101100000", "alloy", "CTSH", 39),
        ("1208100000", "general", "CTH", 18),
        ("6309000000", "general", "CTH", 18),
    ],
)
def test_annex_alternatives_and_explicit_gaps(k, kind, shift, p):
    t = read(k)
    psr = t["psr"]
    assert psr["kind"] == kind and psr["page"] == p and psr["sources"][0]["page"] == p
    assert psr["ctc"] == shift
    assert psr["exw"] == 35 and psr["fob"] == 40
    assert psr["tolerance"] == (20 if shift else None)
    assert psr["tolerance_basis"] == ("EXW" if shift else None)
    assert all(psr["summary"]) and all(psr["valuation"])
    assert not psr["trace_required"] and psr["structured"]


def test_blending_and_wholly_obtained_require_production_records():
    honey = read("0409000000")
    assert honey["psr"]["wholly_obtained_chapters"] == ["04"]
    assert az._origin("0201100000")["wholly_obtained_chapters"] == ["01", "02"]
    tea = read("0902300000")
    assert tea["scope_confirmation"] and "truncated" in tea["controls"]
    rule = tea["psr"]["alternatives"][0]
    assert (rule["process"], rule["fob"], rule["exw"]) == ("blending", 35, 30)
    assert "Blending AND" in az.guidance(tea)[0]
    for t in (honey, tea):
        assert t["status"] == "conditions" and t["trace_required"] and not t["origin_trial"]
        assert t["psr"]["ctc"] is t["psr"]["exw"] is t["psr"]["fob"] is None
        assert not t["pair"]
    assert [r["process"] for r in read("1511909100")["psr"]["alternatives"]] == [None, "refining", None]
    assert read("1512199000")["psr"]["alternatives"][0]["process"] == "refining_crude_oil"
    assert read("1701999000")["psr"]["alternatives"][0]["process"] == "refining_raw_sugar"


@pytest.mark.parametrize("k", ["8481806310", "8517130000", "9403601000"])
def test_parts_never_use_an_unconditional_shift(k):
    t = read(k)
    v = t["psr"]
    assert v["kind"] == "parts" and t["origin_trial"] and v["page"] == 39
    assert v["ctc"] is None and v["tolerance"] is None
    assert v["shift_options"] == {"same_heading": "CTSH", "otherwise": "CTH"}
    assert v["combined_if_same_heading"] == {"EXW": 25, "FOB": 30}
    assert v["shift_option_tolerance"] == 20 and v["tolerance_basis"] == "EXW"
    assert (v["exw"], v["fob"]) == (35, 40)
    assert [(v["ctc"], v["fob"]) for v in v["alternatives"]] == [("CTH", None), ("CTSH", 30), (None, 40)]


@pytest.mark.parametrize(
    "k", ["7102100000", "7104100000", "7106910000", "7110110000", "7107000000", "7111000000"]
)
def test_ex_scope_and_precious_metal_processes_do_not_auto_qualify(k):
    t = read(k)
    assert not t["pair"] and not t["origin_trial"] and t["psr"]["issue"]
    assert t["psr"]["exw"] is None and t["psr"]["ctc"] is None
    if k == "7106910000":
        assert t["psr"]["alternatives"][0]["except_from"] == ["7106", "7108", "7110"]


def public(code, day=az.LAST):
    from cepa import national

    return national.reading("UAE-AZ", code, day, value=100000)


@pytest.mark.parametrize(
    "k,status,amount",
    [
        ("3304990000", "comparison", 15000),
        ("٠٩١٠٩١٠٥٠٠", "comparison", 15000),
        ("1806901100", "comparison", 15000),
        ("1806901900", "excluded", None),
        ("1806907000", "source_warning", None),
        ("1806909000", "excluded", None),
        ("3923301090", "comparison", 15000),
        ("3923309010", "source_warning", None),
        ("3923309090", "source_warning", None),
        ("2523100001", "source_warning", None),
        ("0409000000", "conditions", None),
        ("0902300000", "conditions", None),
        ("7415330000", "comparison", 15000),
        ("5903109000", "comparison", 15000),
        ("8481807390", "comparison", 0),
        ("4819200000", "excluded", None),
        ("1511901901", "normal_only", None),
        ("1511901900", "withdrawn", None),
        ("7110110000", "rule_review", None),
        ("2009120000", "rate_only", None),
        ("2201101100", "rate_only", None),
        ("330499", "classification", None),
    ],
)
def test_market_report_never_prices_from_reference_when_contemporary_terms_differ(k, status, amount):
    from cepa import origin_math

    r = public(k)
    assert r["state"] == status
    if amount is not None:
        assert r["general_comparison_supported"] and r["comparison_basis"] == "dated"
        assert r["comparison"]["difference_aed"] == r["comparison"]["general"]["difference_aed"] == amount
        assert r["azerbaijan"]["pair"]["normal"] == r["general_pct"] == r["base_pct"]
        if k == "5903109000":
            assert r["azerbaijan"]["treaty"]["base_pct"] == 0 and r["base_pct"] == 15
    else:
        assert not r.get("general_comparison_supported")
        assert (r.get("comparison") or {}).get("difference_aed") is None
        if status != "rate_only":
            assert origin_math.terms(r) is None


def test_market_date_boundary_and_trace_message():
    for day, amount in ((date(2026, 12, 12), 0), (date(2026, 12, 13), 15000)):
        assert public("5903109000", day)["comparison"]["difference_aed"] == amount
    for day in (date(2026, 4, 14), date(2026, 12, 30)):
        r = public("3304990000", day)
        assert not r.get("comparison") and not r.get("general_comparison_supported")
    assert "Blending AND" in public("0902300000")["next"][0]


@pytest.mark.parametrize(
    "basis,ceiling,failed,required",
    [
        ("EXW", 75000, 20000, 25),
        ("FOB", 70000, 18000, 30),
    ],
)
def test_market_parts_relationship_change_requires_both_tests(basis, ceiling, failed, required):
    from cepa import origin_math

    r = public("8481806310")
    inputs = dict(basis=basis, price_aed=100000, vnm_aed=ceiling, failed_shift_aed=failed)
    if basis == "FOB":
        inputs["exw_aed"] = 90000
    with pytest.raises(ValueError):
        origin_math.evaluate(r, inputs)
    same = dict(inputs, parts_heading="same_heading")
    ok = origin_math.evaluate(r, same)
    assert ok["tolerance"]["shift"] == "CTSH" and ok["tolerance"]["percentage"] == 20
    assert not ok["content"]["within"] and ok["combined"]["required_pct"] == required
    assert ok["combined"]["both_within"]
    for arg in ("failed_shift_aed", "vnm_aed"):
        over = origin_math.evaluate(r, {**same, arg: same[arg] + 0.01})
        assert not over["combined"]["both_within"]
    other = origin_math.evaluate(r, dict(inputs, parts_heading="otherwise"))
    assert other["tolerance"]["shift"] == "CTH" and other["combined"] is None


def test_market_qvc_and_independent_manufacture_routes():
    from cepa import origin_math

    r = public("1512199000")
    a = dict(basis="FOB", price_aed=100000, vnm_aed=60000)
    assert origin_math.evaluate(r, a)["content"]["within"]
    assert not origin_math.evaluate(r, dict(a, vnm_aed=60000.01))["content"]["within"]
    with pytest.raises(ValueError):
        origin_math.evaluate(r, dict(a, failed_shift_aed=0))
    for k in ("0902300000", "0409000000", "1806907000", "7102100000"):
        with pytest.raises(ValueError):
            origin_math.evaluate(public(k), a)
