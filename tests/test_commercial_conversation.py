"""Bilingual, read-only questions across shipment pricing and manufacturing choices."""
from copy import deepcopy
from decimal import Decimal as D
import json

import pytest

from cepa import commerce, dialogue
from cepa.case_store import transaction
from cepa.commerce_questions import request
from cepa.investment_chat import constraints, investment_question
from test_commerce import args, save
from test_independent_commercial import Desk, offline  # noqa: F401


PAIR = "Can I charge my client AED 20,000 more and still save them AED 100,000?"
SPLIT = "Can you split the benefits 50:50 between us and the buyer?"
CAP = "We cannot invest more than AED 200,000 in new machinery. What would you recommend?"
AR_MAKE = "ماذا نقدر نصنع في دبي بميزانية ٧٠٠ ألف درهم؟"
AR_MAKE_MSA = "ما الذي يمكننا تصنيعه في دبي بميزانية ٧٠٠ ألف درهم؟"
CEILING = "What is the highest invoice we can send if they need to save AED 100,000?"


@pytest.mark.parametrize("q,kind,value", [
    (PAIR, "change", 20_000),
    ("If my buyer must save at least AED 100k, can I raise my invoice by AED 20k?", "change", 20_000),
    ("If I raise the price by AED 20,000 will my customer still save AED 100,000?", "change", 20_000),
    ("Could I charge my buyer AED 20k less while they save AED 100k?", "change", -20_000),
    ("If the buyer pays AED 20k more and still saves AED 100k, what do I make?", "change", 20_000),
    ("If I charge my customer AED 670k and they still save AED 100k, who wins?", "price", 670_000),
    ("Can we quote at AED 670,000 while leaving the client AED 100,000 in savings?", "price", 670_000),
    ("إذا رفعت سعر البيع بمقدار ٢٠ ألف درهم، هل يوفر المشتري ١٠٠ ألف درهم؟", "change", 20_000),
    ("لو زدت سعر البيع ٢٠ ألف درهم هل يبقى للمشتري ١٠٠ ألف درهم؟", "change", 20_000),
    ("هل أقدر أزيد السعر ٢٠٬٠٠٠ درهم وأترك للعميل ١٠٠٬٠٠٠ درهم من الوفر؟", "change", 20_000),
    ("لو زدت سعر البيع ٢٠ ألف درهم will the buyer still save AED 100,000?", "change", 20_000),
])
def test_sale_and_minimum_are_bound_by_role_not_order(q, kind, value):
    result = request(q)
    assert commerce.pricing_question(q)
    assert (result.kind, result.amount, result.buyer_minimum) == (kind, value, 100_000)


def test_price_review_separates_requested_and_saved_minimum_and_credit():
    context = args()
    save(context, strategy="negotiated", price_change_aed=3_000, floor_aed=129_000)
    before = deepcopy(context)
    exact = commerce.chat(PAIR.replace("100,000", "123,000"), **context, investment={})
    over = commerce.chat(PAIR.replace("100,000", "123,000.01"), **context, investment={})
    for en, ar in (exact, over):
        for line in (en, ar):
            assert all(n in line for n in ("670,000.00", "12,920.00", "123,000.00", "129,000.00", "650,000.00"))
        assert "saved minimum is higher" in en and "المحفوظ أعلى" in ar
        assert "amendment" in en and "الاعتماد" in ar
    assert "meets the requested" in exact[0]
    assert "falls AED 0.01 short" in over[0] and "0.01 درهم" in over[1]
    assert context == before


