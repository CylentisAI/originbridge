"""Regression at all read sites, not just the source download."""
import pytest

from cepa import outcomes
from cepa.case_store import transaction
from test_product_operations import URL, act, room, state, talk
from test_actuals import example
from test_study import join, get, token, invite, row


def test_existing_aggregate_and_introductions_are_held_together(room):
    join(room,actual=True)
    analyst=token(room)
    broker,liaison,_=invite(room)
    assert len(get(analyst)["groups"])==3
    before=state(room,"intelligence")["data"]
    assert before["current"]["fields"]["documented"] and before["invitations"]
    act(room,"intelligence","answer",{"confirm":True,"id":before["invitations"][0]["id"],"decision":"approve"})
    assert row(get(liaison))["requests"][0]["contacts"]
    with transaction(write=True) as db:
        db.execute("UPDATE ob_receipts SET pages='[]' WHERE kind='supplier'")
    for grant in (analyst,liaison):
        groups=get(grant)["groups"]
        assert len(groups)==2 and all(x["component"]!="PET-50ML" for x in groups)
    after=state(room,"intelligence")["data"]
    assert after["current"]["held"] and not after["current"]["fields"]
    assert not after["invitations"] and not after["current"]["protected"]
    act(room,"intelligence","withdraw")
    assert not state(room,"intelligence")["data"]["current"]


@pytest.mark.parametrize("change",[
    "UPDATE ob_receipts SET raw=x'ff' WHERE kind='assessment'",
    "UPDATE ob_receipts SET kind='invoice' WHERE kind='supplier'",
    "UPDATE ob_receipts SET pages='[]' WHERE kind='payment'",
    "UPDATE ob_receipt_decisions SET decision='{}'",
    "DELETE FROM ob_receipt_decisions WHERE id=(SELECT id FROM ob_receipts WHERE kind='assessment')",
    "UPDATE ob_books SET digest='bogus'",
    "DELETE FROM ob_books WHERE version=1",
    "DELETE FROM ob_receipts WHERE kind='supplier'",
])
def test_holds_remove_every_current_economic_claim(room,change):
    key,case,data=example(room)
    sid=case["selected_supplier_id"]
    with transaction(write=True) as db:
        owner=db.execute("SELECT owner FROM ob_cases WHERE id=?",(key,)).fetchone()[0]
        assert len(outcomes.supplier_record(owner,sid))==1
        db.execute(change)
        assert not outcomes.supplier_record(owner,sid)
    result=state(room,"outcomes",key)
    ledger=result["data"]["book"]
    assert ledger["integrity"]=="held"
    assert not ledger["closed"] and not ledger["supplier"] and not any(ledger["metrics"].values())
    assert all(x is None for x in result["data"]["impact"][0]["confirmed_totals"].values())
    assert not result["passports"][0]["outcomes"][0]["closed"]
    assert not result["passports"][0]["history"][0]["outcome_current"]
    last=talk(room,"What was our actual exporter margin?")["messages"][-1]
    assert "Source verification failed" in last["en"] and "50,800" not in last["en"]
    assert room.get(URL+f"outcomes/{key}/books/1").status_code in {400,404,409}


def test_cancel_introduction_grant_removes_this_specific_release(room):
    join(room)
    guest,headers,_=invite(room)
    decision=state(room,"intelligence")["data"]["invitations"][0]
    act(room,"intelligence","answer",{"confirm":True,"id":decision["id"],"decision":"approve"})
    assert guest.post("/api/industry/end",headers=headers,json={}).status_code==200
    assert not state(room,"intelligence")["data"]["invitations"]
    with transaction() as db:
        assert db.execute("SELECT count(*) FROM ob_introductions").fetchone()[0]==0
    _,second,_=invite(room)
    assert not row(get(second))["requests"][0]["contacts"]
    assert state(room,"intelligence")["data"]["invitations"][0]["id"]!=decision["id"]
