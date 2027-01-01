"""A sale price, supplier offer or entered customs value cannot attest to FOB."""
from copy import deepcopy
import json

import pytest

from cepa import controls, invoice_basis
from cepa.case_store import transaction
from cepa.models import ShipmentInput
from test_commerce_current import start, shipment, sign, terms, approve, ask
from test_product_operations import act, state, event, URL


def bill(term="DDP", invoice=114000, *, iso="MY"):
    src = shipment(iso)
    src["incoterm"] = term
    for doc in src["supporting_docs"]:
        if doc.get("doc_incoterm"):
            doc["doc_incoterm"] = term
        if doc["doc_type"] == "commercial_invoice":
            doc["doc_value_aed"] = invoice
            doc["source_page"] = 3
    return src


def prepared(monkeypatch):
    return start(monkeypatch, source=bill())


def worksheet(**charges):
    if not charges:
        charges = dict(freight=2500, import_clearance=500, duty=10000, tax=1000)
    return dict(export_point="Jebel Ali", reference="Private invoice record 188", page=3, entries=[
        dict(kind=k, amount_aed=v, reference="Private charge record 227-" + str(i), page=i)
        for i, (k, v) in enumerate(charges.items(), 1)
    ])


def margin(x):
    return state(x.web, "margin", x.key)["data"]


def issue(x, action, *, code=200, token=None, **payload):
    return act(x.web, "margin", "invoice_" + action,
               {"token": token or margin(x)["token"], **payload}, key=x.key, code=code)


def reconcile(x, sheet=None):
    review = issue(x, "preview", worksheet=sheet or worksheet())
    assert review["calculation"]["balanced"]
    return issue(x, "confirm", checked=True, worksheet=review["worksheet"], preview_sha256=review["preview_sha256"])


def test_transfer_lands_at_fob_without_changing_origin_input_or_authority(monkeypatch):
    x = prepared(monkeypatch)
    prior = x.read()
    assert prior["doc_audit"]["invoice_basis"] == {"status": "needed"}
    assert not prior["materials_request"]["ready"]
    assert margin(x)["invoice_basis"]["can_review"]
    reply = reconcile(x)
    assert reply["invoice"] == "confirmed" and not reply["sent"]
    current = x.read()
    assert current["state"] == "SCREEN_COMPLETE" and current["materials_request"]["ready"]
    audit = current["doc_audit"]
    assert audit["release_ready"] and not audit["missing_fields"]
    assert audit["invoice_basis"]["status"] == "confirmed"
    assert set(audit["invoice_basis"]) == {"status", "receipt_sha256"}
    assert "Private charge" not in json.dumps(current)
    assert current["shipment"] == prior["shipment"]
    before = margin(x)["invoice_basis"]
    assert before["status"] == "confirmed"
    assert before["invoice_aed"] == 114000 and before["credit_aed"] == 125000
    assert before["calculation"]["computed_aed"] == before["fob_aed"] == 100000
    assert before["worksheet"] == worksheet()
    sealed = sign(x)
    assert sealed["doc_audit"]["invoice_basis"] == audit["invoice_basis"]
    assert not margin(x)["invoice_basis"]["can_withdraw"]
    issue(x, "withdraw", checked=True, receipt_sha256=before["receipt_sha256"], code=403)
    assert not controls.review_documents(ShipmentInput.model_validate(current["shipment"]), [])["release_ready"]


@pytest.mark.parametrize("term,amount,components", [
    ("EXW", 94000, dict(origin_transport=4500, origin_clearance=500, loading=1000)),
    ("FCA", 98000, dict(origin_transport=1100, loading=900)),
    ("FAS", 99000, dict(loading=1000)),
    ("CFR", 100000, dict(freight=0)),
    ("CPT", 103000, dict(freight=3000)),
    ("CIF", 101100.01, dict(freight=900.01, insurance=200)),
    ("CIP", 102100, dict(freight=1200, insurance=900)),
    ("DAP", 104000, dict(freight=1500, delivery=2500)),
    ("DPU", 103000, dict(freight=2500, unloading=500)),
    ("DDP", 114000, dict(freight=2500, import_clearance=500, duty=10000, tax=1000)),
])
def test_term_direction_explicit_zero_and_exact_fils(term, amount, components):
    raw = bill(term, amount)
    if term == "EXW":
        raw["ex_works_value_aed"] = amount
    ship = ShipmentInput.model_validate(raw)
    data = invoice_basis.source(ship)
    assert data["add"] == (term in {"EXW", "FCA", "FAS"})
    declared = worksheet(**components)
    def result():
        return invoice_basis.calculate(data, invoice_basis.Worksheet.model_validate(declared))
    assert result()["computed_aed"] == 100000
    assert result()["balanced"] and result()["has_zero"] == (0 in components.values())
    declared["entries"][0]["amount_aed"] = round(declared["entries"][0]["amount_aed"] + .01, 2)
    assert result()["difference_aed"] == (-.01 if data["add"] else .01)
    assert not result()["balanced"]


