"""Private evidence for new shipment assumptions, independent of retrospective actuals.

A citation is an exporter attestation. A matching file adds an integrity check,
never issuer authentication or customs, banking or procurement authority.
"""
from __future__ import annotations

import base64
import binascii
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import re
from typing import Literal

from pydantic import Field

from cepa import evidence_reader, ops_store as store, outcome_evidence as ev
from cepa.models import SourceInput
from cepa.schedules import calendar_day


SCHEMA = """
CREATE TABLE IF NOT EXISTS ob_lot_facts (
    owner TEXT NOT NULL REFERENCES ob_workspace(owner) ON DELETE CASCADE,
    case_id TEXT PRIMARY KEY REFERENCES ob_cases(id) ON DELETE CASCADE,
    product TEXT NOT NULL, edition INTEGER NOT NULL, digest TEXT NOT NULL,
    data TEXT NOT NULL, valuation BLOB, production BLOB
);
"""
MAX_FILE = 512 * 1024
KINDS = ("valuation", "production")
VALUE = re.compile(r"^(?:declared customs value|customs value|القيمة الجمركية(?: المصرح بها)?)\s*[:=|]\s*(.*)$")
MADE = re.compile(r"^(?:final (?:manufacture|manufacturing|production) in (?:the )?(?:uae|united arab emirates)|"
                  r"(?:التصنيع|الإنتاج) النهائي في (?:دولة )?الإمارات(?: العربية المتحدة)?)\s*[:=|]\s*(.*)$")
SHIP = re.compile(r"^(?:shipment(?: (?:id|reference|ref))?|مرجع الشحنة|رقم الشحنة|الشحنة)\s*[:=|·]\s*(.*)$")


class Original(SourceInput):
    name: str = Field(min_length=1,max_length=180)
    page: int = Field(ge=1,le=12)
    content: str = Field(min_length=1,max_length=699052)


class Citation(SourceInput):
    issuer: str = Field(min_length=2,max_length=128)
    reference: str = Field(min_length=2,max_length=96)
    issued_on: str = Field(max_length=10)
    excerpt: str = Field(min_length=10,max_length=2400)
    original: Original | None = None


class Confirmation(SourceInput):
    confirmed: bool
    as_of: str = Field(max_length=10)
    shipment_id: str = Field(min_length=3,max_length=96)
    customs_value_aed: float = Field(ge=0.01,le=1e13)
    assumed_surcharge_pct: float = Field(ge=0,le=100)
    confirmed_final_manufacture_uae: bool
    valuation: Citation
    production: Citation


class Supplement(SourceInput):
    product: str
    version: int = Field(ge=1)
    case_id: str
    facts: Confirmation


class Download(SourceInput):
    product: str
    case_id: str
    kind: Literal["valuation","production"]
    digest: str = Field(pattern=r"^[a-f0-9]{64}$")


def _token(text, token):
    """Do not match SHIP-1 inside SHIP-10, SHIP-1.23 or SHIP-1/A."""
    return bool(re.search(r"(?<![\w./-])"+re.escape(ev.clean(token))+r"(?![\w./-])",text))


def _lines(text):
    return [ev.clean(line) for line in text.splitlines() if line.strip()]


def _values(lines, shipment, kind, amounts):
    """Read narrow, explicit labels. A freight total or a UAE address cannot stand in."""
    linked=False
    found=False
    for line in lines:
        if ref:=SHIP.fullmatch(line):
            if ref[1]!=ev.clean(shipment):
                raise ValueError("This record identifies a different shipment. Use a single-lot record.")
            linked=True
        if m:=VALUE.fullmatch(line):
            unit=ev.MONEY_LINE.fullmatch(m[1])
            if (not unit or (unit[1] or unit[4]) not in {"aed","د.إ","درهم","درهم إماراتي"} or
                    Decimal((unit[2] or unit[3]).replace(",",""))!=amounts["valuation"]):
                raise ValueError("Customs value must agree exactly with the cited AED amount.")
            found |= kind=="valuation"
        if m:=MADE.fullmatch(line):
            if m[1] not in (ev.YES if amounts["production"] else ev.NO):
                raise ValueError("The final manufacturing declaration disagrees with the selected answer.")
            found |= kind=="production"
    if not linked:
        raise ValueError("Include the shipment reference on its own labelled Shipment line.")
    if not found:
        raise ValueError("Include a separate line for Customs value in AED or Final manufacture in UAE with yes or no.")


