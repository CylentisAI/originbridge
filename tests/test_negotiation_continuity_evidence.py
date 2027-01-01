"""An explicit supplier denial outweighs a previous or adjacent affirmative claim."""
import pytest

from cepa import evidence_scope, quotes
from test_negotiation import A, Exporter
from test_negotiation_boundaries import room  # noqa: F401


CLAIM = "Signed UAE origin declaration attached. Valid until 2027-01-11."
EN = "No signed declaration is available to us."
AR = "لا يوجد لدينا إقرار موقّع."


@pytest.mark.parametrize("warning", [
    EN, AR, "There is no currently valid signed UAE origin certificate.",
    "We don't have a valid declaration anymore.", "We do not yet have any signed declaration.",
    "We cannot provide a signed declaration.", "The signed certificate has still not been issued.",
    "The signed declaration for this shipment is not yet available.", "Signed declaration: unavailable.",
    "The declaration of origin is still missing.", "The declaration will follow later.",
    "We cannot locate the original signed supplier’s declaration.", "There isn't any signed declaration.",
    "No valid proof of origin.", "The certificate is not on file.", "Supplier has not signed the declaration.",
    "We don’t possess any signed UAE origin declaration.", "No signed copy of the declaration exists.",
    "We are waiting for a signed copy.", "There won't be a signed declaration.", "No current, signed declaration.",
    "شهادة المنشأ الموقعة غير متاحة حاليا.", "لم يتم إصدار شهادة المنشأ بعد.", "لم نتسلم حتى الآن نسخة موقعة من إقرار المنشأ.",
    "إقرار المنشأ قيد المراجعة.", "ليس عندنا أي شهادة منشأ سارية.", "لا نستطيع توفير الإقرار الموقع.",
    "ما عندنا اقرار موقع.", "إقرار المنشأ لا يزال غير جاهز.", "إقرار المنشأ ليس متوفراً.",
    "لم يتم التوقيع على إقرار المنشأ.", "مستند المنشأ غير موقع.", "شهادة المنشأ غير موقعة.",
])
def test_qualified_document_denials_do_not_depend_on_order_or_simulation(warning):
    for statement in (warning + "\n" + CLAIM, CLAIM + "\n" + warning):
        assert "denial_or_uncertainty" in evidence_scope.declaration_conflicts(statement)
        for simulated in (False, True):
            q = quotes.extract_terms(statement, simulated=simulated)
            assert q["origin_denied"] and not q["origin_declaration_attached"] and q["issues"]


@pytest.mark.parametrize("message", [
    "No advance payment is required. Freight is included.",
    "No charge for a signed declaration.", "No other changes.",
    "The signed origin declaration has been issued.", "All of the certificates are available.",
    "لا توجد أي رسوم على إصدار الإقرار.", "لا رسوم إضافية. إقرار المنشأ الإماراتي موقع ومرفق.",
])
def test_negation_of_an_unrelated_term_does_not_deny_a_document(message):
    text = message + "\n" + CLAIM
    assert not evidence_scope.declaration_conflicts(text)
    assert quotes.extract_terms(text)["origin_declaration_attached"]


@pytest.mark.parametrize("mode,warning", [
    ("text", EN), ("text", AR), ("pdf", EN), ("cover", EN), ("cover", AR),
    ("choice", EN), ("choice", AR),
])
def test_contradiction_holds_an_otherwise_eligible_supplier_before_and_after_choice(room, mode, warning):
    x = room
    x.start()
    guest = x.handset(A)
    prior = None
    if mode == "text":
        guest.say(f"Total delivered price AED 122,000. Delivery in 8 calendar days. "
                  f"Signed UAE origin declaration attached. Valid until {guest.ship_by}. " + warning)
    elif mode == "pdf":
        guest.offer(122000, 8, note=warning)
    elif mode == "cover":
        guest.attach(guest.compose(122000, 8), text=warning)
    else:
        guest.offer(122000, 8)
        x.choose()
        prior = x.inspection()
        guest.say(warning)
    assert x.mandate["preferred"] is None
    assert not any(q["eligible"] for q in x.mandate["options"])
    if prior:
        assert x.read()["state"] != "AWAITING_EVIDENCE"
        assert not x.execute(prior).is_success


@pytest.mark.parametrize("warning", [EN, "شهادة المنشأ الموقعة غير متوفرة."])
def test_contradictory_new_declaration_does_not_renew_the_passport(room, warning):
    from test_product_conversation import cycle
    from test_product_operations import state
    from test_product_renewal import current, declaration, proceed, request_link

    client = Exporter(create=False).web
    cycle(client)
    alert = current(client)
    request_link(client, "manual")
    status = proceed(client, "file", text=declaration(alert) + "\n" + warning)
    assert status["status"] == "conflict"
    assert state(client, "products")["passports"][0]["version"] == 1
