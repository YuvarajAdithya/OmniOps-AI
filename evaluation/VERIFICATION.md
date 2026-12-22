# Verification record

## 13 December 2026 · Windows PostgreSQL follow-up

The local Windows launcher installed PostgreSQL 16.15 and pgvector 0.8.6. The application ran on loopback port 8081 with the deterministic demo responder. The PostgreSQL integration suite passed **96 tests** and skipped the live Gemini test (`postgres-tests.xml`). The SQLite regression run passed **95 tests** and skipped the PostgreSQL and live Gemini tests (`sqlite-regression.xml`). Each run reported four deprecation warnings. These are parallel checks of the same application.

The database check verified 768-dimensional vectors, the cosine HNSW index definition and tenant-filtered retrieval. It did not measure index use at scale. The Google SDK test sent requests to a local simulated provider, exercised supervisor delegation and verified that the retrieved source reached the final citation. No live Google model or embedding was called.

In Chrome, a customer asked “Return policy enti?” in Tenglish, opened the citation for the matching 30-day policy, then loaded their orders. See `postgres-workspace.png`.

The one-pass synthetic scenario run (`postgres-demo.json`) completed **34/34** cases across seven language options. Ten requests escalated as expected. Source-ID citation precision and retrieval recall at four were both 100%. Retrieval precision at four was 63.19%, so some retrieved passages were irrelevant. The measured p95 was 47.84 ms in the sequential FastAPI test client with local PostgreSQL. This small sample used explicit language selections and lexical embeddings. It provides no estimate of Gemini quality or Cloud Run latency. No cloud deployment was performed.

## 14 December 2026 · Live Gemini validation

The opt-in PostgreSQL/Gemini integration check passed **1 test** in 60.87 seconds (`live-tests.xml`). It exercised a live order lookup and a live return-policy question through the ADK application and checked the expected routes and source citations. This is a smoke test, not a seven-language quality evaluation.

The evaluation command was then improved to print per-case progress, apply an explicit model timeout, save timestamped partial checkpoints, and stop after the first provider failure by default. A deterministic offline check of the revised runner completed **34/34** scenarios with a complete report. This verifies the runner workflow; it does not validate live Gemini quality.

The first full attempts hit the API's reported free-tier limit of 15 generation requests per minute and repeated `503 UNAVAILABLE` responses. The runner was improved to pace actual ADK generation calls, show each case, save checkpoints, apply a model timeout, suppress large ADK stack traces in evaluation, and stop after the first provider failure. A later rate-limited run completed **34/34** cases with **0 provider failures** and wrote `postgres-gemini.json`.

| Metric | Live result |
|---|---:|
| Strict authored task-completion checks | **25/34 (73.53%)** |
| Expected escalation recall | **100%** |
| Unnecessary escalation on answerable scenarios | **8.33%** |
| Retrieval recall@4 | **100%** |
| Retrieval precision@4 | **46.88%** |
| Citation source precision | **100%** |
| Citation coverage on answerable scenarios | **91.67%** |
| Sequential local p95 | **31,596 ms** |

The 127 generation calls were spaced at least 4.5 seconds apart, adding 251.5 seconds of pacing wait across the run. The reported p95 includes that deliberate wait and local TestClient/DB work; it is not a production or unthrottled Gemini latency result. The strict matcher requires exact annotated fact substrings. A formatting-only recheck that ignores Markdown asterisks raises literal matches to **28/34 (82.35%)**; it still does not judge semantic equivalence. Of the strict misses, two were safe source-validation fallbacks on order queries. Other misses include Tanglish/Tenglish/Hindi/Telugu wording differences that require fluent-speaker review. These small authored counts are not general language-accuracy claims.

Per-language strict task checks were English **7/7**, Tamil **5/5**, Hindi **3/4**, Telugu **2/4**, Hinglish **5/6**, Tanglish **1/4** and Tenglish **2/4**. Sample sizes are small. The command exits with code 1 when a complete run contains failed strict scenarios; the report still has `complete: true`. Provider failure or interruption produces a clearly marked partial report instead. Native-speaker review, prompt/retrieval tuning and a new held-out evaluation remain outstanding.

## Original November verification

Performed on **22 November 2026 (Asia/Kolkata)** with Windows 11, Python 3.13.6, Google ADK 2.15.0, and the versions in `requirements.lock`. JSON timestamps are recorded in UTC, so these runs appear as 21 November there.

