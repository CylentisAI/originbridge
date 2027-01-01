"""The public directory is a derivative, never a second source of law."""
from hashlib import sha256
import json

from cepa import markets, mcp_server, national
from cepa.treaties import SCREENED
from tools.build_market_directory import rebuild


def test_public_index_equals_a_fresh_read_in_each_market():
    raw = rebuild()
    assert sha256(raw).hexdigest() == markets._DIRECTORY_SHA256
    assert markets._DIRECTORY.read_bytes() == raw
    compiled = json.loads(raw)
    assert set(compiled) == set(SCREENED) and len(compiled) == 20
    assert mcp_server.national_manifest()["markets"] == compiled
    for row in markets.market_directory()["treaties"]:
        assert row["national"] == compiled[row["corridor"]]
    assert not set(compiled).intersection(markets.SIGNED_PENDING_CEPAS)


def test_first_directory_access_needs_no_other_country_readers(monkeypatch):
    def trap(*args):
        raise AssertionError("An unchanged register should read only the index for discovery.")
    monkeypatch.setattr(national, "profile", trap)
    for key in SCREENED:
        assert markets.directory_profile(key)["corridor"] == key
    row = markets.directory_profile("UAE-TR")
    row["supplements"].clear()
    assert markets.directory_profile("UAE-TR")["supplements"]


def test_damaged_index_and_stale_market_do_not_override_a_reader(tmp_path, monkeypatch):
    wrong = tmp_path / "directory.json"
    wrong.write_text('{"UAE-IN":{"lines":1}}', encoding="utf-8")
    monkeypatch.setattr(markets, "_DIRECTORY", wrong)
    markets._directory.cache_clear()
    try:
        assert not markets._directory()
        assert markets.directory_profile("UAE-IN")["indexed"] == 11908
    finally:
        markets._directory.cache_clear()
    for key in ("version", "shipment_controls"):
        live = national.profile("UAE-VN")
        monkeypatch.setattr(markets, "_directory", lambda: {"UAE-VN": {**live, key: "retired", "indexed": -1}})
        assert markets.directory_profile("UAE-VN") == live
