"""Fixed agreement outcomes, complementary disclosure and revocation on isolated records."""
from copy import deepcopy
from itertools import combinations
import json

import pytest

from cepa import industry_privacy as privacy, ops_store
from cepa.case_store import transaction
from test_product_operations import act, room, state
from test_study import TAB, consent, get, join, row, token


def _group(corridor, adverse=0, granted=0, unknown=0):
    values = []
    for i in range(adverse + granted + unknown):
        shared = i < adverse + granted
        values.append({
            "documented": shared,
            "unrealised": i < adverse,
            "annual": 17_500,
            "confirmed": False,
            "area": "central",
            "frequency": "monthly",
            "corridor": corridor,
            "estimate": 82_500,
            "uae_change": 66_000 if shared else None,
            "relief": 41_500 if adverse <= i < adverse + granted else 0 if shared else None,
        })
    return values


def _report(rows):
    return privacy.summarize("PET-50ML", rows)


@pytest.mark.parametrize("other", [
    [1_000_000, 1, 1, 1, 1],  # One firm dominates only the unconfirmed remainder.
    [340_000, 330_000, 110_000, 110_000, 110_000],  # Two together exceed 60%.
    [90_000, 90_000, 90_000, 90_000],
])
def test_do_not_reconstruct_a_suppressed_remainder_by_subtracting_annual_bands(other):
    rows = _group("UAE-IN", unknown=5 + len(other))
    for i, (record, amount) in enumerate(zip(rows, [1_000_000]*5 + other, strict=True)):
        record.update(confirmed=i < 5, annual=amount)
    assert privacy.magnitude([r["annual"] for r in rows], len(rows), 10_000)
    assert not privacy.magnitude(other, len(rows), 10_000)
    assert _report(rows)["confirmed_units"] is None
    assert _report(rows)["modelled_units"]


def test_exact_concentration_boundaries_permit_a_safe_subtotal():
    rows = _group("UAE-IN", unknown=10)
    for i, r in enumerate(rows):
        r.update(confirmed=i < 5, annual=[35, 25, 20, 10, 10][i % 5]*1000)
    assert _report(rows)["confirmed_units"] == [100_000, 149_999]


@pytest.mark.parametrize("adverse,granted,unknown,visible", [
    (5, 5, 5, True), (4, 6, 10, False), (7, 4, 5, False), (6, 6, 4, False),
    (6, 6, 0, False), (0, 12, 5, False), (12, 0, 5, False), (0, 0, 15, False),
])
def test_denominator_is_only_known_and_counterexamples_are_protected(adverse, granted, unknown, visible):
    records = _group("UAE-IN", adverse, granted, unknown)
    q = _report(records)
    use = q.get("utilisation", {})
    assert bool(use.get("agreements")) is visible
    if visible:
        assert use == {"without_shared_outcome": [5, 9], "agreements": {
            "UAE-IN": {"known": [10, 14], "non_claim_or_rejection": [5, 9], "granted": [5, 9]},
        }}
        # Non-participants in outcome sharing never increase adverse counts.
        assert _report(records + _group("UAE-IN", unknown=21))["utilisation"]["agreements"] == use["agreements"]


@pytest.mark.parametrize("adverse,granted", [(1, 0), (0, 4), (4, 2), (3, 12), (12, 1)])
def test_market_remainders_cannot_isolate_an_unreported_decision(adverse, granted):
    rows = _group("UAE-IN", 7, 8) + _group("UAE-AU", 6, 9) + _group("UAE-IL", adverse, granted, 10)
    use = _report(rows)["utilisation"]
    assert use["agreements"] == {}
    assert use["without_shared_outcome"] == [10, 14]


def test_every_difference_of_reported_decisions_is_safe_and_market_sizes_stay_hidden():
    rows = _group("UAE-IN", 7, 8, 1) + _group("UAE-AU", 6, 9) + _group("UAE-IL", 0, 5, 7)
    report = _report(rows)
    use = report["utilisation"]["agreements"]
    assert set(use) == {"UAE-AU", "UAE-IN"}
    assert report == _report(rows[::-1])
    assert set(report["potential"]) == {"UAE-AU", "UAE-IN", "UAE-IL"}
    assert all(v is None for v in report["markets"].values())
    for n in range(len(use) + 1):
        for chosen in combinations(use, n):
            known = [r for r in rows if r["documented"] and r["corridor"] not in chosen]
            for group in (known, [r for r in known if r["unrealised"]], [r for r in known if not r["unrealised"]]):
                assert not group or len(group) >= 5


