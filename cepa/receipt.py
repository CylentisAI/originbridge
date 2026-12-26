"""OpenOrigin/0.1 — Portable, offline-verifiable Ed25519 Certificate-of-Origin Evidence Receipt.

Binds:
  - exact exported Dubai Chamber CoO Evidence Dossier bytes (SHA-256),
  - exact BOM & shipment snapshot hash (SHA-256 — detects stale edits!),
  - exact UAE CEPA rulebook version hash (SHA-256),
  - explicit human reviewer acknowledgement flag (never claims customs issuance).
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from typing import Any

from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)

PROFILE = "OpenOrigin/0.1"

# Ephemeral process keypair for demo/rehearsal; production pilot binds to an institutional key registry.
_SIGNER = Ed25519PrivateKey.generate()
PUBLIC_KEY_BYTES = _SIGNER.public_key().public_bytes_raw()
PUBLIC_KEY_HEX = PUBLIC_KEY_BYTES.hex()
KEY_SHA256 = hashlib.sha256(PUBLIC_KEY_BYTES).hexdigest()


def build_coo_dossier_text(
    *,
    shipment: dict[str, Any],
    verdict: dict[str, Any],
    reviewer_name: str,
    reviewer_note: str = "",
) -> str:
    """Render deterministic UTF-8 Dubai Chamber CoO Evidence Dossier ready for signing."""
    lines = [
        "OPENORIGIN/0.1 · DUBAI CHAMBER CEPA ORIGIN EVIDENCE DOSSIER (PRE-SUBMISSION DRAFT)",
        "====================================================================================",
        f"Shipment ID       : {shipment['shipment_id']}",
        f"Exporter          : {shipment['exporter_name']} ({shipment['exporter_zone']})",
        f"Corridor / Treaty : {verdict['corridor']} — {verdict['treaty_name']}",
        f"Product           : {shipment['product_name']} (HS {shipment['product_hs_code']})",
        f"FOB Value (AED)   : {shipment['fob_value_aed']:,.2f}",
        f"Verdict Status    : {verdict['status']}",
        f"Applied PSR Rule  : {verdict['psr_rule_code']} [{verdict['rule_logic']}]",
        f"Best RVC / QVC    : {verdict['best_rvc_pct']:.2f}% via {verdict['best_rvc_method']} (Required >= {verdict['best_rvc_required_pct']:.1f}%)",
        f"Tariff Shift (CTC): {'PASS' if verdict['ctc_passed'] else 'FAIL'} (Required: {verdict['ctc_required']})",
        f"De Minimis Used   : {'YES (' + str(verdict['de_minimis_pct_used']) + '%)' if verdict['de_minimis_applied'] else 'NO'}",
        f"Free Zone Clause  : {verdict['free_zone_citation']}",
        f"Customs Duty Est. : MFN {verdict['effective_mfn_rate_pct']:.1f}% (AED {verdict['mfn_duty_aed']:,.2f}) -> CEPA {verdict['cepa_preferential_rate_pct']:.1f}% (AED {verdict['cepa_duty_aed']:,.2f})",
        f"Estimated Savings : AED {verdict['duty_at_stake_per_shipment_aed']:,.2f} / shipment",
        "",
        "BILL OF MATERIALS EVIDENCE LEDGER",
        "------------------------------------------------------------------------------------",
    ]
    for item in shipment["bom_lines"]:
        lines.append(
            f"- {item['line_id']} | HS {item['hs_code']} | Origin: {item.get('origin_country') or 'UNVERIFIED'} "
            f"(Verified={item.get('origin_verified')}) | AED {item['cost_aed']:,.2f} | "
            f"{item['description']} [{item.get('supplier_name') or 'Supplier TBD'}]"
        )
    lines.extend(
        [
            "",
            "HUMAN REVIEW & ATTESTATION",
            "------------------------------------------------------------------------------------",
            f"Reviewed By       : {reviewer_name}",
            f"Reviewer Note     : {reviewer_note or 'Confirmed BOM costs, origin declarations, and manufacturing scope.'}",
            f"BOM Snapshot Hash : {verdict['bom_sha256']}",
            f"Rulebook Hash     : {verdict['rulebook_sha256']}",
            "Notice            : Pre-submission working dossier. Final Preferential Certificate of Origin",
            "                    must be issued via Dubai Chamber / UAE Ministry of Economy official portal.",
        ]
    )
    return "\n".join(lines) + "\n"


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
) -> dict[str, Any]:
    """Emit an OpenOrigin/0.1 Ed25519 receipt bound to exact dossier bytes and BOM hash."""
    dossier_bytes = _canonical_dossier_bytes(dossier_text)
    dossier_sha256 = hashlib.sha256(dossier_bytes).hexdigest()
    body = {
        "bom_sha256": bom_sha256,
        "corridor": corridor,
        "dossier_sha256": dossier_sha256,
        "issued_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "key_sha256": KEY_SHA256,
        "profile": PROFILE,
        "reviewer": reviewer_name,
        "rulebook_sha256": rulebook_sha256,
        "status": "pre_submission_verified_draft",
        "verdict_status": verdict_status,
    }
    canonical = json.dumps(body, sort_keys=True, separators=(",", ":")).encode("ascii")
    signature_hex = _SIGNER.sign(canonical).hex()
    return {
        "receipt": {**body, "signature": signature_hex},
        "public_key_hex": PUBLIC_KEY_HEX,
    }


def verify_origin_receipt(
    *,
    dossier_text: str,
    receipt: dict[str, Any],
    public_key_hex: str,
    expected_bom_sha256: str | None = None,
) -> dict[str, Any]:
    """Independently verify dossier integrity, Ed25519 signature, and optional BOM staleness."""
    reasons: list[str] = []
    if receipt.get("profile") != PROFILE:
        reasons.append(f"Unsupported profile: {receipt.get('profile')}")

    actual_dossier_sha256 = hashlib.sha256(_canonical_dossier_bytes(dossier_text)).hexdigest()
    if actual_dossier_sha256 != receipt.get("dossier_sha256"):
        reasons.append("TAMPER DETECTED: Dossier file bytes do not match signed dossier_sha256.")

    if expected_bom_sha256 and expected_bom_sha256 != receipt.get("bom_sha256"):
        reasons.append("STALE APPROVAL: Shipment BOM changed after human sign-off; re-verification required.")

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
        "profile": receipt.get("profile"),
        "dossier_sha256": actual_dossier_sha256,
        "bom_sha256": receipt.get("bom_sha256"),
        "reasons": reasons,
    }
