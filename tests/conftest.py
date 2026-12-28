"""Keep all tests in offline temporary sandboxes."""
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from cepa.models import ShipmentInput
from cepa.web_app import app


@pytest.fixture(autouse=True)
def local_context(tmp_path, monkeypatch):
    monkeypatch.setenv("ORIGINBRIDGE_DB_PATH", str(tmp_path/"cases.db"))
    for name in ("OPENAI_API_KEY", "WHATSAPP_ACCESS_TOKEN", "WHATSAPP_PHONE_NUMBER_ID",
                 "WHATSAPP_APP_SECRET", "WHATSAPP_VERIFY_TOKEN", "ORIGINBRIDGE_ALLOW_EXTERNAL_INTAKE",
                 "ORIGINBRIDGE_PUBLIC_URL"):
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def client():
    with TestClient(app) as test:
        yield test


def fixture(case_id):
    rows = json.loads((Path(__file__).parent/"fixtures"/"shipments.json").read_text(encoding="utf-8"))
    return ShipmentInput.model_validate(rows[case_id])
