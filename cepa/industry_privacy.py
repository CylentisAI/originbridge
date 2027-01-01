"""Disclosure control for voluntary manufacturing research.

A contribution is a single, explicitly approved component projection, never an
invoice, message or quote. Only a precomputed, fixed aggregate reaches readers.
A reporting population cannot be regenerated without one member. Removing or
correcting a member takes the whole affected release out of circulation.
"""
from __future__ import annotations

import hashlib
import json
import os
import secrets
import time

from cepa import ops_store as st

K=5
PUBLIC="manufacturing-study-v1"
PURPOSE="local-sourcing-research-v1"
MAX_DAYS=90
SCHEMA="""
CREATE TABLE IF NOT EXISTS ob_enrolments (
    secret TEXT PRIMARY KEY, entity TEXT NOT NULL UNIQUE, expires INTEGER NOT NULL,
    owner TEXT UNIQUE REFERENCES ob_workspace(owner) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS ob_contributions (
    id TEXT PRIMARY KEY, namespace TEXT NOT NULL, entity TEXT NOT NULL,
    owner TEXT NOT NULL REFERENCES ob_workspace(owner) ON DELETE CASCADE,
    case_id TEXT REFERENCES ob_cases(id) ON DELETE CASCADE, product TEXT, version INTEGER,
    scope TEXT NOT NULL, component TEXT NOT NULL, fields TEXT NOT NULL, checksum TEXT NOT NULL,
    basis TEXT, referrals INTEGER NOT NULL, exercise INTEGER NOT NULL, seed INTEGER NOT NULL,
    expires INTEGER NOT NULL, created INTEGER NOT NULL, UNIQUE(namespace,entity),
    FOREIGN KEY(owner,product) REFERENCES ob_products(owner,id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS ob_contributor ON ob_contributions(owner,seed);
CREATE TABLE IF NOT EXISTS ob_panels (
    id TEXT PRIMARY KEY, namespace TEXT NOT NULL, created INTEGER NOT NULL,
    expires INTEGER NOT NULL, report TEXT NOT NULL, checksum TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS ob_panel_members (
    panel TEXT NOT NULL REFERENCES ob_panels(id) ON DELETE CASCADE,
    contribution TEXT UNIQUE NOT NULL REFERENCES ob_contributions(id) ON DELETE CASCADE,
    PRIMARY KEY(panel,contribution)
);
CREATE TABLE IF NOT EXISTS ob_cooldown (
    receipt TEXT PRIMARY KEY, expires INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS ob_institution (
    id TEXT PRIMARY KEY, secret TEXT UNIQUE NOT NULL, namespace TEXT NOT NULL,
    capacity TEXT NOT NULL, expires INTEGER NOT NULL,
    exercise_owner TEXT REFERENCES ob_workspace(owner) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS ob_discovery (
    id TEXT PRIMARY KEY, panel TEXT NOT NULL REFERENCES ob_panels(id) ON DELETE CASCADE,
    subject TEXT NOT NULL, lead TEXT NOT NULL, expires INTEGER NOT NULL, created INTEGER NOT NULL,
    UNIQUE(panel,lead)
);
CREATE TABLE IF NOT EXISTS ob_introductions (
    discovery TEXT NOT NULL REFERENCES ob_discovery(id) ON DELETE CASCADE,
    contribution TEXT NOT NULL REFERENCES ob_contributions(id) ON DELETE CASCADE,
    approved INTEGER NOT NULL, contact TEXT, mailbox TEXT, expires INTEGER NOT NULL,
    PRIMARY KEY(discovery,contribution)
);
CREATE TABLE IF NOT EXISTS ob_institution_audit (
    seq INTEGER PRIMARY KEY, namespace TEXT NOT NULL, created INTEGER NOT NULL,
    actor TEXT NOT NULL, event TEXT NOT NULL, subject TEXT NOT NULL
);
CREATE TRIGGER IF NOT EXISTS ob_recall_panel BEFORE DELETE ON ob_contributions BEGIN
    DELETE FROM ob_panels WHERE id IN
        (SELECT panel FROM ob_panel_members WHERE contribution=OLD.id);
END;
CREATE TRIGGER IF NOT EXISTS ob_end_introductions BEFORE DELETE ON ob_institution BEGIN
    DELETE FROM ob_discovery WHERE subject=OLD.id;
END;
-- Refresh the participant's permission screen after an independent withdrawal
-- or role expiry. No record identifying the other participant is published.
CREATE TRIGGER IF NOT EXISTS ob_study_panel_closed BEFORE DELETE ON ob_panels BEGIN
    UPDATE ob_workspace SET revision=revision+1 WHERE owner IN (
        SELECT c.owner FROM ob_panel_members m JOIN ob_contributions c ON m.contribution=c.id
        WHERE m.panel=OLD.id AND c.seed=0);
END;
CREATE TRIGGER IF NOT EXISTS ob_study_request_closed BEFORE DELETE ON ob_discovery BEGIN
    UPDATE ob_workspace SET revision=revision+1 WHERE owner IN (
        SELECT c.owner FROM ob_panel_members m JOIN ob_contributions c ON m.contribution=c.id
        WHERE m.panel=OLD.panel AND c.seed=0 AND c.referrals=1);
END;
CREATE TRIGGER IF NOT EXISTS ob_study_role_closed BEFORE DELETE ON ob_institution
WHEN OLD.exercise_owner IS NOT NULL BEGIN
    UPDATE ob_workspace SET revision=revision+1 WHERE owner=OLD.exercise_owner;
END;
CREATE TRIGGER IF NOT EXISTS ob_study_contribution_closed BEFORE DELETE ON ob_contributions
WHEN OLD.seed=0 BEGIN
    UPDATE ob_workspace SET revision=revision+1 WHERE owner=OLD.owner;
END;
CREATE TRIGGER IF NOT EXISTS ob_refresh_study BEFORE INSERT ON ob_books BEGIN
    DELETE FROM ob_contributions WHERE owner=NEW.owner AND case_id=NEW.case_id AND basis IS NOT NULL;
END;
CREATE TRIGGER IF NOT EXISTS ob_expire_study BEFORE DELETE ON ob_workspace WHEN OLD.kind='demo' BEGIN
    DELETE FROM ob_institution_audit WHERE namespace='lab/'||OLD.owner;
    DELETE FROM ob_cooldown WHERE receipt LIKE 'lab/'||OLD.owner||'/%';
END;
"""
# Public category descriptors, never arbitrary SKU names or specifications from an exporter.
# Exact compatibility requires the same spec, unit and material subheading.
CAPABILITIES={
 "PET-50ML":{
    "label":"50 mL airless PET bottle with pump","ar":"عبوة PET سعة ٥٠ مل مع مضخة دون هواء",
    "hs":"392330","unit":"each","product":"3304","sector":["Cosmetics","مستحضرات التجميل"],
    "category":"cosmetic_packaging",
    "plant":["PET moulding and pump assembly","قولبة PET وتجميع المضخات"],
    "first_check":["Verify resin source, moulds, pump tolerances and leak testing.","تحقق من مصدر الراتنج والقوالب ودقة المضخة واختبار التسرّب."],
 },
 "CARTON-50ML":{
    "label":"Retail carton for 50 mL pump","ar":"علبة تجزئة لمضخة سعة ٥٠ مل",
    "hs":"481920","unit":"each","product":"3304","sector":["Cosmetics","مستحضرات التجميل"],
    "category":"food_packaging",
    "plant":["Folding cartons and print finishing","طي العلب وتشطيب الطباعة"],
    "first_check":["Check dielines, board grade, printing, origin evidence and order sizes.","تحقق من أبعاد القص ودرجة الورق والطباعة وأدلة المنشأ وحجم الطلب."],
 },
 "AL-6063-T6":{
    "label":"6063-T6 solid aluminium extrusion for frames","ar":"مقاطع ألمنيوم صلبة 6063-T6 للإطارات",
    "hs":"760429","unit":"kg","product":"7610","sector":["Building materials","مواد البناء"],
    "category":"aluminum_extrusions","plant":["Aluminium extrusion and finishing","بثق الألمنيوم وتشطيبه"],
    "first_check":["Confirm die geometry, temper, testing and metallurgy before aggregating orders.","تحقق من هندسة القوالب والمعالجة والاختبارات قبل تجميع الطلبات."],
 },
 "VLV-SS-25":{
    "label":"Stainless valve body DN25","ar":"جسم صمام فولاذ مقاوم للصدأ DN25",
    "hs":"848190","unit":"each","product":"8481","sector":["Industrial controls","التحكم الصناعي"],
    "category":"valve_assemblies","plant":["Precision machining of valve bodies","التشغيل الدقيق لأجسام الصمامات"],
    "first_check":["Verify pressure rating, tolerances and alloy certificates.","تحقق من تحمل الضغط والسماحات وشهادات السبيكة."],
 }
}
AREAS={"south":["Dubai South & Jebel Ali","دبي الجنوب وجبل علي"],"central":["Central Dubai","وسط دبي"],
       "north":["Northern Dubai","شمال دبي"],"other":["Other UAE industrial areas","مناطق صناعية إماراتية أخرى"]}
