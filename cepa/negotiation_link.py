"""Short-lived, dual-confirmed WhatsApp access to a private exporter journal.

Web identity and phone identity are independent until both prove control. A
link changes routing only. No cases are moved, old conversations are not
imported, and a browser action cannot refresh the provider service window.
"""
from __future__ import annotations

import base64
import re
import secrets
import sqlite3
import time

from cepa import channel_store as store, ops_store as ops
from cepa.case_store import owner_digest
from cepa.whatsapp_graph import Sandbox, Rejected, template_config

PAIR_SECONDS = 300
LINK = re.compile(r"LINK ([A-Z2-7]{23}) APPROVE JOURNAL (1|7|30)D( ALERTS)?", re.I)


def _token_hash(token):
    return owner_digest("wa-link:" + token.upper())


def _alias(db, spec, key):
    if spec.mode != "exporter":
        return None
    return db.execute("""SELECT * FROM ob_wa_aliases WHERE account=? AND
                       (phone_key=? OR user_key=?) AND expires>unixepoch()""",
                      (spec.account, key, key)).fetchone()


def _same_route(spec, row, address):
    """Neither account configuration changes nor a second registration may change roles."""
    return (spec.accepts(address) and spec.subject(address) == row["primary_key"]
            and spec.role(address) == row["role"] and spec.owner(address) == row["owner"]
            and not any(spec.subject(a) in (row["phone_key"], row["user_key"])
                        for a in (*spec.exporters, *spec.suppliers.values()) if a != address))


def _known(db, spec, address):
    if address in spec.exporters or address in spec.suppliers.values():
        return True
    return db.execute("""SELECT 1 FROM ob_wa_profiles WHERE owner=? AND account=?
                         UNION ALL SELECT 1 FROM ob_wa_links WHERE account=? AND subject=?""",
                      (spec.owner(address), spec.account, spec.account, spec.subject(address))).fetchone()


def observed_address(db, spec, message, *, status=False, remember=True):
    """Resolve one signed sender, even when an identifier disappears on a later turn.

    Only a direct inbound event containing BOTH identifiers may establish the
    association. A status callback never creates or renews one. The alias
    stores only scoped hashes, never a second address or a transferable grant.
    """
    addresses = spec.identities(message, status=status)
    if not addresses or spec.mode != "exporter":
        return spec.address(message, status=status)
    keys = tuple(spec.subject(a) for a in addresses)
    row = next((r for k in keys if (r := _alias(db, spec, k))), None)
    if row:
        if any(k not in (row["phone_key"], row["user_key"]) for k in keys):
            return None
        candidates = list(addresses) + list(spec.exporters) + list(spec.suppliers.values())
        candidates.extend(item[0] for item in db.execute(
            """SELECT address FROM ob_dialog WHERE owner=?
               UNION SELECT address FROM ob_wa_links WHERE account=? AND subject=?""",
            (row["owner"], spec.account, row["primary_key"])) if item[0])
        chosen = next((a for a in candidates if spec.subject(a) == row["primary_key"]), None)
        if not chosen or not _same_route(spec, row, chosen):
            return None
    elif len(addresses) == 2:
        known = [a for a in addresses if _known(db, spec, a)]
        chosen = known[0] if len(known) == 1 else None if known else spec.address(message, status=status)
        if not chosen or not spec.accepts(chosen):
            return None
    else:
        return spec.address(message, status=status)
    if not status and remember:
        link = db.execute("SELECT expires FROM ob_wa_links WHERE account=? AND subject=? AND state='linked'",
                          (spec.account, spec.subject(chosen))).fetchone()
        expires = max(int(time.time()) + store.TTL, link[0] if link else 0)
        if row:
            db.execute("UPDATE ob_wa_aliases SET expires=? WHERE account=? AND phone_key=?",
                       (expires, spec.account, row["phone_key"]))
        else:
            db.execute("INSERT INTO ob_wa_aliases VALUES(?,?,?,?,?,?,?)",
                       (spec.account, *keys, spec.subject(chosen), spec.owner(chosen), spec.role(chosen), expires))
    return chosen


