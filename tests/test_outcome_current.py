"""No substitution, no quoted supplier, and no implied spend or performance."""
from datetime import date

from cepa import agent_runtime, outcome_evidence, outcomes
from cepa.case_store import transaction
from test_actuals import confirm, receipt, result, upload
from test_commerce_current import approve, sign, start, terms
from test_product_operations import act, state


def received(x, kind, ref, body, *, chat=False):
    shipment = x.read()["shipment"]["shipment_id"]
    text = f"Reference: {ref}\nShipment: {shipment}\n{body}"
    if not chat:
        return upload(x.web, kind, text.encode(), key=x.key)["id"]
    from uuid import uuid4
    reply = x.web.post("/api/cases/chat/attachment", data={"expected": x.key, "mid": uuid4().hex,
        "text": "Outcome " + kind}, files={"file": ("example.txt", text.encode())})
    assert reply.status_code == 200
    message = reply.json()["messages"][-1]
    assert message["tool"] == "collect_actuals" and "held" in message["en"]
    return result(x.web, x.key)["book"]["pending"][0]


def post(x, kind, ref, body, **kw):
    doc = received(x, kind, ref, body, chat=kw.pop("chat", False))
    confirm(x.web, x.key, doc, ref=ref, **kw)
    return doc


def funding(x):
    plan = state(x.web, "invest", x.key)["data"]
    observed = plan["inventory"]["products"][0]["history"]
    assert observed["invoice_count"] == 0 and observed["invoiced_aed"] is None
    return observed


def test_signed_whole_bill_to_documented_purchase_dispute_and_replacement(monkeypatch):
    x = start(monkeypatch)
    seal = sign(x)["seal_hash"]
    act(x.web, "products", "create", {"sku": "FICT-MY-CURRENT", "confirmed": True}, key=x.key)
    approve(x, terms(x, strategy="negotiated", price_change_aed=500, certification_aed=100))
    prepared = result(x.web, x.key)
    forecast = prepared["forecast"]
    assert forecast["selection"] is forecast["quote_hash"] is forecast["line"] is None
    assert not forecast["supply"]["lots"] and not forecast["supply"]["supplier_ids"]
    assert forecast["original"]["gross_aed"] == 14000
    assert forecast["revised"]["approved"] and forecast["revised"]["supplier_extra_aed"] == 0
    assert forecast["revised"]["exporter_delta_aed"] == 400
    assert forecast["revised"]["importer_delta_aed"] == 13500
    assert forecast["revised"]["combined_delta_aed"] == 13900
    assert forecast["revised"]["factors"]["review_basis"] == "current_materials"
    assert prepared["book"]["materials_scope"]["missing_lines"] == ["INPUT-01"]
    assert "supplier_aed" not in prepared["book"]["missing"]
    assert funding(x)["material_spend_aed"] is None
    x.advance(24 * 15)
    assert date.fromisoformat(state(x.web)["day"]) >= date(2027, 1, 13)
    docs = {
        "export": "Shipment dispatched: yes",
        "import": "Declared customs value: AED 112000\nPreference claimed: yes",
        "assessment": "Assessed customs value: AED 112000\nDuty assessed: AED 300\nPreference granted: yes",
        "payment": "Net duty paid: AED 300\nTransaction ID: CASH-DXB-447",
        "broker": "Identical entry value: AED 112000\nDuty without preference: AED 14000",
        "invoice": "Net invoice amount: AED 100500",
        "production": "Total production cost: AED 60200\nTotal material purchases: AED 42200\nUAE material purchases: AED 900",
        "freight": "Actual freight: AED 1000\nActual insurance: AED 100\nSeller transport share: AED 0",
        "buyer": "Buyer confirmed price: AED 100500\nOther buyer costs: AED 200",
        "settlement": "Price settled: AED 100500\nOther seller costs: AED 100\nSeller duty share: AED 0",
        "baseline": "Alternative selling price: AED 100000\nAlternative seller costs ex duty: AED 60000\n"
                    "Alternative buyer extras ex duty: AED 1300\nAlternative payable duty: AED 14000\n"
                    "Alternative customs value: AED 112000\nAlternative seller duty share: AED 0\n"
                    "Alternative material purchases: AED 42000\nAlternative UAE material purchases: AED 0",
    }
    ids = {}
    for kind, text in docs.items():
        ids[kind] = post(x, kind, "FICT-7-" + kind, text, chat=kind == "production")
    now = result(x.web, x.key)
    b = now["book"]
    assert b["closed"] and b["status"] == "reconciled", (b["issues"], b["missing"])
    assert not (b["supplier"] or b["supplier_records"] or b["supplier_scope"])
    assert now["forecast"]["digest"] == forecast["digest"] and b["seal_hash"] == seal
    m = b["metrics"]
    assert m["supplier_aed"] is m["uae_spend_aed"] is m["lead_days"] is None
    assert m["documented_duty_reduction_aed"] == 13700
    assert m["actual_exporter_margin_aed"] == 40200
    assert m["buyer_landed_aed"] == 102100
    assert m["additional_sourcing_aed"] == m["exporter_delta_aed"] == 200
    assert m["additional_uae_procurement_aed"] == 900
    assert m["importer_delta_aed"] == 13200 and m["net_combined_aed"] == 13400
    assert m["duty_variance_aed"] == -300 and m["net_variance_aed"] == -500
    assert now["impact"][0]["confirmed_totals"]["net_combined_aed"] == 13400
    assert funding(x)["material_spend_aed"] == 42200 and funding(x)["material_bills"] == 1
    fields = now["measure_sources"]["additional_uae_procurement_aed"]["parts"]
    assert {item["id"] for item in fields} == {ids["production"], ids["baseline"]}
    for question in ("What were our actual material purchases?", "كم بلغت مشتريات المواد الفعلية؟"):
        msg = x.chat(question)["messages"][-1]
        assert msg["tool"] == "outcome_summary" and "42,200" in msg["en"] and "42,200" in msg["ar"]
    msg = x.chat("How much did I actually pay the supplier?")["messages"][-1]
    assert "No supplier was selected" in msg["en"] and "42,200" not in msg["en"]
    act(x.web, "outcomes", "dispute", {"id": ids["production"], "note": "Check a production amendment",
                                       "confirm": True}, key=x.key)
    assert not result(x.web, x.key)["book"]["closed"]
    assert funding(x)["material_spend_aed"] is None
    post(x, "production", "FICT-revised", docs["production"].replace("60200", "60700").replace("42200", "42700"),
         supersedes=[ids["production"]], note="Updated total and material amount")
    final = result(x.web, x.key)["book"]
    assert final["metrics"]["net_combined_aed"] == 12900 and final["closed"]
    assert funding(x)["material_spend_aed"] == 42700
    assert final["projection"] == b["projection"] and x.read()["seal_hash"] == seal
    assert agent_runtime.get_public_seal_verification(x.key, seal)["valid"]
    with transaction() as db:
        assert db.execute("SELECT count(*) FROM ob_supply_history WHERE owner=? AND case_id=?",
                          (x.owner, x.key)).fetchone()[0] == 0


