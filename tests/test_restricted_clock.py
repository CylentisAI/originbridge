"""A withdrawn participant permission survives a midnight crossing or stale queued job."""
import json

from cepa.case_store import transaction
from cepa.channel_worker import _reconsider
from test_independent_commercial import Desk, offline  # noqa: F401


def test_restricted_round_never_gets_a_single_supplier_follow_up():
    desk = Desk()
    desk.setup()
    desk.ask("Stop contacting supplier A.")
    mandate = desk.mandate()
    assert mandate["status"] == "stale"
    before = desk.shipment()
    assert before["selected_supplier"] is None
    with transaction(write=True) as db:
        waiting = db.execute(
            """SELECT kind FROM ob_tasks WHERE state='ready' AND case_id=?
                AND kind IN ('negotiation_tick','clock','reply','reminder','correction')""",
            (desk.key,),
        ).fetchall()
        assert not waiting
        row = db.execute("SELECT owner FROM ob_runs WHERE case_id=?", (desk.key,)).fetchone()
        for kind in ("clock", "negotiation_tick", "reminder", "reply", "correction"):
            assert (
                _reconsider(
                    db,
                    {
                        "owner": row["owner"],
                        "case_id": desk.key,
                        "kind": kind,
                        "data": json.dumps({"revision": before["revision"], "day": "2000-01-01"}),
                    },
                )
                == "retired"
            )
    desk.act("studio", "advance", {"hours": 25, "confirm": True})
    assert desk.shipment()["revision"] == before["revision"]
    assert desk.mandate()["status"] == "stale"
    assert desk.mandate()["events"] == mandate["events"]
    desk.web.close()
