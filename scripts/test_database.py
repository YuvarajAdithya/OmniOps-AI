"""Disposable databases for integration tests and synthetic scenario evaluation."""
from contextlib import contextmanager
import os
from pathlib import Path
import tempfile
from uuid import uuid4

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import make_url
from sqlalchemy.schema import CreateSchema, DropSchema

from app.db import Base


@contextmanager
def isolated_database(postgres):
    if not postgres:
        with tempfile.TemporaryDirectory(prefix="omniops-test-") as folder:
            yield f"sqlite:///{Path(folder)/'test.db'}"
        return
    url = make_url(os.environ["TEST_DATABASE_URL"])
    if url.get_backend_name() != "postgresql" or "options" in url.query:
        raise ValueError("Use a dedicated PostgreSQL TEST_DATABASE_URL without search path options.")
    engine = create_engine(url)
    schema = "omniops_test_" + uuid4().hex
    try:
        with engine.begin() as conn:
            if set(inspect(conn).get_table_names(schema="public")).intersection(Base.metadata.tables):
                raise ValueError("Use a separate test database without OmniOps tables in public.")
            conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA public"))
            conn.execute(CreateSchema(schema))
        try:
            scoped = url.update_query_dict({"options": f"-csearch_path={schema},public"})
            yield scoped.render_as_string(hide_password=False)
        finally:
            with engine.begin() as conn:
                conn.execute(DropSchema(schema, cascade=True))
    finally:
        engine.dispose()