@pytest.mark.parametrize("changes,reason", [
    ({"incoterm": "OTHER"}, "term"),
    ({"credit": {"doc_value_aed": 113999.99}}, "ceiling"),  # above FOB, below DDP invoice
    ({"credit": {"doc_incoterm": "FOB"}}, "credit"),
    ({"credit": {"evidence_status": "draft"}}, "credit"),
    ({"invoice": {"doc_consignee": " "}}, "invoice"),
    ({"invoice": {"evidence_status": "draft"}}, "invoice"),
    ({"invoice": {"doc_value_aed": 114000.001}}, "precision"),
    ({"duplicate": 0}, "invoice"), ({"duplicate": -1}, "credit"),
    ({"credit": {"text": "Documentary Credit · Ceiling AED 113,999 · DDP Malaysia"}}, "conflict"),
    ({"credit": {"text": "تم سحب الاعتماد. الوثيقة مزورة."}}, "conflict"),
    ({"invoice": {"text": "Commercial Invoice EX4 · FOB Jebel Ali · AED 650,000"}}, "conflict"),
    ({"invoice": {"text": "Invoice total AED 114,000.01"}}, "conflict"),
    ({"invoice": {"text": "Invoice was cancelled by exporter."}}, "conflict"),
    ({"invoice": {"text": "Pro forma invoice"}}, "conflict"),
    ({"invoice": {"text": "We supplied a different lot."}}, "conflict"),
    ({"invoice": {"text": "هذه الفاتورة ملغاة"}}, "conflict"),
    ({"invoice": {"text": "شرط التسليم FOB"}}, "conflict"),
    ({"invoice": {"text": "إجمالي الفاتورة ١١٥٬٠٠٠ درهم"}}, "conflict"),
])
def test_only_a_single_consistent_non_draft_source_per_party(changes, reason):
    raw = bill()
    if "incoterm" in changes:
        raw["incoterm"] = changes["incoterm"]
    docs = raw["supporting_docs"]
    docs[0].update(changes.get("invoice", {}))
    docs[-1].update(changes.get("credit", {}))
    if "duplicate" in changes:
        docs.append({**docs[changes["duplicate"]], "doc_id": "SECOND-RECORD"})
    ship = ShipmentInput.model_validate(raw)
    assert invoice_basis.source(ship)["error"] == reason
    assert invoice_basis.review(ship) == {"status": "blocked"}
    audit = controls.review_documents(ship, [])
    assert not audit["release_ready"] and not controls.invoice_only_pending(audit)


def test_invoice_page_must_match_the_value_locator_and_credit_reference(monkeypatch):
    raw = bill()
    docs = raw["supporting_docs"]
    docs[0].update(text="شرط التسليم DDP · إجمالي الفاتورة ١١٤٬٠٠٠ درهم · FOB value AED 100,000",
                   field_pages={"doc_value_aed": 7, "doc_incoterm": 4})
    docs[-1].update(text="Credit ceiling AED 125,000.00", field_pages={"doc_value_aed": 9})
    x = start(monkeypatch, source=raw)
    card = margin(x)["invoice_basis"]
    assert (card["term_page"], card["invoice_page"], card["credit_page"]) == (4, 7, 9)
    issue(x, "preview", code=400, worksheet=worksheet())
    reconcile(x, dict(worksheet(), page=7))
    assert x.read()["doc_audit"]["release_ready"]


