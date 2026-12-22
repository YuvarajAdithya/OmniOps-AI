"""Real HTTP timing for a configured running environment. Creates synthetic conversations."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import getpass
import json
import math
from pathlib import Path
import time
import httpx


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--url",default="http://127.0.0.1:8080")
    parser.add_argument("--email",required=True)
    parser.add_argument("--requests",type=int,default=12)
    parser.add_argument("--concurrency",type=int,default=1)
    parser.add_argument("--output",type=Path,default=Path("evaluation/http-latency.json"))
    args=parser.parse_args()
    if args.requests<1 or args.concurrency<1: parser.error("Counts must be positive")
    if not args.url.startswith("https://") and not args.url.startswith(("http://localhost:","http://127.0.0.1:")):
        parser.error("Use HTTPS for remote servers")
    with httpx.Client(base_url=args.url,timeout=120) as client:
        response=client.post("/api/auth/login",json={"email":args.email,"password":getpass.getpass("Password: ")})
        response.raise_for_status(); client.headers["Authorization"]="Bearer "+response.json()["access_token"]
        config=client.get("/api/config").json()
        def invoke(i):
            start=time.perf_counter()
            try:
                response=client.post("/api/chat",json={"message":"What is the return policy?","language":"en"})
                result=response.json()
                return {"status":response.status_code,"outcome":result.get("outcome"),"latency_ms":(time.perf_counter()-start)*1000}
            except httpx.HTTPError as exc:
                return {"status":0,"error":type(exc).__name__,"latency_ms":(time.perf_counter()-start)*1000}
        with ThreadPoolExecutor(max_workers=args.concurrency) as executor:
            rows=list(executor.map(invoke,range(args.requests)))
    latencies=sorted(row["latency_ms"] for row in rows if row["status"]==200)
    report={"timestamp_utc":datetime.now(timezone.utc).isoformat(),"url":args.url,"configuration":config,
            "requests":args.requests,"concurrency":args.concurrency,"http_successes":len(latencies),
            "answered":sum(row.get("outcome")=="answered" for row in rows),
            "p95_success_ms":latencies[math.ceil(len(latencies)*.95)-1] if latencies else None,"results":rows,
            "note":"HTTP 200 may include escalations. Check outcomes and error counts before interpreting latency. No production SLO is implied."}
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(report,indent=2),encoding="utf-8")
    print(json.dumps({k:v for k,v in report.items() if k!="results"},indent=2))


if __name__=="__main__":
    main()
