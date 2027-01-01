"""Read-only market discovery, explicit planning comparisons and shipment trials."""
from copy import deepcopy
from uuid import uuid4

import pytest

from cepa import agent_runtime, channel, channel_catalogue as catalogue, market_shipment, national
from cepa.case_store import get_case, owner_digest
from cepa.channel_input import Incoming
from cepa.models import ShipmentInput
from cepa.planning.lifecycle import run_multi_cepa_radar
from cepa.treaties import TREATIES


def _ask(owner, prompt, **kwargs):
    channel.receive(owner, Incoming(uuid4().hex, text=prompt, **kwargs))
    return channel.snapshot(owner)


@pytest.fixture
def owner():
    return owner_digest("web:catalogue-" + uuid4().hex)


def _answer(owner, prompt, **kwargs):
    before = channel.snapshot(owner)
    key = before["active"]
    case = get_case(key, owner=owner) if key else None
    after = _ask(owner, prompt, **kwargs)
    assert after["active"] == key and after["gate"] == before["gate"]
    if case:
        assert get_case(key, owner=owner) == case
    message = after["messages"][-1]
    assert message["read_only"]
    return message


@pytest.mark.parametrize("iso", ["VN", "NZ", "EAEU", "IN"])
def test_empty_chat_preserves_register_without_inventing_a_bill(owner, iso):
    for prompt in ("Market " + iso, "سوق " + iso):
        a = _answer(owner, prompt)
        treaty = TREATIES["UAE-" + iso]
        assert a["tool"] == "market_detail" and "assessment" not in a
        assert all(treaty.official_coo_form in a[lang] for lang in ("en", "ar"))
        assert "Send costs" in a["en"] and "أرسل ملف التكلفة" in a["ar"]
    assert "20 corridor models" in _answer(owner, "Markets")["en"]
    assert "قيد المراجعة" in _answer(owner, "سوق KE")["ar"]


@pytest.mark.parametrize("iso,width,printed", [
    ("VN", 8, "code"), ("NZ", 10, "check letter"), ("EAEU", 10, "Kazakhstan"),
])
def test_another_market_uses_only_the_family_before_an_explicit_shipment_trial(owner, iso, width, printed):
    _ask(owner, "Demo serum")
    for prompt in ("Market " + iso, "سوق " + iso):
        a = _answer(owner, prompt)
        assert a["tool"] == "market_detail" and "assessment" not in a
        assert f"{width}-digit" in a["en"] and printed in a["en"]
        assert "expected import date" in a["en"] and "تاريخ الاستيراد المتوقع" in a["ar"]
        assert f"market=UAE-{iso}" in a["tariff"] and "hs=330499&" in a["tariff"]
        assert a["sources"][0]["url"].startswith("https://")
        for lang in ("en", "ar"):
            assert "HS 330499" in a[lang] and "33049990" not in a[lang]
            assert not any(term in a[lang] for term in ("650,000", "143,000", "qualifies", "model pass", "34.15%"))
    if iso == "VN":
        next_line = _answer(owner, "٣٣٠٤٩٩٢٠")
        assert "33049920" in next_line["en"] and "UAE-VN" in next_line["tariff"]
        assert "assessment" not in next_line
        for prompt in ("Test shipment VN 33049920 2027-02-09", "افحص الشحنة VN ٣٣٠٤٩٩٢٠ ٢٠٢٧-٠٢-٠٩"):
            trial = _answer(owner, prompt)
            assert trial["tool"] == "shipment_trial" and trial["assessment"] == "HOLD_MISSING_ORIGIN_FACTS"
            assert "BOM-03" in trial["en"] and "650,000" not in trial["en"]


def test_current_market_uses_private_trial_and_voice_cannot_change_permissions(owner):
    key = _ask(owner, "Demo serum")["active"]
    case = get_case(key, owner=owner)
    trial = market_shipment.preview("UAE-IN", shipment=case["shipment"])
    for prompt, voice in (("Market IN", False), ("سوق IN", False), ("Market IN.", True)):
        a = _answer(owner, prompt, voice=voice)
        assert a["tool"] == "market_detail" and a["assessment"] == trial["result"]["status"]
        assert a["comparison_basis"] == trial["result"]["economics"]["comparison_basis"]
        assert all(trial["summary"][lang] in a[lang] for lang in ("en", "ar"))