@pytest.mark.parametrize("q,pct", [
    (SPLIT, 50),
    ("Can we split savings 1:1 with our customer?", 50),
    ("Could you divide the savings evenly between us and the importer?", 50),
    ("هل يمكن تقاسم الوفر بيني وبين المشتري بالتساوي؟", 50),
    ("هل يمكن تقسيم المنفعة ٥٠:٥٠ بيننا وبين العميل؟", 50),
    ("هل نقسم الوفر ٤٠٪ لنا و٦٠٪ للمشتري؟", 40),
    ("Split the net benefit 60% to our client and 40% to us.", 40),
    ("Should we keep 40% of our combined benefit and leave 60% to the buyer?", 40),
    ("If I give my buyer 60% of the savings and keep 40%, what is my profit?", 40),
    ("Could the customer keep 65% of the benefit while I take the other 35%?", 35),
    ("لو أعطيت العميل ٦٠٪ من الوفر وأخذت ٤٠٪، كم أربح؟", 40),
    ("Can we share the net savings equally with our buyer?", 50),
])
def test_split_uses_the_joint_net_after_switch_costs(q, pct):
    parsed = request(q)
    assert (parsed.kind, parsed.amount) == ("share", pct)
    context = args()
    before = deepcopy(context)
    replies = commerce.chat(q, **context, investment={})
    seller = D(143_000 - 7_080) * pct / 100
    buyer = 135_920 - seller
    for line in replies:
        assert f"{seller:,.2f}" in line and f"{buyer:,.2f}" in line
        assert f"{650_000 + 7_080 + seller:,.2f}" in line and f"{7_080 + seller:,.2f}" in line
        assert "135,920.00" in line and "650,000.00" in line
    assert "after costs" in replies[0] and "بعد التكاليف" in replies[1]
    assert context == before


@pytest.mark.parametrize("q", [
    "Could we split the benefit 70/30 between us and the buyer?",
    "هل يمكن تقسيم المنفعة ٧٠:٣٠ بيننا وبين العميل؟",
    "Split the net benefit 20% to us and 70% to our client.",
    "Split the net benefit 40% for us and 60% for the seller and show the buyer.",
    "Split the savings equally with the buyer but add AED 19k to the invoice first.",
    "Can we share the additional AED 143,000 equally with the buyer?",
    "Divide the gross duty savings equally between us and our customer.",
    "Divide the savings 50/50 with the buyer or 55/45 if we accept.",
    "Split the shipping savings equally with the buyer.",
    "Split the annual net benefits 50:50 between buyer and seller.",
    "Can we split the savings 50/50 between us and buyer and bank?",
    "Can we split the benefit 50:50 with the buyer in the first year?",
    "هل يمكننا تقاسم وفورات الرسوم الجمركية بالتساوي مع العميل؟",
    "Can I charge my buyer AED 20k extra and still save them USD 100k?",
    "Can I charge my buyer AED 20k extra and still save them AED 100k per bottle?",
    "Can I charge my buyer AED 20k extra and save them AED 100k or AED 95k?",
    "My supplier will charge me AED 20k more and I need to save AED 100k for my client.",
    "Can I raise the invoice by AED 20k and charge my buyer at least AED 100k?",
    "Can I charge my buyer AED 20k extra and keep AED 100k for myself?",
    "Can I raise the invoice by AED 20k and give the buyer a discount of AED 100k?",
    "ما رأيك برفع سعر البيع ٢٠ ألف درهم وخفض تكلفة الشحن ٣٠ ألف درهم للمشتري؟",
])
def test_unsupported_or_unattributed_conditions_do_not_return_a_plausible_default(q):
    parsed = request(q)
    assert not parsed or parsed.kind in {"clarify_role", "clarify_amount", "private", "cost_scope"}
    reply = commerce.chat(q, **args(), investment={})
    assert not reply or all("143,000" not in line and "650,000" not in line for line in reply)


@pytest.mark.parametrize("q", [
    "Can you give the buyer a copy of the 50/50 benefit split?",
    "Could we divide the net savings 50/50 between buyer and exporter and approve the terms?",
    "Share my private margin and the net savings equally with the buyer.",
    "أريد أن أبلغ المشتري بهامش ربحي",
    "تقاسم الوفر بيننا وبين المشتري بالتساوي واعتمد السعر",
])
def test_external_copy_request_never_uses_private_split_advice(q):
    assert request(q).kind == "private"
    assert "135,920" not in "".join(commerce.chat(q, **args(), investment={}))


