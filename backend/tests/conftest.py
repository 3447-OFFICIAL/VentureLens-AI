import os
import subprocess
import sys
import tempfile

# Settings are read at import time. TEST_DATABASE_URL runs the suite against Postgres, with RLS.
_tmp = tempfile.mkdtemp()
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL") or f"sqlite+aiosqlite:///{_tmp}/test.db"
os.environ.update(STORAGE_DIR=f"{_tmp}/storage", RUN_WORKER="false", SEED_DEMO="false", ANTHROPIC_API_KEY="",
                  ENV="development", METRICS_TOKEN="test-metrics")

import httpx
import pytest
from sqlalchemy import text

from app.core.database import engine
from app.core.security import limiter
from app.models import Base
from main import app

POSTGRES = engine.dialect.name == "postgresql"
HEADERS = {"X-Requested-With": "tests"}


@pytest.fixture(scope="session", autouse=True)
def schema():
    if POSTGRES:
        subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], check=True)


@pytest.fixture(autouse=True)
async def clean_database(schema):
    async with engine.begin() as connection:
        if POSTGRES:
            tables = ", ".join(t.name for t in Base.metadata.sorted_tables)
            await connection.execute(text(f"TRUNCATE {tables} CASCADE"))
        else:
            await connection.run_sync(Base.metadata.drop_all)
            await connection.run_sync(Base.metadata.create_all)
    limiter.reset()


def new_client() -> httpx.AsyncClient:
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    return httpx.AsyncClient(transport=transport, base_url="http://test", headers=HEADERS)


async def sign_up(client, email="ada@example.com", firm="Ada Capital"):
    response = await client.post("/api/v1/auth/signup", json={
        "email": email, "password": "correct horse battery", "full_name": "Ada", "firm_name": firm})
    assert response.status_code == 201, response.text
    return client


@pytest.fixture
async def client():
    async with new_client() as c:
        yield await sign_up(c)


@pytest.fixture
async def other():
    async with new_client() as c:
        yield await sign_up(c, "eve@example.com", "Eve Partners")