def invoice(item, name, amount, local):
    return (f"Line: {item}\nSupplier: {name}\nFinal line cost: AED {amount}\n"
            f"UAE purchases for this line: AED {local}")


def test_original_line_rollup_needs_full_bill_and_agrees_with_aggregate(monkeypatch):
    x = start(monkeypatch, multiple=True)
    sign(x)
    first = post(x, "supplier", "L-01", invoice("INPUT-01", "Issuer North", 30100, 100))
    book = result(x.web, x.key)["book"]
    assert book["materials_scope"]["missing_lines"] == ["INPUT-02"]
    assert book["metrics"]["materials_aed"] is None and book["metrics"]["supplier_aed"] is None
    detail = receipt(x.web, x.key, first)
    assert detail["allocation"]["mode"] == "current_line" and detail["allocation"]["line"] == "INPUT-01"
    assert not detail["allocation"]["supplier_ids"] and "selected offer" not in detail["decision"]["scope"]
    second = received(x, "supplier", "L-02", invoice("INPUT-02", "Issuer South", 12000, 1000)
                      .replace("Line:", "رقم البند:"))
    confirm(x.web, x.key, second, ref="L-02", code=400, supersedes=[first], note="Move to another line")
    confirm(x.web, x.key, second, ref="L-02")
    book = result(x.web, x.key)["book"]
    assert book["metrics"]["materials_aed"] == 42100 and book["metrics"]["uae_materials_aed"] == 1100
    assert not (book["supplier_records"] or book["materials_scope"]["missing_lines"])
    assert {r["line_id"] for r in book["links"]["materials_aed"]} == {"INPUT-01", "INPUT-02"}
    production = "Total production cost: AED 60200\nTotal material purchases: AED 42100\nUAE material purchases: AED 1100"
    bad = post(x, "production", "P-01", production.replace("42100", "42101"))
    book = result(x.web, x.key)["book"]
    assert book["status"] == "disputed" and book["metrics"]["materials_aed"] is None
    post(x, "production", "P-02", production, supersedes=[bad], note="Correct the material total")
    b = result(x.web, x.key)["book"]
    assert not b["issues"] and b["metrics"]["materials_aed"] == 42100
    assert len(b["links"]["materials_aed"]) == 3 and not b["supplier_records"]