def _citation(source, kind, shipment, amounts, day):
    ref,issuer=source.reference.strip(),source.issuer.strip()
    ev.validate_text(ref,issuer)
    if (len(ref)<2 or len(issuer)<2 or not any(c.isalnum() for c in ref) or
            not any(c.isalnum() for c in issuer) or ev.clean(ref)==ev.clean(shipment)):
        raise ValueError("Identify the issuer and its record separately from the shipment reference.")
    if calendar_day(source.issued_on)>day:
        raise ValueError("A future document cannot substantiate today's shipment facts.")
    if evidence_reader.UNSAFE.search(source.excerpt):
        raise ValueError("Remove hidden characters from the source excerpt.")
    lines=_lines(source.excerpt)
    text="\n".join(lines)
    if not all(_token(text,s) for s in (ref,shipment,source.issued_on)):
        raise ValueError("Quote the exact shipment, record reference and issue date (YYYY-MM-DD) in the excerpt.")
    _values(lines,shipment,kind,amounts)
    raw=None
    record={**source.model_dump(exclude={"original"}),"issuer":issuer,"reference":ref,"original":None}
    if file:=source.original:
        name=evidence_reader.safe_name(file.name)
        if Path(name).suffix.casefold() not in evidence_reader.TEXT | {".pdf"}:
            raise ValueError("Attach UTF-8 text or a searchable PDF, up to 512 KiB per source.")
        try:
            raw=base64.b64decode(file.content,validate=True)
        except (binascii.Error,ValueError) as err:
            raise ValueError("Attach a complete readable source file.") from err
        if not 0<len(raw)<=MAX_FILE:
            raise ValueError("Use up to 512 KiB per source.")
        pages=evidence_reader.extract(raw,name)
        # Whole lines on one cited page, not substrings or observations assembled
        # across multiple documents. Scan other pages for conflicting statements.
        if file.page>len(pages) or "\n"+text+"\n" not in "\n"+"\n".join(_lines(pages[file.page-1]))+"\n":
            raise ValueError("Use consecutive complete lines from the cited page of the original.")
        _values(_lines("\n".join(pages)),shipment,kind,amounts)
        record["original"]={"name":name,"page":file.page,"sha256":hashlib.sha256(raw).hexdigest(),"bytes":len(raw)}
    return record,raw


def check(facts, data, day, baseline):
    """Return a validated private record plus originals. Does not alter the source product."""
    if not facts.confirmed or calendar_day(facts.as_of)!=day or facts.shipment_id!=data["shipment_id"]:
        raise ValueError("Confirm the fresh records for this shipment and today's business date.")
    if facts.assumed_surcharge_pct and data["destination_corridor"]!="UAE-IN":
        raise ValueError("The optional surcharge on basic duty applies only to India scenarios.")
    amount=Decimal(str(facts.customs_value_aed))
    if amount!=amount.quantize(Decimal(".01")):
        raise ValueError("Use no more than two decimals for the AED customs value.")
    previous={ev.clean(d["doc_id"]) for d in baseline["supporting_docs"]}
    previous.add(ev.clean(baseline["shipment_id"]))
    sources,files={},{}
    amounts={"valuation":amount,"production":facts.confirmed_final_manufacture_uae}
    for kind in KINDS:
        source=getattr(facts,kind)
        if ev.clean(source.reference) in previous:
            raise ValueError("Cite a fresh source for this shipment instead of a prior invoice or document.")
        sources[kind],files[kind]=_citation(source,kind,facts.shipment_id,amounts,day)
    result=facts.model_dump(exclude=set(KINDS))
    result.update(sources)
    result.update({k:data[k] for k in ("destination_corridor","product_hs_code","expected_shipment_date")})
    return result,files


def apply(data, record):
    return {**data,**{k:record[k] for k in (
        "customs_value_aed","assumed_surcharge_pct","confirmed_final_manufacture_uae")}}


def _digest(owner,key,record):
    return store.digest(["passport-lot/v1",owner,key,record])


def retain(db,owner,case,passport,record,files):
    key=case["case_id"]
    item={**record,"case_id":key,"product":passport["id"],"edition":passport["version"],
          "basis":passport["digest"],"assessment_digest":store.digest(case["original_shipment"])}
    digest=_digest(owner,key,item)
    db.execute("INSERT INTO ob_lot_facts VALUES(?,?,?,?,?,?,?,?)",
               (owner,key,item["product"],item["edition"],digest,store.canonical(item),
                files["valuation"],files["production"]))
    store.record(db,owner,"shipment_facts",{"name":"Exporter-confirmed planning inputs","digest":digest,
                 "edition":item["edition"]},subject=passport["id"],case_id=key)


def records(db,owner,product):
    # Only the private passport gets this history. No file contents, pasted
    # passages or copied assumptions go into a case message or public panel.
    # Deleting the catalogue leaves independent shipment files with the owner.
    # Relinking that same lot can expose its original sources, never another lot.
    rows=db.execute("""SELECT f.case_id,f.digest,f.data FROM ob_lot_facts f
             JOIN ob_product_cases pc ON pc.case_id=f.case_id AND pc.owner=f.owner
             WHERE f.owner=? AND pc.product=?""",(owner,product))
    result={}
    for row in rows:
        key=row["case_id"]
        try:
            item=json.loads(row["data"])
        except (ValueError,TypeError):
            item=None
        if not isinstance(item,dict) or _digest(owner,key,item)!=row["digest"] or item.get("case_id")!=key:
            result[key]={"held":True}
        else:
            result[key]={**item,"digest":row["digest"]}
    return result


def download(db,owner,payload):
    kind=payload.kind
    row=db.execute("""SELECT f.* FROM ob_lot_facts f
                JOIN ob_product_cases pc ON pc.owner=f.owner AND pc.case_id=f.case_id
                WHERE f.owner=? AND f.case_id=? AND pc.product=?""",
                   (owner,payload.case_id,payload.product)).fetchone()
    if not row or not row[kind]:
        raise ValueError("Choose a private source file attached to this shipment.")
    item=records(db,owner,payload.product).get(payload.case_id)
    if not item or item.get("held") or item["digest"]!=payload.digest:
        raise ValueError("Verify the retained shipment record before downloading its source.")
    meta=item[kind]["original"]
    if (not meta or
            hashlib.sha256(row[kind]).hexdigest()!=meta["sha256"]):
        raise ValueError("Source integrity check failed. Use the original document for review.")
    return {"name":meta["name"],"content":base64.b64encode(row[kind]).decode("ascii"),"sensitive":True}
