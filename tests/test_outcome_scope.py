"""The same operative proof must underpin each chat reply, dashboard, export and learning record."""
import json
import secrets

import pytest

from cepa import outcome_calc as calc, outcome_chat, outcome_evidence as ev
from cepa.case_store import transaction
from test_actuals import act, confirm, example, receipt, result, room, state, talk, upload  # noqa: F401
from test_product_operations import URL


@pytest.mark.parametrize(
    "kind, extra",
    [
        ("payment", "Payment rejected. No funds were received. Hold collection pending bank confirmation."),
        ("payment", "This receipt is cancelled. The earlier payment failed and was reversed."),
        ("payment", "توضيح: تم إلغاء هذا الإيصال واسترداد الرسم بالكامل."),
        ("payment", "قيد المراجعة، لم يتم السداد."),
        ("payment", "Payment status: on hold."),
        ("payment", "The payment did not clear."),
        ("payment", "Payment has not been received."),
        ("assessment", "Preference denied. No one has paid this amount yet."),
        ("assessment", "Preference rejected.\nNo appeal."),
        ("assessment", "Customs rejected the preferential treatment."),
        ("assessment", "Customs refused the preference."),
        ("import", "Buyer did not claim preference."),
        ("import", "Preference claimed: Yes. No preference was requested."),
        ("import", "لم يتم طلب المعاملة التفضيلية"),
        ("supplier", "We did not deliver this order."),
        ("payment", "FUNDS NOT RECEIVED."),
        ("payment", "Only a partial payment. Balance outstanding."),
        ("payment", "The bank subsequently reversed this transfer."),
        ("payment", "Refund issued by customs"),
        ("payment", "Pending bank confirmation."),
        ("adjustment", "Payment was returned."),
        ("certificate", "DRAFT ONLY. Application refused. No certificate has been issued."),
        ("certificate", "Unsigned draft"),
        ("certificate", "لم تصدر الشهادة حتى الآن."),
        ("assessment", "Preference declined. Subject to further assessment. Prior assessment withdrawn."),
        ("assessment", "The preference was denied."),
        ("supplier", "Credit note. This invoice is void and the lot was not delivered."),
        ("supplier", "The lot was never shipped."),
        ("supplier", "The supplier did not deliver. Delivery failed."),
        ("supplier", "إشعار دائن"),
        ("export", "Delivery to consignee was not completed. Shipment was returned."),
        ("invoice", "Invoice has been withdrawn."),
        ("buyer", "Current settlement is in dispute."),
        ("settlement", "Settlement is still pending."),
        ("broker", "This entry is under investigation."),
    ],
)
def test_whole_source_refutes_a_selected_positive_fact(kind, extra):
    flags = ev.status_conflict(kind, ["First page\nSource", "\nStatement\n" + extra])
    assert flags and flags["page"] == 2 and flags["line"] == 3
    assert all(flags["text"])


@pytest.mark.parametrize(
    "kind, content",
    [
        ("assessment", "Preference granted: No\nCustoms refused the preference."),
        ("assessment", "Preference granted: No\nPreference rejected."),
        ("assessment", "Preference granted: No\nNo preference was granted on this entry."),
        ("assessment", "منح التفضيل: لا\nرفض التفضيل"),
        ("import", "Preference claimed: No\nNo preference was requested."),
        ("adjustment", "Final corrected duty. Updated after refunds. Net duty paid: AED 0."),
        ("rejection", "Preference rejected: Yes\nClaim refused."),
        ("payment", "Final zero-duty release. Net duty paid: AED 0.00. No payment required."),
        ("payment", "Final duty receipt. No refund due."),
        ("payment", "This payment is non-refundable."),
        ("certificate", "The issuer confirms that this certificate was issued."),
        ("supplier", "Supplier documents complete: No\nFinal line cost: AED 24.00"),
    ],
)
def test_legitimate_refusals_corrections_and_final_release_remain_distinct(kind, content):
    assert ev.status_conflict(kind, [content]) is None


def test_line_breaks_and_overridden_choice_cannot_hide_a_payment_failure(room):
    key = act(room, "studio", "signed")["case_id"]
    src = "RECORD-241\nNet duty paid: AED 710.00\nPayment has been\nREVERSED"
    doc = upload(room, "payment", src.encode())["id"]
    details = receipt(room, key, doc)
    flag = details["source_conflict"]
    assert flag["key"] == "source_settlement" and flag["page"] == 1
    assert details["suggestions"]["paid_aed"][0]["value"] == "710.00"
    confirm(room, key, doc, code=400, note="Please just use the positive line.")
    held = result(room)
    assert held["book"]["status"] == "disputed" and not held["book"]["closed"]
    assert not held["measure_sources"] and not held["book"]["evidence"]
    assert not any(v is not None for v in held["book"]["metrics"].values())
    reply = talk(room, "How much did we actually pay?")["messages"][-1]
    assert "hold" in reply["en"] and "710" not in reply["en"]
    act(room, "outcomes", "withdraw", {"id": doc, "confirm": True, "note": "Bank rejected the transfer"})
    corrected = upload(room, "payment", b"RECORD-241\nNet duty paid: AED 55.25")["id"]
    confirm(room, key, corrected)
    book = result(room)["book"]
    assert book["metrics"]["paid_aed"] == 55.25 and not book["closed"]
    assert book["metrics"]["documented_duty_reduction_aed"] is None


