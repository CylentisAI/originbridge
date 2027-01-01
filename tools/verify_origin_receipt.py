"""Standalone zero-app-dependency offline verifier for OpenOrigin/0.2 Ed25519 receipts.

Usage:
    python tools/verify_origin_receipt.py dossier.txt receipt.openorigin.json public-key.txt [review.pdf [--reviewers reviewer]]
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey


def main() -> int:
    check_reviewers = len(sys.argv) == 7 and sys.argv[5] == "--reviewers"
    if len(sys.argv) not in (4, 5) and not check_reviewers:
        print("Usage: python verify_origin_receipt.py <dossier.txt> <receipt.json> <public_key.txt> [review.pdf [--reviewers reviewer]]")
        return 2
    dossier_path, receipt_path, key_path = map(Path, sys.argv[1:4])
    dossier_bytes = dossier_path.read_bytes().replace(b"\r\n", b"\n")
    receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    pub_hex = key_path.read_text(encoding="utf-8").strip()

    actual_hash = hashlib.sha256(dossier_bytes).hexdigest()
    errors: list[str] = []
    if len(sys.argv) >= 5:
        pdf = Path(sys.argv[4])
        if hashlib.sha256(pdf.read_bytes()).hexdigest() != receipt.get("pdf_sha256"):
            errors.append("PDF does not match the signed review.")
    elif receipt.get("pdf_sha256"):
        print("PDF not supplied. Checking the decision record only.")
    if receipt.get("profile") not in ("OpenOrigin/0.1", "OpenOrigin/0.2"):
        errors.append(f"Unexpected profile: {receipt.get('profile')}")
    if actual_hash != receipt.get("dossier_sha256"):
        errors.append("TAMPER DETECTED: Dossier SHA-256 does not match signed receipt.")
    try:
        pub_bytes = bytes.fromhex(pub_hex)
        if hashlib.sha256(pub_bytes).hexdigest() != receipt.get("key_sha256"):
            errors.append("Public key fingerprint mismatch.")
        pub = Ed25519PublicKey.from_public_bytes(pub_bytes)
        sig = bytes.fromhex(receipt["signature"])
        body = {k: v for k, v in receipt.items() if k != "signature"}
        canonical = json.dumps(body, sort_keys=True, separators=(",", ":")).encode("ascii")
        pub.verify(sig, canonical)
    except Exception as exc:
        errors.append(f"Signature verification failed: {exc}")

    if check_reviewers and not errors:
        # Compare the exact bytes with the signed record, without running any file.
        try:
            expected = json.loads(dossier_bytes)["case"]["reviewer_file_hashes"]
            for name in ("chamber.html", "chamber.json", "origin.html", "origin.json"):
                path = Path(sys.argv[6]) / name
                if hashlib.sha256(path.read_bytes()).hexdigest() != expected[name]:
                    errors.append(f"Reviewer file mismatch: {name}")
        except (KeyError, OSError, ValueError, TypeError) as exc:
            errors.append(f"Reviewer files unavailable or record incomplete: {exc}")
        if not errors:
            print("All four reviewer files match the signed record.")

    if errors:
        print("INVALID RECEIPT:")
        for err in errors:
            print(f"  - {err}")
        return 1

    print(
        f"INTEGRITY VERIFIED for supplied key ({receipt.get('profile')})\nCheck the key fingerprint independently. This is a simulation record.\n"
        f"  Corridor : {receipt.get('corridor')}\n"
        f"  Verdict  : {receipt.get('verdict_status')}\n"
        f"  BOM Hash : {receipt.get('bom_sha256')}\n"
        f"  Rule Hash: {receipt.get('rulebook_sha256')}\n"
        f"  Reviewer : {receipt.get('reviewer')}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
