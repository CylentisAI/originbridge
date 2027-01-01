"""Independent controls for the Ukrainian importer evidence and conservative holds."""
from collections import Counter
from datetime import date
from decimal import Decimal
import gzip
from hashlib import sha256
import json
import re

import pytest

from cepa import national_data as db, ukraine as ua

OPEN = date(2026, 7, 1)
CLOSE = date(2026, 12, 29)
SERUM = "3304990000"


def test_source_cards_and_scope_are_tied_to_the_actual_books(monkeypatch):
    for file, digest in ua.pins().items():
        raw = (db.DATA / file).read_bytes()
        assert sha256(gzip.decompress(raw) if file.endswith(".gz") else raw).hexdigest() == digest
    sources = {v["file"]: v for v in ua.references()}
    assert len(sources) == 14
    assert all(s["retrieved"] == "2026-12-29" and s["url"].startswith("https://") for s in sources.values())
    assert all(
        sources[f"annex{i}-card.json"]["url"].startswith("https://data.rada.gov.ua/laws/card/2697")
        for i in (1, 2)
    )
    assert sources["signed-1526006.pdf"]["pages"] == [1, 649]
    assert sources["signed-1526008.pdf"]["pages"] == [1, 645]
    assert sources["U-UA.pdf"]["pages"] == [1, 1483]
    with pytest.raises(ValueError):
        ua._source("law2", 646)
    with pytest.raises(ValueError):
        ua._source("treaty", True)
    assert ua._source("treaty", 23)["url"].endswith("#page=23")
    assert ua._source("law1", 23)["url"].endswith("/1526006")
    monkeypatch.setitem(db.MANIFEST["checks"], "ua-checked.json.gz", "0" * 64)
    with pytest.raises(RuntimeError):
        ua.pins()


def _integer_amount(text, multiplier):
    amount = Decimal(text.split()[0].replace(",", ".")) * multiplier
    assert amount == int(amount)
    return int(amount)


