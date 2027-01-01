"""Owner views of case events and supplier delivery receipts.

The event describes an authorised tool action. Only a transport receipt can
establish the delivery state. These projections don't edit signed evidence.
"""
from __future__ import annotations

import json
import math
import re

from cepa.suppliers import supplier_label


# Preserve the numbers used *then*, distinct from a later revised offer.
# No contacts, message headers, reviewer inputs or raw payloads on a handset.
FIGURES = (
    "supply_days", "post_delivery_days", "sourcing_options", "lead_days",
    "estimated_extra_aed", "remaining_days", "lead_time_days", "available_days",
    "quoted_price_aed", "joint_aed", "deadline_slack_days",
)
PURPOSE = {
    "request": "طلب", "reminder": "تذكير", "correction": "تصحيح",
    "negotiation": "تفاوض", "review": "استكمال الإثبات",
}


_REQUEST = re.compile(
    r"^(?:activity\b|history\b|(?:whatsapp |supplier |message |delivery )?receipts?\b|"
    r"who (?:have you|did you) (?:message|contact|ask|send|approach)|"
    r"what (?:have you|did you) (?:actually )?(?:do|send)|(?:did|have) you (?:actually )?(?:send|contact|messag)|"
    r"has (?:it|the request) (?:gone|been)|(?:has|did) (?:the |my )?supplier (?:get|receive|read)|"
    r"النشاط|سجل النشاط|من راسلت|لمن ارسلت|هل ارسلت|ماذا فعلت|ايصالات (?:التسليم|الرسائل)|هل (?:استلم|تلقى) المورد)"
)


def requested(text):
    from cepa.intent import normalize
    return bool(_REQUEST.search(normalize(text)))


def timeline(event):
    fields = ("event_type", "summary", "actor", "seq", "created_at", "from_state", "to_state")
    source = event.get("payload", {})
    facts = {k: source[k] for k in FIGURES
             if type(source.get(k)) in (int, float) and math.isfinite(source[k])}
    return {**{key: event[key] for key in fields}, "figures": facts}


def receipts(db, owner, key):
    from cepa.negotiation_words import dispatch

    public = []
    rows = db.execute("""SELECT state,result,data FROM ob_tasks
                         WHERE owner=? AND case_id=? AND kind='paired_send' ORDER BY id""", (owner, key))
    for row in rows:
        data = json.loads(row["data"])
        name = supplier_label(data["sid"])
        kind = data.get("purpose", "request")
        en, ar = dispatch(row["result"] or row["state"])
        public.append({
            "en": f"{name} · {kind if kind in PURPOSE else 'WhatsApp'} · {en}",
            "ar": f"{name} · {PURPOSE.get(kind, 'واتساب')} · {ar}",
        })
    return public
