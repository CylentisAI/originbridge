"""Local supplier evidence, scoped test handsets and contact-policy receipts.

Nothing here is a general-purpose session. A handset bearer can inspect one
approved test request and contribute evidence to it. The only place where
its digest resolves to a case owner is the trusted server.
"""
from __future__ import annotations

from hashlib import sha256
import json
import re
import secrets
import time

SCHEMA = """
CREATE TABLE IF NOT EXISTS ob_neg_grants (
    digest TEXT PRIMARY KEY, owner TEXT NOT NULL,
    case_id TEXT NOT NULL REFERENCES ob_cases(id) ON DELETE CASCADE,
    supplier TEXT NOT NULL, purpose TEXT NOT NULL CHECK(purpose IN ('offer','review')),
    scope_id TEXT NOT NULL, prompt TEXT NOT NULL, expires INTEGER NOT NULL,
    retired INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS ob_neg_grants_case ON ob_neg_grants(case_id,scope_id,supplier);
CREATE TABLE IF NOT EXISTS ob_neg_stops (
    case_id TEXT NOT NULL REFERENCES ob_cases(id) ON DELETE CASCADE,
    scope_id TEXT NOT NULL, supplier TEXT NOT NULL, human INTEGER NOT NULL, at INTEGER NOT NULL,
    PRIMARY KEY(case_id,scope_id,supplier)
);
CREATE TABLE IF NOT EXISTS ob_neg_replies (
    grant_digest TEXT NOT NULL REFERENCES ob_neg_grants(digest) ON DELETE CASCADE,
    event TEXT NOT NULL, fingerprint TEXT NOT NULL, reply TEXT NOT NULL, at INTEGER NOT NULL,
    PRIMARY KEY(grant_digest,event)
);
CREATE TABLE IF NOT EXISTS ob_neg_evidence (
    case_id TEXT NOT NULL REFERENCES ob_cases(id) ON DELETE CASCADE,
    owner TEXT NOT NULL, mandate TEXT NOT NULL, supplier TEXT NOT NULL,
    event TEXT NOT NULL, digest TEXT NOT NULL, source TEXT NOT NULL, received TEXT NOT NULL,
    observed TEXT NOT NULL, body BLOB NOT NULL, cover TEXT NOT NULL,
    PRIMARY KEY(case_id,mandate,supplier,event)
);
CREATE INDEX IF NOT EXISTS ob_neg_evidence_digest ON ob_neg_evidence(case_id,digest);
CREATE TABLE IF NOT EXISTS ob_neg_editions (
    case_id TEXT NOT NULL REFERENCES ob_cases(id) ON DELETE CASCADE,
    owner TEXT NOT NULL, mandate TEXT NOT NULL, edition INTEGER NOT NULL, record TEXT NOT NULL,
    PRIMARY KEY(case_id,mandate)
);
CREATE TABLE IF NOT EXISTS ob_wa_suppression (
    account TEXT NOT NULL, subject TEXT NOT NULL, role TEXT NOT NULL, changed INTEGER NOT NULL,
    blocked INTEGER NOT NULL, PRIMARY KEY(account,subject)
);
CREATE TABLE IF NOT EXISTS ob_wa_cutovers (
    account TEXT NOT NULL, subject TEXT NOT NULL, changed INTEGER NOT NULL,
    PRIMARY KEY(account,subject)
);
CREATE INDEX IF NOT EXISTS ob_wa_cutover_time ON ob_wa_cutovers(changed);
CREATE TABLE IF NOT EXISTS ob_wa_profiles (
    owner TEXT PRIMARY KEY REFERENCES ob_dialog(owner) ON DELETE CASCADE,
    account TEXT NOT NULL, role TEXT NOT NULL, epoch TEXT NOT NULL, started INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS ob_wa_aliases (
    account TEXT NOT NULL, phone_key TEXT NOT NULL, user_key TEXT NOT NULL,
    primary_key TEXT NOT NULL, owner TEXT NOT NULL, role TEXT NOT NULL, expires INTEGER NOT NULL,
    PRIMARY KEY(account,phone_key), UNIQUE(account,user_key)
);
CREATE TABLE IF NOT EXISTS ob_wa_changed (
    account TEXT NOT NULL, subject TEXT NOT NULL, expires INTEGER NOT NULL, event TEXT NOT NULL,
    PRIMARY KEY(account,subject)
);
CREATE TABLE IF NOT EXISTS ob_wa_links (
    owner TEXT PRIMARY KEY REFERENCES ob_workspace(owner) ON DELETE CASCADE,
    account TEXT NOT NULL, id TEXT NOT NULL UNIQUE, state TEXT NOT NULL,
    challenge TEXT UNIQUE, created INTEGER NOT NULL, days INTEGER NOT NULL, expires INTEGER NOT NULL,
    claim TEXT, subject TEXT, address TEXT, last_in INTEGER, alerts INTEGER NOT NULL DEFAULT 0,
    UNIQUE(account,subject),
    CHECK(state IN ('pending','claimed','linked')), CHECK(days IN (1,7,30))
);
CREATE INDEX IF NOT EXISTS ob_wa_link_expiry ON ob_wa_links(expires);
CREATE TABLE IF NOT EXISTS ob_wa_alert_slot (
    owner TEXT PRIMARY KEY REFERENCES ob_wa_links(owner) ON DELETE CASCADE,
    epoch TEXT NOT NULL, window_start INTEGER NOT NULL, task_id INTEGER NOT NULL,
    locale TEXT NOT NULL, template_digest TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS ob_wa_callbacks (
    digest TEXT PRIMARY KEY, participant TEXT NOT NULL, receipt TEXT NOT NULL, expires INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS ob_wa_expiry ON ob_wa_callbacks(expires);
"""