@pytest.mark.parametrize("change", [
    {"page": 0}, {"page": True}, {"page": 1.5}, {"page": 10000},
    {"reference": "pending"}, {"reference": "مسودة"}, {"reference": "—"},
    {"amount_aed": True}, {"amount_aed": -1}, {"amount_aed": 0.001}, {"amount_aed": "1e4"},
    {"kind": "balancing_amount"}, {"kind": "loading"}, {"kind": "duty"}, {"override": True},
])
def test_amounts_and_locators_are_typed_positive_and_term_specific(change):
    entry = worksheet()
    entry["entries"][0].update(change)
    with pytest.raises(ValueError):
        data = invoice_basis.source(ShipmentInput.model_validate(bill()))
        invoice_basis.calculate(data, invoice_basis.Worksheet.model_validate(entry))


def test_confirmation_requires_the_exact_balanced_previously_checked_document(monkeypatch):
    x = prepared(monkeypatch)
    prior = x.read()
    assert controls.invoice_only_pending(prior["doc_audit"])
    for key in ("drafts", "absent_documents", "discrepancies"):
        assert not controls.invoice_only_pending({**prior["doc_audit"], key: ["open"]})
    assert not controls.invoice_only_pending({**prior["doc_audit"], "missing_fields": ["Another field"]})
    sheet = worksheet()
    sheet["entries"][-1]["amount_aed"] -= .01
    trial = issue(x, "preview", worksheet=sheet)
    assert trial["calculation"]["difference_aed"] == -.01
    issue(x, "confirm", code=403, checked=True, worksheet=sheet, preview_sha256=trial["preview_sha256"])
    valid = issue(x, "preview", worksheet=worksheet())
    args = dict(worksheet=worksheet(), preview_sha256=valid["preview_sha256"])
    for flag in (False, 1, "true", None):
        issue(x, "confirm", code=403, checked=flag, **args)
    issue(x, "confirm", code=403, checked=True, **dict(args, preview_sha256="0" * 64))
    issue(x, "confirm", code=403, checked=True, **dict(args, worksheet=dict(worksheet(), page=3, reference="Another")))
    issue(x, "confirm", code=400, checked=True, source="Voice", **args)
    assert x.read()["revision"] == prior["revision"]
    assert not x.read()["materials_request"]["ready"]
    assert not controls.invoice_only_pending({"release_ready": False})


def test_replay_and_cross_tenant_reuse_do_not_disclose_or_reconfirm(monkeypatch):
    x, y = prepared(monkeypatch), prepared(monkeypatch)
    assert x.key != y.key
    request = event(state(x.web, "margin", x.key), "invoice_preview",
                    {"token": margin(x)["token"], "worksheet": worksheet()})
    record = x.web.post(URL+"action", json=request).json()
    assert record["sensitive"]
    assert x.web.post(URL+"action", json=request).json() == {"replayed": True, "issued": True}
    assert not y.web.post(URL+"action", json=request).is_success
    assert not y.web.get(URL+"state", params={"tab": "margin", "case_id": x.key}).is_success
    args = dict(checked=True, worksheet=record["worksheet"], preview_sha256=record["preview_sha256"])
    issue(y, "confirm", **args, code=403)
    request = event(state(x.web, "margin", x.key), "invoice_confirm", dict(args, token=margin(x)["token"]))
    assert x.web.post(URL+"action", json=request).json()["invoice"] == "confirmed"
    settled = x.read()
    assert x.web.post(URL+"action", json=request).json() == {"replayed": True, "issued": True}
    assert x.read()["revision"] == settled["revision"]
    assert not y.read()["materials_request"]["ready"]
    with transaction() as db:
        stored = db.execute("SELECT answer FROM ob_actions WHERE owner=?", (x.owner,)).fetchall()
    assert all("Private" not in cell[0] for cell in stored)


def test_text_only_guidance_cannot_substitute_for_the_private_confirmation(monkeypatch):
    x = prepared(monkeypatch)
    prior = x.read()
    for text in ("How do I reconcile my invoice to FOB?", "How can I match this invoice to FOB?",
                 "كيف أطابق الفاتورة مع فوب؟", "كيف أراجع فاتورة DDP مع فوب؟"):
        reply = ask(x, text)
        assert reply["invoice_review"] and "DDP" in reply["en"] and "DDP" in reply["ar"]
    reply = x.chat("How do I reconcile my invoice payment after shipment?")["messages"][-1]
    assert reply["tool"] == "outcome_summary" and not reply.get("invoice_review")
    for text in ("I authorise the invoice to FOB match", "اعتمد مطابقة الفاتورة مع فوب الآن"):
        x.chat(text)
        assert x.read()["revision"] == prior["revision"] and not x.read()["materials_request"]["ready"]
    reconcile(x)
    reply = ask(x, "Can you confirm this invoice matches FOB?")
    assert "exporter reconciled" in reply["en"] and "Private" not in str(reply)


