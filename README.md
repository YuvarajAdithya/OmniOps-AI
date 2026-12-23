# OmniOps AI

For a quick interview reference, open [PROJECT_FILE_GUIDE.txt](PROJECT_FILE_GUIDE.txt) to see what each project file does.

For interview preparation, follow the [code walkthrough](docs/CODE_WALKTHROUGH.md) and the short comments beside the main business workflows.

A working MVP for multilingual business support: a responsive web workspace, FastAPI, scoped business-data retrieval, hierarchical Google ADK agents with Gemini, and a human review queue.

## Screenshots and working cases

These screenshots come from local demonstrations using synthetic business data. They show the offline demo mode. Some wording and layout may differ from the latest revision.

### Multilingual policy answer

The customer asks a return-policy question in Tamil. The workspace shows the knowledge specialist and the cited policy passage.

![Desktop workspace showing a Tamil return-policy answer and source evidence](docs/screenshots/desktop-tamil-policy.jpg)

### Tenglish with PostgreSQL

The local PostgreSQL demo shows a Tenglish policy answer and its source evidence.

![PostgreSQL workspace showing a Tenglish policy answer](docs/screenshots/postgres-tenglish-policy.png)

### Human review of a refund

The support agent reviews a synthetic refund request and records a decision. The demo changes the sample order only.

![Refund review dialog with decision and inspection fields](docs/screenshots/refund-review.png)

### Mobile workspace

The mobile views show a Tamil policy conversation and sample order statuses after review.

<p>
  <img src="docs/screenshots/mobile-tamil-policy.jpg" alt="Mobile Tamil policy conversation" width="260" />
  <img src="docs/screenshots/mobile-orders.png" alt="Mobile order list with sample statuses" width="260" />
</p>

**Start here** on Windows by double-clicking **Start PostgreSQL Demo.cmd** for the local vector database or **Start OmniOps.cmd** for the smaller SQLite demo. Both use deterministic replies by default. All bundled accounts, orders and policies are synthetic.

## Run locally

Requires Python 3.11+; this delivery was verified with Python 3.13.6 on Windows. Run commands from this directory.

### Windows, one command

You can also double-click **Start OmniOps.cmd**. It opens the browser after the server is ready. Keep its window open while using OmniOps; closing it stops the local server. If OmniOps is already running, the launcher reopens the existing app.

```powershell
powershell -ExecutionPolicy Bypass -File scripts/dev.ps1
```

The launcher finds Python even when it is not on PATH, creates a project-local environment, installs pinned dependencies, copies `.env.example` only if `.env` is absent, and starts the application. An interrupted installation is retried on the next launch. The execution-policy option applies only to this process.

### Manual setup (Windows)

```powershell
python -m venv .venv
.venv/Scripts/python.exe -m pip install -r requirements.lock
Copy-Item .env.example .env
.venv/Scripts/python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8080
```

