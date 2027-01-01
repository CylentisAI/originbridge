"""Split-order declaration tests on the original co-signed purchase and subsequent edition."""
from datetime import date, timedelta
import base64

import pytest
from fastapi.testclient import TestClient

from cepa.web_app import app
from cepa import negotiation_terms
from test_product_operations import act, state, talk, URL
from test_purchase_lots import order as _order, ready as _ready
from test_product_renewal import PHONE, send, auth, declaration, _pdf

ready, order = _ready, _order


def current(x):
    data = state(x.web, "products", x.key)
    return next(
        a
        for a in data["data"]["alerts"]
        if a.get("line_id") == "BOM-04"
        and a.get("renewal")
        and "parts" in a["renewal"]
        and a["status"] in ("queued", "read", "sent")
        and a["renewal"]["available"]
    )


def go(x, action, i=None, code=200, **args):
    a = current(x)
    r = a["renewal"]
    if i is not None:
        r = r["parts"][i]
    common = {"alert": a["id"], "basis": r["basis"], "confirmed": True}
    return act(x.web, "products", "renew_" + action, common | args, key=x.key, code=code)


def start(x, index, route="handset"):
    p = current(x)["renewal"]["parts"][index]
    return go(x, "open", index, supplier=p["recipient"], through=p["through"], route=route)


def review(x, i):
    a = current(x)
    part = a["renewal"]["parts"][i]
    entry = part["records"][0]
    return dict(
        alert=a["id"],
        basis=part["basis"],
        confirmed=True,
        receipt=entry["id"],
        reference=entry["reference"],
        expiry=entry["valid_until"],
        issuer_checked=True,
        lot_checked=True,
        resolution="Checked against original and confirmed exact supplier, specification and quantity.",
    )


def statement(a, party="A", qty=600, days=180):
    end = (date.fromisoformat(a["due"]) + timedelta(days=days)).isoformat()
    return f"Supplier {party}. {qty} units. Signed declaration BOM-04. Made in UAE. Reference RN{party}-{days}. Page 1. Valid until {end}."


def test_distinct_handsets_and_originals_are_required_before_one_atomic_renewal(order):
    x = order
    x.advance(24)
    s = state(x.web, "products", x.key)
    before = s["passports"][0]
    a = current(x)
    parts = a["renewal"]["parts"]
    assert [r["lot"]["quantity"] for r in parts] == [600, 400]
    assert not {r["name"] for r in a["alternatives"]} & {"Supplier A", "Supplier B"}
    assert [r["recipient"] for r in parts] == ["Supplier A", "Supplier B"]
    assert all(r["handset"] for r in parts)
    assert "prompt" not in a["renewal"]
    go(x, "open", None, 403, supplier=a["recipient"], through=parts[0]["through"], route="manual")
    go(x, "open", 0, 403, supplier=parts[1]["recipient"], through=parts[1]["through"], route="handset")
    p1, p2 = auth(start(x, 0)), auth(start(x, 1))
    phone = TestClient(app)
    for j, grant in enumerate((p1, p2)):
        shown = phone.get(PHONE + "current", headers=grant)
        msg = shown.json()["messages"][0]
        assert msg["en"] == parts[j]["prompt"]["en"]
        assert f"{parts[1-j]['lot']['quantity']} units" not in msg["en"]
        assert all(
            v not in shown.text
            for v in ("73000", "49000", x.key, parts[1 - j]["recipient"], "cost_aed", before["id"])
        )
    send(phone, p1, statement(a))
    a = current(x)
    assert a["renewal"]["state"] == "partial"
    ok1 = review(x, 0)
    go(x, "accept", 0, 403, **ok1)
    go(x, "group", None, 403, parts=[ok1])
    answer = talk(x.web, "What is the renewal status?")["messages"][-1]
    assert "1/2" in answer["en"] and "RNA-180" in answer["ar"]
    send(phone, p2, statement(a, "A", 600))
    bad = current(x)["renewal"]["parts"][1]["records"][0]
    assert {"wrong_supplier", "quantity"} <= set(bad["conflicts"])
    send(phone, p2, statement(a, "B", 400, days=210))
    assert current(x)["renewal"]["ready"]
    ok2 = review(x, 1)
    for mutated in (
        [ok2, ok1],
        [ok1, ok1],
        [ok1, ok2 | dict(issuer_checked=False)],
        [ok1, ok2 | dict(reference="FAKE")],
        [ok1, ok2 | dict(resolution="")],
    ):
        go(x, "group", None, 403, parts=mutated)
    assert state(x.web, "products", x.key)["passports"][0]["version"] == before["version"]
    v = go(x, "group", parts=[ok1, ok2])
    assert v["version"] == before["version"] + 1 and not v["linked_shipment_changed"]
    after = state(x.web, "products", x.key)
    new = after["passports"][0]
    assert len(new["renewals"]) == 2 and {r["version"] for r in new["renewals"]} == {v["version"]}
    assert new["supply"]["quote_hash"] == before["supply"]["quote_hash"]
    for i, check in enumerate((ok1, ok2)):
        orig = before["supply"]["lots"][i]
        lot = new["supply"]["lots"][i]
        assert lot["declaration_ref"] == check["reference"] and lot["declaration_until"] == check["expiry"]
        assert lot["declaration_hash"] != orig["declaration_hash"]
        assert all(lot[k] == orig[k] for k in orig if not k.startswith("declaration_"))
    material = next(r for r in new["shipment"]["bom_lines"] if r["line_id"] == "BOM-04")
    assert material["declaration_expiry_date"] == ok1["expiry"] and all(
        c["reference"] in material["source_reference"] for c in [ok1, ok2]
    )
    assert after["case"]["revision"] == s["case"]["revision"]
    assert (
        x.web.get(URL + f"products/{before['id']}/{before['version']}").json()["snapshot"]["supply"]
        == before["supply"]
    )
    for grant in (p1, p2):
        assert phone.get(PHONE + "current", headers=grant).status_code == 403
    x.assert_verified()