def _subjects(db, spec, address):
    key = spec.subject(address)
    row = _alias(db, spec, key)
    if row:
        if not _same_route(spec, row, address):
            return ()
        return (row["phone_key"], row["user_key"])
    return (key,)


class StaleMessage(Rejected):
    """The provider timestamp cannot prove which consent or journal this belongs to."""


def _cutover(db, account, subject, changed):
    """Keep only scoped digests and a timestamp, including after journal deletion.

    A previously seen business-scoped ID may later arrive without the phone.
    Preserve both boundaries even if the live alias expires with the link.
    """
    keys = {subject}
    for row in db.execute("""SELECT phone_key,user_key FROM ob_wa_aliases
                             WHERE account=? AND (phone_key=? OR user_key=?)""",
                          (account, subject, subject)):
        keys.update(row)
    db.executemany("""INSERT INTO ob_wa_cutovers VALUES(?,?,?)
                      ON CONFLICT(account,subject) DO UPDATE SET changed=max(changed,excluded.changed)""",
                   [(account, key, changed) for key in keys])


def check_message_time(db, spec, address, message, timestamp):
    """Admit out-of-order delivery within one epoch, never across its boundary.

    Provider timestamps have whole-second resolution. Equal seconds cannot
    establish authority. Check all presented identifiers before remembering an
    alias, updating a service window, fetching media or assigning a new owner.
    """
    keys = set(_subjects(db, spec, address))
    keys.update(spec.subject(a) for a in spec.identities(message))
    if any(db.execute("""SELECT 1 FROM ob_wa_cutovers
                          WHERE account=? AND subject=? AND changed>=?""",
                      (spec.account, key, timestamp)).fetchone() for key in keys):
        raise StaleMessage


def pending_evidence(db, *, owner, case_id, mandate_id, supplier_id):
    """A direct supplier file awaiting review holds only its exact quotation.

    The worker records the incoming message atomically with applying the
    result. A second outstanding file still holds this supplier. Never use
    the display label, a user-provided case ID or an unrelated reply as proof.
    """
    spec = Sandbox.configured()
    if not spec or supplier_id not in spec.suppliers:
        return False
    peer = spec.owner(spec.suppliers[supplier_id])
    return bool(db.execute(
        """SELECT 1 FROM ob_tasks i
           JOIN ob_wa_profiles p ON p.owner=i.owner AND p.epoch=json_extract(i.data,'$.epoch')
           JOIN ob_tasks o ON o.external=json_extract(i.data,'$.message.context.id')
           WHERE i.owner=? AND i.kind='inbound' AND i.state IN ('ready','busy')
             AND p.account=? AND p.role=? AND o.owner=? AND o.case_id=?
             AND o.kind='paired_send' AND o.state='done' AND o.result IN ('accepted','sent','delivered','read')
             AND json_extract(i.data,'$.message.type') IN ('audio','document','image')
             AND coalesce(json_extract(i.data,'$.message.context.forwarded'),0)=0
             AND coalesce(json_extract(i.data,'$.message.context.frequently_forwarded'),0)=0
             AND json_extract(i.data,'$.account')=p.account AND json_extract(o.data,'$.account')=p.account
             AND json_extract(o.data,'$.sid')=p.role AND json_extract(o.data,'$.destination')=i.owner
             AND json_extract(o.data,'$.recipient_epoch')=p.epoch
             AND json_extract(o.data,'$.route')=json_extract(i.data,'$.route')
             AND json_extract(o.data,'$.purpose')='negotiation' AND json_extract(o.data,'$.mandate_id')=?
             AND NOT EXISTS (SELECT 1 FROM ob_handled h WHERE h.owner=i.owner
                             AND h.mid=json_extract(i.data,'$.message.id')) LIMIT 1""",
        (peer, spec.account, supplier_id, owner, case_id, mandate_id),
    ).fetchone())


