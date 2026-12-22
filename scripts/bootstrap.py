"""Explicit schema and initial account creation; no production default credentials."""
import argparse
import getpass
from sqlalchemy import select
from app.config import Settings
from app.db import database, initialize, User
from app.security import passwords


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--email",required=True)
    parser.add_argument("--name",required=True)
    parser.add_argument("--tenant",required=True)
    parser.add_argument("--role",choices=["admin","agent","customer"],default="admin")
    args=parser.parse_args()
    settings=Settings()
    engine,sessions=database(settings.database_url)
    initialize(engine)
    with sessions() as db:
        if db.scalar(select(User).where(User.email==args.email.lower())):
            raise SystemExit("Account exists. No changes made.")
        password=getpass.getpass("Password (at least 14 characters): ")
        if len(password)<14 or password != getpass.getpass("Repeat password: "):
            raise SystemExit("Passwords must match and contain at least 14 characters.")
        db.add(User(email=args.email.lower(),name=args.name,tenant_id=args.tenant,role=args.role,password_hash=passwords.hash(password)))
        db.commit()
    engine.dispose()
    print("Schema ready. Account created.")


if __name__=="__main__":
    main()