@pytest.mark.parametrize("closed,claimed,granted,known,adverse", [
    (True, True, True, True, False), (True, True, False, True, True),
    (True, False, False, True, True), (False, True, False, False, False),
    (True, None, False, False, False), (True, True, None, False, False),
    (True, "no", False, False, False), (True, True, "false", False, False),
    (True, False, True, False, False),
])
def test_only_shared_consistent_boolean_decisions_contribute(closed, claimed, granted, known, adverse):
    from cepa.intelligence import capsule
    snapshot = capsule(
        {"bom_lines": [{"line_id": "P", "origin_country": "AE", "origin_verified": True}],
         "annual_shipments": 6, "destination_corridor": "UAE-IN"},
        {"economics": {}, "status": "QUALIFIES"}, {"release_ready": True}, "P", 500,
        book={"closed": closed, "metrics": {"claimed": claimed, "granted": granted,
              "additional_uae_procurement_aed": 1000, "documented_duty_reduction_aed": 0}},
    )
    assert snapshot["documented"] is known and snapshot["unrealised"] is adverse
    if not known:
        assert snapshot["uae_change"] is None and snapshot["relief"] is None


def test_malformed_or_absent_evidence_cannot_be_treated_as_a_grant():
    rows = _group("UAE-IN", 6, 6, 7)
    for missing in ("documented", "unrealised"):
        invalid = deepcopy(rows)
        del invalid[7][missing]
        assert "utilisation" not in _report(invalid)
    invalid = deepcopy(rows)
    invalid[0]["corridor"] = "UNKNOWN"
    assert "utilisation" not in _report(invalid)


@pytest.mark.parametrize("actual", [False, True])
def test_fixed_liaison_separation_and_withdrawal_never_redraw_an_agreement(room, actual):
    join(room, actual=actual)
    analyst = token(room)
    liaison = token(room, "introductions")
    releases = get(analyst)
    report = row(releases)
    use = report["bands"]["utilisation"]
    assert use == {"without_shared_outcome": [5, 9], "agreements": {
        "UAE-IN": {"known": [10, 14], "non_claim_or_rejection": [5, 9], "granted": [5, 9]},
    }}
    assert report["bands"]["confirmed_units"]
    assert "utilisation" not in json.dumps(get(liaison))
    assert get(token(room))["groups"] != releases["groups"]  # Handles differ by audience.
    assert row(get(token(room)))["bands"] == report["bands"]
    act(room, TAB, "withdraw")
    assert not any(g["component"] == "PET-50ML" for g in get(analyst)["groups"])
    assert not any(g["component"] == "PET-50ML" for g in get(liaison)["groups"])
    assert state(room, TAB)["data"]["cooldown"]
    request, _ = consent(room, actual=actual)
    act(room, TAB, "consent", request, code=403)
    with transaction(write=True) as db:
        space = db.execute("SELECT namespace FROM ob_contributions LIMIT 1").fetchone()[0]
        assert not privacy.assemble(db, space)


def test_old_release_does_not_gain_new_fields_and_a_missed_suppression_is_held(room):
    join(room)
    analyst = token(room)
    # The old sealed report is the authority. A new column cannot be backfilled.
    with transaction(write=True) as db:
        for panel in db.execute("SELECT id,report FROM ob_panels").fetchall():
            old = json.loads(panel["report"])
            if old["component"] != "PET-50ML":
                continue
            old.pop("utilisation")
            key = panel["id"]
            db.execute("UPDATE ob_panels SET report=?,checksum=? WHERE id=?",
                       (ops_store.canonical(old), ops_store.digest(old), key))
    assert "utilisation" not in row(get(analyst))["bands"]
    with transaction(write=True) as db:
        old["markets"] = {"UAE-IN": [10, 14], "UAE-AU": [5, 9]}
        db.execute("UPDATE ob_panels SET report=?,checksum=? WHERE id=?",
                   (ops_store.canonical(old), ops_store.digest(old), key))
    assert not any(g["component"] == "PET-50ML" for g in get(analyst)["groups"])