def test_separate_approvals_and_scenario_vs_saved_new_price(monkeypatch):
    x = prepared(monkeypatch)
    approved = approve(x, terms(x, price_aed=114000))
    assert approved["approved"] and not x.read()["materials_request"]["ready"]
    reconcile(x)
    approved_basis = margin(x)
    assert approved_basis["approval"] == "revoked"
    assert x.read()["materials_request"]["ready"]
    token = approved_basis["token"]
    revised = dict(approved_basis["terms"], price_aed=115000)
    preview = act(x.web, "margin", "preview", {"token": token, "terms": revised}, key=x.key)
    assert preview["invoice_basis"]["price_change"]
    assert x.read()["materials_request"]["ready"]
    saved = act(x.web, "margin", "save", {"token": token, "terms": revised}, key=x.key)
    assert saved["invoice_withdrawn"] and not x.read()["materials_request"]["ready"]
    conflict = margin(x)["invoice_basis"]
    assert conflict["price_change"] and not conflict["can_review"]
    assert "invoice_update" in margin(x)["selected"]["issues"]
    answer = ask(x, "How do I reconcile my invoice to FOB?")
    assert answer["invoice_review"] and "differs" in answer["en"] and "يختلف" in answer["ar"]
    issue(x, "preview", code=403, worksheet=worksheet())
    for changes in ({"price_aed": 114000, "strategy": "negotiated", "price_change_aed": 1000},
                    {"price_aed": 114000, "incoterm": "CIF", "strategy": "hold"}):
        assert not terms(x, **changes)["invoice_basis"]["can_review"]
    updated = terms(x, price_aed=114000, strategy="hold", incoterm="DDP", price_change_aed=0)
    assert updated["invoice_basis"]["can_review"] and not x.read()["materials_request"]["ready"]
    reconcile(x)
    new = margin(x)["invoice_basis"]
    assert new["receipt_sha256"] != approved_basis["invoice_basis"]["receipt_sha256"]
    issue(x, "withdraw", checked=True, code=403, receipt_sha256=approved_basis["invoice_basis"]["receipt_sha256"])
    issue(x, "withdraw", checked=False, code=403, receipt_sha256=new["receipt_sha256"])
    assert x.read()["materials_request"]["ready"]
    issue(x, "withdraw", checked=True, receipt_sha256=new["receipt_sha256"])
    assert not x.read()["materials_request"]["ready"] and margin(x)["invoice_basis"]["can_review"]


def test_document_rewrite_and_restore_require_another_confirmation_and_material_attestation(monkeypatch):
    from test_negotiation import CASES, _read
    x = prepared(monkeypatch)
    reconcile(x)
    before = x.read()
    def update(value):
        changed = dict(kind="letter_of_credit", doc_id="LC-EX-447", evidence_status="fields",
                       doc_value_aed=value, index=3)
        return _read(x.web.post(CASES+"/"+x.key+"/documents",
                                json={"revision": x.read()["revision"], "changes": [changed]}))
    for value in (124000, 125000):
        update(value)
        c = x.read()
        assert controls.invoice_only_pending(c["doc_audit"])
        assert margin(x)["invoice_basis"]["status"] == "stale"
        assert not c["materials_request"]["ready"]
    who = before["materials_request"]
    args = dict(revision=c["revision"], checked=True, bom_sha256=who["bom_sha256"],
                evidence_sha256=who["evidence_sha256"], reference="Unchanged file", page=1)
    assert not x.web.post(CASES+"/"+x.key+"/approve-materials", json=args).is_success
    reconcile(x)
    assert x.read()["doc_audit"]["invoice_basis"] != before["doc_audit"]["invoice_basis"]
    assert sign(x)["has_pack"]


