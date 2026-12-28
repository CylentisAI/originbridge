"""Report the authored paraphrase set. Never fit on the reported rows."""
from collections import Counter
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from cepa.desk import answer
from cepa.examples import DEMO_SCENARIOS
from cepa.models import ShipmentInput


def check():
    file = ROOT / "tests" / "fixtures" / "question_checks.json"
    fixture = json.loads(file.read_text(encoding="utf8"))
    examples = json.loads((ROOT / "cepa/data/intent_examples.json").read_text(encoding="utf8"))
    assert not (set(q for rows in fixture.values() for q in rows)
                & set(q for rows in examples.values() for q in rows))
    s = ShipmentInput.model_validate(DEMO_SCENARIOS["skincare_india"]["shipment"])
    stats = Counter()
    results = []
    for expected, questions in fixture.items():
        for q in questions:
            response = answer(q, shipment=s)
            actual = response["intent"]
            outcome = "match" if actual == expected else "abstain" if actual == "clarify" else "misroute"
            stats[outcome] += 1
            results.append({"question": q, "expected": expected, "actual": actual,
                            "language": response["language"], "outcome": outcome})
    return {"scope": "Self-authored routing checks. Measures tool selection, not trade accuracy.",
            "count": len(results), "counts": dict(stats), "rows": results}


if __name__ == "__main__":
    result = check()
    if "--json" in sys.argv:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(result["scope"], result["count"], result["counts"])
        for row in result["rows"]:
            if row["outcome"] != "match":
                print(row["question"], "=>", row["actual"], "expected", row["expected"])
