"""Tenant-filtered retrieval. Offline vectors are explicitly a lexical test adapter."""
import hashlib
import math
import re
from sqlalchemy import select, cast
from pgvector.sqlalchemy import Vector
from .db import Chunk

ALIASES = {
    "refund": ["refund", "return", "returns", "திருப்ப", "பணம்", "ரீஃபண்ட்", "wapas", "vaapas", "வாபஸ்"],
    "shipping": ["shipping", "delivery", "deliver", "டெலிவரி", "விநியோக", "ship", "கப்பல்"],
    "warranty": ["warranty", "உத்தரவாத", "garanti", "guarantee"],
    "cancel": ["cancel", "cancellation", "ரத்து", "cancelled"],
}


# Split text into words and add matching policy terms for demo search.
def tokens(text):
    lower = text.lower()
    words = re.findall(r"[\w\u0b80-\u0bff]+", lower)
    for canonical, terms in ALIASES.items():
        if any(term in lower for term in terms):
            words.extend([canonical] * 4)
    return words


class Embedder:
    def __init__(self, settings):
        self.settings = settings
        self.model = settings.embedding_model if settings.engine_mode == "gemini" else "demo-lexical-v1"

    # Turn text into a vector for comparing passages with questions.
    def embed(self, text, query=False):
        if self.settings.engine_mode == "gemini":
            from google import genai
            from google.genai import types
            with genai.Client(api_key=self.settings.google_api_key,
                              http_options=types.HttpOptions(timeout=20000)) as client:
                result = client.models.embed_content(model=self.model, contents=text, config=types.EmbedContentConfig(
                    output_dimensionality=768, task_type="RETRIEVAL_QUERY" if query else "RETRIEVAL_DOCUMENT"))
            values = result.embeddings[0].values if result.embeddings else None
            if not values or len(values) != 768 or not all(map(math.isfinite, values)) or not any(values):
                raise ValueError("Gemini returned an invalid retrieval vector")
        else:
            # The local demo hashes words into a repeatable vector.
            values = [0.0] * 768
            for token in tokens(text):
                slot = int.from_bytes(hashlib.sha256(token.encode()).digest()[:4], "big") % 768
                values[slot] += 1
        norm = math.sqrt(sum(x*x for x in values)) or 1
        return [x/norm for x in values]


# Split a document into passages and store their vectors and source details.
def ingest(db, embedder, tenant_id, source_id, title, text, language="en", synthetic=False):
    # Compute all embeddings before replacing a source; a provider failure preserves the old version.
    # Keep short sample policies together so language passages retain their conditions.
    pieces = ([text] if synthetic and len(text) <= 1200 else
              [text[i:i+1000] for i in range(0, max(1, len(text)-150), 850)])
    # Prepare vectors before replacing the old document passages.
    vectors = [embedder.embed(piece) for piece in pieces]
    old = db.scalars(select(Chunk).where(Chunk.tenant_id == tenant_id, Chunk.source_id == source_id)).all()
    for row in old:
        db.delete(row)
    for piece, vector in zip(pieces, vectors):
        db.add(Chunk(tenant_id=tenant_id, source_id=source_id, title=title, body=piece,
                     language=language, synthetic=synthetic, embedding_model=embedder.model, embedding=vector))
    db.flush()
    return len(pieces)


# Rank matching passages and return the strongest sources.
def retrieve(db, embedder, tenant_id, query, limit=4):
    # Expand offline queries into the existing index vocabulary. Stored vectors
    # stay compatible, including business documents indexed before this release.
    if embedder.model == "demo-lexical-v1":
        topics = {"return": ("वापस", "वापसी", "रिफंड", "रिफ़ंड", "రిటర్న్", "వాపసు", "వాపసి", "తిరిగి", "రీఫండ్"),
                  "shipping": ("डिलीवरी", "शिपिंग", "डिलिवरी", "డెలివరీ", "షిప్పింగ్"),
                  "warranty": ("वारंटी", "गारंटी", "వారంటీ", "గ్యారంటీ"),
                  "cancel": ("रद्द", "రద్దు")}
        query += " " + " ".join(topic for topic, terms in topics.items() if any(term in query for term in terms))
    vector = embedder.embed(query, query=True)
    filters = (Chunk.tenant_id == tenant_id, Chunk.embedding_model == embedder.model)
    candidate_limit = max(limit * 8, limit)
    if db.bind.dialect.name == "postgresql":
        # PostgreSQL ranks passages by vector similarity.
        distance = cast(Chunk.embedding, Vector(768)).cosine_distance(vector)
        ranked_chunks = [(row, 1-float(dist)) for row, dist in db.execute(
            select(Chunk, distance).where(*filters).order_by(distance).limit(candidate_limit))]
    else:
        chunks = db.scalars(select(Chunk).where(*filters)).all()
        ranked_chunks = sorted(((c, sum(a*b for a, b in zip(vector, c.embedding))) for c in chunks),
                               key=lambda pair: pair[1], reverse=True)[:candidate_limit]
    threshold = 0.10 if embedder.model == "demo-lexical-v1" else 0.35
    # Score chunks first, then surface one best passage per source. Multilingual
    # business documents often share vocabulary, so distant tail matches add noise.
    # Keep the strongest passage from each source to reduce repeats.
    best_by_source = {}
    for row, score in ranked_chunks:
        previous = best_by_source.get(row.source_id)
        if previous is None or score > previous[1]:
            best_by_source[row.source_id] = (row, score)
    rows = sorted(best_by_source.values(), key=lambda pair: pair[1], reverse=True)[:limit]
    if not rows or rows[0][1] < threshold:
        return []
    best_score = rows[0][1]
    margin = getattr(embedder.settings, "retrieval_score_margin", 0.05)
    return [{"id": row.id, "source_id": row.source_id, "title": row.title, "excerpt": row.body,
             "score": round(score, 4), "synthetic": row.synthetic, "kind": "document"}
            for row, score in rows if score >= threshold and score >= best_score - margin]
