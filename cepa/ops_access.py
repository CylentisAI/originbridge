"""First-party sessions for the local exporter, simulated trading rooms and recovery.

The public simulator retains its 24-hour default. A durable private journal is
an affirmative choice on a private installation. Only hashes of random access
keys are stored. No session cookie goes to a guest, institutional or verification URL.
"""
from __future__ import annotations

import json
import os
import re
import secrets
import time
from typing import Literal

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from cepa import business_clock, ops_store as st
from cepa.case_store import InvalidStateTransitionError, PermissionGateError, owner_digest, transaction

def session_cookie_names():
    """Loopback builds on different ports otherwise share the same browser cookies."""
    profile = os.getenv("ORIGINBRIDGE_LOCAL_PROFILE", "") if business_clock.local_enabled() else ""
    if profile and not re.fullmatch("[a-z][a-z0-9]{0,19}", profile):
        raise ValueError("Use a lowercase local profile with up to 20 letters and digits.")
    suffix = "_" + profile if profile else ""
    return tuple(name + suffix for name in ("ob_session", "ob_exercise", "ob_in_exercise"))


COOKIE, LAB, MASK = session_cookie_names()
SHAPE = re.compile(r"[A-Za-z0-9_-]{43}")
router = APIRouter()


def local(req):
    return (req.client is not None and req.client.host in {"127.0.0.1", "::1", "testclient"}
            and req.url.hostname in {"127.0.0.1", "::1", "localhost", "testserver"})


def can_demo(req):
    return local(req) and business_clock.local_enabled()


def can_retain(req):
    return ((local(req) and os.getenv("CEPA_OFFLINE_ONLY", "1") == "1")
            or os.getenv("ORIGINBRIDGE_PRIVATE_INSTANCE") == "1" and req.url.scheme == "https")


def _mapped(db, digest, purpose):
    return db.execute("""SELECT w.* FROM ob_access a JOIN ob_workspace w ON w.owner=a.owner
                         WHERE a.digest=? AND a.purpose=? AND a.expires>unixepoch() AND w.expires>unixepoch()""",
                      (digest, purpose)).fetchone()


def _room(db, key):
    if not SHAPE.fullmatch(key):
        return None
    return _mapped(db, owner_digest("exercise:" + key), "demo")


def resolve(token, lab, use_lab):
    """Never fall from an expired exercise into the private account on a write."""
    base = owner_digest("web:" + token)
    with transaction() as db:
        stale = bool(db.execute("SELECT 1 FROM ob_disabled WHERE digest=? AND expires>unixepoch()", (base,)).fetchone())
        account = _mapped(db, base, "session")
        room = _room(db, lab)
        web = account["owner"] if account and not stale else base
        target = room["owner"] if use_lab and room else web
        return target, web, bool(room), stale, business_clock.sample(target)


def _cookie(response, name, token, age, request):
    response.set_cookie(name, token, max_age=age, httponly=True,
                        secure=request.state.secure, samesite="strict", path="/api/cases")


def _forget(response, name):
    response.delete_cookie(name, path="/api/cases", httponly=True, samesite="strict")


def describe(db, request):
    row = st.workspace(db, request.state.owner)
    return {"kind": row["kind"] if row else "window",
            "expires": row["expires"] if row else None, "can_retain": can_retain(request),
            "can_demo": can_demo(request), "has_demo": bool(request.state.has_demo),
            "clock": business_clock.now().isoformat(timespec="seconds"),
            "offset": row["shift"] if row else 0,
            "revision": row["revision"] if row else 0,
            "preferences": json.loads(row["preferences"]) if row else {}}


