"""Windows development workspace. Never reuse the production database or credentials."""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tarfile
import threading
import webbrowser
from urllib.request import urlopen

import psycopg
from psycopg import sql


ROOT = Path(__file__).resolve().parents[1]
PORT = 55432
INSTALLER = "https://conda.anaconda.org/conda-forge/win-64/micromamba-2.10.0-0.tar.bz2"
CHECKSUM = "6283f25f8142606d86e81a43c7103b5d4f1d5c2027e3f9d7326eff23b33930d8"


def install(home):
    prefix = home / "pg16"
    binary = prefix / "Library/bin"
    if not (binary / "postgres.exe").exists() or not (binary.parent / "lib/vector.dll").exists():
        print("Installing PostgreSQL 16 and pgvector in your local app folder...", flush=True)
        with urlopen(INSTALLER, timeout=60) as response:
            archive = response.read()
        if hashlib.sha256(archive).hexdigest() != CHECKSUM:
            raise SystemExit("Package manager verification failed. Installation stopped.")
        manager = home / "micromamba.exe"
        with tarfile.open(fileobj=io.BytesIO(archive)) as package:
            manager.write_bytes(package.extractfile("Library/bin/micromamba.exe").read())
        subprocess.run([manager, "create", "--no-rc", "-p", prefix, "-y", "-c", "conda-forge",
                        "postgresql=16.15", "pgvector=0.8.6"],
                       env=dict(os.environ, MAMBA_ROOT_PREFIX=str(home / "mamba")), check=True)
    return binary


