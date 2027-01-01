"""Opt-outs in the exporter's diary apply to queued notices as well as the daily scan."""
from __future__ import annotations

import json
import re

from cepa import business_clock, channel_store, ops_store, product_watch
from cepa.commerce_questions import folded
from cepa.dialogue import previous
from cepa.schedules import DUBAI


def linked_enabled(db, owner, key):
    """A case with no passport is still eligible for its own follow-up."""
    row = db.execute(
        """SELECT p.monitored FROM ob_product_cases c JOIN ob_products p
        ON c.owner=p.owner AND c.product=p.id WHERE c.owner=? AND c.case_id=?""",
        (owner, key),
    ).fetchone()
    return row is None or bool(row[0])


def revoke_pending(db, owner, *, product=None, alert=None):
    """Invalidate any matching retry. Preserve the audit record of a send already in flight."""
    pending = db.execute(
        """SELECT q.id,q.case_id,t.body FROM ob_tasks q
        JOIN ob_turns t ON q.owner=t.owner AND t.seq=json_extract(q.data,'$.seq') AND t.case_id IS q.case_id
        WHERE q.owner=? AND q.kind='outbound' AND q.state IN ('ready','paused','busy')
        AND json_extract(q.data,'$.part')='message'
        AND json_extract(t.body,'$.tool') IN ('product_alert','outcome_alert')""",
        (owner,),
    ).fetchall()
    for task in pending:
        content = json.loads(task["body"])
        if content["tool"] == "product_alert":
            if alert and content.get("source") != alert:
                continue
            if (
                product
                and not db.execute(
                    """SELECT 1 FROM ob_alerts WHERE owner=? AND id=? AND product=?""",
                    (owner, content.get("source"), product),
                ).fetchone()
            ):
                continue
        elif alert or (
            product
            and not db.execute(
                """SELECT 1 FROM ob_product_cases
                       WHERE owner=? AND product=? AND case_id=?""",
                (owner, product, task["case_id"]),
            ).fetchone()
        ):
            continue
        db.execute(
            """UPDATE ob_tasks SET data=json_set(data,'$.alert_revoked',1),
                   result=CASE WHEN state='busy' THEN result ELSE 'revoked' END,
                   state=CASE WHEN state='busy' THEN 'busy' ELSE 'retired' END WHERE owner=? AND id=?""",
            (owner, task["id"]),
        )


def allowed(db, owner, key, content):
    """Apply the current notification settings immediately before a WhatsApp send."""
    tool = content.get("tool")
    if tool not in {"product_alert", "outcome_alert"}:
        return True
    prefs = product_watch.prefs(db, owner)
    if not prefs["chat"] or not prefs["enabled"]:
        return False
    # The existing channel-only generic status template has no case,
    # document or product. It is separately subject to template consent.
    if tool == "outcome_alert" and not key and not content.get("source"):
        return True
    if product_watch.is_quiet(business_clock.now(owner).astimezone(DUBAI), prefs):
        return False
    if tool == "outcome_alert":
        if not key or prefs["min_priority"] > 2 or not linked_enabled(db, owner, key):
            return False
        from cepa import outcomes

        row = db.execute(
            "SELECT record FROM ob_cases WHERE owner=? AND id=? AND stage='PACK_GENERATED'", (owner, key)
        ).fetchone()
        if (
            not row
            or not content.get("source")
            or content["source"] != (json.loads(row[0]).get("seal_hash") or "")[:12]
        ):
            return False
        book = outcomes.latest(db, owner, key)
        return not book or not (book["closed"] or book["issues"] or book["pending"])
    alert = db.execute(
        """SELECT a.* FROM ob_alerts a JOIN ob_products p ON p.owner=a.owner AND a.product=p.id
        WHERE a.owner=? AND a.id=? AND p.monitored=1 AND a.status='sent' AND a.priority>=?""",
        (owner, content.get("source"), prefs["min_priority"]),
    ).fetchone()
    if not alert or not content.get("alert_recorded") or alert["sent"] != content["alert_recorded"]:
        return False
    data = json.loads(alert["notice"])
    return (
        alert["fingerprint"] == content.get("fingerprint")
        and alert["product"] == content.get("passport_id")
        and data.get("case_id") == key
        and product_watch.describe(data) == (content["en"], content["ar"])
    )


def task_allowed(db, owner, task):
    if not task or task["kind"] != "outbound":
        return True
    data = json.loads(task["data"])
    if data.get("alert_revoked"):
        return False
    if data.get("part") != "message":
        return True
    turn = db.execute(
        "SELECT body FROM ob_turns WHERE owner=? AND seq=? AND case_id IS ?",
        (owner, data.get("seq"), task["case_id"]),
    ).fetchone()
    return bool(turn and allowed(db, owner, task["case_id"], json.loads(turn[0])))


