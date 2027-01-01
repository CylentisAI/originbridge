"""Start a loopback-only OriginBridge. Open a browser after the app is ready."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import socket
import sys
import threading
import time
from urllib.request import build_opener, ProxyHandler
import webbrowser

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def is_ready(address: str) -> bool:
    from cepa import __version__
    try:
        with build_opener(ProxyHandler({})).open(address + "api/health", timeout=.8) as response:
            payload = json.loads(response.read(8192))
            return (payload.get("ok") is True and payload.get("version") == __version__
                    and payload.get("outbound") is False and "rule_version" in payload)
    except (ValueError, OSError, AttributeError):
        return False


def show(address, browse):
    for _ in range(70):
        if is_ready(address):
            print(f"\nReady at {address}\n", flush=True)
            if browse:
                webbrowser.open(address)
            return
        time.sleep(.18)
    print("The app has not reported ready. Check the startup messages above.", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8911)
    parser.add_argument("--no-browser", action="store_true")
    options = parser.parse_args()
    if not 1 <= options.port <= 65535:
        parser.error("Select a port from 1 to 65535.")
    os.chdir(ROOT)
    os.environ["CEPA_OFFLINE_ONLY"] = "1"
    os.environ["ORIGINBRIDGE_ALLOW_EXTERNAL_INTAKE"] = "0"
    for name in ("WHATSAPP_ACCESS_TOKEN", "WHATSAPP_PHONE_NUMBER_ID", "WHATSAPP_APP_SECRET",
                 "WHATSAPP_VERIFY_TOKEN", "WHATSAPP_TEST_CONTACTS", "ORIGINBRIDGE_WHATSAPP_MODE"):
        os.environ.pop(name, None)
    host = "127.0.0.1"
    address = f"http://{host}:{options.port}/"
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        try:
            sock.bind((host, options.port))
        except OSError as exc:
            if is_ready(address):
                print("A local instance is already running.")
                show(address, not options.no_browser)
                return 0
            print(f"Cannot use {address} ({exc}). Choose another port with --port.", file=sys.stderr)
            return 1
        import uvicorn
        from cepa.web_app import app
        config = uvicorn.Config(app, host=host, port=options.port, access_log=False)
        server = uvicorn.Server(config)
        threading.Thread(target=show, args=(address, not options.no_browser), daemon=True).start()
        print("Keep this window open while using OriginBridge. Press Ctrl+C to stop.", flush=True)
        server.run(sockets=[sock])
        return 0 if server.started else 1


if __name__ == "__main__":
    raise SystemExit(main())
