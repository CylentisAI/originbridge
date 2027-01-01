"""Private operator commands, never exposed as an exporter or analyst HTTP route.

Uses the same local database as the installation. An approved admission binds
one verified corporate group to one retained journal. Keys print once to the
operator console. No mail or network client is present.
"""
import argparse
import getpass
import json
import os
import sys
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))

from cepa.case_store import transaction
from cepa import industry_privacy as ip


def main():
    parser=argparse.ArgumentParser()
    task=parser.add_subparsers(required=True,dest="action")
    task.add_parser("admit",help="Issue a single-use admission after independent business identity review")
    a=task.add_parser("role",help="Issue one scoped, time-limited institutional credential")
    a.add_argument("capacity",choices=["research","introductions"])
    a.add_argument("--hours",type=int,default=4)
    task.add_parser("prepare",help="Prepare protected research for a disjoint group")
    task.add_parser("history",help="Audit actions without commercial data or contacts")
    r=task.add_parser("revoke")
    r.add_argument("id",help="Credential ID, never the secret")
    args=parser.parse_args()
    if not ip.allowed() or not os.getenv("ORIGINBRIDGE_DB_PATH"):
        parser.error("Choose the private programme database and enable the institutional programme.")
    company=None
    if args.action=="admit":
        company=getpass.getpass("Verified corporate group reference from the enrolment register: ")
    with transaction(write=True) as db:
        if args.action=="admit":
            result={"admission":ip.enrol(db,company)}
        elif args.action=="role":
            result=ip.authority(db,args.capacity,hours=args.hours)
        elif args.action=="prepare":
            result={"groups":ip.assemble(db,ip.PUBLIC)}
        elif args.action=="revoke":
            matched=db.execute("DELETE FROM ob_institution WHERE namespace=? AND id=?",(ip.PUBLIC,args.id))
            result={"revoked":bool(matched.rowcount)}
            if matched.rowcount:
                ip.audit(db,ip.PUBLIC,"administrator","role revoked",args.id)
        else:
            result=[dict(x) for x in db.execute("""SELECT seq,created,actor,event,subject FROM
                 ob_institution_audit WHERE namespace=? ORDER BY seq DESC LIMIT 250""",(ip.PUBLIC,))]
    print(json.dumps(result,indent=2))


if __name__=="__main__":
    main()