def start(home, binary, data):
    credentials = home / "credentials.json"
    if not credentials.exists():
        if data.exists():
            raise SystemExit("Missing local credentials. Existing database left untouched.")
        with credentials.open("x") as out:
            json.dump({k: secrets.token_hex(32) for k in ("owner", "app", "jwt")}, out)
    keys = json.loads(credentials.read_text())
    if not (data / "PG_VERSION").exists():
        password = home / "init-password"
        try:
            password.write_text(keys["owner"] + "\n", encoding="ascii")
            subprocess.run([binary / "initdb.exe", "-D", data, "-U", "postgres", "--encoding=UTF8",
                            "--locale=C", "--auth=scram-sha-256", f"--pwfile={password}"], check=True)
        finally:
            password.unlink(missing_ok=True)
    ctl = [binary / "pg_ctl.exe", "-D", data]
    if subprocess.run([*ctl, "status"], stdout=subprocess.DEVNULL).returncode != 0:
        subprocess.run([*ctl, "-l", home / "postgres.log", "-o", f"-h 127.0.0.1 -p {PORT}",
                        "-w", "start"], check=True)
    connection = dict(host="127.0.0.1", port=PORT, user="postgres", password=keys["owner"],
                      connect_timeout=5, autocommit=True)
    with psycopg.connect(**connection, dbname="postgres") as db:
        if not Path(db.execute("SHOW data_directory").fetchone()[0]).samefile(data):
            raise SystemExit("Unexpected PostgreSQL data directory.")
        if not db.execute("SELECT 1 FROM pg_roles WHERE rolname='omniops'").fetchone():
            db.execute(sql.SQL("CREATE ROLE omniops LOGIN PASSWORD {}").format(sql.Literal(keys["app"])))
        for name in ("omniops", "omniops_test"):
            if not db.execute("SELECT 1 FROM pg_database WHERE datname=%s", (name,)).fetchone():
                db.execute(sql.SQL("CREATE DATABASE {} OWNER omniops").format(sql.Identifier(name)))
            with psycopg.connect(**connection, dbname=name) as target:
                target.execute("CREATE EXTENSION IF NOT EXISTS vector")
                version = target.execute("SELECT extversion FROM pg_extension WHERE extname='vector'").fetchone()[0]
        print(f"PostgreSQL {db.info.parameter_status('server_version')} and pgvector {version} ready.", flush=True)
    base = f"postgresql+psycopg://omniops:{keys['app']}@127.0.0.1:{PORT}/"
    os.environ.update(DATABASE_URL=base+"omniops", TEST_DATABASE_URL=base+"omniops_test",
                      JWT_SECRET=keys["jwt"], APP_ENV="development", SEED_DEMO="true")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["serve", "test", "evaluate", "stop", "start"])
    parser.add_argument("--gemini", action="store_true", help="Use the configured Gemini key. Calls can cost money.")
    parser.add_argument("--browser", action="store_true", help="Open the workspace when ready.")
    parser.add_argument("--min-llm-interval", type=float, default=0.0,
                        help="Minimum seconds between Gemini generation calls during evaluation.")
    args = parser.parse_args()
    if sys.platform != "win32":
        parser.error("Use Docker Compose on other platforms.")
    if args.gemini and args.action not in ("serve", "test", "evaluate"):
        parser.error("--gemini applies only to serve, test or evaluate.")
    if args.min_llm_interval < 0:
        parser.error("--min-llm-interval cannot be negative.")
    if args.min_llm_interval and (args.action != "evaluate" or not args.gemini):
        parser.error("--min-llm-interval applies only to Gemini evaluation.")
    os.chdir(ROOT)
    home = Path(os.environ["LOCALAPPDATA"]) / "OmniOps" / "postgres-demo"
    data = home / "data"
    if args.action == "stop":
        subprocess.run([home / "pg16/Library/bin/pg_ctl.exe", "-D", data, "-w", "stop"], check=True)
        return
    if args.gemini:
        from dotenv import dotenv_values
        key = os.getenv("GOOGLE_API_KEY") or dotenv_values(ROOT / ".env").get("GOOGLE_API_KEY")
        if not key or not key.strip():
            parser.error("Set GOOGLE_API_KEY privately in .env before using --gemini.")
        os.environ["GOOGLE_API_KEY"] = key.strip()
    home.mkdir(parents=True, exist_ok=True)
    start(home, install(home), data)
    os.environ["ENGINE_MODE"] = "gemini" if args.gemini else "demo"
    os.environ.pop("RUN_LIVE_GEMINI", None)
    if args.action == "serve":
        import uvicorn
        address = "http://127.0.0.1:8081"
        try:
            with urlopen(address + "/api/config", timeout=2) as response:
                active = json.load(response)
        except (OSError, ValueError):
            active = None
        if active is not None:
            if (active.get("database") != "postgresql" or not active.get("demo_accounts")
                    or active.get("engine") != os.environ["ENGINE_MODE"]):
                parser.error("Port 8081 is in use. Stop the existing server before switching modes.")
            print(f"OmniOps is already running at {address}")
            if args.browser:
                webbrowser.open(address)
            return
        if args.browser:
            def open_page():
                import time
                for _ in range(120):
                    try:
                        with urlopen(address + "/ready", timeout=2) as response:
                            if json.load(response).get("status") == "ready":
                                webbrowser.open(address)
                                return
                    except (OSError, ValueError):
                        pass
                    time.sleep(1)
            threading.Thread(target=open_page, daemon=True).start()
        uvicorn.run("app.main:app", host="127.0.0.1", port=8081)
    elif args.action == "test":
        if args.gemini:
            os.environ["RUN_LIVE_GEMINI"] = "1"
        command = ["pytest", "-q", "--tb=short"]
        if args.gemini:
            command.extend(["-m", "live", "tests/test_external.py", "--junitxml=evaluation/live-tests.xml"])
        else:
            command.append("--junitxml=evaluation/postgres-tests.xml")
        raise SystemExit(subprocess.call([sys.executable, "-m", *command]))
    elif args.action == "evaluate":
        mode = os.environ["ENGINE_MODE"]
        command = [sys.executable, "-m", "scripts.evaluate", "--postgres", "--engine", mode,
                   "--output", f"evaluation/postgres-{mode}.json"]
        if args.min_llm_interval:
            command.extend(["--min-llm-interval", str(args.min_llm_interval)])
        raise SystemExit(subprocess.call(command))


if __name__ == "__main__":
    main()
