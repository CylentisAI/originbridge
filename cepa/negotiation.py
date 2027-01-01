"""Versioned commercial mandates on the existing case and conversation.

The agent can ask scoped questions, evaluate alternatives and schedule bounded
follow-ups. The only approval this module can apply is a conditional selection
for the existing human evidence check. It cannot order, pay, file or sign.
"""
from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timedelta
import json
import re
import secrets
import time

from cepa import agent_runtime as rt, business_clock, channel_store as store, paired
from cepa import negotiation_pending as pending
from cepa import negotiation_policy as policy, negotiation_store as ledger, negotiation_words as words
from cepa.case_store import _fetch, get_case, mutate, transaction, InvalidStateTransitionError, PermissionGateError
from cepa.channel_input import Incoming, opted_out
from cepa.negotiation_policy import TERMINAL
from cepa.negotiation_terms import courtesy_only, parse_reply, reconcile
from cepa.ops_store import bump, digest
from cepa.quotes import extract_terms
from cepa.schedules import DUBAI, as_of_today
from cepa.suppliers import is_sample, supplier_label

STAGES = {"draft", "active", "paused", "selected", "stale"}
START = {"AWAITING_OUTREACH_APPROVAL", "AWAITING_REPLAN_APPROVAL"}
AGENT_TOOL = "negotiation"
TIMER = "negotiation_tick"


def _stamp():
    return business_clock.now().isoformat(timespec="seconds")


def _record(spec, kind, *, sid=None, **facts):
    events = spec["events"]
    # Rate-limit repeated voluntary re-evaluations. Never make an opt-out,
    # contact withdrawal or delivery receipt conditional on free log space.
    if len(events) >= 720 and (kind == "courtesy" or kind == "compared" and facts.get("reason") == "requested"):
        raise ValueError("Start a fresh mandate to continue.")
    payload = {"seq": len(events) + 1, "kind": kind, "at": _stamp(), "sid": sid, **facts}
    payload["hash"] = digest([events[-1]["hash"] if events else "", payload])
    events.append(payload)


def _note(c, kind, reason, *, actor="Agent", state=None, **facts):
    spec = c["_negotiation"]
    rt._event(c, "NEGOTIATION_" + kind, state or c["state"], reason, actor=actor,
              facts={"mandate_id": spec["id"], "terms_hash": spec["terms_hash"],
                     "ledger": spec["events"][-1]["hash"], **facts})


def _fresh(c, spec):
    if policy.baseline(c) != spec["baseline"]:
        raise PermissionGateError("The shipment or its constraints changed. Review an amended mandate.")
    if policy.elapsed(c, spec["terms"], as_of_today()):
        raise PermissionGateError("This authority has expired or the remaining window is too short.")


def _routes(db, owner, c):
    """Only a signed exporter or a dual-confirmed private journal can send."""
    row = paired.sender(db, owner)
    if not row or business_clock.demo(owner):
        return {}
    spec = paired.Sandbox.configured()
    if not spec or not spec.exporter(row["address"]) or paired.owner_for(db, spec, row["address"]) != owner:
        return {}
    if not ((spec.mode == "sandbox" and c["channel"] == "whatsapp_sample")
            or (spec.mode == "exporter" and (c["channel"] == "whatsapp_directory"
                                            or row["linked"] and c["channel"] == "whatsapp_simulator")
                and c["original_shipment"]["sourcing_mode"] == "directory"
                and c["original_shipment"].get("scenario_kind") == "submitted")
            or (c["channel"] == "whatsapp_lab" and paired.local_inputs_enabled())):
        return {}
    routes = {}
    for sid in policy.candidates(c):
        value = paired.approved_route(db, sid, owner=owner)
        if value:
            routes[sid] = value
    return routes


def _inputs(db, owner, c):
    return {"day": as_of_today(), "local": business_clock.demo(owner), "paired": _routes(db, owner, c)}


def _records(owner, c, spec):
    from cepa import operations
    rows = {}
    for sid in spec["peers"]:
        observations = operations.supplier_record(owner, sid)
        activity = [r for r in observations if r["case_id"] != c["case_id"] and r["supplier_id"] == sid
                    and bool(r.get("demo")) == business_clock.demo(owner)]
        if activity:
            rows[sid] = {
                "observed": len(activity), "late": sum(r.get("late") is True for r in activity),
                "document_gaps": sum(r.get("documents_complete") is False for r in activity),
                "basis": "Prior documented supplier outcomes", "cases": [r["case_id"] for r in activity[:8]],
            }
    return rows


def _options(owner, c, spec, *, holds=None):
    from cepa.operations import margin_saved
    saved = margin_saved(owner, c["case_id"])
    rows = policy.assess(c, spec, day=as_of_today(), saved=saved, records=_records(owner, c, spec))
    return pending.hold_options(rows, pending.current(owner, c, spec) if holds is None else holds)


def assessment(owner, c, spec):
    """Reprice before displaying or consuming a choice, without updating the signed decision.

    A commercial assumption or another shipment's outcome can change without
    incrementing this case's revision. Never re-use the earlier approval gate.
    """
    # The digest describes assessed facts. A file in transit can only hold a
    # particular lot. It cannot change the approval for an unrelated supplier.
    rows = _options(owner, c, spec, holds=())
    held = pending.current(owner, c, spec)
    token = spec.get("choice_token")
    recheck = bool(token or rows) and digest([spec["terms_hash"], as_of_today().isoformat(), rows]) != token
    current = {**spec, "options": pending.hold_options(rows, held), "recheck": recheck}
    if recheck or held or any(pending.BLOCK in row["blocks"] for row in spec["options"]):
        current["preferred"] = next((o["option_id"] for o in current["options"] if o["eligible"]), None)
        current["summary"] = current["headline"] = words.recommendation(current)
    if held:
        current.update(pending.display(c, current, held))
    return current


def mentions(case, text):
    """Resolve supplier names and IDs without mistaking the English article 'a' for a bidder."""
    sellers = policy.candidates(case)
    aliases = {}
    for sid, seller in sellers.items():
        terms = [sid, seller["name"]]
        if not is_sample(sid) and len(sid.split("-")) > 1:
            terms.append(sid.split("-")[1])
        for phrase in terms:
            if len(phrase) >= 3:
                aliases.setdefault(phrase.casefold(), set()).add(sid)
    requested = set()
    for phrase, ids in aliases.items():
        if re.search(rf"(?<![\w-]){re.escape(phrase)}(?![\w-])", text, re.I):
            requested.update(ids)
    for sid in re.findall(r"(?<![\w-])AE-[A-Z0-9]+(?:-[A-Z0-9]+)+(?![\w-])", text, re.I):
        requested.add(sid.upper())
    # Read-only questions can name a fictional party by its displayed
    # position in Arabic. Contact and approvals still require exact IDs.
    from cepa.intent import normalize
    labels = dict(zip("ابجدهو", "ABCDEF"))
    for letter in re.findall(
            r"(?<!\w)[وف]?(?:(?:[بك]?ال|لل|[بلك])?مورد|(?:ال)?خيار|"
            r"اختر(?:ت|نا)?|اختار|(?:مشي(?:ت|نا)|اتفق(?:ت|نا)|تعاقد(?:ت|نا)) مع) ([ابجدهو])\b",
            normalize(text)):
        requested.add("AE-SAMPLE-" + labels[letter])
    for match in re.finditer(r"(?<![\w-])(?:و)?([a-z])(?![\w-])", text, re.I):
        before, after = text[:match.start(1)], text[match.end():]
        if match[1].lower() == "i" and not re.search(
                r"\b(?:supplier|seller|bidder|vendor|option|المورد|مورد|عرض|الخيار)\s*#?\s*$", before, re.I):
            continue
        if (re.search(r"\b(?:if|did|has|have|will|could|can|would|does)\s*$", before, re.I)
                and re.match(r"\s+(?:repl(?:y|ied)|respond(?:ed)?|declin(?:e|ed)|refus(?:e|ed)|"
                             r"offer(?:ed)?|deliver(?:ed)?|beat|match|quot(?:e|ed)|withdr(?:aws?|ew|awn)|"
                             r"disappears?|backs? out|drops? out|pulls? out|falls? through|still\b|"
                             r"cover|replace|take over|step in|supply|handle|do it|add|cost|charge|set (?:us|me) back)\b", after, re.I)):
            requested.add("AE-SAMPLE-" + match[1].upper())
            continue
        if (re.search(r"\b(?:supplier|bidder|seller|quote|offer|option|vendor|choose|pick|select|prefer|"
                      r"from|with|take|ask|chase|contact|approach|accept|recommend|beat|versus|than|against|about|"
                      r"(?:switch(?:ed|ing)?|mov(?:e|ing)|pivot(?:ing)?|chang(?:e|ing)|revert(?:ing)?)\s+to|"
                      r"and|without|و?المورّ?د|مورّ?د|عرض|العرض|الخيار|[أا]ختر(?:ت|نا)?|[أا]ختار|"
                      r"مع|من|بين|عن|بدون|انسحب|"
                      r"[a-z]\s*(?:or|and|vs\.?|أو|او|و|\+|&|,))\s*#?\s*$", before, re.I)
                or re.match(r"^\s*(?:or|and|vs\.?|أو|او|و|\+|&|,)\s*[a-z]\b", after, re.I)
                or re.match(r"^['’]s\s+(?:offer|bid|quote|price|terms)\b", after, re.I)):
            if match[1].lower() == "a" and re.match(r"\s+[a-z]", after, re.I):
                # "With a cap", "take a loss" and other noun phrases refer
                # to no bidder. Require a role label or a grammatical boundary.
                named = re.search(r"\b(?:supplier|seller|bidder|vendor|option|المورد|مورد|عرض|الخيار)\s*#?\s*$", before, re.I)
                boundary = re.match(
                    r"\s+(?:or|and|vs|versus|instead|if|now|today|only|again|at|unless|for|in|on|from|with|"
                    r"can|may|would|will|after|before|when|why|as|over|to|under|be|is|than|because|but)\b", after, re.I)
                if not named and not boundary:
                    continue
            requested.add("AE-SAMPLE-" + match[1].upper())
    return requested


