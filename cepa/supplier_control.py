"""A supplier restriction applies to the open grants of this shipment.

The exporter can end contact without withdrawing a customs decision,
cancelling a reviewer's finding, unsubscribing from product monitoring, or
changing an already sealed order. New contact needs a new explicit approval.
"""
from __future__ import annotations

import re

from cepa import channel_store, ops_store

_PERMISSION = re.compile(
    r"^(?:(?:please|kindly|can you|could you|would you|من فضلك|لو سمحت)[ ,،]+)*"
    r"(?:(?:cancel|end|revoke|retire|close|pause|stop|withdraw|disable|shut down|cut off|suspend)\b|"
    r"(?:ألغ|الغ|ألغى|الغاء|إلغاء|الغي|ألغِ|اوقف|أوقف|أغلق|اغلق|اسحب|وقف)\b)"
)
_RENEWAL = re.compile(r"\b(?:renew(?:al|als|ing)|(?:ال)?تجديد)\b")
_REVIEW = re.compile(
    r"\b(?:repair|remediation|correction|reviewer|review|(?:ال)?تصحيح|(?:ال)?مراجعة|المراجع)\b"
)
_LINK = re.compile(
    r"\b(?:invites?|invitation|handsets?|links?|declarations?|suppliers?|vendors?|bidders?|counterpart(?:y|ies)|"
    r"outreach|messages?|follow[- ]?ups?|rfqs?|contact(?:ed|ing)?|messaging|"
    r"(?:ال)?(?:رابط|روابط|دعوة|دعوات|مورد(?:ين)?|اقرار|إقرار|تواصل|رسائل))\b"
)
_CONTACTED = re.compile(
    r"^(?:(?:please|i|we) )?(?:do not|don['’]?t|never|no longer) (?:want |allow |need )?"
    r"(?:this |that |any |the )?(?:supplier|vendor)(?: [a-z])? (?:to be )?(?:contacted|messaged|approached)\b"
)
_EXCEPTION = re.compile(
    r"^(?:(?:please|kindly) )?(?:do not|don['’]?t|never|لا) (?:cancel|revoke|withdraw|stop|pause|close|تلغ|توقف)\b"
)
_REQUEST = re.compile(
    r"\b(?:(?:this|current|that|the|all|an open|the pending) requests?|طلب(?:ات)? (?:هذا|الحالي))\b"
)


def classification(e):
    """Classify only a direct restriction, never an approval, quotation or file."""
    from cepa import negotiation_chat as nc

    if (
        e.action
        or e.problem
        or e.forwarded
        or not (e.user_command or e.voice)
        or (e.file is not None and not e.voice)
    ):
        return None
    text = re.sub(r"[\u064b-\u065f\u0640]", "", e.body).casefold().strip(" \n.!؟?")
    if nc._ATTRIBUTION.fullmatch(text) or re.match(
        r"^(?:quote|offer|supplier reply|عرض|رد المورد)\s*[:\-،]", text
    ):
        return None
    targets = set()
    for clause in re.split(r"[.!?؟\n;؛]+\s*", text):
        if nc._HYPOTHETICAL.match(clause) or _EXCEPTION.match(clause):
            continue
        cancel = bool(_PERMISSION.search(clause))
        if not (cancel or _CONTACTED.search(clause) or nc._contact_clauses(clause)):
            continue
        # A narrowly named request leaves unrelated permission intact. A
        # separate no-contact instruction suspends the complete case route.
        if cancel and (_RENEWAL.search(clause) or _REVIEW.search(clause)):
            if _RENEWAL.search(clause):
                targets.add("renewal")
            if _REVIEW.search(clause):
                targets.add("correction")
        elif _LINK.search(clause) or _CONTACTED.search(clause):
            targets.add("case")
        elif cancel and _REQUEST.search(clause):
            targets.add("request")
    if not targets:
        return None
    return {"renewal", "correction", "case"} if "case" in targets else targets