def test_body_must_supply_the_issuer_and_amount_and_a_new_reply_invalidates_confirmation(order):
    x = order
    x.advance(24)
    a = current(x)
    start(x, 0, "manual")
    start(x, 1, "manual")
    content = declaration(a)
    for body in [
        content,
        "Supplier A. Full order. " + content,
        "Supplier A. Qty 600. " + content,
        "Supplier A. MOQ 600 units. " + content,
    ]:
        go(x, "file", 0, text=body)
        assert current(x)["renewal"]["parts"][0]["state"] in ("incomplete", "conflict")
    pdf = base64.b64encode(_pdf(content)).decode()
    go(x, "file", 0, text="Supplier A. 600 units.", pdf=pdf)
    held = current(x)["renewal"]["parts"][0]["records"][0]
    assert {"lot_amount", "issuer"} <= set(held["missing"]), held
    for prefix in ("المورد ب. ٦٠٠ وحدة. ", "Supplier A. 600 kg. ", "Supplier A. 600 units. 1000 units. "):
        go(x, "file", 0, text=prefix + content)
        assert current(x)["renewal"]["parts"][0]["state"] == "conflict"
    go(x, "file", 0, text="المورّد أ. ٦٠٠ وحدة. " + content)
    go(x, "file", 1, text=statement(a, "B", 400))
    assert current(x)["renewal"]["ready"]
    checked = [review(x, 0), review(x, 1)]
    go(x, "file", 1, text="Actually made in Italy.")
    assert not current(x)["renewal"]["ready"]
    go(x, "group", None, 403, parts=checked)
    go(x, "pause", 1)
    snap = current(x)["renewal"]["parts"]
    assert [r["state"] for r in snap] == ["review", "paused"]
    assert not state(x.web, "products", x.key)["passports"][0]["renewals"]


def test_split_issuer_withdrawal_does_not_discard_the_other_response(order):
    x = order
    x.advance(24)
    phone = TestClient(app)
    p1, p2 = auth(start(x, 0)), auth(start(x, 1))
    send(phone, p1, statement(current(x)))
    send(phone, p2, "STOP")
    r = current(x)["renewal"]
    assert not r["ready"] and [v["state"] for v in r["parts"]] == ["review", "withdrawn"]
    assert phone.get(PHONE + "current", headers=p2).status_code == 403
    assert phone.get(PHONE + "current", headers=p1).status_code == 200


@pytest.mark.parametrize(
    "text,ok",
    [
        ("600 units", True),
        ("600 bottles", True),
        ("600", False),
        ("600 kg", False),
        ("full quantity", False),
        ("MOQ 600 units", False),
        ("الكمية ٦٠٠ وحدة", True),
        ("0.600 units", False),
        ("600 kg plus 600 units", False),
        ("600 units and 1,000 units", False),
    ],
)
def test_untagged_and_ambiguous_counts_do_not_prove_the_original(text, ok):
    assert negotiation_terms.states_amount(text, {"unit": "units", "quantity": 600}) == ok


def test_later_proof_stays_valid_and_no_new_request_for_that_supplier(order):
    x = order
    x.advance(24)
    a = current(x)
    for i in (0, 1):
        start(x, i, "manual")
        go(x, "file", i, text=statement(a, "AB"[i], 600 if i == 0 else 400, days=90 if i else 10))
    go(x, "group", parts=[review(x, 0), review(x, 1)])
    snapshot = state(x.web, "products", x.key)["passports"][0]
    x.advance(10 * 24)
    next_notice = current(x)
    r = next_notice["renewal"]
    assert len(r["parts"]) == 1 and [v["name"] for v in r["carried"]] == ["Supplier B"]
    assert not r["parts"][0]["handset"]
    start(x, 0, "manual")
    go(x, "file", 0, text=statement(next_notice, "A", 600, days=240))
    ok = review(x, 0)
    go(x, "group", parts=[ok])
    latest = state(x.web, "products", x.key)["passports"][0]
    assert latest["version"] == snapshot["version"] + 1
    assert latest["supply"]["lots"][1] == snapshot["supply"]["lots"][1]
    assert latest["supply"]["lots"][0]["declaration_ref"] == ok["reference"]
    material = next(l for l in latest["shipment"]["bom_lines"] if l["line_id"] == "BOM-04")
    assert material["declaration_expiry_date"] == snapshot["supply"]["lots"][1]["declaration_until"]
    assert len(latest["renewals"]) == 3
    x.assert_verified()