FREQUENCIES={"seasonal":["1–3 runs a year","١–٣ دفعات سنوياً"],"regular":["4–11 runs a year","٤–١١ دفعة سنوياً"],
             "monthly":["At least monthly","شهرياً على الأقل"]}
CHALLENGES={
 "blocked":["An imported input appears in a qualifying substitution plan","مدخل مستورد في خطة استبدال مؤهلة"],
 "shortfall":["Origin shortfall on the submitted bill","نقص في المنشأ في قائمة المواد"],
 "documents":["Supporting records need attention","مستندات داعمة تتطلب مراجعة"],
 "origin_unknown":["Material origin evidence missing","غياب دليل منشأ المواد"],
 "local_gap":["Exporter still needs a local option","المنشأة تحتاج خياراً محلياً"],
 "unrealised":["Documented non-claim or rejection","عدم المطالبة أو الرفض موثّق"],
}
DEMO_LEADS={
 "PET-50ML":[("SIM-PET-1","Fictional · Coral Pump Works"),("SIM-PET-2","Fictional · Dune Polymer Lab")],
 "CARTON-50ML":[("SIM-CTN-1","Fictional · Kite Carton Studio")],
 "AL-6063-T6":[("SIM-AL-1","Fictional · Meridian Profile Works")],
 "VLV-SS-25":[("SIM-SS-1","Fictional · Mirage Machining")],
}


