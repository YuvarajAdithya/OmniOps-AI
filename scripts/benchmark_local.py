"""Measure an offline synthetic workload against the in-process application."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import time

from fastapi.testclient import TestClient
from app.config import Settings
from app.main import create_app
from app.seed import DEMO_PASSWORD
from scripts.test_database import isolated_database


def percentile(values, fraction):
    ordered = sorted(values)
    return ordered[math.ceil(len(ordered) * fraction) - 1] if ordered else None


def run(requests, concurrency):
    with isolated_database(False) as url:
        settings = Settings(_env_file=None, app_env='development', engine_mode='demo',
                            database_url=url, seed_demo=True, max_requests_per_minute=10000)
        with TestClient(create_app(settings)) as client:
            login = client.post('/api/auth/login', json={'email': 'customer@demo.omniops', 'password': DEMO_PASSWORD})
            login.raise_for_status()
            headers = {'Authorization': 'Bearer ' + login.json()['access_token']}

            def invoke(i):
                start = time.perf_counter()
                try:
                    response = client.post('/api/chat', headers=headers, json={
                        'message': 'What is the return policy?', 'language': 'en'})
                    body = response.json()
                    return {'request': i + 1, 'status': response.status_code,
                            'outcome': body.get('outcome'),
                            'latency_ms': round((time.perf_counter() - start) * 1000, 2)}
                except Exception as exc:
                    return {'request': i + 1, 'status': 0, 'error': type(exc).__name__,
                            'latency_ms': round((time.perf_counter() - start) * 1000, 2)}

            start = time.perf_counter()
            with ThreadPoolExecutor(max_workers=concurrency) as pool:
                rows = list(pool.map(invoke, range(requests)))
            elapsed = time.perf_counter() - start
    successes = [r['latency_ms'] for r in rows if r['status'] == 200]
    return {'timestamp_utc': datetime.now(timezone.utc).isoformat(), 'engine': 'demo',
            'database': 'temporary SQLite', 'transport': 'in-process TestClient',
            'requests': requests, 'concurrency': concurrency, 'elapsed_seconds': round(elapsed, 3),
            'http_successes': len(successes), 'answered': sum(r.get('outcome') == 'answered' for r in rows),
            'p50_success_ms': percentile(successes, .5), 'p95_success_ms': percentile(successes, .95),
            'results': rows, 'limitations': 'Synthetic repeated FAQ, no network or live model. SQLite and in-process timing do not predict Cloud Run performance.'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--requests', type=int, default=12)
    parser.add_argument('--concurrency', type=int, default=3)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if not 1 <= args.requests <= 100 or not 1 <= args.concurrency <= min(10, args.requests):
        parser.error('Use 1–100 requests and 1–10 workers, with workers no greater than requests.')
    report = run(args.requests, args.concurrency)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps({k: v for k, v in report.items() if k != 'results'}, indent=2))
    if report['http_successes'] != args.requests:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