### macOS / Linux

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.lock
cp .env.example .env
python -m uvicorn app.main:app --host 127.0.0.1 --port 8080
```

Open [the workspace](http://127.0.0.1:8080) or [interactive API documentation](http://127.0.0.1:8080/docs). Select a demo role to fill its credentials, then sign in.

| Synthetic account | Role | Access |
|---|---|---|
| `customer@demo.omniops` | Customer | Own orders and conversations, tenant knowledge, request assistance |
| `agent@demo.omniops` | Support agent | Tenant orders, queue/transcripts, metrics |
| `admin@demo.omniops` | Administrator | Support access plus source and order ingestion |
| `other@demo.omniops` | Customer | A separate customer's order, useful for isolation checks |

Demo password for all four: `OmniOps-Demo-2026!`. These public sample credentials are **local only**. Never reuse the demo database for production.

Customer conversations support English, Tamil, Hindi, Telugu and three Roman-script combinations with English. Hinglish uses Hindi, Tanglish uses Tamil, and Tenglish uses Telugu. Auto-detect recognizes common spellings and retains the previous reply language for an order number sent on its own. Select a language explicitly for ambiguous wording. Offline policy replies quote available source-language passages.

Try:

- `मेरा ऑर्डर ORD-1001 कहाँ है?`
- `వారంటీ ఎంతకాలం ఉంటుంది?`
- `Where is my order ORD-1001?`
- `எனது ஆர்டர் ORD-1001 எங்கே?`
- `Mera order ORD-1001 kab aayega?`
- `En order ORD-1001 enga irukku?` (Tanglish)
- `Naa order ORD-1001 eppudu vastundi?` (Tenglish)
- `What is the return policy?`
- `பொருளை திருப்பி அனுப்ப எத்தனை நாட்கள் உள்ளன?`
- `Mujhe support specialist chahiye`

Click an answer's citation to inspect its supporting record.

### Try a human handoff

1. Sign in as **Customer** and ask “எனது ஆர்டர் ORD-1001 எங்கே?” After the answer, select **Request human support**. The button uses the selected language or, in auto mode, the most recent AI reply language. Select **Open support conversation** in the assistant's reply. You can return to it through **My requests**.
2. In a separate browser session, sign in as **Support agent**. Open the matching request in **Human queue**. In **Handoff brief**, expand **Order ORD-1001** to inspect the saved record. Select **Show answer in chat** to jump to the original AI reply.
   - Select **Draft reply** for a private suggestion. Expand the source to check the latest order details. Use the language menu to try another language and generate again.
   - Choose **Insert draft** to append the suggestion to your own text. Edit it and select **Send reply** when ready. You can dismiss a preview and write your own response at any time.
3. In the customer session, look for an unread count beside **My requests** and on the matching request. Opening the support conversation clears the displayed incoming replies for your account. **Human queue** gives each staff member their own unread count for customer replies.
4. Leave a conversation open and reply in either session. A visible tab checks for updates every five seconds and preserves the text you are typing. Both people see the original wording, including mixed-language messages.
5. In the staff queue, select **Mark resolved**. Both people can still read the exchange. Staff can select **Reopen** to accept more replies.

### Review a refund or cancellation

This workflow runs only in development on synthetic orders. It updates the sample database and sends an in-app reply. It never contacts a payment processor or shipping provider.

1. As **Customer**, open **Orders**. Select **Request cancellation** for the processing lamp (`ORD-1002`) or **Request refund** for the delivered sleeve (`ORD-1003`). Enter a reason and submit. The order stays unchanged while the request is pending. The in-transit order is ineligible.
2. In a private window, sign in as **Support agent** or **Administrator**. Open the pending request in **Human queue**. Select **Review refund** or **Review cancellation**, choose a decision and add a note for the customer. A full refund approval requires confirming the simulated return inspection.
3. Check **My requests** as the customer. The decision resolves the conversation, displays the outcome in the request language and includes the staff note as written. Decline first to try resubmitting. Approval changes the status in **Orders** to **Refunded** or **Cancelled** and prevents a second approval.

To repeat the browser test with an isolated sample database, install Playwright in the development environment with `python -m pip install playwright` and run `python -m scripts.check_order_reviews` with Google Chrome installed. The script saves the staff dialog and mobile order list in `evaluation/`.

### Try complaint routing

As **Customer**, start separate chats for “I need a human”, “En order damage aagi vandhuchu.” and “Naa order ki rendu sarlu amount debit ayindi.” In **Human queue**, the support agent sees open requests first, with **Urgent** payment reports above **High** damage, missing delivery and formal complaint reports. **Standard** covers routine handoffs. Unread reply counts and creation time break ties. The visible staff queue checks for changes every five seconds.

Open a request to inspect the priority and use **View message** to jump to the customer's report. Staff can change the priority of an open request. A later customer message can raise it again. A new escalation after resolution starts a fresh assessment. A direct staff reopen preserves the prior priority.

The same phrase rules run in demo and Gemini modes across the seven language options. They recognize selected incident wording and exclude some hypothetical and negated phrases. Unfamiliar wording can be missed and ambiguous phrasing can be misclassified. Priority reflects a customer report. Staff verify the underlying facts before acting. Local startup checks older open tickets once for unclassified complaints.

### Read and reply across languages

In **Human queue**, select **Read in English** under a customer message. The English version appears alongside the original for staff. To reply, leave the language menu on **Customer language** or choose a specific language. Type “Your order ORD-1001 is in transit.” and select **Translate my reply**. Review the private preview, select **Use translation**, then edit and send. **Restore original** is available before editing the inserted translation.

The offline phrasebook supports common questions, the handoff prompts and short replies such as “Please share your order number.” and “Thank you for your patience.” It flags unfamiliar wording. Gemini mode sends only the selected text to the translation model for free-form translation and checks that order IDs and numbers are preserved. Staff should review wording before sending.

## PostgreSQL + pgvector

### Windows without Docker

Double-click **Start PostgreSQL Demo.cmd** and keep the window open. The first run needs internet access. It downloads a checksum-verified micromamba archive and installs PostgreSQL 16.15 and pgvector 0.8.6 from conda-forge for Windows x64. The workspace opens at [127.0.0.1:8081](http://127.0.0.1:8081). Sign in with the same demo accounts. The top bar shows PostgreSQL alongside the response mode.

The launcher stores the cluster and randomly generated local passwords in `%LOCALAPPDATA%\OmniOps\postgres-demo` for this Windows account. Keep this directory private. Copies of the launcher under that account share this database. PostgreSQL listens on loopback port 55432. The application uses a separate non-superuser role. The SQLite demo on port 8080 retains its own data. No history is copied between the two.

After setup, these PowerShell commands run from the project directory. The test and evaluation commands use temporary schemas in a separate test database. Stop the app with Ctrl+C before stopping PostgreSQL.

```powershell
.venv\Scripts\python.exe -m scripts.local_postgres test
.venv\Scripts\python.exe -m scripts.local_postgres evaluate
.venv\Scripts\python.exe -m scripts.local_postgres stop
```

### Docker Compose

With Docker Engine and Compose installed:

```bash
docker compose up --build
```

This starts PostgreSQL 16 with pgvector, a persistent database volume, and the app at port 8080. Both published ports bind to loopback. Stop the Python preview first if it uses the same port. `docker compose down` stops services without deleting data. The Compose password is a documented local sample value.

For a Python process talking to the Compose database:

```bash
docker compose up -d db
```

Set in `.env`:

```dotenv
DATABASE_URL=postgresql+psycopg://omniops:local-synthetic-only@127.0.0.1:5432/omniops
```

Development startup initializes tables, the `vector` extension and an HNSW cosine index. Production startup performs no schema or seed mutations: initialize the schema explicitly using the bootstrap command below.

## Enable real Gemini / ADK

For the Windows PostgreSQL launcher, put only the key in the existing `GOOGLE_API_KEY` entry in your private `.env`. The following commands explicitly select Gemini. The test uses synthetic data and checks the expected order and policy citations through Google ADK. API calls may incur charges. Stop the offline app on port 8081 before starting the live one. The regular PostgreSQL demo launcher always selects offline replies.

```powershell
.venv\Scripts\python.exe -m scripts.local_postgres test --gemini
.venv\Scripts\python.exe -m scripts.local_postgres serve --gemini --browser
```

The optional `evaluate --gemini` action runs the full scenario set and can make many billable requests. A passing offline SDK test uses a local simulated provider. It cannot verify Gemini access or model quality.

For a low-quota Gemini project, pace model calls during the full evaluation:

```powershell
.venv\Scripts\python.exe -m scripts.local_postgres evaluate --gemini --min-llm-interval 4.5
```

This spaces generation calls; it cannot prevent temporary provider `503` responses. The evaluation records the pacing, and its measured p95 includes the added wait.

The live evaluator prints each scenario as it starts and finishes, saves timestamped checkpoints, and stops after the first provider failure by default. Pressing Ctrl+C preserves the most recently completed cases in a report marked `complete: false`; it does not present partial data as a full score.

A complete run exits with code 1 if any strict scenario check fails, while still writing the complete scorecard. An early provider failure or Ctrl+C writes an incomplete checkpoint instead. Check the report's `complete` field before interpreting any scores.

The default generation model follows [Google's migration guidance for Gemini 2.5 Flash](https://ai.google.dev/gemini-api/docs/deprecations). Older installations can update `GEMINI_MODEL` in their private settings. The embedding integration uses [Gemini Embedding 001 retrieval task types](https://ai.google.dev/gemini-api/docs/embeddings) and 768 dimensions.

### Standard Python launcher and Compose

Set these values in your local `.env`, keeping the key out of source control:

```dotenv
ENGINE_MODE=gemini
GOOGLE_API_KEY=your-key-here
GEMINI_MODEL=gemini-3.5-flash-lite
EMBEDDING_MODEL=gemini-embedding-001
```

Restart the server. The configured model must be available to your project; the model name can be changed without editing code. Calls use the Gemini Developer API and may incur provider charges. No API key is included in this delivery. The UI badge reports configured mode, not a successful provider health check.

In Gemini mode, real ADK `AgentTool` delegation connects the operations supervisor to three specialists. The order agent calls a scoped SQL lookup; the knowledge agent retrieves embedded passages; the escalation agent requests human review. The supervisor can call multiple specialists. A maximum LLM-call budget and timeout bound each request. Invalid citations, missing evidence, or provider failures fall back to a persisted handoff.

Gemini embeddings use 768 dimensions, retrieval query/document task types, and explicit normalization. The database records each chunk's embedding model. Never compare different model spaces: after changing mode or embedding model, run:

```bash
python -m scripts.reindex
```

Synthetic policies automatically reindex on development startup if their embedding model changes. User-ingested sources require the explicit command. Reindexing processes each source atomically; stop concurrent ingestion during this maintenance command. SQLite computes cosine similarity in Python for local use; PostgreSQL executes filtered cosine ranking with pgvector. The offline `demo-lexical-v1` adapter is a hashed lexical vector with a small multilingual alias vocabulary, not a semantic embedding model.

## Data and source ingestion

The sample structured dataset is `data/orders.csv`; the unstructured dataset is `data/policies.json`. All entries are fictional. Documents are split into 1,000-character passages with 150-character overlap, stored with provenance, and replaced by `(tenant_id, source_id)`. Embeddings are computed before replacing the previous source; failed indexing preserves the old version.

Retrieval ranks tenant-scoped passages, keeps the best passage per source, then drops candidates more than `RETRIEVAL_SCORE_MARGIN` below the top similarity score (default `0.05`). This reduces low-value policy matches in the included multilingual set. Tune the margin against your own held-out documents and questions; a narrow margin can omit a second source that is genuinely relevant.

Admins can paste text or Markdown in **Knowledge → Add source**, or use the import command:

```bash
python -m scripts.import_data document ./policy.md --email admin@demo.omniops --source-id store-policy
python -m scripts.import_data orders ./data/orders.csv --email admin@demo.omniops --synthetic
```

Both commands prompt privately for the password and use authenticated APIs. The document importer accepts `--language` with `en`, `ta`, `hi`, `te`, `hi-en`, `ta-en` or `te-en`. Each CSV row requires `order_number,customer_email,item,status,eta`. Customers must already exist in the same tenant. Order numbers follow `ORD-<digits>`. CSV rows commit individually. Retrying updates each order by number. The MVP accepts UTF-8 text/Markdown and CSV.

The knowledge library is shared with **all authenticated users in a tenant**, including customers. Import customer-visible policies only. Document-level/private-staff ACLs are an extension, not an implemented feature.

## Architecture

```mermaid
flowchart TD
    UI[Responsive web workspace] --> API[FastAPI: JWT identity + role checks]
    API --> Supervisor[ADK operations supervisor / Gemini]
    Supervisor --> Orders[Order specialist]
    Supervisor --> Knowledge[Knowledge specialist]
    Supervisor --> Escalation[Escalation specialist]
    Orders --> SQL[Scoped structured SQL records]
    Knowledge --> RAG[Gemini embeddings + scoped pgvector retrieval]
    RAG --> Evidence[Source passages and citation IDs]
    SQL --> Evidence
    Escalation --> Queue[Durable human review ticket]
    Evidence --> Guard[Validate citation IDs / safe handoff on failure]
    Guard --> History[Persist reply, trace and timing]
    Queue --> History
    History --> UI