def namespace(owner,demo):
    return "lab/"+owner if demo else PUBLIC


def allowed():
    return os.getenv("ORIGINBRIDGE_PRIVATE_INSTANCE")=="1" and os.getenv("ORIGINBRIDGE_INDUSTRY")=="1"


def audit(db,space,who,action,subject):
    db.execute("""INSERT INTO ob_institution_audit(namespace,created,actor,event,subject)
                  VALUES(?,unixepoch(),?,?,?)""",(space,who,action,subject))


def expire(db):
    for table in ("ob_introductions","ob_discovery","ob_panels","ob_contributions",
                  "ob_enrolments","ob_institution","ob_cooldown"):
        db.execute("DELETE FROM "+table+" WHERE expires<=unixepoch()")
    db.execute("DELETE FROM ob_institution_audit WHERE created<unixepoch()-?",(MAX_DAYS*st.DAY,))


def credential(value):
    return hashlib.sha256(("ob-study/v1/"+value).encode()).hexdigest()


def enrol(db,organisation):
    """Admin-only operation. Identity must be stable across branches and verified offline."""
    if not allowed() or not 10<=len(organisation.strip())<=90:
        raise PermissionError("Enable the private study and supply a verified organisation reference.")
    from cepa.case_store import PermissionGateError
    subject=credential("company/"+organisation.strip().upper())
    if db.execute("SELECT 1 FROM ob_enrolments WHERE entity=?",(subject,)).fetchone():
        raise PermissionGateError("This business already holds an admission.")
    key=secrets.token_urlsafe(32)
    db.execute("INSERT INTO ob_enrolments VALUES(?,?,unixepoch()+86400,NULL)",(credential("admit/"+key),subject))
    audit(db,PUBLIC,"administrator","one-time admission issued","")
    return key


