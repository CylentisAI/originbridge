"""Historical exercise copy never supplies an amount or approval in the current catalogue."""

from cepa.planning import examples


def test_original_copy_is_accessible_and_distinct_from_each_current_result(client):
    result = client.get("/api/planning/scenarios")
    assert result.is_success
    payload = result.json()
    assert payload["archive"] == "b63f6c4" and payload["current_assessment"] is False
    assert set(payload["historical_fields"]) == {"title", "summary", "badge"}
    assert payload["scope"] and payload["scope_ar"] and payload["assess"] == "/api/planning/run"
    rows = payload["scenarios"]
    assert len(rows) == 5
    for row in rows:
        prior = examples.DEMO_SCENARIOS[row["id"]]
        assert all(row[key] == prior[key] for key in payload["historical_fields"])
        fresh = client.post("/api/planning/run", json={"shipment": row["shipment"]}).json()
        assert fresh["basis"] == "planning" and len(fresh["radar"]["corridors"]) == 20
        assert row["title"] not in fresh["verdict"]["headline"]
        assert fresh["schedule_verdict"]["evidence"]["sources"]
        assert fresh["receipt_bundle"] is None