def commercial_context(db, owner, case_id, text="", *, window=None):
    """Resolve an owner question to the current evaluated offers, never catalogue estimates.

    An active mandate with no matching or usable offer still has a context.
    Callers must show the reason and must never fall back to indicative costs.
    """
    c = _fetch(db, case_id, owner)
    if not active(c):
        return None
    spec = c["_negotiation"]
    asked = mentions(c, text)
    state = spec["status"]
    private = {key: spec["terms"][key] for key in ("max_extra_aed", "min_combined_aed", "min_exporter_delta_aed")}
    context = {"status": state, "requested": bool(asked), "selected": False, "option": None,
               "options": [], "reason": state, "asked": sorted(asked), "limits": private}
    if state in {"draft", "stale"}:
        return context
    try:
        _fresh(c, spec)
    except PermissionGateError:
        return {**context, "reason": "expired"}
    if window:
        # A read-only scenario may narrow the approved delivery day. It can
        # never extend a mandate or shorten the required declaration validity.
        m = spec["terms"]
        ceiling = min(m["max_extra_aed"], window.get("maximum", m["max_extra_aed"]))
        spec = {**spec, "terms": {**m, "deliver_by": min(m["deliver_by"], window["through"]),
                                  "max_extra_aed": ceiling}}
        c = {**c, "ship_by": max(c["ship_by"], window.get("ship_by") or c["ship_by"])}
        cutoff = policy.target_day(spec["terms"])
        context["through"] = cutoff.isoformat()
        context["supplier_days"] = max(0, (cutoff - as_of_today()).days)
        context["maximum"] = ceiling
    rows = _options(owner, c, spec)
    context["options"] = rows
    if asked:
        match = [row for row in rows if {lot["supplier_id"] for lot in row["lines"]} == asked]
        if len(asked) > 1 and (len(match) != 1 or re.search(r"\b(?:or|vs|versus|أو|او)\b", text, re.I)):
            return {**context, "reason": "ambiguous"}
        choice = match[0] if len(match) == 1 else None
        reason = "requested"
    elif spec.get("selected"):
        choice = next((row for row in rows if row["option_id"] == spec["selected"]), None)
        reason = "selected"
    else:
        choice = next((row for row in rows if row["eligible"]), None)
        reason = "preferred"
    if not choice:
        return {**context, "reason": "unavailable"}
    return {**context, "reason": reason if choice["eligible"] else "blocked", "option": choice,
            "selected": bool(spec["selected"] == choice["option_id"])}


def _assessment(owner, c, spec, reason):
    rows = _options(owner, c, spec, holds=())
    spec["options"] = pending.hold_options(rows, pending.current(owner, c, spec))
    spec["assessment_on"] = as_of_today().isoformat()
    spec["choice_token"] = digest([spec["terms_hash"], spec["assessment_on"], rows])
    best = next((o for o in spec["options"] if o["eligible"]), None)
    spec["preferred"] = best and best["option_id"]
    spec["summary"] = words.recommendation(spec)
    _record(spec, "compared", reason=reason, decision=spec["preferred"], fingerprint=spec["choice_token"],
            options=[{"id": o["option_id"], "eligible": o["eligible"], "blocks": o["blocks"],
                      "risks": o["risks"], "total_aed": o["total_aed"], "extra_aed": o["extra_aed"],
                      "slack_days": o["slack_days"], "conditional_origin": o.get("origin"),
                      "combined_aed": (o["margin"] or {}).get("combined_delta_aed",
                                                        (o["deal"] or {}).get("combined_net_aed"))}
                     for o in spec["options"]])


def _project(c):
    spec = c["_negotiation"]
    status = spec["status"]
    c["negotiation"] = {
        **{k: spec.get(k) for k in ("id", "edition", "status", "terms_hash", "preferred", "selected")},
        "local": spec["terms"]["channel"] == "local",
        "participants": list(spec["peers"]), "expires_on": spec["terms"]["expires_on"],
        "responses": sum(peer["reply_count"] for peer in spec["peers"].values()),
        "headline": spec.get("headline") or words.summary(spec),
    }
    if status in {"active", "paused", "draft", "stale"}:
        # Contact authority is not a supplier selection. The earlier single
        # candidate and draft are private history until this mandate closes.
        c.update(selected_supplier=None, selected_supplier_id=None, rfq=None, active_plan=None)
        c["next_action"] = c["negotiation"]["headline"]["en"]


def _bind(db, owner, key):
    """Keep the current exporter focus when another shipment receives a response."""
    row = db.execute("SELECT * FROM ob_dialog WHERE owner=?", (owner,)).fetchone()
    if not row:
        row = store.open_dialog(db, owner)
    if not store.run(db, owner, key):
        db.execute("INSERT INTO ob_runs(case_id,owner,exercise) VALUES(?,?,?)", (key, owner, "manual"))
    if not row["active"] and row["draft"] == "{}":
        store.set_focus(db, owner, key)


def _sync(db, owner, c):
    from cepa.channel import Conversation
    _bind(db, owner, c["case_id"])
    Conversation(db, owner, focus=c["case_id"]).drive(c)


def _cancel(db, owner, key, spec, sid=None):
    """Invalidate unsent messages without claiming already-accepted sends were recalled."""
    db.execute("""UPDATE ob_tasks SET state='retired' WHERE owner=? AND case_id=? AND state='ready'
                  AND (kind=? OR (kind='paired_send' AND json_extract(data,'$.mandate_id')=?
                  AND (? IS NULL OR json_extract(data,'$.sid')=?)))""",
               (owner, key, TIMER, spec["id"], sid, sid))
    for participant, peer in spec["peers"].items():
        if sid and sid != participant:
            continue
        peer["next_at"] = None
        for msg in peer["rounds"]:
            if msg["status"] == "queued":
                msg["status"] = "retired"


def _new(db, owner, c, terms):
    previous = c.get("_negotiation")
    if previous and previous["status"] in STAGES:
        if previous["status"] == "selected":
            raise InvalidStateTransitionError("Withdraw the selected option before changing the mandate.")
        _cancel(db, owner, c["case_id"], previous)
        _restore(c, previous, "Mandate replaced. Earlier permissions withdrawn.")
        previous["status"] = "superseded"
        _record(previous, "superseded")
    if c["state"] not in START and not (c["state"] == "ESCALATED" and c.get("_window_exhausted")):
        raise InvalidStateTransitionError("Start a mandate before approving a single supplier request.")
    env = _inputs(db, owner, c)
    m = policy.ready(c, terms, **env)
    if previous:
        ledger.retire(db, owner=owner, case_id=c["case_id"], scope_id=previous["id"])
        ledger.archive(db, owner, c, previous)
    metadata = ("selected_supplier", "selected_supplier_id", "rfq", "active_plan", "target_line_id",
                "attempted_supplier_ids", "approved_recipients", "latest_quote", "next_action", "state")
    spec = {
        "id": "NM-" + secrets.token_hex(8).upper(), "edition": previous["edition"] + 1 if previous else 1,
        "status": "draft", "terms": m, "created_at": _stamp(), "baseline": policy.baseline(c),
        "prior": {k: deepcopy(c[k]) for k in metadata}, "events": [], "options": [], "selected": None,
        "preferred": None, "choice_token": None,
        "route_keys": {sid: env["paired"][sid] for sid in m["approved"]} if m["channel"] == "paired" else {},
        "peers": {sid: {"state": "proposed", "rounds": [], "latest": None, "reply_count": 0,
                        "reminders": 0, "next_at": None} for sid in m["approved"]},
    }
    spec["opening"] = words.opening(c, m)
    spec["terms_hash"] = digest([spec["id"], spec["baseline"], m, spec["opening"], spec["route_keys"]])
    spec["headline"] = words.summary(spec)
    c["_negotiation"] = spec
    _record(spec, "proposed", terms_hash=spec["terms_hash"], approval="required")
    _note(c, "PROPOSED", "Review the proposed commercial limits and recipients. No request sent.", actor="Exporter")
    _project(c)


def _restore(c, spec, reason):
    """Unwind only the working proposal. Earlier quote and approval events remain."""
    rt._revert_proposal(c)
    previous = deepcopy(spec["prior"])
    state = previous.pop("state")
    c.update(previous)
    c["_review_changed"] = True
    _note(c, "CLOSED", reason, state=state, actor="Exporter", remaining_days=rt._remaining(c))


