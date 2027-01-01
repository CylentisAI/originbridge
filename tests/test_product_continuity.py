"""Follow an actual saved declaration through its private alert and options."""
import pytest

from cepa.case_store import transaction
from test_product_conversation import cycle, latest, room, state  # noqa: F401


def test_requesting_renewal_and_contingency_leads_uses_one_scoped_declaration(room):
    owner, case_id = cycle(room)
    before = state(room, "products")
    a = before["data"]["alerts"][0]
    sku, line, due = a["sku"], a["line_id"], a["due"]
    for text, mode in [
        (f"Can you ask for a new declaration for {sku} {line}?", "draft"),
        (f"هل يمكنك طلب إقرار جديد للمنتج {sku} للمكون {line}؟", "draft"),
        (f"Please prepare a replacement declaration for {sku} {line}.", "draft"),
        (f"What other suppliers can I use if {line} for {sku} cannot be renewed?", "other"),
        (f"ما هي بدائل المورد للمكون {line} للمنتج {sku} إذا تعذر تجديد إقراره؟", "other"),
        (f"Which declaration expires first for {sku}?", "first"),
        (f"أي إقرار ينتهي أولا للمنتج {sku}؟", "first"),
    ]:
        reply = latest(room, text)
        assert reply["read_only"] and reply["passport_id"] == a["product"], (text, reply["tool"])
        assert reply["alert_id"] == a["id"]
        for lang in ["en", "ar"]:
            assert all(value in reply[lang] for value in [sku, line, due]), (text, lang, reply[lang])
            if mode == "other":
                assert all(lead["name"] in reply[lang] for lead in a["alternatives"])
                assert reply["tool"] == "alerts"
            if mode == "draft":
                assert a["draft" if lang == "en" else "draft_ar"] in reply[lang] and reply["tool"] == "renewal"
    after = state(room, "products")
    assert before["case"]["revision"] == after["case"]["revision"] and not after["case"]["approved_recipients"]
    with transaction() as db:
        assert not db.execute(
            "SELECT 1 FROM ob_tasks WHERE case_id=? AND owner=? AND kind IN ('outbound','paired_send')",
            (case_id, owner),
        ).fetchone()


@pytest.mark.parametrize("text", [
    "Show the renewal draft for WRONGLINE-99 BOM-04.",
    "Can you ask for a new declaration for SKU FOREIGN?",
    "Please renew the declaration for GF50 BOM-98.",
    "هل يمكنك طلب إقرار جديد للمنتج OTHER-9؟",
    "هل هناك بدائل للمنتج GF50 وللمنتج X-90 إذا تعذر تجديد الإقرار؟",
])
def test_unknown_product_never_falls_back_to_a_recent_notice(room, text):
    cycle(room)
    assert latest(room, "Show the renewal draft for GF50.")["tool"] == "renewal"
    response = latest(room, text)
    assert not response.get("passport_id") and not response.get("alert_id")
    assert "GF50" not in response["en"] and "GF50" not in response["ar"]
    assert response["read_only"] and response["tool"] == "alerts"


@pytest.mark.parametrize("change", ["item", "market", "parts"])
def test_a_factory_record_is_bound_to_its_saved_lot_and_product_classification(room, change):
    from test_independent_operations import _lot_plan
    from test_product_boundaries import _edition, _launch
    from test_product_operations import act, revision

    product, day, request = _lot_plan(room)
    original = revision(product, str(day))
    assertion = {"scope_sha256": "7" * 64, "finding": "not_caused_by_separation",
                 "reference": "Private fictional mixing sheet", "page": 3}
    original["shipment"]["process_record"] = assertion
    act(room, "products", "revise", original)
    saved = _edition(room, product)
    assert saved["shipment"]["process_record"] == assertion
    fresh = _launch(room, {**request, "version": saved["version"]})
    assert "process_record" not in fresh["shipment"] and "process_record" not in fresh["original_shipment"]
    assert _edition(room, product)["shipment"]["process_record"] == assertion

    revision_data = revision(saved, str(day))
    shipment = revision_data["shipment"]
    if change == "item":
        shipment.update(product_hs_code="33049910")
    elif change == "market":
        shipment.update(destination_corridor="UAE-AU", product_hs_code="33049900")
        for material in shipment["bom_lines"]:
            material.update(origin_verified=False, declaration_expiry_date=None)
    else:
        shipment["parts_heading"] = "same_heading"
    act(room, "products", "revise", revision_data)
    assert "process_record" not in _edition(room, product)["shipment"]