def _changed(db, spec, key):
    return db.execute("SELECT 1 FROM ob_wa_changed WHERE account=? AND subject=? AND expires>unixepoch()",
                      (spec.account, key)).fetchone()


def blocked(db, spec, address):
    keys = _subjects(db, spec, address)
    return not keys or any(_changed(db, spec, key) or db.execute(
        "SELECT 1 FROM ob_wa_suppression WHERE account=? AND subject=? AND blocked=1",
        (spec.account, key)).fetchone() for key in keys)


def bind_role(db, spec, address, received):
    """Legacy test owner hashes stay usable only in their original account and role."""
    owner, role = spec.owner(address), spec.role(address)
    db.execute("INSERT OR IGNORE INTO ob_wa_profiles VALUES(?,?,?,?,?)",
               (owner, spec.account, role, secrets.token_hex(12), received))
    row = db.execute("SELECT * FROM ob_wa_profiles WHERE owner=?", (owner,)).fetchone()
    if row["account"] != spec.account or row["role"] != role:
        raise Rejected
    return row["epoch"]


def _linked(db, spec, *, owner=None, address=None):
    if not spec or spec.mode != "exporter":
        return None
    check, key = ("l.owner=?", owner) if owner else ("l.subject=?", spec.subject(address))
    row = db.execute(f"""SELECT l.* FROM ob_wa_links l JOIN ob_workspace w ON w.owner=l.owner
                         WHERE {check} AND l.account=? AND l.state='linked' AND l.expires>unixepoch()
                         AND w.kind='private' AND w.expires>unixepoch()""", (key, spec.account)).fetchone()
    if (not row or address and row["address"] != address or not spec.exporter(row["address"])
            or blocked(db, spec, row["address"])):
        return None
    return row


def owner_for(db, spec, address):
    row = _linked(db, spec, address=address) if spec.exporter(address) else None
    return row["owner"] if row else spec.owner(address)


def sender(db, owner, *, spec=None):
    """Return effective, consent-bound routing; never upgrade a local exercise."""
    spec = spec or Sandbox.configured()
    if not spec:
        return None
    row = db.execute("SELECT * FROM ob_dialog WHERE owner=?", (owner,)).fetchone()
    if not row:
        return None
    if row["mode"] == "local":
        link = _linked(db, spec, owner=owner)
        if link:
            return {**dict(row), "mode": "cloud", "address": link["address"], "last_in": link["last_in"],
                    "epoch": link["id"], "linked": True}
        return None
    address = row["address"]
    if (row["mode"] != "cloud" or not address or not spec.accepts(address)
            or owner != owner_for(db, spec, address) or blocked(db, spec, address)):
        return None
    profile = db.execute("SELECT * FROM ob_wa_profiles WHERE owner=? AND account=? AND role=?",
                         (owner, spec.account, spec.role(address))).fetchone()
    return {**dict(row), "epoch": profile["epoch"], "linked": False} if profile else None


def receive_at(db, owner, spec, address, timestamp):
    """Only a signed phone event can refresh WhatsApp activity."""
    if owner != owner_for(db, spec, address) or blocked(db, spec, address):
        raise Rejected
    if owner == spec.owner(address):
        store.open_dialog(db, owner, mode="cloud", address=address, received=timestamp)
        return bind_role(db, spec, address, timestamp)
    row = _linked(db, spec, owner=owner)
    if not row or row["address"] != address:
        raise Rejected
    db.execute("UPDATE ob_wa_links SET last_in=max(last_in,?) WHERE owner=? AND id=?",
               (min(int(time.time()), timestamp), owner, row["id"]))
    return row["id"]


