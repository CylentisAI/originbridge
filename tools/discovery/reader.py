"""Bounded, credential-free parser for a single untrusted public response."""
from __future__ import annotations

import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))


def main():
    if sys.platform == "linux":
        import resource
        resource.setrlimit(resource.RLIMIT_AS, (768 * 2 ** 20,) * 2)
        resource.setrlimit(resource.RLIMIT_CPU, (35, 36))
        resource.setrlimit(resource.RLIMIT_FSIZE, (0, 0))
    from cepa.discovery.contracts import SOURCE_LIMIT
    sid, mode = sys.argv[1:]
    data = sys.stdin.buffer.read(SOURCE_LIMIT + 1)
    if not data or len(data) > SOURCE_LIMIT:
        raise ValueError("Unexpected source length.")
    def restricted(event, args):
        if event.startswith(("socket.", "subprocess.", "os.exec", "os.spawn", "os.system", "os.startfile")):
            raise PermissionError("The parser has no communication tools.")
    sys.addaudithook(restricted)
    if sid == "un-entities" and mode == "parse":
        from cepa.discovery.screening import un_snapshot
        result = un_snapshot(data)
    else:
        from tools.discovery.providers import provider
        if mode not in {"parse", "resolve"}:
            raise ValueError("Unknown public source.")
        module = provider(sid.split(":")[0])
        if mode == "resolve":
            result = module.child_feed(sid, data)
        else:
            result = list(module.parse(sid, data))
    raw = json.dumps(result, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode("utf-8")
    if len(raw) > 24 * 1024 * 1024:
        raise ValueError("Parsed data exceeds budget.")
    sys.stdout.buffer.write(raw)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        raise SystemExit(2) from None