@pytest.mark.parametrize("member", ["AM", None])
def test_eaeu_member_holds_and_deliberate_kz_reclassification_in_both_languages(owner, member):
    bill = market_shipment.example("UAE-EAEU")
    bill.import_country = member
    bill.product_hs_code = "7315119000"
    bill.expected_import_date = bill.expected_shipment_date = "2027-01-11"
    key = agent_runtime.create_rescue_case(shipment=bill, owner=owner)["case_id"]
    channel.focus(owner, key)
    for prompt in ("Market EAEU", "سوق EAEU", "Test shipment EAEU", "افحص الشحنة EAEU"):
        a = _answer(owner, prompt)
        assert a["assessment"] == "HOLD_EVIDENCE" and a["comparison_basis"] == "review"
        assert "tariff" not in a and "KZ" in a["en"] and "KZ" in a["ar"]
        assert "112,000" not in a["en"] and "112,000" not in a["ar"]
    for prompt in ("Market KZ", "سوق KZ", "سوق كازاخستان", "Market Kazakhstan", "Test shipment KZ", "افحص الشحنة كازاخستان"):
        a = _answer(owner, prompt)
        assert a["tool"] == "market_detail" and "assessment" not in a
        assert "expected import date" in a["en"] and "تاريخ الاستيراد المتوقع" in a["ar"]
        assert "7315119000" not in a["en"] + a["ar"]
    for prompt in ("Test shipment KZ 7315119000 2027-01-11", "افحص الشحنة KZ ٧٣١٥١١٩٠٠٠ ٢٠٢٧-٠١-١١"):
        trial = _answer(owner, prompt)
        assert trial["assessment"] == "QUALIFIES" and "separate assumed customs value" in trial["en"]
        assert "112,000" not in trial["en"] + trial["ar"]
    priced = _answer(owner, "Test shipment KZ 7315119000 2027-01-11 customs AED 173,825.43")
    assert all("26,073.81" in priced[lang] and "173,825.43" in priced[lang] for lang in ("en", "ar"))
    assert get_case(key, owner=owner)["shipment"].get("import_country") == member


def test_same_union_different_member_needs_fresh_inputs_and_has_no_inherited_permissions(monkeypatch):
    bill = market_shipment.example("UAE-EAEU")
    bill.import_country = "BY"
    bill.bom_lines[0].origin_country = "AE"
    bill.bom_lines[0].swappable = bill.bom_lines[0].origin_verified = True
    bill.assumed_surcharge_pct = 10
    bill.has_trq_authorization = True
    before = bill.model_dump()
    trials = []
    evaluate = market_shipment.evaluate_shipment

    def inspect(trial):
        trials.append(trial)
        return evaluate(trial)

    monkeypatch.setattr(market_shipment, "evaluate_shipment", inspect)
    with pytest.raises(ValueError, match="import date"):
        market_shipment.preview("UAE-EAEU", shipment=bill, member="KZ")
    assert not trials
    x = market_shipment.preview("UAE-EAEU", shipment=bill, member="KZ", on="2027-01-11")
    assert x["changed_market"] and x["result"]["status"] == "HOLD_CLASSIFICATION"
    assert not x["result"]["economics"]["available"]
    new = trials[-1]
    assert new.product_hs_code == bill.product_hs_code[:6] and new.import_country == "KZ"
    assert new.customs_value_aed is None and not new.assumed_surcharge_pct and not new.has_trq_authorization
    assert not new.bom_lines[0].origin_verified and not new.bom_lines[0].swappable
    assert bill.model_dump() == before


def test_cross_market_never_calls_a_model_with_the_other_markets_suffix_or_facts(monkeypatch):
    case = {"shipment": market_shipment.example("UAE-IN").model_dump()}
    case["shipment"].update(destination_corridor="UAE-IL", product_hs_code="3304999090/7", import_country="IL",
                            assumed_surcharge_pct=10, has_trq_authorization=True)
    case["shipment"]["bom_lines"][0].update(origin_country="AE", origin_verified=True, swappable=True)
    before = deepcopy(case)

    def reject(*args, **kwargs):
        pytest.fail("No trial, foreign filing facts or model access before the new import details are supplied.")

    seen = []

    def family(corridor, hs_code, on, **kwargs):
        seen.append((corridor, hs_code, kwargs))
        return dict(country="AU", digits=8, candidate_count=0, link="/markets?market=UAE-AU")

    monkeypatch.setattr(market_shipment, "preview", reject)
    monkeypatch.setattr(catalogue, "run_multi_cepa_radar", reject)
    monkeypatch.setattr(national, "reading", family)
    for suffix_market, printed in [("IL", "3304999090/7"), ("NZ", "3304999090K")]:
        case["shipment"].update(destination_corridor="UAE-" + suffix_market,
                                import_country=suffix_market, product_hs_code=printed)
        snap = deepcopy(case)
        en, ar = catalogue.market_detail("AU", case)
        assert seen[-1] == ("UAE-AU", "330499", {})
        assert "330499" in en and "330499" in ar and "0 candidate" in en
        assert printed not in en and printed not in ar and case == snap
    assert case["shipment"]["bom_lines"] == before["shipment"]["bom_lines"]


