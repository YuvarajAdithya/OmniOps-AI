"""Transactional staff decisions for synthetic orders in the development app."""
from typing import Literal
from uuid import UUID, uuid5

from fastapi import HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select, update

from .db import Conversation, Message, Order, OrderReview, Ticket, now
from .languages import Language, detect_language
from .triage import Priority, classify, record_priority


ELIGIBLE = {"cancellation": "Processing", "refund": "Delivered"}
FINAL_STATUS = {"cancellation": "Cancelled", "refund": "Refunded"}
DECISION_TEXT = {
    "en": ("Refund approved", "Cancellation approved", "Request declined"),
    "ta": ("பணத்தைத் திருப்பி வழங்க ஒப்புதல் அளிக்கப்பட்டது", "ரத்து செய்ய ஒப்புதல் அளிக்கப்பட்டது", "கோரிக்கை நிராகரிக்கப்பட்டது"),
    "te": ("రీఫండ్ ఆమోదించబడింది", "రద్దు ఆమోదించబడింది", "అభ్యర్థన తిరస్కరించబడింది"),
    "hi": ("रिफ़ंड मंज़ूर हुआ", "ऑर्डर रद्द करने की मंज़ूरी मिली", "अनुरोध अस्वीकार किया गया"),
    "hi-en": ("Refund approve ho gaya", "Cancellation approve ho gayi", "Request decline ho gayi"),
    "ta-en": ("Refund approve aagiduchu", "Cancellation approve aagiduchu", "Request decline aagiduchu"),
    "te-en": ("Refund approve ayindi", "Cancellation approve ayindi", "Request decline ayindi"),
}


class ReviewRequest(BaseModel):
    action: Literal["cancellation", "refund"]
    reason: str = Field(min_length=1, max_length=1000)
    request_id: UUID
    language: Language | Literal["auto"] = "auto"


class Decision(BaseModel):
    decision: Literal["approved", "declined"]
    note: str = Field(min_length=1, max_length=1000)
    inspection_confirmed: bool = False


# Shape the order review into the details shown in the UI.
def review_data(review):
    return {"ticket_id": review.ticket_id, "number": review.number, "item": review.item,
            "action": review.action, "reason": review.reason, "status": review.status,
            "note": review.note, "decided_at": review.decided_at}


# Create a review request for an eligible sample order.
def request_review(db, user, number, body):
    reason = body.reason.strip()
    if not reason:
        raise HTTPException(422, "Describe why you are requesting a review.")
    # Serialize submissions on the order before checking for another pending ticket.
    lock = update(Order).where(Order.tenant_id == user.tenant_id, Order.customer_id == user.id,
                               Order.order_number == number, Order.synthetic.is_(True))
    order_id = db.scalar(lock.values(status=Order.status).returning(Order.id))
    if not order_id:
        raise HTTPException(404, "Sample order not found")
    tid = str(uuid5(UUID(order_id), f"{user.id}/{body.request_id}"))
    prior = db.get(OrderReview, tid)
    if prior:
        if (prior.action, prior.reason) != (body.action, reason):
            raise HTTPException(409, "The request ID already belongs to another submission.")
        return review_data(prior)
    order = db.get(Order, order_id)
    if order.status != ELIGIBLE[body.action]:
        raise HTTPException(409, "The order is no longer eligible for this action.")
    if db.scalar(select(OrderReview.ticket_id).where(OrderReview.order_id == order_id, OrderReview.status == "pending")):
        raise HTTPException(409, "This order already has a pending request. Check My requests.")
    title = f"Demo {body.action} · {number}"
    conversation = Conversation(user_id=user.id, tenant_id=user.tenant_id, title=title)
    db.add(conversation)
    db.flush()
    language = detect_language(reason) if body.language == "auto" else body.language
    ticket = Ticket(id=tid, tenant_id=user.tenant_id, user_id=user.id, conversation_id=conversation.id,
                    reason=title, language=language)
    message = Message(conversation_id=conversation.id, role="user", body=reason,
                      details={"author": user.name, "author_id": user.id, "channel": "human_support"})
    db.add_all([ticket, message])
    db.flush()
    priority = classify(reason)
    record_priority(db, tid, priority or Priority(0, "Order review requested"), message.id if priority else None)
    review = OrderReview(ticket_id=tid, order_id=order_id, number=number, item=order.item,
                         action=body.action, reason=reason)
    db.add(review)
    db.commit()
    return review_data(review)


# Record the staff decision and update the sample order when approved.
def decide_review(db, user, tid, body):
    note = body.note.strip()
    if not note:
        raise HTTPException(422, "Add a decision note for the customer.")
    # Replies and competing staff decisions take the same ticket lock.
    locked = db.scalar(update(Ticket).where(Ticket.tenant_id == user.tenant_id, Ticket.id == tid)
                       .values(status=Ticket.status).returning(Ticket.id))
    review = db.get(OrderReview, tid) if locked else None
    if not review:
        raise HTTPException(404, "Order request not found")
    ticket = db.get(Ticket, tid)
    if review.status != "pending":
        if (review.status, review.note, review.reviewer_id) == (body.decision, note, user.id):
            return review_data(review)
        raise HTTPException(409, "A decision has already been recorded for this request.")
    if ticket.status != "open" or ticket.user_id == user.id:
        raise HTTPException(409, "An open request from another account is required.")
    if body.decision == "approved":
        if review.action == "refund" and not body.inspection_confirmed:
            raise HTTPException(422, "Confirm inspection and return eligibility before approving.")
        change = update(Order).where(
            Order.id == review.order_id, Order.tenant_id == user.tenant_id, Order.customer_id == ticket.user_id,
            Order.synthetic.is_(True), Order.order_number == review.number, Order.item == review.item,
            Order.status == ELIGIBLE[review.action])
        if not db.execute(change.values(status=FINAL_STATUS[review.action], eta="—")).rowcount:
            raise HTTPException(409, "The order changed. Check its current status before proceeding.")
    review.status = body.decision
    review.reviewer_id = user.id
    review.note = note
    review.decided_at = now()
    ticket.status = "resolved"
    refund, cancellation, declined = DECISION_TEXT[ticket.language]
    outcome = declined
    if body.decision == "approved":
        outcome = refund if review.action == "refund" else cancellation
    db.add(Message(conversation_id=ticket.conversation_id, role="staff",
                   body=f"Demo · {review.number} · {outcome}\n{note}",
                   details={"author": user.name, "author_id": user.id, "channel": "human_support"}))
    db.commit()
    return review_data(review)
