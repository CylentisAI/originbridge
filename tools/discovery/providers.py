"""One allowlist for pinning, refreshing and replaying reviewed public catalogues."""
from importlib import import_module

# Never treat a publisher response, URL or search term as a module name.
_READERS = {"gulf": "gulf", "west": "west", "east": "east", "precision": "precision",
            "fittings": "fittings", "emirates": "emirates", "packaging": "packs"}


def provider(prefix):
    if prefix not in _READERS:
        raise ValueError("Unknown public source.")
    return import_module("tools.discovery." + _READERS[prefix])


def catalogues():
    for prefix in _READERS:
        yield provider(prefix)
