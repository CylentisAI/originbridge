"""Measure the service work for a fixed, fully simulated, two-quote journey.

Uses a disposable SQLite database and FastAPI TestClient. No network, browser,
user thinking, supplier wait or platform queue. No extrapolation to a person.
"""
from __future__ import annotations

import argparse
import hashlib
from io import BytesIO
import json
import math
import os
from pathlib import Path
import platform
import statistics
import sys
import tempfile
import time
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def journey(client, sheet):
    def check(ok, description):
        if not ok:
            raise AssertionError(description)

    def body(response):
        check(response.status_code == 200, f"Unexpected status {response.status_code}")
        return response.json()

    def step(case, action, **payload):
        return body(client.post("/api/cases/"+case["case_id"]+"/"+action,
                                json={"revision":case["revision"], **payload}))

    durations = {}
    start = previous = time.perf_counter()

    def mark(name):
        nonlocal previous
        now = time.perf_counter()
        durations[name] = round(1000*(now-previous), 2)
        previous = now

    batch = body(client.post("/api/upload-bom", files={"file":("sample.xlsx",sheet)}))
    check(batch["verdict"]["rvc_shortfall_aed"]==25000, "Wrong input")
    mark("workbook")
    c = body(client.post("/api/cases",json={"shipment":batch["shipment"],"bank_lc_max_lead_days":12}))
    check(c["selected_supplier_id"]=="AE-SAMPLE-A", "Wrong initial choice")
    mark("plan")
    for supplier,lead,result in [("AE-SAMPLE-A",18,"AWAITING_REPLAN_APPROVAL"),
                                 ("AE-SAMPLE-B",10,"AWAITING_FINAL_APPROVAL")]:
        check(c["selected_supplier_id"]==supplier and not c["has_pack"], "Unapproved change")
        c = step(c,"approve-outreach",supplier_id=supplier)
        c = step(c,"supplier-reply",supplier_id=supplier,scenario="supplier_quote")
        check(c["state"]==result and c["latest_quote"]["lead_time_days"]==lead,"Wrong quote action")
        mark("review_"+supplier[-1])
    check(c["deal"]["combined_net_aed"]==134150, "Wrong joint amount")
    answer=body(client.post("/api/cases/"+c["case_id"]+"/ask",json={"question":"What if we had 20 days?"}))
    check(answer["projection"]["pick"]["name"]=="Supplier A","Replay ignored actual offers")
    mark("counterfactual")
    c=step(c,"approve-pack",quote_sha256=c["latest_quote"]["sha256"],acknowledge_cost=True,transfer_aed=8850)
    check(c["state"]=="PACK_GENERATED" and c["has_pack"],"Missing record")
    approvals=[e["event_type"] for e in c["events"] if e["event_type"] in ("RECIPIENT_APPROVED","RECORD_APPROVED")]
    check(approvals==["RECIPIENT_APPROVED"]*2+["RECORD_APPROVED"],"Approval count")
    mark("approve_and_render")
    response=client.get("/api/cases/"+c["case_id"]+"/bundle")
    check(response.status_code==200,"Evidence unavailable")
    verification=body(client.get(c["verify_url"].replace("/verify/","/api/verify-seal/")))
    with ZipFile(BytesIO(response.content)) as z:
        check(verification["valid"] and verification["pdf_sha256"]==hashlib.sha256(z.read("review.pdf")).hexdigest(),
              "PDF does not match")
        for q in c["quotes"]:
            check(q["sha256"]==hashlib.sha256(z.read(f"sample-inputs/quote-{q['index']+1}.pdf")).hexdigest(),
                  "Wrong quote in bundle")
    mark("bundle_and_verify")
    return {"total_ms":round(1000*(previous-start),2), **durations}


def measure(n):
    if not 1<=n<=50:
        raise ValueError("Use 1 to 50 repetitions in this disposable session.")
    from fastapi.testclient import TestClient
    with tempfile.TemporaryDirectory() as work:
        os.environ.update(ORIGINBRIDGE_DB_PATH=str(Path(work)/"timings.db"), CEPA_OFFLINE_ONLY="1",
                          ORIGINBRIDGE_ALLOW_EXTERNAL_INTAKE="0", OPENAI_API_KEY="", WHATSAPP_APP_SECRET="",
                          ORIGINBRIDGE_SIGNING_KEY_HEX="", ORIGINBRIDGE_PUBLIC_URL="")
        from cepa.web_app import app
        from cepa.schedules import as_of_today
        sheet=(ROOT/"cepa/static/OriginBridge-shipment.xlsx").read_bytes()
        with TestClient(app) as client:
            health=client.get("/api/health").json()
            warmup=journey(client,sheet)
            rows=[journey(client,sheet) for _ in range(n)]
        summary={}
        for key in rows[0]:
            sample=sorted(x[key] for x in rows)
            summary[key]={"median":round(statistics.median(sample),2),"p95_nearest_rank":sample[math.ceil(.95*n)-1]}
        return {
            "scope":"Self-authored synthetic repeats of one flow. Not independent shipments, human elapsed time or accuracy.",
            "clock":"Local serial FastAPI TestClient, including checks and SQLite. One warm-up excluded. Milliseconds.",
            "steps":"Excel, plan, approve A, PDF A, replan, approve B, PDF B, 20-day replay, approve record, ZIP and seal match.",
            "business_date":as_of_today().isoformat(),"python":platform.python_version(),"system":platform.system(),
            "machine":platform.machine(),"runtime":health["version"],"rules":health["rule_version"],
            "sheet_sha256":hashlib.sha256(sheet).hexdigest(),"n":n,"approvals_per_finished_flow":3,
            "external_model_calls_per_flow":0,"stats_ms":summary,"warmup":warmup,"rows":rows
        }


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("-n",type=int,default=30)
    parser.add_argument("--json",action="store_true")
    args=parser.parse_args()
    result=measure(args.n)
    if args.json:
        print(json.dumps(result,indent=2))
    else:
        print(result["scope"],result["clock"],result["n"],result["stats_ms"]["total_ms"])
