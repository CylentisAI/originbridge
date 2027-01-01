"""A material attestation never approves buyer terms, a purchase or a tariff."""
from datetime import datetime, timezone

import pytest

from cepa import business_clock
from cepa.market_shipment import example
from test_negotiation import CASES, Exporter, _read
from test_product_operations import act, state


class Clock(datetime):
    @classmethod
    def now(cls, tz=None):
        return datetime(2026, 12, 30, 8, tzinfo=timezone.utc).astimezone(tz)


def shipment(iso, multiple=False):
    s = example("UAE-" + iso).model_dump()
    s.update(declared_net_weight_kg=1200, consignee_name="Fictional Buyer", supporting_docs=[],
             expected_shipment_date="2027-01-11", expected_import_date="2027-01-13")
    first = s["bom_lines"][0]
    first.update(swappable=True, supplier_name="Issuer North")
    if multiple:
        first["cost_aed"] = 30000
        s["bom_lines"].append({**first, "line_id": "INPUT-02", "cost_aed": 12000,
                               "supplier_name": "Issuer South"})
    for kind in ("commercial_invoice", "packing_list", "bill_of_lading"):
        d = dict(doc_id="FICT-447-" + kind, doc_type=kind, text="Exercise fields",
                 doc_hs_code=s["product_hs_code"], doc_consignee=s["consignee_name"])
        if kind == "commercial_invoice":
            d["doc_value_aed"] = s["fob_value_aed"]
        else:
            d["doc_net_weight_kg"] = s["declared_net_weight_kg"]
        if kind != "packing_list":
            d["doc_incoterm"] = s["incoterm"]
        s["supporting_docs"].append(d)
    s["supporting_docs"].append(dict(doc_id="LC-EX-447", doc_type="letter_of_credit",
                                     text="LC fields from exercise", doc_value_aed=125000,
                                     doc_incoterm=s["incoterm"], doc_consignee=s["consignee_name"],
                                     doc_expiry_date="2027-03-31"))
    return s


def start(monkeypatch, iso="MY", multiple=False, *, source=None):
    monkeypatch.setenv("ORIGINBRIDGE_DEMO", "1")
    monkeypatch.setattr(business_clock, "datetime", Clock)
    x = Exporter(create=False)
    result = _read(x.web.post(CASES, json={"shipment": source or shipment(iso, multiple)}))
    x.key = result["case_id"]
    _read(x.web.post(CASES + "/chat/focus", json={"case_id": x.key}))
    assert x.read()["state"] == "SCREEN_COMPLETE"
    return x


def sign(x):
    c = x.read()
    m = c["materials_request"]
    assert m["ready"] and c["review_basis"] == "current_materials"
    data = dict(revision=c["revision"], bom_sha256=m["bom_sha256"], evidence_sha256=m["evidence_sha256"],
                checked=True, reference="Private file 4412", page=6)
    _read(x.web.post(CASES + "/" + x.key + "/approve-materials", json=data))
    c = x.read()
    assert c["state"] == "PACK_GENERATED" and c["has_pack"] and c["materials_review"]
    assert not any(c.get(k) for k in ("latest_quote", "quotes", "target_line_id", "selected_supplier"))
    return c


def terms(x, **changes):
    r = state(x.web, "margin", x.key)["data"]
    t = dict(r["terms"], place="Jebel Ali", assumptions_confirmed=True)
    if r["partner_valuation"]:
        t.update(value_link="independent", tax_basis="excluded", valuation_reference="Private import basis")
    t.update(changes)
    act(x.web, "margin", "save", {"terms": t, "token": r["token"]}, key=x.key)
    return state(x.web, "margin", x.key)["data"]


def approve(x, saved):
    auth = {"token": saved["token"], "digest": saved["source_digest"], "acknowledge": True}
    answer = act(x.web, "margin", "approve", auth, key=x.key)
    assert not answer["sent"] and answer["approval"] == "approved"
    return state(x.web, "margin", x.key)["data"]


def ask(x, q):
    reply = x.chat(q)["messages"][-1]
    assert reply["tool"] == "commercial_advice" and reply["read_only"]
    return reply