def _set_selected_supplier(c, spec, sid):
    seller = next((row for row in c["candidate_suppliers"] if row["supplier_id"] == sid), None)
    if not seller:
        raise PermissionGateError("The chosen supplier is not an eligible match.")
    rfq = {
        "draft_id": spec["id"] + "-" + sid, "line_id": c["target_line_id"],
        "status": {"draft": "APPROVED_UNSENT", "paired": "APPROVED_FOR_REQUEST", "local": "APPROVED_TEST_ONLY"}[spec["terms"]["channel"]],
        "supplier_name": seller["name"], "supplier_country": seller["country"], "supplier_zone": seller["zone_or_city"],
        "component_description": spec["terms"]["quality"], "subject_en": "Non-binding quote request",
        "subject_ar": "طلب عرض غير ملزم", "body_en": spec["opening"]["en"], "body_ar": spec["opening"]["ar"],
        "bound_bom_sha256": c["initial_verdict"]["bom_sha256"],
    }
    c.update(selected_supplier=deepcopy(seller), selected_supplier_id=sid, rfq=rfq)


def _send(db, owner, c, spec, sid, content, *, purpose, reasons=()):
    m = spec["terms"]
    peer = spec["peers"][sid]
    if (spec["status"] != "active" or peer.get("stopped") or peer["state"] in TERMINAL
            or len(peer["rounds"]) >= m["max_rounds"] or sid not in m["approved"]
            or ledger.stopped(db, c["case_id"], spec["id"], sid)
            or sid in set(m["excluded"]) | set(c.get("excluded_suppliers", []))):
        return False
    if peer["rounds"] and peer["rounds"][-1]["status"] in {
        "queued", "retry_wait", "failed", "uncertain", "held", "provider_paused", "retired"
    }:
        return False
    # A scoped supplier reply can prompt a clarification. A timer or a
    # competitor's offer alone cannot establish delivery to this supplier.
    if (m["channel"] == "paired" and peer["rounds"] and not policy.delivery_confirmed(peer)
            and peer.get("answered_through", 0) < len(peer["rounds"])):
        return False
    if sid in pending.participants(db, owner, c, spec):
        return False
    _fresh(c, spec)
    route = m["channel"]
    if route == "paired" and spec["route_keys"].get(sid) != _routes(db, owner, c).get(sid):
        peer.update(stopped=True, next_at=None, state="optout")
        _record(spec, "route_blocked", sid=sid)
        return False
    seq = len(peer["rounds"]) + 1
    msg = {"index": seq, "purpose": purpose, "reasons": list(reasons),
           "at": _stamp(), "en": content["en"], "ar": content["ar"],
           "status": {"local": "local", "draft": "draft", "paired": "queued"}[route]}
    msg["message_hash"] = digest([spec["id"], sid, msg])
    peer["rounds"].append(msg)
    peer["state"] = "awaiting"
    peer["next_at"] = None if route == "draft" else (
        business_clock.now() + timedelta(hours=m["followup_hours"])
    ).isoformat(timespec="seconds")
    if purpose == "reminder":
        peer["reminders"] += 1
    if route == "paired":
        data = {"purpose": "negotiation", "mandate_id": spec["id"], "sid": sid, "round": seq,
                "route": paired.route_digest(sid),
                "operator_grant": paired.operator_grant(db, owner),
                "message_hash": msg["message_hash"], "route_key": spec["route_keys"][sid]}
        store.enqueue(db, "paired_send", owner, c["case_id"], "neg:" + msg["message_hash"], data)
    _record(spec, "request", sid=sid, round=seq, purpose=purpose, reasons=list(reasons),
            status=msg["status"], message_hash=msg["message_hash"])
    return True


def _activate(db, owner, c, spec):
    _fresh(c, spec)
    env = _inputs(db, owner, c)
    m = policy.ready(c, spec["terms"], **env)
    if any(env["paired"].get(sid) != key for sid, key in spec["route_keys"].items()):
        raise PermissionGateError("The recipient consent or route changed. Review the request again.")
    initial = spec["status"] == "draft"
    spec.update(status="active", activated_at=_stamp())
    _record(spec, "authorised" if initial else "resumed", terms_hash=spec["terms_hash"], recipients=m["approved"])
    if initial:
        c["target_line_id"] = policy.component(c)["line_id"]
        c["approved_recipients"] = list(dict.fromkeys(c["approved_recipients"] + m["approved"]))
        c["attempted_supplier_ids"] = list(dict.fromkeys(c["attempted_supplier_ids"] + m["approved"]))
        _note(c, "AUTHORISED", "Exporter authorised these quotation requests only.", state="RFQ_STAGED",
              actor="Exporter", approved=m["approved"], expires=m["expires_on"])
        for sid in m["approved"]:
            if not _send(db, owner, c, spec, sid, spec["opening"], purpose="initial"):
                raise PermissionGateError("No current authority for this recipient.")
    else:
        for peer in spec["peers"].values():
            if peer["state"] == "awaiting" and m["channel"] != "draft":
                peer["next_at"] = (business_clock.now() + timedelta(hours=m["followup_hours"])).isoformat(timespec="seconds")
        _assessment(owner, c, spec, "resumed")
    labels = ", ".join(supplier_label(s) for s in m["approved"])
    action = {"local": ("Opened fictional supplier inboxes", "فُتحت صناديق الموردين التجريبية"),
              "draft": ("Prepared unsent drafts", "أعددت المسودات دون إرسال"),
              "paired": ("Queued approved WhatsApp requests", "أدرجت طلبات واتساب المصرح بها")} [m["channel"]]
    if initial:
        spec["headline"] = words.pair(f"{action[0]} · {labels}. No order. I’ll compare responses as they arrive.",
                                      f"{action[1]} · {labels}. لا شراء. سأقارن الردود فور وصولها.")
    else:
        spec["headline"] = spec["summary"]
    _note(c, "OPENED" if initial else "RESUMED", spec["headline"]["en"], state="WAITING_FOR_QUOTES")
    _project(c)



def _withdraw_choice(c, spec, reason):
    q = c["latest_quote"]
    if q.get("negotiated", {}).get("mandate_id") == spec["id"]:
        q.update(outcome="WITHDRAWN", outcome_note=reason)
        c["quotes"][q["index"]] = q
    rt._invalidate_answers(c)
    rt._revert_proposal(c)
    c["latest_quote"] = {}
    c["_review_changed"] = True
    spec.update(selected=None, status="active")
    _record(spec, "selection_withdrawn", reason=reason)
    _note(c, "SELECTION_WITHDRAWN", reason, state="WAITING_FOR_QUOTES")


def _end(db, owner, c, spec, reason):
    previous = spec["status"]
    _cancel(db, owner, c["case_id"], spec)
    ledger.retire(db, owner=owner, case_id=c["case_id"], scope_id=spec["id"])
    if spec.get("selected"):
        _withdraw_choice(c, spec, "The selected option is no longer authorised.")
    spec["status"] = reason
    _record(spec, reason, previous_status=previous)
    headline = {
        "expired": words.pair("Mandate expired. No further requests or selections.",
                              "انتهى التفويض. لا مزيد من الطلبات أو الاختيارات."),
        "revoked": words.pair("Mandate revoked. I cancelled pending requests and approvals.",
                              "أُلغي التفويض. ألغيت الطلبات والموافقات المعلقة."),
    }[reason]
    spec["headline"] = headline
    _restore(c, spec, headline["en"])
    _project(c)


def _restrict(db, owner, c, spec):
    """Stop the entire round on narrower or uncertain contact permission.

    Neither a role-specific opt-out nor an exclusion should be interpreted as
    permission to spend, select or approach anyone else. Preserve the evidence
    as history and require a new mandate with a separate approval.
    """
    _cancel(db, owner, c["case_id"], spec)
    ledger.retire(db, owner=owner, case_id=c["case_id"], scope_id=spec["id"])
    if spec.get("selected"):
        _withdraw_choice(c, spec, "Supplier contact or selection authority changed.")
    c["approved_recipients"] = list(spec["prior"]["approved_recipients"])
    message = words.pair(
        "I stopped all supplier contact for this shipment. Pending requests and approvals are cancelled. "
        "Already delivered messages cannot be recalled. Use “Amend mandate” with the permitted suppliers "
        "and limits, then review and approve it before any new contact.",
        "أوقفت التواصل مع جميع موردي هذه الشحنة وألغيت الطلبات والموافقات المعلقة. "
        "لا يمكن سحب الرسائل التي وصلت. استخدم «عدل التفويض» وحدد الموردين المسموح بهم والحدود ثم راجع ووافق قبل أي تواصل جديد.")
    spec.update(status="stale", preferred=None, choice_token=None, headline=message, summary=message)
    _record(spec, "restricted", next="new_mandate")
    _note(c, "RESTRICTED", message["en"], actor="Exporter")
    _project(c)


