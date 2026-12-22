# Local completion record

## 22 December 2026

- Updated synthetic return-policy passages to include original packaging in Tamil, Tanglish and Tenglish.
- Kept short synthetic policies together during indexing. Existing recognized sample chunks can be replaced during demo seeding.
- The final focused language, review and sample-chunk run passed 17 tests with one upstream deprecation warning.
- Ran `scripts.benchmark_local` with 24 requests and 3 workers using the offline engine, temporary SQLite and in-process TestClient. All 24 requests answered. p50 was 55.40 ms and p95 was 237.62 ms. Raw results are in `local-concurrent-20261222.json`.
- Prepared seven reviewer packs. No human ratings were recorded.

The local benchmark repeats one synthetic FAQ. It excludes network and live model time and does not establish production performance. The local test runner required loopback access in this environment.

## Your actions

1. Ask fluent speakers to review the relevant packs if you need independent language approval. The packs contain historical answers, so review the latest application wording separately before release.
2. Keep cloud deployment deferred while you want zero spending. Cloud Run, Cloud SQL and model usage can incur charges. A real deployment and production performance check remain unverified.
