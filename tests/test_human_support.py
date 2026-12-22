from uuid import uuid4

import pytest

from app.db import User
from app.security import token_for
from conftest import login


def handoff(client, customer):
    response = client.post("/api/chat", headers=customer, json={"message": "I want a human"})
    assert response.status_code == 200, response.text
    return response.json()


def reply(message):
    return {"message": message, "request_id": str(uuid4())}


def test_shared_transcript_resolution_and_retries(client, customer):
    agent = login(client, "agent")
    chat = handoff(client, customer)
    tid = chat["ticket_id"]
    mine, staff = f"/api/my-tickets/{tid}", f"/api/tickets/{tid}"
    assert [r["id"] for r in client.get("/api/my-tickets", headers=customer).json()] == [tid]
    messages = [
        ("staff", "How can I help?"),
        ("user", "எனது ஆர்டர் எங்கே?"),
        ("staff", "मैं आपका ऑर्डर देख रहा हूँ।"),
        ("user", "దయచేసి వివరాలు పంపండి."),
        ("staff", "Haan, main update bhej raha hoon."),
    ]
    for role, message in messages:
        path, headers = (staff, agent) if role == "staff" else (mine, customer)
        payload = reply(message)
        result = client.post(path + "/messages", headers=headers, json=payload)
        assert result.status_code == 200, result.text
    snapshot = client.get(mine, headers=customer).json()
    assert snapshot == client.get(staff, headers=agent).json()
    assert [(m["role"], m["body"]) for m in snapshot["messages"][2:]] == messages
    assert all(m["author"] for m in snapshot["messages"][2:])
    history = client.get("/api/conversations/" + chat["conversation_id"], headers=customer).json()
    assert [m["body"] for m in history] == [m["body"] for m in snapshot["messages"]]
    assert client.get("/api/metrics", headers=agent).json()["requests"] == 1
    assert client.post(mine + "/messages", headers=customer, json=reply("  ")).status_code == 422
    assert client.patch(staff, headers=agent, json={"status": "resolved"}).is_success
    assert client.get(mine, headers=customer).json()["status"] == "resolved"
    assert client.post(staff + "/messages", headers=agent, json=payload).json() == result.json()
    changed = dict(payload, message="Changed reply")
    assert client.post(staff + "/messages", headers=agent, json=changed).status_code == 409
    for path, headers in [(mine, customer), (staff, agent)]:
        assert client.post(path + "/messages", headers=headers, json=reply("Another reply")).status_code == 409
    assert client.patch(staff, headers=agent, json={"status": "open"}).is_success
    assert client.post(mine + "/messages", headers=customer, json=reply("Thanks")).is_success
    assert len(client.get(staff + "/messages", headers=agent).json()) == 8


def test_support_visibility(client, customer):
    other = login(client, "other")
    tid = handoff(client, customer)["ticket_id"]
    with client.app.state.sessions() as db:
        outsider = User(email="agent@another.test", name="Another agent", tenant_id="another",
                        role="agent", password_hash="unused")
        db.add(outsider)
        db.commit()
        other_staff = {"Authorization": "Bearer " + token_for(outsider, client.app.state.settings)}
    assert client.get("/api/my-tickets", headers=other).json() == []
    assert client.get("/api/tickets", headers=other_staff).json() == []
    assert client.put(f"/api/tickets/{tid}/priority", headers=other_staff, json={"priority":"urgent"}).status_code == 404
    assert client.post(f"/api/tickets/{tid}/translate", headers=other_staff, json={"text":"Thank you."}).status_code == 404
    assert client.post(f"/api/tickets/{tid}/messages/{uuid4()}/english", headers=other_staff).status_code == 404
    for viewer in (other, other_staff):
        assert client.get("/api/support/unread", headers=viewer).json() == {"requests": {}, "tickets": {}}
    for base, headers, code in [
        ("my-tickets", {}, 401), ("my-tickets", other, 404),
        ("tickets", customer, 403), ("tickets", other_staff, 404),
    ]:
        path = f"/api/{base}/{tid}"
        assert client.get(path, headers=headers).status_code == code
        assert client.get(path + "/messages", headers=headers).status_code == code
        assert client.post(path + "/messages", headers=headers, json=reply("Hello")).status_code == code
        assert client.post(path + "/read", headers=headers, json={"message_ids": [str(uuid4())]}).status_code == code
        assert client.get(path, headers=headers, params={"include_brief": True}).status_code == code


