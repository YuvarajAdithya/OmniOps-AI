import math
import threading
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from pathlib import Path
from uuid import UUID, uuid5
from typing import Literal
import jwt
from fastapi import FastAPI, Depends, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlalchemy import func, select, text, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from .config import Settings
from .db import database, initialize, User, Order, OrderReview, Chunk, Conversation, Message, Ticket, Run, SupportRead, TicketPriority
from .order_reviews import ELIGIBLE, Decision, ReviewRequest, decide_review, request_review, review_data
from .security import passwords, DUMMY_HASH, token_for, decode_token
from .rag import Embedder, ingest
from .seed import seed
from .agents import Context, respond
from .languages import Language, LANGUAGES, HANDOFF_REQUESTS, NAMES, customer_language, detect_language
from .translation import translate
from .handoff import handoff_brief
from .drafts import draft_reply
from .triage import LEVELS, Priority, classify, initialize_priorities, priority_fields, record_priority


class Login(BaseModel):
    email: str = Field(max_length=240)
    password: str = Field(max_length=256)


class Chat(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    language: Language | Literal["auto"] = "auto"
    conversation_id: str | None = Field(default=None, max_length=36)


class DocumentInput(BaseModel):
    source_id: str = Field(min_length=1, max_length=100, pattern=r"^[a-zA-Z0-9_-]+$")
    title: str = Field(min_length=1, max_length=200)
    text: str = Field(min_length=20, max_length=30000)
    language: Language = "en"
    synthetic: bool = False


class OrderInput(BaseModel):
    order_number: str = Field(pattern=r"^ORD-\d{1,12}$")
    customer_email: str = Field(max_length=240)
    item: str = Field(min_length=1, max_length=180)
    status: Literal["Processing", "In transit", "Delivered", "Cancelled"]
    eta: str = Field(min_length=1, max_length=80)
    synthetic: bool = False


class TicketUpdate(BaseModel):
    status: Literal["open", "resolved"]


class PriorityUpdate(BaseModel):
    priority: Literal["standard", "high", "urgent"]


class DraftRequest(BaseModel):
    language: Language | Literal["auto"] = "auto"


class TranslateReply(DraftRequest):
    text: str = Field(min_length=1, max_length=4000)


class TicketReply(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    request_id: UUID


class ReadMessages(BaseModel):
    message_ids: list[UUID] = Field(min_length=1, max_length=200)


# Build the FastAPI application and register its routes.
def create_app(settings=None):
    settings = settings or Settings()
    engine, sessions = database(settings.database_url)
    embedder = Embedder(settings)

    @asynccontextmanager
    async def lifespan(app):
        # Production schema/bootstrap is an explicit deployment job, never a startup mutation.
        if settings.app_env == "development":
            initialize(engine)
            with sessions() as db:
                initialize_priorities(db)
                if settings.seed_demo:
                    seed(db, embedder)
        yield
        engine.dispose()

    app = FastAPI(title="OmniOps AI", version="0.1.0", lifespan=lifespan,
                  docs_url="/docs" if settings.app_env == "development" else None,
                  redoc_url=None)
    app.state.sessions, app.state.settings = sessions, settings
    bearer = HTTPBearer(auto_error=False)
    buckets = defaultdict(deque)
    lock = threading.Lock()

    def throttle(key, limit):
        now = time.monotonic()
        with lock:
            # Bound memory and discard idle buckets.
            for stale in [k for k, v in buckets.items() if not v or v[-1] < now-60]:
                del buckets[stale]
            bucket = buckets[key]
            while bucket and bucket[0] < now-60:
                bucket.popleft()
            if len(bucket) >= limit:
                raise HTTPException(429, "Too many requests. Please try again in a minute.", headers={"Retry-After": "60"})
            bucket.append(now)

    def db_session():
        with sessions() as db:
            yield db

    def current_user(credentials: HTTPAuthorizationCredentials = Depends(bearer), db=Depends(db_session)):
        if not credentials:
            raise HTTPException(401, "Sign in to continue", headers={"WWW-Authenticate": "Bearer"})
        try:
            user_id = decode_token(credentials.credentials, settings)
        except jwt.PyJWTError:
            raise HTTPException(401, "Session expired or invalid")
        user = db.get(User, user_id)
        if not user:
            raise HTTPException(401, "Account unavailable")
        return user

    def staff(user=Depends(current_user)):
        if user.role not in ("admin", "agent"):
            raise HTTPException(403, "Support team access required")
        return user

    def admin(user=Depends(current_user)):
        if user.role != "admin":
            raise HTTPException(403, "Administrator access required")
        return user

    @app.middleware("http")
    async def headers(request, call_next):
        if request.method in ("POST", "PUT", "PATCH"):
            try:
                size = int(request.headers.get("content-length", "0"))
            except ValueError:
                size = 200001
            if size > 200000:
                from fastapi.responses import JSONResponse
                return JSONResponse({"detail": "Request too large"}, status_code=413)
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "same-origin"
        response.headers["Content-Security-Policy"] = "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        if settings.app_env == "production":
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        return response

    @app.get("/health")
    def health():
        return {"status": "ok"}

    @app.get("/ready")
    def ready(db=Depends(db_session)):
        db.execute(select(User.id).limit(1))
        db.execute(select(OrderReview.ticket_id).limit(1))
        if engine.dialect.name == "postgresql":
            db.execute(text("SELECT vector_dims('[1,0]'::vector)"))
        return {"status": "ready"}

    @app.get("/api/config")
    def config():
        return {"engine": settings.engine_mode, "database": engine.dialect.name,
                "order_reviews": settings.app_env == "development",
                "handoff_requests": HANDOFF_REQUESTS,
                "demo_accounts": settings.seed_demo and settings.app_env == "development"}

    @app.post("/api/auth/login")
    def login(body: Login, request: Request, db=Depends(db_session)):
        throttle("login:" + (request.client.host if request.client else "unknown"), 12)
        user = db.scalar(select(User).where(User.email == body.email.lower().strip()))
        valid = passwords.verify(body.password, user.password_hash if user else DUMMY_HASH)
        if not valid or not user:
            raise HTTPException(401, "Email or password is incorrect")
        return {"access_token": token_for(user, settings), "token_type": "bearer"}

    @app.get("/api/me")
    def me(user=Depends(current_user)):
        return {"name": user.name, "email": user.email, "role": user.role, "tenant_id": user.tenant_id}

    @app.get("/api/conversations")
    # List saved conversations for the chat history.
    def conversations(user=Depends(current_user), db=Depends(db_session)):
        rows = db.execute(select(Conversation, OrderReview.ticket_id)
                          .outerjoin(Ticket, Ticket.conversation_id == Conversation.id)
                          .outerjoin(OrderReview, OrderReview.ticket_id == Ticket.id)
                          .where(Conversation.tenant_id == user.tenant_id, Conversation.user_id == user.id)
                          .order_by(Conversation.created_at.desc()).limit(100))
        return [{"id": r.id, "title": r.title, "created_at": r.created_at, "review_ticket": tid} for r, tid in rows]

    def own_conversation(db, user, cid):
        row = db.scalar(select(Conversation).where(Conversation.id == cid, Conversation.tenant_id == user.tenant_id,
                                                  Conversation.user_id == user.id))
        if not row:
            raise HTTPException(404, "Conversation not found")
        return row

    @app.get("/api/conversations/{cid}")
    # Load the messages for a saved conversation.
    def conversation(cid: str, user=Depends(current_user), db=Depends(db_session)):
        own_conversation(db, user, cid)
        rows = db.scalars(select(Message).where(Message.conversation_id == cid).order_by(Message.created_at)).all()
        return [{"role": r.role, "body": r.body, "details": r.details} for r in rows]

    @app.post("/api/chat")
    # Process a customer message and save the reply and run details.
    def chat(body: Chat, user=Depends(current_user), db=Depends(db_session)):
        throttle("chat:" + user.id, settings.max_requests_per_minute)
        if not body.message.strip():
            raise HTTPException(422, "Please enter a message")
        start = time.perf_counter()
        if body.conversation_id:
            conv = own_conversation(db, user, body.conversation_id)
            if db.scalar(select(OrderReview.ticket_id).join(Ticket).where(Ticket.conversation_id == conv.id)):
                raise HTTPException(409, "Continue this order review in My requests or start a new chat.")
        else:
            conv = Conversation(tenant_id=user.tenant_id, user_id=user.id, title=body.message[:100])
            db.add(conv)
            db.flush()
        # Per-conversation advisory lock serializes PostgreSQL requests without holding a row write lock during model calls.
        if engine.dialect.name == "postgresql":
            db.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:cid, 0))"), {"cid": conv.id})
        # Read recent messages in chat order for follow-up questions.
        prior = list(reversed(db.scalars(select(Message).where(Message.conversation_id == conv.id)
                                        .order_by(Message.created_at.desc()).limit(8)).all()))
        history = [{"role": row.role, "body": row.body} for row in prior]
        previous = next((r.details.get("language", "en") for r in reversed(prior) if r.role == "assistant"), "en")
        # Use the selected language or detect it from the message.
        language = detect_language(body.message, previous) if body.language == "auto" else body.language
        ctx = Context(db, user, embedder, language)
        # Run the business workflow before saving the exchange.
        result = respond(ctx, settings, body.message, history)
        ticket = db.scalar(select(Ticket).where(Ticket.conversation_id == conv.id))
        fresh_request = not ticket or ticket.status == "resolved"
        if ctx.escalation:
            if not ticket:
                ticket = Ticket(tenant_id=user.tenant_id, user_id=user.id, conversation_id=conv.id,
                                reason=ctx.escalation, language=language)
                db.add(ticket)
            else:
                ticket.status, ticket.reason, ticket.language = "open", ctx.escalation, language
            db.flush()
            if fresh_request:
                record_priority(db, ticket.id, Priority(0, "Routine support request"))
        # Measure the request time for the insights screen.
        latency = round((time.perf_counter()-start)*1000, 2)
        result.update(conversation_id=conv.id, ticket_id=ticket.id if ticket and ctx.escalation else None, latency_ms=latency)
        # Save both sides of the conversation and the run summary.
        customer_message = Message(conversation_id=conv.id, role="user", body=body.message)
        db.add_all([customer_message,
                    Message(conversation_id=conv.id, role="assistant", body=result["answer"], details=result),
                    Run(tenant_id=user.tenant_id, conversation_id=conv.id, engine=settings.engine_mode, language=language,
                        route=result["route"], outcome=result["outcome"], latency_ms=latency)])
        if ctx.priority:
            db.flush()
            record_priority(db, ticket.id, ctx.priority, customer_message.id)
        db.commit()
        return result

    @app.get("/api/orders")
    # Return order records for the orders screen.
    def orders(user=Depends(current_user), db=Depends(db_session)):
        query = select(Order).where(Order.tenant_id == user.tenant_id)
        if user.role == "customer":
            query = query.where(Order.customer_id == user.id)
        rows = db.scalars(query.order_by(Order.order_number).limit(200)).all()
        pending = dict(db.execute(select(OrderReview.order_id, OrderReview.ticket_id).where(
            OrderReview.order_id.in_([row.id for row in rows]), OrderReview.status == "pending")).all())
        result = []
        for row in rows:
            data = {"number": row.order_number, "item": row.item, "status": row.status,
                    "eta": row.eta, "synthetic": row.synthetic}
            if settings.app_env == "development" and row.synthetic and user.role == "customer":
                data["pending_ticket"] = pending.get(row.id)
                if not data["pending_ticket"]:
                    data["available_action"] = next((key for key, status in ELIGIBLE.items() if status == row.status), None)
            result.append(data)
        return result

    @app.post("/api/orders/{number}/reviews")
    # Submit a sample order action for staff review.
    def submit_review(number: str, body: ReviewRequest, user=Depends(current_user), db=Depends(db_session)):
        if settings.app_env != "development" or user.role != "customer":
            raise HTTPException(403, "Only demo customers can submit an order review.")
        throttle("review:" + user.id, settings.max_requests_per_minute)
        return request_review(db, user, number, body)

    @app.post("/api/tickets/{tid}/decision")
    # Save a staff decision on an order request.
    def review_decision(tid: str, body: Decision, user=Depends(staff), db=Depends(db_session)):
        if settings.app_env != "development":
            raise HTTPException(403, "Order decisions are available in the development demo.")
        return decide_review(db, user, tid, body)

    @app.post("/api/orders", status_code=201)
    # Add an order record to the business data.
    def import_order(body: OrderInput, user=Depends(admin), db=Depends(db_session)):
        owner = db.scalar(select(User).where(User.tenant_id == user.tenant_id, User.email == body.customer_email, User.role == "customer"))
        if not owner:
            raise HTTPException(422, "Customer must exist in this business")
        row = db.scalar(select(Order).where(Order.tenant_id == user.tenant_id, Order.order_number == body.order_number))
        if row is None:
            row = Order(tenant_id=user.tenant_id, customer_id=owner.id)
            db.add(row)
        else:
            db.execute(update(Order).where(Order.id == row.id).values(status=Order.status))
            if db.scalar(select(OrderReview.ticket_id).where(
                    OrderReview.order_id == row.id, OrderReview.status.in_(["pending", "approved"]))):
                raise HTTPException(409, "This order has a pending or approved review and cannot be overwritten.")
        row.customer_id = owner.id
        for key, value in body.model_dump(exclude={"customer_email"}).items():
            setattr(row, key, value)
        db.commit()
        return {"number": row.order_number, "status": "saved"}

    @app.get("/api/knowledge")
    # List the available knowledge sources.
    def knowledge(user=Depends(current_user), db=Depends(db_session)):
        rows = db.scalars(select(Chunk).where(Chunk.tenant_id == user.tenant_id).order_by(Chunk.title).limit(500))
        groups = {}
        for row in rows:
            entry = groups.setdefault(row.source_id, {"source_id": row.source_id, "title": row.title, "text": "",
                                                     "synthetic": row.synthetic, "chunks": 0, "embedding_model": row.embedding_model})
            entry["text"] += row.body + "\n"
            entry["chunks"] += 1
        return list(groups.values())

    @app.post("/api/knowledge", status_code=201)
    # Index a new business document for later questions.
    def add_knowledge(body: DocumentInput, user=Depends(admin), db=Depends(db_session)):
        throttle("ingest:" + user.id, 10)
        try:
            count = ingest(db, embedder, user.tenant_id, **body.model_dump())
            db.commit()
        except Exception:
            db.rollback()
            raise HTTPException(503, "Indexing failed. The previous source has been preserved.")
        return {"source_id": body.source_id, "chunks": count}

    def unread_query(user, personal):
        seen = select(SupportRead.message_id).where(SupportRead.viewer_id == user.id,
                                                   SupportRead.message_id == Message.id).exists()
        query = (select(Ticket.id.label("ticket_id"), Message.id.label("message_id"))
                 .join_from(Ticket, Message, Message.conversation_id == Ticket.conversation_id)
                 .where(Ticket.tenant_id == user.tenant_id, ~seen,
                        Message.details["channel"].as_string() == "human_support",
                        Message.details["author_id"].as_string() != user.id,
                        Message.role == ("staff" if personal else "user")))
        if personal:
            query = query.where(Ticket.user_id == user.id)
        return query

    def unread_counts(user, personal):
        incoming = unread_query(user, personal).subquery()
        return (select(incoming.c.ticket_id, func.count().label("n"))
                .group_by(incoming.c.ticket_id))

    @app.get("/api/support/unread")
    def support_unread(user=Depends(current_user), db=Depends(db_session)):
        personal = dict(db.execute(unread_counts(user, True)).all())
        staff_counts = (dict(db.execute(unread_counts(user, False)).all())
                        if user.role in {"agent", "admin"} else {})
        return {"requests": personal, "tickets": staff_counts}

    @app.get("/api/tickets")
    def tickets(user=Depends(staff), db=Depends(db_session)):
        return list_tickets(db, user, personal=False)

    @app.get("/api/my-tickets")
    def my_tickets(user=Depends(current_user), db=Depends(db_session)):
        return list_tickets(db, user, personal=True)

    # Build the support queue with its current ticket details.
    def list_tickets(db, user, personal):
        counts = unread_counts(user, personal).subquery()
        query = select(Ticket).outerjoin(counts, counts.c.ticket_id == Ticket.id).where(Ticket.tenant_id == user.tenant_id)
        if personal:
            query = query.where(Ticket.user_id == user.id)
        else:
            query = query.add_columns(TicketPriority).outerjoin(TicketPriority, TicketPriority.ticket_id == Ticket.id)
            query = query.order_by((Ticket.status == "open").desc(), func.coalesce(TicketPriority.rank, 0).desc())
        query = query.add_columns(OrderReview.status).outerjoin(OrderReview, OrderReview.ticket_id == Ticket.id)
        rows = db.execute(query.order_by(counts.c.n.desc().nulls_last(), Ticket.created_at.desc(), Ticket.id).limit(200))
        result = []
        for row in rows:
            ticket = row[0]
            item = {"id": ticket.id, "reason": ticket.reason, "status": ticket.status, "language": ticket.language,
                    "conversation_id": ticket.conversation_id, "created_at": ticket.created_at}
            if not personal:
                item.update(priority_fields(row[1]))
            if row[-1]:
                item["review_status"] = row[-1]
            result.append(item)
        return result

    def find_ticket(db, tid, user, personal):
        query = select(Ticket).where(Ticket.id == tid, Ticket.tenant_id == user.tenant_id)
        if personal:
            query = query.where(Ticket.user_id == user.id)
        ticket = db.scalar(query)
        if not ticket:
            raise HTTPException(404, "Ticket not found")
        return ticket

    # Load the messages belonging to a support ticket.
    def ticket_rows(db, ticket):
        return db.scalars(select(Message).where(Message.conversation_id == ticket.conversation_id)
                          .order_by(Message.created_at, Message.id)).all()

    # Turn stored messages into a conversation transcript.
    def transcript(rows):
        return [{"id": row.id, "channel": row.details.get("channel"), "role": row.role, "body": row.body, "created_at": row.created_at,
                 "author": row.details.get("author")} for row in rows]

    # Gather the ticket, messages and optional handoff brief.
    def ticket_detail(db, ticket, known_count, include_brief=False):
        result = {"status": ticket.status, "language": ticket.language, "messages": None}
        review = db.get(OrderReview, ticket.id)
        if review:
            result["review"] = review_data(review)
        if include_brief:
            result.update(priority_fields(db.get(TicketPriority, ticket.id)))
        if known_count is None or known_count != db.scalar(
            select(func.count()).select_from(Message).where(Message.conversation_id == ticket.conversation_id)
        ):
            rows = ticket_rows(db, ticket)
            result["messages"] = transcript(rows)
            if include_brief:
                result["brief"] = handoff_brief(ticket, rows)
        return result

    def mark_read(db, tid, user, personal, payload):
        ticket = find_ticket(db, tid, user, personal)
        query = unread_query(user, personal).where(Ticket.id == ticket.id,
                                                   Message.id.in_([str(mid) for mid in payload.message_ids]))
        receipts = [{"viewer_id": user.id, "message_id": mid} for _, mid in db.execute(query)]
        if receipts:
            insert = pg_insert if engine.dialect.name == "postgresql" else sqlite_insert
            db.execute(insert(SupportRead).values(receipts).on_conflict_do_nothing())
            db.commit()
        return {"status": "ok"}

    @app.post("/api/my-tickets/{tid}/read")
    def read_personal_ticket(tid: str, body: ReadMessages, user=Depends(current_user), db=Depends(db_session)):
        return mark_read(db, tid, user, True, body)

    @app.post("/api/tickets/{tid}/read")
    def read_staff_ticket(tid: str, body: ReadMessages, user=Depends(staff), db=Depends(db_session)):
        return mark_read(db, tid, user, False, body)

    @app.get("/api/tickets/{tid}")
    def staff_ticket(tid: str, known_count: int | None = None, include_brief: bool = False,
                     user=Depends(staff), db=Depends(db_session)):
        return ticket_detail(db, find_ticket(db, tid, user, personal=False), known_count, include_brief)

    @app.post("/api/tickets/{tid}/draft")
    # Prepare a source-backed reply for a staff member to edit.
    def suggest_reply(tid: str, body: DraftRequest, user=Depends(staff), db=Depends(db_session)):
        ticket = find_ticket(db, tid, user, personal=False)
        if ticket.status != "open":
            raise HTTPException(409, "Reopen this request before drafting a reply.")
        owner = db.scalar(select(User).where(User.id == ticket.user_id, User.tenant_id == ticket.tenant_id))
        if not owner:
            raise HTTPException(404, "Customer unavailable")
        throttle("draft:" + user.id, settings.max_requests_per_minute)
        return draft_reply(db, settings, embedder, owner, ticket, ticket_rows(db, ticket), body.language)

    # Translate text for a preview before it is sent.
    def translation_preview(user, text, language):
        throttle("translation:" + user.id, settings.max_requests_per_minute)
        try:
            translated = translate(settings, text, language)
        except Exception:
            raise HTTPException(503, "Translation unavailable. Please try again.") from None
        if not translated:
            if settings.engine_mode == "demo":
                raise HTTPException(422, "This phrase is outside the offline phrasebook. Free-form translation requires Gemini.")
            raise HTTPException(422, "Could not verify the translation. Review the original wording.")
        return {"text": translated, "language": language, "language_name": NAMES[language], "engine": settings.engine_mode}

    @app.post("/api/tickets/{tid}/messages/{mid}/english")
    def read_in_english(tid: str, mid: str, user=Depends(staff), db=Depends(db_session)):
        ticket = find_ticket(db, tid, user, personal=False)
        message = db.scalar(select(Message).where(Message.id == mid, Message.role == "user",
                                                   Message.conversation_id == ticket.conversation_id))
        if not message:
            raise HTTPException(404, "Customer message not found")
        return translation_preview(user, message.body, "en")

    @app.post("/api/tickets/{tid}/translate")
    # Prepare a translated version of a support reply.
    def translate_reply(tid: str, body: TranslateReply, user=Depends(staff), db=Depends(db_session)):
        ticket = find_ticket(db, tid, user, personal=False)
        if ticket.status != "open":
            raise HTTPException(409, "Reopen this request before translating a reply.")
        if not body.text.strip():
            raise HTTPException(422, "Enter a reply first.")
        rows = ticket_rows(db, ticket)
        target = customer_language(ticket, rows) if body.language == "auto" else body.language
        preview = translation_preview(user, body.text.strip(), target)
        return {**preview, "last_message_id": rows[-1].id if rows else None}

    @app.get("/api/my-tickets/{tid}")
    def personal_ticket(tid: str, known_count: int | None = None, user=Depends(current_user), db=Depends(db_session)):
        return ticket_detail(db, find_ticket(db, tid, user, personal=True), known_count)

    @app.get("/api/tickets/{tid}/messages")
    def ticket_messages(tid: str, user=Depends(staff), db=Depends(db_session)):
        return transcript(ticket_rows(db, find_ticket(db, tid, user, personal=False)))

    @app.get("/api/my-tickets/{tid}/messages")
    def my_ticket_messages(tid: str, user=Depends(current_user), db=Depends(db_session)):
        return transcript(ticket_rows(db, find_ticket(db, tid, user, personal=True)))

    # Save a human support message to the ticket conversation.
    def save_reply(db, ticket, user, payload, role):
        body = payload.message.strip()
        if not body:
            raise HTTPException(422, "Enter a message")
        mid = str(uuid5(UUID(ticket.id), f"{role}/{user.id}/{payload.request_id}"))
        # A conditional write serializes replies with resolution, including on SQLite.
        opened = db.execute(update(Ticket).where(Ticket.id == ticket.id, Ticket.status == "open")
                            .values(status="open")).rowcount
        prior = db.get(Message, mid)
        if prior:
            if prior.body != body:
                raise HTTPException(409, "This reply ID was already used for a different message")
            return {"id": mid}
        if not opened:
            raise HTTPException(409, "This request is resolved. A support team member can reopen it.")
        throttle("ticket-reply:" + user.id, settings.max_requests_per_minute)
        db.add(Message(id=mid, conversation_id=ticket.conversation_id, role=role, body=body,
                       details={"author": user.name, "author_id": user.id, "channel": "human_support"}))
        if role == "user":
            priority = classify(body)
            if priority:
                db.flush()
                record_priority(db, ticket.id, priority, mid)
        db.commit()
        return {"id": mid}

    @app.post("/api/tickets/{tid}/messages")
    def staff_reply(tid: str, body: TicketReply, user=Depends(staff), db=Depends(db_session)):
        return save_reply(db, find_ticket(db, tid, user, personal=False), user, body, "staff")

    @app.post("/api/my-tickets/{tid}/messages")
    def customer_reply(tid: str, body: TicketReply, user=Depends(current_user), db=Depends(db_session)):
        return save_reply(db, find_ticket(db, tid, user, personal=True), user, body, "user")

    @app.put("/api/tickets/{tid}/priority")
    # Update the support priority chosen by staff.
    def change_priority(tid: str, body: PriorityUpdate, user=Depends(staff), db=Depends(db_session)):
        ticket = find_ticket(db, tid, user, personal=False)
        opened = db.execute(update(Ticket).where(Ticket.id == ticket.id, Ticket.status == "open")
                            .values(status="open")).rowcount
        if not opened:
            raise HTTPException(409, "Reopen this request before changing priority.")
        record_priority(db, tid, Priority(LEVELS.index(body.priority), "Set by support staff"))
        db.commit()
        return {"id": tid, "priority": body.priority}

    @app.patch("/api/tickets/{tid}")
    # Save a change to the ticket status.
    def update_ticket(tid: str, body: TicketUpdate, user=Depends(staff), db=Depends(db_session)):
        row = db.scalar(select(Ticket).where(Ticket.id == tid, Ticket.tenant_id == user.tenant_id))
        if not row:
            raise HTTPException(404, "Ticket not found")
        if db.get(OrderReview, tid):
            raise HTTPException(409, "Order review status is controlled by the staff decision.")
        row.status = body.status
        db.commit()
        return {"id": row.id, "status": row.status}

    @app.get("/api/metrics")
    # Summarize recorded runs for the insights screen.
    def metrics(user=Depends(staff), db=Depends(db_session)):
        rows = db.scalars(select(Run).where(Run.tenant_id == user.tenant_id).order_by(Run.created_at.desc()).limit(1000)).all()
        times = sorted(row.latency_ms for row in rows)
        return {"requests": len(rows), "escalations": sum(r.outcome == "escalated" for r in rows),
                "p95_ms": times[max(0, math.ceil(len(times)*.95)-1)] if times else None,
                "languages": {lang: sum(r.language == lang for r in rows) for lang in LANGUAGES},
                "engines": {mode: sum(r.engine == mode for r in rows) for mode in ["demo", "gemini"]},
                "scope": "Last 1,000 requests in this business; application processing time, not network latency",
                "task_accuracy": None}

    static = Path(__file__).parent / "static"
    app.mount("/static", StaticFiles(directory=static), name="static")

    @app.get("/", include_in_schema=False)
    # Serve the main application page.
    def index():
        return FileResponse(static / "index.html")

    return app


app = create_app()
