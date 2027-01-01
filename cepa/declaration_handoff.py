"""Resolve declaration requests on the same case, material and evidence.

A product expiry warning and a reviewer finding can coexist. Once the owner
opens the correction, the controlled reviewer route has exclusive access for
that material. The prior message history and original declarations survive.
"""
from __future__ import annotations

from cepa import ops_store as st

NOTICE = (
    "A reviewer is checking this declaration. Use Review for the original, any disputed evidence and a replacement. The previous shipment stays on file.",
    "يراجع المدقّق هذا الإقرار. استخدم المراجعة لفحص الأصل والأدلة المتعارضة وإرسال البديل. يبقى سجل الشحنة السابقة محفوظاً.",
)


def contested(db, owner, case, line):
    if not case or case.get("target_line_id") != line:
        return False
    if not case.get("seal_hash"):
        correction = case.get("correction") or {}
        return any(r["id"] == "declaration" for r in correction.get("issues", []))
    from cepa import review_store

    key = case["case_id"]
    # A pending private finding temporarily holds the competing permission.
    # The exporter decides whether or not to open the correction.
    for item in review_store.issues(db, owner=owner, case_id=key):
        if (
            item["status"] == "requested"
            and item["version"] == case["version"]
            and item["item"] == "declaration"
            and item["line_id"] == line
        ):
            grant = review_store.by_owner(db, owner=owner, case_id=key, grant_id=item["grant_id"])
            if review_store.active(grant):
                return True
    return False


def _requests(db, owner, key, line):
    from cepa import product_renewal as renewal

    for req in db.execute(
        """SELECT n.* FROM ob_renewals n JOIN ob_versions v
                    ON n.owner=v.owner AND n.version=v.version AND n.product=v.product
                    WHERE n.owner=? AND coalesce(n.case_id,json_extract(v.data,'$.case_id'))=?
                    ORDER BY n.rowid""",
        (owner, key),
    ).fetchall():
        claim = renewal._check_request(req)
        if claim["line"] == line:
            yield req


def transfer(db, owner, case):
    """Inside the original reopen transaction, including original file returns."""
    from cepa import product_renewal as renewal

    key = case["case_id"]
    line = case["target_line_id"]
    if not contested(db, owner, case, line):
        return
    for req in _requests(db, owner, key, line):
        if req["state"] == "waiting":
            renewal._retire(db, owner, req, state="review_route")


def earlier(db, owner, case, item):
    """Return only unresolved, source-bound prior discrepancies to the owner.

    A second positive reply in an unrelated route cannot erase them. An older
    conflict already resolved against the same signed correction is outside
    this new decision. Never forward supplier details to a review guest.
    """
    from cepa import product_renewal as renewal

    if not item or item.get("item") != "declaration":
        return []
    resolved = set(item.get("previously_resolved", []))
    entries = []
    for req in _requests(db, owner, case["case_id"], item["line_id"]):
        for receipt in renewal._checked(db, owner, req):
            if receipt["status"] in {"incomplete", "conflict"} and receipt["digest"] not in resolved:
                entries.append(
                    {
                        "product": req["product"],
                        "request": req["id"],
                        **{
                            k: receipt.get(k)
                            for k in (
                                "id",
                                "supplier_id",
                                "received_at",
                                "status",
                                "digest",
                                "reference",
                                "page",
                                "conflicts",
                                "missing",
                                "file_hash",
                                "size",
                                "via",
                                "source",
                                "cover_sha256",
                                "valid_until",
                            )
                        },
                    }
                )
    return entries


def fingerprint(records):
    return st.digest([r["digest"] for r in records]) if records else None
