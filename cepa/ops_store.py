"""OriginBridge workspace storage. No user or supplier content enters a log line."""
from __future__ import annotations

import hashlib
import json
import os
import secrets
import time

DAY = 86400

SCHEMA = """
CREATE TABLE IF NOT EXISTS ob_workspace (
    owner TEXT PRIMARY KEY, kind TEXT NOT NULL CHECK(kind IN ('window','private','demo')),
    created INTEGER NOT NULL, expires INTEGER NOT NULL,
    shift INTEGER NOT NULL DEFAULT 0, revision INTEGER NOT NULL DEFAULT 0,
    preferences TEXT NOT NULL DEFAULT '{}', next_watch INTEGER NOT NULL DEFAULT 0,
    CHECK (shift BETWEEN 0 AND 63072000 AND (kind='demo' OR shift=0))
);
CREATE INDEX IF NOT EXISTS ob_monitor ON ob_workspace(kind,next_watch);
CREATE TABLE IF NOT EXISTS ob_access (
    digest TEXT PRIMARY KEY, owner TEXT NOT NULL REFERENCES ob_workspace(owner) ON DELETE CASCADE,
    purpose TEXT NOT NULL CHECK(purpose IN ('demo','session','recovery')), expires INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS ob_owner_keys ON ob_access(owner,purpose);
CREATE TABLE IF NOT EXISTS ob_disabled (
    digest TEXT PRIMARY KEY, expires INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS ob_actions (
    owner TEXT NOT NULL REFERENCES ob_workspace(owner) ON DELETE CASCADE, event_id TEXT NOT NULL,
    fingerprint TEXT NOT NULL, at INTEGER NOT NULL, answer TEXT NOT NULL,
    case_id TEXT REFERENCES ob_cases(id) ON DELETE CASCADE, PRIMARY KEY(owner,event_id)
);
CREATE TABLE IF NOT EXISTS ob_settings (
    owner TEXT NOT NULL REFERENCES ob_workspace(owner) ON DELETE CASCADE,
    name TEXT NOT NULL, scope TEXT NOT NULL, value TEXT NOT NULL,
    case_id TEXT REFERENCES ob_cases(id) ON DELETE CASCADE,
    PRIMARY KEY(owner,name,scope)
);
CREATE TABLE IF NOT EXISTS ob_history (
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    owner TEXT NOT NULL REFERENCES ob_workspace(owner) ON DELETE CASCADE,
    subject TEXT NOT NULL, case_id TEXT REFERENCES ob_cases(id) ON DELETE CASCADE,
    at TEXT NOT NULL, clock TEXT NOT NULL, topic TEXT NOT NULL, event TEXT NOT NULL,
    previous TEXT NOT NULL, digest TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ob_stream ON ob_history(owner,subject,seq);
CREATE TABLE IF NOT EXISTS ob_supply_history (
    owner TEXT NOT NULL REFERENCES ob_workspace(owner) ON DELETE CASCADE,
    supplier_id TEXT NOT NULL, case_id TEXT NOT NULL REFERENCES ob_cases(id) ON DELETE CASCADE,
    version INTEGER NOT NULL, observed TEXT NOT NULL, row TEXT NOT NULL,
    PRIMARY KEY(owner,supplier_id,case_id,version)
);
CREATE TABLE IF NOT EXISTS ob_wake (
    case_id TEXT PRIMARY KEY REFERENCES ob_cases(id) ON DELETE CASCADE,
    owner TEXT NOT NULL, reason TEXT NOT NULL, pending INTEGER DEFAULT 1
);
CREATE TRIGGER IF NOT EXISTS ob_watch_start AFTER INSERT ON ob_cases
BEGIN
    INSERT OR IGNORE INTO ob_wake(case_id,owner,reason) VALUES(NEW.id,NEW.owner,'opened');
    UPDATE ob_workspace SET next_watch=0 WHERE owner=NEW.owner;
END;
CREATE TRIGGER IF NOT EXISTS ob_watch_shipment AFTER UPDATE OF record ON ob_cases
BEGIN
    INSERT INTO ob_wake(case_id,owner,reason) VALUES(NEW.id,NEW.owner,'revision')
    ON CONFLICT(case_id) DO UPDATE SET reason='revision',pending=1;
    UPDATE ob_workspace SET next_watch=0 WHERE owner=NEW.owner;
END;
"""


# Install after the review and reconciliation tables. These events do not
# rewrite a signed case, so the case-record trigger alone cannot observe them.
# Coalesce events in the same transaction and re-read the evidence once.
FOLLOW_THROUGH = "".join(f"""
CREATE TRIGGER IF NOT EXISTS ob_watch_{topic} AFTER {change} ON {table}
BEGIN
    INSERT INTO ob_wake(case_id,owner,reason) VALUES(NEW.case_id,NEW.owner,'{topic}')
    ON CONFLICT(case_id) DO UPDATE SET reason='{topic}',pending=1;
    UPDATE ob_workspace SET next_watch=0 WHERE owner=NEW.owner;
END;
""" for topic, change, table in (
    ("review_request", "INSERT", "ob_review_issues"),
    ("review_response", "UPDATE OF status", "ob_review_issues"),
    ("review_access", "UPDATE OF revoked", "ob_review_grants"),
    ("actual_evidence", "INSERT", "ob_books"),
))