def alert_allowed(db, spec, owner, lang, *, task_id=None, reserve=False):
    """One generic utility alert per closed window. Never a supplier template."""
    link = _linked(db, spec, owner=owner)
    template = template_config(lang)
    if not (link and link["alerts"] and template and task_id
            and link["last_in"] <= time.time() - store.TTL + 30):
        return False
    previous = db.execute("SELECT * FROM ob_wa_alert_slot WHERE owner=?", (owner,)).fetchone()
    fingerprint = ops.digest(template)
    if previous and previous["epoch"] == link["id"] and previous["window_start"] == link["last_in"]:
        return (previous["task_id"] == task_id and previous["locale"] == lang
                and previous["template_digest"] == fingerprint)
    if not reserve:
        return False
    db.execute("INSERT OR REPLACE INTO ob_wa_alert_slot VALUES(?,?,?,?,?,?)",
               (owner, link["id"], link["last_in"], task_id, lang, fingerprint))
    return True


def _retire(db, owner, *, pending_only=False):
    kinds = "('outbound','paired_send')" if pending_only else "('inbound','outbound','paired_send')"
    db.execute(f"""UPDATE ob_tasks SET state='retired',result=NULL,
                   data=CASE WHEN kind='inbound' THEN '{{}}' ELSE data END
                   WHERE owner=? AND kind IN {kinds} AND state='ready'""", (owner,))
    db.execute(f"""UPDATE ob_tasks SET state=CASE WHEN kind='inbound' THEN 'retired' ELSE 'uncertain' END,
                   result=CASE WHEN kind='inbound' THEN NULL ELSE 'uncertain' END,
                   data=CASE WHEN kind='inbound' THEN '{{}}' ELSE data END
                   WHERE owner=? AND kind IN {kinds} AND state='busy'""", (owner,))
    db.execute("""UPDATE ob_runs SET gate='{}',exercise=CASE WHEN exercise='paired' THEN 'forward' ELSE exercise END
                  WHERE owner=?""", (owner,))


def unlink(db, owner, *, reason="revoked"):
    row = db.execute("SELECT state,account,subject FROM ob_wa_links WHERE owner=?", (owner,)).fetchone()
    if not row:
        return False
    db.execute("DELETE FROM ob_wa_links WHERE owner=?", (owner,))
    if row["state"] == "linked":
        _cutover(db, row["account"], row["subject"], int(time.time()))
        _retire(db, owner)
        db.execute("UPDATE ob_wa_aliases SET expires=min(expires,unixepoch()+?) WHERE account=? AND primary_key=?",
                   (store.TTL, row["account"], row["subject"]))
    if ops.workspace(db, owner):
        ops.record(db, owner, "phone_link_closed", {"reason": reason, "prior": row["state"]})
    return True


def expire_links(db):
    """Real time only. Exercise time can never extend phone or web access."""
    now = int(time.time())
    db.execute("DELETE FROM ob_wa_callbacks WHERE expires<=?", (now,))
    db.execute("DELETE FROM ob_wa_changed WHERE expires<=?", (now,))
    db.execute("""UPDATE ob_wa_links SET expires=(SELECT expires FROM ob_workspace WHERE owner=ob_wa_links.owner)
                  WHERE expires>(SELECT expires FROM ob_workspace WHERE owner=ob_wa_links.owner)""")
    for row in db.execute("SELECT owner FROM ob_wa_links WHERE expires<=?", (now,)).fetchall():
        unlink(db, row["owner"], reason="expired")
    db.execute("DELETE FROM ob_wa_aliases WHERE expires<=?", (now,))
    # An upgraded journal has no trustworthy historical activation time.
    # Protect it once, retaining its boundary for the lifetime of that link.
    db.execute("""INSERT OR IGNORE INTO ob_wa_cutovers SELECT account,subject,?
                  FROM ob_wa_links WHERE state='linked'""", (now,))
    db.execute("""DELETE FROM ob_wa_cutovers WHERE changed<=? AND NOT EXISTS (
                  SELECT 1 FROM ob_wa_links l WHERE l.account=ob_wa_cutovers.account
                    AND l.subject=ob_wa_cutovers.subject AND l.state='linked')""", (now - store.TTL,))


