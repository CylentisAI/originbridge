"""Source-informed teaching example and direct, deliberately independent input mutations."""
from copy import deepcopy

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from cepa.controls import review_documents
from cepa.engine import evaluate_shipment
from cepa.exercise import material_exercise
from cepa.models import ShipmentInput
from cepa.web_app import app


def test_preference_arithmetic_does_not_override_a_material_conflict():
    with TestClient(app) as client:
        results = []
        for q in ["false", "true"]:
            sample = client.get("/api/exercises/materials?control=" + q).json()
            assert "paragraph 46" in sample["source"]["reference"]
            assert "Allegation" in sample["source"]["status"]
            assert sample["source"]["url"].endswith("#page=171")
            outcome = client.post("/api/run", json={"shipment": sample["shipment"]})
            assert outcome.status_code == 200
            result = outcome.json()
            results.append(result["verdict"])
            assert result["doc_audit"]["checks_total"] == 1
            assert result["doc_audit"]["checks_passed"] == (q == "true")
        held, control = results
        assert held["status"] == "HOLD_EVIDENCE"
        assert "INPUT and LAB" in held["plain_english_summary"]
        assert not held["swap_plans"]
        assert control["status"] == "QUALIFIES"
        for row in results:
            assert row["best_rvc_pct"] == pytest.approx(100 * 50000 / 95000)
            assert row["duty_at_stake_per_shipment_aed"] is None


@pytest.mark.parametrize("update, expected", [
    ({"value": "  NYLON  "}, None),
    ({"value": "polyamide"}, "MATERIAL_MISMATCH"),  # no guessing equivalent grades or aliases
    ({"property": "grade"}, "UNPAIRED_OBSERVATION"),
    ({"line_id": "OTHER"}, "UNKNOWN_MATERIAL"),
])
def test_observation_binding(update, expected):
    ship = material_exercise()["shipment"]
    ship["supporting_docs"][1]["observations"][0].update(update)
    parsed = ShipmentInput.model_validate(ship)
    audit = review_documents(parsed, [])
    assert expected in {d["code"] for d in audit["discrepancies"]} if expected else not audit["discrepancies"]
    if expected:
        assert evaluate_shipment(parsed).status == "HOLD_EVIDENCE"


@pytest.mark.parametrize("change", ["empty", "same_id", "duplicate", "one_source"])
def test_observations_need_two_distinct_documents(change):
    ship = material_exercise(True)["shipment"]
    rows = ship["supporting_docs"]
    if change == "empty":
        rows[1]["observations"] = []
    if change == "same_id":
        rows[0]["doc_id"] = " lab "
    if change == "duplicate":
        rows[1]["observations"] *= 2
    if change == "one_source":
        rows.pop()
    assert evaluate_shipment(ShipmentInput.model_validate(ship)).status == "HOLD_EVIDENCE"


@pytest.mark.parametrize("control", [True, False])
def test_material_exercise_replays_an_explicit_historical_edition(control):
    data = material_exercise(control)
    x = data["shipment"]
    assert x["assessment_date"] == data["source"]["assessment_date"] == "2025-01-31"
    assert x["product_hs_code"] == "60063100"
    # Only the historic demonstration uses the older date. Real applications
    # at and beyond the mixed-duty boundary still need two additional inputs.
    for on in ("2025-02-02", "2026-12-29"):
        current = ShipmentInput.model_validate(dict(x, assessment_date=on))
        y = evaluate_shipment(current)
        assert y.status == "HOLD_SCOPE" and "kilograms" in y.plain_english_summary
        assert y.duty_at_stake_per_shipment_aed is None
        assert bool(review_documents(current, [])["discrepancies"]) != control


def test_third_report_cannot_silently_replace_an_earlier_result():
    ship = material_exercise(True)["shipment"]
    docs = ship["supporting_docs"]
    docs.append(deepcopy(docs[-1]))
    docs[-1]["doc_id"] = "LAB2"
    docs[-1]["observations"][0]["value"] = "polyester"
    x = review_documents(ShipmentInput.model_validate(ship), [])
    assert x["checks_total"] == 2 and x["checks_passed"] == 1
    assert x["discrepancies"][0]["doc_ids"] == ["INPUT", "LAB2"]


def test_blank_attribute_does_not_count():
    ship = material_exercise()["shipment"]
    ship["supporting_docs"][0]["observations"][0]["value"] = "    "
    with pytest.raises(ValidationError):
        ShipmentInput.model_validate(ship)
