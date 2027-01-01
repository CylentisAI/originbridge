"""Read-only destination schedules, source locators and typed line checks.

All keys are import markets. In particular, Kazakhstan uses the EAEU register.
Sources and classification keys are independent of the founder planning model.
"""
from __future__ import annotations

from bisect import bisect_left
from functools import lru_cache
from hashlib import sha256
import gzip
import json
from pathlib import Path

from cepa import schedules as core

DATA = Path(__file__).with_name("data") / "partners"


def digest(value):
    return sha256(json.dumps(value,sort_keys=True,ensure_ascii=False,
                             separators=(",",":"),allow_nan=False).encode()).hexdigest()


def checked(name,expected):
    raw=(DATA/name).read_bytes()
    if name.endswith(".gz"):
        raw=gzip.decompress(raw)
    if sha256(raw).hexdigest()!=expected:
        raise RuntimeError("National evidence checksum mismatch for "+name)
    return json.loads(raw)


MANIFEST=json.loads((DATA/"manifest.json").read_text(encoding="utf8"))
if MANIFEST["direction"]!="AE exports" or MANIFEST["schema"]!=2:
    raise RuntimeError("Unexpected schedule direction or schema")
SOURCES=checked("sources.json",MANIFEST["register_sha256"])
REVIEWS={}
for name in ("reviewed-1.json","reviewed-2.json","reviewed-3.json"):
    batch=checked(name,MANIFEST["checks"][name])
    if REVIEWS.keys() & batch.keys():
        raise RuntimeError("Conflicting review registers")
    REVIEWS.update(batch)
if not (set(SOURCES)==set(MANIFEST["markets"])==set(REVIEWS) and len(SOURCES)==18):
    raise RuntimeError("Inconsistent national market coverage")
QUOTAS={code:{"page":g["page"],"group":g["group"]} for g in
        checked("quotas-id.json",MANIFEST["checks"]["quotas-id.json"]) for code in g["codes"]}


def _jordan():
    # Both public services display these codes, but neither date nor basis
    # of the integrated tariff field is established by the response.
    labels=checked("jo-classification.json",MANIFEST["checks"]["jo-classification.json"])
    tariff=checked("jo-integrated.json",MANIFEST["checks"]["jo-integrated.json"])
    for agreement_code,items in labels.items():
        for item in items:
            ref=tariff.pop(item["code"])
            if (ref["treaty_candidate"]!=agreement_code or item["label_ar"]!=ref["label_ar"]
                    or ref["effective_on"] is not None or ref["apply_rate"] is not False):
                raise RuntimeError("Jordan Customs code or evidence scope mismatch")
            item["integrated"]={k:v for k,v in ref.items() if k!="label_ar"}
    if tariff:
        raise RuntimeError("Unmatched Jordan Customs entry")
    return labels


JORDAN=_jordan()
JO_VISUAL=checked("jo-cells.json",MANIFEST["checks"]["jo-cells.json"])
JO_CANDIDATES=checked("jo-candidates.json",MANIFEST["checks"]["jo-candidates.json"])
if (JO_VISUAL["sha256"]!=SOURCES["JO"]["sources"][0]["sha256"]
        or set(JO_CANDIDATES["items"]) & {r["code"] for g in JORDAN.values() for r in g}
        or any(len(k)!=11 or not k.isascii() or not k.isdigit() or v["apply_rate"] is not False
               or v["effective_on"] is not None or len(JO_CANDIDATES["sources"][k[:6]])!=2
               for k,v in JO_CANDIDATES["items"].items())):
    raise RuntimeError("Jordanian source edition, code or duty scope mismatch")

CHECKS={k:{(x["code"],x["locator"]):x for x in v["checks"]} for k,v in REVIEWS.items()}


def _indonesia():
    # The 2017 treaty, the 2022 general tariff, the local implementing annex
    # and the 2026 classification have different purposes. They never supply
    # one another's rates, missing suffixes or product-specific origin rule.
    read=lambda name: checked(name, MANIFEST["checks"][name])
    terms, staging, visual = map(read, ("id-allocations.json","id-staging.json","id-cells.json"))
    spec = SOURCES["ID"]
    annual=read("id-annual.json")
    if annual["source_sha256"]!=visual["sha256"]:
        raise RuntimeError("Mismatched edition for visually checked annual cells")
    if (terms["source_sha256"] != spec["sources"][1]["sha256"]
            or visual["sha256"] != staging["sources"]["pmk87"]["sha256"]
            or staging["sources"]["pmk87"]["sha256"] != spec["sources"][0]["sha256"]
            or staging["sources"]["pmk50"]["sha256"] != visual["serial_source_sha256"]
            or terms["periods"] != spec["periods"]
            or terms["entry"] != staging["start"] or terms["entry"] != REVIEWS["ID"]["entry"]
            or terms["lines"].keys() != QUOTAS.keys()):
        raise RuntimeError("Inconsistent Indonesian source edition")
    used=set()
    for pool, group in terms["pools"].items():
        if len(group["kg"])!=11 or not group["codes"]:
            raise RuntimeError("Missing quota column or identifier")
        for code in group["codes"]:
            x=terms["lines"][code]
            if (x["pool"]!=pool or code in used or len(x["in"])!=11
                    or any(x[k]!=v for k,v in QUOTAS[code].items())
                    or any((kg is None)!=(i==10 and x["group"]!=2)
                           or (kg is not None and (type(kg)!=int or kg<=0))
                           for i,kg in enumerate(group["kg"]))):
                raise RuntimeError("Inconsistent Indonesian quota pool")
            used.add(code)
    if used!=QUOTAS.keys() or len(staging["lines"])!=len(CHECKS["ID"]):
        raise RuntimeError("Incomplete Indonesian checks")
    for code,item in staging["lines"].items():
        reviewed=CHECKS["ID"][code,item["locator"]]
        if (code in QUOTAS or item["calculation_supported"] or
                any(reviewed[k]!=item[k] for k in ("periods","serial","staging_verified","rule_verified"))):
            raise RuntimeError("Indonesian staging disagrees with the reviewed row")
    return terms,staging,visual