# Constrained commands for a single SKU, all existing products, or the diary's alert channel.
# Ambiguous resumption never grants permission. A shipment's pause/revoke and supplier
# instructions continue through the existing case and consent handlers.
_ALERT = r"(?:alerts?|notifications?|reminders?)"
_AR_ALERT = r"(?:(?:ال)?تنبيه(?:ات)?|(?:ال)?اشعارات|(?:ال)?تذكيرات)"
_RESTRICT = re.compile(
    r"^(?:(?:please|kindly|could you|can you|would you) )?(?:"
    r"(?:stop|pause|suspend|disable|turn off|switch off|mute|cancel|unsubscribe from)"
    r"(?: (?:all|my|any|the|this|these|sending|me|new|further|future|any more|about|on))*"
    rf" (?P<kind>monitoring|watching|(?:product |passport |sku )?{_ALERT}|(?:this |the )?product)|"
    r"(?:no (?:more|further)|(?:don't|do not|never) (?:send|give)(?: me)?(?: any)?(?: more| further| new)?|"
    r"i (?:don't|do not) want(?: any)?(?: more| further)?) "
    rf"(?P<deny>(?:product |passport )?{_ALERT})|"
    r"(?:(?:من فضلك|لو سمحت) )?(?:اوقف|وقف|علق|ايقاف|الغ|الغي|اكتم|توقف عن|لا ترسل(?: لي)?|"
    r"لا اريد)(?: ارسال| جميع| كل| اي| المزيد من| مزيد من)* "
    rf"(?P<arabic>{_AR_ALERT}|(?:ال)?مراقبة|(?:ال)?متابعة))"
    r"(?: (?P<target>.+))?$"
)
_RESUME = re.compile(
    rf"^(?:please )?(?:resume (?:monitoring|watching|(?:product )?{_ALERT})|(?:turn on|enable) (?:product )?{_ALERT}|"
    rf"(?:استئنف|استئناف|استانف|اعد تشغيل|فعل) (?:{_AR_ALERT}|متابعة|مراقبة))"
    r"(?: (?P<target>.+))?$"
)
_PREFIX = re.compile(
    r"^(?:(?:on|for|about|from|of|this|that|the|my|this one|the following|sku|product|passport|"
    r"عن|علي|بخصوص|حول|لهذا|لذلك|هذا|ذلك|هذه|للمنتج|لمنتج|المنتج|منتج|لرمز|رمز|جواز|الجواز) )+"
)
_ALL = {
    "all",
    "all products",
    "all product alerts",
    "all my products",
    "all of my products",
    "all passports",
    "my products",
    "products",
    "كل المنتجات",
    "جميع المنتجات",
    "للمنتجات",
    "المنتجات",
    "لجميع المنتجات",
    "لكل المنتجات",
}
_HERE = {
    "it",
    "this",
    "this one",
    "that one",
    "this sku",
    "this product",
    "the product",
    "this passport",
    "that product",
    "this shipment",
    "my product",
    "هذا المنتج",
    "لهذا المنتج",
    "المنتج",
    "هذا",
    "هذه السلعة",
    "هذا الرمز",
    "لهذه الشحنة",
}


def _scope(db, owner, key, target, prior):
    """Return a unique named product or an unambiguous referent. Never fuzzy-match SKUs."""
    products = db.execute(
        "SELECT id,sku,monitored FROM ob_products WHERE owner=? ORDER BY sku", (owner,)
    ).fetchall()
    if not products:
        return [], "empty"
    short = re.sub(r"^(?:(?:about|for|on|from|of|عن|بخصوص|حول|علي) )+", "", target)
    if short in _ALL:
        return products, "products"
    if short in _HERE:
        if prior and prior.get("passport_id"):
            matches = [p for p in products if p["id"] == prior["passport_id"]]
            if len(matches) == 1:
                return matches, "one"
        link = db.execute(
            "SELECT product FROM ob_product_cases WHERE owner=? AND case_id=?", (owner, key)
        ).fetchone()
        if link:
            return [p for p in products if p["id"] == link[0]], "one"
        if len(products) == 1 and key is None:
            return products, "one"
        return [], "unclear"
    token = _PREFIX.sub("", target).strip()
    named = [p for p in products if folded(p["sku"]) == token]
    return (named, "one") if len(named) == 1 else ([], "unclear")