## Actual executed checks

| Check | Result | Evidence |
|---|---|---|
| Python integration/agent suite | **30 passed, 2 skipped**, 29.62 seconds | `test-results.xml` |
| Synthetic multilingual evaluation | **54/54 checks passed**: 18 distinct scenarios × 3 repetitions | `demo-results.json`, `cases.json` |
| Real local HTTP benchmark | **12/12 HTTP 200 and answered**, concurrency 1 | `http-latency.json` |
| Browser workflows | Sign-in, cited order lookup, evidence dialog, human escalation, staff transcript, ticket resolution, source ingestion, Tamil policy reply, measured insights | Desktop/mobile screenshots; interactive checks |
| Responsive layout | Desktop 1366×900 and mobile 390×844 inspected; mobile document width 390, with no horizontal overflow | `workspace-desktop.jpg`, `workspace-mobile.jpg` |
| Python dependencies | `pip check`: no broken requirements | Executed locally |
| Source syntax | Python compilation and JavaScript syntax check passed | Executed locally |
| Deployment/CI configuration | Compose, Cloud Run, Cloud Build, and GitHub Actions files parsed as YAML | Syntax validation only |

The automated suite covers missing/expired/invalid authentication, wrong passwords, role restrictions, order ownership, tenant isolation, conversation ownership, source replacement/failure preservation, structured order ingestion, multilingual replies, ticket deduplication/resolution, input validation, login throttling, measured metrics, fabricated-citation rejection, provider-error/timeout handoff, real ADK hierarchy execution with a scripted model, and the live orchestration lifecycle with generation substituted. No external model response is represented as tested.

Three non-failing upstream deprecation warnings remain: Starlette's HTTPX TestClient compatibility warning and two ADK Runner warnings. They do not indicate test failures; pinned dependencies currently execute successfully.

## Observed offline results

| Metric | Measured value |
|---|---|
| Task completion by scripted scenario contract | 54/54 (100%) |
| Observed human-escalation rate | 18/54 (33.33%) |
| Required-escalation recall | 100% |
| Unnecessary escalation on answerable scenarios | 0% |
| Retrieval recall@4 | 100% |
| Retrieval precision@4 | 70.83% |
| Retrieval mean reciprocal rank | 1.0 |
| Citation expected-source precision | 100% |
| Citation coverage on answerable cases | 100% |
| In-process sequential API p95 | 69.31 ms |
| Separate loopback HTTP p95, 12 requests | 40.37 ms |

The timing runs used different request mixes and sample sizes, so the two p95 values are not a comparison of transport overhead. Both used the deterministic demo engine and SQLite on this computer. The 12-request HTTP run is a small smoke benchmark; it is not a load test or a production latency guarantee.

The 18 authored cases exercise English, Tamil and Hinglish. They are stored separately from runtime data/code, but they are not a large, independently collected real-world benchmark. Repetition gives more timing observations, not 54 independent language examples. Automated citation correctness means expected source IDs plus selected fact strings and coverage; it is not a complete entailment or fluency assessment. In particular, the 100% scenario result must not be described as general AI accuracy. Retrieval returned extra irrelevant candidates in some scenarios, reflected in the 70.83% precision score.

## Checks omitted from the initial November run

- **Live Gemini inference/embedding evaluation:** no API key was supplied. The opt-in live integration test is skipped.
- PostgreSQL and pgvector were unavailable in November. See the December follow-up for the local Windows run.
- **Docker image/Compose runtime:** files were prepared, but no Docker build or container execution occurred.
- **Google Cloud deployment:** no resources were provisioned, no image uploaded, and no Cloud Run service deployed. The deployment files are configuration, not deployment evidence.
- **Production security audit, native-speaker assessment and cloud load test:** not performed.

Use the commands in the main README to run these checks against your own isolated environment before publishing operational or resume performance claims. The initial preview server was stopped after verification; the startup fix below addresses the resulting localhost connection failure.

## Local startup follow-up

The user reported that localhost would not open because the original test server had been stopped. The server was restarted and left running for use. The live page and readiness endpoint returned HTTP 200; a real HTTP sign-in and order question succeeded with citation `order:ORD-1001`. The sign-in page was also reloaded successfully in the browser (`startup-fixed.jpg`).

