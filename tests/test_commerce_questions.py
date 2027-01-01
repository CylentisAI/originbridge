"""Private buyer conversation across live quote changes and surcharge evidence.

All requests use the disposable test store and fictional suppliers. Reference
amounts below are computed from the input facts, separately from the ledger.
"""
from copy import deepcopy
from decimal import Decimal as D

import pytest

from cepa import commerce, investment, negotiation
from cepa.commerce_questions import one_aed, request
from cepa.commerce_screen import duty_condition, duty_context
from cepa.investment_engine import Portfolio
from test_commerce import DAY, args, margin, save
from test_investment import prepared, products  # noqa: F401  pytest fixture
from test_negotiation import A, B, CASES, Exporter


@pytest.mark.parametrize("kind,amount,question", [
    ("protect", "87500", "Leave my importer at least AED 87,500 better off. How high can our invoice go?"),
    ("protect", "87000", "How much more can I charge if the buyer needs to retain eighty-seven thousand dirhams?"),
    ("protect", "70000", "If my buyer has to save AED 70,000, how much can I add?"),
    ("protect", "75000", "احتاج أخلي للمستورد خمسة وسبعين ألف درهم من الوفر، بكم أقدر أزيد؟"),
    ("protect", "68000", "المشتري يطلب توفير ما لا يقل عن ٦٨ ألف درهم. بكم أبيع؟"),
    ("protect", "70000", "أريد ترك ٧٠ ألف درهم للمشتري، كم أقدر أرفع السعر؟"),
    ("protect", "64000", "Can I give my buyer at least AED 64k in savings?"),
    ("protect", "42123.45", "With an AED 42,123.45 floor for buyer savings, what's the most I can charge?"),
    ("change", "9812.37", "Can I add AED 9,812.37 to the invoice and stay under the LC?"),
    ("change", "8500", "ماذا لو زدت سعر البيع ٨٥٠٠ درهم، مين يكسب؟"),
    ("change", "-4200", "بكم يتغير هامشي إذا خفضت سعر البيع بمقدار ٤٢٠٠ درهم؟"),
    ("change", "10000", "من المستفيد لو رفعت السعر ١٠٠٠٠ درهم؟"),
    ("change", "28000", "How much would raising my invoice by AED 28k reduce the buyer's savings?"),
    ("change", "-4000", "What if I knock AED 4,000 off the invoice?"),
    ("price", "667210", "How does a final selling price of AED 667,210 change my margin?"),
    ("price", "663050", "If I repriced to AED 663,050 what would each side take home?"),
    ("price", "668500", "أبيع للعميل بسعر ٦٦٨٬٥٠٠ درهم، كم يطلع لي؟"),
    ("price", "655432.87", "What if we charge the importer AED 655,432.87?"),
    ("price", "650001", "If we agree an invoice total of AED650,001 what would that leave me?"),
    ("split", None, "Tell me how much my buyer is saving."),
    ("split", None, "I pay extra. How much is left for the buyer?"),
    ("split", None, "Show me the buyer saving and my margin."),
    ("split", None, "How much of this duty saving do I actually keep?"),
    ("split", None, "Do I lose money by switching to supplier A?"),
    ("split", None, "هل فعلا كل التوفير يروح للمستورد وأنا أتحمل التكلفة؟"),
    ("split", None, "شو يطلع لي لو مشيت مع المورد أ؟"),
    ("split", None, "لو اخترت B، who gets the savings?"),
    ("recover", None, "Is it even possible to recover my cost under the current letter of credit?"),
    ("recover", None, "الاعتماد المستندي الحالي يغطي زيادة السعر ولا أحتاج تعديل؟"),
    ("hold", None, "If I don't move my price, is there anything in it for me?"),
    ("hold", None, "How much would the buyer save if we kept the price flat?"),
    ("hold", None, "كم ربحي إذا لم أغيّر السعر؟"),
])
def test_one_clear_role_for_each_explicit_amount(kind, amount, question):
    parsed = request(question)
    assert parsed and parsed.kind == kind
    assert parsed.amount == (D(amount) if amount else None)
    assert commerce.pricing_question(question)


@pytest.mark.parametrize("question", [
    "What if I only have 9 days to Mumbai?",
    "Can you contact the buyer to negotiate a higher invoice?",
    "Show the quote expiry and margin impact of leaving at the last minute.",
    "Why 10% surcharge?",
    "Do the other supplier quotes have signed declarations?",
    "Which bid has the best profit?",
    "How much more does A charge than B?",
    "أرسل للمشتري عرضا بزيادة ٧٠ ألف درهم",
    "What should I invest in for local manufacturing?",
])
def test_avoid_intercepting_other_tools(question):
    assert not commerce.pricing_question(question)