```

The offline adapter calls the same scoped business tools through deterministic routing. Conversation history is stored in SQL; each live request creates an isolated ADK session with the last eight messages. There is no dependency on per-instance ADK memory between requests. PostgreSQL advisory locks serialize concurrent turns in the same conversation. SQLite is for low-concurrency local demonstrations.

Key files:

- `app/main.py`: HTTP endpoints, dependency-based access checks, persistence and metrics.
- `app/agents.py`: supervisor/specialist definitions, scoped tools, offline adapter, output validation.
- `app/rag.py`: embedding adapters, source replacement and retrieval.
- `app/db.py`: SQLAlchemy schema and pgvector initialization.
- `app/static/`: responsive framework-free UI, no frontend build tool required.
- `tests/`: API integration, isolation, real ADK/scripted model, optional external integrations.
- `evaluation/`: separate scenario labels, per-case measured results and test output.
- `deploy/`: Cloud Run service and Cloud Build configurations.

## API and access control

Sign in with `POST /api/auth/login` and send `Authorization: Bearer <token>` on protected requests. Tokens expire after 60 minutes by default and validate issuer, audience, expiry and algorithm. Roles/tenant ownership are fetched from the database rather than trusted from client input or LLM arguments. Passwords use Argon2. Tokens remain in browser session storage and clear on sign-out; there is no refresh-token feature.

| Endpoint | Access |
|---|---|
| `GET /health`, `GET /ready`, `GET /api/config` | Public operational status; no business data |
| `POST /api/auth/login` | Rate-limited login |
| `GET /api/me`, `POST /api/chat` | Authenticated |
| `GET /api/conversations`, `GET /api/conversations/{id}` | Conversation owner |
| `GET /api/orders` | Own orders for customers; tenant orders for staff |
| `POST /api/orders` | Tenant administrator |
| `POST /api/orders/{number}/reviews` | Development only. Customer who owns the synthetic order. Send action, reason and a request UUID in `request_id`. Reuse that ID for retries. |
| `POST /api/tickets/{tid}/decision` | Development only. Tenant agent or administrator. Send `decision` (approved or declined) and `note`. Refund approval also requires `inspection_confirmed` set to true. |
| `GET /api/knowledge` | Authenticated tenant members |
| `POST /api/knowledge` | Tenant administrator |
| `GET /api/my-tickets`, `GET /api/my-tickets/{id}`, `GET/POST /api/my-tickets/{id}/messages` | Request owner |
| `GET /api/tickets`, `GET /api/tickets/{id}`, `GET/POST /api/tickets/{id}/messages`, `PATCH /api/tickets/{id}` | Tenant support/admin |
| `PUT /api/tickets/{id}/priority` with `{"priority":"standard"}`, `high` or `urgent` | Tenant support/admin, open requests only |
| `GET /api/metrics` | Tenant support/admin |

`GET /api/tickets/{id}?include_brief=true` includes a staff-only brief with the full transcript response. The brief uses saved messages from the latest escalation, the specialist names recorded for that turn and up to three preceding answers with citations. The sources reflect what the AI cited at the time. Later order changes and document edits can make those snapshots outdated. The brief preserves original wording and requires no extra model calls.

`POST /api/tickets/{id}/draft` accepts `{"language":"auto"}` or one of `en`, `ta`, `hi`, `te`, `hi-en`, `ta-en` and `te-en`. Agents and administrators can generate a preview for an open ticket in their business. Auto mode uses the handoff language and detects changes in customer follow-ups. A generic handoff uses the preceding question when available. The draft checks current sources under the customer's identity. The preview includes the engine, language, text, source snapshots and latest message ID. A conversation update clears an outdated preview while preserving text already in the editor.

Staff can request an English preview of a customer message via `POST /api/tickets/{id}/messages/{message_id}/english`. For an open ticket, `POST /api/tickets/{id}/translate` accepts `{"text":"Thank you.","language":"auto"}`. Both endpoints are scoped to the staff member's business. The existing send endpoint publishes the reviewed reply.

Offline mode uses deterministic responses and quotes available policy passages in their source language. Gemini mode uses the ADK team and can incur provider charges. If a cited answer is unavailable, the editor offers a labeled clarification template. Drafts create no customer messages, unread counts or chat metrics. Sending uses the normal staff reply endpoint.

`GET /api/support/unread` returns incoming human reply counts grouped by ticket for the signed-in account. After displaying messages, clients send their IDs to `POST /api/my-tickets/{id}/read` (owner) or `POST /api/tickets/{id}/read` (staff). Acknowledging the same IDs twice is safe. Existing human replies start unread on upgrade. AI exchanges and the initial handoff do not increment the reply counter.

Queries use bound parameters and server-side tenant filters. Agent tools receive the authenticated user through a closure; they cannot choose another identity or tenant. The frontend renders untrusted strings as text, uses no third-party scripts, and sends bearer tokens rather than ambient auth cookies. Responses include CSP, anti-framing, content-type and no-cache headers. Login, chat and indexing have per-process rate limits; use an API gateway/shared limiter for distributed enforcement. Production adds HSTS and rejects the sample signing secret, SQLite and automatic demo seeding.

Citation validation guarantees that shown source IDs came from the current authorized retrieval. It **does not prove that every generated claim is entailed by a source**. The live model may still misunderstand facts or language. Automated fact/source checks and human review remain necessary; no production accuracy claim is made.

## Tests and evaluations

```bash
python -m pytest -q --junitxml=evaluation/test-results.xml
python -m scripts.evaluate --repeat 3 --output evaluation/demo-results.json
```

External tests are opt-in, visibly skipped otherwise:

```powershell
# For Compose, create this empty test database once after starting db.
docker compose exec db createdb -U omniops omniops_test
$env:TEST_DATABASE_URL='postgresql+psycopg://omniops:local-synthetic-only@127.0.0.1:5432/omniops_test'
python -m pytest -m postgres -q
python -m scripts.evaluate --postgres --output evaluation/postgres-demo.json
# Set GOOGLE_API_KEY in the environment or private .env before these commands.
$env:RUN_LIVE_GEMINI='1'
python -m pytest -m live -q
python -m scripts.evaluate --postgres --engine gemini --output evaluation/gemini-results.json
```

For bash, use `export NAME=value` instead. When `TEST_DATABASE_URL` is set, the integration suite uses a random PostgreSQL schema per test and removes it on exit. Use a dedicated empty test database with pgvector installed in public or permission to install it. The harness refuses databases with OmniOps tables in public. Clear the variable to return to SQLite. The GitHub Actions workflow provisions pgvector and runs the suite. CI itself was not run locally.

`scripts.evaluate` uses a separate authored scenario file, never loaded by the application. It reports task-completion accuracy, observed and expected escalation rates, unnecessary escalation, recall@4, precision@4, mean reciprocal rank, source-ID citation precision/coverage, and nearest-rank p95. Task completion requires the expected outcome/route/language, annotated fact substrings, expected cited source, no forbidden data, and a ticket for escalation. These are regression proxies; fluent translation, claim entailment, and broad real-world quality need separate human annotation. Repeated scenarios increase timing samples, not independent quality examples.

Run a real HTTP benchmark against the chosen environment:

```bash
python -m scripts.benchmark --email customer@demo.omniops --requests 12 --concurrency 1
```

It prompts for a password, creates synthetic conversations, includes network timing, and reports failures/escalations separately from successful HTTP latency. Respect rate limits when increasing request counts. Live Gemini benchmarking uses billable calls. The Insights screen measures the latest 1,000 persisted requests, with application-processing latency and no invented task-accuracy score.

When evaluation pacing is enabled, each scenario records the inserted wait separately. `p95_ms` includes that wait; `p95_ms_excluding_eval_pacing_estimate` subtracts only the artificial evaluation wait and still includes real provider, database and API time. Neither value is a Cloud Run load-test result.

See `evaluation/VERIFICATION.md` for the actual checks performed in this delivery. Neither deployment nor live-provider results are implied by a passing offline test.

## Google Cloud Run deployment

Configuration is supplied; **no cloud resources have been created and nothing has been deployed**. The MVP uses a non-root Python container, Cloud SQL PostgreSQL/pgvector, Secret Manager, and a dedicated service account. Follow the detailed checklist in `deploy/README.md`.

## MVP boundaries and next extensions

For a local demonstration and interview preparation, see [the portfolio guide](PORTFOLIO_GUIDE.md) and [the verification record](evaluation/PORTFOLIO_VERIFICATION.md). The Word version is in `docs/OmniOps-Portfolio-Report.docx`.

Implemented: order status, grounded policy answers, durable escalation, transcript review/resolution, role/tenant isolation, persistent conversations, document and CSV ingestion, measured operational insights, test/evaluation commands, and deployment configuration.

One remaining evaluation gap is native-speaker review of multilingual answers. The [review guide](evaluation/LANGUAGE_REVIEW.md) explains how to use the saved answers and source excerpts in `evaluation/language-review-with-evidence.csv` and summarize completed ratings without new API calls.

References used for the integration: [Google ADK agent tools](https://google.github.io/adk-docs/tools-custom/function-tools/), [Gemini embeddings](https://ai.google.dev/gemini-api/docs/embeddings), [pgvector Python/SQLAlchemy integration](https://github.com/pgvector/pgvector-python), [Cloud Run container configuration](https://docs.cloud.google.com/run/docs/configuring/services/containers), [Cloud SQL from Cloud Run](https://docs.cloud.google.com/sql/docs/postgres/connect-run).