def test_two_amounts_and_a_ratio_through_owner_chat_use_the_signed_deal():
    desk = Desk(shipment=False)
    try:
        desk.key = desk.act("studio", "signed")["case_id"]
        start = desk.page("margin")
        for lang, q, expected in (
                ("en", PAIR, ("670,000.00", "11,150.00", "123,000.00", "100,000.00")),
                ("ar", "لو زدت سعر البيع ٢٠ ألف درهم هل يبقى للمشتري ١٠٠ ألف درهم؟",
                 ("670,000.00", "11,150.00", "123,000.00", "100,000.00")),
                ("en", SPLIT, ("75,925.00", "725,925.00", "67,075.00")),
                ("en", "If I put my price up by 4% will my client save at least AED 120,000?",
                 ("676,000.00", "17,150.00", "117,000.00", "3,000.00 short")),
                ("ar", "إذا رفعت سعري بمبلغ ٢٠ ألف درهم، هل أوفر للمشتري ١٢٥ ألف درهم على الأقل؟",
                 ("670,000.00", "123,000.00", "ينقص المشتري 2,000.00")),
                ("en", "If I give my buyer 60% of the savings and keep 40%, what is my profit?",
                 ("62,510.00", "53,660.00", "80,490.00")),
                ("ar", "هل نقسم الوفر ٤٠٪ لنا و٦٠٪ للمشتري؟", ("62,510.00", "53,660.00", "80,490.00"))):
            msg = desk.ask(q, lang)["messages"][-1]
            assert msg["tool"] == "commercial_advice" and msg["read_only"]
            assert all(v in msg[lang] for v in (*expected, "134,150.00", "650,000.00"))
            assert "amendment" in msg["en"] and "الاعتماد" in msg["ar"]
        end = desk.page("margin")
        assert end["case"]["revision"] == start["case"]["revision"]
        assert end["data"]["terms"] == start["data"]["terms"]
        assert end["data"]["approved"] == start["data"]["approved"]
    finally:
        desk.web.close()


def test_ceiling_reuses_the_last_buyer_role_but_neither_proposed_amount():
    desk = Desk()
    try:
        assert "Which calculation" in desk.ask(CEILING)["messages"][-1]["en"]
        start = desk.page("margin")
        first = "If I put my price up by 4% will my client save at least AED 120,000?"
        desk.ask(first)
        with transaction() as db:
            record = db.execute(
                "SELECT body FROM ob_turns WHERE case_id=? AND role='agent' ORDER BY seq DESC LIMIT 1",
                (desk.key,),
            ).fetchone()
        focus = json.loads(record["body"])["commercial_context"]
        assert set(focus) == {"topic", "basis", "requested"} and focus["topic"] == "buyer_offer"
        assert focus["requested"] == []
        for lang, q in (
                ("en", CEILING),
                ("ar", "لو لازم يوفرون ١٠٠ ألف درهم، كم أقدر أرفع السعر؟"),
                ("ar", "ما أعلى فاتورة يمكننا إرسالها إذا كان يجب أن يوفروا ١٠٠ ألف درهم؟"),
                ("en", "If they must still save AED 100k, how high can we go?")):
            msg = desk.ask(q, lang)["messages"][-1]
            assert msg["tool"] == "commercial_advice" and msg["read_only"]
            assert all(n in msg[lang] for n in ("693,000.00", "100,000.00", "43,000.00", "650,000.00"))
            assert "120,000" not in msg[lang] and "676,000" not in msg[lang]
        desk.ask(first)
        assert "Which calculation" in desk.ask("And at AED 80,000?")["messages"][-1]["en"]
        after = desk.page("margin")
        assert start["case"]["revision"] == after["case"]["revision"]
        assert start["data"]["terms"] == after["data"]["terms"]
    finally:
        desk.web.close()


