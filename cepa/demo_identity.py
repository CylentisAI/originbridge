"""Optional offline, per-Windows-user key continuity for a local exercise.

The private seed never enters the launcher's arguments, environment, browser
or case database. Do not distribute the file or use this identity in service.
"""
from __future__ import annotations

import os
from pathlib import Path
import tempfile


def _protect(value: bytes, *, decrypt: bool) -> bytes:
    if os.name != "nt":
        raise RuntimeError("The optional Windows demo identity needs Windows DPAPI.")
    import ctypes as ct
    from ctypes import wintypes as wt

    class Blob(ct.Structure):
        _fields_ = [("size", wt.DWORD), ("bytes", ct.POINTER(ct.c_ubyte))]

    def blob(raw):
        return Blob(len(raw), (ct.c_ubyte * len(raw)).from_buffer_copy(raw))

    crypt = ct.WinDLL("crypt32", use_last_error=True)
    kernel = ct.WinDLL("kernel32", use_last_error=True)
    transform = crypt.CryptUnprotectData if decrypt else crypt.CryptProtectData
    pointer = ct.POINTER(Blob)
    transform.argtypes = [pointer, ct.c_void_p, pointer, ct.c_void_p, ct.c_void_p, wt.DWORD, pointer]
    transform.restype = wt.BOOL
    release = kernel.LocalFree
    release.argtypes, release.restype = [ct.c_void_p], ct.c_void_p
    source = blob(value)
    domain = blob(b"OriginBridge/loopback-review/Ed25519/v1")
    target = Blob()
    try:
        # CRYPTPROTECT_UI_FORBIDDEN. Use the current account only.
        if not transform(ct.byref(source), None, ct.byref(domain), None, None, 1, ct.byref(target)):
            raise ct.WinError(ct.get_last_error())
        return ct.string_at(target.bytes, target.size)
    finally:
        ct.memset(source.bytes, 0, source.size)
        if target.bytes:
            ct.memset(target.bytes, 0, target.size)
            release(target.bytes)


def get_key(filename: str):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cepa.business_clock import local_enabled

    if not local_enabled() or os.environ.get("ORIGINBRIDGE_SIGNING_KEY_HEX", "").strip():
        raise RuntimeError("Use the demo identity only for a separate offline exercise.")
    path = Path(filename)
    if not path.is_absolute() or path.suffix != ".dpapi" or path.is_symlink():
        raise RuntimeError("Choose an absolute local demo identity file with the .dpapi extension.")
    if os.name != "nt":
        raise RuntimeError("The optional Windows demo identity needs Windows DPAPI.")
    if not path.exists():
        # Rename is exclusive on Windows. A concurrent startup must read the
        # winner's identity. Never replace damaged or unreadable key material.
        key = Ed25519PrivateKey.generate()
        sealed = _protect(key.private_bytes_raw(), decrypt=False)
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
            pending = Path(stream.name)
            stream.write(sealed)
        try:
            pending.rename(path)
        except FileExistsError:
            pass
        finally:
            pending.unlink(missing_ok=True)
    if not 32 < path.stat().st_size <= 8192:
        raise RuntimeError("Check the protected demo key. It was not replaced.")
    return Ed25519PrivateKey.from_private_bytes(_protect(path.read_bytes(), decrypt=True))
