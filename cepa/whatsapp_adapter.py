"""Optional signed inbound WhatsApp adapter. Supplier outreach stays simulated."""
from __future__ import annotations

import hashlib
import hmac
import os
import re

from cepa.agent_runtime import approve_supplier_outreach, create_rescue_case
from cepa.case_store import owner_digest


def verify_whatsapp_challenge(mode, verify_token, challenge):
    expected = os.getenv("WHATSAPP_VERIFY_TOKEN", "")
    if expected and mode == "subscribe" and verify_token and challenge and hmac.compare_digest(
        verify_token.encode(), expected.encode()
    ):
        return challenge
    return None


def verify_meta_signature(raw_body: bytes, signature_header: str | None) -> bool:
    secret = os.getenv("WHATSAPP_APP_SECRET", "").strip()
    if not secret or not signature_header or not signature_header.isascii() or not signature_header.startswith("sha256="):
        return False
    expected = "sha256=" + hmac.new(secret.encode(), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature_header.strip())


def handle_whatsapp_webhook_payload(payload):
    results = []
    for entry in payload.get("entry") or []:
        for change in entry.get("changes") or []:
            for msg in (change.get("value") or {}).get("messages") or []:
                phone = str(msg.get("from") or "")
                mid = str(msg.get("id") or "")
                body = str((msg.get("text") or {}).get("body") or "").strip()
                if not re.fullmatch(r"\d{6,16}", phone) or not mid or not body or len(body) > 5000:
                    continue
                owner = owner_digest("whatsapp:" + phone)
                approval = re.fullmatch(r"(?:APPROVE|اعتماد)\s+(OB-[A-F0-9]{24})\s+(AE-SAMPLE-[A-Z])", body, re.I)
                try:
                    if approval:
                        case = approve_supplier_outreach(approval[1].upper(), supplier_id=approval[2].upper(),
                                                         approver_name="WhatsApp reviewer", owner=owner, external_message_id=mid)
                    elif body.upper() == "DEMO SERUM":
                        case = create_rescue_case(owner=owner, external_message_id=mid, channel="whatsapp_sample")
                    elif any(k in body.lower() for k in ("fob", "export value", "total invoice", "shipment value")):
                        case = create_rescue_case(raw_whatsapp_text=body, channel="whatsapp_inbound",
                                                  owner=owner, external_message_id=mid)
                    else:
                        results.append({"state": "NEEDS_EXPLICIT_COMMAND", "sent": False})
                        continue
                    results.append({"case_id": case["case_id"], "state": case["state"], "sent": False})
                except (PermissionError, ValueError, KeyError):
                    results.append({"state": "NEEDS_REVIEW", "sent": False})
    return {"ok": True, "handled_count": len(results), "results": results}
