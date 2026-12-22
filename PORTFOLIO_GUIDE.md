# OmniOps AI portfolio guide

## Project overview

OmniOps AI is a multilingual customer-operations workspace. Customers can check synthetic orders, ask about business policies and request a human specialist. Support staff can review conversations and respond. The application stores conversations and source references for later review.

The stack combines Python, FastAPI, Google ADK and Gemini, PostgreSQL with pgvector, and a responsive browser interface. SQLite and a deterministic response mode support a free local demonstration. Cloud Run configuration is included and has not been deployed.

## Five-minute demonstration

1. Open `Start OmniOps.cmd` on Windows. Keep the terminal window open and visit `http://127.0.0.1:8080` if the browser does not open automatically.
2. Select the customer demo account and sign in using the provided demo button. Ask `Track ORD-1001` and inspect the cited order record.
3. Ask `Return panna ethana days irukku?` to demonstrate Tanglish. Try `Return cheyadaniki enni rojulu unnayi?` for Tenglish.
4. Ask for a human specialist. Open a separate browser session as the demo support agent and view the ticket.
5. Send a reply and resolve the ticket. Return to the customer session to show the shared conversation and resolved status.

All business records in the demo are synthetic. A second browser profile or private window keeps the two demo sessions separate.

## Architecture

The web interface calls FastAPI. The supervisor delegates order lookups, knowledge retrieval and human handoffs to specialists. Structured order records provide order facts. Policy documents are indexed as embeddings and retrieved from pgvector on PostgreSQL. Answers carry source references. The offline adapter uses lexical vectors and deterministic responses for local demonstrations.

The live integration supports Gemini through Google ADK. Common order and policy requests can use source-backed fast paths. The application stores the conversation and support ticket in the database. Local SQLite is intended for demonstration and low concurrency.

## Evidence and limitations

The 22 December local workflow check completed five steps using an in-process FastAPI client and temporary SQLite. A separate offline benchmark answered 24 of 24 repeated synthetic FAQ requests with three workers and measured p95 at 237.62 ms. This benchmark excludes network and live model time.

The fresh Gemini-configured language check answered 14 of 14 synthetic order and return questions across seven language modes. All expected fact substrings and source IDs were present. Sequential p95 was 3,088.11 ms. Some answers used fast paths. The small sample does not establish general fluency or claim-level correctness.

Gemini-assisted review of 34 historical examples reported naturalness 4.44/5, factual accuracy 4.85/5 and citation support 5.00/5 across 24 cited examples. These are subjective AI ratings. Independent native-speaker approval remains pending. Cloud deployment and production performance remain unverified.

## Interview talking points

### Why use specialists?

Order lookups, policy retrieval and human handoffs have different data and workflow needs. Delegation keeps these responsibilities clear and lets the supervisor coordinate them.

### How does grounding work?

The application retrieves relevant policy passages or reads structured order records. The answer includes references to the evidence used. A source reference alone cannot prove that every generated claim is supported.

### How did you evaluate the system?

The project includes synthetic scenarios with expected outcomes, facts and source IDs. It measures response time and escalation behavior. The latest language check covers seven modes, including three Roman-script mixed-language modes. Results are limited to the authored examples.

### What would you improve next?

Independent language review, broader real-world evaluation and deployment validation would improve confidence. Cloud hosting requires a billing decision and operational verification. No cloud deployment has been performed.

## Local verification

From the project folder, run `python -m scripts.demo_workflow` for the offline business workflow. Run `python -m scripts.benchmark_local --requests 24 --concurrency 3 --output evaluation/local-benchmark-new.json` for a bounded local timing sample. The local environment and setup instructions are in `README.md`.
