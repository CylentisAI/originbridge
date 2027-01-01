"""Replay each distinct destination key through the installed tariff reader.

A row in a printed schedule, a manually inspected example, a machine match,
a comparison and a shipment screen are different measurements. Decimal
values below are artificial probes and are never used to estimate adoption.
"""
from __future__ import annotations

from collections import Counter
import argparse
import csv
from datetime import date
import gzip
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from cepa import national, national_data as data, origin_math, market_value  # noqa: E402
from cepa.treaties import TREATIES  # noqa: E402

DATE = date(2026, 12, 29)
FIELDS = (
    "code",
    "state",
    "exact",
    "line_verified",
    "staging_verified",
    "rule_verified",
    "material_test",
    "value_bases",
    "printed_pair",
    "treaty_only",
    "dated_pair",
    "general_only",
    "implementation_pair",
    "shipment_screen",
    "origin_screen",
    "dated_screen",
    "historical_screen",
    "forecast_screen",
    "exclusive_only",
    "production_check",
    "additional_process_route",
    "shipment_positive_dated",
    "shipment_equal_dated",
    "shipment_ordinary_lower",
    "origin_only",
    "screen_hold",
    "positive_dated_gap",
    "unchanged_dated",
    "below_zero",
    "duty_rate",
    "manual_example",
    "printed_rows",
)


def probe(r):
    """Count each key once. Reuse only an explicit dated domestic comparison."""
    mode, amounts = market_value.amounts(r, 100000)
    return mode, amounts["difference_aed"] if amounts else None