def _respond(db, owner, c, spec, sid):
    """Select a bounded next action based on all currently observed alternatives."""
    peer = spec["peers"][sid]
    m = spec["terms"]
    options = spec["options"]
    # A reply can complete someone else's split or remove the last viable
    # combination. Current feasibility, not the order of arrival, decides
    # which peers still need a reminder.
    viable = [o for o in options if o["eligible"]]
    covered = {line["supplier_id"] for item in viable for line in item["lines"]}
    for other_id, alternate in spec["peers"].items():
        if other_id == sid or alternate.get("stopped") or alternate["state"] in TERMINAL:
            continue
        if other_id in covered:
            alternate.update(state="ready", next_at=None)
        elif alternate["state"] == "ready":
            alternate.update(state="review", next_at=None)
    row = next(row for row in options if len(row["lines"]) == 1 and row["lines"][0]["supplier_id"] == sid)
    blocks = set(row["blocks"])
    if pending.BLOCK in blocks:
        peer.update(state="review", next_at=None)
        return
    if blocks & TERMINAL:
        peer.update(state=next(s for s in row["blocks"] if s in TERMINAL), next_at=None)
        return
    # An exact split can satisfy the shipment even though each participant is short.
    def uses_peer(option):
        return any(lot["supplier_id"] == sid for lot in option["lines"])

    eligible = [o for o in viable if uses_peer(o)]
    if eligible:
        peer.update(state="ready", next_at=None)
        # Preserve viable options while asking for a stronger, written basis.
        blocks = set(eligible[0]["risks"]) & {"thin_window", "claim_only", "no_validity"}
        if (viable[0]["total_aed"] < eligible[0]["total_aed"] and m["allow_price"]
                and not any("price" in msg["reasons"] for msg in peer["rounds"])):
            blocks.add("competitive")
        if m["allow_price"] and uses_peer(viable[0]):
            # A new, cheaper option can justify asking an earlier viable
            # bidder for one improvement. Never disclose the rival, the
            # rival's terms, the budget or a proposed acceptance price.
            challenged = set()
            for alternative in viable[1:]:
                if alternative["total_aed"] <= viable[0]["total_aed"] or len(alternative["lines"]) != 1:
                    continue
                contender = alternative["lines"][0]["supplier_id"]
                if contender in challenged or any(row["supplier_id"] == contender for row in viable[0]["lines"]):
                    continue
                candidate = spec["peers"][contender]
                if (candidate["state"] != "ready" or not candidate["rounds"]
                        or len(candidate["rounds"]) != candidate.get("answered_through")
                        or any("price" in msg["reasons"] for msg in candidate["rounds"])):
                    continue
                question = words.counter(c, m, ["competitive"], as_of_today())
                if question and _send(db, owner, c, spec, contender, question,
                                      purpose="improve", reasons=question["reasons"]):
                    candidate.update(state="ready", next_at=None)
                    challenged.add(contender)
    if not eligible:
        peer.update(state="review", next_at=None)
    if (not eligible and row["total_aed"] and any(row["total_aed"] > o["total_aed"] for o in viable)
            and m["allow_price"] and not any("price" in msg["reasons"] for msg in peer["rounds"])):
        blocks.add("competitive")
    # An incomplete lot prompts an independent, exact quote for the balance.
    if (m["allow_split"] and 0 < row["quantity"] < m["quantity"] and not eligible
            and not blocks & {"document_conflict", "quantity_conflict", "quantity_unit", "spec", "origin_conflict"}):
        remainder = m["quantity"] - row["quantity"]
        for alternate, other in spec["peers"].items():
            if alternate == sid or other["state"] in TERMINAL or other.get("latest") or len(other["rounds"]) >= m["max_rounds"]:
                continue
            if any(r.get("remainder") == remainder for r in other["rounds"]):
                continue
            question = words.counter(c, m, [], as_of_today(), remaining=remainder)
            if question and _send(db, owner, c, spec, alternate, question, purpose="balance", reasons=["quantity"]):
                other["rounds"][-1]["remainder"] = remainder
                break
    if not blocks:
        return
    observed=peer.get("latest") or {}
    ask = words.counter(c, m, blocks, as_of_today(), topic=observed.get("question_topic"),
                        conflicts=observed.get("scope_conflicts",()))
    if ask:
        prior = peer["rounds"][-1] if peer["rounds"] else {}
        if len(peer["rounds"]) >= m["max_rounds"]:
            if not eligible:
                peer["state"] = "rounds"
            return
        if prior.get("en") == ask["en"] and prior.get("purpose") == "clarify":
            # Do not loop on identical, already answered questions.
            if not eligible:
                peer["state"] = "review"
            return
        sent = _send(db, owner, c, spec, sid, ask, purpose="clarify", reasons=ask["reasons"])
        if sent and eligible:
            peer.update(state="ready", next_at=None)


def _announce(spec, sid):
    peer = spec["peers"][sid]
    state = peer["state"]
    label = supplier_label(sid)
    current = next(o for o in spec["options"] if len(o["lines"]) == 1 and o["lines"][0]["supplier_id"] == sid)
    flags = current["blocks"][:2] if not current["eligible"] else []
    reason = [words.LABELS.get(flag) for flag in flags if flag in words.LABELS]
    from cepa.evidence_scope import explanation
    if found:=explanation((peer.get("latest") or {}).get("scope_conflicts",())):
        reason=[found]
    if state not in flags and state in words.LABELS and state != "awaiting":
        reason.append(words.LABELS[state])
    if state == "awaiting":
        route = spec["terms"]["channel"]
        action = {
            "draft": ("I drafted a clarification.", "أعددت مسودة استيضاح."),
            "local": ("I asked for clarification on the local phone.", "طلبت التوضيح عبر الهاتف المحلي."),
            "paired": ("I queued a clarification.", "أدرجت طلب توضيح."),
        }[route]
        reason.append(action)
    prefix = f"{label} · {len(peer['rounds'])}/{spec['terms']['max_rounds']}"
    spec["summary"] = words.recommendation(spec)
    spec["headline"] = words.pair(*(f"{prefix} · " + " ".join(r[i] for r in reason) + "\n" + spec["summary"][lang]
                                      for i, lang in enumerate(("en", "ar"))))


def _validate_actor(db, owner, c, spec, sid, channel, mandate_id, *, stop=False):
    if (not spec or spec["id"] != mandate_id or spec["status"] not in {"active", "selected", "paused"}
            or sid not in spec["peers"] or channel != spec["terms"]["channel"] or spec["peers"][sid].get("stopped")
            or c.get("seal_hash") or c.get("correction")):
        raise PermissionGateError("This reply has no open request.")
    if channel == "local" and not (business_clock.demo(owner) and is_sample(sid)):
        raise PermissionGateError("No local supplier routes are available.")
    if not stop:
        _fresh(c, spec)
        if spec["peers"][sid].get("intake_hold"):
            raise PermissionGateError("Evidence intake is on hold for this supplier. Start a fresh assessment.")
        if spec["status"] == "paused" or ledger.stopped(db, c["case_id"], mandate_id, sid):
            raise PermissionGateError("This request is no longer accepting replies.")
        if channel == "paired" and _routes(db, owner, c).get(sid) != spec["route_keys"][sid]:
            raise PermissionGateError("The recipient or consent changed.")


def _offer_event(db, owner, c, spec, sid, event, channel, *, prepared=None, stop=False, mandate_id):
    _validate_actor(db, owner, c, spec, sid, channel, mandate_id, stop=stop)
    peer = spec["peers"][sid]
    option = next((o for o in spec["options"] if o["option_id"] == spec["selected"]), None)
    chosen = option and any(lot["supplier_id"] == sid for lot in option["lines"])
    prior = peer["latest"]
    parsed = None
    if stop:
        _cancel(db, owner, c["case_id"], spec, sid)
        ledger.retire(db, owner=owner, case_id=c["case_id"], scope_id=spec["id"], sid=sid)
        peer.update(state="optout", stopped=True, next_at=None)
        _record(spec, "optout", sid=sid)
    elif channel in {"paired", "local"} and courtesy_only(event):
        # A private receipt, not a quote or an acknowledgement of any
        # commercial term. Do not spend an evidence slot, reset the clock,
        # notify other parties, invalidate a choice or refresh its authority.
        last = next((line for line in reversed(spec["events"]) if line["sid"] == sid), {})
        if last.get("kind") != "courtesy" or last["text"] != event.text:
            _record(spec, "courtesy", sid=sid, text=event.text)
            bump(db, owner)
        return False
    else:
        from cepa.evidence_scope import for_case
        binding=for_case(c,sid,db=db,owner=owner)
        # Rebind after out-of-lock extraction. A concurrent new SKU or
        # other scope change must not let a contrary reply through.
        if prepared and prepared.get("_scope")==binding.fingerprint():
            parsed=dict(prepared)
        else:
            parsed=parse_reply(event,day=as_of_today(),mandate=spec["terms"],
                               case_id=c["case_id"],sid=sid,line_id=c["target_line_id"],binding=binding)
        parsed.pop("_scope",None)
        if parsed.get("received_on") != as_of_today().isoformat() or parsed["supplier_id"] != sid:
            raise PermissionGateError("Supplier or business date changed during intake.")
        parsed = {**parsed, "received_at": _stamp()}
        if prior and all(prior.get(k) == parsed.get(k) for k in ("sha256", "source", "cover_sha256")):
            return False
        # A valid in-scope change cannot leave the earlier offer usable
        # merely because its new source would exceed a retention limit.
        hold = "revision_limit" if peer["reply_count"] >= 24 else None
        if not hold:
            try:
                if not ledger.save_evidence(db, owner, c, spec, event, parsed):
                    return False
            except ledger.IntakeLimit:
                hold = "evidence_limit"
        _cancel(db, owner, c["case_id"], spec, sid)
        if hold:
            peer.update(state="intake_limit", intake_hold=hold, next_at=None)
            _record(spec, "intake_limit", sid=sid, source=parsed["source"], reason=hold, retained=False,
                    sha256=parsed["sha256"], cover=parsed.get("cover_sha256"), previous=prior and prior["sha256"])
        else:
            # The newly authenticated source is first in this supplier's
            # ledger. Use every earlier observation, including pre-restart
            # replies, without mixing counterparties, cases or amendments.
            history = [r["observed"] for r in ledger.sources(db, owner, c["case_id"], spec["id"])
                       if r["supplier"] == sid][1:] if prior else ()
            revised = reconcile(prior, parsed, history=history)
            peer.update(latest=revised, reply_count=peer["reply_count"] + 1, state="received", next_at=None,
                        answered_through=len(peer["rounds"]))
            _record(spec, "reply", sid=sid, source=parsed["source"], sha256=parsed["sha256"],
                    cover=parsed.get("cover_sha256"), issues=revised["issues"], previous=prior and prior["sha256"],
                    local_question_topic=parsed.get("question_topic"))
    if chosen:
        _withdraw_choice(c, spec, "A selected supplier changed their response. Review the revised options.")
    reason = "supplier_optout" if stop else "intake_limit" if peer.get("intake_hold") else "supplier_reply"
    _assessment(owner, c, spec, reason)
    if spec["status"] == "active" and peer["latest"]:
        _respond(db, owner, c, spec, sid)
    if stop:
        spec["headline"] = words.pair(*words.LABELS["optout"])
    elif peer.get("intake_hold"):
        spec["headline"] = words.pair(*(f"{supplier_label(sid)} · {message}\n{spec['summary'][lang]}"
                                         for lang, message in zip(("en", "ar"), words.LABELS["intake_limit"])))
    else:
        _announce(spec, sid)
    if chosen:
        head = spec["headline"]
        spec["headline"] = words.pair("Prior selection cancelled. " + head["en"], "ألغيت الاختيار السابق. " + head["ar"])
    _note(c, "OPT_OUT" if stop else "RESPONSE", spec["headline"]["en"][:550], actor=supplier_label(sid),
          supplier_id=sid, sha256=parsed and parsed["sha256"], selected_cancelled=bool(chosen),
          recommendation=spec["preferred"], assessment=spec["choice_token"])
    _project(c)
    return True