def test_late_snapshot_error_rolls_back_attestation_and_buyer_revoke(monkeypatch):
    from cepa import outcomes
    x = prepared(monkeypatch)
    approve(x, terms(x, price_aed=114000))
    trial = issue(x, "preview", worksheet=worksheet())
    before = x.read()
    def failed(*args, **kwargs):
        raise ValueError("Atomic snapshot check")
    with monkeypatch.context() as context:
        context.setattr(outcomes, "snapshot", failed)
        issue(x, "confirm", checked=True, worksheet=worksheet(), preview_sha256=trial["preview_sha256"], code=400)
    current = x.read()
    assert current["revision"] == before["revision"]
    assert current["doc_audit"] == before["doc_audit"]
    assert margin(x)["approved"] and not current["materials_request"]["ready"]
    reconcile(x)
    assert x.read()["materials_request"]["ready"] and not margin(x)["approved"]


def negotiated(monkeypatch):
    from cepa import business_clock
    from test_commerce_current import Clock
    from test_negotiation import A, CASES, Exporter, _read
    monkeypatch.setenv("ORIGINBRIDGE_DEMO", "1")
    monkeypatch.setattr(business_clock, "datetime", Clock)
    x = Exporter()
    order = x.read()["original_shipment"]
    order["incoterm"] = "CIF"
    for row in order["supporting_docs"]:
        if row.get("doc_incoterm"):
            row["doc_incoterm"] = "CIF"
        row["text"] = row["text"].replace("FOB Jebel Ali", "CIF Mumbai")
        if row["doc_type"] == "commercial_invoice":
            row.update(source_page=3, doc_value_aed=654000, text="Incoterm CIF Mumbai. Invoice total AED 654,000.")
        if row["doc_type"] == "letter_of_credit":
            row.update(doc_value_aed=664000, text="Credit ceiling AED 664,000 · CIF Mumbai")
    x.key = _read(x.web.post(CASES, json={"shipment":order}))["case_id"]
    x.start()
    supplier = x.handset(A)
    supplier.offer(123000, 8)
    x.choose()
    assert not margin(x)["invoice_basis"]["can_review"]
    _read(x.execute(x.inspection()))
    assert x.read()["state"] == "AWAITING_DOCUMENTS"
    assert controls.invoice_only_pending(x.read()["doc_audit"])
    reconcile(x, worksheet(freight=3000, insurance=1000))
    assert x.read()["state"] == "AWAITING_FINAL_APPROVAL"
    return x, supplier


def test_negotiated_supplier_evidence_never_transfers_across_receipts(monkeypatch):
    from cepa.case_store import _fetch
    from test_negotiation import CASES, _read
    x, supplier = negotiated(monkeypatch)
    old = x.read()
    with transaction() as db:
        raw = _fetch(db, x.key, x.owner)
    ship = ShipmentInput.model_validate(raw["shipment"])
    confirmed = invoice_basis.review(ship, raw)
    assert confirmed == old["doc_audit"]["invoice_basis"]
    for k, changed in (("sha256", "0" * 64), ("evidence_review", {"basis": "Different issuer"}),
                       ("quoted_price_aed", 123001), ("origin_declaration_valid_until", "2099-12-31"),
                       ("quote_valid_until", "2029-12-31"), ("lead_time_days", 9),
                       ("supplier_id", "AE-SAMPLE-B")):
        other = deepcopy(raw)
        other["latest_quote"][k] = changed
        assert invoice_basis.review(ship, other)["status"] == "stale"
    for k, changed in (("version", old["version"]+1), ("selected_supplier_id", "AE-SAMPLE-B")):
        assert invoice_basis.review(ship, {**raw, k: changed})["status"] == "stale"
    tampered = deepcopy(raw)
    tampered["_invoice_basis"]["worksheet"]["entries"][0]["page"] = 17
    assert invoice_basis.review(ship, tampered)["status"] == "stale"
    claim = dict(revision=old["revision"], acknowledge_cost=True, quote_sha256=old["latest_quote"]["sha256"])
    issue(x, "withdraw", checked=True, receipt_sha256=confirmed["receipt_sha256"])
    assert x.read()["state"] == "AWAITING_DOCUMENTS"
    assert not x.web.post(CASES+"/"+x.key+"/approve-pack", json=claim).is_success
    reconcile(x, worksheet(freight=3000, insurance=1000))
    second = x.read()
    assert second["doc_audit"]["invoice_basis"] != confirmed
    assert second["state"] == "AWAITING_FINAL_APPROVAL"
    _read(x.web.post(CASES+"/"+x.key+"/approve-pack", json=dict(claim, revision=second["revision"])))
    x.assert_verified()