@pytest.mark.parametrize("iso,amount", [("MY", "14,000.00"), ("IN", "11,200.00")])
def test_current_materials_give_both_deltas_and_never_offer_a_replacement(monkeypatch, iso, amount):
    x = start(monkeypatch, iso)
    before = state(x.web, "margin", x.key)["data"]
    assert before["current_materials"] and before["proposal"]["basis"] == "current"
    assert not before["offer"] and before["limits"]["max_extra_aed"] is None
    c = sign(x)
    assert not state(x.web, "margin", x.key)["data"]["approved"]
    for q in ("Who gets the savings?", "What do I keep without changing suppliers?",
              "كم يطلع لي وللمشتري؟", "كم أربح بدون تغيير المورد؟"):
        reply = ask(x, q)
        assert "no supplier change" in reply["en"] and "unchanged" in reply["en"]
        assert amount in reply["en"] and amount in reply["ar"]
        assert "المواد الحالية" in reply["ar"] and "لا يتغير" in reply["ar"]
    for q in ("If I change the packaging supplier how much do I make?", "لو غيّرت مورد التغليف، كم أربح؟"):
        reply = ask(x, q)
        assert "separate bill" in reply["en"] and "قائمة مواد مستقلة" in reply["ar"]
        assert amount not in reply["en"] + reply["ar"]
    assert x.read()["revision"] == c["revision"]
    r = state(x.web, "margin", x.key)["data"]
    act(x.web, "margin", "preview", {"terms": dict(r["terms"], replacement_total=42100),
                                      "token": r["token"]}, key=x.key, code=400)
    priced = terms(x, certification_aed=300)
    assert priced["selected"]["exporter_delta_aed"] == -300
    assert priced["selected"]["supplier_extra_aed"] == 0
    assert not priced["can_approve"]
    assert "300" in ask(x, "Who gets the savings?")["en"]
    assert not state(x.web, "outcomes", x.key)["data"]["book"]["closed"]


def test_ddp_model_keeps_exporter_relief_separate_from_evidence_release(monkeypatch):
    supplied = shipment("MY")
    supplied["incoterm"] = "DDP"
    for doc in supplied["supporting_docs"]:
        if doc.get("doc_incoterm"):
            doc["doc_incoterm"] = "DDP"
        if doc["doc_type"] == "commercial_invoice":
            doc["doc_value_aed"] = 114000
    x = start(monkeypatch, source=supplied)
    assert not x.read()["materials_request"]["ready"]
    result = terms(x, price_aed=114000)
    assert result["selected"]["exporter_delta_aed"] == 14000
    assert result["selected"]["importer_delta_aed"] == 0
    assert not x.read()["materials_request"]["ready"]
    r = ask(x, "Who gets the savings?")
    assert "margin rises by AED 14,000" in r["en"] and "Buyer saving AED 0" in r["en"]
    assert "يرتفع" in r["ar"] and "وفر المشتري 0" in r["ar"]


def test_signed_materials_and_buyer_authority_expire_independently(monkeypatch):
    x = start(monkeypatch)
    agreed = approve(x, terms(x, strategy="negotiated", price_change_aed=500))
    assert agreed["approved"]
    c = sign(x)
    revised = state(x.web, "margin", x.key)["data"]
    assert not revised["approved"] and revised["approval"] == "stale"
    old = {"token": agreed["token"], "digest": agreed["source_digest"]}
    act(x.web, "margin", "download", old, key=x.key, code=400)
    approved = approve(x, revised)
    auth = {"token": approved["token"], "digest": approved["source_digest"]}
    copy = act(x.web, "margin", "download", auth, key=x.key)
    assert all(k not in str(copy) for k in ("Issuer North", "Private file", "INPUT-01", "42,000", "Private import"))
    assert "100,500.00" in copy["buyer"]["en"] and "13,500.00" in copy["buyer"]["ar"]
    act(x.web, "margin", "revoke", auth, key=x.key)
    assert x.read()["seal_hash"] == c["seal_hash"]
    assert state(x.web, "margin", x.key)["data"]["approval"] == "revoked"


@pytest.mark.parametrize("iso,explanation", [("JO", "GAFTA"), ("UA", "origin test"), ("CL", "Historical comparison")])
def test_unpriced_pack_is_no_approval_or_forecast(monkeypatch, iso, explanation):
    x = start(monkeypatch, iso)
    assert sign(x)["deal"] is None
    priced = terms(x)
    assert not priced["can_approve"] and not priced["buyer"] and not priced.get("sourcing_trial")
    assert explanation in ask(x, "Who gets the savings?")["en"]
    out = state(x.web, "outcomes", x.key)["data"]
    assert out["forecast"]["original"]["gross_aed"] is None and out["forecast"]["revised"] is None
    assert out["forecast"]["materials_review"]["version"] == 1 and out["current_materials"]
    assert all(v is None for v in out["book"]["metrics"].values())
