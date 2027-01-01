"""Business dates for one exporter. Signatures, security, retention and transport use wall time."""
from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timedelta, timezone
import os

_scope = ContextVar("ob_clock", default=(None, False, 0))


def local_enabled() -> bool:
    return (os.getenv("CEPA_OFFLINE_ONLY", "1") == "1"
            and os.getenv("ORIGINBRIDGE_DEMO", "0") == "1")


def sample(owner):
    if not owner or not local_enabled():
        return owner, False, 0
    from cepa.case_store import transaction
    with transaction() as db:
        room = db.execute("SELECT shift FROM ob_workspace WHERE owner=? AND kind='demo' AND expires>unixepoch()",
                          (owner,)).fetchone()
    return owner, room is not None, int(room[0]) if room else 0


@contextmanager
def scope(owner, *, reading=None):
    """A scope fixes the offset, never the wall clock. Re-enter after advancing time."""
    state = sample(owner) if reading is None else reading
    if state[0] != owner:
        raise ValueError("Unexpected clock scope.")
    token = _scope.set(state)
    try:
        yield
    finally:
        _scope.reset(token)


def _clock(owner):
    active = _scope.get()
    return active if not owner or active[0] == owner else sample(owner)


def now(owner=None) -> datetime:
    return datetime.now(timezone.utc) + timedelta(seconds=_clock(owner)[2])


def demo(owner=None) -> bool:
    return _clock(owner)[1]
