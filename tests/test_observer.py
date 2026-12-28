from fastapi.testclient import TestClient

from cepa.web_app import app


def test_voluntary_review_protocol_takes_no_feedback_or_identifiers():
    with TestClient(app) as client:
        html = client.get("/trial/")
        assert html.status_code == 200
        assert "frame-ancestors 'none'" in html.headers["Content-Security-Policy"]
        assert "form-action 'none'" in html.headers["Content-Security-Policy"]
        facts = client.get("/api/exercises/desk")
        assert not client.cookies
        assert facts.json()["original"] == 118000
        assert facts.json()["bank_days"] == 12
        assert facts.json()["offers"] == [
            {"supplier": "A", "aed": 124200, "days": 18, "quote_days": 7},
            {"supplier": "B", "aed": 126850, "days": 10, "quote_days": 7},
        ]
        assert client.post("/api/exercises/desk", json={"role":"observer"}).status_code == 405
