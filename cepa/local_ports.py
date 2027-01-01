"""Optional loopback development ports. Never configured by a client or a link."""
from __future__ import annotations

import os

from cepa.business_clock import local_enabled


def _port(setting, default):
    raw = os.environ.get(setting, str(default))
    if not (raw.isascii() and raw.isdecimal() and 4 <= len(raw) <= 5 and 1024 <= int(raw) <= 65535):
        raise ValueError(f"Invalid loopback port in {setting}")
    return int(raw)


def handset_port():
    return _port("OB_HANDSET_PORT", 8982)


def exporter_port():
    return _port("OB_EXPORTER_PORT", 8981)


def handset_link():
    if not local_enabled() or os.getenv("ORIGINBRIDGE_LOCAL_HANDSETS") != "1":
        return None
    port = handset_port()
    if port == exporter_port():
        raise ValueError("Use different exporter and handset ports.")
    return port