def receive_offer(*, owner, case_id, supplier_id, mandate_id, channel, event, prepared=None, stop=False):
    """Trusted adapters only. Never accept owner or channel from a supplier request."""
    with business_clock.scope(owner), transaction(write=True) as db:
        changed = False

        def apply(c):
            nonlocal changed
            changed = _offer_event(db, owner, c, c.get("_negotiation"), supplier_id, event, channel,
                                   prepared=prepared, stop=stop, mandate_id=mandate_id)

        current = mutate(case_id, owner, apply)
        if changed:
            _sync(db, owner, current)
        return current


def _choose(db, owner, c, spec, payload):
    _fresh(c, spec)
    if spec["status"] != "active" or payload.get("confirmed") is not True:
        raise PermissionGateError("Review and select an active option for evidence checks only.")
    if len(c["quotes"]) >= 14:
        raise ValueError("Too many approved revisions. Start another review.")
    token = payload.get("choice_token")
    current = assessment(owner, c, spec)
    if not token or token != spec.get("choice_token") or current["recheck"]:
        raise PermissionGateError("The options or assumptions changed. Reassess before choosing.")
    choice = next((o for o in current["options"] if o["option_id"] == payload.get("option_id") and o["eligible"]), None)
    if not choice:
        if any(o["option_id"] == payload.get("option_id") and pending.BLOCK in o["blocks"] for o in current["options"]):
            raise PermissionGateError(current["headline"]["en"])
        raise PermissionGateError("This offer does not meet the mandate.")
    lines = choice["lines"]
    m = spec["terms"]
    if any(ledger.stopped(db, c["case_id"], spec["id"], lot["supplier_id"]) for lot in lines):
        raise PermissionGateError("A selected supplier has opted out.")
    if m["channel"] == "paired":
        routes = _routes(db, owner, c)
        if any(routes.get(lot["supplier_id"]) != spec["route_keys"][lot["supplier_id"]] for lot in lines):
            raise PermissionGateError("Selected recipient consent changed.")
    _cancel(db, owner, c["case_id"], spec)
    _set_selected_supplier(c, spec, lines[0]["supplier_id"])
    c["active_plan"] = c["initial_verdict"]["swap_plans"][0]
    c["selected_supplier"]["name"] = " + ".join(choice["names"])
    ids = [lot["supplier_id"] for lot in lines]
    until = [lot["quote_until"] for lot in lines if lot.get("quote_until")]
    record = {
        "mandate_id": spec["id"], "option_id": choice["option_id"], "terms_hash": spec["terms_hash"],
        "margin_fingerprint": digest(choice.get("margin")),
        "choice_token": token, "quantity": m["quantity"], "unit": m["unit"], "lines": deepcopy(lines),
        "extra_aed": choice["extra_aed"], "one_off_aed": choice["one_off_aed"], "quality": m["quality"],
        "simulated": m["channel"] == "local", "approved_at": _stamp(),
        "limits": {k: m[k] for k in ("max_extra_aed", "min_combined_aed", "deliver_by", "minimum_slack_days",
                                       "max_expedite_aed", "max_tooling_aed", "max_moq", "expires_on")},
    }
    proof = digest(record)
    q = {**extract_terms(""), "quoted_price_aed": choice["total_aed"], "lead_time_days": choice["lead_time_days"],
         "origin_declaration_attached": True, "origin_denied": False,
         "origin_declaration_valid_until": min(lot["declaration_until"] for lot in lines),
         "quote_valid_until": min(until) if until else None, "supplier_id": ids[0], "supplier_ids": ids,
         "index": len(c["quotes"]), "source": "negotiated", "filename": "Approved negotiation evidence",
         "evidence_review": None, "sha256": proof, "received_at": rt.utc_now(), "negotiated": record,
         "line_refs": [c["target_line_id"].upper()], "case_refs": [c["case_id"]], "supplier_refs": ids,
         "hold_reasons": [], "input_url": None,
         "evidence_spans": [{"field": "offer_sha256", "text": lot["sha256"]} for lot in lines]}
    c["quotes"].append(q)
    c["latest_quote"] = q
    spec.update(status="selected", selected=choice["option_id"], selected_quote=proof)
    _record(spec, "selected", option=spec["selected"], approval="review_only", quote_sha256=proof,
            evidence=[lot["sha256"] for lot in lines], decision=token)
    _note(c, "SELECTED", "Exporter selected a conditional sourcing option for evidence review. No order.",
          actor="Exporter", option_id=spec["selected"], supplier_ids=ids, quote_sha256=proof)
    rt._event(c, "QUOTE_RECEIVED", "QUOTE_RECEIVED", "Combined negotiated evidence" if len(lines) > 1 else
              "Negotiated evidence", actor=c["selected_supplier"]["name"],
              facts={"source": q["source"], "sha256": proof, "supplier_id": ids[0], "supplier_ids": ids})
    rt._event(c, "RECHECK_TERMS", "REVALIDATING", "Recheck negotiated terms and require a human declaration inspection.",
              facts={"lead_time_days": q["lead_time_days"], "available_days": rt._remaining(c), "flags": []})
    _project(c)
    rt._evaluate_reply(c)
    if c["state"] != "AWAITING_EVIDENCE":
        raise InvalidStateTransitionError("This offer can no longer enter evidence review.")
    spec["headline"] = words.pair("Selected for evidence review. Check every declaration and quantity.",
                                  "اختير العرض لمراجعة الإثبات. افحص كل إقرار وكمية.")
    _project(c)



def validate_selection(c, owner):
    """Defence in depth for every route to evidence confirmation and sealing."""
    q = c["latest_quote"]
    data = q.get("negotiated")
    if not data:
        return
    spec = c.get("_negotiation") or {}
    if (spec.get("status") not in {"selected", "sealed"} or spec.get("id") != data["mandate_id"]
            or spec["selected"] != data["option_id"] or spec["selected_quote"] != q["sha256"]
            or spec["terms_hash"] != data["terms_hash"] or digest(data) != q["sha256"]):
        raise PermissionGateError("Selection or evidence changed. Review the current offer.")
    m = spec["terms"]
    pending.check_selection(owner, c, spec)
    if spec["status"] == "selected" and policy.elapsed(c, m, as_of_today()):
        raise PermissionGateError("The mandate or delivery window has expired.")
    if spec["status"] == "selected":
        # Keep an offer bound to the reviewed facts. Document additions are
        # rechecked by the canonical evidence workflow, not silently ignored.
        option = next((o for o in _options(owner, c, spec) if o["option_id"] == data["option_id"]), None)
        if not option or not option["eligible"] or option["total_aed"] != q["quoted_price_aed"]:
            raise PermissionGateError("The offer no longer meets the mandate.")
        if option["lead_time_days"] != q["lead_time_days"]:
            raise PermissionGateError("The absolute delivery date requires an updated review.")
        if digest(option.get("margin")) != data.get("margin_fingerprint"):
            raise PermissionGateError("Saved commercial assumptions changed. Review the option again.")
        with transaction() as db:
            if any(ledger.stopped(db, c["case_id"], spec["id"], lot["supplier_id"]) for lot in data["lines"]):
                raise PermissionGateError("A selected supplier has opted out.")
        if m["channel"] == "paired":
            with transaction() as db:
                routes = _routes(db, owner, c)
            if any(routes.get(row["supplier_id"]) != spec["route_keys"][row["supplier_id"]] for row in data["lines"]):
                raise PermissionGateError("The supplier consent changed.")


