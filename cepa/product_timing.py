"""Compare a lot's pinned inputs with dated catalogue entries without repricing the lot."""
from __future__ import annotations

from datetime import date
import json

from cepa import passports


def for_case(db, owner, key, day):
    row = db.execute(
        """SELECT p.product, p.version,
        json_extract(c.record,'$.shipment.shipment_id') AS reference,
        COALESCE(json_extract(c.record,'$.shipment.expected_shipment_date'),
                 json_extract(c.record,'$.ship_by')) AS due
        FROM ob_product_cases p JOIN ob_cases c ON c.id=p.case_id AND c.owner=p.owner
        WHERE p.owner=? AND p.case_id=?""",
        (owner, key),
    ).fetchone()
    if row is None:
        return None
    passports._check_chain(db, owner, row["product"])
    assigned = passports._row(db, owner, row["product"], row["version"])
    return describe(db, assigned, day, row["due"], row["reference"])


def describe(db, row, day, due, reference):
    """Version in force today and on the declared dispatch date.

    An outcome edition alone cannot change manufacturing facts. Avoid a
    misleading risk alert on an otherwise identical archived snapshot.
    """
    current = day.isoformat()
    if isinstance(due, date):
        due = due.isoformat()
    owner, product = row["owner"], row["id"]
    versions = db.execute(
        """SELECT version, effective, digest FROM ob_versions
           WHERE owner=? AND product=? AND effective<=? ORDER BY version DESC""",
        (owner, product, max(due or current, current)),
    ).fetchall()
    issued = next((v for v in versions if v["effective"] <= current), None)
    if not issued:
        raise ValueError("No effective product edition on this date.")
    selected = row["version"]
    expected = versions[0] if due and due >= current else issued
    later = [v for v in (issued, expected) if v["version"] > selected]
    later = {v["version"]: v for v in later}
    timing = {
        "product": product,
        "sku": row["sku"],
        "shipment": reference,
        "due": due,
        "version": selected,
        "effective": row["effective"],
        "basis": row["digest"],
        "current": issued["version"],
        "expected": expected["version"],
        "changes": [],
    }
    if later:
        saved = json.loads(row["data"])
        for version, value in later.items():
            other = passports._row(db, owner, product, version)
            new = json.loads(other["data"])
            fields = [
                item["field"]
                for item in passports._compare(saved, new)
                if item["field"].split(".", 1)[0] not in {"outcome", "reviewed_pack", "review"}
                and item["field"] != "shipment.assessment_date"
            ]
            timing["changes"].append(
                {
                    "version": version,
                    "effective": value["effective"],
                    "digest": value["digest"],
                    "scheduled": value["effective"] > current,
                    "fields": fields,
                    "reason": new["reason"],
                }
            )
    return timing


def explain(timing):
    """Keep lot identity and catalogue version explicit in both languages."""
    sku = timing["sku"]
    name = timing["shipment"]
    used = timing["version"]
    current = timing["current"]
    en = [f"{sku} · {name} uses v{used}. Current passport v{current}."]
    ar = [f"{sku} · الشحنة {name} تعتمد الإصدار {used}. الجواز الحالي بالإصدار {current}."]
    for change in timing["changes"]:
        version = change["version"]
        on = change["effective"]
        due = timing["due"]
        if change["scheduled"]:
            en.append(f"v{version} is scheduled for {on}, by dispatch on {due}.")
            ar.append(f"يسري الإصدار {version} في {on} بحلول موعد الشحن {due}.")
        else:
            en.append(f"v{version} took effect on {on}.")
            ar.append(f"سَرَى الإصدار {version} في {on}.")
    if timing["changes"]:
        en.append("Compare the two editions before release. This lot has not switched versions.")
        ar.append("قارن الإصدارات قبل الإفراج. لم يتغير إصدار الشحنة تلقائيًا.")
    return " ".join(en), " ".join(ar)


def warning(db, row, day, due, reference):
    timing = describe(db, row, day, due, reference)
    if not timing["changes"]:
        return None
    en, ar = explain(timing)
    return {**timing, "en": en, "ar": ar}
