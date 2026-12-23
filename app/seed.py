import csv
import hashlib
import json
from pathlib import Path
from sqlalchemy import select
from .db import User, Order, Chunk
from .security import passwords
from .rag import ingest

DATA = Path(__file__).resolve().parent.parent / "data"
DEMO_PASSWORD = "OmniOps-Demo-2026!"


# Identify the bundled sample passages for the seed process.
def sample_body_hashes(chunks):
    """Recognize the prior overlapping sample chunk format."""
    if len(chunks) == 1:
        return {hashlib.sha256(chunks[0].body.encode()).hexdigest()}
    if len(chunks) == 2:
        hashes = set()
        for first, second in ((chunks[0], chunks[1]), (chunks[1], chunks[0])):
            if len(first.body) == 1000 and first.body[-150:] == second.body[:150]:
                hashes.add(hashlib.sha256((first.body + second.body[150:]).encode()).hexdigest())
        return hashes
    return set()


# Populate the demo with clearly labeled sample business data.
def seed(db, embedder):
    people = [("admin", "Admin", "admin"), ("agent", "Support agent", "agent"),
              ("customer", "Aarav · Sample customer", "customer"), ("other", "Other sample customer", "customer")]
    for slug, name, role in people:
        email = f"{slug}@demo.omniops"
        if not db.scalar(select(User).where(User.email == email)):
            db.add(User(email=email, password_hash=passwords.hash(DEMO_PASSWORD), tenant_id="demo-store",
                        role=role, name=name))
    db.flush()
    with (DATA / "orders.csv").open(encoding="utf-8") as source:
        for item in csv.DictReader(source):
            if not db.scalar(select(Order).where(Order.tenant_id == "demo-store", Order.order_number == item["order_number"])):
                customer = db.scalar(select(User).where(User.email == item.pop("customer_email")))
                db.add(Order(tenant_id="demo-store", customer_id=customer.id, **item))
    for item in json.loads((DATA / "policies.json").read_text(encoding="utf-8")):
        existing = db.scalars(select(Chunk).where(Chunk.tenant_id == "demo-store", Chunk.source_id == item["source_id"])).all()
        originals = item.pop("previous_sha256", [])
        current_hash = hashlib.sha256(item["text"].encode()).hexdigest()
        hashes = sample_body_hashes(existing)
        known_sample = (existing and all(row.synthetic for row in existing) and
                        (bool(hashes.intersection(originals)) or
                         (len(existing) > 1 and current_hash in hashes)))
        model_changed = (len(existing) == 1 and existing[0].synthetic and
                         existing[0].body == item["text"] and existing[0].embedding_model != embedder.model)
        if not existing or known_sample or model_changed:
            ingest(db, embedder, "demo-store", synthetic=True, **item)
    db.commit()
