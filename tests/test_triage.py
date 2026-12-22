from uuid import uuid4

import pytest

from app.db import TicketPriority
from app.triage import classify, initialize_priorities
from conftest import login


@pytest.mark.parametrize("language,message", [
    ("en", "I was charged twice for my order ORD-1001."),
    ("ta", "என் ஆர்டருக்கு இரண்டு முறை பணம் பிடித்தார்கள்."),
    ("hi", "मेरे ऑर्डर के लिए दो बार पैसे कट गए।"),
    ("te", "నా ఆర్డర్ కోసం రెండుసార్లు డబ్బు కట్ అయింది."),
    ("hi-en", "Mere order ke liye do baar paise kat gaye."),
    ("ta-en", "En order-ku rendu vaati amount debit aachu."),
    ("te-en", "Naa order ki rendu sarlu amount debit ayindi."),
])
def test_urgent_payment_handoff(client, customer, admin, language, message):
    data = client.post("/api/chat", headers=customer, json={"message": message}).json()
    assert data["language"] == language
    assert data["route"] == "escalation" and data["outcome"] == "escalated"
    assert data["citations"] == []
    queue = client.get("/api/tickets", headers=admin).json()
    assert len(queue) == 1 and queue[0]["id"] == data["ticket_id"]
    assert queue[0]["priority"] == "urgent"
    assert "duplicate charge" in queue[0]["priority_reason"]
    assert "priority" not in client.get("/api/my-tickets", headers=customer).json()[0]
    trigger = queue[0]["priority_message_id"]
    result = client.post(f"/api/tickets/{data['ticket_id']}/messages/{trigger}/english", headers=admin)
    assert "charged twice" in result.json()["text"]


def test_queue_priorities_replies_and_staff_corrections(client, customer):
    agent = login(client, "agent")

    def create(message):
        return client.post("/api/chat", headers=customer, json={"message":message}).json()["ticket_id"]

    def queue():
        return client.get("/api/tickets", headers=agent).json()

    urgent = create("I see an unauthorized transaction")
    high = create("My order ORD-1001 arrived damaged")
    routine = create("Connect me to a human")
    assert [row["id"] for row in queue()] == [urgent, high, routine]
    path = f"/api/tickets/{routine}"
    private = f"/api/my-tickets/{routine}/messages"
    client.post(path + "/messages", headers=agent, json={"message":"I was charged twice", "request_id":str(uuid4())})
    assert queue()[-1]["priority"] == "standard"
    body = {"message":"Naa order ki rendu sarlu amount debit ayindi.", "request_id":str(uuid4())}
    mid = client.post(private, headers=customer, json=body).json()["id"]
    assert queue()[0]["id"] == routine
    assert queue()[0]["priority_message_id"] == mid
    detail = client.get(path + "?include_brief=true", headers=agent).json()
    assert detail["priority"] == "urgent" and detail["priority_message_id"] == mid
    client.post(private, headers=customer, json={"message":"My order arrived damaged.", "request_id":str(uuid4())})
    assert queue()[0]["priority"] == "urgent"
    correction = {"priority":"standard"}
    assert client.put(path + "/priority", headers=customer, json=correction).status_code == 403
    assert client.put(path + "/priority", headers=agent, json={"priority":"unknown"}).status_code == 422
    assert client.put(path + "/priority", headers=agent, json=correction).is_success
    assert client.post(private, headers=customer, json=body).json()["id"] == mid
    assert queue()[-1]["priority_reason"] == "Set by support staff"
    assert queue()[-1]["id"] == routine
    urgent_path = f"/api/tickets/{urgent}"
    assert client.patch(urgent_path, headers=agent, json={"status":"resolved"}).is_success
    assert [row["id"] for row in queue()] == [high, routine, urgent]
    assert client.put(urgent_path + "/priority", headers=agent, json=correction).status_code == 409


@pytest.mark.parametrize("text", [
    "What if I am charged twice?", "I wasn't charged twice.", "What is the policy for a damaged item?",
    "Please track my order ORD-1001", "I need a refund", "URGENT!!!",
    "अगर दो बार पैसे कट जाएं तो क्या करूं?", "Agar do baar paise kat gaye toh?",
])
def test_no_incident_for_general_or_negated_question(text):
    assert classify(text) is None


def test_incident_severity_and_context():
    assert classify("My item is broken and I was charged twice").rank == 2
    assert classify("My order is marked delivered, but I never received it").rank == 1
    assert classify("En order ORD-1001 varala").rank == 1
    assert classify("I want to file a complaint").rank == 1


def test_existing_tickets_and_new_escalation_after_resolution(client, customer, admin):
    chat = client.post("/api/chat", headers=customer, json={"message":"My order arrived damaged."}).json()
    tid = chat["ticket_id"]
    with client.app.state.sessions() as db:
        db.delete(db.get(TicketPriority, tid))
        db.commit()
        initialize_priorities(db)
        assert db.get(TicketPriority, tid).rank == 1
    assert client.patch(f"/api/tickets/{tid}", headers=admin, json={"status":"resolved"}).is_success
    again = client.post("/api/chat", headers=customer, json={
        "conversation_id": chat["conversation_id"], "message":"I need a human"
    }).json()
    assert again["ticket_id"] == tid
    with client.app.state.sessions() as db:
        initialize_priorities(db)
        assert db.get(TicketPriority, tid).rank == 0
