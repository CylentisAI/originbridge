"""Typed, incremental revisions to the four shipping records.

Field changes do not grant authority to rewrite the cost sheet, raw evidence or an
existing time budget. Keep the previous value in the private decision record.
"""
from __future__ import annotations

from typing import Literal

from pydantic import Field

from cepa.controls import DOCS
from cepa.models import PageField, ShipmentInput, SourceInput
from cepa.schedules import calendar_day


class DocumentChange(SourceInput):
    kind: Literal["commercial_invoice", "packing_list", "bill_of_lading", "letter_of_credit"]
    index: int | None = Field(default=None, ge=0, le=79)
    doc_id: str = Field(min_length=1, max_length=120)
    evidence_status: Literal["fields", "draft", "issued"]
    source_page: int | None = Field(default=None, ge=1, le=9999)
    field_pages: dict[PageField, int] = Field(default_factory=dict)
    doc_hs_code: str | None = Field(default=None, max_length=20)
    doc_consignee: str | None = Field(default=None, max_length=180)
    doc_net_weight_kg: float | None = Field(default=None, gt=0, le=1e12)
    doc_value_aed: float | None = Field(default=None, gt=0, le=1e13)
    doc_incoterm: str | None = Field(default=None, max_length=32)
    doc_issue_date: str | None = None
    doc_expiry_date: str | None = None
    doc_issuer_name: str | None = Field(default=None, max_length=180)
    doc_origin_country: str | None = Field(default=None, pattern="^[A-Z]{2}$")


class DocumentFields(SourceInput):
    changes: list[DocumentChange] = Field(default_factory=list, max_length=12)
    consignee_name: str | None = Field(default=None, max_length=180)
    declared_net_weight_kg: float | None = Field(default=None, gt=0, le=1e12)
    declared_origin_country: str | None = Field(default=None, pattern="^[A-Z]{2}$")


class DocumentEdit(DocumentFields):
    revision: int = Field(ge=1)
    add_sample_fields: bool = False


def _set_fields(row, changes, history, prefix):
    for name, value in changes.items():
        if isinstance(value, str):
            value = value.strip()
        if row.get(name) == value:
            continue
        if value in (None, ""):
            raise ValueError("Correct the value from its source. Existing evidence cannot be cleared.")
        if name in ("doc_expiry_date", "doc_issue_date"):
            calendar_day(value)
        if name == "evidence_status" and value == "fields" and row.get(name) in ("draft", "issued"):
            raise ValueError("A draft needs an issued replacement before release.")
        history.append({"source": prefix, "field": name, "before": row.get(name), "after": value})
        row[name] = value


def revise_documents(
    shipment: ShipmentInput, change: DocumentFields, sample_documents=()
) -> tuple[ShipmentInput, list]:
    data = shipment.model_dump()
    sources = data["supporting_docs"]
    history, touched = [], set()
    if isinstance(change, DocumentEdit) and change.add_sample_fields:
        if not sample_documents or change.changes:
            raise ValueError("Only the early practice case can add its remaining sample rows.")
        for row in sample_documents:
            if not any(d["doc_type"] == row["doc_type"] for d in sources):
                sources.append(dict(row))
                history.append(
                    {
                        "source": row["doc_type"],
                        "field": "sample_fields",
                        "before": None,
                        "after": row["doc_id"],
                    }
                )
    for item in change.changes:
        if item.index is None:
            if any(d["doc_type"] == item.kind for d in sources):
                raise ValueError("Update the existing row for this document.")
            row = {
                "doc_type": item.kind,
                "text": "Exporter-entered document fields. Original held separately.",
            }
            sources.append(row)
        else:
            if item.index >= len(sources) or sources[item.index]["doc_type"] != item.kind:
                raise ValueError("Select a document from the current version.")
            row = sources[item.index]
        if id(row) in touched:
            raise ValueError("Edit each document only once per revision.")
        touched.add(id(row))
        updates = item.model_dump(exclude_unset=True, exclude={"index", "kind"})
        if item.kind != "commercial_invoice" and ({"doc_issuer_name", "doc_origin_country"} & updates.keys()):
            raise ValueError("Record the exporter and origin on the invoice.")
        if "field_pages" in updates:
            updates["field_pages"] = {**row.get("field_pages", {}), **updates["field_pages"]}
        _set_fields(row, updates, history, row.get("doc_id") or DOCS[item.kind])
    _set_fields(
        data,
        change.model_dump(exclude_unset=True, exclude={"changes", "revision", "add_sample_fields"}),
        history,
        "Shipment",
    )
    if not history:
        raise ValueError("Enter a change before rechecking the documents.")
    return ShipmentInput.model_validate(data), history
