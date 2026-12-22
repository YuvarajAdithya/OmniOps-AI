from uuid import uuid4

import pytest

from app.db import User
from app.languages import HANDOFF_REQUESTS
from app.security import token_for
from conftest import login


def open_request(client, customer, question, language="en"):
    first = client.post("/api/chat", headers=customer, json={"message": question, "language": language}).json()
    if first["ticket_id"]:
        return first["ticket_id"]
    handoff = client.post("/api/chat", headers=customer, json={
        "message": HANDOFF_REQUESTS[language], "conversation_id": first["conversation_id"]
    }).json()
    return handoff["ticket_id"]


@pytest.mark.parametrize("language,expected", [
    ("en", "Estimated arrival"), ("ta", "வழியில்"), ("hi", "रास्ते में"),
    ("te", "రవాణాలో"), ("hi-en", "Aapka order"), ("ta-en", "Unga order"), ("te-en", "Mee order")
])
def test_customer_language_and_preview_is_private(client, customer, language, expected):
    agent = login(client, "agent")
    tid = open_request(client, customer, "Track ORD-1001", language)
    path = f"/api/tickets/{tid}/draft"
    before = client.get(f"/api/my-tickets/{tid}", headers=customer).json()
    preview = client.post(path, headers=agent, json={}).json()
    assert preview["language"] == language and expected in preview["text"]
    assert preview["engine"] == "demo"
    assert preview["last_message_id"] == before["messages"][-1]["id"]
    assert "[order:" not in preview["text"]
    assert preview["citations"][0]["source_id"] == "order:ORD-1001"
    assert client.get(f"/api/my-tickets/{tid}", headers=customer).json() == before
    assert client.get("/api/support/unread", headers=customer).json()["requests"] == {}
    assert client.get("/api/metrics", headers=agent).json()["requests"] == 2


def test_draft_permissions_and_customer_scope(client, customer, admin):
    tid = open_request(client, customer, "Track ORD-2001")
    path = f"/api/tickets/{tid}"
    with client.app.state.sessions() as db:
        stranger = User(role="agent", tenant_id="different", email="staff@different.test",
                        name="Other agent", password_hash="unused")
        db.add(stranger)
        db.commit()
        outside = {"Authorization": "Bearer " + token_for(stranger, client.app.state.settings)}
    for headers, code in [({}, 401), (customer, 403), (outside, 404)]:
        assert client.post(path + "/draft", headers=headers, json={}).status_code == code
    preview = client.post(path + "/draft", headers=admin, json={}).json()
    assert preview["engine"] == "template" and preview["citations"] == []
    assert "Travel Speaker" not in str(preview)
    assert "receipt" in preview["text"]
    assert client.post(path + "/draft", headers=admin, json={"language":"fr"}).status_code == 422
    client.patch(path, headers=admin, json={"status":"resolved"})
    assert client.post(path + "/draft", headers=admin, json={}).status_code == 409


def test_draft_uses_current_source_and_latest_followup(client, customer, admin):
    tid = open_request(client, customer, "What is the return policy?")
    path = f"/api/tickets/{tid}/draft"
    assert client.post("/api/knowledge", headers=admin, json={
        "source_id":"policy-returns", "title":"Revised returns",
        "text":"The return policy allows returns within 16 days of delivery."
    }).is_success
    draft = client.post(path, headers=admin, json={}).json()
    assert "16 days" in draft["text"]
    assert draft["citations"][0]["title"] == "Revised returns"
    followup = client.post(f"/api/my-tickets/{tid}/messages", headers=customer, json={
        "message":"मेरा ऑर्डर ORD-1002 कहाँ है?", "request_id":str(uuid4())
    }).json()
    new = client.post(path, headers=admin, json={}).json()
    assert new["language"] == "hi" and new["last_message_id"] == followup["id"]
    assert "ORD-1002" in new["text"]
    override = client.post(path, headers=admin, json={"language":"ta"}).json()
    assert "ஆர்டர்" in override["text"]


def test_unverified_model_output_falls_back_to_clarification(client, customer, admin, monkeypatch):
    tid = open_request(client, customer, "Track ORD-1001")
    calls = []

    async def ungrounded(ctx, settings, message, history):
        calls.append((ctx.drafting, ctx.user.role, message))
        return "An unverified promise [invalid]"

    monkeypatch.setattr("app.agents.live_reply", ungrounded)
    monkeypatch.setattr(client.app.state.settings, "engine_mode", "gemini")
    draft = client.post(f"/api/tickets/{tid}/draft", headers=admin, json={}).json()
    assert calls == [(True, "customer", "Track ORD-1001")]
    assert draft["engine"] == "template"
    assert not draft["citations"] and "promise" not in draft["text"]


def test_gemini_draft_uses_cited_order_without_writing_a_message(client, customer, admin, monkeypatch):
    tid = open_request(client, customer, "Track ORD-1001")

    async def cited(ctx, settings, message, history):
        order = ctx.lookup_order("ORD-1001")
        return f"Your order is in transit. [{order['citation_id']}]"

    monkeypatch.setattr("app.agents.live_reply", cited)
    monkeypatch.setattr(client.app.state.settings, "engine_mode", "gemini")
    draft = client.post(f"/api/tickets/{tid}/draft", headers=admin, json={}).json()
    assert draft["engine"] == "gemini" and draft["text"] == "Your order is in transit."
    assert draft["citations"][0]["source_id"] == "order:ORD-1001"
    assert len(client.get(f"/api/my-tickets/{tid}/messages", headers=customer).json()) == 4
