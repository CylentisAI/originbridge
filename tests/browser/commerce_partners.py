"""Disposable loopback server. Only generated fixtures enter this browser test."""
from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from threading import Thread
from time import sleep


class Anchor(datetime):
    @classmethod
    def now(cls, tz=None):
        return datetime(2026, 12, 30, 6, tzinfo=timezone.utc).astimezone(tz)


def main():
    repo = Path(__file__).resolve().parents[2]
    os.chdir(repo)
    sys.path[:0] = [str(repo), str(repo / "tests")]
    for key in tuple(os.environ):
        if key.startswith(("OPENAI_", "WHATSAPP_", "OB_HANDSETS_", "ORIGINBRIDGE_", "CEPA_")):
            del os.environ[key]
    os.environ.update(CEPA_OFFLINE_ONLY="1", ORIGINBRIDGE_DEMO="1",
                      ORIGINBRIDGE_ALLOW_EXTERNAL_INTAKE="0", ORIGINBRIDGE_WHATSAPP_MODE="recording",
                      APP="http://127.0.0.1:8994")
    import uvicorn
    with tempfile.TemporaryDirectory(prefix="fictional-") as tmp:
        os.environ.update(ORIGINBRIDGE_DB_PATH=str(Path(tmp) / "private.db"),
                          TEST_SHIPMENTS=str(Path(tmp) / "shipments.json"))
        from cepa import business_clock
        business_clock.datetime = Anchor
        from cepa.web_app import app
        from test_commerce_partners import supplied
        from test_investment_partners import portfolio
        from test_commerce_current import shipment as current_bill
        from test_invoice_basis import bill as invoice_case
        samples = {}
        for iso in ("MY", "UA", "CL"):
            shipment = (portfolio(iso)[0][0]["shipment"] if iso == "UA" else supplied(iso).model_dump())
            shipment.update(scenario_kind="sample", sourcing_mode="exercise", shipment_id=f"FICT-07-{iso}",
                            expected_import_date="2027-01-11", expected_shipment_date="2027-01-11")
            samples[iso] = shipment
        samples["SIGNED"] = current_bill("MY")
        samples["DDP"] = invoice_case()
        samples["FRAMES"] = portfolio("CL")[0][0]["shipment"]
        samples["FRAMES"].update(scenario_kind="sample", sourcing_mode="exercise", shipment_id="FRAMES-07")
        Path(os.environ["TEST_SHIPMENTS"]).write_text(json.dumps(samples), encoding="utf-8")
        server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=8994,
                                              log_level="error", access_log=False))
        task = Thread(target=server.run, daemon=True)
        task.start()
        try:
            for _ in range(240):
                if server.started or not task.is_alive():
                    break
                sleep(0.05)
            if not server.started:
                raise RuntimeError("Private test server unavailable. No browser opened.")
            subprocess.run(["node", "tests/browser/commerce-partners.cjs"], check=True, timeout=240)
        finally:
            server.should_exit = True
            task.join(15)
            if task.is_alive():
                raise RuntimeError("Private test server did not exit.")


if __name__ == "__main__":
    main()