def _open(db, owner, key):
    from cepa import review_store

    renewals = db.execute(
        """SELECT * FROM ob_renewals WHERE owner=? AND case_id=? AND state='waiting'""", (owner, key)
    ).fetchall()
    reviews = [r for r in review_store.issues(db, owner=owner, case_id=key) if r.get("mode") == "handset"]
    return renewals, reviews


def permitted(db, owner, key, revision):
    """The original paired request cannot generate another reminder after a stop."""
    return not db.execute(
        """SELECT 1 FROM ob_history WHERE owner=? AND subject=? AND case_id=?
                    AND topic='supplier_contact_closed' AND json_extract(event,'$.through_revision')>=? LIMIT 1""",
        (owner, key, key, revision),
    ).fetchone()


def turn(conv, e):
    if not conv.c or not conv.key:
        return False
    targets = classification(e)
    if not targets:
        return False
    from cepa import negotiation, product_renewal, review_remediation

    db, owner, key = conv.db, conv.owner, conv.key
    renewals, reviews = _open(db, owner, key)
    broad = "case" in targets
    renewal = renewals if broad or targets & {"renewal", "request"} else []
    review = reviews if broad or targets & {"correction", "request"} else []
    classic = bool(
        broad
        and not negotiation.active(conv.c)
        and conv.ob
        and (
            conv.c.get("has_pack")
            or conv.c.get("correction")
            or conv.c.get("state") in {"AWAITING_EVIDENCE", "WAITING_FOR_QUOTES"}
        )
    )
    if not (renewal or review or classic):
        return False
    channel_store.record(db, owner, key, "exporter", e.display())
    for r in renewal:
        product_renewal._retire(db, owner, r, state="paused")
    for r in review:
        review_remediation.apply(db, owner, conv.c, None, "stop", {"request_id": r["id"], "confirmed": True})
    if broad:
        db.execute(
            """UPDATE ob_tasks SET state='retired' WHERE owner=? AND case_id=?
                      AND state IN ('paused','ready') AND kind='paired_send'""",
            (owner, key),
        )
        db.execute("UPDATE ob_runs SET gate='{}' WHERE owner=? AND case_id=?", (owner, key))
    ops_store.ensure(db, owner)
    ops_store.record(
        db,
        owner,
        "supplier_contact_closed",
        {
            "name": "Exporter withdrew supplier contact",
            "renewals": [r["id"] for r in renewal],
            "corrections": [r["id"] for r in review],
            "through_revision": conv.c["revision"] if broad else None,
            "scope": sorted(targets),
        },
        case_id=key,
    )
    if broad and negotiation.active(conv.c):
        from cepa import negotiation_chat

        negotiation_chat.restrict(conv)
    else:
        if (
            classic
            and not conv.c.get("correction")
            and not conv.c.get("has_pack")
            and conv.c["state"] in {"WAITING_FOR_QUOTES", "AWAITING_EVIDENCE"}
        ):
            from cepa.agent_runtime import withdraw_outreach

            conv.c = withdraw_outreach(key, revision=conv.c["revision"], owner=owner)
            # The change invalidates classic reply and reminder timers, even if
            # they were already claimed when the restriction arrived.
            conv.drive(conv.c)
        subject = (
            ("Supplier contact for this shipment", "التواصل مع موردي هذه الشحنة")
            if broad
            else (
                ("The renewal request", "طلب التجديد")
                if renewal and not review
                else ("The supplier correction link", "رابط تصحيح المورد")
                if review and not renewal
                else ("The supplier invitations", "دعوات الموردين")
            )
        )
        conv.say(
            f"{subject[0]} is closed. Existing decisions stay on file. Any new contact needs fresh approval. Messages already delivered cannot be recalled.",
            f"أغلقت {subject[1]}. بقيت القرارات المسجّلة. يلزم إذن جديد لأي تواصل لاحق. لا يمكن سحب الرسائل التي وصلت.",
            tool="supplier_contact_closed",
        )
    return True
