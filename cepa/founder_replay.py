"""Manual controls for the original twelve-day rescue.

The two supplier names describe historical demo roles only. Every offer is
generated for a fictional practice contact and checked through the ordinary
PDF reader. A forwarded document permanently ends generated supplier replies.
"""
from __future__ import annotations

from cepa import agent_runtime as runtime, channel_store as journal
from cepa.channel_policy import scope
from cepa.sample_terms import BANK_DAYS, OFFERS

KIND="founder"
CHANNEL="whatsapp_founder"
NAMES={"AE-SAMPLE-A":"CAPACO","AE-SAMPLE-B":"MPI"}
# Shipment context is separate from the offer. A supplier's dispatch time
# cannot stand in for a delivery promise or a bank deadline determination.
CONTEXT = {
    "capaco_deadline_conflict": ("The clean-room moulding queue is full.", "جدول التشكيل بالغرفة النظيفة ممتلئ."),
    "mpi_fast_verified": ("Resin is in stock for rush dispatch.", "الراتنج متاح للشحن السريع."),
}


def begin(conv, event):
    if conv.mode!="local" or conv.deliver:
        conv.say("This replay is available in the unpaired local simulator.",
                 "افتح المحاكاة المحلية غير المقترنة لهذه التجربة.",tool="demo_guard")
        return
    case=runtime.create_rescue_case(owner=conv.owner,channel=CHANNEL,bank_lc_max_lead_days=BANK_DAYS)
    conv._attach(case,KIND,event)


def eligible(case):
    """Timing and cost changes are tested against the original price and lead.
    A changed document set, negotiated, revised or external reply ends the exercise.
    """
    return (case["channel"] == CHANNEL and not case.get("negotiation")
            and case["version"] == 1
            and not any(e["event_type"] == "DOCUMENTS_UPDATED" for e in case["events"])
            and all(q["source"] == "sample_pdf" for q in case["quotes"]))


def options(case):
    """A button may submit one input only against the exact reviewed request."""
    if not eligible(case) or case["state"] not in {"WAITING_FOR_QUOTES","AWAITING_EVIDENCE"}:
        return []
    sid=case["selected_supplier_id"]
    if sid not in case["approved_recipients"] or not sid.startswith("AE-SAMPLE-"):
        return []
    used={q.get("sample_scenario") for q in case["quotes"] if q["supplier_id"]==sid}
    rows=[]
    def add(button,key,en,ar):
        token=scope(case,KIND,key)
        rows.append(dict(button=button,action=f"rehearse:{key}:{token}",en=en,ar=ar))
    if case["state"]=="WAITING_FOR_QUOTES" and not any(
            e["event_type"]=="AUTONOMOUS_TIMEOUT_NUDGE" and e["payload"].get("supplier_id")==sid
            for e in case["events"]):
        add("btn-sim-nudge","nudge","48h reminder","تذكير بعد 48 ساعة")
    if sid=="AE-SAMPLE-A" and "capaco_deadline_conflict" not in used:
        add("btn-sim-capaco-conflict","capaco_deadline_conflict","18 days · AED 124,200","18 يوماً · 124,200 درهم")
    if "missing_origin_declaration" not in used:
        add("btn-sim-missing-decl","missing_origin_declaration",
            "Missing declaration · AED 125,500","إقرار مفقود · 125,500 درهم")
    if (sid=="AE-SAMPLE-B" or "missing_origin_declaration" in used) and "mpi_fast_verified" not in used:
        add("btn-sim-mpi-pass","mpi_fast_verified",
            "10 days with declaration · AED 126,850","10 أيام مع الإقرار · 126,850 درهم")
    if sid not in NAMES and "supplier_quote" not in used:
        add("btn-sim-quote","supplier_quote","Sample PDF for this supplier","عرض تجريبي لهذا المورد")
    return rows


def choose(conv, action):
    """Cannot grant consent, replace a real reply or send a real message."""
    case=conv.c
    allowed=(conv.mode=="local" and not conv.deliver and conv.ob["exercise"]==KIND
             and not conv.ob["paused"])
    selected=next((r for r in options(case) if r["action"]==action),None) if allowed else None
    if not selected:
        conv.say("That sample control is no longer available. Review the current request.",
                 "لم يعد خيار المحاكاة متاحاً. راجع الطلب الحالي.",tool="demo_guard",read_only=True)
        return
    key=action.split(":")[1]
    token={"owner":conv.owner,"revision":case["revision"]}
    if key=="nudge":
        updated=runtime.trigger_supplier_nudge(conv.key,elapsed_hours=48,**token)
    else:
        updated=runtime.ingest_supplier_reply(conv.key,supplier_id=case["selected_supplier_id"],scenario=key,**token)
    journal.record(conv.db,conv.owner,conv.key,"exporter",
                   {"en":"Simulation · "+selected["en"],"ar":"محاكاة · "+selected["ar"],"decision":True})
    if key in CONTEXT:
        en, ar = CONTEXT[key]
        conv.say("Original simulation · " + en, "المحاكاة الأصلية · " + ar,
                 tool="sample_context", simulated=True)
    if key=="nudge":
        conv.say("I drafted one simulated reminder after 48 hours. Please confirm price, production evidence and delivery date. Nothing was sent.",
                 "أعددت تذكيراً تجريبياً واحداً بعد 48 ساعة لتأكيد السعر وأدلة التصنيع والتسليم. لم أرسل شيئاً.",
                 tool="follow_up",simulated=True)
    conv.drive(updated)


def terms(c, scenario):
    """Archived values, scoped to the canonical practice bill and its contact."""
    sid=c["selected_supplier_id"]
    if c["channel"] == CHANNEL:
        if not eligible(c):
            raise ValueError("The practice evidence changed. Attach the supplier’s own reply.")
    elif (c["channel"] != "whatsapp_simulator" or not c.get("_desk_sample")
          or c.get("_review_changed") or c.get("negotiation") or c["version"] != 1
          or any(q["source"] != "sample_pdf" for q in c["quotes"])):
        return None
    if scenario=="capaco_deadline_conflict" and sid=="AE-SAMPLE-A":
        return OFFERS["A"]
    if scenario=="mpi_fast_verified" and (sid=="AE-SAMPLE-B" or any(
            q["supplier_id"]==sid and q.get("sample_scenario")=="missing_origin_declaration" for q in c["quotes"])):
        return OFFERS["B"]
    if scenario=="missing_origin_declaration":
        return 125500.,10
    return None
