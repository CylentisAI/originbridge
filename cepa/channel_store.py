"""Private conversation memory. Case facts and signed editions stay in case_store."""
from __future__ import annotations

import json
import sqlite3
import time

from cepa.ops_store import retained

TTL = 24 * 3600

CHANNEL_SCHEMA = """
CREATE TABLE IF NOT EXISTS ob_dialog (
    owner TEXT PRIMARY KEY, mode TEXT NOT NULL, address TEXT, last_in REAL NOT NULL,
    active TEXT REFERENCES ob_cases(id) ON DELETE SET NULL, lang TEXT NOT NULL,
    draft TEXT NOT NULL, draft_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS ob_runs (
    case_id TEXT PRIMARY KEY REFERENCES ob_cases(id) ON DELETE CASCADE,
    owner TEXT NOT NULL REFERENCES ob_dialog(owner) ON DELETE CASCADE,
    exercise TEXT NOT NULL, paused INTEGER NOT NULL DEFAULT 0,
    observed INTEGER NOT NULL DEFAULT 0, gate TEXT NOT NULL DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS ob_runs_owner ON ob_runs(owner);
CREATE TABLE IF NOT EXISTS ob_turns (
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    owner TEXT NOT NULL REFERENCES ob_dialog(owner) ON DELETE CASCADE,
    case_id TEXT REFERENCES ob_cases(id) ON DELETE CASCADE,
    role TEXT NOT NULL, at REAL NOT NULL, body TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ob_turns_owner ON ob_turns(owner,case_id,seq);
CREATE TABLE IF NOT EXISTS ob_handled (
    owner TEXT NOT NULL, mid TEXT NOT NULL, at REAL NOT NULL, reply TEXT NOT NULL,
    PRIMARY KEY(owner,mid)
);
CREATE TABLE IF NOT EXISTS ob_peer_files (
    case_id TEXT REFERENCES ob_cases(id) ON DELETE CASCADE,
    quote_index INTEGER NOT NULL, digest TEXT NOT NULL, route TEXT NOT NULL, media_id TEXT NOT NULL,
    PRIMARY KEY(case_id,quote_index)
);
CREATE TABLE IF NOT EXISTS ob_tasks (
    id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT NOT NULL,
    owner TEXT NOT NULL REFERENCES ob_dialog(owner) ON DELETE CASCADE,
    case_id TEXT REFERENCES ob_cases(id) ON DELETE CASCADE,
    tag TEXT NOT NULL UNIQUE, created REAL NOT NULL, due REAL NOT NULL,
    data TEXT NOT NULL, state TEXT NOT NULL DEFAULT 'ready',
    tries INTEGER NOT NULL DEFAULT 0, external TEXT UNIQUE, result TEXT
);
CREATE INDEX IF NOT EXISTS ob_pending ON ob_tasks(state,due);
CREATE INDEX IF NOT EXISTS ob_order ON ob_tasks(owner,kind,state,id);
CREATE TRIGGER IF NOT EXISTS ob_case_wake AFTER UPDATE OF record ON ob_cases
WHEN EXISTS(SELECT 1 FROM ob_runs WHERE case_id=NEW.id)
BEGIN
    INSERT OR IGNORE INTO ob_tasks(kind,owner,case_id,tag,created,due,data)
    VALUES('observe',NEW.owner,NEW.id,'observe:'||NEW.id||':'||lower(hex(randomblob(8))),
           unixepoch(),unixepoch(),'{}');
END;
"""


def dump(data):
    return json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def expire_channel(db: sqlite3.Connection, now):
    # Active conversations cannot keep a previous day's drafts alive.
    cutoff = now - TTL
    transient = """ AND owner NOT IN (SELECT owner FROM ob_workspace WHERE
                    kind!='window' AND expires>unixepoch())"""
    db.execute("DELETE FROM ob_dialog WHERE last_in < ?" + transient, (cutoff,))
    db.execute("DELETE FROM ob_tasks WHERE created < ?" + transient, (cutoff,))
    db.execute("DELETE FROM ob_turns WHERE at < ?" + transient, (cutoff,))
    db.execute("DELETE FROM ob_handled WHERE at < ?" + transient, (cutoff,))
    db.execute("UPDATE ob_dialog SET draft='{}' WHERE draft_at < ? AND draft!='{}'", (cutoff,))