@pytest.mark.parametrize("question", [
    "Buyer wants eighty grand. Can it work?",
    "How much should I raise the price if the buyer needs AED seventy five?",
    "If I hike my price to or by AED 10000 can they keep the discount?",
    "How high if the buyer wants AED 75k plus freight?",
    "The buyer needs an extra 80k of their own savings. What does that leave me?",
    "Does my buyer still save over AED 60k if it costs me AED 9k extra?",
    "Can the buyer and I split 70/30?",
    "If I keep 50% of the duty savings what do I make?",
    "كيف أقدر أخلي للمشتري ٥٠ ألف دولار؟",
    "If I increase price AED 640,000 who benefits?",
    "If I can keep AED 70,000 of the saving how much does the buyer get?",
    "If I raise my price AED 10,000 what do I make?",
    "Can I increase my invoice by AED 1,200 or more?",
    "If I charge the buyer AED.50?",
    "How much can I keep if my supplier raises their offer by AED 1300?",
    "If we pay an extra AED 15k to the supplier, what's my gain?",
    "If we sell at AED 10 per bottle what does it mean for my margin?",
    "If my buyer insists on AED 500,000 and I add AED 3,000, who saves?",
])
def test_no_default_answer_for_ambiguous_terms(question):
    assert request(question).kind in {"clarify_role", "clarify_amount"}
    en, ar = commerce.chat(question, **args(), investment={})
    assert "143,000" not in en + ar
    assert "7,080" not in en + ar


@pytest.mark.parametrize("raw", [
    "AED.50", "AED 1,2", "AED 0.100", "AED -5", "AED1k or USD 500", "AED 50 - 200", "AED 2.1M and six",
    "AED 10.99%", "70 ألف درهم أو ثمانون", "AED 5 and AED 10", "AED 7 per cent", "AED 2 million five hundred dirhams",
])
def test_ambiguous_money_is_never_a_smaller_number(raw):
    with pytest.raises(ValueError):
        one_aed(raw)


@pytest.mark.parametrize("question", [
    "Can you give the customer a copy of my private cost breakdown?",
    "Could you forward my margin details to the customer?",
    "Can you share my net margin with the customer?",
    "Would you tell the buyer my margin?",
    "هل ترسل للمشتري صافي ربحي؟",
])
def test_disclosure_question_does_not_show_or_send_costs(question):
    context = args()
    before = deepcopy(context)
    en, ar = commerce.chat(question, **context, investment={})
    assert context == before
    assert "private" in en and "لم يُرسل" in ar
    assert all(c not in en + ar for c in "0123456789")


def _both(ctx, question, *values):
    before = deepcopy(ctx)
    en, ar = commerce.chat(question, **ctx, investment={})
    assert before == ctx
    for value in values:
        formatted = f"{value:,.2f}"
        assert formatted in en and formatted in ar
    return en, ar


def test_replay_annual_contribution_counts_one_offs_once_and_respects_saved_surcharge():
    ctx = args()
    save(ctx, shipments=7, surcharge_pct=0, tooling_aed=1234.56, setup_aed=12.33, seller_risk_aed=38.90)
    cost = D(7080) + D("38.90")
    once = D("1234.56") + D("12.33")
    gross = D(650000) * D("0.20")
    annual = 7 * cost + once
    en, ar = _both(ctx, "How much do I keep per year?", annual, 7 * gross, 7 * gross - annual)
    assert "7 shipments" in en and "7 شحنة" in ar and "10%" not in en
    price_delta = gross - 87500
    _both(ctx, "How high can my invoice go if I leave the buyer at least AED 87,500 better off?",
          650000 + price_delta, 87500, price_delta - cost - once)


@pytest.mark.parametrize("limit,floor,ceiling", [
    (650000, 0, 650000), (665123, 0, 665123), (790000, 88000, 705000),
])
def test_credit_headroom_is_limited_by_both_buyer_and_document(limit, floor, ceiling):
    ctx = args()
    for key in ("shipment", "original_shipment"):
        for doc in ctx["case"][key]["supporting_docs"]:
            if doc["doc_type"] == "letter_of_credit":
                doc["doc_value_aed"] = limit
    question = ("What's the most I can charge under this LC if the buyer has to save AED 88,000?" if floor
                else "ما أقصى زيادة يسمح بها الاعتماد المستندي الحالي؟")
    change = ceiling - 650000
    en, ar = _both(ctx, question, ceiling, limit, 143000 - change, abs(change - 7080))
    assert "ceiling" in en and "سقف" in ar and "657,080" not in en
    if change:
        assert f"{change:,.2f}" in en
    else:
        assert "No room" in en and "لا مجال" in ar


