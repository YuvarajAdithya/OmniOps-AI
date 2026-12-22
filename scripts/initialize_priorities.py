"""Backfill missing priority records for an existing database after schema setup."""
from app.config import Settings
from app.db import database
from app.triage import initialize_priorities


if __name__ == "__main__":
    engine, sessions = database(Settings().database_url)
    try:
        with sessions() as db:
            initialize_priorities(db)
    finally:
        engine.dispose()
