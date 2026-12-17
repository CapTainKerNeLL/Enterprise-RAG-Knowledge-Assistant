import os

import psycopg
import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.users import create_user

TEST_DB = os.environ.get("TEST_DATABASE_URL", "postgresql://rag:rag@localhost:5432/rag_test")
PASSWORD = "test-password-123"


@pytest.fixture
def client():
    # Tables are dropped before each test, so refuse anything but a *_test database.
    if not TEST_DB.rsplit("/", 1)[-1].split("?")[0].endswith("_test"):
        pytest.exit("TEST_DATABASE_URL must point to a database ending in _test")
    with psycopg.connect(TEST_DB, autocommit=True) as conn:
        conn.execute("DROP TABLE IF EXISTS chunks, documents, users, query_log CASCADE")
    settings = Settings(
        _env_file=None, database_url=TEST_DB, provider="fake", embedding_dim=1536,
        jwt_secret="x" * 40, min_similarity=0.2,
    )
    with TestClient(create_app(settings)) as test_client:
        pool = test_client.app.state.pool
        create_user(pool, "admin", PASSWORD, "admin")
        create_user(pool, "hari", PASSWORD, departments=["hr"])
        create_user(pool, "fiona", PASSWORD, departments=["finance"])
        yield test_client


@pytest.fixture
def auth(client):
    def headers(username):
        response = client.post("/auth/login",
                               data={"username": username, "password": PASSWORD})
        return {"Authorization": f"Bearer {response.json()['access_token']}"}

    return headers