def test_supplier_withdrawal_after_receipt_removes_approval_and_old_authority(monkeypatch):
    from test_negotiation import CASES
    x, supplier = negotiated(monkeypatch)
    prior = x.read()
    claim = dict(revision=prior["revision"], acknowledge_cost=True, quote_sha256=prior["latest_quote"]["sha256"])
    supplier.say("We withdraw our offer.")
    assert not x.web.post(CASES+"/"+x.key+"/approve-pack", json=claim).is_success
    assert not x.read()["has_pack"]
    assert margin(x)["invoice_basis"]["status"] != "confirmed"


def test_pricing_saved_from_a_stale_form_still_invalidates_the_newer_receipt(monkeypatch):
    from test_negotiation import CASES, _read
    x = prepared(monkeypatch)
    approve(x, terms(x, price_aed=114000))
    reconcile(x)
    c = x.read()
    revised = dict(kind="letter_of_credit", doc_id="LC-EX-447", index=3, evidence_status="fields",
                   doc_value_aed=124000)
    _read(x.web.post(CASES+"/"+x.key+"/documents", json={"revision": c["revision"], "changes": [revised]}))
    assert margin(x)["stale"] and margin(x)["invoice_basis"]["status"] == "stale"
    reconcile(x)
    assert margin(x)["stale"] and x.read()["materials_request"]["ready"]
    saved = terms(x, price_aed=115000)
    assert saved["invoice_basis"]["status"] == "needed" and not x.read()["materials_request"]["ready"]
    assert saved["invoice_basis"]["price_change"] and not saved["invoice_basis"]["can_review"]


@pytest.mark.parametrize("iso", ["UA", "CL"])
def test_invoice_confirmation_cannot_create_a_duty_forecast_or_post_payment(monkeypatch, iso):
    x = start(monkeypatch, source=bill(iso=iso))
    reconcile(x)
    assert x.read()["doc_audit"]["release_ready"]
    sealed = sign(x)
    assert sealed["deal"] is None
    result = terms(x, price_aed=114000)
    assert not result["can_approve"]
    actual = state(x.web, "outcomes", x.key)["data"]
    assert actual["forecast"]["original"]["gross_aed"] is None
    assert not actual["book"]["closed"] and not actual["book"].get("duty_supported")
    assert "Private invoice" not in json.dumps(actual)


def test_paid_and_approved_amounts_never_receive_invoice_evidence_by_inheritance(monkeypatch):
    x = prepared(monkeypatch)
    reconcile(x)
    sealed = sign(x)
    approved = approve(x, terms(x, price_aed=114000))
    auth = {"token":approved["token"], "digest":approved["source_digest"]}
    buyer = act(x.web, "margin", "download", auth, key=x.key)
    assert not any(k in str(buyer) for k in ("Private charge", "invoice record 188", "LC-EX", "receipt_sha256"))
    actual = state(x.web, "outcomes", x.key)["data"]
    assert not actual["book"]["closed"] and not actual["book"].get("duty_supported")
    assert "Private invoice" not in json.dumps(actual)
    assert sealed["seal_hash"] == x.read()["seal_hash"]


def test_pause_and_pending_media_suspend_invoice_authority(monkeypatch):
    from cepa.invoice_actions import card
    x = prepared(monkeypatch)
    status = margin(x)
    hold = card(x.owner, {**x.read(), "negotiation": {"selection_held": True}}, status)
    assert not hold["can_review"] and "pending" in hold["help"][0]
    preview = issue(x, "preview", worksheet=worksheet())
    assert x.chat("Pause")["paused"]
    paused = margin(x)["invoice_basis"]
    assert not paused["can_review"] and "WhatsApp" in paused["help"][0]
    issue(x, "confirm", worksheet=worksheet(), checked=True, preview_sha256=preview["preview_sha256"], code=403)
    assert not x.read()["materials_request"]["ready"]
    assert not x.chat("Resume")["paused"]
    reconcile(x)
    assert x.read()["materials_request"]["ready"]
