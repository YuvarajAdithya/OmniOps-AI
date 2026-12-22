"""Bounded Gemini-configured language evaluation on synthetic examples."""
import argparse
from datetime import datetime, timezone
import json
import logging
from pathlib import Path
import time

from fastapi.testclient import TestClient
from app.config import Settings
from app.main import create_app
from app.seed import DEMO_PASSWORD
from scripts.test_database import isolated_database

CASE_IDS = ('en-order', 'en-return', 'ta-order', 'ta-return', 'hi-order', 'hi-return',
            'te-order', 'te-return', 'hinglish-order', 'hinglish-return',
            'tanglish-order', 'tanglish-return', 'tenglish-order', 'tenglish-return')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error('Choose a new output file to preserve earlier results.')
    logging.getLogger('google').setLevel(logging.CRITICAL)
    logging.getLogger('google_adk').setLevel(logging.CRITICAL)
    cases = {c['id']: c for c in json.loads(Path('evaluation/cases.json').read_text(encoding='utf-8'))}
    report = {'started_utc': datetime.now(timezone.utc).isoformat(), 'complete': False,
              'engine': 'gemini-configured', 'database': 'temporary SQLite', 'results': [],
              'limitations': 'Synthetic examples. Some responses use source-backed fast paths. Not native-speaker review.'}
    args.output.parent.mkdir(parents=True, exist_ok=True)

    def save():
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')

    save()
    try:
        with isolated_database(False) as url:
            settings = Settings(engine_mode='gemini', app_env='development', database_url=url, seed_demo=True)
            report['configured_model'] = settings.gemini_model
            report['configured_embedding_model'] = settings.embedding_model
            with TestClient(create_app(settings)) as client:
                login = client.post('/api/auth/login', json={'email': 'customer@demo.omniops', 'password': DEMO_PASSWORD})
                login.raise_for_status()
                headers = {'Authorization': 'Bearer ' + login.json()['access_token']}
                for case_id in CASE_IDS:
                    case = cases[case_id]
                    start = time.perf_counter()
                    response = client.post('/api/chat', headers=headers, json={
                        'message': case['query'], 'language': case['language']})
                    data = response.json()
                    cited = [c['source_id'] for c in data.get('citations', [])]
                    answer = data.get('answer', '')
                    row = {'id': case_id, 'language': case['language'], 'status': response.status_code,
                           'outcome': data.get('outcome'), 'route': data.get('route'), 'answer': answer,
                           'cited_sources': cited, 'expected_sources': case['sources'],
                           'expected_facts_present': all(f.casefold() in answer.casefold() for f in case['facts']),
                           'expected_source_present': bool(set(cited) & set(case['sources'])),
                           'latency_ms': round((time.perf_counter()-start)*1000, 2)}
                    report['results'].append(row)
                    save()
                    print(f"Completed {len(report['results'])}/{len(CASE_IDS)} {case_id}", flush=True)
                    if response.status_code != 200 or (data.get('escalation_reason') or '').startswith('Provider or retrieval failure ('):
                        report['stopped_reason'] = 'Provider or request failure; evaluation stopped.'
                        save()
                        return 1
                    time.sleep(6)
        report['complete'] = True
    except Exception as exc:
        report['stopped_reason'] = type(exc).__name__
    save()
    return 0 if report['complete'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
