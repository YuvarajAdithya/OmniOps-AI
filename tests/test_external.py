import os
import uuid
import pytest
from sqlalchemy import select, text
from app.config import Settings
from app.db import database, initialize, Chunk
from app.rag import Embedder, ingest, retrieve


@pytest.mark.postgres
@pytest.mark.skipif(not os.getenv("TEST_DATABASE_URL"),reason="TEST_DATABASE_URL is not configured; PostgreSQL/pgvector not exercised")
def test_postgres_vector_retrieval_and_isolation(test_url):
    engine,sessions=database(test_url)
    initialize(engine)
    settings=Settings(_env_file=None,engine_mode="demo")
    embedder=Embedder(settings)
    tenant="test-"+str(uuid.uuid4())
    try:
        with sessions() as db:
            ingest(db,embedder,tenant,"returns","Return policy","Unused products can be returned within 30 days. Refund processing takes 5 days.",synthetic=True)
            ingest(db,embedder,tenant+"-other","secret","Secret","Refund secret phrase hidden from other tenants",synthetic=True)
            db.commit()
            hits=retrieve(db,embedder,tenant,"What is the return policy?")
            assert hits and hits[0]["source_id"]=="returns"
            assert all(hit["source_id"]!="secret" for hit in hits)
            assert db.scalar(text("SELECT extversion FROM pg_extension WHERE extname='vector'"))
            assert db.scalar(text("SELECT vector_dims(embedding) FROM chunks LIMIT 1")) == 768
            assert db.scalar(text("SELECT indexdef FROM pg_indexes WHERE schemaname=current_schema() "
                                  "AND indexname='chunks_embedding_hnsw'")).endswith("USING hnsw (embedding vector_cosine_ops)")
    finally:
        with sessions() as db:
            for row in db.scalars(select(Chunk).where(Chunk.tenant_id.in_([tenant,tenant+"-other"]))):
                db.delete(row)
            db.commit()
        engine.dispose()


@pytest.mark.live
@pytest.mark.skipif(os.getenv("RUN_LIVE_GEMINI")!="1",reason="RUN_LIVE_GEMINI=1 required; no live Gemini calls performed")
def test_live_gemini_end_to_end(test_url):
    from fastapi.testclient import TestClient
    from app.main import create_app
    from app.seed import DEMO_PASSWORD
    settings=Settings(engine_mode="gemini", database_url=test_url,seed_demo=True,app_env="development")
    with TestClient(create_app(settings)) as client:
        token=client.post("/api/auth/login",json={"email":"customer@demo.omniops","password":DEMO_PASSWORD}).json()["access_token"]
        headers={"Authorization":"Bearer "+token}
        assert client.get("/ready").json() == {"status":"ready"}
        for question, route, source in [
            ("Where is ORD-1001?", "orders", "order:ORD-1001"),
            ("What is the return window?", "knowledge", "policy-returns"),
        ]:
            response=client.post("/api/chat",headers=headers,json={"message":question})
            assert response.status_code==200
            result=response.json()
            assert result["engine"]=="gemini" and result["outcome"]=="answered",result
            assert result["route"] == route
            assert source in {citation["source_id"] for citation in result["citations"]}