def review_selection(c, *, quote_sha256, references):
    q = c["latest_quote"]
    record = q.get("negotiated")
    if not record:
        return
    lines = record["lines"]
    if len(lines) == 1 and not references:
        return
    if not isinstance(references, dict) or set(references) != {r["supplier_id"] for r in lines}:
        raise PermissionGateError("Inspect and cite every supplier declaration for this split.")
    for row in lines:
        details = references[row["supplier_id"]]
        if (not isinstance(details, dict) or details.get("checked") is not True
                or not isinstance(details.get("reference"), str) or not 3 <= len(details["reference"].strip()) <= 140
                or details.get("sha256") != row["sha256"] or details.get("expires") != row["declaration_until"]
                or details.get("quantity") != row["quantity"] or isinstance(details.get("quantity"), bool)):
            raise PermissionGateError("Check the exact source, quantity and validity for every lot.")
    q["lot_checks"] = {r["supplier_id"]: {**{k: references[r["supplier_id"]][k]
                                           for k in ("reference", "sha256", "expires", "quantity")},
                                         "quote_sha256": quote_sha256} for r in lines}


def record_inspection(c):
    """Keep the case, exporter desk and agent summary on the same review stage."""
    q = c["latest_quote"]
    if not q.get("negotiated"):
        return
    spec = c["_negotiation"]
    _record(spec, "inspected", quote_sha256=q["sha256"], checks=digest(
        [q["evidence_review"], q.get("lot_checks")]), stage=c["state"])
    spec["headline"] = words.pair(
        "Exporter inspection recorded. Continue the shipment review. A seal still requires a separate decision.",
        "سُجل فحص المصدّر. تابع مراجعة الشحنة. لا يزال الختم يتطلب قراراً منفصلاً.",
    )
    _project(c)


def mark_sealed(c, owner):
    """Freeze supplier contact and preserve the approved evidence identity."""
    if not c["latest_quote"].get("negotiated"):
        return
    spec = c["_negotiation"]
    pending.check_selection(owner, c, spec)
    spec["status"] = "sealed"
    spec["headline"] = words.pair("Review copy sealed. No purchase or filing.",
                                  "خُتمت نسخة المراجعة. لا شراء أو تقديم.")
    with transaction(write=True) as db:
        _cancel(db, owner, c["case_id"], spec)
        ledger.retire(db, owner=owner, case_id=c["case_id"], scope_id=spec["id"])
    _record(spec, "sealed", edition=c["version"], evidence=c["latest_quote"]["sha256"])
    _project(c)


def active(c):
    return (c.get("negotiation") or {}).get("status") in STAGES


def require_classic(c):
    if active(c):
        raise PermissionGateError("Review or revoke the negotiation mandate before using a single request.")


def external_edit(c, *, owner):
    """Retire authority before an outside change, not after an obsolete send."""
    if not active(c):
        return
    spec = c["_negotiation"]
    with transaction(write=True) as db:
        _end(db, owner, c, spec, "revoked")


def _guard(c, payload):
    spec = c.get("_negotiation")
    if (not spec or payload.get("mandate_id") != spec["id"]
            or not isinstance(payload.get("terms_hash"), str) or payload["terms_hash"] != spec["terms_hash"]):
        raise PermissionGateError("Review this exact mandate first.")
    return spec


def _pair_signature(sid, m, c, scope_id):
    return digest([m, sid, c["case_id"], c["version"], scope_id])


def review_handset(*, owner, case_id, supplier_id, prompt_en, prompt_ar, request_id):
    """A targeted local response route for an explicitly authorised reviewer question."""
    if (not re.fullmatch(r"[A-Z0-9]{20}", request_id)
            or not all(isinstance(x, str) and 1 <= len(x) <= 1000 for x in (prompt_en, prompt_ar))):
        raise ValueError("Invalid evidence request.")
    with transaction(write=True) as db:
        c = get_case(case_id, owner=owner)
        if (c["original_shipment"].get("sourcing_mode") != "exercise"
                or not is_sample(supplier_id) or supplier_id not in c["approved_recipients"]):
            raise PermissionGateError("Only authorised fictional suppliers are available.")
        prompt = {"en": prompt_en, "ar": prompt_ar, "version": c["version"]}
        return ledger.grant(db, owner=owner, case_id=case_id, sid=supplier_id, purpose="review",
                            scope_id=request_id, prompt=prompt)


def retire_handset(*, owner, case_id, request_id):
    with transaction(write=True) as db:
        ledger.retire(db, owner=owner, case_id=case_id, scope_id=request_id)


def _handset(db, owner, c, spec, sid):
    if spec["status"] not in {"active", "selected"}:
        raise PermissionGateError("Start or resume the mandate before opening a handset.")
    _validate_actor(db, owner, c, spec, sid, "local", spec["id"])
    if not spec["peers"][sid]["rounds"]:
        raise PermissionGateError("The approved supplier request has not been issued.")
    return {**ledger.grant(db, owner=owner, case_id=c["case_id"], sid=sid, purpose="offer", scope_id=spec["id"]),
            "_sensitive": True}


def _view(db, owner, c):
    env = _inputs(db, owner, c)
    sellers = policy.candidates(c)
    spec = c.get("_negotiation")
    answer = {
        "eligible": bool(sellers and c["doc_audit"]["planning_allowed"] and not c.get("correction")
                         and (c["state"] in START or active(c) or c["state"] == "ESCALATED" and c.get("_window_exhausted"))),
        "mandate": None, "defaults": policy.defaults(c, **env), "local": env["local"],
        "today": env["day"].isoformat(), "clock": _stamp(),
        "component": policy.component(c) if sellers else None, "labels": words.LABELS, "suppliers": [
            {**{k: s[k] for k in ("name", "supplier_id", "zone_or_city", "estimated_lead_time_days", "country")},
             "declined": sid in c.get("excluded_suppliers", []), "simulated": is_sample(sid), "paired": sid in env["paired"]}
            for sid, s in sellers.items()],
    }
    if spec:
        data = {k: v for k, v in spec.items() if k not in {"route_keys", "prior"}}
        data["expired"] = policy.elapsed(c, spec["terms"], env["day"])
        if (env["local"] and spec["terms"]["channel"] == "local"
                and spec["status"] in {"active", "selected"} and not data["expired"]):
            data["link_ids"] = ledger.open_links(db, owner=owner, case_id=c["case_id"], scope_id=spec["id"])
        data["summary"] = spec.get("summary") or words.summary(spec)
        data["evidence"] = ledger.sources(db, owner, c["case_id"], spec["id"])
        data["commercial_review"] = {sid: words.commercial_review(peer) for sid, peer in spec["peers"].items()}
        data["history"] = ledger.history(db, owner, c["case_id"])
        data["recheck"] = False
        if spec["status"] in {"active", "selected", "paused"}:
            # Recalculate from the private mandate, then expose only reviewed fields.
            current = assessment(owner, c, spec)
            if spec["status"] == "active" or current.get("pending_suppliers"):
                data.update({key: current[key] for key in (
                    "recheck", "options", "preferred", "summary", "headline", "pending_suppliers",
                    "selection_held") if key in current})
        answer["mandate"] = data
    return answer


def view(tab, *, owner, case, passports, day):
    if tab != "negotiate" or not owner:
        raise PermissionError("Private exporter session required.")
    if not case:
        return {"eligible": False, "mandate": None, "defaults": {}, "suppliers": []}
    with business_clock.scope(owner), transaction() as db:
        return _view(db, owner, _fetch(db, case["case_id"], owner))


