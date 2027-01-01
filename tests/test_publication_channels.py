"""The same destination, suffix and amount must survive every read-only route."""
from datetime import date

import pytest
from fastapi.testclient import TestClient

from cepa import national, market_chat
from cepa.mcp_server import inspect_schedule
from cepa.web_app import app
from test_product_operations import room, talk  # noqa: F401


DAY = "2026-12-29"
IL = "UAE-IL"


@pytest.mark.parametrize("raw,expected,difference", [
    ("3501909000/6","3501909000/6",8000),
    ("2008199100/0","2008199100/0",2100),
    ("4819.20.00.00 / 7","4819200000/7",0),
    ("٤٨١٩٢٠٠٠٠٠/٧","4819200000/7",0),
    ("4819200000","4819200000",0),
])
def test_printed_israeli_digit_is_lossless_in_mcp_browser_and_chat(raw,expected,difference):
    item = inspect_schedule(IL, raw, DAY, value=100000)
    d = item["national"]
    assert d["display_code"] == expected and d["code"] == expected[:10]
    assert d.get("check_digit_confirmed") is (True if "/" in raw else None)
    assert d["state"]=="comparison" and d["comparison"]["difference_aed"] == difference
    assert d["comparison"]["general"]["difference_aed"] == difference
    with TestClient(app) as c:
        for path in (f"/api/v1/schedule/{IL}/{expected.replace('/', '%2F')}?on={DAY}",
                     f"/api/markets/{IL}?hs={expected}&on={DAY}"):
            via = c.get(path)
            assert via.status_code == 200
            echoed = via.json()["national"]
            assert echoed["display_code"] == expected and echoed["comparison"] is None
            assert echoed["link"] == d["link"]
        compare = c.post(f"/api/markets/{IL}/compare",json=dict(hs=raw,on=DAY,value=100000))
        assert compare.json()["national"]["comparison"] == d["comparison"]
    for prompt in (f"Market IL {raw} {DAY}",f"What is the duty in Israel for HS {raw} on {DAY}?"):
        _,(en,ar),meta = market_chat.query(prompt,None)
        assert expected in en and expected in ar and meta["tariff"] == d["link"]
        assert "Ordinary " in en and "الرسم العادي" in ar


@pytest.mark.parametrize("key", ["4819200000/3","3501909000/9","2008199100/1","9999999999/0"])
def test_unconfirmed_digit_cannot_leak_a_second_path_to_a_valid_rate(key):
    a = inspect_schedule(IL,key,DAY,value=123456)
    d = a["national"]
    assert not d["check_digit_confirmed"] and d["state"]=="source_warning"
    assert not (d["exact"] or d["comparison_supported"] or d["comparison"] or a["total"])
    assert not (a["rule"] or a["planning"]) and "origin_terms" not in a
    assert "israel" not in d and "check digit" in d["next"][0]
    with pytest.raises(ValueError):
        inspect_schedule(IL,key,DAY,materials=dict(basis="EXW",price_aed=100000,vnm_aed=100))
    via = market_chat.query(f"Origin test IL {key} {DAY} EXW 100000 VNM 20000",None)
    assert "No value test" in via[1][0] and "check digit" in via[1][0]
    assert via[2]["tariff"] == d["link"]


@pytest.mark.parametrize("raw", ["4819200000/73","4819200000/7a","4819200000/7/8","48192000/7",
                                  "4819200000/7 3","4819200000/7.5","4819.20/00007","4819200000/"])
def test_no_silent_recovery_of_a_truncated_or_suffixed_israeli_code(raw):
    with pytest.raises(ValueError):
        national.explore(IL,raw,DAY)
    for prompt in (f"Market IL {raw}", f"Tariff Israel {raw}"):
        reply=market_chat.query(prompt,None)
        assert reply and "tariff" not in reply[2] and "%" not in reply[1][0]


def test_real_conversation_keeps_the_slash_digit_and_the_question(room):  # noqa: F811
    def ask(x):
        return talk(room,x)["messages"][-1]
    first=ask(f"Market IL 481920 {DAY}")
    assert first["national_question"]["prefix"]=="481920"
    wrong=ask("4819200000/0")
    assert wrong["read_only"] and "check digit" in wrong["en"] and "التحقق" in wrong["ar"]
    right=ask("4819200000/7")
    assert right["read_only"] and "already zero" in right["en"] and "%2F7" in right["tariff"]
    trial=ask(f"Origin test IL 4819200000/7 {DAY} EXW 100000 VNM 60000")
    assert "4819200000/7" in trial["en"] and "40.0000%" in trial["en"]
    assert trial["tariff"]==right["tariff"]
    pool=ask(f"Market IL 0207110000 {DAY}")
    assert "20 tonnes" in pool["en"] and "20 طن" in pool["ar"]
    assert "unconfirmed" in pool["en"]


def test_unresolved_caps_keep_both_measurements_and_the_uncertainty(room):  # noqa: F811
    def test(vnm,failed):
        return national.material_trial("UAE-UA","8418102010",DAY,dict(
            price_aed="100000",basis="EXW",vnm_aed=vnm,failed_shift_aed=failed))
    assert test(60000,0)["parallel"]["both_within"]
    assert not test("60000.01",0)["parallel"]["both_within"]
    assert test(50000,15000)["relief"]["within"]
    assert test(50000,"15000.01")["parallel"]["state"]=="outside"
    assert test(50000,None)["parallel"]["state"]=="missing"
    bound=test("50000.01","0.01")
    assert bound["tolerance"]["within"] and not bound["ceiling"]["within"]
    assert bound["relief"]["state"] == "review" and bound["parallel"]["both_within"] is None
    assert bound["parallel"]["ceiling"]["within"] and bound["relief"]["maximum_pct"]==50
    assert not test(61000,"0.01")["relief"]["within"]
    y=talk(room,f"Origin test UA 8418102010 {DAY} EXW 100000 VNM 50000.01 failed 0.01")["messages"][-1]
    assert "Art. 3.7(2)" in y["en"] and "3.7(2)" in y["ar"] and "hold for review" in y["en"]
    assert not any(x in y["tariff"] for x in ("50000","0.01","100000"))
    # No combination of inconsistent values can create an extra allowance.
    with pytest.raises(ValueError,match="shared subset"):
        national.material_trial("UAE-UA","3304990000",DAY,dict(
            price_aed=100000,basis="EXW",vnm_aed=95000,failed_shift_aed=0,same_heading_aed=15000))


def test_held_items_keep_trace_and_use_restrictions_in_both_languages():
    d=national.reading("UAE-MU","04039010",date.fromisoformat(DAY),value=100000)
    assert d["trace_required"] and not d["comparison"] and d["preference_pct"] is None
    assert all(x in d["next"][0] for x in ["Sensitive","Trace"])
    assert "تتبّع" in d["next"][1]
    _,(en,ar),_ = market_chat.query("Market MU 04039010 "+DAY,None)
    assert d["next"][0] in en and d["next"][1] in ar


def test_wa_does_not_infer_the_import_basis_from_an_extra_amount():
    message=market_chat.query("Market UA 3901300000 2026-12-29 AED 100000",None)
    assert not message[2] and "customs value separately" in message[1][0]
