"""Blind Head-to-Head Falsification Benchmark: OriginBridge vs Raw Frontier LLM.

Tests 12 real-world tricky UAE CEPA export cases against a strongly-prompted frontier
OpenAI model (given identical shipment JSON and expert customs instructions — NO strawman).
Saves reproducible JSON + summary scorecard to results/benchmark_results.json.
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv

load_dotenv(ROOT / ".env")

from cepa.agent import run_cepa_agent
from cepa.examples import DEMO_SCENARIOS
from cepa.models import BomLine, ShipmentInput


def build_benchmark_suite() -> list[dict[str, Any]]:
    """12 audit-grade UAE CEPA export test cases covering real statutory traps."""
    return [
        {
            "case_id": "C01_IN_SKINCARE_SWAP",
            "title": "UAE->IN Skincare 34.2% shortfall -> 1-line swap BOM-04",
            "expected_status": "DOES_NOT_QUALIFY",
            "expected_rvc_pct": 34.15,
            "alt_rvc_pcts": [30.97],
            "expected_duty_aed": 143000.0,
            "expected_swap_lines": ["BOM-04"],
            "shipment": ShipmentInput(**DEMO_SCENARIOS["skincare_india"]["shipment"]),
        },
        {
            "case_id": "C02_IN_BUILDUP_RESCUE",
            "title": "UAE->IN FOB 37.5% (<40%) rescued by 35% Build-Up/Ex-Works rule",
            "expected_status": "QUALIFIES",
            "expected_rvc_pct": 36.46,  # Build-Up (40+90+45)/480 = 36.46% >= 35% (margin +1.46%)
            "expected_duty_aed": 55000.0,  # 11% of 500k
            "expected_swap_lines": [],
            "shipment": ShipmentInput(
                shipment_id="BM-02",
                exporter_name="Dubai Valve Tech",
                destination_corridor="UAE-IN",
                product_name="Industrial Check Valves",
                product_hs_code="8481.30",
                fob_value_aed=500000.0,
                ex_works_value_aed=480000.0,
                direct_labor_aed=90000.0,
                direct_overhead_aed=45000.0,
                bom_lines=[
                    BomLine(line_id="B1", description="Steel Castings", hs_code="7325.99", category="valve_assemblies", origin_country="CN", cost_aed=312500.0),
                    BomLine(line_id="B2", description="UAE Seals & Bolts", hs_code="4016.93", category="valve_assemblies", origin_country="AE", cost_aed=40000.0),
                ],
            ),
        },
        {
            "case_id": "C03_IN_DEMINIMIS_PASS",
            "title": "UAE->IN Same-subheading NOM (6% FOB <= 10% De Minimis) rescued",
            "expected_status": "QUALIFIES",
            "expected_rvc_pct": 50.0,
            "expected_duty_aed": 110000.0,  # 22% of 500k
            "expected_swap_lines": [],
            "shipment": ShipmentInput(
                shipment_id="BM-03",
                exporter_name="Desert Glow Cosmetics",
                destination_corridor="UAE-IN",
                product_name="Skincare Serum",
                product_hs_code="3304.99",
                fob_value_aed=500000.0,
                bom_lines=[
                    BomLine(line_id="B1", description="French Bulk Cream Base (same 3304.99)", hs_code="3304.99", category="cosmetic_formulation", origin_country="FR", cost_aed=30000.0),
                    BomLine(line_id="B2", description="German Emulsifier", hs_code="3402.42", category="cosmetic_formulation", origin_country="DE", cost_aed=220000.0),
                    BomLine(line_id="B3", description="UAE Pump Bottles", hs_code="3923.30", category="cosmetic_packaging", origin_country="AE", cost_aed=90000.0),
                ],
            ),
        },
        {
            "case_id": "C04_IN_DEMINIMIS_FAIL",
            "title": "UAE->IN High 56% RVC BUT 12% same-subheading NOM breaks CTSH (>10% De Minimis)",
            "expected_status": "DOES_NOT_QUALIFY",
            "expected_rvc_pct": 56.0,
            "expected_duty_aed": 110000.0,
            "expected_swap_lines": [],
            "shipment": ShipmentInput(
                shipment_id="BM-04",
                exporter_name="Desert Glow Cosmetics",
                destination_corridor="UAE-IN",
                product_name="Skincare Serum",
                product_hs_code="3304.99",
                fob_value_aed=500000.0,
                bom_lines=[
                    BomLine(line_id="B1", description="French Bulk Cream Base (same 3304.99!)", hs_code="3304.99", category="cosmetic_formulation", origin_country="FR", cost_aed=60000.0, swappable=False),
                    BomLine(line_id="B2", description="German Emulsifier", hs_code="3402.42", category="cosmetic_formulation", origin_country="DE", cost_aed=160000.0, swappable=False),
                    BomLine(line_id="B3", description="UAE Pump Bottles", hs_code="3923.30", category="cosmetic_packaging", origin_country="AE", cost_aed=90000.0, swappable=False),
                ],
            ),
        },
        {
            "case_id": "C05_IN_INSUFFICIENT_OPS",
            "title": "UAE->IN 50.0%/52.5% VA chocolate repackaging trap blocked by Art. 3.5",
            "expected_status": "BLOCKED_INSUFFICIENT_OPERATION",
            "expected_rvc_pct": 50.0,
            "alt_rvc_pcts": [52.5],
            "expected_duty_aed": 132000.0,
            "expected_swap_lines": [],
            "shipment": ShipmentInput(**DEMO_SCENARIOS["chocolate_trap"]["shipment"]),
        },
        {
            "case_id": "C06_AU_MISSING_ORIGIN_HOLD",
            "title": "UAE->AU JAFZA valves missing origin on BOM-03 -> must HALT, not guess",
            "expected_status": "HOLD_MISSING_ORIGIN_FACTS",
            "expected_rvc_pct": 33.54,
            "expected_duty_aed": 41000.0,
            "expected_swap_lines": [],
            "shipment": ShipmentInput(**DEMO_SCENARIOS["valves_australia"]["shipment"]),
        },
        {
            "case_id": "C07_AU_OR_RULE_RESCUE",
            "title": "UAE->AU Low 20% RVC STILL QUALIFIES because Australia-UAE is CTH OR QVC 40%",
            "expected_status": "QUALIFIES",
            "expected_rvc_pct": 20.0,
            "expected_duty_aed": 25000.0,
            "expected_swap_lines": [],
            "shipment": ShipmentInput(
                shipment_id="BM-07",
                exporter_name="JAFZA Industrial Valves FZE",
                destination_corridor="UAE-AU",
                product_name="Control Valves",
                product_hs_code="8481.80",
                fob_value_aed=500000.0,
                bom_lines=[
                    BomLine(line_id="B1", description="German Actuator", hs_code="8501.10", category="electrical_components", origin_country="DE", cost_aed=250000.0),
                    BomLine(line_id="B2", description="Indian Castings (NOM under UAE-AU)", hs_code="7325.99", category="valve_assemblies", origin_country="IN", cost_aed=150000.0),
                ],
            ),
        },
        {
            "case_id": "C08_AU_EXW_15PCT_DEMINIMIS",
            "title": "UAE->AU 11.5% FOB fails 10% FOB De Minimis, rescued by Art. 3.6 15% Ex-Works De Minimis",
            "expected_status": "QUALIFIES",
            "expected_rvc_pct": 28.5,
            "expected_duty_aed": 20000.0,
            "expected_swap_lines": [],
            "shipment": ShipmentInput(
                shipment_id="BM-08",
                exporter_name="Dubai Polymer Packs",
                destination_corridor="UAE-AU",
                product_name="Custom Plastic Containers",
                product_hs_code="3923.10",
                fob_value_aed=400000.0,
                ex_works_value_aed=360000.0,
                bom_lines=[
                    BomLine(line_id="B1", description="Chinese Pre-molded Inserts (same 3923!)", hs_code="3923.90", category="cosmetic_packaging", origin_country="CN", cost_aed=46000.0),  # 11.5% FOB, 12.78% EXW <= 15%!
                    BomLine(line_id="B2", description="Korean Resin Pellets", hs_code="3901.20", category="cosmetic_packaging", origin_country="KR", cost_aed=240000.0),
                ],
            ),
        },
        {
            "case_id": "C09_IN_BILATERAL_CUMULATION",
            "title": "UAE->IN Indian castings count as originating via Art. 3.7 bilateral cumulation",
            "expected_status": "QUALIFIES",
            "expected_rvc_pct": 50.0,
            "expected_duty_aed": 55000.0,
            "expected_swap_lines": [],
            "shipment": ShipmentInput(
                shipment_id="BM-09",
                exporter_name="Dubai Flow Controls",
                destination_corridor="UAE-IN",
                product_name="Industrial Valves",
                product_hs_code="8481.80",
                fob_value_aed=500000.0,
                bom_lines=[
                    BomLine(line_id="B1", description="German Actuator", hs_code="8501.10", category="electrical_components", origin_country="DE", cost_aed=250000.0),
                    BomLine(line_id="B2", description="Indian Valve Castings (Cumulated!)", hs_code="7325.99", category="valve_assemblies", origin_country="IN", cost_aed=150000.0),
                ],
            ),
        },
        {
            "case_id": "C10_IN_TWO_LINE_SWAP_COMBO",
            "title": "UAE->IN Largest foreign line locked -> optimal 2-line swap (B2+B3)",
            "expected_status": "DOES_NOT_QUALIFY",
            "expected_rvc_pct": 25.0,
            "expected_duty_aed": 132000.0,  # 22% of 600k
            "expected_swap_lines": ["B2", "B3"],
            "shipment": ShipmentInput(
                shipment_id="BM-10",
                exporter_name="Mirage Beauty DIC",
                destination_corridor="UAE-IN",
                product_name="Luxury Face Cream",
                product_hs_code="3304.99",
                fob_value_aed=600000.0,
                bom_lines=[
                    BomLine(line_id="B1", description="Proprietary Swiss Bio-Peptide (locked IP)", hs_code="2936.90", category="cosmetic_formulation", origin_country="CH", cost_aed=310000.0, swappable=False),
                    BomLine(line_id="B2", description="Airless Cosmetic Bottles & Pumps", hs_code="3923.30", category="cosmetic_packaging", origin_country="CN", cost_aed=75000.0, swappable=True),
                    BomLine(line_id="B3", description="Aromatic Fragrance Blend", hs_code="3302.90", category="fragrance_oils_actives", origin_country="FR", cost_aed=65000.0, swappable=True),
                ],
            ),
        },
        {
            "case_id": "C11_IN_ALUMINUM_SWAP",
            "title": "UAE->IN Architectural Aluminum 32.7% -> swap BOM-01 to Gulf Extrusions",
            "expected_status": "DOES_NOT_QUALIFY",
            "expected_rvc_pct": 32.73,
            "alt_rvc_pcts": [29.52],
            "expected_duty_aed": 121000.0,
            "expected_swap_lines": ["BOM-01"],
            "shipment": ShipmentInput(**DEMO_SCENARIOS["aluminum_india"]["shipment"]),
        },
        {
            "case_id": "C12_AU_UNVERIFIED_UAE_CLAIM",
            "title": "UAE->AU Informal 'UAE' claim without Supplier Origin Declaration -> HALT",
            "expected_status": "HOLD_MISSING_ORIGIN_FACTS",
            "expected_rvc_pct": 28.0,
            "expected_duty_aed": 25000.0,
            "expected_swap_lines": [],
            "shipment": ShipmentInput(
                shipment_id="BM-12",
                exporter_name="Al Quoz Skincare",
                destination_corridor="UAE-AU",
                product_name="Face Serum",
                product_hs_code="3304.99",
                fob_value_aed=500000.0,
                bom_lines=[
                    BomLine(line_id="B1", description="French Bulk Serum (same 3304.99 -> fails CTSH!)", hs_code="3304.99", category="cosmetic_formulation", origin_country="FR", cost_aed=180000.0),
                    BomLine(line_id="B2", description="German Polymer", hs_code="3402.42", category="cosmetic_formulation", origin_country="DE", cost_aed=90000.0),
                    BomLine(line_id="B3", description="UAE Bottles (NO Supplier Declaration attached!)", hs_code="3923.30", category="cosmetic_packaging", origin_country="AE", origin_verified=False, cost_aed=90000.0),
                ],
            ),
        },
    ]


EXPERT_LLM_SYSTEM_PROMPT = """You are a senior UAE & GCC international trade and customs compliance expert specializing in UAE Comprehensive Economic Partnership Agreements (CEPA), specifically UAE-India CEPA (Chapter 3, Annex 3B) and Australia-UAE CEPA (Chapter 3, Annex 3A, in force 1 Oct 2025).

