"""A cheaper local item still has to be permitted and match the specification and quantity."""
import io
import json
from zipfile import ZipFile

import pytest

from cepa.intake import parse_bom_csv_or_xlsx, parse_messy_text_to_shipment, parse_uploaded_file
from cepa.models import BomLine
from cepa.quotes import extract_terms


def csv_line(extra_headers="", values=""):
    data = f"Item,HS Code,Origin,Total AED{extra_headers}\nBottle,392330,China,118000{values}\n"
    return parse_bom_csv_or_xlsx(data.encode(), "quote.csv")[0]


@pytest.mark.parametrize("header,value,permit", [
    ("", "", False), (",Swappable", ",", False), (",Swappable", ",yes", True),
    (",May replace", ",no", False), (",Replacement allowed", ",true", True),
    (",Allows substitution", ",0", False), (",can_replace", ",Y", True),
    (",غير قابل للاستبدال", ",نعم", False), (",يمكن استبداله", ",نعم", True),
    (",Locked", ",No", False), (",No substitution", ",Yes", False),
    (",Supplier replacement allowed", ",Yes", True), (",Approved supplier", ",Yes", False),
])
def test_generic_sheet_requires_explicit_authority(header, value, permit):
    line = csv_line(header, value)
    assert line.swappable is permit
    assert not line.origin_verified and line.description == "Bottle"
    assert line.supplier_name not in ("yes", "Yes", "No")


@pytest.mark.parametrize("header,value", [
    (",Swappable,Locked", ",Yes,yes"), (",Replacement allowed,Do not substitute", ",Y,1"),
    (",Swappable", ",pending QA"), (",Swappable,Can replace", ",Yes,No"),
    (",Swappable,Locked", ",Yes,pending"),
])
def test_ambiguous_authority_is_never_an_implicit_yes(header,value):
    with pytest.raises(ValueError):
        csv_line(header, value)


def test_notes_and_unmarked_json_cannot_authorise_substitution():
    raw = {"description":"Bottle", "origin":"CN", "cost":118000, "hs_code":"392330"}
    for fields, expected in [({}, False), ({"swappable":False}, False), ({"swappable":True}, True)]:
        ship, _ = parse_uploaded_file(json.dumps([raw|fields]).encode(), "input.json", fob_value_aed=650000)
        assert ship.bom_lines[0].swappable is expected
    with pytest.raises(ValueError):
        parse_uploaded_file(json.dumps([raw|{"swappable":True, "locked":True}]).encode(), "input.json", fob_value_aed=650000)
    parsed, _ = parse_messy_text_to_shipment(
        "Shipment to India FOB AED 650,000\nBottles from China HS 392330 AED 118,000"
    )
    assert parsed.bom_lines and not any(r.swappable for r in parsed.bom_lines)


def test_omitting_permission_in_structured_submission_removes_the_only_switch(client):
    ship = client.get("/api/scenarios").json()["scenarios"][0]["shipment"]
    for line in ship["bom_lines"]:
        line.pop("swappable", None)
        assert not BomLine.model_validate(line).swappable
    res = client.post("/api/cases",json={"shipment":ship})
    assert res.status_code == 200
    c = res.json()
    assert not c.get("selected_supplier_id") and not c.get("rfq") and not c.get("active_plan")


TERMS = "Total AED 105,000. Delivery in 8 days. Signed UAE origin declaration attached. "


def open_request(client):
    ship = client.get("/api/scenarios").json()["scenarios"][0]["shipment"]
    c = client.post("/api/cases",json={"shipment":ship}).json()
    url = "/api/cases/" + c["case_id"]
    a = client.post(url + "/approve-outreach", json={
        "revision": c["revision"], "supplier_id": c["selected_supplier_id"]
    }).json()
    return url, {"revision": a["revision"], "supplier_id": a["selected_supplier_id"]}


