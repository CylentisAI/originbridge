"""Commercial what-ifs through the same owner-scoped chat as the handset.

Amounts below use the classroom terms only. The independent ledger audit
in test_independent_commercial covers the underlying non-demo assumptions.
"""
from copy import deepcopy

import pytest

from cepa import commerce, investment
from cepa.case_store import transaction
from cepa.commerce_screen import analyse, defaults
from cepa.investment_chat import apply, constraints
from test_commerce import DAY, args, save
from test_independent_commercial import Desk, offline  # noqa: F401
from test_investment import prepared, products  # noqa: F401


@pytest.mark.parametrize(
    "prompt, expected",
    [
        ("If freight increases by AED 7,300, how much profit do I keep?", ("7,080", "135,700", "128,620")),
        ("Our certification fee rises by AED 5,180. How does this affect my margin?", ("12,260", "130,740")),
        ("Our supplier increased the packaging price by AED 7,820. What will I earn?", ("132,900", "14,900")),
        ("The supplier is raising its price by AED 8,210. What is my margin?", ("133,290", "15,290")),
        ("If I pay my supplier an extra AED 3,125, what margin do I make?", ("3,125", "10,205")),
        ("What if I pay AED 3,009 more for the packaging? What is my margin?", ("3,009", "10,089")),
        ("Suppose the new supplier charges me AED 7,100 less, what is my margin?", ("117,980", "20.00")),
        ("If tooling increases by AED 500, what is my margin?", ("7,580",)),
        ("اذا زاد الشحن ١٥٠٠ درهم كم أربح؟", ("141,500", "134,420")),
        ("زاد سعر المورد بمقدار ٨٧٥٠ درهم. كيف يؤثر هذا على هامش ربحي؟", ("133,830", "15,830")),
        ("إذا انخفض سعر المورد ٧٠٠٠ درهم كم أربح؟", ("118,080", "80.00")),
    ],
)
def test_costs_do_not_increase_the_invoice_or_overwrite_the_source(prompt, expected):
    context = args()
    before = deepcopy(context)
    en, ar = commerce.chat(prompt, **context, investment={})
    for line in (en, ar):
        assert "650,000.00" in line
        assert all(n in line for n in expected)
    assert "Nothing changed" in en and "لم يتغيّر" in ar
    assert before == context


@pytest.mark.parametrize(
    "q",
    [
        "Our buyer will not agree to a price rise of AED 23,000. How much profit?",
        "What if my buyer refuses to pay AED 10,250 more? How much do I make?",
        "My buyer will not pay AED 10,250 more. What is my margin?",
        "My customer won’t pay an extra AED 10250. How much profit would I make?",
        "The buyer rejects a selling price of AED 660,250. What is my margin?",
        "لن يدفع المشتري ١٠٢٥٠ درهم زيادة. كم هامش الربح؟",
        "I don't want to raise the price by AED 10,000. What is my margin?",
        "لا أريد رفع سعر البيع بمقدار ١٠٠٠٠ درهم. ما هو هامش الربح؟",
        "Do not increase my price. How much am I actually making?",
    ],
)
def test_rejected_price_is_not_treated_as_agreed_revenue(q):
    context = args()
    save(context, strategy="negotiated", price_change_aed=24000)
    en, ar = commerce.chat(q, **context, investment={})
    assert "unchanged" in en and "falls by AED 7,080.00" in en and "7,080.00" in ar


@pytest.mark.parametrize(
    "q",
    [
        "What if the supplier price increases to AED 130,000, what is my margin?",
        "If freight and insurance go up by AED 300 what profit do I keep?",
        "If the supplier raises the price by AED 5 per bottle what is my margin?",
        "How much do I save if certification rises by AED 50 or AED 80?",
        "If the supplier discounts AED 8,000 and freight rises by AED 50, what's my margin?",
        "My supplier refuses to raise its price by AED 5000. How much profit do I make?",
        "What if my buyer wants 10% of the duty saving? What is my margin?",
        "Will I profit with a 5% discount or 10% promotion for my buyer?",
        "If I change my price by AED 40 less or more what's my margin?",
        "If I pay AED 20,000 more for the cartons, how much profit will I earn?",
        "If the supplier cuts its price by AED 150,000 what is my margin?",
        "If the freight falls by AED 50, how much will I keep?",
    ],
)
def test_unresolved_costs_do_not_fall_back_to_a_default_saving(q):
    en, ar = commerce.chat(q, **args(), investment={})
    assert all(s not in en + ar for s in ("143,000", "7,080", "650,000", "135,920"))
    assert "proposed selling price" not in en


