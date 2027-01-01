"""Two loopback builds may coexist in a browser. Only one owns a given exercise."""
import os

import pytest
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from cepa import demo_identity, ops_access


def test_ordinary_public_and_separate_private_sessions(monkeypatch):
    usual = ("ob_session", "ob_exercise", "ob_in_exercise")
    monkeypatch.setenv("ORIGINBRIDGE_LOCAL_PROFILE", "founder")
    monkeypatch.setenv("ORIGINBRIDGE_DEMO", "1")
    monkeypatch.setenv("CEPA_OFFLINE_ONLY", "1")
    assert ops_access.session_cookie_names() == tuple(n + "_founder" for n in usual)
    monkeypatch.setenv("ORIGINBRIDGE_LOCAL_PROFILE", "wrong; profile")
    with pytest.raises(ValueError):
        ops_access.session_cookie_names()
    monkeypatch.setenv("CEPA_OFFLINE_ONLY", "0")
    assert ops_access.session_cookie_names() == usual
    monkeypatch.setenv("CEPA_OFFLINE_ONLY", "1")
    monkeypatch.delenv("ORIGINBRIDGE_DEMO")
    assert ops_access.session_cookie_names() == usual


def test_demo_identity_cannot_override_a_real_key_or_enable_itself(monkeypatch, tmp_path):
    target = tmp_path / "test.dpapi"
    monkeypatch.delenv("ORIGINBRIDGE_DEMO", raising=False)
    with pytest.raises(RuntimeError):
        demo_identity.get_key(str(target))
    monkeypatch.setenv("ORIGINBRIDGE_DEMO", "1")
    monkeypatch.setenv("CEPA_OFFLINE_ONLY", "0")
    with pytest.raises(RuntimeError):
        demo_identity.get_key(str(target))
    monkeypatch.setenv("CEPA_OFFLINE_ONLY", "1")
    monkeypatch.setenv("ORIGINBRIDGE_SIGNING_KEY_HEX", "not-a-key")
    with pytest.raises(RuntimeError):
        demo_identity.get_key(str(target))
    monkeypatch.delenv("ORIGINBRIDGE_SIGNING_KEY_HEX")
    with pytest.raises(RuntimeError):
        demo_identity.get_key("relative.dpapi")
    assert not target.exists()


def test_local_demo_identity_reloads_without_changing_a_signature(monkeypatch, tmp_path):
    monkeypatch.setenv("ORIGINBRIDGE_DEMO", "1")
    monkeypatch.setenv("CEPA_OFFLINE_ONLY", "1")
    monkeypatch.delenv("ORIGINBRIDGE_SIGNING_KEY_HEX", raising=False)
    path = tmp_path / "local.dpapi"
    if os.name != "nt":
        with pytest.raises(RuntimeError, match="Windows"):
            demo_identity.get_key(str(path))
        assert not path.exists()
        return
    first = demo_identity.get_key(str(path))
    assert isinstance(first, Ed25519PrivateKey)
    original = path.read_bytes()
    assert first.private_bytes_raw() not in original
    signature = first.sign(b"test exercise")
    later = demo_identity.get_key(str(path))
    later.public_key().verify(signature, b"test exercise")
    assert path.read_bytes() == original
    with pytest.raises(InvalidSignature):
        later.public_key().verify(signature, b"a change")
    path.write_bytes(b"damaged")
    with pytest.raises(RuntimeError):
        demo_identity.get_key(str(path))
    assert path.read_bytes() == b"damaged"
