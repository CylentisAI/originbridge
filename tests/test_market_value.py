"""One read-only exporter amount, with explicit markers for dated, historic and unsupported cases."""
from datetime import date
import json

import pytest

from cepa import market_chat, market_value, national
from cepa.treaties import TREATIES
from test_product_operations import act, room, state, session, talk  # noqa: F401

DATE = "2026-12-29"
EXAMPLES = dict(
    IN="15050010",
    AU="04032010",
    AZ="0901110000",
    CD="17023010",
    CL="09011100",
    CR="0902100000",
    EAEU="0302439000",
    GE="04021011000",
    ID="18069010",
    IL="0904110000",
    JO="0101210000",
    KH="33049920",
    KR="0901210000",
    MU="09023000",
    MY="0305320000",
    NZ="3304990019D",
    RS="0901110000",
    TR="230400000000",
    UA="0901210000",
    VN="33049920",
)


@pytest.mark.parametrize("iso", EXAMPLES)
def test_same_basic_duty_inputs_on_twenty_routes(iso):
    assert set(TREATIES) == {"UAE-" + x for x in EXAMPLES}
    hs = EXAMPLES[iso]
    key = "UAE-" + iso
    reading = national.reading(key, hs, date.fromisoformat(DATE), value=100000)
    mode, comparison = market_value.amounts(reading, 100000)
    en = market_chat.query(f"Value test {iso} {hs} {DATE} customs AED 100000", None)
    ar = market_chat.query(f"اختبار الرسوم {iso} {hs} {DATE} القيمة الجمركية ١٠٠٬٠٠٠ درهم", None)
    assert en == ar
    tag, reply, extra = en
    assert tag == "market_detail" and extra.get("tariff") == reading["link"]
    assert "value=" not in extra["tariff"] and "customs AED" not in json.dumps(extra)
    if iso == "JO":
        assert mode == "withheld" and comparison is None and "No AED comparison" in reply[0]
    elif iso == "ID":
        assert mode == "general_only" and "Product rule unconfirmed" in reply[0]
    elif iso == "CR":
        assert mode == "treaty_only" and "Historical reference" in reply[0]
    else:
        assert mode == "dated_pair" and "Ordinary duty" in reply[0]
        if iso == "CL":
            assert reading["chile"]["pair"]["normal"] == reading["general_pct"] == 6
            assert reading["comparison"]["general"]["reference_kind"] == "dated"
    if comparison is not None:
        amount = f"{comparison['difference_aed']:,.2f}"
        assert "difference AED " + amount in reply[0] and amount in reply[1]


@pytest.mark.parametrize(
    "text,expect",
    [
        ("Value test IN 33049990 2026-12-29 customs AED 100000", "historical gap"),
        ("Duty test KH 85165000 2025-12-29 customs 100000", "35,000.00"),
        ("Duty test KH 85165000 2026-01-04 customs 100000", "15,000.00"),
        ("Duty test KH 85165000 2026-04-01 customs 100000", "difference AED 0.00"),
        ("Value test KH 72159091 2026-01-06 customs AED 100000", "No AED comparison"),
        ("Value test KH 24041100 2026-12-29 customs AED 100000", "NACD"),
        ("Value test NZ 3304990019D 2027-01-15 customs AED 100000", "Published scenario"),
        ("Value test KH 330499 2026-12-29 customs AED 100000", "full 8-digit"),
        ("Value test KH 33049920 2026-12-29 customs AED 1.001", "Example"),
        ("Value test KH 33049920 2026-12-29 customs USD 100000", "Example"),
        ("Value test KH 33049920 2026-12-29 customs AED 10 USD", "Example"),
        ("Value test KH 33049920 2026-12-29 customs 0", "Example"),
        ("Value test KH 33049920 2026-02-30 customs 9999", "Example"),
        ("Value test KH 33049920 2026-12-29 customs AED 100000 FOB 90000", "Example"),
        ("Value test KH 33049920 2026-12-29 customs 999999999999999", "Example"),
    ],
)
def test_no_implicit_currencies_dates_suffixes_or_live_pricing(text, expect):
    tag, pair, extra = market_chat.query(text, None)
    assert tag == "market_detail" and expect in pair[0]
    assert "price_aed" not in json.dumps(extra) and "customs_value" not in json.dumps(extra)


def test_read_only_chat_route_keeps_private_assumptions_out_of_the_case(room):  # noqa: F811
    key = act(room, "studio", "shipment")["case_id"]
    before = state(room, key=key)["case"]
    for text in (
        "Value test KH 33049920 2026-12-29 customs AED 123,456.78",
        "اختبار الرسوم KH ٣٣٠٤٩٩٢٠ ٢٠٢٦-١٢-٢٩ القيمة الجمركية ١٢٣٤٥٦٫٧٨ درهم",
    ):
        answer = talk(room, text)["messages"][-1]
        assert "43,209.87" in answer["en"] and "43,209.87" in answer["ar"]
        assert "123456" not in answer["tariff"]
    assert before == state(room, key=key)["case"]
