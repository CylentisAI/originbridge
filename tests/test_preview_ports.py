"""The preview and standalone phones can coexist with older offline rehearsals."""
import pytest

from cepa import local_ports


def test_local_ports(monkeypatch):
    monkeypatch.delenv("OB_EXPORTER_PORT", raising=False)
    monkeypatch.delenv("OB_HANDSET_PORT", raising=False)
    monkeypatch.setenv("ORIGINBRIDGE_LOCAL_HANDSETS", "1")
    monkeypatch.setenv("ORIGINBRIDGE_DEMO", "1")
    monkeypatch.setenv("CEPA_OFFLINE_ONLY", "1")
    assert local_ports.handset_link() == 8982 and local_ports.exporter_port() == 8981
    monkeypatch.setenv("OB_EXPORTER_PORT", "8996")
    monkeypatch.setenv("OB_HANDSET_PORT", "8997")
    assert local_ports.handset_link() == 8997 and local_ports.exporter_port() == 8996
    for raw in ("8996","-1","٨٩٩٦","80","65536","foo","8997/path"," ", "8982@elsewhere"):
        monkeypatch.setenv("OB_HANDSET_PORT", raw)
        with pytest.raises(ValueError):
            local_ports.handset_link()
    monkeypatch.setenv("ORIGINBRIDGE_DEMO","0")
    assert local_ports.handset_link() is None
    monkeypatch.setenv("ORIGINBRIDGE_DEMO","1")
    monkeypatch.setenv("CEPA_OFFLINE_ONLY","0")
    assert local_ports.handset_link() is None