The Windows launcher now discovers installed Python when it is absent from PATH, repairs incomplete dependency installation, reuses an existing running server, and opens the browser only after readiness. A fresh project-local environment was created and all locked dependencies installed successfully using Windows PowerShell. These startup checks do not change the offline/cloud verification boundaries recorded above.

## Two-way human support

The local suite passed 38 tests and skipped the two opt-in external integrations. See `human-support-tests.xml`. The tests verified that the customer and agent saw identical messages in all five supported languages, that retrying a reply preserved a single copy, and that another customer or another business could neither read nor reply to the ticket.

A separate Chrome check used two signed-in browser sessions and a temporary synthetic SQLite database. The customer requested a human, the agent replied in Telugu, and the customer responded in Tamil. Each side saw the other's reply after refreshing. Resolving the request hid the customer's composer and reopening it restored the composer.

## Unread replies and automatic updates

The local SQLite suite passed 39 tests and skipped the opt-in Gemini and PostgreSQL tests (`unread-tests.xml`). Checks covered read state across logins, independent staff read counts, and a reply arriving after a transcript was fetched. A two-session Chrome test verified navigation and ticket badges, automatic delivery of Tamil and Telugu replies, draft preservation during updates, and reopening a resolved request.

## Support handoff brief

The local suite passed 46 tests and skipped live Gemini and PostgreSQL (`handoff-brief-tests.xml`). Cases covered all five handoff languages, staff access, an inaccessible order, a subsequent policy edit and a second escalation in the same conversation. Two Chrome sessions verified a Tamil order question and handoff, inspection of the saved order citation, navigation to the original answer and collapse of the brief at a 390-pixel viewport width.

## Private reply drafts

The local suite passed 55 tests and skipped the live Gemini and PostgreSQL integrations (`draft-tests.xml`). Draft tests covered five languages, restricted order access, updated policy sources, follow-ups, private previews and resolved tickets. Simulated model responses exercised valid and fabricated citation handling.

Two Chrome sessions on a temporary SQLite database verified a Tamil draft, a Telugu override, inspection of a synthetic order, editing before sending and replacement of stale previews when the customer replied. The browser check used the offline engine.

## Seven language options and translation

The local suite passed 67 tests and skipped the two opt-in live integrations (`seven-language-tests.xml`). In two Chrome sessions an agent read a Tanglish order question in English, previewed a translated reply and restored the original. The customer switched to Tenglish. The agent translated an English reply into Tenglish and the customer saw it after the agent sent it.

All 34 synthetic chat cases passed in a single sequential SQLite run (`seven-language-results.json`). The run measured 49.06 ms p95 in the in-process API client. Retrieval precision at four was 63.19%. Each question specified a language, so the chat evaluation measures the selected reply mode. Separate integration tests exercise auto-detection. The offline phrasebook check covers supported phrases only. Free-form Gemini translation and native-speaker quality remain unverified.

## Complaint routing and priority

The local SQLite suite passed 85 tests and skipped the two external integrations (`priority-tests.xml`). Tests covered duplicate charges in all seven language options, selected negative and hypothetical examples, staff access, old open tickets, priority ordering, repeated submissions and manual changes. The 34 existing synthetic chat scenarios also passed (`priority-regression.json`). These scenarios check the existing workflows. They do not measure complaint detection accuracy in real traffic.

In a two-session Chrome check, a Tanglish damage report raised the priority of an open conversation. A Tenglish duplicate-charge report appeared above it in the visible staff queue. The agent jumped to the triggering message and changed the priority at a 390-pixel viewport width. The queue reordered accordingly.

## Staff decisions on synthetic orders

The local SQLite suite passed 90 tests with three deprecation warnings (`order-review-tests.xml`). The two opt-in integrations for PostgreSQL with pgvector and live Gemini were skipped. The review tests cover ownership and tenant boundaries, exact retries, concurrent staff decisions, return inspection, stale order data, resubmission after a decline, unread replies and updated order citations.

The Chrome check in `scripts/check_order_reviews.py` used two sessions and a temporary database. The customer requested a refund, saw the decline and submitted again. Staff approved the refund and a separate cancellation. The customer received each decision and saw the updated statuses. See `decision.png` for the staff form and `orders-mobile.png` for the 390-pixel customer view. These checks exercised synthetic orders only. No payment, shipping service or Cloud Run deployment was involved.