ID_TERMS,ID_STAGING,ID_VISUAL=_indonesia()


def _cambodia():
    visual = checked("kh-annual.json", MANIFEST["checks"]["kh-annual.json"])
    spec = SOURCES["KH"]
    source = spec["sources"][0]
    report = MANIFEST["markets"]["KH"]
    if (visual["source_sha256"] != source["sha256"] or visual["pages"] != source["pages"]
            or visual["columns"] != ["base", "stage", *spec["periods"]]
            or visual["lines"] != report["unique"] or report["rows"] != report["unique"]
            or report["cells"] != report["rows"] * len(spec["periods"])):
        raise RuntimeError("Incomplete Cambodian scan or mismatched visual evidence")


_cambodia()


def cambodia_serial(code):
    codes = _codes("KH")
    i = bisect_left(codes,code)
    if i >= len(codes) or codes[i] != code:
        raise ValueError("Select a complete printed Cambodian code.")
    return i+1


FOUNDATION=("IN","AU")
AGREEMENTS=(*FOUNDATION,*sorted(SOURCES))
# All country versions bind the interpretation and source edition. A new
# Kazakhstan table should not force a Chilean exporter to reassess a product.
EDITION="2026-12-29.1"


def territory(corridor):
    if isinstance(corridor,str) and corridor.startswith("UAE-"):
        return corridor[4:]
    raise ValueError("Choose an OriginBridge corridor.")


def version(iso):
    if iso in FOUNDATION:
        from cepa.import_duty import MANIFEST as supplements
        return digest(["import-comparison-1",core.MANIFEST["payload_sha256"],supplements["packs"][iso]])
    return _partner_version(iso)


@lru_cache(maxsize=32)
def _partner_version(iso):
    if iso not in SOURCES:
        return None
    # Only the affected corridor changes version when an additional
    # authority is pinned. Keep the original reviewed samples independent.
    pins=partner_pins(iso)
    if iso=="ID":
        extra=[QUOTAS,ID_TERMS,ID_STAGING,ID_VISUAL,MANIFEST["checks"]["id-annual.json"]]
        if any(k.startswith("id-customs-") for k in pins):
            extra.append(pins)
    elif iso=="KH" and len(pins)==1:
        extra=MANIFEST["checks"]["kh-annual.json"]
    elif iso=="JO":
        extra=[JORDAN,JO_VISUAL,JO_CANDIDATES,pins]
    else:
        extra=pins or None
    return digest([EDITION,iso,MANIFEST["direction"],SOURCES[iso],MANIFEST["markets"][iso],REVIEWS[iso],extra])


def partner_pins(iso):
    prefix=iso.lower()+"-"
    return {k:v for k,v in MANIFEST["checks"].items() if k.startswith(prefix)}


def shipment_pins(iso):
    """Complementary observations. Keep legacy extraction checks distinct."""
    if iso == "VN":
        from cepa import vietnam_shipment as source
        return {source.FILE: source.SHA256}
    if iso == "JO":
        from cepa import jordan_shipment as source
        return {source.FILE: source.SHA256}
    return {}


def nz_pins():
    return partner_pins("NZ")


def vietnam_pins():
    return partner_pins("VN")


def _parse(iso,raw):
    ref=MANIFEST["markets"][iso]
    if sha256(raw).hexdigest()!=ref["sha256"]:
        raise RuntimeError("The "+iso+" schedule does not match its evidence register")
    entries=json.loads(raw)
    seen=set()
    last=""
    spec=SOURCES[iso]
    for number,(code,where,base,stage,periods,flag) in enumerate(entries,1):
        if (len(code)!=spec["digits"] or not code.isascii() or not code.isdigit() or code<last or
                not where or (periods and len(periods)!=len(spec["periods"]))):
            raise RuntimeError("Unexpected classification, locator or period in "+iso)
        if iso=="KH" and code==last:
            raise RuntimeError("Cambodian tariff identifiers are no longer unique")
        last=code
        check=CHECKS[iso].get((code,where))
        if check:
            if iso=="KH" and check["serial"]!=number:
                raise RuntimeError("Cambodian line no longer agrees with printed serial")
            if code in seen or (check["base"],check["category"],check["periods"])!=(base,stage,periods):
                raise RuntimeError("Line review diverged from the "+iso+" schedule")
            seen.add(code)
    if len(entries)!=ref["rows"] or len(seen)!=len(REVIEWS[iso]["checks"]):
        raise RuntimeError("Unexpected review count in "+iso)
    return entries