def test_an_unrecorded_credit_ceiling_cannot_be_inferred_from_invoice():
    ctx = args()
    for key in ("shipment", "original_shipment"):
        ctx["case"][key]["supporting_docs"] = []
    en, ar = _both(ctx, "How much headroom under the current letter of credit?")
    assert "no recorded" in en and "لا يوجد" in ar and "650,000" not in en + ar


def test_live_offers_are_read_only_and_do_not_survive_withdrawal(monkeypatch):
    monkeypatch.setenv("ORIGINBRIDGE_DEMO", "1")
    x = Exporter()
    assert x.web.post(CASES + "/chat/focus", json={"case_id": x.key}).is_success

    def ask(question, included=(), excluded=()):
        before = x.read()
        desk = x.desk(question, "en")
        turn = x.chat(question)["messages"][-1]
        assert turn["tool"] == desk["tool"] == "commercial_advice"
        assert turn["en"] == desk["answer"]
        assert before["revision"] == x.read()["revision"]
        for lang in ("en", "ar"):
            assert all(f"{v:,.2f}" in turn[lang] for v in included)
            assert all(f"{v:,.2f}" not in turn[lang] for v in excluded)
        return turn["en"], turn["ar"]

    ask("How much do I get from Supplier B’s offer?", excluded=(7080, 143000))
    x.start()
    x.handset(A).offer(130410, 11)
    b = x.handset(B)
    b.offer(122634, 5)
    old = 118000
    extra_a, extra_b = 130410 - old, 122634 - old
    gross = D(650000) * D(".20") * D("1.10")
    shock = D("9812.37")
    en, ar = ask("If I add AED 9,812.37 to the invoice, can the buyer's credit cover it?",
                 (122634, 650000 + shock, shock - extra_b, gross - shock, gross - extra_b, 650000), (7080, extra_a))
    assert "amendment" in en and "تعديله" in ar
    assert "Assumed surcharge of 10%" in en and "رسم إضافي مفترض" in ar
    ask("How much do we make with Supplier A?", (extra_a, gross - extra_a), (extra_b, 7080))
    floor = D(75000)
    ask("احتاج أخلي للمستورد خمسة وسبعين ألف درهم من الوفر، بكم أقدر أزيد؟",
        (floor, gross - floor, 650000 + gross - floor, gross - floor - extra_b))
    ask("من المستفيد لو رفعت السعر ١١٬٤٠٠ درهم؟", (661400, 11400 - extra_b, gross - 11400, 650000))
    ask("If I take supplier C instead, how much do I make?", excluded=(extra_a, extra_b, 7080))
    b.say("We have to retract our quotation immediately.")
    ask("لو اخترت B، who gets the savings?", excluded=(extra_a, extra_b, 122634, 7080))
    ask("هالفلوس تدخل جيبي ولا جيب المستورد؟", (extra_a, gross - extra_a), (extra_b,))
    ask("What is my annual margin?", (extra_a * 12, (gross - extra_a) * 12, gross * 12))


def test_pending_supplier_evidence_suspends_the_old_price(monkeypatch):
    ctx = args()
    case = ctx["case"]
    case.update(negotiation={"id": "fake", "status": "active"}, target_line_id="BOM-04")
    row = {"eligible": False, "blocks": ["pending_evidence"], "names": ["Supplier B"],
           "total_aed": 122634, "extra_aed": 4634, "option_id": "b"}
    monkeypatch.setattr(negotiation, "active", lambda c: True)
    monkeypatch.setattr(negotiation, "commercial_context", lambda *a: {
        "option": row, "reason": "blocked", "status": "active", "selected": False})
    en, ar = _both(ctx, "What is my margin if I choose Supplier B?")
    assert "check" in en and not any(c.isdigit() for c in en + ar)
    assert commerce.forecast(case=case, saved={}, owner=ctx["owner"], day=DAY) is None


