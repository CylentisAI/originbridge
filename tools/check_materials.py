"""Replay the material question against every tariff line without collecting exporter information."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import collections, datetime, time
from cepa import national as n, national_data as data, origin_math as m
from fractions import Fraction
from decimal import Decimal

when = datetime.date(2026, 12, 29)
tot = 0
chosen = set(sys.argv[1:])
for iso in ("NZ", "VN", "CL", "RS", "JO", "CR", "GE", "KR", "MY", "AZ", "CD", "TR", "EAEU", "UA", "IL", "MU", "ID", "KH"):
    if chosen and iso not in chosen:
        continue
    c = collections.Counter()
    start = time.monotonic()
    for k, *_ in data._rows(iso):
        r = n.reading("UAE-" + iso, k, when)
        if iso == "ID":
            # PMK 88 arithmetic is a separate illustration. Do not include
            # these counts in the population of verified product rules.
            assert not m.terms(r) and not r["rule_verified"] and r["comparison"] is None
            if not r["exact"]:
                assert r["state"]=="locator" and "indonesia" not in r
                c["unmatched"] += 1
                continue
            view = {"national": r}
            n.market_sources.indonesia_market.explore(view,100000)
            assert view["general_terms"]["status"] == "psr_unresolved"
            for basis, threshold in (("FOB", 40), ("EXW", 35)):
                v = n.evaluate_materials(r, dict(basis=basis,price_aed="100000",vnm_aed="60000.01"))
                assert v["content"]["within"] == (Fraction(3999999,100000) >= threshold)
                assert not v["eligibility_determined"] and not v["use_for_pricing"] and not v["shipment_changed"]
                c["general_"+basis] += 1
            if amount:=view.get("general_illustration"):
                pair=r["indonesia"]["law"]["comparison"]
                assert r["indonesia"]["periods"]["confirmed"] and pair["available"]
                assert Decimal(str(amount["difference_aed"]))==1000*Decimal(str(pair["spread_pct"]))
                c["conditional_basic"] += 1
            continue
        if t := m.terms(r):
            c["supported"] += 1
            if iso == "VN" and t.get("shift_options"):
                assert t["shift_options"] == {"same_heading":"CTSH", "otherwise":"CTH"}
                assert t["basis"] == {"EXW":35} and t["tolerance"] == 20
                c["parts"] += 1
            for basis, q in t["basis"].items():
                p = dict(basis=basis, price_aed="100000", vnm_aed="65000.01")
                if t.get("shift_options"):
                    p["parts_heading"] = "same_heading"
                if t["shift"] or t.get("shift_options"):
                    p["failed_shift_aed"] = "15000.01"
                if t.get("weight_tolerance_pct"):
                    p.update(good_g="1000",failed_g="100.001")
                if basis == "FOB" and t.get("tolerance_basis") == "EXW":
                    p["exw_aed"] = "98000"
                if t.get("same_heading_exw_pct"):
                    p["same_heading_aed"] = "20000"
                if t.get("cap", {}).get("materials") == "all":
                    p["all_materials_aed"] = "68500"
                result = m.evaluate(r, p)
                if cap := t.get("cap"):
                    c["cap_" + cap["materials"]] += 1
                    upper = cap["pct"] * 100000
                    assert result["ceiling"]["within"] == (Fraction(6500001,100000) <= cap["pct"] and cap["materials"]=="non_originating" or Fraction(6850000,100000) <= cap["pct"])
                    assert Decimal(str(result["ceiling"]["limit_aed"]))*100 == upper
                if t.get("same_heading_exw_pct"):
                    assert result["same_heading"]["within"] == (basis == "EXW")
                if low := t.get("combined") or t.get("combined_if_same_heading"):
                    c["combined_" + basis] += 1
                    in_value = Fraction(10000000 - 6500001, 100000) >= low[basis]
                    in_shift = Fraction(1500001,98000 if p.get("exw_aed") else 100000) <= t["tolerance"]
                    assert result["combined"]["required_pct"] == low[basis]
                    assert result["combined"]["content"]["within"] == in_value
                    assert result["combined"]["both_within"] == (in_value and in_shift)
                if t.get("combined_cap"):
                    c["parallel"] += 1
                    joined = result["parallel"]
                    assert joined["ceiling"]["within"] == (Fraction(6500001,100000) <= t["combined_cap"]["pct"])
                    assert joined["both_within"] is False and joined["state"] == "outside"
                if t.get("tolerance_cap_pct"):
                    c["limited"] += 1
                    guard = result["relief"]
                    assert guard["within"] is False and guard["state"] == "above_tolerance"
                    assert guard["maximum_pct"] == min(t["cap"]["pct"], (t.get("combined_cap") or t["cap"])["pct"])
                if t.get("cap_and_shift"):
                    assert result["cap_test"]["both_within"] == (
                        result["ceiling"]["within"] and result["tolerance"]["within"])
                assert not result["eligibility_determined"] and not result["shipment_changed"]
                if q is not None:
                    c["content_" + basis] += 1
                    assert result["content"]["within"] == (Fraction(10000000 - 6500001, 100000) >= q)
                    assert Decimal(str(result["content"]["limit_aed"])) == 1000 * (100 - q)
                else:
                    assert not result["content"]
                if t.get("weight_tolerance_pct"):
                    c["weight"] += 1
                    assert result["weight"]["within"] == (Fraction(100001,10000) <= t["weight_tolerance_pct"])
                    assert result["weight"]["alternative_to_value"]
                if t["shift"] or t.get("shift_options"):
                    c["shift_" + basis] += 1
                    divisor = 98000 if p.get("exw_aed") else 100000
                    pct=t.get("tolerance_by_basis",{}).get(basis,t["tolerance"])
                    if iso=="KH":assert pct=={"FOB":10,"EXW":15}[basis]
                    assert result["tolerance"]["percentage"]==pct
                    assert result["tolerance"]["within"] == (Fraction(1500001,divisor) <= pct)
                    assert result["tolerance"]["price_aed"] == divisor
                tot += 1
        else:
            c["withheld"] += 1
    if iso == "VN":
        assert c["parts"] == 3382
        if not chosen:
            assert tot == 42923
    if iso == "ID":
        assert c == {"general_FOB":11414,"general_EXW":11414,"conditional_basic":9890,"unmatched":63}
    print(iso, c, round(time.monotonic() - start, 1), flush=True)
if not chosen:
    assert tot > 42923
    print(tot, "price scenarios")