def _private(db, owner):
    workspace = ops.workspace(db, owner)
    if not workspace or workspace["kind"] != "private":
        raise PermissionError("Use an explicitly retained private exporter journal.")
    return workspace


def match_code(link_id):
    """A display-only comparison for senders who have not shared their number."""
    return owner_digest("wa-match:" + link_id)[:6].upper()


def status(db, owner):
    _private(db, owner)
    spec = Sandbox.configured()
    row = db.execute("SELECT * FROM ob_wa_links WHERE owner=? AND expires>unixepoch()", (owner,)).fetchone()
    result = {
        "configured": bool(spec and spec.mode == "exporter"),
        "templates": [lang for lang in ("en", "ar") if template_config(lang)],
        "state": row["state"] if row else "disconnected",
    }
    if row:
        address = row["address"]
        hidden = bool(address and not address.isdigit())
        result.update(id=row["id"], claim=row["claim"], expires=row["expires"], days=row["days"],
                      alerts=bool(row["alerts"]), ending=match_code(row["id"]) if hidden else address[-4:] if address else None,
                      hidden_number=hidden,
                      direct_operator=bool(spec and address in spec.exporters and spec.account == row["account"]),
                      available=bool(spec and spec.account == row["account"]
                                     and (not address or spec.exporter(address) and not blocked(db, spec, address))))
    return result


def begin(db, owner, *, days, alerts):
    workspace = _private(db, owner)
    spec = Sandbox.configured()
    if not spec or spec.mode != "exporter":
        raise PermissionError("Configure the exporter WhatsApp integration first.")
    if (not isinstance(days, int) or isinstance(days, bool) or days not in {1, 7, 30}
            or not isinstance(alerts, bool)):
        raise ValueError("Choose the duration and notification permission.")
    if alerts and not any(template_config(lang) for lang in ("en", "ar")):
        raise ValueError("No reviewed utility template is configured.")
    if db.execute("SELECT 1 FROM ob_wa_links WHERE owner=?", (owner,)).fetchone():
        raise PermissionError("Cancel the existing link or pending request first.")
    now = int(time.time())
    token = base64.b32encode(secrets.token_bytes(14)).decode().rstrip("=")
    db.execute("""INSERT INTO ob_wa_links(owner,account,id,state,challenge,created,days,expires,alerts)
                  VALUES(?,?,?,'pending',?,?,?,?,?)""",
               (owner, spec.account, secrets.token_hex(16), _token_hash(token), now, days,
                min(now + PAIR_SECONDS, workspace["expires"]), int(alerts)))
    ops.record(db, owner, "phone_link_requested", {"days": days, "alerts": alerts})
    return {**status(db, owner), "command": f"LINK {token} APPROVE JOURNAL {days}D" + (" ALERTS" if alerts else "")}


def claim_digest(text):
    match = LINK.fullmatch(text.strip())
    return (_token_hash(match[1]), int(match[2]), bool(match[3])) if match else None


def claim(db, spec, address, *, challenge, days, alerts, timestamp):
    """First factor from a fresh, unforwarded, signed exporter message."""
    if (spec.mode != "exporter" or not spec.exporter(address) or blocked(db, spec, address)
            or _linked(db, spec, address=address) or time.time()-timestamp > PAIR_SECONDS):
        return False
    row = db.execute("""SELECT l.* FROM ob_wa_links l JOIN ob_workspace w ON l.owner=w.owner
                        WHERE l.account=? AND l.state='pending' AND l.challenge=? AND l.alerts=?
                        AND l.expires>unixepoch() AND w.kind='private' AND w.expires>unixepoch()""",
                     (spec.account, challenge, int(alerts))).fetchone()
    if not row or row["days"] != days or timestamp < row["created"] - 1:
        return False
    try:
        db.execute("""UPDATE ob_wa_links SET state='claimed',challenge=NULL,claim=?,address=?,
                      subject=?,last_in=? WHERE owner=? AND id=?""",
                   (secrets.token_hex(16), address, spec.subject(address),
                    min(int(time.time()), timestamp), row["owner"], row["id"]))
    except sqlite3.IntegrityError:
        return False
    ops.record(db, row["owner"], "phone_link_claimed", {"browser_confirmation_required": True})
    return row["id"]