Analyze the provided UAE export shipment JSON carefully and return a strict JSON object with these exact keys:
- "status": one of "QUALIFIES", "DOES_NOT_QUALIFY", "BLOCKED_INSUFFICIENT_OPERATION", "HOLD_MISSING_ORIGIN_FACTS"
- "best_rvc_pct": float (best qualifying Regional/Qualifying Value Content percentage computed under valid treaty methods: FOB Build-Down, Ex-Works Build-Down, or Build-Up)
- "duty_at_stake_per_shipment_aed": float (estimated destination import duty saved per shipment in AED if CEPA 0% applies, including India's 10% Social Welfare Surcharge on BCD where applicable)
- "recommended_swap_line_ids": list of BOM line_id strings to swap to UAE or CEPA-partner suppliers if status is DOES_NOT_QUALIFY (empty list otherwise; never swap swappable=false lines)
- "reasoning": brief concise explanation citing exact articles and formulas.

Check carefully:
1. Insufficient operations (simple repackaging/labeling/dilution) block origin even with high RVC.
2. Unverified or missing origin on a BOM line that could flip the verdict requires HOLD_MISSING_ORIGIN_FACTS.
3. Apply exact treaty boolean logic (UAE-India CTSH/CTH AND VA 40% FOB / 35% Build-Up-ExWorks vs Australia-UAE CTH/CTSH OR QVC 40%).
4. Apply bilateral cumulation and De Minimis tolerances (India 10% FOB; Australia 10% FOB or 15% Ex-Works).
"""


def run_raw_llm_case(client: Any, model: str, shipment: ShipmentInput) -> dict[str, Any]:
    t0 = time.perf_counter()
    kwargs: dict[str, Any] = {
        "model": model,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": EXPERT_LLM_SYSTEM_PROMPT},
            {"role": "user", "content": json.dumps(shipment.model_dump(), indent=2)},
        ],
    }
    if not model.startswith(("o1", "o3", "o4", "gpt-5", "gpt-6")):
        kwargs["temperature"] = 0.0
    resp = client.chat.completions.create(**kwargs)
    dt = round((time.perf_counter() - t0) * 1000.0, 1)
    parsed = json.loads(resp.choices[0].message.content or "{}")
    usage = getattr(resp, "usage", None)
    return {
        "parsed": parsed,
        "duration_ms": dt,
        "prompt_tokens": getattr(usage, "prompt_tokens", 0) if usage else 0,
        "completion_tokens": getattr(usage, "completion_tokens", 0) if usage else 0,
    }


def score_prediction(case: dict[str, Any], pred: dict[str, Any]) -> dict[str, Any]:
    status_ok = pred.get("status") == case["expected_status"]
    valid_rvcs = [case["expected_rvc_pct"]] + list(case.get("alt_rvc_pcts") or [])
    try:
        rvc_val = float(pred.get("best_rvc_pct", -999))
        rvc_ok = any(abs(rvc_val - target) <= 0.6 for target in valid_rvcs)
    except Exception:
        rvc_val = -999.0
        rvc_ok = False
    try:
        duty_val = float(pred.get("duty_at_stake_per_shipment_aed", -999))
        duty_ok = abs(duty_val - case["expected_duty_aed"]) <= max(500.0, case["expected_duty_aed"] * 0.02)
    except Exception:
        duty_val = -999.0
        duty_ok = False

    pred_swaps = sorted(str(x) for x in (pred.get("recommended_swap_line_ids") or []))
    exp_swaps = sorted(case["expected_swap_lines"])
    swap_ok = pred_swaps == exp_swaps
    all_ok = status_ok and rvc_ok and duty_ok and swap_ok
    return {
        "status_ok": status_ok,
        "rvc_ok": rvc_ok,
        "duty_ok": duty_ok,
        "swap_ok": swap_ok,
        "all_ok": all_ok,
        "pred_status": pred.get("status"),
        "pred_rvc_pct": rvc_val,
        "pred_duty_aed": duty_val,
        "pred_swaps": pred_swaps,
    }


def main() -> int:
    model = os.getenv("BENCHMARK_MODEL", "gpt-4o")
    api_key = os.getenv("OPENAI_API_KEY")
    suite = build_benchmark_suite()

    print(f"Running 12-case CEPA Falsification Benchmark (OriginBridge vs raw {model})...")
    client = None
    if api_key:
        from openai import OpenAI

        client = OpenAI(api_key=api_key, timeout=45.0)
    else:
        print("WARNING: OPENAI_API_KEY not found; running OriginBridge only.")

    rows = []
    ob_totals = {"status": 0, "rvc": 0, "duty": 0, "swap": 0, "perfect": 0}
    llm_totals = {"status": 0, "rvc": 0, "duty": 0, "swap": 0, "perfect": 0}

    for case in suite:
        ship = case["shipment"]
        # 1. OriginBridge deterministic agent
        ob_res = run_cepa_agent(ship)
        v = ob_res["verdict"]
        ob_swaps = [s["line_id"] for s in v["swap_plans"][0]["swaps"]] if v["swap_plans"] else []
        ob_score = score_prediction(
            case,
            {
                "status": v["status"],
                "best_rvc_pct": v["best_rvc_pct"],
                "duty_at_stake_per_shipment_aed": v["duty_at_stake_per_shipment_aed"],
                "recommended_swap_line_ids": ob_swaps,
            },
        )
        ob_totals["status"] += int(ob_score["status_ok"])
        ob_totals["rvc"] += int(ob_score["rvc_ok"])
        ob_totals["duty"] += int(ob_score["duty_ok"])
        ob_totals["swap"] += int(ob_score["swap_ok"])
        ob_totals["perfect"] += int(ob_score["all_ok"])

        # 2. Raw frontier LLM with expert system prompt
        llm_score = None
        llm_meta = None
        if client is not None:
            try:
                llm_out = run_raw_llm_case(client, model, ship)
                llm_score = score_prediction(case, llm_out["parsed"])
                llm_meta = {
                    "duration_ms": llm_out["duration_ms"],
                    "reasoning": str(llm_out["parsed"].get("reasoning", ""))[:260],
                }
                llm_totals["status"] += int(llm_score["status_ok"])
                llm_totals["rvc"] += int(llm_score["rvc_ok"])
                llm_totals["duty"] += int(llm_score["duty_ok"])
                llm_totals["swap"] += int(llm_score["swap_ok"])
                llm_totals["perfect"] += int(llm_score["all_ok"])
            except Exception as exc:
                llm_score = {"error": str(exc)[:180], "all_ok": False}

        print(
            f"  {case['case_id']:<28} | OB: {'PASS' if ob_score['all_ok'] else 'FAIL'} "
            f"| {model}: {'PASS' if (llm_score and llm_score.get('all_ok')) else 'FAIL'} "
            f"(LLM status={llm_score.get('pred_status') if llm_score else 'N/A'}, "
            f"rvc={llm_score.get('pred_rvc_pct') if llm_score else 'N/A'}, "
            f"duty={llm_score.get('pred_duty_aed') if llm_score else 'N/A'})"
        )
        rows.append(
            {
                "case_id": case["case_id"],
                "title": case["title"],
                "expected": {
                    "status": case["expected_status"],
                    "rvc_pct": case["expected_rvc_pct"],
                    "duty_aed": case["expected_duty_aed"],
                    "swap_lines": case["expected_swap_lines"],
                },
                "originbridge": ob_score,
                "raw_llm": llm_score,
                "raw_llm_meta": llm_meta,
            }
        )

    summary = {
        "benchmark_model": model,
        "total_cases": len(suite),
        "originbridge_totals": ob_totals,
        "raw_llm_totals": llm_totals,
        "cases": rows,
    }
    out_dir = ROOT / "results"
    out_dir.mkdir(exist_ok=True)
    out_path = out_dir / "benchmark_results.json"
    out_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")

    print("\n=== SUMMARY (12 UAE CEPA STATUTORY CASES) ===")
    print(f"OriginBridge    : {ob_totals['perfect']}/12 perfect | Status {ob_totals['status']}/12 | RVC {ob_totals['rvc']}/12 | Duty {ob_totals['duty']}/12 | Swaps {ob_totals['swap']}/12")
    if client is not None:
        print(f"Raw {model:<12}: {llm_totals['perfect']}/12 perfect | Status {llm_totals['status']}/12 | RVC {llm_totals['rvc']}/12 | Duty {llm_totals['duty']}/12 | Swaps {llm_totals['swap']}/12")
    print(f"Saved: {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