class Manage(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    action: Literal["demo", "leave", "reset_demo", "private", "key", "recover", "delete", "sign_out"]
    confirm: bool = False
    days: Literal[30, 90, 180, 365] = 90
    key: str = Field(default="", max_length=64)
    revision: int | None = Field(default=None, ge=0)
    room: Literal["window", "demo", "private"] | None = None


@router.get("/api/cases/ops/session")
def get_session(request: Request):
    with transaction() as db:
        return describe(db, request)


def _recover(db, request, response, secret, now):
    if not SHAPE.fullmatch(secret):
        raise PermissionGateError("Use an unused recovery key for this installation.")
    row = _mapped(db, owner_digest("recover:" + secret), "recovery")
    if not row or row["kind"] != "private":
        raise PermissionGateError("This key is invalid, expired or has already been used.")
    owner = row["owner"]
    from cepa import paired
    paired.unlink(db, owner, reason="recovery")
    # Invalidate existing aliases and the original cookie. Recovery uses a new opaque alias.
    for previous in [owner, *(x[0] for x in db.execute("SELECT digest FROM ob_access WHERE owner=? AND purpose='session'", (owner,)))]:
        db.execute("INSERT OR REPLACE INTO ob_disabled VALUES(?,?)", (previous, row["expires"]))
    db.execute("DELETE FROM ob_access WHERE owner=?", (owner,))
    token = secrets.token_urlsafe(32)
    db.execute("INSERT INTO ob_access VALUES(?,?,'session',?)", (owner_digest("web:" + token), owner, row["expires"]))
    _cookie(response, COOKIE, token, min(30 * st.DAY, row["expires"] - now), request)
    st.record(db, owner, "recovered", {"revoked_previous_sessions": True})
    return {"mode": "private"}


@router.post("/api/cases/ops/session")
def manage(req: Manage, request: Request, response: Response):
    owner, now = request.state.owner, int(time.time())
    cmd = req.action
    with transaction(write=True) as db:
        row = st.workspace(db, owner)
        kind = row["kind"] if row else "window"
        if cmd == "leave":
            _forget(response, MASK)
            return {"mode": "exporter"}
        if cmd in {"reset_demo", "delete", "private", "recover", "sign_out", "key"}:
            if not req.confirm:
                raise PermissionGateError("Explicit confirmation required.")
            if (req.room != kind or req.revision != (row["revision"] if row else 0)):
                raise InvalidStateTransitionError("Your workspace changed. Refresh before confirming.")
        if cmd in {"demo", "reset_demo"}:
            if not can_demo(request):
                raise PermissionGateError("Exercises are confined to an offline loopback installation.")
            demo = _room(db, request.cookies.get(LAB, ""))
            if cmd == "reset_demo":
                if kind != "demo" or not demo or demo["owner"] != owner:
                    raise PermissionGateError("Reset only the active exercise.")
                st.dispose(db, demo["owner"])
                demo = None
            if not demo:
                key = secrets.token_urlsafe(32)
                expiry = now + 7 * st.DAY
                target = "demo-" + secrets.token_hex(24)
                db.execute("INSERT INTO ob_workspace(owner,kind,created,expires) VALUES(?,'demo',?,?)",
                           (target, now, expiry))
                db.execute("INSERT INTO ob_access VALUES(?,?,'demo',?)", (owner_digest("exercise:" + key),target,expiry))
                _cookie(response, LAB, key, 7 * st.DAY, request)
                st.record(db, target, "exercise", {"scope": "isolated", "external": False})
            _cookie(response, MASK, "yes", 7 * st.DAY, request)
            return {"mode": "demo", "resumed": bool(demo)}
        if kind == "demo":
            raise PermissionGateError("Leave the exercise to manage your private records.")
        if cmd == "delete":
            st.dispose(db, owner)
            _forget(response, COOKIE)
            return {"deleted": True}
        if cmd == "sign_out":
            from cepa import paired
            paired.unlink(db, owner, reason="sign_out")
            old = owner_digest("web:" + request.state.web_key)
            if kind == "private":
                if not db.execute("SELECT 1 FROM ob_access WHERE owner=? AND purpose='recovery' AND expires>?",
                                  (owner, now)).fetchone():
                    raise PermissionGateError("Save a single-use return key before signing out.")
                db.execute("DELETE FROM ob_access WHERE digest=?", (old,))
                db.execute("INSERT OR REPLACE INTO ob_disabled VALUES(?,?)", (old, row["expires"]))
            else:
                st.dispose(db, owner)
            _forget(response, COOKIE)
            return {"signed_out": True}
        if not can_retain(request):
            raise PermissionGateError("This host is configured only for short-lived sample cases.")
        if cmd == "recover":
            if kind == "private":
                raise PermissionGateError("Sign out before restoring a different journal.")
            if db.execute("SELECT 1 FROM ob_cases WHERE owner=?", (owner,)).fetchone():
                raise PermissionGateError("Use a clean session to restore a journal. This one already has cases.")
            return _recover(db, request, response, req.key, now)
        if cmd == "private":
            expires = now + req.days * st.DAY
            st.ensure(db, owner)
            db.execute("UPDATE ob_workspace SET kind='private',expires=? WHERE owner=?", (expires,owner))
            db.execute("UPDATE ob_access SET expires=? WHERE owner=? AND purpose='session'",(expires,owner))
            db.execute("UPDATE ob_disabled SET expires=? WHERE digest=?",(expires,owner))
            _cookie(response, COOKIE, request.state.web_key, min(req.days,30)*st.DAY, request)
            st.record(db, owner, "retention", {"days":req.days,"expires":expires})
        elif kind != "private":
            raise PermissionGateError("Choose private retention before generating a recovery key.")
        key = secrets.token_urlsafe(32)
        expires = st.workspace(db, owner)["expires"]
        db.execute("DELETE FROM ob_access WHERE owner=? AND purpose='recovery'", (owner,))
        db.execute("INSERT INTO ob_access VALUES(?,?,'recovery',?)", (owner_digest("recover:" + key), owner, expires))
        st.record(db, owner, "return_key_issued", {"single_use": True})
        return {"mode":"private", "key":key, "expires":expires}
