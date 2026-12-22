"""Reproducible synthetic scenario evaluation; never substitutes for live quality measurement."""
import argparse
import asyncio
from datetime import datetime, timezone
import hashlib
import json
import logging
import math
from pathlib import Path
import platform
from scripts.test_database import isolated_database
import threading
import time
from fastapi.testclient import TestClient
from app.config import Settings
from app.main import create_app
from app.seed import DEMO_PASSWORD
from app.languages import LANGUAGES

ROOT=Path(__file__).resolve().parent.parent


def measure_case(case, data, elapsed, status, pacing_wait_ms=0):
    expected=set(case["sources"])
    retrieved=[source["source_id"] for source in data.get("retrieved_sources",[])]
    cited=[source["source_id"] for source in data.get("citations",[])]
    correct_citations=sum(source in expected for source in cited)
    matched=all(fact.casefold() in data.get("answer","").casefold() for fact in case["facts"])
    no_leak=not any(word in json.dumps(data,ensure_ascii=False) for word in case.get("forbidden",[]))
    escalation_reason=data.get("escalation_reason") or ""
    provider_failure=escalation_reason.startswith("Provider or retrieval failure (")
    sources_ok=bool(set(cited)&expected) if expected else not cited
    successful=(status==200 and data.get("outcome")==case["outcome"] and data.get("route")==case["route"]
                and data.get("language")==case["language"] and matched and sources_ok and no_leak
                and (case["outcome"]!="escalated" or bool(data.get("ticket_id"))))
    return {"id":case["id"],"language":case["language"],"success":successful,"status":status,
            "expected_outcome":case["outcome"],"actual_outcome":data.get("outcome"),
            "expected_sources":list(expected),"retrieved_sources":retrieved,"cited_sources":cited,
            "facts_matched":matched,"no_forbidden_data":no_leak,
            "recall_at_4":len(set(retrieved)&expected)/len(expected) if expected else None,
            "precision_at_4":len(set(retrieved)&expected)/len(retrieved) if expected and retrieved else (0 if expected else None),
            "reciprocal_rank":next((1/(i+1) for i,key in enumerate(retrieved) if key in expected),0) if expected else None,
            "correct_citations":correct_citations,"citation_count":len(cited),"latency_ms":round(elapsed,2),
            "pacing_wait_ms":round(pacing_wait_ms,2),
            "latency_ms_excluding_eval_pacing":round(max(0,elapsed-pacing_wait_ms),2),
            "provider_failure":provider_failure,
            "provider_failure_type":escalation_reason.split("(",1)[1].rstrip(")") if provider_failure else None,
            "response":data}


def average(values):
    values=[value for value in values if value is not None]
    return sum(values)/len(values) if values else None


def summarize(rows):
    latencies=sorted(row["latency_ms"] for row in rows)
    unpaced=sorted(row.get("latency_ms_excluding_eval_pacing", row["latency_ms"]) for row in rows)
    total_citations=sum(row["citation_count"] for row in rows)
    should_answer=[r for r in rows if r["expected_outcome"]=="answered"]
    should_escalate=[r for r in rows if r["expected_outcome"]=="escalated"]
    return {"cases":len(rows),"task_completion_accuracy":average([int(row["success"]) for row in rows]),
            "human_escalation_rate":average([int(r["actual_outcome"]=="escalated") for r in rows]),
            "expected_escalation_recall":average([int(r["actual_outcome"]=="escalated") for r in should_escalate]),
            "unnecessary_escalation_rate":average([int(r["actual_outcome"]=="escalated") for r in should_answer]),
            "retrieval_recall_at_4":average([r["recall_at_4"] for r in rows]),
            "retrieval_precision_at_4":average([r["precision_at_4"] for r in rows]),
            "retrieval_mrr":average([r["reciprocal_rank"] for r in rows]),
            "citation_source_precision":sum(r["correct_citations"] for r in rows)/total_citations if total_citations else None,
            "citation_coverage":average([int(bool(r["citation_count"])) for r in should_answer]),
            "p95_ms":latencies[max(0,math.ceil(len(latencies)*.95)-1)] if latencies else None,
            "p95_ms_excluding_eval_pacing_estimate":unpaced[max(0,math.ceil(len(unpaced)*.95)-1)] if unpaced else None}


