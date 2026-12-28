"""One test per problem found in the Phase 1 audit, named by its ID."""

import asyncio
from datetime import date, timedelta
from pathlib import Path

import pytest
from sqlalchemy import text, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import SessionLocal, engine
from app.engine import jobs
from app.models import Job, now

from .conftest import POSTGRES, new_client

API = "/api/v1"


async def company(client, name="Acme"):
    response = await client.post(f"{API}/companies", json={"name": name})
    assert response.status_code == 201, response.text
    return response.json()["id"]


async def test_p01_a_mistyped_year_is_refused(client):
    cid = await company(client)
    for day in ("0025-01-01", "1900-01-01"):
        response = await client.post(f"{API}/companies/{cid}/cashflows",
                                     json={"kind": "investment", "amount": 1, "on_date": day})
        assert response.status_code == 422, day
    assert (await client.get(f"{API}/portfolio")).status_code == 200


def test_p01_returns_maths_survives_rows_saved_before_the_date_limit():
    from app.engine.analytics import xirr

    assert xirr([(date(1, 1, 1), -100.0), (date(2026, 1, 1), 200.0)]) is None


async def test_p01_a_wrong_cash_flow_can_be_removed_and_rebooked(client):
    cid = await company(client)
    url = f"{API}/companies/{cid}/cashflows"
    body = {"kind": "investment", "amount": 5, "on_date": "2025-01-01", "reference": "wire-1"}
    flow = (await client.post(url, json=body)).json()["id"]
    assert (await client.delete(f"{url}/{flow}")).status_code == 204
    assert (await client.get(url)).json()["flows"] == []
    assert (await client.post(url, json=body)).status_code == 201


async def test_p02_absurd_amounts_are_refused(client):
    cid = await company(client)
    response = await client.post(f"{API}/deals", json={"company_id": cid, "amount": 1e308})
    assert response.status_code == 422
    response = await client.post(f"{API}/companies/{cid}/cashflows",
                                 json={"kind": "investment", "amount": 1e308, "on_date": "2025-01-01"})
    assert response.status_code == 422
    response = await client.post(f"{API}/companies/{cid}/metrics",
                                 json={"name": "arr", "value": 1e308, "as_of": "2025-01-01"})
    assert response.status_code == 422


@pytest.mark.skipif(not POSTGRES, reason="only PostgreSQL refuses NUL bytes")
async def test_p04_a_nul_byte_is_refused_not_a_server_error(client):
    response = await client.post(f"{API}/companies", json={"name": "bad\u0000name"})
    assert response.status_code == 422, response.text


async def test_p14_gross_margin_over_100_percent_is_refused(client):
    cid = await company(client)
    url = f"{API}/companies/{cid}/metrics"
    assert (await client.post(url, json={"name": "gross_margin", "value": 5000, "as_of": "2025-01-01"})
            ).status_code == 422
    link = (await client.post(f"{API}/companies/{cid}/report-link")).json()["path"].split("token=")[1]
    response = await client.post(f"{API}/report",
                                 json={"token": link, "as_of": "2025-01-01", "values": {"gross_margin": 5000}})
    assert response.status_code == 422


async def test_p15_thesis_entries_have_a_length_limit(client):
    assert (await client.put(f"{API}/firm/thesis", json={"sectors": ["x" * 100_000]})).status_code == 422


class Unreachable:
    model, usage = "claude-test", {}

    async def structured(self, system, prompt, schema):
        raise RuntimeError("invalid x-api-key")

    async def text(self, system, prompt):
        raise RuntimeError("invalid x-api-key")


async def with_document(client, name="Acme"):
    cid = await company(client, name)
    response = await client.post(f"{API}/companies/{cid}/documents", files={"file": (
        "d.txt", b"Founders led the team. Revenue reached 840,000 dollars from paying customers.", "text/plain")})
    assert response.status_code == 202
    await jobs.run_pending()
    return cid


async def test_p16_a_model_that_never_answers_fails_the_job_and_saves_nothing(client, monkeypatch):
    cid = await with_document(client)
    monkeypatch.setattr(jobs, "get_llm", Unreachable)
    job = (await client.post(f"{API}/companies/{cid}/analyses")).json()
    for _ in range(jobs.MAX_ATTEMPTS):
        await jobs.run_next()
        async with SessionLocal() as db:
            await db.execute(update(Job).values(run_after=now()))
            await db.commit()
    job = (await client.get(f"{API}/jobs/{job['id']}")).json()
    assert job["status"] == "failed", job
    assert "AI service" in job["error"]
    assert (await client.get(f"{API}/analyses")).json() == []


