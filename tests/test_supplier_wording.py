"""Internal development examples, distinct from the 45 published reference checks.

Expectations were fixed after probing failures and before the repair. A quoted
number may be visible for inspection even when it cannot drive a decision.
"""
import json
from pathlib import Path

import pytest

from cepa.quotes import extract_terms

EXAMPLES = json.loads((Path(__file__).parent / "data/quote_terms.json").read_text("utf-8"))


@pytest.mark.parametrize("label,terms,expected", EXAMPLES, ids=[e[0] for e in EXAMPLES])
def test_supplier_calendar_commitments(label, terms, expected):
    quote = extract_terms(f"Total AED 124200. {terms} Signed UAE origin declaration attached.")
    usable_days = quote["lead_time_days"] if not quote["issues"] else None
    assert usable_days == expected, (label, quote["issues"], quote["evidence_spans"])