def admit(db,owner,secret):
    w=st.workspace(db,owner)
    if not w or w["kind"]!="private" or not allowed():
        raise PermissionError("This programme needs a private journal on an enabled installation.")
    if db.execute("SELECT 1 FROM ob_enrolments WHERE owner=?",(owner,)).fetchone():
        raise PermissionError("This journal already has an admission.")
    changed=db.execute("""UPDATE ob_enrolments SET owner=?,expires=?,secret=? WHERE secret=?
                          AND owner IS NULL AND expires>unixepoch()""",
        (owner,w["expires"],credential(secrets.token_urlsafe(32)),credential("admit/"+secret)))
    if not changed.rowcount:
        raise PermissionError("Unknown, used or expired admission.")
    st.record(db,owner,"industry_admission",{"name":"Enrolled without sharing data"})


def authority(db,capacity,*,demo_owner=None,hours=4):
    if capacity not in {"research","introductions"} or type(hours)!=int or not 1<=hours<=8:
        raise ValueError("Choose a single role and access between one and eight hours.")
    if demo_owner:
        from cepa.studio import require
        require(db,demo_owner)
    elif not allowed():
        raise PermissionError("Enable institutional access on a private installation first.")
    space=namespace(demo_owner,bool(demo_owner))
    key=secrets.token_urlsafe(32)
    identifier=st.identity("ROLE")
    expiry=int(time.time())+hours*3600
    db.execute("INSERT INTO ob_institution VALUES(?,?,?,?,?,?)",
               (identifier,credential("role/"+key),space,capacity,expiry,demo_owner))
    audit(db,space,"administrator","role issued",identifier)
    return {"id":identifier,"role":capacity,"key":key,"expires":expiry}


def leads(component,exercise):
    if exercise:
        return [{"id":k,"name":n,"url":None} for k,n in DEMO_LEADS[component]]
    from cepa.suppliers import DIRECTORY_BY_ID
    spec=CAPABILITIES[component]
    return [{"id":s.supplier_id,"name":s.name,"url":s.website} for s in DIRECTORY_BY_ID.values()
            if s.country=="AE" and s.make_in_uae and spec["category"] in s.categories
            and any(spec["hs"].startswith(p) for p in s.hs_prefixes)]


def protected(count,population):
    return count>=K and (population==count or population-count>=K)


def count_band(n,total):
    if not protected(n,total):
        return None
    step=5 if n<50 else 25
    low=n//step*step
    return [low,low+step-1]


def magnitude(values,total,minimum):
    """No exact totals, no single dominant provider and no two-firm concentration."""
    vals=sorted([int(x) for x in values if x is not None],key=abs,reverse=True)
    # Zero-valued outcomes cannot pad a monetary band to the minimum group.
    # A small group of zeroes is also a sensitive complementary cohort.
    if not protected(len(vals),total) or not protected(sum(x!=0 for x in vals),len(vals)):
        return None
    mass=sum(map(abs,vals))
    if not mass:
        return None
    if abs(vals[0])*100>35*mass or sum(map(abs,vals[:2]))*100>60*mass:
        return None
    net=sum(vals)
    step=max(minimum,10**max(0,len(str(abs(net)))-2)*5)
    low=net//step*step
    return [low,low+step-1]


