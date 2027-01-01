"""Run the browser suite in a private offline exercise process on loopback."""
from __future__ import annotations

import gc
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from threading import Thread
from time import sleep


def main():
    suites = {"commerce": "tests/browser/commerce.cjs",
              "operations": "tests/browser/independent-operations.cjs"}
    if len(sys.argv) > 2 or (len(sys.argv) == 2 and sys.argv[1] not in suites):
        raise SystemExit("Use commerce or operations.")
    suite = suites[sys.argv[1] if len(sys.argv) == 2 else "commerce"]
    root = Path(__file__).resolve().parents[2]
    os.chdir(root)
    sys.path.insert(0, str(root))
    for key in list(os.environ):
        if key.startswith(("OPENAI_", "WHATSAPP_", "OB_HANDSETS_", "ORIGINBRIDGE_")):
            del os.environ[key]
    os.environ.update(CEPA_OFFLINE_ONLY="1", ORIGINBRIDGE_ALLOW_EXTERNAL_INTAKE="0", ORIGINBRIDGE_DEMO="1",
                      APP="http://127.0.0.1:8993")
    import uvicorn

    with tempfile.TemporaryDirectory(prefix="ob-commerce-") as tmp:
        os.environ["ORIGINBRIDGE_DB_PATH"] = str(Path(tmp) / "fictional.db")
        from cepa.web_app import app
        server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=8993,
                                              log_level="warning", access_log=False))
        task = Thread(target=server.run, daemon=True)
        task.start()
        try:
            for _ in range(600):
                if server.started or not task.is_alive():
                    break
                sleep(0.05)
            if not server.started:
                raise RuntimeError("The private test service failed to start. No browser was opened.")
            subprocess.run(["node", suite], cwd=root, timeout=480, check=True)
        finally:
            server.should_exit = True
            task.join(15)
            if task.is_alive():
                raise RuntimeError("Test service did not exit in time.")
            gc.collect()


if __name__ == "__main__":
    main()