def permission_turn(conv, e):
    if e.action or e.problem or e.forwarded or (e.file is not None and not e.voice):
        return False
    q = re.sub(r"\s+", " ", folded(e.body)).strip()
    q = re.sub(r"(?:[,،]? (?:please|thanks|من فضلك|لو سمحت))$", "", q)
    command = _RESTRICT.fullmatch(q)
    enable = not command
    command = command or _RESUME.fullmatch(q)
    if not command:
        return False
    # Leave mixed authority, supplier and research requests to the appropriate gates.
    target = (command["target"] or "").strip()
    if target and re.search(r"(?:^|\s)(?:to|with|towards|الي|مع|للمورد(?:ين)?|لـ?)\s+", target + " "):
        # A reminder directed to a counterparty belongs to the shipment.
        # A diary opt-out directed to the exporter stays in this channel.
        if not re.fullmatch(r"(?:to (?:me|us)|لي|لنا)", target):
            return False
        target = ""
    if re.search(
        r"\b(?:supplier|vendor|rfq|buyer|negotiation|research|introduction|mandate|quote|payment|outreach|consent|"
        r"and|but|then|except|unless|if|until|for \d+|المورد|الدراسة|التفاوض|المشتري|و|ثم|الا|حتي)\b",
        target,
    ):
        return False
    db, owner = conv.db, conv.owner
    prior, stale = previous(conv) or ({}, True)
    channel_store.record(db, owner, conv.key, "exporter", e.display())
    if not e.user_command:
        conv.say(
            "Please type a monitoring command with the SKU. I left your preferences unchanged.",
            "اكتب أمر التنبيهات متبوعاً برمز المنتج. لم أغير التفضيلات.",
            tool="alerts",
            read_only=True,
        )
        return True
    scope = "one"
    if not target:
        if re.search(
            r"\b(?:product|sku|passport) (?:alerts?|notifications?|reminders?)\b|تنبيهات المنتجات", q
        ):
            target = "all products"
        elif re.search(r"\b(?:monitoring|watching|product|متابعة|مراقبة)\b", q):
            target = "this product"
        elif re.search(r"\b(?:all|جميع|كل)\b", q) or not enable:
            scope = "channel"
    if scope == "channel" and not enable:
        cfg = product_watch.prefs(db, owner)
        ops_store.ensure(db, owner)
        product_watch.command(db, owner, "preferences", {**cfg, "chat": False}, None)
        ops_store.record(
            db, owner, "notification_preferences", {"name": "chat", "status": "off", "tool": "alerts"}
        )
        conv.say(
            "I stopped diary alerts in WhatsApp. You can still review them in Passports. "
            "Shipment messages and supplier permissions are unchanged.",
            "أوقفت تنبيهات السجل على واتساب. تبقى متاحة في الجوازات ولم تتغير رسائل الشحن أو أذونات المورّدين.",
            tool="alerts",
        )
        return True
    products, scope = _scope(db, owner, conv.key, target, None if stale else prior)
    if not products or (
        enable and (scope != "one" or _PREFIX.sub("", target).strip() != products[0]["sku"].casefold())
    ):
        conv.say(
            "Choose one saved SKU. Type “Stop monitoring” or “Resume monitoring” followed by its exact code. No setting changed.",
            "حدّد منتجًا محفوظًا. اكتب «أوقف متابعة» أو «استأنف متابعة» ثم رمزه الكامل. لم يتغير أي إعداد.",
            tool="alerts",
            read_only=True,
        )
        return True
    for product in products:
        product_watch.command(db, owner, "monitor", {"product": product["id"], "enabled": enable}, None)
        ops_store.record(
            db,
            owner,
            "notification_preferences",
            {"name": product["sku"], "tool": "monitor", "status": "on" if enable else "off"},
            subject=product["id"],
        )
    cfg = product_watch.prefs(db, owner)
    label = products[0]["sku"] if len(products) == 1 else str(len(products))
    if enable:
        en, ar = f"{label} · Monitoring enabled.", "تم تشغيل المتابعة · " + label + "."
        if not cfg["enabled"] or not cfg["chat"]:
            en += " Diary alerts are still off. Check preferences in Passports."
            ar += " تنبيهات السجل معطلة. راجع تفضيلات الجوازات."
    else:
        en = f"{label} · Monitoring paused. I stopped product alerts and closed renewal links. Saved evidence and other supplier permissions are unchanged."
        ar = f"{label} · أوقفت تنبيهات المنتج وأغلقت روابط التجديد. بقيت الأدلة المحفوظة وأذونات المورّدين الأخرى دون تغيير."
    # Owner may resume later. The next scan must include overdue checks.
    db.execute("UPDATE ob_workspace SET next_watch=0 WHERE owner=?", (owner,))
    conv.say(en, ar, tool="alerts", **({"passport_id": products[0]["id"]} if len(products) == 1 else {}))
    return True