def _dump(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def _hash(value):
    return sha256(value.encode("utf-8")).hexdigest()


def grant(db, *, owner, case_id, sid, purpose, scope_id, prompt=None):
    from cepa import business_clock
    from cepa.suppliers import is_sample
    if not business_clock.local_enabled() or not business_clock.demo(owner) or not is_sample(sid):
        raise PermissionError("Linked handsets are restricted to fictional local exercises.")
    if not db.execute("SELECT 1 FROM ob_cases WHERE id=? AND owner=?", (case_id, owner)).fetchone():
        raise PermissionError("Private case required.")
    if stopped(db, case_id, scope_id, sid):
        raise PermissionError("This supplier has opted out of the request.")
    now = int(time.time())
    active = db.execute("""SELECT COUNT(*) FROM ob_neg_grants WHERE owner=? AND case_id=? AND scope_id=?
                           AND supplier=? AND retired=0 AND expires>?""", (owner, case_id, scope_id, sid, now)).fetchone()[0]
    if active >= 6:
        raise ValueError("Close the earlier supplier links before opening another.")
    token = secrets.token_urlsafe(32)
    expiry = now + 4 * 3600
    db.execute("""INSERT INTO ob_neg_grants(digest,owner,case_id,supplier,purpose,scope_id,prompt,expires)
                  VALUES(?,?,?,?,?,?,?,?)""",
               (_hash(token), owner, case_id, sid, purpose, scope_id, _dump(prompt or {}), expiry))
    return {"url": "/supplier-handset#" + token, "status": "local_only", "expires_at": expiry,
            "link_id": _hash(token)[:16]}


def open_links(db, *, owner, case_id, scope_id):
    """Only non-authorising tags. A pulse can forget a revoked URL, never recover one."""
    rows = db.execute("""SELECT substr(digest,1,16) FROM ob_neg_grants WHERE owner=? AND case_id=?
                         AND scope_id=? AND purpose='offer' AND retired=0 AND expires>unixepoch()""",
                      (owner, case_id, scope_id))
    return [r[0] for r in rows]


def resolve(db, token):
    from cepa import business_clock
    if not (business_clock.local_enabled() and re.fullmatch(r"[A-Za-z0-9_\-]{43}", token or "")):
        raise PermissionError("This handset is no longer available.")
    row = db.execute("""SELECT g.* FROM ob_neg_grants g
                        JOIN ob_cases c ON c.id=g.case_id AND c.owner=g.owner
                        JOIN ob_workspace w ON w.owner=g.owner AND w.kind='demo' AND w.expires>unixepoch()
                        WHERE g.digest=? AND g.retired=0 AND g.expires>unixepoch()""", (_hash(token),)).fetchone()
    if not row:
        raise PermissionError("This handset is no longer available.")
    return dict(row)


def retire(db, *, owner, case_id, scope_id, sid=None):
    db.execute("""UPDATE ob_neg_grants SET retired=1 WHERE owner=? AND case_id=? AND scope_id=?
                  AND (? IS NULL OR supplier=?)""", (owner, case_id, scope_id, sid, sid))


def stopped(db, case_id, scope_id, sid):
    return bool(db.execute("""SELECT 1 FROM ob_neg_stops WHERE case_id=? AND scope_id=? AND supplier=?""",
                           (case_id, scope_id, sid)).fetchone())


def stop(db, *, owner, case_id, scope_id, sid, human=False):
    """Withdraw access even while the case itself is frozen by the exporter."""
    retire(db, owner=owner, case_id=case_id, scope_id=scope_id, sid=sid)
    db.execute("INSERT OR IGNORE INTO ob_neg_stops VALUES(?,?,?,?,unixepoch())",
               (case_id, scope_id, sid, int(human)))
    from cepa.ops_store import bump
    bump(db, owner)


def seen(db, grant, event_id, fingerprint):
    row = db.execute("""SELECT fingerprint,reply FROM ob_neg_replies WHERE grant_digest=? AND event=?""",
                     (grant["digest"], _hash(event_id))).fetchone()
    if row and row["fingerprint"] != fingerprint:
        raise ValueError("A message identifier cannot be reused with new content.")
    return json.loads(row["reply"]) if row else None


def remember(db, grant, event_id, fingerprint, answer):
    count = db.execute("SELECT COUNT(*) FROM ob_neg_replies WHERE grant_digest=?", (grant["digest"],)).fetchone()[0]
    if count >= 59:
        # Close the link on its final receipt. An older link already at
        # capacity must not roll back a new correction or withdrawal.
        from cepa.ops_store import bump
        db.execute("UPDATE ob_neg_grants SET retired=1 WHERE digest=?", (grant["digest"],))
        answer["link_retired"] = True
        bump(db, grant["owner"])
        if count >= 60:
            return
    db.execute("INSERT INTO ob_neg_replies VALUES(?,?,?,?,unixepoch())",
               (grant["digest"], _hash(event_id), fingerprint, _dump(answer)))


class IntakeLimit(ValueError):
    """Authorised new evidence cannot be retained in this case."""


def save_evidence(db, owner, c, spec, event, offer):
    """Original PDF/text and exact observations, accessible only by the owner.

    Audio is transcribed offline before the write and its bytes are discarded.
    Neither uploaded bytes nor arbitrary text enter automated RFQs or records.
    """
    identity = (c["case_id"], spec["id"], offer["supplier_id"], _hash(event.mid))
    prior = db.execute("""SELECT digest,source,json_extract(observed,'$.cover_sha256') AS cover_hash
                          FROM ob_neg_evidence
                          WHERE case_id=? AND mandate=? AND supplier=? AND event=?""", identity).fetchone()
    if prior:
        if tuple(prior) != (offer["sha256"], offer["source"], offer.get("cover_sha256")):
            raise ValueError("This event was already used for another piece of evidence.")
        return False
    raw = event.file or event.text.encode("utf-8")
    if sha256(raw).hexdigest() != offer["sha256"]:
        raise ValueError("Evidence changed during preparation. Submit the original again.")
    used, size = db.execute("""SELECT COUNT(*),COALESCE(SUM(length(body)),0) FROM ob_neg_evidence
                               WHERE owner=? AND case_id=?""", (owner, c["case_id"])).fetchone()
    if used >= 100 or len(raw) + size > 24 * 1024 * 1024:
        raise IntakeLimit("Private case evidence limit reached. Start a new assessment.")
    db.execute("""INSERT INTO ob_neg_evidence(case_id,mandate,supplier,event,owner,digest,source,received,
                                             observed,body,cover) VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
               (*identity, owner, offer["sha256"], offer["source"], offer["received_at"], _dump(offer), raw,
                event.text if event.file else ""))
    return True


def sources(db, owner, case_id, mandate):
    cols = ("digest", "supplier", "source", "received", "observed")
    rows = db.execute("""SELECT digest,supplier,source,received,observed FROM ob_neg_evidence
                         WHERE owner=? AND case_id=? AND mandate=? ORDER BY rowid DESC""",
                      (owner, case_id, mandate))
    return [{**{k: row[k] for k in cols[:-1]}, "observed": json.loads(row["observed"])} for row in rows]


def source_bytes(db, owner, case_id, digest):
    from cepa.case_store import get_case
    get_case(case_id, owner=owner)
    row = db.execute("""SELECT source,body FROM ob_neg_evidence WHERE owner=? AND case_id=? AND digest=?
                        ORDER BY rowid DESC LIMIT 1""", (owner, case_id, digest)).fetchone()
    if not row:
        cover = db.execute("""SELECT cover FROM ob_neg_evidence WHERE owner=? AND case_id=?
                              AND json_extract(observed,'$.cover_sha256')=? ORDER BY rowid DESC LIMIT 1""",
                           (owner, case_id, digest)).fetchone()
        if cover:
            row = {"source": "text", "body": cover["cover"].encode("utf-8")}
    if not row or sha256(row["body"]).hexdigest() != digest:
        raise KeyError("Evidence unavailable.")
    return row["source"], row["body"]


def archive(db, owner, c, spec):
    db.execute("INSERT INTO ob_neg_editions VALUES(?,?,?,?,?)",
               (c["case_id"], owner, spec["id"], spec["edition"], _dump(spec)))


def history(db, owner, case_id):
    records = db.execute("""SELECT mandate,edition,record FROM ob_neg_editions
                            WHERE case_id=? AND owner=? ORDER BY edition DESC""", (case_id, owner))
    result = []
    for row in records:
        r = json.loads(row["record"])
        result.append({key: r.get(key) for key in ("edition", "id", "status", "terms", "terms_hash", "events", "created_at")})
    return result
