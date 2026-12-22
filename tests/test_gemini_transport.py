"""Real SDK and ADK with synthetic responses served only on loopback."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from threading import Thread
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from google import genai
from sqlalchemy import select

from app.agents import Context, respond
from app.config import Settings
from app.db import Chunk, User
from app.rag import Embedder, ingest


@pytest.mark.parametrize("values", [[], [1.0], [0.0]*768, [float("nan")]*768])
def test_invalid_embedding_rejected(values, monkeypatch):
    provider = MagicMock()
    provider.return_value.__enter__.return_value.models.embed_content.return_value = SimpleNamespace(
        embeddings=[SimpleNamespace(values=values)])
    monkeypatch.setattr(genai, "Client", provider)
    settings = Settings(_env_file=None, engine_mode="gemini", google_api_key="synthetic")
    with pytest.raises(ValueError, match="invalid retrieval vector"):
        Embedder(settings).embed("Test document")


def test_sdk_delegates_search_and_returns_authorized_citation(client, monkeypatch):
    calls = []
    key = "local-test-placeholder"
    settings = Settings(_env_file=None, engine_mode="gemini", google_api_key=key,
                        gemini_model="gemini-3.5-flash-lite", embedding_model="gemini-embedding-001")
    question = "What is the return window?"
    parts = [
        {"functionCall": {"name": "knowledge_specialist", "args": {"request": question}}},
        {"functionCall": {"name": "search_knowledge", "args": {"query": question}}},
    ]

    class Provider(BaseHTTPRequestHandler):
        def do_POST(self):
            payload = json.loads(self.rfile.read(int(self.headers["content-length"])))
            calls.append((self.path, self.headers.get("x-goog-api-key"), payload))
            if self.path.endswith(":batchEmbedContents"):
                result = {"embeddings": [{"values": [2.0] + [0.0] * 767}]}
            else:
                result = {"candidates": [{"content": {"role": "model", "parts": [parts.pop(0)]},
                                          "finishReason": "STOP"}]}
            response = json.dumps(result).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(response)))
            self.end_headers()
            self.wfile.write(response)

    real_init = genai.Client.__init__
    with ThreadingHTTPServer(("127.0.0.1", 0), Provider) as server:
        def local_init(self, *, api_key, http_options):
            http_options.base_url = f"http://127.0.0.1:{server.server_port}"
            real_init(self, api_key=api_key, http_options=http_options, vertexai=False)

        monkeypatch.setattr(genai.Client, "__init__", local_init)
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with client.app.state.sessions() as db:
                user = db.scalar(select(User).where(User.email == "customer@demo.omniops"))
                embedder = Embedder(settings)
                ingest(db, embedder, user.tenant_id, "sdk-returns", "Test policy",
                       "Synthetic policy. Return unused items within 30 days.", synthetic=True)
                source = db.scalar(select(Chunk).where(Chunk.source_id == "sdk-returns"))
                assert source.embedding[0] == 1.0
                parts.extend([{"text": f"Within 30 days [{source.id}]"}] * 2)
                result = respond(Context(db, user, embedder, "en"), settings, question, [])
                assert result["outcome"] == "answered", result["escalation_reason"]
                assert result["route"] == "knowledge"
                assert [item["source_id"] for item in result["citations"]] == ["sdk-returns"]
        finally:
            server.shutdown()
            thread.join()
    assert all(header == key for _, header, _ in calls)
    embeddings = [body["requests"][0] for path, _, body in calls if "gemini-embedding-001:batchEmbedContents" in path]
    assert [body["taskType"] for body in embeddings] == ["RETRIEVAL_DOCUMENT", "RETRIEVAL_QUERY"]
    assert all(body["outputDimensionality"] == 768 for body in embeddings)
    generations = [body for path, _, body in calls if "gemini-3.5-flash-lite:generateContent" in path]
    assert len(generations) == 4
    assert "sdk-returns" in json.dumps(generations[2])