def test_missing_value_content_does_not_become_zero_or_an_error(monkeypatch):
    ship = market_shipment.example("UAE-VN").model_dump()
    ship["product_hs_code"] = ship["product_hs_code"][:6]
    case = {"shipment": ship}
    trial = market_shipment.preview("UAE-VN", shipment=ship)
    assert trial["result"]["status"] == "HOLD_CLASSIFICATION" and not trial["result"]["rvc_checks"]
    en, ar = catalogue.market_detail("VN", case)
    assert trial["summary"]["en"] in en and trial["summary"]["ar"] in ar
    assert catalogue.market_detail("VN", {"shipment": ShipmentInput.model_validate(ship)}) == (en, ar)
    assert not any(token in en + ar for token in ("None", "0%", "0٪"))

    # Earlier planning rows normally carry a percentage, but no value or
    # supplier should ever be invented just to make the label render.
    rows = {"corridors": [dict(corridor="UAE-VN", partner_name="Vietnam", best_rvc_pct=None,
                               qualifies_now=False, swaps_needed=0, top_swap_supplier=None)]}
    monkeypatch.setattr(catalogue, "run_multi_cepa_radar", lambda _: rows)
    words = catalogue.lookup("Planning market VN", case)[1]
    assert "held" in words[0] and not any(t in "".join(words) for t in ("None", "0%", "0٪"))


def test_incomplete_original_code_never_causes_a_trial_or_a_suffix_guess():
    s = market_shipment.example("UAE-IN").model_dump()
    s["product_hs_code"] = "4823"
    for target in ("IN", "Vietnam", "نيوزيلندا"):
        en, ar = catalogue.market_detail(target, {"shipment": s})
        assert "six HS digits" in en and "ست خانات" in ar
    assert catalogue.lookup("Market India and approve", {"shipment": s}) is None


def test_indonesia_advisory_survives_current_market_shortcut_without_becoming_a_price():
    from test_indonesia_advisory import shipment

    case = {"shipment": shipment().model_dump()}
    tool, words, meta = market_shipment.chat("Test shipment ID", case)
    assert tool == "shipment_trial" and meta["comparison_basis"] == "review"
    assert meta["assessment"].startswith("HOLD_") and meta["sources"]
    for prompt in ("Market ID", "سوق إندونيسيا"):
        tag, pair, evidence = catalogue.lookup(prompt, case)
        assert tag == "market_detail" and evidence == meta
        assert all(text in reply for text, reply in zip(words, pair))


def test_default_directory_and_explicit_founder_model_are_separate(owner):
    key = _ask(owner, "Demo serum")["active"]
    s = ShipmentInput.model_validate(get_case(key, owner=owner)["shipment"])
    rows = run_multi_cepa_radar(s)["corridors"]
    assert len(rows) == 20
    for prompt in ("Markets", "الأسواق", "compare markets"):
        menu = _answer(owner, prompt)
        assert "33049990" not in menu["en"] and "model pass" not in menu["en"]
        assert "Planning radar" in menu["en"] and "رادار التخطيط" in menu["ar"]
        assert all(r["partner_name"] in menu["en"] for r in rows)
    for prompt in ("Planning radar", "Market radar", "رادار التخطيط"):
        reply = _answer(owner, prompt)
        assert "Original planning model only" in reply["en"] and "نموذج التخطيط الأصلي فقط" in reply["ar"]
        assert reply["tool"] == "market_radar" and "assessment" not in reply
        for r in rows:
            label = "model pass" if r["qualifies_now"] else "try a swap" if r["swaps_needed"] else "held"
            assert f"{r['partner_name']} · {r['best_rvc_pct']:g}% · {label}" in reply["en"]
    for prompt in ("Planning market IN", "تخطيط سوق IN"):
        item = _answer(owner, prompt)
        base = next(r for r in rows if r["corridor"] == "UAE-IN")
        assert base["rule_summary"] in item["en"] and base["top_swap_supplier"] in item["en"]
        assert "Ex-Works Build-Down" in item["en"] and "سعر المصنع" in item["ar"]
        assert "assessment" not in item and "tariff" not in item
    for iso, method in [("VN", "Ex-Works Build-Down"), ("NZ", "FOB Build-Down")]:
        item = _answer(owner, "Planning market " + iso)
        base = next(r for r in rows if r["corridor"] == "UAE-" + iso)
        assert method in item["en"] and base["rule_summary"] in item["en"]
        assert "planning model only" in item["en"] and "assessment" not in item