def test_older_book_is_rechecked_and_cannot_continue_to_feed_other_surfaces(room, monkeypatch):
    # Emulate a pre-upgrade confirmation, without changing any database checksums.
    real_check = ev.status_conflict
    monkeypatch.setattr(ev, "status_conflict", lambda *args: None)
    key, _, first = example(room)
    payment = next(x for x in first["receipts"] if x["kind"] == "payment")
    with transaction() as db:
        row = db.execute(
            "SELECT body FROM ob_books WHERE case_id=? ORDER BY version DESC LIMIT 1", (key,)
        ).fetchone()
        original = json.loads(row["body"])
    assert original["closed"] and first["book"]["supplier"]

    def stricter(kind, pages, facts=None):
        if kind == "payment":
            return real_check(kind, pages + ["Bank advice · Payment was reversed."], facts)
        return real_check(kind, pages, facts)

    monkeypatch.setattr(ev, "status_conflict", stricter)
    changed = result(room)
    assert changed["book"]["digest"] == first["book"]["digest"]
    assert changed["book"]["integrity"] == "source_settlement"
    assert changed["book"]["supplier"] is None
    assert changed["book"]["status"] == "disputed"
    assert changed["book"]["metrics"]["net_combined_aed"] is None
    assert not changed["measure_sources"]
    assert changed["impact"][0]["confirmed_totals"]["exporter_delta_aed"] is None
    assert state(room, "products")["passports"][0]["outcomes"][0]["status"] == "disputed"
    current = room.get(URL + f"outcomes/{key}/books/{first['book']['version']}").json()
    assert current["result"]["metrics"]["paid_aed"] is None
    assert any(item["id"] == payment["id"] for item in current["sources"])
    with transaction() as db:
        row = db.execute(
            "SELECT body FROM ob_books WHERE case_id=? ORDER BY version DESC LIMIT 1", (key,)
        ).fetchone()
        assert json.loads(row["body"]) == original


@pytest.mark.parametrize(
    "caption,kind",
    [
        ("Here is the customs duty payment receipt.", "payment"),
        ("Customs duty paid. Can you record the attached receipt?", "payment"),
        ("هذا إيصال دفع الرسوم الجمركية.", "payment"),
        ("Please reconcile this duty payment.", "payment"),
        ("Customs assessed the duty, see attached.", "assessment"),
        ("هذا قرار الجمارك", "assessment"),
        ("Please check the final supplier invoice", "supplier"),
        ("Updated freight statement attached.", "freight"),
        ("Is this an assessment or a payment receipt?", "unclear"),
        ("Not a duty receipt. Do not use this.", "unclear"),
        ("هذا إيصال الدفع أو قرار الجمارك", "unclear"),
        ("Customs assessment and duty payment", "unclear"),
    ],
)
def test_attachment_caption_needs_one_clear_lane(caption, kind):
    assert outcome_chat.caption(caption) == kind


def test_ambiguous_phone_attachment_cannot_file_or_confirm_a_receipt(room):
    key = act(room, "studio", "signed")["case_id"]

    def send(caption):
        form = {"text": caption, "mid": secrets.token_hex(12), "expected": key}
        data = "RECORD-241\nNet duty paid: AED 99.00\nPayment declined."
        reply = room.post(
            "/api/cases/chat/attachment", data=form, files={"file": ("notes.txt", data.encode())}
        )
        assert reply.is_success
        return reply.json()["messages"][-1]

    unsure = send("Is this a customs assessment or a duty receipt?")
    assert unsure["tool"] == "collect_actuals" and not result(room)["receipts"]
    direct = send("Here is the customs duty payment receipt.")
    assert direct["tool"] == "collect_actuals" and "line 3" in direct["en"]
    assert len(result(room)["receipts"]) == 1 and not result(room)["book"]["evidence"]


def test_outcome_queries_cite_the_right_observation_and_derived_evidence(room):
    key, _, state0 = example(room)
    assert set(state0["measure_sources"]) == set(calc.LABELS)
    for field, metadata in state0["measure_sources"].items():
        links = metadata["parts"]
        assert {link["field"] for link in links} == set(outcome_chat.INPUTS[field])
        if "variance" in field:
            assert metadata["projection"]["digest"] == state0["forecast"]["digest"]
        assert all(link["id"] in state0["book"]["evidence"] for link in links)
    prompts = [
        ("How much did we actually save?", "135,060"),
        ("How much went to my buyer?", "119,760"),
        ("Which document supports that?", "119,760"),
        ("ما هو المصدر؟", "119,760"),
        ("كم دفعنا للجمارك؟", "0.00"),
        ("Do our records prove the certificate was issued?", "Yes"),
        ("How much additional UAE procurement did this create?", "127,350"),
        ("How much would we have paid without the preference on this exact entry?", "150,260"),
        ("How far off was our forecast?", "910"),
    ]
    for prompt, token in prompts:
        reply = talk(room, prompt)["messages"][-1]
        assert reply["tool"] == "outcome_summary" and reply["read_only"], reply
        assert token in reply["en"] and "line" in reply["en"] and "سطر" in reply["ar"], reply
    assert state0["book"]["digest"] == result(room)["book"]["digest"]
    new = talk(
        room, "How much can I increase my price while leaving the customer at least AED 50,000 better off?"
    )
    assert new["messages"][-1]["tool"] == "commercial_advice"
