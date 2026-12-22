import os
import pytest
from scripts.test_database import isolated_database
from fastapi.testclient import TestClient
from app.main import create_app
from app.config import Settings
from app.seed import DEMO_PASSWORD


@pytest.fixture
def test_url():
    with isolated_database(bool(os.getenv("TEST_DATABASE_URL"))) as url:
        yield url


@pytest.fixture
def client(test_url):
    settings = Settings(_env_file=None, database_url=test_url, engine_mode="demo",
                        seed_demo=True, app_env="development", max_requests_per_minute=1000)
    with TestClient(create_app(settings)) as client:
        yield client


def login(client, role="customer"):
    result = client.post("/api/auth/login", json={"email":f"{role}@demo.omniops", "password":DEMO_PASSWORD})
    assert result.status_code == 200, result.text
    return {"Authorization":f"Bearer {result.json()['access_token']}"}


@pytest.fixture
def customer(client):
    return login(client)


@pytest.fixture
def admin(client):
    return login(client, "admin")