@pytest.mark.parametrize("issue", [
    "Replacement requires sample approval.", "Subject to artwork sign-off.",
    "The cap is not compatible with the bottle.", "This bottle does not meet your specifications.",
    "Different grade from the requested material.", "Pending technical approval.",
    "Quantity only covers half the order.", "Only a partial quantity is available.",
    "Price covers bottles only. Closures are excluded.", "For samples only.", "Partial delivery only.",
    "MOQ exceeds your order.", "Alternative size requires approval.", "Specification mismatch.",
    "الكمية غير كافية.", "غير مطابق للمواصفات.", "بانتظار الموافقة على العينة.",
])
def test_material_shortfalls_do_not_advance_to_attestation(issue):
    q = extract_terms(TERMS + issue)
    assert any("specification" in r.lower() for r in q["issues"])


@pytest.mark.parametrize("issue", [
    "BOM-05.", "Requested line: ALTERNATIVE.", "Line ID: BOM-03.", "BOM-04 / BOM-06.",
    "Sample approval pending.", "Only a partial quantity is available.",
])
def test_quoted_for_another_part_or_subject_to_approval_is_held(client,issue):
    url, body = open_request(client)
    result = client.post(url + "/supplier-reply", json=body|{"raw_text": TERMS+issue}).json()
    assert result["state"]=="AWAITING_EVIDENCE" and not result["can_attest"] and not result["deal"]
    assert result["latest_quote"]["issues"]
    p = client.post(url + "/ask", json={"question":"What if we had 20 days?"}).json()["projection"]
    assert p["pick"]["name"]!="Supplier A"


@pytest.mark.parametrize("line_note", [
    "BOM-04. Full order, exact approved specifications.", "Requested line: BOM-04. Samples approved.",
    "Line ID: BOM-04. Approved packaging.", "Specification confirmed. All units included."
])
def test_clean_quote_requires_a_separate_commercial_fit_check(client, line_note):
    url, body = open_request(client)
    c = client.post(url+"/supplier-reply",json=body|{"raw_text": TERMS+line_note}).json()
    assert c["can_attest"]
    review = dict(revision=c["revision"], quote_sha256=c["latest_quote"]["sha256"], checked=True,
                  valid_until=c["ship_by"], reference="Illustrative lot 4")
    for change in ({}, {"fit_checked": False}, {"fit_checked":"true"}):
        assert client.post(url+"/confirm-evidence",json=review|change).status_code in (403,422)
        assert client.get(url).json()["revision"] == c["revision"]
    c = client.post(url+"/confirm-evidence",json=review|{"fit_checked":True}).json()
    assert c["state"] == "AWAITING_FINAL_APPROVAL"
    record = c["latest_quote"]["evidence_review"]
    assert record["fit_basis"]=="USER_CONFIRMED" and record["line_id"]==c["target_line_id"]
    assert record["quote_sha256"]==c["latest_quote"]["sha256"]
    c = client.post(url+"/approve-pack",json={
        "revision": c["revision"], "quote_sha256":c["latest_quote"]["sha256"],"acknowledge_cost":True
    }).json()
    assert c["has_pack"]
    with ZipFile(io.BytesIO(client.get(url+"/bundle").content)) as bundle:
        saved = json.loads(bundle.read("dossier.json"))["case"]
    assert saved["quotes"][-1]["evidence_review"]==record


def test_simulated_and_real_review_are_distinct(client):
    url, body = open_request(client)
    held = client.post(url+"/supplier-reply",json=body|{"scenario":"awaiting_sample"}).json()
    assert held["state"]=="AWAITING_EVIDENCE" and not held["can_attest"]
    assert held["latest_quote"]["evidence_review"] is None
    c = client.post(url+"/supplier-reply", json=body|{"revision":held["revision"], "scenario":"supplier_quote"}).json()
    assert c["state"]=="AWAITING_REPLAN_APPROVAL"
    q = c["latest_quote"]
    assert q["evidence_review"]["fit_basis"]=="SIMULATED"
    assert q["evidence_review"]["quote_sha256"] == q["sha256"]