def open_dialog(db, owner, *, mode="local", address=None, received=None, lang="en"):
    now = time.time()
    db.execute(
        """INSERT INTO ob_dialog VALUES(?,?,?,?,NULL,?,'{}',?)
                  ON CONFLICT(owner) DO UPDATE SET last_in=max(last_in,excluded.last_in)""",
        (owner, mode, address, now if received is None else min(received, now), lang, now),
    )
    row = db.execute("SELECT * FROM ob_dialog WHERE owner=?", (owner,)).fetchone()
    if not row or row["mode"] != mode or row["address"] != address:
        raise PermissionError("Channel mismatch.")
    return row


def remember(db, owner, mid, reply):
    # Tombstones contain no file, phone, text, buttons or shipment contents.
    db.execute("INSERT INTO ob_handled VALUES(?,?,?,?)", (owner, mid, time.time(), dump(reply)))


def recalled(db, owner, mid):
    row = db.execute("SELECT reply FROM ob_handled WHERE owner=? AND mid=?", (owner, mid)).fetchone()
    return json.loads(row["reply"]) if row else None


def enqueue(db, kind, owner, key, tag, data, *, delay=0):
    now = time.time()
    db.execute(
        """INSERT INTO ob_tasks(kind,owner,case_id,tag,created,due,data)
                  VALUES(?,?,?,?,?,?,?) ON CONFLICT(tag) DO NOTHING""",
        (kind, owner, key, tag, now, now + delay, dump(data)),
    )


def record(db, owner, key, role, content, *, deliver=False):
    if db.execute("SELECT COUNT(*) FROM ob_turns WHERE owner=?", (owner,)).fetchone()[0] >= 1000:
        raise ValueError("Conversation limit reached. Clear a shipment to continue.")
    seq = db.execute(
        "INSERT INTO ob_turns(owner,case_id,role,at,body) VALUES(?,?,?,?,?)",
        (owner, key, role, time.time(), dump(content)),
    ).lastrowid
    if deliver:
        # The exact request is shown to the exporter before a decision.
        for part in (
            (["rfq"] if content.get("rfq") else [])
            + ["message"]
            + [item for item in ("forward", "pack") if content.get(item)]
        ):
            enqueue(db, "outbound", owner, key, f"turn:{seq}:{part}", {"seq": seq, "part": part})
    return seq


def set_focus(db, owner, key, draft=None):
    db.execute(
        "UPDATE ob_dialog SET active=?,draft=?,draft_at=? WHERE owner=?",
        (key, dump(draft or {}), time.time(), owner),
    )


def bind(db, owner, key, exercise):
    db.execute(
        "INSERT INTO ob_runs(case_id,owner,exercise) VALUES(?,?,?) ON CONFLICT(case_id) DO NOTHING",
        (key, owner, exercise),
    )
    set_focus(db, owner, key)


def run(db, owner, key):
    return db.execute("SELECT * FROM ob_runs WHERE owner=? AND case_id=?", (owner, key)).fetchone()


def history(db, owner, key):
    rows = db.execute(
        """SELECT * FROM ob_turns WHERE owner=? AND case_id IS ?
                         ORDER BY seq DESC LIMIT 160""",
        (owner, key),
    ).fetchall()
    return [
        {"id": r["seq"], "role": r["role"], "at": int(r["at"] * 1000), **json.loads(r["body"])}
        for r in reversed(rows)
    ]


def work_due(db, now):
    return (
        db.execute(
            """SELECT 1 FROM ob_tasks WHERE state IN ('ready','busy') AND due<=?
                         LIMIT 1""",
            (now,),
        ).fetchone()
        is not None
    )