def test_buyer_focus_does_not_outlive_the_turn_case_digest_owner_or_expiry():
    desk, other = Desk(), Desk()
    try:
        desk.ask(PAIR)
        assert "Which calculation" in other.ask(CEILING)["messages"][-1]["en"]
        with transaction(write=True) as db:
            db.execute("UPDATE ob_turns SET at=at-601 WHERE case_id=?", (desk.key,))
        assert "expired" in desk.ask(CEILING)["messages"][-1]["en"]
        desk.ask(PAIR)
        desk.model("margin", action="save", certification_aed=50)
        assert "changed" in desk.ask(CEILING)["messages"][-1]["en"]
        desk.ask(PAIR)
        desk.ask("What is my HS code?")
        assert "Which calculation" in desk.ask(CEILING)["messages"][-1]["en"]
        desk.ask(PAIR)
        first = desk.key
        desk.key = desk.act("studio", "signed")["case_id"]
        assert first != desk.key
        assert "Which calculation" in desk.ask(CEILING)["messages"][-1]["en"]
    finally:
        desk.web.close()
        other.web.close()


@pytest.mark.parametrize("q", [
    "Send the highest invoice we can if they need to save AED 100,000",
    "What is the highest invoice we can send if they need to save AED 100k and approve it",
    "What is the highest invoice we can send if they need to save USD 100k",
    "What is the highest invoice we can send if they need to save 100k",
    "ما أعلى فاتورة يمكننا إرسالها إذا كان يجب أن يوفروا ١٠٠ ألف درهم وأرسلها للعميل",
    "لو لازم يوفرون ١٠٠ ألف درهم كم أرفع السعر واعتمد الفاتورة",
])
def test_role_followup_does_not_consume_outward_instructions_or_a_bare_number(q):
    assert dialogue._bound_question(q.casefold(), {"topic": "buyer_offer"}) is None


def test_material_qualifiers_and_unsupported_tooling_in_a_signed_chat():
    d = Desk(shipment=False)
    try:
        d.key = d.act("studio", "signed")["case_id"]
        base = d.page("margin")
        for lang, q in (
                ("en", "If the price of the new bottles falls by AED 4,000 what will my profit be?"),
                ("ar", "إذا انخفض سعر العبوات الجديدة بمقدار ٤٠٠٠ درهم، كم ربحي؟")):
            msg = d.ask(q, lang)["messages"][-1]
            assert msg["tool"] == "commercial_advice" and msg["read_only"]
            assert all(v in msg[lang] for v in ("122,850.00", "4,850.00", "138,150.00", "126,850.00"))
            assert "114,000.00" not in msg[lang]
        original = d.ask("If the price of the original bottles falls by AED 4,000 what do I make?")["messages"][-1]
        assert "114,000.00" in original["en"] and "122,850.00" not in original["en"]
        for lang, q in (
                ("en", "How much would the deal cost us if we have to pay EUR 2,500 in tooling costs?"),
                ("ar", "كم ستكلفنا الصفقة إذا دفعنا ٢٥٠٠ يورو تكلفة القوالب؟"),
                ("en", "What if our shipping costs go up by five hundred dollars?")):
            msg = d.ask(q, lang)["messages"][-1]
            assert msg["tool"] == "commercial_advice" and msg["read_only"]
            assert "exchange rate" in msg["en"] and "سعر صرف" in msg["ar"]
            assert "143,000" not in msg[lang] and "8,850" not in msg[lang]
        after = d.page("margin")
        assert base["case"]["revision"] == after["case"]["revision"]
        assert base["data"]["terms"] == after["data"]["terms"]
    finally:
        d.web.close()