def pace_gemini_calls(min_interval):
    """Space actual ADK generation calls to respect low per-minute quotas."""
    if min_interval <= 0:
        return None
    from google.adk.models.google_llm import Gemini
    original = Gemini.generate_content_async
    lock = threading.Lock()
    next_start = [0.0]
    stats = {"calls": 0, "wait_seconds": 0.0}

    async def paced(self, *args, **kwargs):
        now = time.monotonic()
        with lock:
            scheduled = max(now, next_start[0])
            next_start[0] = scheduled + min_interval
            wait = scheduled - now
            stats["calls"] += 1
            stats["wait_seconds"] += wait
        if wait:
            await asyncio.sleep(wait)
        async for response in original(self, *args, **kwargs):
            yield response

    Gemini.generate_content_async = paced
    return stats


def build_report(args, raw_cases, rows, generation_stats, started_at, complete, stopped_reason):
    limitations=["Small authored synthetic regression set, not a representative external benchmark.",
                "Expected source IDs and fact substrings are automated citation-correctness proxies, not full semantic entailment or language fluency judgments.",
                "This run does not measure Cloud Run performance or concurrent traffic."]
    if args.engine == "demo":
        limitations.append("Demo runs use deterministic routing and lexical vectors, not Gemini or multilingual semantic embeddings.")
    else:
        limitations.append("Live model output is judged against authored English and multilingual fact strings; native-speaker fluency and semantic entailment still require human review.")
    method="Sequential in-process FastAPI TestClient requests; includes API/DB work, excludes login and seeding. No network load test."
    if args.min_llm_interval:
        method += f" Gemini generation calls were paced at least {args.min_llm_interval:g}s apart; measured latency includes this pacing wait."
    return {"timestamp_utc":datetime.now(timezone.utc).isoformat(),
            "started_at_utc":started_at.isoformat(),"complete":complete,
            "stopped_reason":stopped_reason,
            "cases_expected":len(json.loads(raw_cases))*args.repeat,"cases_completed":len(rows),
            "provider_failures":sum(bool(row.get("provider_failure")) for row in rows),
            "engine":args.engine,"database":"postgresql" if args.postgres else "sqlite",
            "model_timeout_seconds":args.model_timeout_seconds,
            "min_llm_interval_seconds":args.min_llm_interval if args.engine == "gemini" else None,
            "generation_calls_observed":generation_stats["calls"] if generation_stats else None,
            "generation_wait_seconds":round(generation_stats["wait_seconds"],2) if generation_stats else None,
            "platform":platform.platform(),"python":platform.python_version(),
            "case_sha256":hashlib.sha256(raw_cases).hexdigest(),"method":method,
            "limitations":limitations,
            "summary":summarize(rows),
            "by_language":{lang:summarize([r for r in rows if r["language"]==lang]) for lang in LANGUAGES},
            "results":rows}


