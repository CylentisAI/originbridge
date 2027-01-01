"""Sign review records and isolated planning drafts. Neither is an origin certificate."""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import os
from typing import Any

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey


PROFILE = "OpenOrigin/0.2"
LEGACY_PROFILE = "OpenOrigin/0.1"
# A standalone planning draft must never share the case signing identity.
_DRAFT_SIGNER = Ed25519PrivateKey.generate()
DRAFT_PUBLIC_KEY_HEX = _DRAFT_SIGNER.public_key().public_bytes_raw().hex()


def _load_signer() -> Ed25519PrivateKey:
    if local_file := os.getenv("ORIGINBRIDGE_DEMO_KEY_FILE", "").strip():
        from cepa.demo_identity import get_key
        return get_key(local_file)
    configured = os.getenv("ORIGINBRIDGE_SIGNING_KEY_HEX", "").strip()
    if configured:
        return Ed25519PrivateKey.from_private_bytes(bytes.fromhex(configured))
    return Ed25519PrivateKey.generate()


_SIGNER = _load_signer()
KEY_MODE = ("local_demo" if os.getenv("ORIGINBRIDGE_DEMO_KEY_FILE", "").strip()
            else "configured" if os.getenv("ORIGINBRIDGE_SIGNING_KEY_HEX", "").strip() else "ephemeral_demo")
PUBLIC_KEY_HEX = _SIGNER.public_key().public_bytes_raw().hex()
KEY_SHA256 = hashlib.sha256(bytes.fromhex(PUBLIC_KEY_HEX)).hexdigest()


def build_coo_dossier_text(*, shipment: dict, verdict: dict, reviewer_name: str, reviewer_note: str = "",
                           case_record: dict | None = None) -> str:
    """Create a deterministic, reviewable document without inventing missing evidence."""
    body = {
        "schema": "OriginBridge/decision-record/1",
        "scope": "Simulation for professional review. No goods ordered, messages sent, official filing or relief granted.",
        "language_note": "محاكاة للمراجعة المهنية فقط. لا تُعدّ شهادة منشأ أو موافقة جمركية.",
        "reviewer_label": reviewer_name, "note": reviewer_note,
        "shipment": shipment, "decision": verdict, "case": case_record,
    }
    return json.dumps(body, indent=2, ensure_ascii=False, sort_keys=True, allow_nan=False) + "\n"


def sign_manifest(content: dict) -> dict:
    """A detached snapshot signature over the canonical manifest bytes."""
    raw = json.dumps(content, sort_keys=True, separators=(",", ":")).encode("ascii")
    return {"payload_sha256": hashlib.sha256(raw).hexdigest(), "signature_hex": _SIGNER.sign(raw).hex(),
            "public_key_hex": PUBLIC_KEY_HEX, "key_mode": KEY_MODE, "algorithm": "Ed25519"}


def _canonical_dossier_bytes(dossier_text: str) -> bytes:
    return dossier_text.replace("\r\n", "\n").encode("utf-8")


def sign_origin_dossier(
    *,
    dossier_text: str,
    bom_sha256: str,
    rulebook_sha256: str,
    verdict_status: str,
    corridor: str,
    reviewer_name: str,
    pdf_bytes: bytes | None = None,
    planning_draft: bool = False,
) -> dict[str, Any]:
    """Emit an OpenOrigin/0.2 Ed25519 receipt bound to exact dossier bytes and BOM hash."""
    dossier_bytes = _canonical_dossier_bytes(dossier_text)
    dossier_sha256 = hashlib.sha256(dossier_bytes).hexdigest()
    body = {
        "bom_sha256": bom_sha256,
        "corridor": corridor,
        "dossier_sha256": dossier_sha256,
        "issued_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "key_sha256": KEY_SHA256,
        "key_mode": KEY_MODE,
        "profile": PROFILE,
        "pdf_sha256": hashlib.sha256(pdf_bytes).hexdigest() if pdf_bytes else None,
        "reviewer": reviewer_name,
        "rulebook_sha256": rulebook_sha256,
        "status": "approved_simulation_record",
        "verdict_status": verdict_status,
    }
    key, public = _SIGNER, PUBLIC_KEY_HEX
    if planning_draft:
        if pdf_bytes is not None or verdict_status != "QUALIFIES":
            raise ValueError("A standalone draft needs a passing model and cannot seal a case PDF.")
        key, public = _DRAFT_SIGNER, DRAFT_PUBLIC_KEY_HEX
        body.update(status="planning_draft", key_mode="ephemeral_draft",
                    key_sha256=hashlib.sha256(bytes.fromhex(public)).hexdigest())
    canonical = json.dumps(body, sort_keys=True, separators=(",", ":")).encode("ascii")
    signature_hex = key.sign(canonical).hex()
    return {
        "receipt": {**body, "signature": signature_hex},
        "public_key_hex": public,
    }


def verify_origin_receipt(
    *,
    dossier_text: str,
    receipt: dict[str, Any],
    public_key_hex: str,
    expected_bom_sha256: str | None = None,
    pdf_bytes: bytes | None = None,
) -> dict[str, Any]:
    """Independently verify dossier integrity, Ed25519 signature, and optional BOM staleness."""
    reasons: list[str] = []
    if pdf_bytes is not None and hashlib.sha256(pdf_bytes).hexdigest() != receipt.get("pdf_sha256"):
        reasons.append("PDF bytes differ from the reviewed document.")
    if receipt.get("profile") not in (PROFILE, LEGACY_PROFILE):
        reasons.append(f"Unsupported profile: {receipt.get('profile')}")

    actual_dossier_sha256 = hashlib.sha256(_canonical_dossier_bytes(dossier_text)).hexdigest()
    if actual_dossier_sha256 != receipt.get("dossier_sha256"):
        reasons.append("TAMPER DETECTED: Dossier file bytes do not match signed dossier_sha256.")

    if expected_bom_sha256 and expected_bom_sha256 != receipt.get("bom_sha256"):
        reasons.append("STALE APPROVAL: Shipment BOM changed after review. Re-verification required.")

    try:
        pub_bytes = bytes.fromhex(public_key_hex.strip())
        if hashlib.sha256(pub_bytes).hexdigest() != receipt.get("key_sha256"):
            reasons.append("Public key fingerprint does not match receipt key_sha256.")
        pub = Ed25519PublicKey.from_public_bytes(pub_bytes)
        sig_bytes = bytes.fromhex(receipt["signature"])
        body = {k: v for k, v in receipt.items() if k != "signature"}
        canonical = json.dumps(body, sort_keys=True, separators=(",", ":")).encode("ascii")
        pub.verify(sig_bytes, canonical)
    except Exception as exc:
        reasons.append(f"Ed25519 signature check failed: {exc}")

    return {
        "valid": len(reasons) == 0,
        "pdf_checked": pdf_bytes is not None,
        "matches_running_key": public_key_hex.lower().strip() == (DRAFT_PUBLIC_KEY_HEX if receipt.get("status") == "planning_draft" else PUBLIC_KEY_HEX),
        "meaning": "Integrity under the supplied public key only. Confirm its fingerprint independently. This does not authenticate a supplier or establish origin.",
        "profile": receipt.get("profile"),
        "dossier_sha256": actual_dossier_sha256,
        "bom_sha256": receipt.get("bom_sha256"),
        "reasons": reasons,
    }
