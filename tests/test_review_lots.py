"""A signed BOM line can consist of several privately attributed, priced lots."""
from copy import deepcopy
from datetime import date, timedelta
import json

from fastapi.testclient import TestClient
import pytest

from cepa.review_evidence import Change, calculate, evidence, verified_edition
from cepa.review_conversation import explain
from cepa.schedules import as_of_today
from cepa.web_app import app
from test_negotiation import A, B, Exporter, _read as sent
from test_review_service import _act, _grant, _header, _mcp, _mid, _read, _state


@pytest.fixture
def split(monkeypatch):
    monkeypatch.setenv("ORIGINBRIDGE_DEMO", "1")
    x = Exporter()
    x.start(quantity=1000, unit="units", max_moq=1000, allow_split=True, allow_partial=True)
    # Delivery order, units, proportional cost, declaration validity and
    # selection order are intentionally different. Never derive cost from units.
    day = date.fromisoformat(x.read()["ship_by"])
    b, a = x.handset(B), x.handset(A)
    b.offer(49999, 4, quantity=400, expiry=(day + timedelta(days=70)).isoformat())
    a.offer(72001, 5, quantity=600, expiry=(day + timedelta(days=10)).isoformat())
    x.choose()
    sent(x.execute(x.inspection()))
    x.chat(approve=True)
    x.assert_verified()
    assert x.read()["latest_quote"]["supplier_ids"] == [A, B]
    yield x
    a.client.close()
    b.client.close()
    x.web.close()


def release(x, role="calculation"):
    return verified_edition(owner=x.owner, case_id=x.key, version=1, seal=x.read()["seal_hash"], role=role)


def ask(edition, question, *, selected="BOM-04"):
    return explain(edition, question=question, day=as_of_today(), line_id=selected)


def source(response):
    return next(line["evidence"] for line in response["materials"] if line["is_focus"])


def test_rejecting_one_lot_uses_its_signed_cost_and_preserves_the_signed_version(split):
    x = release(split)
    signed = deepcopy(x)
    response = evidence(x)
    lots = source(response)["lots"]
    assert [(lot["number"], lot["cost_aed"]) for lot in lots] == [(1, 72001), (2, 49999)]
    assert ask(x, "Show me the lots for this material.")["lots"] == lots
    assert ask(x, "اعرض الدفعات لهذه المادة.")["lots"] == lots
    for prompt, number in [
        ("What if I reject Supplier B’s declaration only?", 2),
        ("What if I reject the declaration of Supplier A?", 1),
        ("ماذا لو رفضت إقرار المورد ب فقط؟", 2),
        ("ماذا لو رفضت منشأ الدفعة الأولى؟", 1),
        ("What if lot #2 is non-originating?", 2),
        ("لو رفضنا منشأ الدفعة رقم ١؟", 1),
    ]:
        answer = ask(x, prompt)
        assert answer["intent"] == "counterfactual", prompt
        trial = answer["trial"]
        part = trial["lot"]
        amount = lots[number - 1]["cost_aed"]
        assert trial["change"]["lot_number"] == part["number"] == number
        assert part["line_cost_aed"] == 122000 and part["unchanged_aed"] == 122000 - amount
        assert trial["before"]["rvc"]["best_rvc_pct"] == 50
        after = trial["after"]
        assert after["rvc"]["best_rvc_pct"] == pytest.approx((310000 - amount) / 620000 * 100)
        assert after["costs"]["unverified_materials_aed"] == amount
        assert after["math_passed"] and trial["origin_evidence_held"]
        assert not after["documents"]["release_ready"]
        assert not after["origin_screen_passed"] and not after["economics"]["conditional_buyer_saving_aed"]
        assert trial["previous_conditional_exposure_aed"] == 143000
        assert "unchanged" in answer["en"] and "دون تغيير" in answer["ar"]
    for question in ("What if I reject the origin of BOM-04?", "What if I reject both lots?"):
        whole = ask(x, question)["trial"]
        assert "lot" not in whole and whole["after"]["costs"]["unverified_materials_aed"] == 122000
        assert not whole["after"]["math_passed"]
    assert signed == x == release(split)


