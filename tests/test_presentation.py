from fastapi.testclient import TestClient
import pytest

from cepa.presentation import PICS,ROOT
from cepa.web_app import app


def test_docs_without_remote_assets_or_validator():
    conn=TestClient(app)
    page=conn.get("/docs")
    assert page.status_code==200
    assert "https://" not in page.text
    assert "connect-src 'self'" in page.headers["content-security-policy"]
    assert "script-src 'self'" in page.headers["content-security-policy"]
    assert "validatorUrl:null" in conn.get("/static/docs.js").text
    assert all(conn.head("/static/vendor/swagger-ui-dist/"+s).status_code==200
               for s in ("swagger-ui.css","swagger-ui-bundle.js"))
    schema=conn.get("/openapi.json").json()["paths"]
    assert "/mcp" in schema
    assert not any(path.startswith("/presenter") for path in schema)
    assert conn.get("/protocol").status_code==200


@pytest.mark.parametrize("offline,demo,here,expected", [
    ("1","1",True,True), ("1","0",True,False), ("1","1",False,False), ("0","1",True,False)])
def test_historic_materials_are_local_only(monkeypatch,offline,demo,here,expected):
    monkeypatch.setenv("ORIGINBRIDGE_DEMO",demo)
    monkeypatch.setenv("CEPA_OFFLINE_ONLY",offline)
    conn=TestClient(app,base_url="http://127.0.0.1" if here else "https://site.invalid")
    for url in ["/presenter/","/presenter/deck/","/presenter/deck/OriginBridge_Pitch_Deck.pdf",
                *("/presenter/deck/assets/"+key for key in PICS)]:
        res=conn.get(url)
        assert res.status_code==(200 if expected else 404)
        assert "no-store" in res.headers["cache-control"]
        if expected and url.endswith("/"):
            assert "historical assumptions" in res.text and "fonts.googleapis" not in res.text
            assert "nonce-" in res.headers["content-security-policy"]
            assert "data.passed ?? 6" not in res.text
        if expected and url.endswith(".pdf"):
            assert res.content==(ROOT/"OriginBridge_Pitch_Deck.pdf").read_bytes()
    assert conn.get("/presenter/deck/assets/teleprompter.html").status_code==404
    assert conn.get("/presenter/deck/assets/OriginBridge_6Min_Pitch_FINAL.mp4").status_code==404
    assert conn.get("/teleprompter",follow_redirects=False).headers["location"]=="/deck/"


def test_mcp_availability_is_not_a_grant(monkeypatch):
    monkeypatch.delenv("ORIGINBRIDGE_MCP_TOKEN",raising=False)
    monkeypatch.setenv("CEPA_OFFLINE_ONLY","1")
    local=TestClient(app)
    assert local.get("/api/mcp").json()["local_drafts"]
    other=TestClient(app,base_url="https://site.invalid")
    assert not other.get("/api/mcp").json()["local_drafts"]
    monkeypatch.setenv("ORIGINBRIDGE_MCP_TOKEN","test-only"*5)
    assert not local.get("/api/mcp").json()["local_drafts"]