def replay(iso, on, folder):
    key = "UAE-" + iso
    p = national.profile(key)
    evidence = national.references(key)
    raw = Counter(data._codes(iso))
    leads = set() if iso in data.FOUNDATION else {row[0] for row in data._rows(iso) if row[5] == "locator"}
    codes = sorted(set(raw) - leads)
    controls = {a["code"] for a in evidence.get("examples", [])} if iso not in data.FOUNDATION else set()
    counts, states, examples = Counter(), Counter(), {}
    assert p["shipment_screen"] and p["acquired"] and p["source_located"] and p["direction"] == "AE exports"
    assert len(raw) == p["unique"] and sum(raw.values()) == p["rows"]
    assert len(leads) == p["page_leads"] and sum(raw[c] for c in codes) == p["indexed"]
    target = folder / f"{iso}.csv.gz"
    with target.open("wb") as out, gzip.GzipFile(filename="", mode="wb", fileobj=out, mtime=0) as gz:
        with io.TextIOWrapper(gz, encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=FIELDS, lineterminator="\n")
            writer.writeheader()
            for code in codes:
                r = national.reading(key, code, on, value=100000)
                state = r["state"]
                menu = origin_math.terms(r)
                mode, difference = probe(r)
                assert not r["eligibility_determined"]
                scope = r["shipment_scope"]
                assert scope in ("full", "benchmark", "forecast", "origin_only", "held")
                assert r["calculation_supported"] == (scope in {"full", "benchmark", "forecast"})
                assert r["origin_test_supported"] == (scope != "held")
                if scope != "held":
                    assert r["exact"] and not r.get("trace_required") and not r.get("collisions")
                implementation = scope == "full" and iso == "VN"
                if iso not in data.FOUNDATION:
                    assert len(r["shipment_policy"]) == 64
                    if r["calculation_supported"]:
                        assert r["shipment_ordinary_pct"] is not None and r["shipment_preference_pct"] is not None
                    else:
                        assert r["shipment_ordinary_pct"] is None and r["shipment_preference_pct"] is None
                    if scope == "forecast":
                        assert r["shipment_outlook"]["statutory"] is False and r["shipment_notice"]
                    if scope == "benchmark":
                        assert iso in ("CL","CR") and mode == "treaty_only"
                    if implementation:
                        vn = r["vietnam_shipment"]
                        assert vn["supported"] and vn["status"] == "dated" and vn["on"] == on.isoformat()
                        assert vn["code"] == code and vn["sources"] and len(vn["edition_sha256"]) == 64
                        assert vn["pair"] == {"normal": r["shipment_ordinary_pct"],
                                              "preference": r["shipment_preference_pct"]}
                        assert vn["pair"]["normal"] >= vn["pair"]["preference"]
                    elif scope == "full":
                        assert mode in ("dated_pair","general_only")
                        if mode == "general_only":
                            assert r["exclusive_only"] and r["indonesia_origin"]["comparison"]
                elif r["calculation_supported"]:
                    assert state == "screen"
                if mode in {"dated_pair", "general_only"}:
                    assert difference is not None
                    assert (iso == "ID") == (mode == "general_only")
                if (r["calculation_supported"] and scope != "forecast" and not implementation
                        and not r.get("exclusive_only")):
                    assert r["rule_verified"] and r["staging_verified"]
                # Published rate pairs can have different coverage from usable
                # shipment tests (e.g. VN domestic register and ID exclusive route).
                shift = None
                if scope == "full":
                    if iso in data.FOUNDATION:
                        shift = difference
                    else:
                        shift = r["shipment_ordinary_pct"] - r["shipment_preference_pct"]
                    assert shift is not None
                if r.get("additional_process_route"):
                    assert iso == "MU" and r["separation_review"] and scope == "held"
                recorded = dict(
                    code=code,
                    state=state,
                    exact=int(r["exact"]),
                    line_verified=int(bool(r["line_verified"])),
                    staging_verified=int(bool(r["staging_verified"])),
                    rule_verified=int(bool(r["rule_verified"])),
                    material_test=int(bool(menu)),
                    value_bases=len(menu["basis"]) if menu else 0,
                    treaty_only=int(mode == "treaty_only"),
                    printed_pair=int(mode == "printed_pair"),
                    dated_pair=int(mode == "dated_pair"),
                    general_only=int(mode == "general_only"),
                    implementation_pair=int(implementation),
                    shipment_screen=int(bool(r["calculation_supported"])),
                    origin_screen=int(r["origin_test_supported"]),
                    dated_screen=int(scope == "full"),
                    historical_screen=int(scope == "benchmark"),
                    forecast_screen=int(scope == "forecast"),
                    exclusive_only=int(bool(r.get("exclusive_only"))),
                    production_check=int(bool(r.get("separation_review"))),
                    additional_process_route=int(bool(r.get("additional_process_route"))),
                    shipment_positive_dated=int(shift is not None and shift > 0),
                    shipment_equal_dated=int(shift == 0),
                    shipment_ordinary_lower=int(shift is not None and shift < 0),
                    origin_only=int(scope == "origin_only"),
                    screen_hold=int(scope == "held"),
                    positive_dated_gap=int(mode == "dated_pair" and difference > 0),
                    unchanged_dated=int(mode == "dated_pair" and difference == 0),
                    below_zero=int(mode == "dated_pair" and difference < 0),
                    duty_rate=int(r["preference_pct"] is not None),
                    manual_example=int(code in controls),
                    printed_rows=raw[code],
                )
                writer.writerow(recorded)
                counts.update({k: v for k, v in recorded.items() if k not in {"state", "code"}})
                states[state] += 1
                for tag in [
                    state,
                    mode,
                    *(
                        k
                        for k in (
                            "dated_screen", "historical_screen", "forecast_screen", "exclusive_only", "origin_only",
                            "positive_dated_gap",
                            "unchanged_dated",
                            "material_test",
                            "general_only",
                        )
                        if recorded[k]
                    ),
                ]:
                    examples.setdefault(tag, code)
    assert counts["printed_rows"] == p["indexed"]
    assert counts["dated_screen"] == (
        counts["shipment_positive_dated"] + counts["shipment_equal_dated"] + counts["shipment_ordinary_lower"]
    )
    assert counts["origin_screen"] + counts["screen_hold"] == len(codes)
    assert counts["shipment_screen"] + counts["origin_only"] == counts["origin_screen"]
    assert counts["shipment_screen"] == sum(counts[x+"_screen"] for x in ("dated","historical","forecast"))
    supplements = {}
    if iso == "CR":
        # Do not count TICA as extra treaty lines, or discard its notices
        # because the original concession schedule uses ten digits.
        from cepa import costa_rica as cr
        book = cr._book()
        declarations = sorted(book["tica"].keys() | book["changes"].keys() | book["technical"].keys())
        statuses = {}
        for item in declarations:
            record = national.reading(key, item, on)
            assert not record["eligibility_determined"]
            statuses[item] = record["shipment_scope"]
        supplements["TICA"] = {"keys":len(declarations), "counts":dict(Counter(statuses.values())),
                               "scope":statuses}
    if iso == "JO":
        from cepa import jordan_shipment
        statuses = {}
        for item in jordan_shipment.codes():
            record = national.reading(key, item, on)
            assert not record["exact"] and not record["calculation_supported"]
            assert not record["eligibility_determined"] and not record["comparison"]
            statuses[item] = record["shipment_scope"]
        supplements["customs_candidates"] = p["customs_leads"]
        supplements["declarations"] = {"keys":len(statuses), "counts":dict(Counter(statuses.values())),
                                       "scope":statuses}
    assert (
        counts["dated_pair"]
        == counts["positive_dated_gap"] + counts["unchanged_dated"] + counts["below_zero"]
    )
    info = dict(
        on=on.isoformat(),
        ISO=iso,
        partner=TREATIES[key].partner_name,
        profile=p,
        keys=len(codes),
        counts=dict(counts),
        states=dict(states),
        declarations=supplements,
        refs=evidence,
        examples=examples,
        file=target.name,
        sha256=hashlib.sha256(target.read_bytes()).hexdigest(),
    )
    (folder / f"{iso}.json").write_text(json.dumps(info, indent=2, ensure_ascii=False), encoding="utf-8")
    print(
        iso,
        len(codes),
        counts["dated_pair"],
        counts["general_only"],
        counts["material_test"],
        counts["shipment_screen"],
        flush=True,
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("output", type=Path)
    p.add_argument("--day", type=date.fromisoformat, default=DATE)
    p.add_argument("--market", choices=data.AGREEMENTS)
    args = p.parse_args()
    root = args.output.resolve()
    root.mkdir(exist_ok=True, parents=True)
    if args.market:
        replay(args.market, args.day, root)
        return
    entries = []
    for iso in data.AGREEMENTS:
        # A separate process bounds peak memory even on a laptop with the demo running.
        subprocess.run(
            [sys.executable, __file__, str(root), "--day", args.day.isoformat(), "--market", iso],
            check=True,
        )
        e = json.loads((root / f"{iso}.json").read_bytes())
        assert e["on"] == args.day.isoformat() and e["ISO"] == iso
        assert e["sha256"] == hashlib.sha256((root / e["file"]).read_bytes()).hexdigest()
        entries.append(
            dict(
                market=iso,
                partner=e["partner"],
                rows=e["profile"]["indexed"],
                keys=e["keys"],
                page_leads=e["profile"]["page_leads"],
                manual_lines=e["profile"]["checked_lines"],
                **e["counts"],
                edition=e["profile"]["version"],
                sha256=e["sha256"],
            )
        )
    with (root / "counts.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(entries[0]))
        writer.writeheader()
        writer.writerows(entries)
    print("Keys", sum(e["keys"] for e in entries), "indexed rows", sum(e["rows"] for e in entries))


if __name__ == "__main__":
    main()