def confirm(db, owner, *, link_id, claim_id):
    workspace = _private(db, owner)
    row = db.execute("""SELECT * FROM ob_wa_links WHERE owner=? AND id=? AND claim=? AND state='claimed'
                        AND expires>unixepoch()""", (owner, link_id, claim_id)).fetchone()
    spec = Sandbox.configured()
    if (not row or not spec or spec.mode != "exporter" or spec.account != row["account"]
            or not spec.exporter(row["address"]) or blocked(db, spec, row["address"])):
        raise PermissionError("The phone claim, recipient or account changed. Start a fresh request.")
    store.open_dialog(db, owner)
    until = min(int(time.time()) + row["days"] * 86400, workspace["expires"])
    # Retire pending standalone writes before the effective owner changes.
    _retire(db, spec.owner(row["address"]))
    _cutover(db, row["account"], row["subject"], int(time.time()))
    db.execute("UPDATE ob_wa_links SET state='linked',claim=NULL,expires=? WHERE owner=?", (until, owner))
    db.execute("UPDATE ob_wa_aliases SET expires=max(expires,?) WHERE account=? AND primary_key=?",
               (until, row["account"], row["subject"]))
    ops.record(db, owner, "phone_link_confirmed", {"expires": until, "alerts": bool(row["alerts"])})
    return status(db, owner)


def revoke_phone(db, spec, address, *, reason):
    row = db.execute("SELECT owner FROM ob_wa_links WHERE account=? AND subject=?",
                     (spec.account, spec.subject(address))).fetchone()
    return unlink(db, row["owner"], reason=reason) if row else False


def consent(db, spec, address, timestamp, *, stop):
    """Durable minimal opt-out tombstone. STOP retires work before any network operation."""
    keys = _subjects(db, spec, address)
    if not keys or any(_changed(db, spec, key) or db.execute(
            """SELECT 1 FROM ob_wa_suppression WHERE account=? AND subject=?
               AND (changed>? OR (blocked=1 AND changed=? AND ?=0))""",
            (spec.account, key, timestamp, timestamp, int(stop))).fetchone() for key in keys):
        return False
    # A fresh opt-in reopens future contact only. Repeating START in an
    # already-open conversation must not discard legitimate delayed inputs.
    if stop or blocked(db, spec, address):
        _cutover(db, spec.account, spec.subject(address), timestamp)
    db.executemany("""INSERT OR REPLACE INTO ob_wa_suppression(account,subject,role,changed,blocked)
                       VALUES(?,?,?,?,?)""",
                   [(spec.account, key, spec.role(address), timestamp, int(stop)) for key in keys])
    if stop:
        revoke_phone(db, spec, address, reason="optout")
        owner = spec.owner(address)
        _retire(db, owner)
        db.execute("""UPDATE ob_wa_profiles SET epoch=?,started=? WHERE owner=? AND account=?""",
                   (secrets.token_hex(12), timestamp, owner, spec.account))
        if not spec.exporter(address):
            # No later JOIN may revive an approval bound to this consent epoch.
            store.set_focus(db, owner, None, {})
    return True


def changed_identity(db, spec, address, *, event):
    """Rotate the old consent epoch. Never copy authority to a replacement address."""
    keys = _subjects(db, spec, address)
    now = int(time.time())
    if not keys or not _known(db, spec, address) or not consent(db, spec, address, now + 60, stop=True):
        return False
    # A new holder must not be able to reopen the prior transient conversation
    # (even with START) until it and all of its queued tasks have expired.
    db.executemany("INSERT INTO ob_wa_changed VALUES(?,?,?,?)",
                   [(spec.account, key, now + store.TTL + 60, owner_digest("change:" + event)) for key in keys])
    return True