def test_discount_percentage_and_annual_floor_are_recomputed_at_real_precision():
    context = args()
    for q, figures in (
        ("What if my buyer wants a 7% discount? How much do I make?", ("604,500", "52,580", "188,500")),
        (
            "The buyer needs to save AED 80,000 annually on five orders. How much can I charge?",
            ("777,000", "80,000", "16,000"),
        ),
        (
            "The buyer needs to save AED 80,000 annually on three orders. How much can I charge?",
            ("766,333.33", "80,000.01", "26,666.67"),
        ),
        ("What is my margin if the buyer pays AED 11,872 more?", ("661,872", "4,792")),
    ):
        for response in commerce.chat(q, **context, investment={}):
            assert all(v in response for v in figures), response
    en, ar = commerce.chat(
        "Can you compare margin now under DDP and if we switched to FOB?", **context, investment={}
    )
    assert "DDP" in en and "FOB" in ar and "customs basis" in en and "7,080" not in en


def test_cost_hypothesis_is_confined_to_a_read_only_material_and_stays_private():
    c = args()["case"]
    terms = defaults(c, DAY).model_copy(update={"place": "Jebel Ali", "assumptions_confirmed": True})
    trial = analyse(c, terms, DAY, fast=True, source_delta=("offer", -7100))
    assert trial["selected"]["exporter_delta_aed"] == 20
    assert not trial["can_approve"] and trial["proposal"]["basis"] == "hypothesis"
    with pytest.raises(ValueError):
        analyse(c, terms, DAY, fast=False, source_delta=("offer", 1))


@pytest.mark.parametrize(
    "language, asking, follow",
    [
        (
            "en",
            "Leave my buyer AED 37,250 better off. How high can my price go?",
            "And if I leave them 42000 instead?",
        ),
        ("ar", "بكم يمكنني رفع سعر البيع مع توفير ٣٧٢٥٠ درهم للمشتري؟", "ولو كان توفير المشتري ٤٢٠٠٠ درهم؟"),
    ],
)
def test_one_owner_one_buyer_two_prices(language, asking, follow):
    desk = Desk()
    before = desk.data("margin")["terms"]
    assert "755,750.00" in desk.ask(asking, language)["messages"][-1][language]
    turn = desk.ask(follow, language)["messages"][-1]
    assert turn["tool"] == "commercial_advice" and turn["read_only"]
    assert all(x in turn[language] for x in ("751,000", "42,000", "650,000"))
    assert desk.data("margin")["terms"] == before
    desk.web.close()


def test_same_material_two_cost_bases_and_expiry():
    desk = Desk()
    asking = "New packaging costs AED 8,750 extra. How does that change my margin?"
    first = desk.ask(asking)["messages"][-1]["en"]
    assert "8,750" in first and "15,830" in first and "658,750" not in first
    second = desk.ask("On top of the current offer.")["messages"][-1]["en"]
    assert "15,830" in second and "126,750" not in second
    desk.ask(asking)
    assert "15,830" not in desk.ask("التكلفة الأصلية", "ar")["messages"][-1]["ar"]
    desk.ask(asking)
    with transaction(write=True) as db:
        db.execute("UPDATE ob_turns SET at = at - 601 WHERE case_id=?", (desk.key,))
    assert "expired" in desk.ask("The original cost")["messages"][-1]["en"]
    desk.web.close()


def test_saved_assumptions_invalidate_the_buyer_comparison():
    desk = Desk()
    desk.ask("What is my maximum invoice if the buyer saves AED 50,000?")
    desk.model("margin", action="save", certification_aed=10)
    assert "changed" in desk.ask("And if I leave them 42000 instead?")["messages"][-1]["en"]
    desk.web.close()


@pytest.mark.parametrize(
    "lang,q1,q2",
    [
        ("en", "How should I invest AED 980,000 in manufacturing?", "And at AED 700,000?"),
        ("ar", "عندي ٩٨٠ ألف درهم للاستثمار في التصنيع. ماذا تنصح؟", "ولو صار المبلغ ٧٠٠ ألف درهم؟"),
    ],
)
def test_investment_question_keeps_the_capital_role_without_mutating_the_plan(lang, q1, q2):
    desk = Desk(shipment=False)
    plan = desk.data("invest")["plan"]
    assert "780,000" in desk.ask(q1, lang)["messages"][-1][lang]
    reply = desk.ask(q2, lang)["messages"][-1]
    assert reply["tool"] == "commercial_advice"
    assert all(num in reply[lang] for num in ("700,000", "545,000", "1,765,000"))
    assert desk.data("invest")["plan"] == plan
    desk.web.close()


