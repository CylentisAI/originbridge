"""Re-run hand-authored expectations with an observable failure path.

The comparison data is a separate committed file. The tested code never writes
the expected results. This is an internal regression suite, not external validation.
"""
from __future__ import annotations

from collections import Counter
from datetime import date
import hashlib
import json
from pathlib import Path

from cepa.engine import evaluate_shipment
from cepa.models import BomLine, ShipmentInput
from cepa.quotes import extract_terms
from cepa.schedules import MANIFEST, lookup_tariff_8digit
from cepa.treaties import lookup_psr

FIXTURES = Path(__file__).parent / "data" / "reference_cases.json"


def _observe(topic, query):
    if topic == "schedule":
        result = lookup_tariff_8digit("UAE-" + query["market"], query["hs"], date.fromisoformat(query["on"]))
        return {"serial": result.serial, "page": result.page, "base": result.annex_base_pct,
                "pref": result.preferential_pct, "modality": result.modality}, result.source_url
    if topic == "origin_rule":
        _, rule = lookup_psr("UAE-" + query["market"], query["hs"])
        return {"ctc": rule.ctc_level, "logic": rule.logic, "fob": rule.rvc_fob_build_down_pct,
                "exw": rule.rvc_exw_or_buildup_pct}, rule.url
    if topic == "quote":
        reply = extract_terms(query["text"])
        return {"days": reply["lead_time_days"], "declaration_expiry": reply["origin_declaration_valid_until"],
                "attachment_claim": reply["origin_declaration_attached"], "flags": bool(reply["issues"])}, None
    if topic == "decision":
        ship = ShipmentInput(
            exporter_name="Test case", product_name="Serum", product_hs_code=query.get("hs", "33049990"),
            scenario_kind="sample", destination_corridor=query.get("corridor", "UAE-IN"),
            fob_value_aed=650000, ex_works_value_aed=620000, customs_value_aed=query.get("customs", 650000),
            assumed_surcharge_pct=10, assessment_date="2026-12-28", confirmed_final_manufacture_uae=True,
            manufacturing_operation=query.get("operation", "chemical_formulation_blending"),
            bom_lines=[BomLine(line_id="I1", description="Foreign input", hs_code=query.get("component_hs", "293690"),
                               origin_country=query.get("origin", "CN"), cost_aed=query["nom"], swappable=False)])
        verdict = evaluate_shipment(ship)
        _, rule = lookup_psr(ship.destination_corridor, ship.product_hs_code)
        return {"status": verdict.status, "rvc": round(verdict.best_rvc_pct, 6),
                "rule": verdict.best_rvc_required_pct, "duty": verdict.duty_at_stake_per_shipment_aed,
                "ctc": verdict.ctc_passed}, rule.url
    raise ValueError("Unsupported reference topic")


def compare(case, observer=_observe):
    expected = case["expected"]
    try:
        result, url = observer(case["topic"], case["input"])
        actual = {key: result[key] for key in expected}
        passed = bool(expected) and all(value == actual[key] and
                                      isinstance(value, bool) == isinstance(actual[key], bool)
                                      for key, value in expected.items())
    except Exception as exc:
        actual, passed, url = {"error": type(exc).__name__}, False, None
    return {**case, "observed": actual, "passed": passed, "url": url}


def run_checks():
    fixture = json.loads(FIXTURES.read_text(encoding="utf-8"))
    rows = [compare(case) for case in fixture["checks"]]
    if len({row["id"] for row in rows}) != len(rows) or not rows:
        raise ValueError("Empty suite or repeated reference ID")
    # Separate control demonstrates the scorer can reject a deliberate one-point error.
    first = fixture["checks"][0]
    control = compare({**first, "expected": {**first["expected"], "base": first["expected"]["base"] + 1}})
    failed = [r["id"] for r in rows if not r["passed"]]
    return {"available": True, "scope": fixture["scope"], "version": fixture["version"],
            "fixture_sha256": hashlib.sha256(json.dumps(fixture, sort_keys=True, separators=(",", ":")).encode()).hexdigest(),
            "manifest_version": MANIFEST["version"], "total_cases": len(rows), "passed": len(rows) - len(failed),
            "failed": failed, "negative_control_rejected": not control["passed"] and "error" not in control["observed"],
            "topics": dict(Counter(row["topic"] for row in rows)), "cases": rows}


if __name__ == "__main__":
    output = run_checks()
    print(json.dumps(output, ensure_ascii=True, indent=2))
    raise SystemExit(1 if output["failed"] or not output["negative_control_rejected"] else 0)