def test_questions_that_cannot_designate_one_part_offer_clarification(split):
    x = release(split)
    for question in (
        "What if I reject the declaration of Supplier D?",
        "What if we reject B only?",
        "ماذا لو رفضت أ؟",
        "What if I reject Supplier B's declaration on BOM-03?",
        "What if I reject Supplier B or Supplier A?",
        "What if one of the supplier declarations is missing?",
        "What if I reject lot 1 and 2?",
        "What if I reject 50% of lot 2?",
        "What if we reject part of lot 2?",
        "What if I reject the smaller lot?",
        "What if we reject lot 3?",
        "ماذا لو رفضت إقرار المورد ج؟",
        "ماذا لو رفضنا المورد أ والمورد ب؟",
        "ماذا لو رفضت إقرار الدفعة ٧؟",
        "What if lot 1 has a different consignee?",
        "What if the Supplier B office is in China?",
        "What if lot 1 was made in the UAE?",
        "What if lot 1 was made in India?",
    ):
        response = ask(x, question)
        assert response["intent"] in {"clarify", "restricted"} and "trial" not in response, question
    assert ask(x, "What if I reject lot 2?", selected="BOM-03")["intent"] == "clarify"
    assert ask(x, "Who made lot 1?")["intent"] == "restricted"
    assert ask(x, "What is the unit price of lot 2?")["intent"] == "restricted"
    held = deepcopy(x)
    held["private"]["shipment"]["sourcing_mode"] = "submitted"
    assert ask(held, "What if I reject Supplier A?")["intent"] == "clarify"


def test_value_date_classification_and_foreign_manufacture_apply_only_to_the_named_lot(split):
    x = release(split)
    lots = source(evidence(x))["lots"]
    for prompt, old, new in (
        ("What if lot 1 cost AED 74,000?", 72001, 74000),
        ("If lot 2 is 10% more expensive?", 49999, 54998.90),
        ("لو كلفة الدفعة رقم ٢ ٥٤٬٠٠٠ درهم؟", 49999, 54000),
        ("لو الدفعة ١ أغلى بنسبة ١٠٪؟", 72001, 79201.10),
    ):
        reply = ask(x, prompt)
        assert reply["intent"] == "counterfactual", prompt
        r = reply["trial"]
        assert (r["old"], r["new"]) == (old, new)
        assert r["material_cost_delta_aed"] == pytest.approx(new - old)
    assert ask(x, "كم قيمة الدفعة الثانية؟")["lot"]["cost_aed"] == 49999
    assert ask(x, "What is the cost of lot 1?")["lot"]["cost_aed"] == 72001
    for i in (1, 2):
        r = ask(x, f"When does lot {i}'s declaration expire?")
        assert r["lot"]["valid_to"] == lots[i - 1]["valid_to"] and lots[i - 1]["valid_to"] in r["en"]
    future = ask(x, "If lot 2 expires on 2020-01-01?")["trial"]
    assert future["old"] == lots[1]["valid_to"]
    assert future["after"]["costs"]["unverified_materials_aed"] == 49999
    foreign = ask(x, "What if lot 2 was made in China?")["trial"]
    assert foreign["new"] == "CN" and foreign["after"]["costs"]["non_originating_materials_aed"] == 359999
    assert not foreign["after"]["documents"]["release_ready"]
    heading = ask(x, "What if we reclassify lot 1 as HS 330499?")["trial"]
    assert heading["lot"]["number"] == 1 and heading["new"] == "330499"


def test_partial_broken_or_unallocatable_sources_cannot_be_guessed(split):
    base = release(split)

    def trial():
        return calculate(x, {"kind": "reject_origin", "line_id": "BOM-04", "lot_number": 1})

    for fault in ("quantity", "expires", "sha256", "quote_sha256", "reference"):
        x = deepcopy(base)
        x["private"]["case"]["quotes"][0]["lot_checks"][A].pop(fault)
        assert source(evidence(x))["lots"] == []
        with pytest.raises(ValueError):
            trial()
        assert ask(x, "What if I reject lot 1?")["intent"] == "clarify"
    for fault in ("weight", "linked"):
        x = deepcopy(base)
        fields = x["private"]["shipment"]
        if fault == "weight":
            next(r for r in fields["bom_lines"] if r["line_id"] == "BOM-04")["weight_kg"] = 37.5
        else:
            fields["supporting_docs"][0]["referenced_line_ids"] = ["BOM-04"]
        from cepa.review_lots import isolate

        line = next(r for r in fields["bom_lines"] if r["line_id"] == "BOM-04")
        with pytest.raises(ValueError):
            isolate(x, fields, line, 1)
    x = deepcopy(base)
    for value in (0, True, -1, 3, "1", None):
        with pytest.raises(ValueError):
            calculate(x, {"kind": "exclude_declaration", "line_id": "BOM-04", "lot_number": value})
    with pytest.raises(ValueError):
        Change.model_validate({"kind": "customs_value", "value_aed": 1, "lot_number": 1})
    with pytest.raises(ValueError):
        calculate(x, {"kind": "reject_origin", "line_id": "BOM-03", "lot_number": 1})


