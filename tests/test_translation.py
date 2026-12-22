from uuid import uuid4

import pytest

from app.languages import HANDOFF_REQUESTS
from app.translation import offline_translation
from conftest import login


def handoff(client, customer, language, question):
    first = client.post("/api/chat", headers=customer, json={"message": question}).json()
    assert first["language"] == language
    result = client.post("/api/chat", headers=customer, json={
        "message": HANDOFF_REQUESTS[language], "conversation_id": first["conversation_id"]
    }).json()
    assert result["language"] == language
    return result["ticket_id"]


@pytest.mark.parametrize("language,question,expected", [
    ("ta", "எனது ஆர்டர் ORD-1001 எங்கே?", "உங்கள் ஆர்டர்"),
    ("te", "నా ఆర్డర్ ORD-1001 ఎక్కడ ఉంది?", "మీ ఆర్డర్"),
    ("hi", "मेरा ऑर्डर ORD-1001 कहाँ है?", "आपका ऑर्डर"),
    ("hi-en", "Mera order ORD-1001 kahan hai?", "Aapka order"),
    ("ta-en", "En order ORD-1001 enga irukku?", "Unga order"),
    ("te-en", "Naa order ORD-1001 ekkada undi?", "Mee order"),
])
def test_private_translation_round_trip(client, customer, admin, language, question, expected):
    tid = handoff(client, customer, language, question)
    path = f"/api/tickets/{tid}"
    before = client.get(f"/api/my-tickets/{tid}", headers=customer).json()
    mid = before["messages"][0]["id"]
    inbound = client.post(f"{path}/messages/{mid}/english", headers=admin).json()
    assert inbound["text"] == "Where is my order (ORD-1001)?"
    preview = client.post(path + "/translate", headers=admin, json={"text":"Your order ORD-1001 is in transit."}).json()
    assert preview["language"] == language
    assert expected in preview["text"] and "ORD-1001" in preview["text"]
    assert client.get(f"/api/my-tickets/{tid}", headers=customer).json() == before
    assert client.get("/api/support/unread", headers=customer).json()["requests"] == {}


def test_translation_permissions_and_language_change(client, customer):
    agent = login(client, "agent")
    tid = handoff(client, customer, "ta-en", "Enoda order ORD-1001 eppo varum?")
    path = f"/api/tickets/{tid}"
    rows = client.get(path, headers=agent).json()["messages"]
    body = {"text":"Please share your order number."}
    assert client.post(path + "/translate", headers=customer, json=body).status_code == 403
    assert client.post(path + "/translate", json=body).status_code == 401
    assert client.post(path + "/messages/" + rows[0]["id"] + "/english", headers=customer).status_code == 403
    assert client.post(path + "/messages/" + rows[1]["id"] + "/english", headers=agent).status_code == 404
    other = handoff(client, customer, "te-en", "Na order ORD-1001 eppudu vasthundi?")
    assert client.post(f"/api/tickets/{other}/messages/{rows[0]['id']}/english", headers=agent).status_code == 404
    assert client.post(path + "/translate", headers=agent, json={"text":"Unknown text"}).status_code == 422
    for message in ["Naa order ekkada undi?", "ORD-1002"]:
        assert client.post(f"/api/my-tickets/{tid}/messages", headers=customer,
                           json={"message":message, "request_id":str(uuid4())}).is_success
    assert client.post(path + "/translate", headers=agent, json=body).json()["language"] == "te-en"
    assert client.post(path + "/draft", headers=agent, json={}).json()["language"] == "te-en"
    assert client.post(path + "/translate", headers=agent, json=dict(body, language="ta-en")).json()["language"] == "ta-en"
    assert client.patch(path, headers=agent, json={"status":"resolved"}).is_success
    assert client.post(path + "/translate", headers=agent, json=body).status_code == 409


def test_translation_rejects_changed_identifiers_and_amounts(client, customer, admin, monkeypatch):
    tid = handoff(client, customer, "te-en", "Naa order ORD-1001 ekkada undi?")
    monkeypatch.setattr(client.app.state.settings, "engine_mode", "gemini")
    for translated in ["Order ORD-1002 ki 300 rupees", "Order ORD-1001 ki 350 rupees"]:
        monkeypatch.setattr("app.translation.gemini_translation", lambda *args: translated)
        response = client.post(f"/api/tickets/{tid}/translate", headers=admin,
                               json={"text":"Order ORD-1001 costs 300 rupees."})
        assert response.status_code == 422
    assert offline_translation("Please refund me and close my account.", "ta-en") is None