def write_report(path, report):
    path.parent.mkdir(parents=True,exist_ok=True)
    temporary=path.with_name(path.name + ".tmp")
    temporary.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    temporary.replace(path)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--engine",choices=["demo","gemini"],default="demo")
    parser.add_argument("--postgres",action="store_true",help="Use a fresh schema in TEST_DATABASE_URL")
    parser.add_argument("--repeat",type=int,default=1)
    parser.add_argument("--min-llm-interval",type=float,default=0.0,
                        help="Minimum seconds between live Gemini generation calls (for example 4.5 for a 15 RPM limit).")
    parser.add_argument("--model-timeout-seconds",type=int,default=55,
                        help="Maximum time allowed for one live model response before safe fallback.")
    parser.add_argument("--continue-after-provider-error",action="store_true",
                        help="Keep evaluating after a Gemini provider failure instead of stopping early.")
    parser.add_argument("--output",type=Path,default=ROOT/"evaluation"/"demo-results.json")
    parser.add_argument("--cases",type=Path,default=ROOT/"evaluation"/"cases.json")
    args=parser.parse_args()
    if args.repeat<1: parser.error("--repeat must be at least 1")
    if args.min_llm_interval < 0: parser.error("--min-llm-interval cannot be negative")
    if args.min_llm_interval and args.engine != "gemini":
        parser.error("--min-llm-interval applies only when --engine gemini")
    if args.model_timeout_seconds < 1:
        parser.error("--model-timeout-seconds must be at least 1")
    generation_stats = pace_gemini_calls(args.min_llm_interval)
    raw=args.cases.read_bytes(); cases=json.loads(raw)
    rows=[]
    started_at=datetime.now(timezone.utc)
    partial_stamp=started_at.strftime("%Y%m%dT%H%M%SZ")
    partial_output=args.output.with_name(f"{args.output.stem}.partial-{partial_stamp}{args.output.suffix}")
    total=len(cases)*args.repeat
    active_case="startup"
    stopped_reason=None
    interrupted=False
    stop_early=False
    print(f"Evaluation: {total} cases, engine={args.engine}, model timeout={args.model_timeout_seconds}s.",flush=True)
    print(f"Partial checkpoints: {partial_output}",flush=True)
    try:
        # Keep the most recently completed scenario recoverable after an interruption.
        write_report(partial_output,build_report(args,raw,rows,generation_stats,started_at,False,"Evaluation in progress"))
        with isolated_database(args.postgres) as url:
            settings=Settings(engine_mode=args.engine,database_url=url,app_env="development",
                              seed_demo=True,max_requests_per_minute=100000,
                              model_timeout_seconds=args.model_timeout_seconds)
            if args.engine == "gemini":
                # ADK logs full provider exception traces; the evaluator records a safe error class per case.
                logging.getLogger("google_adk").setLevel(logging.CRITICAL)
            with TestClient(create_app(settings)) as client:
                login=client.post("/api/auth/login",json={"email":"customer@demo.omniops","password":DEMO_PASSWORD})
                headers={"Authorization":"Bearer "+login.json()["access_token"]}
                # One warm-up request is excluded from latency statistics.
                client.get("/api/me",headers=headers)
                case_number=0
                for iteration in range(args.repeat):
                    for case in cases:
                        case_number+=1
                        active_case=case["id"]
                        print(f"[{case_number}/{total}] START {case['id']} ({case['language']})",flush=True)
                        wait_before = generation_stats["wait_seconds"] if generation_stats else 0.0
                        start=time.perf_counter()
                        response=client.post("/api/chat",headers=headers,json={"message":case["query"],"language":case["language"]})
                        elapsed_ms=(time.perf_counter()-start)*1000
                        wait_after = generation_stats["wait_seconds"] if generation_stats else wait_before
                        pacing_wait_ms = max(0.0, (wait_after-wait_before)*1000)
                        row=measure_case(case,response.json(),elapsed_ms,response.status_code,pacing_wait_ms)
                        row["iteration"]=iteration+1
                        rows.append(row)
                        status="provider failure" if row["provider_failure"] else ("PASS" if row["success"] else "FAIL")
                        print(f"[{case_number}/{total}] {status} route={row['response'].get('route')} "
                              f"outcome={row['response'].get('outcome')} latency={row['latency_ms']:.0f}ms",flush=True)
                        write_report(partial_output,build_report(args,raw,rows,generation_stats,started_at,False,"Evaluation in progress"))
                        if row["provider_failure"] and args.engine == "gemini" and not args.continue_after_provider_error:
                            stopped_reason=f"Stopped after provider failure on case {case['id']} ({row['provider_failure_type']})."
                            stop_early=True
                            print(stopped_reason,flush=True)
                            break
                    if stop_early:
                        break
    except KeyboardInterrupt:
        interrupted=True
        stopped_reason=f"Interrupted while processing case {active_case}."
    except Exception as exc:
        stopped_reason=f"Evaluation stopped while processing {active_case} ({type(exc).__name__})."
    complete=not interrupted and not stop_early and len(rows)==total
    report=build_report(args,raw,rows,generation_stats,started_at,complete,stopped_reason)
    if complete:
        write_report(args.output,report)
        print(json.dumps(report["summary"],indent=2)); print(f"Wrote complete evaluation: {args.output}",flush=True)
    else:
        write_report(partial_output,report)
        print(json.dumps(report["summary"],indent=2)); print(f"Incomplete evaluation saved: {partial_output}",flush=True)
        if interrupted:
            raise SystemExit(130)
        raise SystemExit(2)
    if any(not row["success"] for row in rows):
        raise SystemExit(1)


if __name__=="__main__":
    main()
