"""Production Meta WhatsApp Cloud API Webhook & Outbound Action Gateway.

Runs on the EXACT same Durable Trade-Rescue Agent Runtime (cepa/agent_runtime.py) as the
interactive browser simulator. Supports:
- GET /api/webhooks/whatsapp: Meta hub.challenge verification
- POST /api/webhooks/whatsapp: HMAC-SHA256 X-Hub-Signature-256 verification (when WHATSAPP_APP_SECRET set),
  duplicate message-ID deduplication, inbound exporter commands (APPROVE / APPROVE PIVOT / APPROVE PACK),
  new shipment text parsing, and live Graph API replies (when WHATSAPP_ACCESS_TOKEN & WHATSAPP_PHONE_NUMBER_ID set).
"""
from __future__ import annotations

import hashlib
import hmac
import os
from typing import Any

import httpx

from cepa.agent_runtime import (
    approve_final_pack,
    approve_supplier_outreach,
    create_rescue_case,
    find_latest_case_by_phone,
    get_case,
)


def verify_whatsapp_challenge(mode: str | None, verify_token: str | None, challenge: str | None) -> str | None:
    expected = os.getenv("WHATSAPP_VERIFY_TOKEN", "originbridge-dubai-cepa-verify")
    if mode == "subscribe" and verify_token == expected and challenge:
        return challenge
    return None


def verify_meta_signature(raw_body: bytes, signature_header: str | None) -> bool:
    """Verify Meta X-Hub-Signature-256 header when WHATSAPP_APP_SECRET is configured."""
    secret = os.getenv("WHATSAPP_APP_SECRET", "").strip()
    if not secret:
        # Sandbox / local verification mode when app secret is not set
        return True
    if not signature_header or not signature_header.startswith("sha256="):
        return False
    expected = "sha256=" + hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature_header.strip())


def send_whatsapp_reply(to_phone: str, body_text: str) -> dict[str, Any]:
    """Send live outbound WhatsApp message via Meta Graph API if credentials are configured; dry-run otherwise."""
    token = os.getenv("WHATSAPP_ACCESS_TOKEN", "").strip()
    phone_id = os.getenv("WHATSAPP_PHONE_NUMBER_ID", "").strip()
    if not token or not phone_id:
        return {"sent": False, "mode": "dry_run_no_credentials", "to": to_phone}

    url = f"https://graph.facebook.com/v21.0/{phone_id}/messages"
    payload = {
        "messaging_product": "whatsapp",
        "to": to_phone,
        "type": "text",
        "text": {"body": body_text[:4000]},
    }
    try:
        resp = httpx.post(
            url,
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
            json=payload,
            timeout=15.0,
        )
        return {"sent": resp.status_code in (200, 201), "status_code": resp.status_code, "mode": "meta_cloud_api"}
    except Exception as exc:
        return {"sent": False, "mode": "meta_cloud_api_error", "error": str(exc)[:180]}


def handle_whatsapp_webhook_payload(payload: dict[str, Any]) -> dict[str, Any]:
    """Process an inbound Meta WhatsApp Cloud API JSON webhook payload through the durable runtime."""
    handled: list[dict[str, Any]] = []
    entries = payload.get("entry") or []
    for entry in entries:
        for change in entry.get("changes") or []:
            val = change.get("value") or {}
            messages = val.get("messages") or []
            for msg in messages:
                from_phone = str(msg.get("from") or "")
                ext_id = str(msg.get("id") or "")
                text_body = str((msg.get("text") or {}).get("body") or "").strip()
                if not text_body:
                    continue
                low = text_body.lower()
                existing_case_id = find_latest_case_by_phone(from_phone)

                if existing_case_id and any(k in low for k in ("approve pack", "confirm pack", "موافقة الملف", "اصدار الملف")):
                    case = approve_final_pack(existing_case_id, approver_name=f"WhatsApp {from_phone}")
                    reply = case["messages"][-1]["body_en"]
                    delivery = send_whatsapp_reply(from_phone, reply)
                    handled.append({"case_id": existing_case_id, "action": "approve_final_pack", "state": case["state"], "delivery": delivery})
                elif existing_case_id and any(k in low for k in ("approve", "yes", "ok", "موافقة", "نعم")):
                    current = get_case(existing_case_id)
                    if current["state"] in ("AWAITING_OUTREACH_APPROVAL", "AWAITING_REPLAN_APPROVAL"):
                        case = approve_supplier_outreach(existing_case_id, approver_name=f"WhatsApp {from_phone}")
                    elif current["state"] == "AWAITING_FINAL_APPROVAL":
                        case = approve_final_pack(existing_case_id, approver_name=f"WhatsApp {from_phone}")
                    else:
                        case = current
                    reply = case["messages"][-1]["body_en"]
                    delivery = send_whatsapp_reply(from_phone, reply)
                    handled.append({"case_id": existing_case_id, "action": "approve_command", "state": case["state"], "delivery": delivery})
                else:
                    case = create_rescue_case(
                        raw_whatsapp_text=text_body,
                        exporter_phone=from_phone,
                        channel="whatsapp_cloud_api",
                        external_message_id=ext_id or None,
                    )
                    reply = case["messages"][-1]["body_en"]
                    delivery = send_whatsapp_reply(from_phone, reply)
                    handled.append({"case_id": case["case_id"], "action": "new_case_created", "state": case["state"], "delivery": delivery})
    return {"ok": True, "handled_count": len(handled), "results": handled}