def _agreement_use(values):
    """One fixed partition of previously consented, reconciled shipments.

    No observations are read from export files here. A closed shipment with
    an explicitly recorded non-claim or rejection is the only adverse signal.
    Never treat absence from the study as a failure to claim.
    """
    from collections import Counter
    from cepa.planning.treaties import TREATIES

    total=len(values)
    if any(type(x.get("documented")) is not bool or
           x["documented"] and type(x.get("unrealised")) is not bool or
           x["corridor"] not in TREATIES for x in values):
        return None
    known=[x for x in values if x["documented"]]
    missing=total-len(known)
    # Neither participation nor non-participation in outcome sharing may
    # be inferred for a small or unanimous group.
    if missing<K or len(known)<K:
        return None
    adverse=Counter(x["corridor"] for x in known if x["unrealised"])
    granted=Counter(x["corridor"] for x in known if not x["unrealised"])
    visible={k for k in adverse if min(adverse[k],granted[k])>=K}
    # A grand count minus *any* subset of displayed rows must not isolate
    # a small residual. Every published summand is at least K, so it suffices
    # to check the remainder from subtracting every visible market at once.
    if any(0<sum(n for key,n in group.items() if key not in visible)<K
           for group in (adverse,granted)):
        visible.clear()
    rows={}
    for key in sorted(visible):
        denominator=adverse[key]+granted[key]
        rows[key]={"known":count_band(denominator,total),
                   "non_claim_or_rejection":count_band(adverse[key],denominator),
                   "granted":count_band(granted[key],denominator)}
    return {"without_shared_outcome":count_band(missing,total),"agreements":rows}


def summarize(component,values):
    """Input records are already disjoint by legal entity, purpose and release."""
    total=len(values)
    if total<K:
        return None
    qty=magnitude([x["annual"] for x in values],total,10000)
    if qty is None:
        return None
    def key_counts(key):
        # Suppress the partition as a whole when even its remainder would
        # reveal a small group. A unanimous category also identifies members.
        counts={v:sum(x[key]==v for x in values) for v in {row[key] for row in values}}
        if len(counts)<2 or min(counts.values())<K:
            return {}
        return {v:count_band(n,total) for v,n in sorted(counts.items())}
    def count(flag):
        members=sum(bool(x.get(flag)) for x in values)
        return count_band(members,total) if total-members>=K else None
    def within(flag,parent):
        # An undocumented shipment is not a documented counterexample.
        # A child count also discloses a lower bound on its parent cohort.
        if not count(parent):
            return None
        eligible=[x for x in values if x.get(parent)]
        members=sum(bool(x.get(flag)) for x in eligible)
        return count_band(members,len(eligible)) if len(eligible)-members>=K else None
    def subset(flag,field,minimum):
        return magnitude([x[field] for x in values if x.get(flag)],total,minimum) if count(flag) else None
    # Displaying both demand totals also reveals a range for the remainder.
    # It must independently pass the same one- and two-firm concentration caps.
    confirmed=subset("confirmed","annual",10000)
    if confirmed and not magnitude([x["annual"] for x in values if not x.get("confirmed")],total,10000):
        confirmed=None
    # A single fixed partition. No intersections, arbitrary predicates or rolling deltas.
    signals={}
    parents={"unrealised":"documented","blocked":"shortfall"}
    for key in CHALLENGES:
        value=within(key,parents[key]) if key in parents else count(key)
        if value:
            signals[key]=value
    corridors=key_counts("corridor")
    use=_agreement_use(values)
    if use and use["agreements"]:
        # Publishing all firms in a market beside that market's completed
        # denominator can disclose a small number of non-contributors.
        # Always remove the whole count partition when reporting use. Even
        # the choice to suppress must not depend on one unshared record.
        # Keep separately protected forecast bands, which have no matching
        # subtotals or intersections.
        corridors={k:None for k in corridors}
    corridor_potential={}
    for k in corridors:
        group=[x for x in values if x["corridor"]==k]
        band=magnitude([x["estimate"] for x in group],len(group),50000)
        if band:
            corridor_potential[k]=band
    return {"component":component,"participants":count_band(total,total),"modelled_units":qty,
            "confirmed_entities":count("confirmed"),
            "confirmed_units":confirmed,
            "documented_entities":count("documented"),
            **({"utilisation":use} if use else {}),
            "sourcing_change":subset("documented","uae_change",25000),
            "duty_reduction":subset("documented","relief",25000),
            "markets":corridors,"potential":corridor_potential,
            "areas":key_counts("area"),"frequency":key_counts("frequency"),"signals":signals}