def test_every_original_cell_with_integer_half_up_rounding_and_full_census():
    raw = gzip.decompress((db.DATA / "UA.json.gz").read_bytes())
    assert sha256(raw).hexdigest() == "fcb102483496abc6e4309f8fbae4f3dbca7665d750ab00bb258cb8a155f9ea36"
    rows = json.loads(raw)
    states, flags = Counter(), Counter()
    positive = matched = trial = 0
    for position, (code, loc, base, category, annual, flag) in enumerate(rows, 10):
        t = ua.detail(code, CLOSE)
        assert t["claim_verified"] is False and t["on"] == "2026-12-29"
        states[t["status"]] += 1
        flags[flag] += 1
        matched += t["individually_checked"]
        trial += t["origin_trial"]
        assert re.fullmatch("[0-9]{10}", code) and len(annual) == 5
        assert position == t["commitment"]["row"] == loc and annual == t["commitment"]["periods"]
        assert t["statutory"]["column"] == "пільгова"
        assert t["statutory"]["raw"].replace(",", ".") == base.replace(",", ".")
        if flag == "excluded":
            assert annual == [base] * 5 and t["status"] == "excluded"
        else:
            # Use basis points (3901300000 starts at 0.05%) and euro cents.
            # Round only the reduced amounts, by integer remainders.
            steps = {"E(0)": 0, "E(3)": 3, "E(5)": 5}[category]
            scale = 100 if flag == "specific" else 10
            initial = _integer_amount(base, 100)
            divisor = (steps or 1) * (100 // scale)
            for y, cell in enumerate(annual, 1):
                quotient, rem = divmod(initial * max(steps - y, 0), divisor)
                expected = quotient + int(2 * rem >= divisor)
                assert _integer_amount(cell, scale) == expected
                if flag == "specific" and y < 5:
                    assert "євро за" in cell and base.split()[1:] == cell.split()[1:]
        assert t["structured"] == t["origin_trial"]
        if t["pair"]:
            assert t["origin_trial"] and t["status"] == "comparison"
            assert t["pair"]["normal"] == float(base) and t["pair"]["preference"] == float(annual[0])
            assert t["pair"]["normal_source"]["url"] != t["pair"]["preference_source"]["url"]
            assert t["pair"]["normal"] >= t["pair"]["preference"]
            positive += t["pair"]["normal"] > t["pair"]["preference"]
        else:
            assert t["general_pct"] is None and t["base_pct"] is None
        assert all(ua.guidance(t)) and all(t["psr"]["summary"])
    coverage = ua.coverage()
    assert matched == coverage["manual"] == 38
    assert trial == coverage["origin_trials"] == 8646
    assert len(rows) == coverage["distinct_codes"] == 11008 and coverage["annual_cells"] == 55040
    assert positive == coverage["editions"][0]["positive"] == 5042
    assert (
        states
        == coverage["editions"][0]["statuses"]
        == {
            "comparison": 8561,
            "conditions": 1567,
            "source_warning": 2,
            "rule_review": 776,
            "excluded": 17,
            "rate_only": 85,
        }
    )
    assert flags == {"": 10857, "excluded": 17, "specific": 134}
    assert sum(coverage["origin_by_line"].values()) == 11008


@pytest.mark.parametrize(
    "code,printed,locator,ordinary,preference,relief",
    [
        (SERUM, 471, 4072, 6.5, 4.3, 2200),
        ("3901300000", 526, 4432, 0.05, 0, 50),
        ("1101001100", 155, 1455, 15, 12, 3000),
        ("2501001000", 319, 2742, 2, 0, 2000),
        ("7610100000", 947, 7844, 0, 0, 0),
        ("8709111000", 1194, 10178, 10, 6.7, 3300),
    ],
)
def test_independent_examples_from_both_signed_annexes(code, printed, locator, ordinary, preference, relief):
    t = ua.detail(code, OPEN)
    assert ua.stage(t) == ("comparison", Decimal(str(ordinary)), Decimal(str(preference)), "Year 1")
    assert t["statutory"]["page"] == printed and t["commitment"]["row"] == locator
    src = t["pair"]["normal_source"]
    assert src["page"] == (printed if printed <= 649 else printed - 649)
    assert src["url"].endswith("/1526006" if printed <= 649 else "/1526008")
    out = ua.illustration(t, 100000)
    assert out["relief_aed"] == relief and out["base_aed"] == ordinary * 1000
    assert out["preference_aed"] == preference * 1000
    assert out["illustrative"] and not out["includes_other_charges"]
    assert ua.check(t)["staging_verified"] and ua.check(t)["rule_verified"]


def test_dates_do_not_decide_an_unpublished_transition_or_extend_the_ordinary_edition():
    assert ua.detail(SERUM, date(2026, 6, 30))["status"] == "before_entry"
    for d in (date(2026, 12, 30), date(2026, 12, 31)):
        after = ua.detail(SERUM, d)
        assert ua.stage(after) == ("rate_only", None, Decimal("4.3"), "Year 1")
        assert ua.illustration(after, 100000) is None
    for d in (date(2027, 1, 1), date(2027, 6, 30)):
        t = ua.detail(SERUM, d)
        assert t["outlook"] == dict(
            calendar=dict(year=2, column="F", raw="2.2"),
            anniversary=dict(year=1, column="E", raw="4.3"),
            agree=False,
            applied=False,
        )
        assert all("4.3" in s and "2.2" in s for s in ua.guidance(t))
        assert t["issue"] == "timing"
    same = ua.detail(SERUM, date(2027, 7, 1))
    assert same["outlook"]["agree"] and same["outlook"]["calendar"]["raw"] == "2.2"
    late = ua.detail("6202409000", date(2030, 2, 1))
    assert late["outlook"]["calendar"]["raw"] == "0" and late["outlook"]["anniversary"]["raw"] == "2.4"
    for t in (same, late, ua.detail(SERUM, date(2033, 1, 1)), ua.detail("2501001000", date(2027, 6, 29))):
        assert ua.stage(t) == ("period_review", None, None, None)
        assert t["pair"] is None and not t["origin_trial"] and ua.illustration(t, 5000) is None


@pytest.mark.parametrize(
    "code,incident",
    [
        ("0102294900", "trace"),
        ("0203211000", "excluded"),
        ("6309000010", "excluded"),
        ("8112411000", "printed_prefix"),
        ("8112419000", "printed_prefix"),
        ("2203000100", "specific"),
        ("2402201000", "specific"),
        ("8410110000", "energy"),
        ("8507600000", "energy"),
        ("8543700100", "equipment"),
        ("1302110000", "rule_review"),
        ("1512111000", "rule_review"),
        ("5307100010", "rule_review"),
    ],
)
def test_no_price_when_specific_scopes_are_open(code, incident):
    t = ua.detail(code, CLOSE)
    assert t["issue"] == incident and t["pair"] is None and ua.illustration(t, 100000) is None
    assert t["origin_trial"] == (incident in {"equipment", "energy"})
    if incident == "specific":
        assert t["preference_pct"] is None and t["statutory"]["metric"] == "amount"
        later = ua.detail(code, date(2027, 1, 1))
        assert all("євро" in s and "%" not in s for s in ua.guidance(later))


def test_exceptions_and_independent_proof_are_visible():
    # Energy-code exceptions (one steam-turbine line and one distribution-panel line).
    for k in ("8406100000", "8537109810"):
        assert "energy" not in ua.detail(k, CLOSE)["controls"]
    assert "science" in ua.detail("2902110000", CLOSE)["controls"]
    assert "components" not in ua.detail("8517130000", CLOSE)["controls"]
    assert "equipment" not in ua.detail("8806292000", CLOSE)["controls"]
    terms = ua.detail(SERUM, CLOSE)
    for language in (0, 1):
        proof = " ".join(x["summary"][language] for x in terms["formalities"])
        assert all(s in proof for s in ["427", "7030", "7031", "36", "12", "3B"])
        assert "428" not in proof
    assert terms["headings"][0]["key"] == "3304" and terms["headings"][0]["page"] == 470
    assert "шкірою" in terms["headings"][0]["label"]


@pytest.mark.parametrize(
    "code,ctc,alone,combined",
    [
        ("0901110010", "CTSH", 50, None),
        ("1101001100", "CC", 25, None),
        ("2710121110", "CTH", 25, None),
        ("3923301000", "CTH", 65, None),
        ("6406101000", "CTH", 40, None),
        ("8481801100", "CTSH", 50, 60),
        ("8507600000", "CTSH", 50, 60),
        ("8709111000", "CTSH", 40, 55),
        ("8716109200", "CTSH", 60, 40),
        ("9018110000", "CTSH", 50, 60),
    ],
)
def test_maximums_distinguish_independent_and_combined_routes(code, ctc, alone, combined):
    rule = ua.detail(code, CLOSE)["psr"]
    assert rule["ctc"] == ctc and rule["cap"] == {"pct": alone, "materials": "non_originating"}
    assert rule["combined_cap"] == ({"pct": combined, "materials": "non_originating"} if combined else None)
    assert rule["tolerance"] == 15 and rule["tolerance_requires_cap"]
    assert rule["same_heading_exw_pct"] is None
    assert all("3.1" in x and "3.7" in x for x in rule["assumptions"])


def test_english_control_text_and_conditional_chemical_routes():
    p = ua.detail("8481801100", CLOSE)["psr"]
    row = p["candidates"][0]
    assert row["omitted_number"] and "60" not in row["column3_uk"]
    assert row["column3"] == "CTSH + Max-NOM 60%" and row["column4"] == "Max-NOM 50%"
    assert {1268, 1483} <= {r["page"] for r in p["sources"]}
    p = ua.detail(SERUM, CLOSE)["psr"]
    assert p["same_heading_materials"] == "all"
    assert p["same_heading_exw_pct"] == 20 and p["tolerance"] == 15
    assert p["cap"]["pct"] == 65 and p["ctc"] == "CTH"
    assert {1260, 1261, 1262} <= {r["page"] for r in p["sources"]}
    # No automatic de minimis or manual manufacturing route on apparel.
    p = ua.detail("6202409000", CLOSE)["psr"]
    assert p["partial"] and p["ctc"] is None and p["tolerance"] is None
    assert p["cap"]["pct"] == 40


def test_narrow_scopes_and_source_order():
    p = ua.detail("1512111000", CLOSE)["psr"]
    assert [r["key"] for r in p["candidates"]] == ["ex 1512", "1509–1514", "ex 15"]
    assert not p["structured"] and p["cap"] is None
    p = ua.detail("0904110000", CLOSE)["psr"]
    assert p["kind"] == "product_scope" and "spice mixtures" in p["summary"][0]
    assert ua.detail("5307100010", CLOSE)["psr"]["kind"] == "textile"
    assert ua.matches("848180", CLOSE)[1] == 17
    assert len(ua.matches("848180", CLOSE, 3)[0]) == 3
    assert ua.matches("848180", date(2027, 1, 1)) == ([], 0)
    for k in ("330499", "3304990099", "33049900001", "33.04.99.00", "٣٣٠٤٩٩٠٠٠٠", 3304990000, None):
        assert ua.detail(k, CLOSE) is None


def test_mutated_returns_cannot_create_a_second_truth():
    t = ua.detail(SERUM, CLOSE)
    t["commitment"]["periods"][0] = "0"
    t["psr"]["cap"]["pct"] = 95
    t["pair"]["normal"] = 100
    with pytest.raises(ValueError):
        ua.illustration(t, 100000)
    fresh = ua.detail(SERUM, CLOSE)
    assert fresh["commitment"]["periods"][0] == "4.3" and fresh["psr"]["cap"]["pct"] == 65
    with pytest.raises(ValueError):
        ua.illustration(fresh, Decimal("0.003"))
    held = ua.detail("8410110000", CLOSE)
    held.update(status="comparison", pair=fresh["pair"])
    with pytest.raises(ValueError):
        ua.illustration(held, 100000)
    c = ua.coverage()
    c["editions"][0]["positive"] = 0
    assert ua.coverage()["editions"][0]["positive"] == 5042


# Public product flows use exactly the same edition and conservative gates.
@pytest.mark.parametrize(
    "code,status,relief",
    [
        ("3901300000", "comparison", 50),
        (SERUM, "comparison", 2200),
        ("8418102010", "comparison", 1700),
        ("8410110000", "rate_only", None),
        ("0102294900", "conditions", None),
        ("2203000100", "conditions", None),
        ("8112419000", "source_warning", None),
        ("0203219000", "excluded", None),
        ("1302110000", "rule_review", None),
    ],
)
def test_ukrainian_http_and_mcp_parity(client, code, status, relief):
    from cepa.mcp_server import _execute_tool

    query = {"on": "2026-12-29", "value": 100000}
    public = client.get(f"/api/v1/schedule/UAE-UA/{code}", params=query).json()["national"]
    market = client.get("/api/markets/UAE-UA", params={**query, "hs": code}).json()["national"]
    mcp = _execute_tool("inspect_schedule", {"corridor": "UAE-UA", "hs_code": code, **query})
    assert public == market == mcp["evidence"]["national"]
    r = public.get("detail", public)
    assert r["state"] == status and not r["eligibility_determined"]
    assert r["calculation_supported"] is (status == "comparison")
    if status == "comparison":
        assert r["shipment_scope"] == "full" and r["shipment_comparison_basis"] == "dated"
    assert ((r["comparison"] or {}).get("general") or {}).get("relief_aed") == relief
    if relief is not None:
        assert r["comparison"]["relief_aed"] == relief
        assert r["general_comparison_supported"] and r["general_pct"] == r["ukraine"]["pair"]["normal"]
    if code == "3901300000":
        assert r["general_pct"] == r["base_pct"] == 0.05


def test_bilingual_pricing_precision_and_2027_timing():
    from cepa import market_chat

    for language, prefix in enumerate(("Market", "سوق")):
        m = market_chat.query(f"{prefix} UA 3901300000 2026-12-29", None)
        assert "0.05" in m[1][language]
        y = market_chat.query(f"{prefix} UA 3304990000 2027-01-01", None)
        assert "2.2" in y[1][language] and "4.3" in y[1][language]


def _material(vnm, failed, code="8418102010", **other):
    from cepa import national

    inputs = dict(basis="EXW", price_aed=100000, vnm_aed=vnm, **other)
    if failed is not None:
        inputs["failed_shift_aed"] = failed
    return national.material_trial("UAE-UA", code, "2026-12-29", inputs)


@pytest.mark.parametrize(
    "vnm,failed,solo,parallel,relief",
    [
        (50000, None, True, "missing", None),
        (50000, 15000, True, "within", "available"),
        (50000, 15000.01, True, "outside", "above_tolerance"),
        (50000.01, 0, False, "within", "unused"),
        (50000.01, 0.01, False, "review", "review"),
        (60000, 0, False, "within", "unused"),
        (60000, 15000, False, "review", "review"),
        (60000.01, 0, False, "outside", "unused"),
        (60000.01, 100, False, "outside", "above_cap"),
    ],
)
def test_parallel_caps_and_article_37(vnm, failed, solo, parallel, relief):
    t = _material(vnm, failed)
    assert t["ceiling"]["within"] is solo
    assert t["parallel"]["state"] == parallel
    assert t["parallel"]["both_within"] is (
        None if parallel in {"review", "missing"} else parallel == "within"
    )
    assert (t["relief"] or {}).get("state") == relief
    assert t["terms"]["shift"] == "CTSH" and t["terms"]["tolerance_cap_pct"] == 50


def test_reversed_parallel_limit_and_chemical_components():
    p = _material(55000, 0, "8716109200")
    assert p["ceiling"]["within"] and p["parallel"]["state"] == "outside"
    assert p["terms"]["tolerance_cap_pct"] == 40
    s = _material(65000, 15000, SERUM, same_heading_aed=20000)
    assert s["ceiling"]["within"] and s["same_heading"]["within"]
    assert s["relief"]["state"] == "available"
    s = _material(65000.01, 15000, SERUM, same_heading_aed=20000.01)
    assert not s["ceiling"]["within"] and not s["same_heading"]["within"]
    assert s["relief"]["state"] == "above_cap"
    with pytest.raises(ValueError):
        _material(50000, 1000, SERUM, same_heading_aed=999.99)
    with pytest.raises(ValueError):
        _material(50000, 0, "6202409000")


@pytest.mark.parametrize(
    "code,signed",
    [
        ("0102294900", 26),
        (SERUM, 273),
        ("3901300000", 299),
        ("6202409000", 413),
        ("8112411000", 496),
        ("8418102010", 520),
        ("8507600000", 573),
        ("9018110000", 650),
    ],
)
def test_signed_treaty_pages_are_bounded_to_actual_sample(code, signed):
    t = ua.detail(code, CLOSE)
    ref = t["commitment"]["signed_source"]
    assert ref in t["sources"]
    assert ref["url"].endswith(f"#page={signed}") and ref["page"] == signed
    assert t["individually_checked"] == (code in ua.MANUAL)
    assert ua.coverage()["signed_schedule_checks"] == 53
    assert ua.detail("8481101900", CLOSE)["commitment"]["signed_source"] is None


def test_known_disjoint_material_values_fit_inside_exw():
    # The explicit CTH failure is the intersection of the two material pools.
    # The union may reach EXW but cannot exceed it by a single fil.
    assert _material(90000, 10000, SERUM, same_heading_aed=20000)["same_heading"]["within"]
    with pytest.raises(ValueError):
        _material(90000, 10000, SERUM, same_heading_aed=20000.01)
    with pytest.raises(ValueError):
        _material(95000, 0, SERUM, same_heading_aed=15000)
