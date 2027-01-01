"""Independent New Zealand controls. Keep the original snapshot contract intact."""
from collections import Counter
from datetime import date
from decimal import Decimal
from hashlib import sha256
import gzip
import json

import pytest

from cepa import market_chat, national, national_data as data, new_zealand as nz
from cepa.mcp_server import inspect_schedule
from test_product_operations import act, room, state, talk  # noqa: F401 - shared pytest fixture

DAY = "2026-12-29"


def detail(k, day=DAY, value=278432.61):
    return national.explore("UAE-NZ", k, day, value=value)["national"]


def test_primary_counts_and_supplement_fingerprints():
    pack = national.profile("UAE-NZ")
    assert pack["checked_lines"] == 41
    assert set(pack["supplements"]) == set(nz.FILES)
    for name, ref in pack["supplements"].items():
        assert ref == data.MANIFEST["checks"][name]
        raw = (data.DATA / name).read_bytes()
        assert sha256(gzip.decompress(raw) if name.endswith(".gz") else raw).hexdigest() == ref
    assert pack["nz_coverage"] == dict(
        items=16853, rules=1455, distinct_rules=1454, consistent=16711, section=4,
        letter=1, code=1, special=2, domestic=134, matched_rule=16564, structured=16448,
        levies=959, excise_references=278, simple_pair=6424, positive_pair=6352,
        paired_rule=6353, missing_rule=43, special_rule=28)
    assert len(nz.REGISTER["tariffs"]) == 2
    assert all(len(x) == 28 for x in nz.REGISTER["tariffs"].values())
    assert {r["file"] for r in national.references("UAE-NZ")["sources"]} >= {
        "NZ.pdf", "NZ-tariff.tar.gz", "annex-nz-mfat.pdf", "annex-nz-moet.pdf"}


def test_all_16853_customs_items_reconciled_to_their_own_rule_and_duty_groups():
    pack = json.loads(gzip.decompress((data.DATA / "nz-checked.json.gz").read_bytes()))
    rows = {r[0]: r for r in data._rows("NZ")}
    counters = Counter()
    grouped = Counter(x["key"] for x in pack["rules"])
    for k, x in pack["index"].items():
        current = nz.detail(k, date(2026, 12, 29))
        keys = [k[:i] for i in (2, 4, 6) if k[:i] in grouped]
        if current["psr"]:
            assert keys == [current["psr"]["key"]]
            assert grouped[keys[0]] == 1
        if not current["pair"]:
            assert not nz.check(current)
            continue
        counters["compared"] += 1
        assert current["status"] == "snapshot" and current["psr"]["structured"]
        page = pack["working"][k]
        assert page["letter"] == x["letter"] and not page.get("part_b")
        assert not page.get("section_conflict") and not k.startswith(("98", "99"))
        assert x["UAE"]["formula"] == "1" and not x["UAE"]["factor"]
        assert x["NML"]["formula"] in ("1", "3")
        base = Decimal(x["NML"]["factor"] or 0)
        assert Decimal(rows[k][2]) == base == current["pair"]["normal"]
        assert page["pair"] == [str(int(base)) if base else "Free", "Free"]
        assert rows[k][3:] == ["UAE-1", ["0"], ""]
        counters["positive"] += int(base > 0)
    assert counters == {"compared": 6353, "positive": 6352}


@pytest.mark.parametrize("code,base,expected", [
    ("3304.99.00.19D", 5, 13921.63), ("٣٣٠٤٩٩٠٠١٩d", 5, 13921.63),
    ("3926202300F", 10, 27843.26), ("3822190000D", 0, 0)])
def test_customs_value_cents_without_implying_qualification(code, base, expected):
    r = detail(code)
    assert r["base_pct"] == base and r["preference_pct"] == 0
    assert r["comparison"]["difference_aed"] == expected
    assert not r["comparison"]["includes_other_charges"]
    assert r["rule_verified"] and r["line_verified"] and r["staging_verified"]
    assert not r["eligibility_determined"] and r["calculation_supported"]
    assert r["shipment_scope"] == "full" and r["shipment_comparison_basis"] == "dated"
    assert (r["shipment_ordinary_pct"], r["shipment_preference_pct"]) == (base, 0)
    assert r["nz"]["sources"][0]["url"].startswith("https://www.customs.govt.nz/")
    assert r["nz"]["illustration"] is None


