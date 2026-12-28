import json
import struct

from fastapi.testclient import TestClient

from cepa.web_app import DECK, PUBLIC_MEDIA, app


def test_only_approved_presentation_assets_are_served():
    with TestClient(app) as client:
        for name in PUBLIC_MEDIA:
            head = client.head("/deck/assets/" + name)
            assert head.status_code == 200, name
            assert int(head.headers["content-length"]) == (DECK / "assets" / name).stat().st_size
            assert "camera=()" in head.headers["permissions-policy"]
        for suffix in ["OriginBridge_6Min_Pitch_FINAL.mp4", "other.mp4", "preview.mov", "raw.wav",
                       "v2-benchmark.png", "editorial-uae-factory.jpg", "slide-15.png", "private.txt"]:
            assert client.get("/deck/assets/" + suffix).status_code == 404
        assert client.get("/teleprompter", follow_redirects=False).headers["location"] == "/deck/"
        assert client.get("/deck/OriginBridge_Pitch_Deck.pdf").content.startswith(b"%PDF")
        home = client.get("/deck/")
        assert "script-src 'self'" in home.headers["content-security-policy"]
        assert "assets/OriginBridge_Demo.vtt" in home.text


def test_web_deck_matches_assets_and_contains_no_founder_notes():
    payload = (DECK / "assets" / "deck-data.js").read_text(encoding="utf-8")
    slides = json.loads(payload.split("window.OriginBridgeSlides=", 1)[1])
    assert len(slides) == 14
    assert "Working demo" == slides[4]["section"]
    assert all("notes" not in slide for slide in slides)
    for n in range(1, 15):
        with (DECK / "assets" / f"slide-{n:02}.png").open("rb") as f:
            assert struct.unpack(">II", f.read(24)[16:]) == (1920, 1080)


def test_video_supports_seeking_and_meets_time_limit():
    with TestClient(app) as client:
        segment = client.get("/deck/assets/OriginBridge_Demo.mp4", headers={"Range": "bytes=0-1023"})
        assert segment.status_code == 206
        assert segment.headers["content-type"] == "video/mp4"
        assert len(segment.content) == 1024
        assert b"moov" in segment.content
        header = segment.content.index(b"mvhd") + 4
        version = segment.content[header]
        start = header + (20 if version == 1 else 12)
        scale, duration = struct.unpack_from(">IQ" if version == 1 else ">II", segment.content, start)
        assert 0 < duration / scale == 115 <= 120
        captions = client.get("/deck/assets/OriginBridge_Demo.vtt")
        assert captions.headers["content-type"].startswith("text/vtt")
        assert captions.text.startswith("WEBVTT")
        assert "Delivery takes 18." in captions.text