def test_signed_correction_binds_each_source_and_preserves_cost_permission(split):
    x, web, case = split, split.web, split.read()
    release1 = _act(web, case, "grant", **_grant())
    headers = _header(release1)
    with TestClient(app) as reader:
        v1 = _read(reader, headers, "evidence")
        before = source(v1)["lots"]
        assert [entry["reference"] for entry in before] == [None, None]
        assert all("Inspected page" not in str(entry) for entry in before)
        reply = _read(
            reader,
            headers,
            "determine",
            event_id=_mid(),
            decision="dispute",
            item="declaration",
            line_id="BOM-04",
            note="Confirm both lots and their coverage.",
            copy_sha256=v1["integrity"]["copy_sha256"],
        )
        scope = dict(confirmed=True, request_id=reply["request"]["id"])
        opened = _act(web, case, "open", mode="handset", suppliers=[A, B], **scope)
        assert len(opened["handsets"]) == 2
        day = date.fromisoformat(case["ship_by"])
        for device in reversed(opened["handsets"]):
            sid = device["supplier_id"]
            quantity = 600 if sid == A else 400
            expires = (day + timedelta(days=250 if sid == A else 160)).isoformat()
            msg = (
                f"Signed origin declaration for BOM-04. Made in UAE. Reference SRC-390{sid[-1]}. "
                f"Page 1. Valid until {expires}. Quantity {quantity} units."
            )
            with TestClient(app) as phone:
                r = phone.post(
                    "/api/supplier-handset/reply",
                    json={"event_id": _mid(), "text": msg},
                    headers={"authorization": "Bearer " + device["url"].split("#")[1]},
                )
                assert r.status_code == 200
        record = _state(web, case)["data"]["requests"][0]
        ids = {item["supplier_id"]: item["id"] for item in record["records"]}
        _act(
            web,
            case,
            "accept",
            ids=ids,
            fit_checked=True,
            resolution="Both checked against the source.",
            **scope,
        )
        _act(
            web,
            case,
            "sign",
            approver_name="Local exercise",
            quote_sha256=case["latest_quote"]["sha256"],
            acknowledge_cost=True,
            transfer_aed=0,
            **scope,
        )
        _read(reader, headers, "evidence", 403, version=2)
        _act(
            web, case, "extend", grant_id=release1["grant"]["id"], version=2, confirmed=True, share_costs=True
        )
        assert _read(reader, headers, "evidence") == v1
        after = _read(reader, headers, "evidence", version=2)
        lots = source(after)["lots"]
        assert [r["reference"] for r in lots] == ["SRC-390A", "SRC-390B"]
        assert lots[1]["valid_to"] < lots[0]["valid_to"]
        assert source(after)["valid_to"] == lots[1]["valid_to"]
        for question in ("What changed for lot 2 between versions?", "ما الذي تغير في الدفعة الثانية؟"):
            result = _read(reader, headers, "explain", version=2, compare_to=1, question=question)
            assert result["intent"] == "comparison"
            assert "SRC-390B" in result["answer"] and "SRC-390A" not in result["answer"]
            updates = result["comparison"]["changes"]
            assert {x["reference"] for x in updates if x["section"] == "lot" and x["field"] == "valid_to"} == {1, 2}
        for q, good, wrong in (
            ("Show me the declaration for lot 1.", "SRC-390A", "SRC-390B"),
            ("أرني إقرار المورد ب.", "SRC-390B", "SRC-390A"),
        ):
            answer = _read(reader, headers, "explain", version=2, question=q)
            assert good in answer["answer"] and wrong not in answer["answer"]
            assert good not in _read(reader, headers, "explain", version=1, question=q)["answer"]
        by_doc = _read(
            reader, headers, "explain", version=2, question="What if we reject declaration SRC-390B?"
        )
        assert by_doc["trial"]["lot"]["number"] == 2
        change = dict(kind="exclude_declaration", line_id="BOM-04", lot_number=2)
        result = _mcp(reader, headers, "test_review_counterfactual", version=2, change=change)
        assert result["result"]["structuredContent"]["after"] == by_doc["trial"]["after"]
        for role in ("origin", "chamber"):
            limited = _header(_act(web, case, "grant", **_grant(role, versions=[2], challenge=False)))
            public = _read(reader, limited, "evidence", version=2)
            assert "calculation" not in public
            if role == "origin":
                assert [r["reference"] for r in source(public)["lots"]] == ["SRC-390A", "SRC-390B"]
            assert not any(
                token in json.dumps(public)
                for token in (
                    "cost_aed",
                    "supplier_id",
                    "AE-SAMPLE",
                    "Inspected page",
                    '"quantity":',
                    "margin_fingerprint",
                )
            )
            _read(reader, limited, "counterfactual", 403, version=2, change=change)
            scope_answer = _read(
                reader, limited, "explain", version=2, question="What if I reject Supplier B?"
            )
            assert scope_answer["intent"] == "restricted" and "trial" not in scope_answer
        assert x.read()["version"] == 2 and x.read()["state"] == "PACK_GENERATED"