def test_handoff_brief_keeps_historical_citations_private(client, customer, admin):
    order = client.post("/api/chat", headers=customer, json={"message": "Where is ORD-1001?"}).json()
    cid = order["conversation_id"]

    def ask(message):
        return client.post("/api/chat", headers=customer, json={"message": message, "conversation_id": cid}).json()

    policy = ask("What is the return policy?")
    handoff_turn = ask("Mujhe support specialist se baat karni hai.")
    tid = handoff_turn["ticket_id"]
    path = f"/api/tickets/{tid}"
    agent = login(client, "agent")

    def brief():
        return client.get(path, headers=agent, params={"include_brief": True}).json()["brief"]

    original = brief()
    assert original["request"]["text"] == "Mujhe support specialist se baat karni hai."
    assert original["previous_question"]["text"] == "What is the return policy?"
    assert original["language"] == "Roman-script Hinglish"
    assert original["specialists"] == ["Escalation specialist"]
    assert [check["sources"] for check in original["checks"]] == [policy["citations"], order["citations"]]
    assert original["checks"][1]["sources"][0]["source_id"] == "order:ORD-1001"
    assert "brief" not in client.get(f"/api/my-tickets/{tid}?include_brief=true", headers=customer).json()
    assert client.get(path + "?include_brief=true", headers=customer).status_code == 403
    assert "brief" not in client.get(path + "?include_brief=true&known_count=6", headers=agent).json()
    assert client.post("/api/knowledge", headers=admin, json={
        "source_id": "policy-returns", "title": "New policy", "text": "A new return period applies to future orders."
    }).is_success
    assert client.post(path + "/messages", headers=agent, json=reply("Following up")).is_success
    ask("Where is ORD-1002?")
    assert brief() == original
    assert ask("I want a human")["ticket_id"] == tid
    updated = brief()
    assert updated["id"] != original["id"]
    assert updated["checks"][0]["sources"][0]["source_id"] == "order:ORD-1002"


@pytest.mark.parametrize("message,language", [
    ("Please connect me with a human support specialist.", "English"),
    ("உதவி நிபுணருடன் பேச விரும்புகிறேன்.", "Tamil"),
    ("मुझे सहायता टीम से बात करनी है।", "Hindi in Devanagari"),
    ("నాకు సహాయ బృందంతో మాట్లాడాలి.", "Telugu"),
    ("Mujhe support specialist se baat karni hai.", "Roman-script Hinglish"),
])
def test_brief_for_direct_handoff(client, customer, admin, message, language):
    chat = client.post("/api/chat", headers=customer, json={"message": message}).json()
    result = client.get(f"/api/tickets/{chat['ticket_id']}?include_brief=true", headers=admin).json()
    assert result["brief"]["language"] == language
    assert result["brief"]["request"] == {"id": result["messages"][0]["id"], "text": message}
    assert result["brief"]["checks"] == []
    assert result["brief"]["previous_question"] is None


def test_unavailable_order_has_no_evidence(client, customer, admin):
    chat = client.post("/api/chat", headers=customer, json={"message": "Track ORD-2001"}).json()
    result = client.get(f"/api/tickets/{chat['ticket_id']}?include_brief=true", headers=admin)
    assert "Travel Speaker" not in result.text
    assert result.json()["brief"]["checks"] == []
    assert result.json()["brief"]["specialists"] == ["Order specialist", "Escalation specialist"]


def test_unread_tracks_only_seen_incoming_replies_per_viewer(client, customer, admin):
    agent = login(client, "agent")
    tid = handoff(client, customer)["ticket_id"]
    mine, staff = f"/api/my-tickets/{tid}", f"/api/tickets/{tid}"

    def counts(headers):
        return client.get("/api/support/unread", headers=headers).json()

    def acknowledge(path, headers, *ids):
        return client.post(path + "/read", headers=headers, json={"message_ids": ids})

    assert client.get("/api/support/unread").status_code == 401
    assert counts(agent) == {"requests": {}, "tickets": {}}
    first = client.post(staff + "/messages", headers=agent, json=reply("पहला जवाब")).json()["id"]
    snapshot = client.get(mine, headers=customer).json()
    assert snapshot["messages"][-1]["id"] == first
    assert client.get(mine, params={"known_count": 3}, headers=customer).json()["messages"] is None
    second = client.post(staff + "/messages", headers=agent, json=reply("दूसरा जवाब")).json()["id"]
    assert client.get(mine, params={"known_count": 3}, headers=customer).json()["messages"][-1]["id"] == second
    assert counts(customer) == {"requests": {tid: 2}, "tickets": {}}
    assert counts(login(client, "other")) == {"requests": {}, "tickets": {}}
    for _ in range(2):
        assert acknowledge(mine, customer, first).is_success
        assert counts(customer)["requests"] == {tid: 1}
    another = handoff(client, customer)["ticket_id"]
    assert acknowledge(f"/api/my-tickets/{another}", customer, second).is_success
    assert counts(customer)["requests"] == {tid: 1}
    assert client.get("/api/my-tickets", headers=customer).json()[0]["id"] == tid
    assert acknowledge(mine, customer, second).is_success
    assert counts(login(client, "customer"))["requests"] == {}
    customer_msg = client.post(mine + "/messages", headers=customer, json=reply("நன்றி")).json()["id"]
    assert counts(customer)["requests"] == {}
    assert counts(agent)["tickets"] == counts(admin)["tickets"] == {tid: 1}
    assert acknowledge(staff, agent, customer_msg).is_success
    assert counts(agent)["tickets"] == {}
    assert counts(admin)["tickets"] == {tid: 1}