async def test_p17_a_job_left_by_a_crash_is_picked_up_within_minutes(client, monkeypatch):
    await with_document(client)
    async with SessionLocal() as db:
        await db.execute(update(Job).values(status="running", attempts=1, locked_at=now() - timedelta(minutes=3)))
        await db.commit()
    assert await jobs.run_next() is True


@pytest.mark.skipif(not POSTGRES, reason="SQLite cannot hand two workers different jobs")
async def test_p18_a_slow_job_does_not_hold_up_the_next_one(client, monkeypatch):
    started, release = [], asyncio.Event()

    async def slow(db, job):
        started.append(job.id)
        await release.wait()
        return {}

    monkeypatch.setitem(jobs.HANDLERS, jobs.ANALYSE, slow)
    for name in ("One", "Two"):
        cid = await company(client, name)
        await client.post(f"{API}/companies/{cid}/analyses")
    workers = jobs.start_workers(poll_seconds=0.05)
    try:
        for _ in range(100):
            if len(started) == 2:
                break
            await asyncio.sleep(0.05)
        assert len(started) == 2
    finally:
        release.set()
        await asyncio.sleep(0.2)
        for task in workers:
            task.cancel()
        await asyncio.gather(*workers, return_exceptions=True)


async def test_p03_error_replies_that_end_the_connection_say_so(client, monkeypatch):
    """Or the web proxy reuses a connection the server is about to close."""
    from app.routers import companies

    async def broken(*args, **kwargs):
        raise RuntimeError("boom")

    monkeypatch.setattr(companies, "search", broken)
    response = await client.post(f"{API}/search", json={"query": "anything"})
    assert response.status_code == 500 and response.headers.get("connection") == "close"
    response = await client.post(f"{API}/companies", content=b"x" * (30 * 1024 * 1024),
                                 headers={"content-type": "application/json"})
    assert response.status_code == 413 and "connection" not in response.headers  # body was read


async def test_p03_an_oversized_upload_with_no_declared_length_is_read_to_the_end(client):
    sent = []

    async def body():
        for i in range(40):
            sent.append(i)
            yield b"x" * (1024 * 1024)

    response = await client.post(f"{API}/companies", content=body(), headers={"content-type": "application/json"})
    assert response.status_code == 413 and len(sent) == 40


PASSWORD = "correct horse battery"


async def test_p10_a_copied_session_stops_working_after_sign_out(client):
    stolen = client.cookies.get("vl_session")
    assert (await client.post(f"{API}/auth/logout")).status_code == 204
    async with new_client() as thief:
        response = await thief.get(f"{API}/auth/me", headers={"authorization": f"Bearer {stolen}"})
    assert response.status_code == 401


async def test_p11_changing_the_password_revokes_api_tokens(client):
    token = (await client.post(f"{API}/firm/tokens", json={"name": "mail rule"})).json()["token"]
    changed = await client.post(f"{API}/auth/password",
                                json={"current_password": PASSWORD, "new_password": "a brand new passphrase"})
    assert changed.status_code == 200
    async with new_client() as program:
        response = await program.get(f"{API}/companies", headers={"authorization": f"Bearer {token}"})
    assert response.status_code == 401


async def rows_stored(client, table):
    """What is physically in the table for this firm, deleted or not."""
    firm = (await client.get(f"{API}/auth/me")).json()["firm"]["id"]
    async with engine.begin() as connection:
        if POSTGRES:
            await connection.execute(text("SELECT set_config('app.tenant_id', :t, true)"), {"t": firm})
        return (await connection.execute(text(f"SELECT count(*) FROM {table}"))).scalar_one()


def stored_files(document_id):
    return list(Path(settings.STORAGE_DIR).rglob(f"{document_id}*"))


async def test_p06_removing_a_document_erases_its_text_and_file(client):
    cid = await with_document(client)
    document = (await client.get(f"{API}/companies/{cid}/documents")).json()[0]
    assert await rows_stored(client, "chunks") > 0
    stored = stored_files(document["id"])
    assert stored
    assert (await client.delete(f"{API}/documents/{document['id']}")).status_code == 204
    assert await rows_stored(client, "chunks") == 0
    assert stored_files(document["id"]) == []


