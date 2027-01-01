"""Article 3.4 scenarios are distinct from both duty valuation and a claim."""
from decimal import Decimal
from fractions import Fraction

import pytest

from cepa import national, market_chat
from cepa.mcp_server import _execute_tool
from test_product_operations import act, room, state, talk  # noqa: F401 - shared pytest fixture

DAY = "2026-12-29"


def trial(code="3304990019D", country="NZ", on=DAY, **options):
    values = {"basis": "EXW", "price_aed": "100000", "vnm_aed": "65000"}
    return national.material_trial("UAE-"+country, code, on, {**values, **options})


def test_independent_cent_boundaries_and_alternative_price_basis():
    info = trial(failed_shift_aed="15000")
    assert info["content"]["within"] and info["tolerance"]["within"]
    assert info["content"]["room_aed"] == info["tolerance"]["room_aed"] == 0
    assert not info["eligibility_determined"] and not info["shipment_changed"]
    misses = trial(vnm_aed="65000.01", failed_shift_aed="15000.01")
    assert misses["content"]["displayed_pct"] == "34.9999"
    assert not misses["tolerance"]["within"] and not misses["content"]["within"]
    assert misses["content"]["excess_aed"] == misses["tolerance"]["excess_aed"] == .01
    same = trial("33049920", "VN", vnm_aed="65000.01", failed_shift_aed="15000.01")
    assert same["content"]["excess_aed"] == .01 and same["tolerance"]["room_aed"] == 4999.99
    assert same["tolerance"]["shift"] == "CTH" and same["tolerance"]["digits"] == 4
    assert misses["tolerance"]["shift"] == "CTSH"
    assert trial(basis="FOB")["content"]["excess_aed"] == 5000
    assert not trial()["tolerance"]
    assert trial("8507100200", basis="FOB")["content"]["room_aed"] == 5000
    assert trial("8703211110")["content"]["room_aed"] == 15000
    assert trial("8703211110")["terms"]["shift"] is None
    ctc = trial("0203110002", failed_shift_aed="0")
    assert ctc["content"] is None and ctc["tolerance"]["within"]
    assert ctc["tolerance"]["digits"] == 2


def test_cross_products_never_round_over_a_threshold():
    for basis, q in (("EXW", 35), ("FOB", 40)):
        for cents in (1, 5, 99, 100, 168153, 198636365, 999999999999999):
            edge = cents*(100-q)//100
            for cost in {0, max(0, edge-1), edge, edge+1, cents+23}:
                if cost > 10**15 or (basis == "EXW" and cost > cents):
                    with pytest.raises(ValueError):
                        trial(price_aed=str(Decimal(cents)/100), vnm_aed=str(Decimal(cost)/100), basis=basis)
                    continue
                r = trial(price_aed=str(Decimal(cents)/100), vnm_aed=str(Decimal(cost)/100), basis=basis)
                x = r["content"]
                assert x["within"] == (Fraction(cents-cost, cents)*100 >= q)
                assert Decimal(str(x["room_aed"]))*100 == max(0, edge-cost)
                assert Decimal(str(x["excess_aed"]))*100 == max(0, cost-edge)


@pytest.mark.parametrize("kwargs", [
    {"country":"VN", "code":"33049920", "basis":"FOB"},
    {"country":"VN", "code":"25010010"}, {"country":"VN", "code":"84818099", "failed_shift_aed":"0"},
    {"code":"8703211110", "failed_shift_aed":"0"}, {"code":"0203110002"},
    {"code":"9605000000"}, {"code":"5109100001"}, {"code":"9405410500"},
    {"code":"3304990019Z"}, {"code":"330499"}, {"on":"2028-01-01"},
    {"on":"2026-02-29"}, {"country":"KR"}, {"vnm_aed":True}, {"vnm_aed":-1},
    {"failed_shift_aed":"65000.01"}, {"price_aed":"0"}, {"price_aed":"1e-2"},
    {"price_aed":"10000000000000.01"}, {"vnm_aed":"0.001"},
    {"failed_shift_aed":float("nan")}, {"edition":"abc"}, {"required_pct":0},
])
def test_invalid_inputs_and_exception_rules_require_review(kwargs):
    with pytest.raises(ValueError):
        trial(**kwargs)


def test_material_post_and_mcp_return_same_result_without_editing_the_lot(room):  # noqa: F811
    key = act(room, "studio", "shipment")["case_id"]
    was = state(room, key=key)["case"]
    hs = "3304990019D"
    menu = national.explore("UAE-NZ", hs, DAY)["origin_terms"]
    inputs = {"price_aed":"100000", "vnm_aed":"65000.01", "failed_shift_aed":"15000",
              "basis":"EXW", "edition":menu["control"]}
    path = "/api/markets/UAE-NZ/materials"
    post = room.post(path,json={"hs":hs, "on":DAY, **inputs})
    assert post.status_code == 200, post.text
    assert "no-store" in post.headers["cache-control"]
    assert post.json()["content"]["excess_aed"] == .01
    for changes in ({"hs":"3304990019Z"},{"bad":True},{"price_aed":False},{"edition":"a"*64}):
        assert room.post(path,json={"hs":hs, "on":DAY, **inputs, **changes}).status_code in (400,422)
    mcp = _execute_tool("inspect_schedule", {"corridor":"UAE-NZ", "hs_code":hs, "on":DAY, "materials":inputs})
    assert mcp["origin_test"] == post.json()
    assert "origin_test" not in mcp["national"]
    with pytest.raises(ValueError):
        _execute_tool("inspect_schedule", {"corridor":"UAE-NZ", "hs_code":hs, "materials":inputs})
    msg = talk(room,"Origin test NZ 3304990019D 2026-12-29 EXW 100000 VNM 65000.01 failed 15000")["messages"][-1]
    assert msg["read_only"] and "over by AED 0.01" in msg["en"] and "0.01" in msg["ar"]
    assert "65000" not in msg["tariff"] and msg["sources"][0]["url"].endswith("#page=295")
    ar = talk(room, "اختبار المنشأ VN ٣٣٠٤٩٩٢٠ ٢٠٢٦-١٢-٢٩ سعر المصنع ١٠٠٠٠٠ مواد غير منشأة ٦٥٠٠٠ لم تتحول ٢٠٠٠٠")["messages"][-1]
    assert ar["read_only"] and "20٪" in ar["ar"] and "QVC" in ar["ar"]
    current = state(room, key=key)["case"]
    assert current["revision"] == was["revision"] and current["shipment"] == was["shipment"]
    assert not market_chat.query("Approve and send origin test NZ 3304990019D 2026-12-29 EXW 1000 VNM 1",was)
    assert "Example only" in market_chat.query("Origin test NZ 3304990019 EXW 1000 VNM 1", was)[1][0]