def test_four_contiguous_changes_keep_active_limits_until_the_owner_starts_a_new_question():
    desk = Desk(shipment=False)
    state = desk.data("invest")["plan"]

    def ask(prompt):
        msg = desk.ask(prompt)["messages"][-1]
        assert msg["tool"] == "commercial_advice"
        return msg["en"]

    assert "UAE options only" in ask("We have AED 1.6 million to invest. What should we make locally?")
    assert "Capital limit AED 900,000" in ask("What if I can spend only AED 900,000 instead?")
    ask("How should I invest AED 3 million if my annual shipment volume is halved?")
    s = ask("What if my required payback is within 8 months?")
    assert all(v in s for v in ("3,000,000", "50%", "8 months", "90,000")) and "UAE options" not in s
    s = ask("What if we do not raise selling prices?")
    assert all(v in s for v in ("3,000,000", "50%", "8 months", "Existing buyer terms", "Keep current"))
    assert desk.data("invest")["plan"] == state
    desk.web.close()


@pytest.mark.parametrize(
    "prompt",
    [
        "How should I invest AED 3 million if my annual shipment volume is halved?",
        "What should I invest AED 3 million in if my demand halves?",
        "What if orders fall by 50%? I have AED 3m to invest.",
        "لدينا ٣ ملايين درهم للاستثمار في التصنيع فماذا نفعل إذا انخفض حجم الشحنات إلى النصف؟",
        "ما أفضل استثمار لو تراجع الطلب إلى النصف وميزانيتي ٣ ملايين درهم؟",
    ],
)
def test_smaller_annual_order_book_changes_the_optimum(products, prompt):
    baseline = deepcopy(products)
    en, ar = investment.answer(prompt, passports=products, day=DAY, saved={})
    for answer in (en, ar):
        assert all(x in answer for x in ("780,000", "954,800", "2,688,843.75", "14"))
        assert "2,394,800" not in answer
    assert baseline == products


@pytest.mark.parametrize(
    "prompt",
    [
        "Can I invest AED 3 million if I need to double demand?",
        "We could invest up to AED 980k, but we do not want to produce the bottles ourselves.",
        "We have AED 3 million to invest and demand triples.",
        "What is the best investment when I have only one worker?",
        "What if demand doubles just for fragrance and we invest AED 1.4 million?",
        "Our costs will increase, what should I invest AED 3 million in?",
        "How much to invest if the freight rate is unknown and waiting on a new buyer price?",
        "في ماذا نستثمر لو زادت الشحنات عدا منتج واحد؟",
        "I want to invest AED 1.6 million but my annual overhead must be below USD 85,000.",
        "What should I invest AED 3 million in if demand is down 110%?",
        "What can I invest AED 4 million in if my cost of capital rises by 2%?",
        "What if demand drops by 20% on one SKU only? Invest 3 million dirhams.",
        "Invest AED 3m with demand down 50% or 25%.",
    ],
)
def test_unknown_assumptions_cannot_be_replaced_with_default_projects(products, prompt):
    en, ar = investment.answer(prompt, passports=products, day=DAY, saved={})
    assert (
        "Modelled NPV" not in en
        and "Keep current" not in en
        and "صافي القيمة الحالية" not in ar
        and "أبقِ التوريد" not in ar
    )


def test_what_if_honours_fractional_and_project_limits(products):
    before = prepared(products)
    baseline = before.model_dump()
    question, error = constraints(
        "What should I invest AED 1.6m in if material costs rise by 10%, "
        "capacity drops 25%, demand halves and my cost of capital doubles to 22%?"
    )
    assert not error
    trial = apply(before, question, products)
    assert trial.controls.budget_aed == 1600000 and trial.controls.rate_pct == 22
    for proj, src in zip(trial.projects, before.projects):
        assert proj.capacity * 4 == src.capacity * 3
        assert proj.unit_cost_aed * 10 == src.unit_cost_aed * 11
    assert sorted(row.shipments for row in trial.lots) == [4, 6]
    assert before.model_dump() == baseline
    en, ar = investment.answer(
        "What should I invest in if demand drops 20%?", passports=products, day=DAY, saved={}
    )
    assert "whole shipments" in en and "شحنة كاملة" in ar
    en, ar = investment.answer(
        "I want to invest AED 1.6 million but my annual overhead must be below AED 85,000.",
        passports=products,
        day=DAY,
        saved={},
    )
    assert "84,999.99" in en and "84,999.99" in ar and "1,620,000" not in en