@pytest.mark.parametrize("code,state,prefix,other_hold", [
    ("25041010", "waived", "2504", False),
    ("28112200", "waived", "28112200", False),
    ("38011000", "waived", "3801", False),
    ("71023910", "conditional", None, True),
    ("58023000", "review", "58023000", True),
])
def test_optional_surcharge_never_overrides_waiver_or_uncertainty(code, state, prefix, other_hold):
    ctx = args()
    for key in ("shipment", "original_shipment"):
        ctx["case"][key].update(product_hs_code=code, supporting_docs=[], assessment_date=DAY.isoformat(),
                                 expected_shipment_date=DAY.isoformat())
    view = margin(ctx)
    scoped = view["evidence"]["national"]
    row = scoped["import_duty"]["sws"]
    assert row["state"] == state and row.get("prefix") == prefix
    assert row["effective_pct_for_case"] is None and "sources" not in row
    assert row["reviewed_from"] and row["reviewed_through"] == DAY.isoformat()
    assert scoped["assumed_surcharge_pct"] == 10 and scoped["surcharge_hold"]
    assert not view["available"] and "surcharge_hold" in view["issues"] and not view["can_approve"]
    en, ar = _both(ctx, "How much do I keep?")
    assert "zero" in en and "صفراً" in ar and "AED" not in en
    assert commerce.forecast(case=ctx["case"], saved={}, day=DAY) is None
    zero = save(ctx, surcharge_pct=0)
    assert not zero["evidence"]["national"]["surcharge_hold"]
    assert "surcharge_hold" not in zero["issues"]
    assert zero["available"] is not other_hold


def test_compact_levy_context_and_disclosure_follow_the_saved_assumption():
    ctx = args()
    model = save(ctx, surcharge_pct=6.25)
    compact = model["evidence"]["national"]
    sws = compact["import_duty"]["sws"]
    assert sws["state"] == "unmatched" and sws["effective_pct_for_case"] is None
    assert compact["assumed_surcharge_pct"] == 6.25
    expected = 650000 * D("0.20") * D("1.0625")
    en, ar = _both(ctx, "Is the buyer the only winner? What do I get out of it?", expected, expected - 7080)
    assert "Assumed surcharge of 6.25% on basic duty only" in en
    assert "رسم إضافي مفترض بنسبة 6.25٪" in ar
    for lang, marker, phrase in (("en", "Suggested message", "6.25%"), ("ar", "رسالة مقترحة", "6.25٪")):
        suggested = model["buyer"][lang].split(marker)[-1]
        assert phrase in suggested and "7,080" not in suggested
    revised = commerce.forecast(case=ctx["case"], saved=ctx["saved"], day=DAY)
    assert revised["gross_aed"] == expected
    assert revised["factors"]["sws"] == sws
    assert revised["factors"]["assumed_surcharge_pct"] == 6.25


def test_unknown_effective_rate_survives_forward_comparison_even_if_source_claims_a_rate():
    note = {"forecast": True, "sws": {
        "state": "review", "reviewed_from": None, "effective_pct_for_case": 47,
        "last_observation": {"state": "conditional", "prefix": "3921", "as_of": DAY.isoformat()},
    }}
    before = deepcopy(note)
    current = duty_context("IN", note, False, 10)
    assert note == before
    assert current["import_duty"]["sws"]["effective_pct_for_case"] is None
    assert current["surcharge_hold"] and "zero" in duty_condition(current)[0]
    no_charge = duty_context("IN", note, True, 0)
    assert not no_charge["surcharge_hold"] and "47" not in duty_condition(no_charge)[0]


def test_investment_windows_hold_past_exemption_and_label_unmatched_assumption(products):
    plan = prepared(products)
    intact = Portfolio(products, plan, DAY).optimise()
    assert intact["status"] == "candidate"
    for item in intact["recommended"]["products"]:
        for period in item["intervals"]:
            basis = period["basis"]
            sws = basis["import_duty"]["sws"]
            assert sws["effective_pct_for_case"] is None
            assert sws["state"] == "review" and sws["last_observation"]["state"] == "unmatched"
            assert basis["assumed_surcharge_pct"] == 10 and not basis["surcharge_hold"]
    en, ar = investment.answer("What should I invest in?", passports=products, day=DAY, saved={})
    assert "Assumed surcharge of 10% on basic duty only" in en and "رسم إضافي مفترض" in ar
    for item in products:
        item["shipment"]["product_hs_code"] = "25041010"
    planner = Portfolio(products, prepared(products), DAY)
    result = planner.optimise()
    assert result["recommended"] is None and result["failure_counts"]["surcharge_hold"] > 0
    for windows in planner.windows.values():
        for period in windows:
            basis = period["basis"]
            assert not period["pair"] and basis["surcharge_hold"]
            sws = basis["import_duty"]["sws"]
            assert sws["state"] == "review" and sws["effective_pct_for_case"] is None
            assert sws["last_observation"] == {"state": "waived", "prefix": "2504", "as_of": DAY.isoformat()}
    en, ar = investment.answer("What should I invest in?", passports=products, day=DAY, saved={})
    assert "Set the surcharge to zero" in en and "صفراً" in ar and "1,620,000" not in en