def _lock(space,entity):
    return space+"/"+credential(entity)


def source_valid(db,row):
    """Consent is specific to the saved fields and (if chosen) one checked outcome."""
    from cepa import intelligence
    try:
        fields=json.loads(row["fields"])
        if (row["expires"]<=time.time() or row["scope"]!=PURPOSE or st.digest(fields)!=row["checksum"]
                or bool(row["exercise"])!=(row["namespace"]!=PUBLIC)):
            return False
        if row["seed"]:
            return bool(row["exercise"] and row["namespace"]==namespace(row["owner"],True))
        return intelligence.current_source(db,row,fields)
    except (ValueError,KeyError,TypeError,IndexError):
        return False


def available_panel(db,panel):
    """Recheck original membership without publishing an updated subset or a delta."""
    head=db.execute("SELECT * FROM ob_panels WHERE id=? AND expires>unixepoch()",(panel,)).fetchone()
    if not head:
        return False
    members=db.execute("""SELECT c.*,w.expires until FROM ob_panel_members m
                       JOIN ob_contributions c ON c.id=m.contribution
                       JOIN ob_workspace w ON w.owner=c.owner WHERE m.panel=?""",(panel,)).fetchall()
    if len(members)<K or len({r["entity"] for r in members})!=len(members):
        return False
    spec=members[0]["component"]
    if any(r["namespace"]!=head["namespace"] or r["component"]!=spec or r["until"]<=time.time()
           or not source_valid(db,r) for r in members):
        return False
    original=summarize(spec,[json.loads(r["fields"]) for r in members])
    if original and st.canonical(original)!=head["report"]:
        # Older releases can expose only the bands originally approved.
        # A change to any suppression decision still suspends the release.
        original.pop("utilisation",None)
    return bool(original and st.digest(original)==head["checksum"] and st.canonical(original)==head["report"])


def assemble(db,space):
    """Private administrative batch. No institutional read can change or rebuild the result."""
    expire(db)
    now=int(time.time())
    if space==PUBLIC and not allowed():
        raise PermissionError("Industry intelligence is disabled.")
    rows=db.execute("""SELECT c.* FROM ob_contributions c JOIN ob_workspace w ON w.owner=c.owner
        WHERE namespace=? AND c.expires>? AND w.expires>? AND scope=?
        AND NOT EXISTS(SELECT 1 FROM ob_panel_members m WHERE m.contribution=c.id)
        ORDER BY component,entity""",(space,now,now,PURPOSE)).fetchall()
    result=[]
    for spec in CAPABILITIES:
        group=[r for r in rows if r["component"]==spec and not db.execute(
            "SELECT 1 FROM ob_cooldown WHERE receipt=? AND expires>?",(_lock(space,r["entity"]),now)).fetchone()]
        if len(group)<K or len({r["entity"] for r in group})!=len(group):
            continue
        if any(bool(r["exercise"])!=(space!=PUBLIC) for r in group):
            raise PermissionError("Mixed source populations are prohibited.")
        if not all(source_valid(db,r) for r in group):
            continue
        raw=[json.loads(r["fields"]) for r in group]
        if any(st.digest(x)!=r["checksum"] for x,r in zip(raw,group)):
            raise ValueError("The approved fields have changed. Review consent.")
        stats=summarize(spec,raw)
        if not stats:
            continue
        key=st.identity("GRP")
        end=min([now+MAX_DAYS*st.DAY]+[r["expires"] for r in group])
        digest=st.digest(stats)
        db.execute("INSERT INTO ob_panels VALUES(?,?,?,?,?,?)",(key,space,now,end,st.canonical(stats),digest))
        for r in group:
            db.execute("INSERT INTO ob_panel_members VALUES(?,?)",(key,r["id"]))
            db.execute("INSERT INTO ob_cooldown VALUES(?,?)",(_lock(space,r["entity"]),now+365*st.DAY))
        audit(db,space,"operator","protected group prepared",key)
        result.append(key)
    return result