def command(tab, action, payload, *, owner, case, passports, day):
    if tab != "negotiate" or not owner or not case or not isinstance(payload, dict):
        raise PermissionError("Private exporter case required.")
    key = case["case_id"]
    with business_clock.scope(owner), transaction(write=True) as db:
        original = _fetch(db, key, owner)
        if case.get("revision") != len(original["events"]):
            raise InvalidStateTransitionError("Reopen the latest case before confirming a decision.")
        run = store.run(db, owner, key)
        if run and run["paused"] and action not in {"restrict", "revoke"}:
            raise InvalidStateTransitionError("Resume the shipment before editing its mandate.")
        if action in {"handset", "close_handsets", "attest"}:
            spec = _guard(original, payload)
            if action == "handset":
                return _handset(db, owner, original, spec, payload.get("supplier_id"))
            if action == "close_handsets":
                ledger.retire(db, owner=owner, case_id=key, scope_id=spec["id"])
                return {"closed": True}
            if spec["status"] != "selected" or payload.get("confirmed") is not True or payload.get("fit_checked") is not True:
                raise PermissionGateError("Check the signed declaration, exact quantities and specification.")
            q = original["latest_quote"]
            if payload.get("quote_sha256") != q["sha256"] or not isinstance(payload.get("reference"), str):
                raise PermissionGateError("Inspect this exact quote first.")
            updated = rt.confirm_evidence(key, owner=owner, revision=case["revision"], quote_sha256=q["sha256"],
                                          reference=payload["reference"], valid_until=payload.get("valid_until"),
                                          checked=True, fit_checked=True, references=payload.get("references"))
            _sync(db, owner, updated)
            return {"ok": True, "state": updated["state"], "revision": updated["revision"]}

        def apply(c):
            if action in {"propose", "amend"}:
                before = c.get("_negotiation")
                if before and before["status"] in STAGES:
                    _guard(c, payload)
                    if action != "amend" or payload.get("replace") is not True:
                        raise PermissionGateError("Explicitly replace the previous mandate first.")
                if not isinstance(payload.get("terms"), dict):
                    raise ValueError("Review the commercial terms before proceeding.")
                _new(db, owner, c, payload["terms"])
                return
            spec = _guard(c, payload)
            status = spec["status"]
            if status not in STAGES or c.get("seal_hash"):
                raise InvalidStateTransitionError("This mandate is closed.")
            if action in {"activate", "resume"}:
                expected = "draft" if action == "activate" else "paused"
                if status != expected or payload.get("confirmed") is not True:
                    raise PermissionGateError("Confirm the exact current mandate.")
                _activate(db, owner, c, spec)
            elif action == "pause" and status == "active":
                _cancel(db, owner, key, spec)
                spec["status"] = "paused"
                spec["headline"] = words.pair("Paused. No further requests or approvals until authorised again.",
                                              "متوقف. لا طلبات أو موافقات إضافية حتى تجديد الإذن.")
                _record(spec, "paused")
                _note(c, "PAUSED", spec["headline"]["en"], actor="Exporter")
                _project(c)
            elif action == "choose":
                _choose(db, owner, c, spec, payload)
            elif action == "reassess" and status in {"active", "selected"}:
                if status == "selected":
                    if payload.get("confirmed") is not True:
                        raise PermissionGateError("Confirm withdrawal of the current selection before restarting comparison.")
                    _withdraw_choice(c, spec, "Exporter withdrew their selection for comparison.")
                _fresh(c, spec)
                _assessment(owner, c, spec, "requested")
                spec["headline"] = spec["summary"]
                _note(c, "COMPARED", spec["headline"]["en"][:550])
                _project(c)
            elif action == "forward" and spec["terms"]["channel"] == "draft":
                raw = payload.get("text")
                if not isinstance(raw, str) or not raw.strip() or len(raw) > 5000:
                    raise ValueError("Provide one attributed supplier response.")
                event = Incoming(mid=secrets.token_hex(16), text=raw).validate()
                _offer_event(db, owner, c, spec, payload.get("supplier_id"), event, "draft",
                             stop=opted_out(event.body), mandate_id=spec["id"])
            else:
                raise InvalidStateTransitionError("This action is unavailable for the current mandate.")

        if action in {"restrict", "revoke"}:
            from cepa.case_store import withdraw_mandate
            current = withdraw_mandate(key, owner, revision=case["revision"], action=action,
                                       mandate_id=payload.get("mandate_id"), terms_hash=payload.get("terms_hash"))
        else:
            current = mutate(key, owner, apply)
        _sync(db, owner, current)
        return {"ok": True, "state": current["state"], "revision": current["revision"],
                "mandate_id": current["negotiation"]["id"]}



def next_timer(db, owner, c):
    """A wall-clock queue wake-up with a separately recorded business deadline."""
    if not active(c) or c["negotiation"]["status"] == "stale":
        return None
    spec = _fetch(db, c["case_id"], owner)["_negotiation"]
    now = business_clock.now(owner)
    # Calendar limits use the same Dubai date as proposal, selection and
    # dispatch. Response timestamps remain timezone-aware UTC instants.
    midnight = (now.astimezone(DUBAI) + timedelta(days=1)).replace(hour=0, minute=0, second=1, microsecond=0)
    times = [midnight]
    if spec["status"] == "active":
        times.extend(datetime.fromisoformat(peer["next_at"]) for peer in spec["peers"].values() if peer.get("next_at"))
    return max(0.1, (min(times) - now).total_seconds())


def _calendar_followup(peer, m, rows, sid, *, allow):
    """Recheck a previously feasible offer against today's actual blockers.

    A lapsed price alone may justify one current written quote within the
    existing reminder allowance. A partial shipment is only relevant if a
    previously complete combination remains viable apart from its prices.
    The ordinary scheduler and dispatch checks still apply.
    """
    if peer["state"] != "ready" or not peer.get("latest"):
        return False
    affected = [row for row in rows if any(line["supplier_id"] == sid for line in row["lines"])]
    if any(row["eligible"] for row in affected):
        return False
    peer.update(state="review", next_at=None)
    expired = any("quote_expired" in line["blocks"] and not policy.WITHHELD_TOTAL.intersection(line["blocks"])
                  for row in affected
                  for line in row["lines"] if line["supplier_id"] == sid)
    if not expired:
        return False
    if (allow and not peer.get("stopped") and m["channel"] != "draft"
            and policy.delivery_confirmed(peer) and peer.get("answered_through") == len(peer["rounds"])
            and peer["reminders"] < m["max_followups"] and len(peer["rounds"]) < m["max_rounds"]
            and any(set(row["blocks"]) == {"quote_expired"} for row in affected)):
        prior = datetime.fromisoformat(peer["rounds"][-1]["at"])
        peer["next_at"] = (prior + timedelta(hours=m["followup_hours"])).isoformat(timespec="seconds")
    return True


def tick_case(owner, c):
    spec = c.get("_negotiation")
    if not spec or not active(c) or spec["status"] == "stale":
        return
    with transaction(write=True) as db:
        now = business_clock.now(owner)
        day = as_of_today()
        if policy.elapsed(c, spec["terms"], day):
            _end(db, owner, c, spec, "expired")
            return
        if spec["status"] in {"paused", "draft"}:
            _record(spec, "calendar_review", status=spec["status"])
            _note(c, "CLOCK", "Rechecked mandate expiry without contacting suppliers.")
            _project(c)
            return
        m = spec["terms"]
        actions = []
        expired = []
        held = pending.participants(db, owner, c, spec)
        chosen = (c.get("latest_quote") or {}).get("negotiated") or {}
        if spec["status"] == "selected" and not pending.touches(chosen, held):
            try:
                validate_selection(c, owner)
            except PermissionGateError:
                _withdraw_choice(c, spec, "The selected terms no longer meet the current conditions.")
                actions.append("withdrawn")
        if spec["status"] == "active":
            # A timer can wake days after the preceding assessment. Use
            # today's terms, including pending evidence, for every reminder.
            rows = _options(owner, c, spec) if any(p["latest"] for p in spec["peers"].values()) else []
            for sid, peer in spec["peers"].items():
                if _calendar_followup(peer, m, rows, sid, allow=sid not in held and "withdrawn" not in actions):
                    expired.append(f"{supplier_label(sid)} ({peer['latest']['quote_until']})")
                due = peer.get("next_at")
                if not due or now < datetime.fromisoformat(due) or peer.get("stopped"):
                    continue
                peer["next_at"] = None
                if peer["state"] in TERMINAL:
                    continue
                if sid in held:
                    actions.append("pending_evidence")
                    continue
                # Includes older draft-only mandates with a pending timer.
                # Silence alone cannot turn an API acknowledgement into a
                # delivered request, or an unsent draft into a late response.
                if m["channel"] == "draft":
                    continue
                if not policy.delivery_confirmed(peer):
                    status = peer["rounds"][-1]["status"]
                    peer["state"] = "delivery_failed" if status == "failed" else "delivery_unknown"
                    _record(spec, "delivery_hold", sid=sid, status=status)
                    actions.append("held")
                    continue
                if peer["reminders"] >= m["max_followups"] or len(peer["rounds"]) >= m["max_rounds"]:
                    peer["state"] = "no_response" if not peer.get("latest") else "rounds"
                    _record(spec, "followup_limit", sid=sid, state=peer["state"])
                    actions.append("limit")
                    continue
                flags = []
                if peer.get("latest"):
                    row = next((o for o in rows if len(o["lines"]) == 1 and o["lines"][0]["supplier_id"] == sid), None)
                    if row:
                        flags = row["blocks"]
                ask = words.counter(c, m, flags, day, reminder=True)
                if ask and _send(db, owner, c, spec, sid, ask, purpose="reminder", reasons=ask["reasons"]):
                    actions.append("reminder")
        _assessment(owner, c, spec, "calendar")
        counts = actions.count("reminder")
        prefix = {
            "local": (f"{counts} local reminders.", f"{counts} تذكيرات محلية."),
            "draft": (f"{counts} reminder drafts.", f"{counts} مسودات تذكير."),
            "paired": (f"{counts} reminders queued.", f"أدرجت {counts} تذكيرات."),
        }[m["channel"]]
        if not counts:
            prefix = ("I rechecked delivery and permission limits.", "أعدت فحص حدود التسليم والتفويض.")
        if "withdrawn" in actions:
            prefix = ("Selection withdrawn after rechecking the deadline and evidence.", "ألغي الاختيار بعد فحص الوقت والإثبات.")
        if expired:
            prefix = (prefix[0] + " Price expired · " + ", ".join(expired) + ". A new written offer is required.",
                      prefix[1] + " انتهت صلاحية السعر · " + "، ".join(expired) + ". يلزم عرض خطي جديد.")
        spec["headline"] = words.pair(prefix[0] + " " + spec["summary"]["en"], prefix[1] + " " + spec["summary"]["ar"])
        _note(c, "CLOCK", spec["headline"]["en"][:550], reminders=counts, limit=actions.count("limit"))
        _project(c)