@lru_cache(maxsize=3)
def _rows(iso):
    # Bound memory use. The radar retains only the sorted codes after the
    # first integrity check. Full rows need loading only for an active market.
    if iso not in SOURCES:
        raise ValueError("The selected market has no additional table.")
    return _parse(iso,gzip.decompress((DATA/(iso+".json.gz")).read_bytes()))


@lru_cache(maxsize=20)
def _codes(iso):
    if iso in FOUNDATION:
        return tuple(sorted(core.TABLES[iso]))
    return tuple(r[0] for r in _rows(iso))


@lru_cache(maxsize=20)
def _navigation(iso):
    if iso in FOUNDATION:
        return _codes(iso)
    _codes(iso)
    return tuple(dict.fromkeys(r[0] for r in _rows(iso) if r[5]!="locator"))


def _slice(codes,prefix):
    return bisect_left(codes,prefix),bisect_left(codes,prefix+":")


def matches(corridor,prefix,limit=25):
    iso=territory(corridor)
    if iso not in AGREEMENTS or len(prefix)!=6 or not prefix.isascii() or not prefix.isdigit():
        return [],0
    keys=_navigation(iso)
    lo,hi=_slice(keys,prefix)
    return list(keys[lo:min(lo+limit,hi)]),hi-lo


def search(iso,prefix,offset,limit):
    """Return rows, including ambiguous keys and source-only page leads, without guessing."""
    keys=_codes(iso)
    lo,hi=_slice(keys,prefix)
    start,stop=lo+offset,min(lo+offset+limit,hi)
    if iso in FOUNDATION:
        rows=[]
        for code in keys[start:stop]:
            serial,page,mode,base,years=core.active_row(iso,code)
            rows.append([code,page if iso=="IN" else serial,base,mode,years,""])
    else:
        rows=_rows(iso)[start:stop]
    return rows,hi-lo


def locate(iso,where=None):
    if iso in FOUNDATION:
        link=core.INDIA_OFFER if iso=="IN" else core.AUSTRALIA_OFFER
        source=next(v for v in core.MANIFEST["sources"].values() if v["url"]==link)
        title="India · Annex 2A" if iso=="IN" else "Australia · Annex 2A, Part B"
        page=where if iso=="IN" else None
    else:
        sources=SOURCES[iso]["sources"]
        index=0
        page=where if isinstance(where,int) and iso!="UA" else None
        if iso=="VN" and page:
            index,page=divmod(page-1,200)
            page+=1
        if iso=="NZ" and where:
            index=1
        if iso=="ID" and page and page>=490:
            index=1
        source=sources[index]
        if page and "pages" in source and not source["pages"][0]<=page<=source["pages"][1]:
            raise RuntimeError("Unmatched locator for "+iso)
        link=source["url"]
        title=source["title"]
    suffix=f"#page={page}" if page else ""
    return {"source_url":link.split("#")[0]+suffix if page else link,"source_sha256":source["sha256"],
            "source_title":title,"page":page,"locator":where}


def indonesia_crosscheck(code):
    item = ID_STAGING["lines"].get(code)
    if not item:
        return None
    def link(which, page):
        src=ID_STAGING["sources"][which]
        return {"page":page,"url":src["url"].split("#")[0]+f"#page={page}","sha256":src["sha256"]}
    old=item["agreement_2017"]
    general=item["ordinary_2022"]
    return {
        "serial":item["serial"],
        "treaty":{**old,**link("schedule2017",old["page"])},
        "historical_ordinary":{**general,**link("bm2022",general["page"]),"use_for_pricing":False},
        "classification":link("pmk50",general["pmk50_page"]),
        "special":item.get("check_special_classification"),
        "current_ordinary_verified":False,
    }


def indonesia_quota(code,on):
    item=ID_TERMS["lines"][code]
    pool=ID_TERMS["pools"][item["pool"]]
    q={"page":item["page"],"url":locate("ID",item["page"])["source_url"],
       "serial":item["serial"],"group":item["group"],"pooled_codes":list(pool["codes"]),
       "pool_sources":[locate("ID",p)["source_url"] for p in sorted(pool["pages"]) if p!=item["page"]],
       "period":None,"scheduled_kg":None,"available_kg":None,"allocated_kg":None,
       "quota_removed":False,"in_quota":None,"out_quota":None,"use_for_pricing":False}
    if on.isoformat()>=ID_TERMS["entry"]:
        i=min(on.year-2023,10)
        kg=pool["kg"][i]
        q.update(period=ID_TERMS["periods"][i],scheduled_kg=kg,quota_removed=kg is None,
                 in_quota=item["in"][i],out_quota=None if kg is None else item["out"])
    return q


def country_codes():
    return tuple("UAE-"+x for x in AGREEMENTS)