def test_source_pages_rules_alternatives_and_separate_levies():
    s = detail("3304990019D")["nz"]
    assert s["printed"]["item_page"] == 55
    assert s["psr"]["ctc"] == "CTSH" and s["psr"]["process"] == ["Process Rule"]
    assert [x["page"] for x in s["psr"]["sources"]] == [295, 31, 75]
    assert s["psr"]["tolerance"] == 15
    for code, fob, exw in (("3304990019", 40, 35), ("8703211110", 25, 20), ("8507100200", 30, 25)):
        r = detail(code)["nz"]["psr"]
        assert (r["fob"], r["exw"]) == (fob, exw)
    assert detail("3909500910")["nz"]["item"]["levies"]
    x = detail("7212300171")["nz"]
    assert x["printed"]["item_page"] == 20
    assert x["printed"]["key_page"] == 21
    assert x["sources"][1]["url"].endswith("#page=21")


@pytest.mark.parametrize("code,issue", [
    ("9405410500", "letter"), ("9405410500H", "letter"), ("8543700000D", "code"),
    ("8543707000", "code"), ("0811200923", "section"), ("0811200928", "section"),
    ("1106300015", "section"), ("1211300010", "section"), ("3800000000", "special"),
    ("9905100000", "domestic"), ("9999000001", "special"), ("3304990019Z", "supplied_letter")])
def test_conflicting_keys_do_not_yield_an_amount_or_a_silent_replacement(code, issue):
    r = detail(code)
    assert r["nz"]["issue"] == issue and r["state"] == "source_warning"
    assert r["nz"]["pair"] is None and not r["comparison"] and r["preference_pct"] is None
    assert not r["exact"] and not r["line_verified"] and not r["rule_verified"]
    assert "hs=" + code in r["link"]


def test_no_filling_missing_suffix_comparison_or_old_heading_from_neighbours():
    assert detail("33049900")["state"] == "classification"
    for bad in ("3304990019Z0", "33049900X", "3304x990019", "3304990019ZZ"):
        with pytest.raises(ValueError):
            detail(bad)
    with pytest.raises(ValueError):
        national.explore("UAE-KR", "3304990019Z")
    for code in ("0303892079", "2203002202", "2105002100", "3701300500", "9605000000", "5109100001"):
        r = detail(code)
        assert not r["nz"]["pair"] and not r["comparison"]
        assert not detail(code, "2027-01-01")["nz"]["illustration"]
    assert detail("9605000000")["nz"]["psr"] is None
    assert "except from" in detail("5109100001")["nz"]["psr"]["rule"]
    assert detail("2105002100")["nz"]["printed"]["part_b"] == [7]
    assert detail("2105002100")["nz"]["item"]["UAE"]["formula"] == "4"


@pytest.mark.parametrize("day,edition", [
    ("2025-08-27", None), ("2026-10-19", None), ("2026-10-20", "2026-10-20"),
    ("2026-12-30", "2026-10-20"), ("2026-12-31", "2026-10-20"),
    ("2027-01-01", "2027-01-01"), ("2027-12-31", "2027-01-01"), ("2028-01-01", None)])
def test_printed_scenarios_do_not_extend_the_dated_customs_extract(day, edition):
    r = detail("3304990019", day)
    assert r["comparison"] is None and r["preference_pct"] is None
    if edition:
        assert r["nz"]["edition"] == edition and r["nz"]["status"] == "published"
        assert r["nz"]["illustration"]["difference_aed"] == 13921.63
        case = national.reading("UAE-NZ", "3304990019", date.fromisoformat(day), value=278432.61)
        assert "illustration" not in case["nz"] and "278432.61" not in json.dumps(case)
    else:
        assert not r["nz"]["pair"] and not r["nz"]["illustration"]


def test_shared_read_only_chat_and_mcp(room):  # noqa: F811
    key = act(room, "studio", "shipment")["case_id"]
    before = state(room, key=key)["case"]
    q = talk(room, "Market NZ 330499 2026-12-29")["messages"][-1]
    assert q["tool"] == "market_detail" and "10-digit" in q["en"]
    warning = talk(room, "3304.99.00.19z")["messages"][-1]
    assert "check letter differs" in warning["en"] and "3304990019Z" in warning["tariff"]
    answer = talk(room, "٣٣٠٤٩٩٠٠١٩D")["messages"][-1]
    assert "35٪" in answer["ar"] and "5%" in answer["en"] and "CTSH" in answer["en"]
    assert answer["sources"][0]["url"].endswith("#page=55")
    assert before["shipment"] == state(room, key=key)["case"]["shipment"]
    assert "letter differs" in market_chat.query("Duty in New Zealand for 3304990019z?", None)[1][0]
    x = inspect_schedule("UAE-NZ", "3304990019Z", DAY, 100000)
    assert x["evidence"]["national"] == x["national"]
    assert not x["national"]["comparison"]
    assert x["national"]["nz"]["issue"] == "supplied_letter"