def canonical(data):
    return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def digest(data):
    return hashlib.sha256(canonical(data).encode()).hexdigest()


def identity(prefix):
    return prefix + "-" + secrets.token_hex(8).upper()


def record(db, owner, topic, event, *, case_id=None, subject=None):
    """Hash-linked by independently deletable subject. Fingerprints are integrity aids, not signatures."""
    from cepa import business_clock
    from cepa.case_store import utc_now
    subject = subject or case_id or "workspace"
    prev = db.execute("SELECT digest FROM ob_history WHERE owner=? AND subject=? ORDER BY seq DESC LIMIT 1",
                      (owner, subject)).fetchone()
    payload = (owner, subject, case_id, utc_now(), business_clock.now(owner).isoformat(timespec="seconds"),
               topic, canonical(event), prev[0] if prev else "")
    db.execute("""INSERT INTO ob_history(owner,subject,case_id,at,clock,topic,event,previous,digest)
                  VALUES(?,?,?,?,?,?,?,?,?)""", (*payload, digest(payload)))
    bump(db, owner)


def bump(db, owner):
    db.execute("UPDATE ob_workspace SET revision=revision+1 WHERE owner=?", (owner,))


def history(db, owner, case_id=None, *, limit=80):
    sql = "SELECT * FROM ob_history WHERE owner=?"
    args = [owner]
    if case_id:
        sql += " AND (case_id=? OR case_id IS NULL)"
        args.append(case_id)
    rows = db.execute(sql+" ORDER BY seq DESC LIMIT ?", (*args, limit)).fetchall()
    return [dict(seq=r["seq"], topic=r["topic"], at=r["at"], clock=r["clock"],
                 case_id=r["case_id"], digest=r["digest"], event=json.loads(r["event"])) for r in rows]


def saved(db, owner, name, key=None):
    row = db.execute("SELECT value FROM ob_settings WHERE owner=? AND name=? AND scope=?",
                     (owner, name, key or "")).fetchone()
    return json.loads(row[0]) if row else {}


def save(db, owner, name, value, key=None):
    content = canonical(value)
    if len(content.encode()) > 200_000:
        raise ValueError("Reduce the size of this configuration.")
    db.execute("""INSERT INTO ob_settings(owner,name,scope,value,case_id) VALUES(?,?,?,?,?)
                  ON CONFLICT(owner,name,scope) DO UPDATE SET value=excluded.value""",
               (owner, name, key or "", content, key))


def workspace(db, owner):
    return db.execute("SELECT * FROM ob_workspace WHERE owner=? AND expires>unixepoch()", (owner,)).fetchone()


def ensure(db, owner):
    if not owner:
        raise PermissionError("Reopen a private session.")
    db.execute("""INSERT OR IGNORE INTO ob_workspace(owner,kind,created,expires)
                  VALUES(?,'window',unixepoch(),unixepoch()+86400)""", (owner,))
    row = workspace(db, owner)
    if not row:
        raise PermissionError("This session expired. Reopen your workspace.")
    return row


def dispose(db, owner):
    """Purge one owner's room only. Child editions, grants and evidence cascade."""
    from cepa import paired
    paired.unlink(db, owner, reason="deleted")
    db.execute("DELETE FROM ob_handled WHERE owner=?", (owner,))
    db.execute("DELETE FROM ob_dialog WHERE owner=?", (owner,))
    db.execute("DELETE FROM ob_cases WHERE owner=?", (owner,))
    db.execute("DELETE FROM ob_workspace WHERE owner=?", (owner,))


def expire(db):
    from cepa import paired
    paired.expire_links(db)
    for row in db.execute("SELECT owner,kind FROM ob_workspace WHERE expires<=unixepoch()").fetchall():
        if row["kind"] == "window":
            db.execute("DELETE FROM ob_workspace WHERE owner=?", (row["owner"],))
        else:
            dispose(db, row["owner"])
    db.execute("DELETE FROM ob_disabled WHERE expires<=unixepoch()")
    db.execute("DELETE FROM ob_access WHERE expires<=unixepoch()")


def retained(db, owner):
    return db.execute("""SELECT 1 FROM ob_workspace WHERE owner=? AND expires>unixepoch()
                         AND kind!='window'""", (owner,)).fetchone() is not None


# No subqueries on client-provided identifiers. Only trusted column names used by the stores.
ACTIVE = """(created>=? OR EXISTS(SELECT 1 FROM ob_workspace w WHERE w.owner=ob_cases.owner
             AND w.kind!='window' AND w.expires>unixepoch()))"""
