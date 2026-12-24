import os
import runpy
from pathlib import Path
from uuid import uuid4

import psycopg
import pytest
from fastapi.testclient import TestClient
from index import app
from psycopg.conninfo import make_conninfo

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def client(monkeypatch):
    url = os.getenv("TEST_DATABASE_URL")
    if not url:
        pytest.skip(
            "Set TEST_DATABASE_URL to run isolated PostgreSQL integration tests."
        )
    schema = "test_" + uuid4().hex
    with psycopg.connect(url, autocommit=True) as db:
        db.execute(f"create schema {schema}")
    dsn = make_conninfo(url, options=f"-csearch_path={schema}")
    monkeypatch.setenv("DATABASE_URL", dsn)
    monkeypatch.setenv("SESSION_SECRET", uuid4().hex + uuid4().hex)
    monkeypatch.setenv("ADMIN_API_KEY", uuid4().hex)
    monkeypatch.setenv("AGENT_MODE", "demo")
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    try:
        with psycopg.connect(dsn) as db:
            db.execute((ROOT / "supabase/schema.sql").read_text())
        runpy.run_path(str(ROOT / "supabase/seed.py"))["seed"]()
        with TestClient(app) as http:
            yield http
    finally:
        with psycopg.connect(url) as db:
            db.execute(f"drop schema {schema} cascade")


def session(client, cid):
    token = client.post("/session", json={"customer_id": cid}).json()["token"]
    return {"Authorization": "Bearer " + token}


def ask(client, cid, message, key=None):
    response = client.post(
        "/chat",
        headers=session(client, cid),
        json={"message": message, "request_id": str(key or uuid4())},
    )
    assert response.status_code == 200, response.text
    return response.json()


def admin():
    return {"X-Admin-Key": os.environ["ADMIN_API_KEY"]}