def test_wrong_material_invoice_and_unscoped_alternative_cannot_be_accepted(monkeypatch):
    x = start(monkeypatch, multiple=True)
    sign(x)
    for i, bad in enumerate((
        invoice("INPUT-01", "Issuer South", 30100, 100),
        invoice("INPUT-02", "Issuer North", 12000, 100),
        invoice("INPUT-11", "Issuer South", 12000, 100),
        invoice("INPUT-01", "Issuer North", 30100, 100) + "\nPartial shipment.",
        invoice("INPUT-01", "Issuer North", 30100, 100) + "\nLine: INPUT-02",
        "Final line cost: AED 30100",
    )):
        ref = "WRONG-" + str(i)
        doc = received(x, "supplier", ref, bad)
        assert receipt(x.web, x.key, doc).get("source_conflict")
        confirm(x.web, x.key, doc, ref=ref, code=400)
        act(x.web, "outcomes", "withdraw", {"id": doc, "note": "Not for this material", "confirm": True},
            key=x.key)
    doc = received(x, "baseline", "ALT-LINE", "Alternative line cost: AED 30000")
    detail = receipt(x.web, x.key, doc)
    assert not detail["suggestions"]
    entry = {"page": 1, "line": 3, "value": "30000"}
    for key in ("alt_sourcing_aed", "alt_materials_aed"):
        confirm(x.web, x.key, doc, ref="ALT-LINE", code=400, entries={key: entry})
    assert not result(x.web, x.key)["book"]["closed"]
    assert not set(outcome_evidence.MATERIAL_TOTALS).intersection(outcome_evidence.fields("baseline"))


def test_unsupported_jordan_tariff_keeps_independently_evidenced_duty_separate(monkeypatch):
    x = start(monkeypatch, "JO")
    c = sign(x)
    assert not c["deal"]
    for kind, text in {
        "export": "Shipment dispatched: yes",
        "import": "Declared customs value: AED 95000\nPreference claimed: yes",
        "assessment": "Assessed customs value: AED 95000\nDuty assessed: AED 1100\nPreference granted: yes",
        "payment": "Net duty paid: AED 1100",
        "broker": "Identical entry value: AED 95000\nDuty without preference: AED 2300",
    }.items():
        post(x, kind, "DOC-JO-" + kind, text)
    current = result(x.web, x.key)
    assert not current["forecast"]["revised"] and current["forecast"]["original"]["gross_aed"] is None
    b = current["book"]
    assert not b["closed"] and b["duty_supported"] and not b["purchase_supported"]
    assert b["metrics"]["documented_duty_reduction_aed"] == 1200
    assert b["metrics"]["duty_variance_aed"] is b["metrics"]["net_combined_aed"] is None
    assert current["impact"][0]["confirmed_totals"]["documented_duty_reduction_aed"] is None


def test_historical_attestation_is_a_prepared_submission_without_a_savings_forecast(monkeypatch):
    x = start(monkeypatch, "CL")
    assert result(x.web, x.key)["book"]["status"] == "unpriced"
    sign(x)
    report = result(x.web, x.key)
    assert report["forecast"]["original"]["benchmark_only"]
    assert report["forecast"]["original"]["gross_aed"] is None
    assert report["book"]["status"] == "submission"
    assert not report["book"]["closed"] and not report["book"].get("supplier_records")


def test_whole_bill_result_does_not_float_to_different_materials(monkeypatch):
    x = start(monkeypatch)
    sign(x)
    post(x, "production", "P-32",
         "Total production cost: AED 60200\nTotal material purchases: AED 42100\nUAE material purchases: AED 1100")
    with transaction(write=True) as db:
        before = outcomes.latest(db, x.owner, x.key)
        assert before["metrics"]["materials_aed"] == 42100
        db.execute("""UPDATE ob_cases SET record=json_set(record,
                   '$.shipment.bom_lines[0].cost_aed', 29999) WHERE owner=? AND id=?""", (x.owner, x.key))
        after = outcomes.latest(db, x.owner, x.key)
        assert after["integrity"] == "materials" and not after["closed"]
        assert after["metrics"]["materials_aed"] is None and not after["purchase_supported"]
        assert after["version"] == before["version"] and after["digest"] == before["digest"]