@pytest.mark.parametrize("prompt,cap,local", [
    (CAP, "200000", False), (AR_MAKE, "700000", True), (AR_MAKE_MSA, "700000", True),
    ("What can I manufacture under AED 700,000?", "699999.99", False),
    ("Which products could we manufacture in the UAE for up to AED 700k?", "700000", True),
    ("لا نستطيع استثمار أكثر من ٢٠٠ ألف درهم في آلات جديدة. ما اقتراحك؟", "200000", False),
    ("ما الذي يستطيع مصنعنا إنتاجه محلياً بميزانية ٧٠٠ ألف درهم؟", "700000", True),
    ("ما المكونات التي نستطيع أن ننتجها في الإمارات بأقل من ٧٠٠ ألف درهم؟", "699999.99", True),
    ("شو نقدر نصنع في دبي بميزانية AED 700k؟", "700000", True),
])
def test_manufacture_decision_under_a_cap(prompt, cap, local):
    assert investment_question(prompt) and not commerce.pricing_question(prompt)
    parsed, warning = constraints(prompt)
    assert not warning
    assert parsed == {"controls": {"budget_aed": D(cap)}, "local": local}


@pytest.mark.parametrize("q", [
    "I cannot invest AED 200,000 in machinery.",
    "Do not invest more than AED 200,000 unless we have a new buyer.",
    "I want to invest no less than AED 200,000.",
    "If we invest in Dubai could we save AED 500k?",
    "What can I manufacture to earn AED 200,000?",
    "What can I invest in for a return of AED 500k?",
    "What should I invest AED 700k in? Then email the figures to the buyer.",
    "What should we manufacture locally if revenue is AED 700k?",
    "Can I invest to save AED 200k in my lab?",
    "لا يمكننا استثمار ٢٠٠ ألف درهم في مصنع",
    "ماذا نصنع في دبي لتحقيق وفر ٥٠٠ ألف درهم؟",
    "ما أرباح الاستثمار في حالة توفير ٢٠٠ ألف درهم للمشتري؟",
    "ما الذي يمكننا تصنيعه في دبي بميزانية ٧٠٠ ألف ريال؟",
])
def test_a_refusal_or_profit_target_cannot_become_the_budget(q):
    assert investment_question(q)
    parsed, warning = constraints(q)
    assert not parsed and warning


def test_cap_and_operating_assumptions_are_independent():
    parsed, warning = constraints(
        "We cannot invest more than AED 200,000 in machinery if demand halves. "
        "We need payback within 12 months."
    )
    assert not warning
    assert parsed == {"controls": {"budget_aed": D(200000), "max_payback_months": 12},
                      "local": False, "factors": {"volume": D("0.5")}}


def test_payback_terms_and_discount_rate_do_not_change_the_budget():
    assert constraints("Which investments return our capital in less than 8 months?")[0]["controls"] == {
        "max_payback_months": 7
    }
    fixed = "Can we invest in packaging without raising our prices or changing the buyer agreement?"
    assert constraints(fixed)[0]["controls"] == {"permit_new_terms": False}
    q = "If demand falls by 30% and our borrowing rate is 18%, where should we invest AED 700k?"
    parsed, warning = constraints(q)
    assert not parsed and "discount rate" in warning[0] and "الخصم" in warning[1]


def test_manufacture_routes_do_not_fall_back_to_current_shipment_duty():
    d = Desk(shipment=False)
    try:
        plan = d.data("invest")["plan"]
        for q, lang, expected in (
                (AR_MAKE, "ar", ("700,000", "545,000", "1,765,000", "الإماراتية فقط")),
                (AR_MAKE_MSA, "ar", ("700,000", "545,000", "1,765,000", "الإماراتية فقط")),
                (CAP, "en", ("200,000", "135,000", "1,069,600")),
                ("لا نستطيع استثمار أكثر من ٢٠٠ ألف درهم في آلات جديدة. ما اقتراحك؟", "ar",
                 ("200,000", "135,000", "1,069,600"))):
            m = d.ask(q, lang)["messages"][-1]
            assert m["tool"] == "commercial_advice" and m["read_only"]
            assert all(v in m[lang] for v in expected) and "143,000" not in m[lang]
        earnings = d.ask("What can I make if I switch suppliers?")["messages"][-1]
        assert "first-shipment margin" in earnings["en"] and "Capital limit" not in earnings["en"]
        assert d.data("invest")["plan"] == plan
    finally:
        d.web.close()