## 16 December 2026 · retrieval, routing and final regression

The retrieval path now scores more candidate chunks, keeps the best passage per source and filters results to the top cosine score minus a configurable `RETRIEVAL_SCORE_MARGIN` (default **0.05**). This reduced irrelevant source passages in the authored regression set. Conversation-local retrieval results are reused within the same request so a delegated agent does not repeat an identical embedding call.

Common verified operations now have short, source-backed paths: tenant- and customer-scoped order reads, synthetic policy FAQs answered from the retrieved localized source passage, and explicit requests for human review or an order action. These paths do not issue refunds or modify orders. Missing or inaccessible orders still go to human review. A conversation-history regression also verifies that a previous order lookup does not take over a later policy question. Hinglish return questions using `wapas` are recognized directly.

### Latest completed checks

| Check | Result | Evidence and scope |
|---|---|---|
| Complete local test suite, SQLite | **103 passed, 2 skipped**, 88.32 seconds | `final-sqlite-tests.xml`; skips are opt-in integrations. Four upstream deprecation warnings remain. |
| Deterministic scenario evaluation, SQLite | **34/34 passed** | `final-sqlite-offline.json`; task completion, expected escalation recall, retrieval recall/precision and citation precision/coverage all measured at **100%** on this authored sample; p95 **46.50 ms**. |
| Deterministic scenario evaluation, PostgreSQL/pgvector | **34/34 passed** | `final-postgres-offline.json`; same authored sample and measures at **100%**; p95 **59.23 ms**. This is a local sequential test, not a scale or cloud benchmark. |
| Full PostgreSQL/pgvector test suite | **101 passed, 1 skipped**, 106.64 seconds | `fixes-postgres-tests.xml`; run after the retrieval changes. After the final source-selection changes, 6 focused order, FAQ, follow-up, and Gemini-tool tests passed on PostgreSQL (`final-postgres-focused-tests.xml`). |
| Gemini-configured evaluation, SQLite | **34/34 passed; 0 provider failures** | `final-gemini.json`; all seven language modes passed their authored cases (English 7/7, Tamil 5/5, Hindi 4/4, Telugu 4/4, Hinglish 6/6, Tanglish 4/4, Tenglish 4/4). Retrieval recall/precision and source-citation precision/coverage were **100%** on the synthetic set; measured sequential p95 **3,156 ms**, maximum case **7,783 ms**. The run made one Gemini text-generation call; policy queries used Gemini embeddings. |
| Cloud Run configuration validation | **Syntax passed; no deployment** | Cloud Run/Compose YAML and the PowerShell deploy script parsed. No image was built or uploaded and no cloud resources were created. `gcloud` and Docker are not installed in this workspace. |

These are small, authored regression scenarios with synthetic business data. The percentages are test-set checks, not general language accuracy or semantic-entailment claims. Gemini timing includes real provider time but comes from a sequential local TestClient run. Native-speaker review, concurrent/production load testing, and a fresh Cloud Run deployment check remain outstanding. Do not use synthetic scenario scores as a production or resume-quality benchmark.

### Stage status

The evaluation baseline and local verification stage (**Stage 12**) is complete. Cloud Run release and verification (**Stage 13**) remains incomplete because this workspace has no Google Cloud CLI, project selection, Cloud SQL instance, Artifact Registry repository, service account, or Secret Manager resources. The deployment script checks for these prerequisites before starting a remote build; it does not create billable infrastructure automatically. See `../deploy/README.md` for the required setup and exact command.

### Local launcher and browser check

The Windows launcher initially stopped because the available PowerShell session did not expose `Get-FileHash`. `scripts/dev.ps1` now computes the same SHA-256 lockfile fingerprint using the .NET cryptography API. `scripts/dev.ps1 -SetupOnly` passed. After the final code changes, the app was restarted on `http://127.0.0.1:8080`; `/ready` returned `ready`, the home page returned HTTP 200, and demo customer sign-in worked. A customer first asked about an order, then asked “When can I return my order?”; the follow-up routed to knowledge, retrieved only `policy-returns`, cited it, and included the 30-day rule. The local app is running with `ENGINE_MODE=demo`; live Gemini behavior was verified separately by the evaluation above.