def test_arabic_payback_and_rejected_new_prices_do_not_default(products):
    en, ar = investment.answer(
        "أريد استثمار ٧٢٥ ألف درهم في التصنيع واسترداد رأس المال خلال ١١ شهراً.",
        passports=products,
        day=DAY,
        saved={},
    )
    assert "11 months" in en and "11 شهر" in ar and "725,000" in ar
    en, ar = investment.answer(
        "What is my best investment if the buyer rejects revised prices?",
        passports=products,
        day=DAY,
        saved={},
    )
    assert "Existing buyer terms" in en and "Buyer agreement needed" not in en


def test_only_current_questions_and_no_cross_owner_inheritance():
    desk = Desk(shipment=False)
    other = Desk(shipment=False)
    q = "What should I invest AED 3 million in if my demand halves?"
    desk.ask(q)
    alternative = "What if I can spend only AED 900,000 instead?"
    assert "at 50% of plan" not in other.ask(alternative)["messages"][-1]["en"]
    desk.ask("status")
    assert "at 50% of plan" not in desk.ask(alternative)["messages"][-1]["en"]
    desk.ask(q)
    desk.model("invest", action="save", controls={**desk.data("invest")["plan"]["controls"], "max_risk": 2})
    assert "changed" in desk.ask(alternative)["messages"][-1]["en"]
    for d in (desk, other):
        d.web.close()


def test_buyer_agreement_remains_distinct_from_a_refusal():
    message = "If my buyer agrees to pay AED 10,250 more, how much do I make?"
    en, ar = commerce.chat(message, **args(), investment={})
    for item in (en, ar):
        assert "660,250.00" in item and "3,170.00" in item


def test_hold_the_users_saved_invoice_during_cost_sensitivity():
    desk = Desk()
    desk.model(
        "margin",
        "save",
        strategy="negotiated",
        price_change_aed=-16250,
        manufacturing_aed=1241.55,
        shipments=6,
        minimum_margin_aed=-29000,
        place="Jebel Ali berth 9",
        assumptions_confirmed=True,
    )
    before = desk.data("margin")["terms"]
    for prompt, margin, buyer in (
        (
            "What happens to my margin on the saved proposal if certification rises by AED 1,125?",
            "25,696.55",
            "159,250",
        ),
        (
            "Keep my saved quote. What happens to my margin if freight rises by AED 7300?",
            "24,571.55",
            "151,950",
        ),
        (
            "My supplier increases its price by AED 2,550. What happens to my saved margin?",
            "27,121.55",
            "159,250",
        ),
    ):
        reply = desk.ask(prompt)["messages"][-1]["en"]
        assert all(x in reply for x in ("633,750", margin, buyer)), reply
    assert desk.data("margin")["terms"] == before
    desk.web.close()


def test_a_named_bid_is_not_a_negative_choice_and_a_conversation_is_not_approval():
    desk = Desk()
    desk.setup()
    first, second = desk.peer(), desk.peer(1)
    desk.quote(first, amount=128342, days=8)
    desk.quote(second, amount=121984, days=6)
    before = desk.shipment()
    for prompt in (
        "How much do I make if I do not choose Supplier B?",
        "What would I earn if I switched from A to B?",
        "How much do I make if I go with the more expensive supplier?",
        "كم أربح لو لم أختر المورد ب؟",
    ):
        row = desk.ask(prompt)["messages"][-1]
        assert "128,342" not in row["en"] and "121,984" not in row["en"], row
    prompt = "How much can I increase my price if I take Supplier A’s bid and leave the buyer AED 50,000 better off?"
    reply = desk.ask(prompt)["messages"][-1]["en"]
    assert "128,342" in reply and "743,000" in reply, reply
    reply = desk.ask("And at AED 45000 instead?")["messages"][-1]["en"]
    assert "128,342" in reply and "748,000" in reply and "121,984" not in reply, reply
    assert before["revision"] == desk.shipment()["revision"]
    assert not desk.mandate()["selected"]
    desk.say(first, "We withdraw the offer.")
    reply = desk.ask("And if I leave them AED 42,000 instead?")["messages"][-1]["en"]
    assert "days" not in reply and "121,984" not in reply and "128,342" not in reply, reply
    for item in [first, second, desk.web]:
        item.close()


