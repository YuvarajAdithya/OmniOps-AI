from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from sqlalchemy import select

from app.db import Order, OrderReview, User
from app.security import token_for
from conftest import login


def request(action):
    return {"action": action, "reason": "Wrong size", "request_id": str(uuid4())}


def orders(client, headers):
    return {row["number"]: row for row in client.get("/api/orders", headers=headers).json()}


@pytest.mark.parametrize("number,action,final", [
    ("ORD-1002", "cancellation", "Cancelled"), ("ORD-1003", "refund", "Refunded")
])
def test_approval_and_exact_retries(client, customer, number, action, final):
    agent = login(client, "agent")
    before = orders(client, customer)[number]
    assert before["available_action"] == action
    path = f"/api/orders/{number}/reviews"
    body = request(action)
    submitted = client.post(path, headers=customer, json=body)
    assert submitted.status_code == 200, submitted.text
    result = submitted.json()
    tid = result["ticket_id"]
    assert result["status"] == "pending"
    assert client.post(path, headers=customer, json=body).json() == result
    assert client.post(path, headers=customer, json=request(action)).status_code == 409
    assert client.post(path, headers=customer, json=dict(body, reason="Edited")).status_code == 409
    pending = orders(client, customer)[number]
    assert pending["pending_ticket"] == tid and pending["status"] == before["status"]
    assert client.get("/api/tickets", headers=agent).json()[0]["review_status"] == "pending"
    ticket = f"/api/tickets/{tid}"
    assert client.patch(ticket, headers=agent, json={"status":"resolved"}).status_code == 409
    decision = {"decision":"approved", "note":"Eligibility checked."}
    if action == "refund":
        assert client.post(ticket + "/decision", headers=agent, json=decision).status_code == 422
        decision["inspection_confirmed"] = True
    approved = client.post(ticket + "/decision", headers=agent, json=decision)
    assert approved.status_code == 200, approved.text
    assert client.post(ticket + "/decision", headers=agent, json=decision).json() == approved.json()
    assert client.post(path, headers=customer, json=body).json() == approved.json()
    assert client.post(ticket + "/decision", headers=agent, json=dict(decision, decision="declined")).status_code == 409
    assert orders(client, customer)[number]["status"] == final
    assert client.post(path, headers=customer, json=request(action)).status_code == 409
    detail = client.get(f"/api/my-tickets/{tid}", headers=customer).json()
    assert detail["status"] == "resolved" and detail["review"]["status"] == "approved"
    assert len(detail["messages"]) == 2 and decision["note"] in detail["messages"][-1]["body"]
    assert client.get("/api/support/unread", headers=customer).json()["requests"] == {tid:1}
    history = client.get("/api/conversations", headers=customer).json()[0]
    assert history["review_ticket"] == tid
    assert client.post("/api/chat", headers=customer,
                       json={"message":"A human please", "conversation_id":history["id"]}).status_code == 409
    answer = client.post("/api/chat", headers=customer, json={"message":f"Track {number}"}).json()
    assert final in answer["answer"] and final in answer["citations"][0]["excerpt"]
    with client.app.state.sessions() as db:
        row = db.get(OrderReview, tid)
        assert db.get(User, row.reviewer_id).role == "agent"
        assert row.decided_at and row.note == decision["note"]


def test_ownership_rejection_and_resubmission(client, customer, admin):
    other = login(client, "other")
    path = "/api/orders/ORD-1003/reviews"
    body = request("refund")
    assert client.post(path, json=body).status_code == 401
    assert client.post(path, headers=other, json=body).status_code == 404
    assert client.post(path, headers=admin, json=body).status_code == 403
    assert client.post(path, headers=customer, json=request("cancellation")).status_code == 409
    assert client.post("/api/orders/ORD-1001/reviews", headers=customer, json=body).status_code == 409
    assert client.post(path, headers=customer, json=dict(body,reason=" ")).status_code == 422
    tid = client.post(path, headers=customer, json=body).json()["ticket_id"]
    decision = f"/api/tickets/{tid}/decision"
    decline = {"decision":"declined", "note":"Return inspection still required."}
    with client.app.state.sessions() as db:
        outsider = User(email="reviewer@test.invalid", tenant_id="outside", role="admin", name="Test", password_hash="unused")
        db.add(outsider)
        db.commit()
        external = {"Authorization":"Bearer " + token_for(outsider, client.app.state.settings)}
    assert client.post(decision, headers=external, json=decline).status_code == 404
    assert client.post(decision, headers=customer, json=decline).status_code == 403
    assert client.post(decision, headers=admin, json=decline).json()["status"] == "declined"
    assert orders(client, customer)["ORD-1003"]["status"] == "Delivered"
    assert client.post(path, headers=customer, json=request("refund")).json()["ticket_id"] != tid


def test_stale_order_and_non_synthetic_records(client, customer, admin):
    path = "/api/orders/ORD-1002/reviews"
    tid = client.post(path, headers=customer, json=request("cancellation")).json()["ticket_id"]
    with client.app.state.sessions() as db:
        order = db.scalar(select(Order).where(Order.order_number == "ORD-1002"))
        order.status = "In transit"
        db.commit()
    response = client.post(f"/api/tickets/{tid}/decision", headers=admin,
                           json={"decision":"approved", "note":"Checked"})
    assert response.status_code == 409
    assert orders(client, customer)["ORD-1002"]["status"] == "In transit"
    record = {"order_number":"ORD-1002","customer_email":"customer@demo.omniops",
              "item":"Changed","eta":"Today","status":"Delivered","synthetic":False}
    assert client.post("/api/orders", headers=admin, json=record).status_code == 409
    record["order_number"] = "ORD-9999"
    assert client.post("/api/orders", headers=admin, json=record).is_success
    assert client.post("/api/orders/ORD-9999/reviews", headers=customer, json=request("refund")).status_code == 404


def test_concurrent_requests_and_decisions(client, customer, admin):
    agent = login(client, "agent")
    path = "/api/orders/ORD-1002/reviews"
    with ThreadPoolExecutor(max_workers=2) as pool:
        submissions = [pool.submit(client.post, path, headers=customer, json=request("cancellation")) for _ in range(2)]
        results = [future.result() for future in submissions]
        assert sorted(r.status_code for r in results) == [200, 409]
        tid = next(r.json()["ticket_id"] for r in results if r.is_success)
        decisions = [pool.submit(client.post, f"/api/tickets/{tid}/decision", headers=headers,
                                 json={"decision":outcome, "note":"Checked"})
                     for headers, outcome in [(admin,"approved"), (agent,"declined")]]
        assert sorted(future.result().status_code for future in decisions) == [200, 409]
    ticket = client.get(f"/api/my-tickets/{tid}", headers=customer).json()
    assert len(ticket["messages"]) == 2
    expected = "Cancelled" if ticket["review"]["status"] == "approved" else "Processing"
    assert orders(client, customer)["ORD-1002"]["status"] == expected
