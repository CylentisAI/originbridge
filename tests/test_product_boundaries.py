"""Independently exercise origin and time boundaries across lots of one SKU."""
from datetime import date, timedelta

import pytest

from cepa import passports, product_watch
from test_independent_operations import _lot_plan
from test_product_operations import URL, act, revision, room, state, talk


def _edition(room, p):
    return next(item for item in state(room, "products")["passports"] if item["id"] == p["id"])


def _launch(room, payload):
    key = act(room, "products", "start", payload)["case_id"]
    return state(room, "products", key)["case"]


def test_changing_agreement_requires_new_declarations_before_au_can_pass(room):
    p, day, req = _lot_plan(room, overseas=True)
    update = revision(p, str(day))
    s = update["shipment"]
    s.update(destination_corridor=req["market"], product_hs_code=req["hs"], supporting_docs=[])
    act(room, "products", "revise", update, code=400)
    for line in s["bom_lines"]:
        line["source_reference"] = "   " + line["source_reference"].swapcase() + " "
    act(room, "products", "revise", update, code=400)
    for line in s["bom_lines"]:
        line["origin_verified"] = line["origin_country"] == "AE"
        line["source_reference"] = "AU fresh declaration " + line["line_id"]
        line["declaration_expiry_date"] = str(day + timedelta(days=45)) if line["origin_verified"] else None
    act(room, "products", "revise", update)
    product = _edition(room, p)
    assert product["version"] == 2
    lot = _launch(room, dict(req, version=2))
    assert lot["verdict"]["status"] == "QUALIFIES"
    for line in lot["shipment"]["bom_lines"]:
        assert line["origin_verified"] is (line["origin_country"] == "AE")
    assert not lot["seal_hash"] and not lot["approved_recipients"]
    prior = room.get(URL + "products/" + p["id"] + "/1").json()
    assert prior["snapshot"]["shipment"] == p["shipment"] and prior["replay_matches"]


def test_new_lot_drops_prior_entry_and_parts_assumptions_and_nested_origin(room):
    p, day, req = _lot_plan(room, facts=False)
    update = revision(p, str(day))
    s = update["shipment"]
    s.update(import_country="IN", expected_import_date=str(day + timedelta(days=50)), parts_heading="same_heading")
    line = s["bom_lines"][2]
    line["sub_bom"] = [dict(sub_line_id="S-1", description="Blend", hs_code="330210", origin_country="AE",
                            cost_aed=5000, origin_verified=True)]
    act(room, "products", "revise", update, code=400)
    line["source_reference"] = "Signed tier-two declaration #55"
    act(room, "products", "revise", update)
    req.update(version=2)
    current = _launch(room, req)["shipment"]
    assert not current.get("import_country") and not current.get("parts_heading") and not current.get("expected_import_date")
    assert current["bom_lines"][2]["sub_bom"][0]["origin_verified"]
    changed = _launch(room, dict(req, shipment_id="NEW-AE-KR", market="UAE-KR", hs="330499",
                                 expected_import_date=str(day + timedelta(days=40)), parts_heading="otherwise"))["shipment"]
    assert changed["expected_import_date"] == str(day + timedelta(days=40))
    assert changed["parts_heading"] == "otherwise" and not changed.get("import_country")
    assert not any(row["origin_verified"] or row["declaration_expiry_date"] for row in changed["bom_lines"])
    assert not changed["bom_lines"][2]["sub_bom"][0]["origin_verified"]
    unchanged = _edition(room, p)["shipment"]
    assert unchanged["bom_lines"][2]["sub_bom"][0]["origin_verified"]
    assert unchanged["parts_heading"] == "same_heading" and unchanged["import_country"] == "IN"


def test_expiry_review_runs_through_entry_not_only_dispatch(room):
    p, day, req = _lot_plan(room, facts=False)
    update = revision(p, str(day))
    s = update["shipment"]
    s.update(expected_shipment_date=req["due"], expected_import_date=str(day + timedelta(days=95)))
    line = s["bom_lines"][2]
    line.update(declaration_expiry_date=str(day + timedelta(days=90)), source_reference="New intermediary evidence")
    act(room, "products", "revise", update)
    act(room, "products", "check", {})
    alerts = state(room, "products")["data"]["alerts"]
    assert any(a["product"] == p["id"] and a.get("line_id") == line["line_id"]
               and a["due"] == line["declaration_expiry_date"] and a["priority"] == 3 for a in alerts)
    req.update(version=2, expected_import_date=str(day + timedelta(days=12)))
    act(room, "products", "start", req, code=400)
    req.update(expected_import_date=line["declaration_expiry_date"])
    assert _launch(room, req)["shipment"]["bom_lines"][2]["origin_verified"]
    later = _launch(room, dict(req, shipment_id="NEW-AE-IN", expected_import_date=s["expected_import_date"]))
    assert not later["shipment"]["bom_lines"][2]["origin_verified"]