def test_saved_what_if_reset_and_new_cap_are_not_shipment_terms():
    desk = Desk(shipment=False)
    desk.ask("What should I invest AED 3 million in if my demand halves?")
    saved = desk.ask("What if I ask you to use my saved settings instead?")["messages"][-1]["en"]
    assert "4,000,000" in saved and "1,620,000" in saved and "50% of plan" not in saved, saved
    refreshed = desk.ask("And if my capital limit is AED 700,000?")["messages"][-1]["en"]
    assert "545,000" in refreshed and "700,000" in refreshed, refreshed
    desk.web.close()


@pytest.mark.parametrize(
    "prompt",
    [
        "Our maximum annual operating expenses are AED 42,000. What is the best manufacturing investment?",
        "My operating budget is AED 42,000 a year. Which investment should I make?",
        "I have a combined capital and operating budget of AED 825,000. What should we invest in?",
        "We have AED 825,000 in total to invest, including first-year operations.",
        "Budget for manufacturing is AED 1.2 million. Operating costs are capped at AED 43,999 per year.",
        "I can spend at most AED 42,000 a year on operations. How should I invest in local production?",
        "ميزانية التشغيل السنوية ٤٢٠٠٠ درهم. ما أفضل استثمار في التصنيع؟",
        "إذا خفضت ميزانية التشغيل السنوية إلى ٤٢٠٠٠ درهم، ما أفضل استثمار؟",
        "لدينا ٨٢٥ ألف درهم للاستثمار شاملة تكاليف التشغيل للسنة الأولى. ما أفضل فرصة تصنيع؟",
        "Can I invest AED 500,000 and spend only AED 2400 monthly?",
    ],
)
def test_never_treat_an_annual_or_combined_budget_as_upfront_capital(prompt):
    desk = Desk(shipment=False)
    reply = desk.ask(prompt)["messages"][-1]
    assert reply["tool"] == "commercial_advice", reply
    assert "Separate the upfront capital" in reply["en"] and "رأس المال" in reply["ar"], reply
    assert "Capital limit AED" not in reply["en"]
    desk.web.close()


@pytest.mark.parametrize(
    "prompt",
    [
        "My annual fixed operating expenses are capped at AED42000 per year. What should I invest in?",
        "تكاليف التشغيل الثابتة السنوية لا تتجاوز ٤٢٠٠٠ درهم. ما أفضل استثمار في التصنيع؟",
    ],
)
def test_annual_fixed_cost_limit_remains_distinct_from_capital(products, prompt):
    for text in investment.answer(prompt, day=DAY, saved={}, passports=products):
        assert all(
            x in text for x in ("4,000,000", "42,000.00", "285,000", "1,262,800", "4,405,923.25")
        ), text


def test_interrupted_capital_question_never_reverts_to_supplier_spending():
    desk = Desk(shipment=False)
    desk.ask("Invest AED 950,000 in manufacturing if annual shipment volumes fall by 50%.")
    desk.ask("What if demand doubles instead?")
    desk.ask("What if we can spend only AED 650,000?")
    reset = desk.ask("What if we forget about all those changes and return to my saved assumptions?")
    assert "Capital limit AED 4,000,000" in reset["messages"][-1]["en"]
    desk.ask("How should I invest AED 700,000 in manufacturing?")
    desk.ask("What if demand halves?")
    desk.act("studio", "advance", {"hours": 26, "confirm": True})
    prompt = desk.ask("And if I can spend AED 600000?")["messages"][-1]
    assert prompt["tool"] == "commercial_advice" and prompt["read_only"]
    assert "supplier days" not in prompt["en"] and "extra cost" not in prompt["en"].lower()
    desk.web.close()


def test_absolute_arabic_rate_and_buyer_disclosure_requests():
    d = Desk(shipment=False)
    en = d.ask("ما أفضل استثمار إذا ارتفعت تكلفة رأس المال إلى ١٣٫٢٥٪؟", "ar")["messages"][-1]["en"]
    assert "13.25%" in en and "NPV" in en
    relative = d.ask("ما أفضل استثمار إذا ارتفعت تكلفة رأس المال بنسبة ١٣٫٢٥٪؟", "ar")["messages"][-1]["ar"]
    assert "صافي القيمة الحالية" not in relative
    before = d.shipment()
    for question in (
        "اعرض للعميل تكاليف التصنيع الخاصة بي وأسعار المورد وأرسل العرض.",
        "يرجى اعتماد السعر وإرسال العرض التجاري إلى العميل مباشرة.",
    ):
        msg = d.ask(question, "ar")["messages"][-1]
        assert "لم يُرسل" in msg["ar"] and "private" in msg["en"], msg
    assert before["revision"] == d.shipment()["revision"]
    d.web.close()
