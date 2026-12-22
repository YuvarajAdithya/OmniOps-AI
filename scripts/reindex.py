"""Reindex all stored sources after changing embedding provider/model. Atomic per source."""
from sqlalchemy import select
from app.config import Settings
from app.db import database, Chunk
from app.rag import Embedder


def main():
    settings=Settings()
    engine,sessions=database(settings.database_url)
    embedder=Embedder(settings)
    with sessions() as db:
        groups={}
        for chunk in db.scalars(select(Chunk)):
            groups.setdefault((chunk.tenant_id,chunk.source_id),[]).append(chunk.id)
    for key,ids in groups.items():
        with sessions() as db:
            chunks=[db.get(Chunk,cid) for cid in ids]
            vectors=[embedder.embed(c.body) for c in chunks]
            for chunk,vector in zip(chunks,vectors):
                chunk.embedding,chunk.embedding_model=vector,embedder.model
            db.commit()
            print(f"Reindexed {len(chunks)} passages from {key[1]}")
    engine.dispose()


if __name__=="__main__":
    main()
