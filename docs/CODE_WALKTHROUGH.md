# OmniOps code walkthrough

Use this guide to follow a customer question through the project. The short comments in the code point out the same major steps.

## Start with a customer question

1. Open `app/static/app.js` and find `send`. It sends the message and selected language to the chat endpoint, then displays the reply.
2. Open `app/main.py` and find `chat`. It loads recent messages, chooses a language, calls `respond`, and saves the exchange and timing.
3. Open `app/agents.py` and find `respond`. It checks support priority first, then chooses the demo or Gemini path. The result includes the route and any cited sources.
4. Find `build_team` in the same file. The supervisor can delegate to order, knowledge, and escalation specialists. `live_reply` runs the team with ADK. Common requests can use a direct reply path.

## Follow a policy answer

1. In `app/agents.py`, `search_knowledge` calls `retrieve` and keeps the matching sources for the reply.
2. In `app/rag.py`, `ingest` splits documents into passages and stores vectors with source details. `retrieve` compares the question vector with the stored passages and ranks the matches.
3. With PostgreSQL, pgvector performs the similarity ranking. The local demo can use a repeatable word-based vector instead.
4. Back in `app/agents.py`, the reply is checked for source references. In `app/static/app.js`, `renderContext` displays the sources alongside the conversation.

## Follow a human handoff

1. `app/triage.py` checks message phrases for support priority.
2. `app/agents.py` records a handoff reason when human review is needed. `chat` in `app/main.py` saves the support ticket.
3. `app/handoff.py` builds a brief from the request and the recorded source checks.
4. `app/drafts.py` prepares a suggested reply for staff to edit. `app/translation.py` handles translation previews.

## Follow a sample order review

1. `loadOrders` and `openReview` in `app/static/app.js` display orders and open the review form.
2. `request_review` in `app/order_reviews.py` creates the request for an eligible sample order.
3. `decide_review` records the decision and updates the sample order when approved.

## Explain language selection

Open `app/languages.py` and find `detect_language`. It checks native scripts, then common mixed-language words. Short replies can keep the previous language. The supported choices include English, Hindi, Tamil, Telugu, Hinglish, Tenglish, and Tamil-English.

## A short interview explanation

“The browser sends a customer message to FastAPI. The app detects the language and routes the request to the business workflow. For policy questions, retrieval finds relevant passages and the response includes source references. Requests that need a person enter the support queue. The app saves the conversation and timing so the team can inspect the result.”

The bundled demo uses synthetic data. Gemini calls require the live engine configuration. The local demo uses deterministic behavior for supported sample questions.