async def test_p07_archiving_a_company_hides_everything_about_it(client):
    cid = await with_document(client)
    today = "2025-01-01"
    await client.post(f"{API}/deals", json={"company_id": cid, "amount": 100})
    await client.post(f"{API}/tasks", json={"title": "call", "company_id": cid, "due": today})
    await client.post(f"{API}/companies/{cid}/cashflows",
                      json={"kind": "investment", "amount": 10, "on_date": today, "reference": "r1"})
    await client.post(f"{API}/companies/{cid}/analyses")
    await jobs.run_pending()
    assert (await client.get(f"{API}/analyses")).json() != []
    assert (await client.delete(f"{API}/companies/{cid}")).status_code == 204
    assert (await client.get(f"{API}/analyses")).json() == []
    assert (await client.get(f"{API}/companies/{cid}")).status_code == 404
    for path in ("companies", "deals", "tasks"):
        assert (await client.get(f"{API}/{path}")).json() == [], path
    assert (await client.get(f"{API}/dashboard")).json() == {"companies": 0, "stages": [], "alerts": []}
    assert (await client.get(f"{API}/portfolio")).json()["fund"]["invested"] == 0
    assert (await client.post(f"{API}/search", json={"query": "revenue"})).json()["results"] == []
    assert (await client.get(f"{API}/firm/audit/verify")).json()["intact"]
    await company(client, "Acme")  # the name is free again


async def test_p07_a_wrong_deal_or_checklist_item_can_be_removed_but_not_a_closed_deal(client):
    cid = await company(client)
    deal = (await client.post(f"{API}/deals", json={"company_id": cid})).json()["id"]
    item = (await client.post(f"{API}/companies/{cid}/diligence",
                              json={"category": "Legal", "title": "x"})).json()["id"]
    assert (await client.delete(f"{API}/deals/{deal}")).status_code == 204
    assert (await client.delete(f"{API}/diligence/{item}")).status_code == 204
    assert (await client.get(f"{API}/deals")).json() == []
    assert (await client.get(f"{API}/companies/{cid}/diligence")).json() == []
    await client.put(f"{API}/firm/thesis", json={"quorum": 1})
    await client.put(f"{API}/companies/{cid}/ic/vote", json={"vote": "YES", "conviction": 8})
    closed = (await client.post(f"{API}/deals", json={"company_id": cid, "stage": "Closed"})).json()["id"]
    assert (await client.delete(f"{API}/deals/{closed}")).status_code == 409


@pytest.mark.skipif(not POSTGRES, reason="SQLite is for one developer")
async def test_p08_clicking_the_checklist_many_times_at_once_adds_it_once(client, monkeypatch):
    cid = await company(client)
    commit = AsyncSession.commit

    async def slow_commit(session):
        await asyncio.sleep(0.2)  # long enough for every request to have looked first
        await commit(session)

    monkeypatch.setattr(AsyncSession, "commit", slow_commit)
    await asyncio.gather(*(client.post(f"{API}/companies/{cid}/diligence/template") for _ in range(8)))
    assert len((await client.get(f"{API}/companies/{cid}/diligence")).json()) == 8


async def import_csv(client, content: bytes):
    return await client.post(f"{API}/companies/import", files={"file": ("c.csv", content, "text/csv")})


@pytest.mark.parametrize("content", [
    "name;sector\nCafé Ltd;Food\n".encode("cp1252"),
    "name,sector\nCafé Ltd,Food\n".encode("utf-8-sig"),
    "name\tsector\nCafé Ltd\tFood\n".encode("utf-16"),
])
async def test_p13_spreadsheets_saved_in_other_formats_import(client, content):
    response = await import_csv(client, content)
    assert response.status_code == 200, response.text
    found = (await client.get(f"{API}/companies")).json()
    assert [(c["name"], c["sector"]) for c in found] == [("Café Ltd", "Food")]


async def test_p13_exporting_and_importing_again_does_not_add_apostrophes(client):
    await client.post(f"{API}/companies", json={"name": "=Plus One"})
    exported = (await client.get(f"{API}/companies/export.csv")).content
    assert b"'=Plus One" in exported
    assert (await import_csv(client, exported)).status_code == 200
    assert [c["name"] for c in (await client.get(f"{API}/companies")).json()] == ["=Plus One"]