@pytest.mark.parametrize("market,printed,key,wrong", [
    ("UAE-CR", "3304.99.00.00.30", "330499000030", "330499000011"),
    ("UAE-IL", "٤٨١٩٢٠٠٠٠٠/٧", "4819200000/7", "4819200000/8"),
    ("UAE-NZ", "3304.99.00.19 d", "3304990019D", "3304990019Z"),
])
def test_exact_printed_controls_and_declaration_entries_survive_lot_creation(room, market, printed, key, wrong):
    _, day, req = _lot_plan(room, facts=False)
    req.update(market=market)
    assert passports._market_code(market, printed, date(2026, 12, 29)) == key
    act(room, "products", "start", dict(req, hs=wrong), code=400)
    lot = _launch(room, dict(req, hs=printed))
    assert lot["original_shipment"]["product_hs_code"] == lot["shipment"]["product_hs_code"] == key
    assert lot["verdict"]["evidence"]["national"]["exact"]
    assert lot["verdict"]["economics"].get("buyer_gross_aed") is None


@pytest.mark.parametrize("template", ["Use passport DF50 22 days", "استخدم جواز DF50 ٢٢ يوم"])
def test_member_country_must_be_reconfirmed_in_whatsapp_and_web(room, template):
    p, day, req = _lot_plan(room, facts=False)
    update = revision(p, str(day))
    s = update["shipment"]
    s.update(destination_corridor="UAE-EAEU", product_hs_code="3304999000", import_country="KZ")
    for line in s["bom_lines"]:
        line.update(origin_verified=False, declaration_expiry_date=None)
    act(room, "products", "revise", update)
    req.update(market="UAE-EAEU", version=2, hs=s["product_hs_code"])
    act(room, "products", "start", req, code=400)
    act(room, "products", "start", dict(req, import_country="JP"), code=400)
    previous = len(_edition(room, p)["cases"])
    result = talk(room, template)["messages"][-1]
    assert "KZ" in result["ar"] and "EAEU" in result["en"]
    assert len(_edition(room, p)["cases"]) == previous
    key = talk(room, template + " RU")["active"]
    lot = state(room, "products", key)["case"]
    assert lot["shipment"]["import_country"] == "RU"
    assert not lot["verdict"]["economics"].get("buyer_gross_aed")
    assert not lot["approved_recipients"] and not lot["seal_hash"]
    assert len(_edition(room, p)["cases"]) == previous + 1


def test_monitoring_uses_fresh_entry_and_prices_the_new_basis_separately(room, monkeypatch):
    p, day, req = _lot_plan(room, facts=False)
    update = revision(p, str(day))
    s = update["shipment"]
    s.update(expected_shipment_date=str(day + timedelta(days=5)), expected_import_date=str(day + timedelta(days=6)))
    act(room, "products", "revise", update)
    old = _edition(room, p)
    original = product_watch.evaluate_shipment
    assessed = []

    def recorded(ship):
        value = original(ship)
        if ship.shipment_id == s["shipment_id"]:
            assessed.append(ship.import_day())
            # Independently change only the evidence basis and amount.
            basis = "forecast" if value.economics.get("comparison_basis") != "forecast" else "dated"
            value.economics = dict(value.economics, comparison_basis=basis, buyer_gross_aed=0)
        return value

    monkeypatch.setattr(product_watch, "evaluate_shipment", recorded)
    act(room, "studio", "advance", {"hours": 24 * 8, "confirm": True})
    act(room, "products", "check", {})
    now = state(room, "products")
    assert assessed[-1] == date.fromisoformat(now["day"])
    notice = next(a for a in now["data"]["alerts"] if a["kind"] == "agreement" and a["product"] == p["id"])
    assert notice["current_aed"] == notice["revised_aed"] == 0
    assert notice["exposure_aed"] == old["verdict"]["economics"]["buyer_gross_aed"]
    assert notice["current_basis"] != notice["exposure_basis"]
    en, ar = product_watch.describe(notice)
    assert "Recheck AED 0.00" in en and "إعادة الفحص 0.00" in ar
    en, ar = product_watch.describe(dict(notice, current_aed=None, current_basis="review"))
    assert "Recheck unpriced" in en and "إعادة الفحص غير محدد" in ar
    assert _edition(room, p)["digest"] == old["digest"]