def advance(owner):
    """Immediately drain only this demo owner's due *local* timers after a time jump."""
    from cepa.channel_worker import _reconsider
    with business_clock.scope(owner), transaction(write=True) as db:
        if not business_clock.demo(owner):
            raise PermissionError("Only an isolated demo may advance business time.")
        now = business_clock.now(owner)
        counts = {}
        # Re-read after each batch. A case update can retire the next queued
        # intention. No I/O, no remote queue and no simulated supplier shortcuts.
        for _ in range(8):
            changed = False
            tasks = db.execute("""SELECT * FROM ob_tasks WHERE owner=? AND state='ready'
                                  AND kind IN ('clock','negotiation_tick','reminder','observe','reply','correction','documents')
                                  ORDER BY due,id LIMIT 2000""", (owner,)).fetchall()
            for row in tasks:
                task = dict(row)
                data = json.loads(task["data"])
                due = data.get("business_due")
                crossed = data.get("day") and data["day"] != as_of_today().isoformat()
                if task["kind"] != "observe" and not (task["kind"] == "clock" and crossed):
                    if due and datetime.fromisoformat(due) > now:
                        continue
                    if not due and task["due"] > now.timestamp():
                        continue
                if not db.execute("UPDATE ob_tasks SET state='busy',tries=tries+1 WHERE id=? AND state='ready'",
                                  (task["id"],)).rowcount:
                    continue
                state = _reconsider(db, task)
                if state == "later":
                    data["business_due"] = (now + timedelta(seconds=300)).isoformat()
                    db.execute("UPDATE ob_tasks SET state='ready',due=?,data=? WHERE id=?",
                               (time.time() + 300, store.dump(data), task["id"]))
                else:
                    db.execute("UPDATE ob_tasks SET state=? WHERE id=?", (state, task["id"]))
                    changed = True
                    counts[task["kind"]] = counts.get(task["kind"], 0) + 1
            if not changed:
                break
        return {"processed": sum(counts.values()), "tasks": counts}


def _issued_round(c, data):
    """Bind each transport job to one issued message, independent of other conversations."""
    spec = c.get("_negotiation")
    sid, n = data.get("sid"), data.get("round")
    peer = (spec or {}).get("peers", {}).get(sid)
    if (not peer or spec["id"] != data.get("mandate_id") or spec["terms"]["channel"] != "paired"
            or not isinstance(n, int) or not 1 <= n <= len(peer["rounds"])):
        return None
    msg = peer["rounds"][n - 1]
    material = {k: msg[k] for k in ("index", "purpose", "reasons", "at", "en", "ar")}
    material["status"] = "queued"
    if (msg["message_hash"] != data.get("message_hash") or msg["index"] != n
            or digest([spec["id"], sid, material]) != msg["message_hash"]
            or data.get("route_key") != spec["route_keys"].get(sid)):
        return None
    return spec, peer, msg


def peer_payload(db, owner, key, task, data):
    """Called at preparation AND immediately before dispatch, with no I/O in between."""
    from cepa.whatsapp_graph import Rejected, text_message
    c = _fetch(db, key, owner)
    issued = _issued_round(c, data)
    run = store.run(db, owner, key)
    sid = data.get("sid")
    if (not issued or not run or run["paused"] or task["owner"] != owner or task["case_id"] != key
            or c["state"] != "WAITING_FOR_QUOTES" or sid not in c["approved_recipients"]):
        raise Rejected
    spec, peer, msg = issued
    if (spec["status"] != "active" or peer["rounds"][-1] is not msg or msg["status"] != "queued"
            or peer.get("stopped") or peer["state"] in TERMINAL or data["route"] != paired.route_digest(sid)
            or _routes(db, owner, c).get(sid) != data["route_key"]):
        raise Rejected
    prior = msg["index"] - 1
    answered = peer.get("answered_through", 0)
    if (answered >= msg["index"] or (prior and answered < prior and not policy.delivery_confirmed(peer, -2))
            or sid in pending.participants(db, owner, c, spec)):
        raise Rejected
    _fresh(c, spec)
    # An opaque request number is enough for a human. Reply matching uses
    # the provider message ID and the exact route, never this display label.
    label = "OriginBridge · " + ("SIMULATED TEST · " if is_sample(sid) else "RFQ · ")
    body = label + spec["id"][-8:] + "\n" + msg["en"] + "\n\n" + msg["ar"]
    body += ("\n\nReply directly to this message. Send HUMAN for an exporter review."
             "\nيرجى الرد مباشرة على هذه الرسالة. أرسل HUMAN لطلب مراجعة المصدّر.")
    payload = text_message(body)
    if msg["index"] > 1:
        row = db.execute("""SELECT external FROM ob_tasks WHERE owner=? AND case_id=? AND kind='paired_send'
                            AND json_extract(data,'$.mandate_id')=? AND json_extract(data,'$.sid')=?
                            AND state='done' AND result IN ('accepted','sent','delivered','read')
                            ORDER BY id DESC LIMIT 1""", (owner, key, spec["id"], sid)).fetchone()
        if row and row["external"]:
            payload["context"] = {"message_id": row["external"]}
    return payload


def peer_context(db, task, data):
    """Context for parsing one response outside the transaction. Rechecked on commit."""
    from cepa.whatsapp_graph import Rejected
    owner, key = task["owner"], task["case_id"]
    c = _fetch(db, key, owner)
    run = store.run(db, owner, key)
    issued = _issued_round(c, data)
    if (not issued or not run or run["paused"] or task["result"] not in {"accepted", "sent", "delivered", "read"}
            or data.get("route") != paired.route_digest(data["sid"])):
        raise Rejected
    spec, peer, msg = issued
    _validate_actor(db, owner, c, spec, data["sid"], "paired", data["mandate_id"])
    from cepa.evidence_scope import for_case
    return {"day": as_of_today(), "mandate": spec["terms"], "case_id": key, "sid": data["sid"],
            "line_id": c["target_line_id"],"binding":for_case(c,data["sid"],db=db,owner=owner)}


def delivery_receipt(db, task, data, status, *, error_code=None):
    """Provider admission is distinct from delivery. Quarantine ambiguous sends."""
    owner, key = task["owner"], task["case_id"]
    run = store.run(db, owner, key)
    if not run or run["paused"]:
        return
    current = _fetch(db, key, owner)
    if not _issued_round(current, data) or current["_negotiation"]["status"] == "sealed":
        return
    sid = data["sid"]

    def apply(c):
        spec, peer, msg = _issued_round(c, data)
        before = msg["status"]
        msg["status"] = status
        _record(spec, "receipt", sid=sid, round=msg["index"], status=status, code=error_code)
        if spec["status"] != "active" or peer["rounds"][-1] is not msg or peer.get("stopped"):
            return
        if status in {"failed", "uncertain", "held", "provider_paused"}:
            if peer["state"] == "awaiting":
                peer["state"] = "delivery_failed" if status == "failed" else "delivery_unknown"
                peer["next_at"] = None
        elif (status in {"delivered", "read"} and before not in {"delivered", "read"}
              and peer["state"] in {"awaiting", "delivery_unknown"}):
            # Start the full reply interval at the first delivery confirmation,
            # including a delayed receipt after a reminder was withheld.
            peer["state"] = "awaiting"
            peer["next_at"] = (business_clock.now(owner) + timedelta(
                hours=spec["terms"]["followup_hours"])).isoformat(timespec="seconds")
            # Reactivate a timer without changing the approval identity.
            store.enqueue(db, TIMER, owner, key, "released:" + msg["message_hash"],
                          {"revision": len(c["events"]), "business_due": peer["next_at"]},
                          delay=spec["terms"]["followup_hours"] * 3600)

    mutate(key, owner, apply)
    bump(db, owner)


def interrupt(db, *, owner, case_id, sid, scope_id, human=False):
    """Block the grant immediately. A frozen case is updated on its first resume."""
    c = _fetch(db, case_id, owner)
    spec = c.get("_negotiation")
    if (not spec or spec["id"] != scope_id or spec["status"] not in {"active", "paused", "selected"}
            or sid not in spec["peers"] or spec["peers"][sid].get("stopped") or c.get("correction")):
        return
    ledger.stop(db, owner=owner, case_id=case_id, scope_id=scope_id, sid=sid, human=human)
    run = store.run(db, owner, case_id)
    if run and run["paused"]:
        return
    current = receive_offer(owner=owner, case_id=case_id, supplier_id=sid, mandate_id=scope_id,
                            channel=spec["terms"]["channel"], event=Incoming(secrets.token_hex(16), text="STOP"),
                            stop=True)
    if human:
        from cepa.channel import Conversation
        Conversation(db, owner, focus=case_id).say(
            f"{supplier_label(sid)} requested a human review. I suspended further requests to this recipient.",
            f"طلب {supplier_label(sid)} مراجعة بشرية. أوقفت إرسال المزيد إلى هذا المستلم.",
            tool="handoff",
        )
    return current


def consume_stops(db, *, owner, case):
    """Apply opt-outs before restoring timers or exposing fresh approvals."""
    mandate = (case.get("negotiation") or {}).get("id")
    if not mandate:
        return case
    stops = db.execute("SELECT supplier,human FROM ob_neg_stops WHERE case_id=? AND scope_id=?",
                       (case["case_id"], mandate)).fetchall()
    for row in stops:
        case = interrupt(db, owner=owner, case_id=case["case_id"], sid=row["supplier"], scope_id=mandate,
                         human=bool(row["human"])) or case
    return case


def stop_counterparty(db, *, sid, route, last_task_id, human=False):
    """Apply a global opt-out only to the sender's prior, still-open mandates."""
    rows = db.execute("""SELECT DISTINCT owner,case_id,json_extract(data,'$.mandate_id') AS mandate
                         FROM ob_tasks WHERE kind='paired_send' AND id<=?
                         AND json_extract(data,'$.sid')=? AND json_extract(data,'$.route')=?
                         AND json_extract(data,'$.purpose')='negotiation'""", (last_task_id, sid, route)).fetchall()
    for row in rows:
        interrupt(db, owner=row["owner"], case_id=row["case_id"], sid=sid, scope_id=row["mandate"], human=human)
