"""Faults found by the December 2026 audit. Each test failed before its fix."""

import re
from pathlib import Path

import pytest
from sqlalchemy import select, update

from app.core.database import SessionLocal
from app.engine import jobs
from app.engine.scoring import thesis_fit
from app.models import Job, now
from tests.test_api import API, FakeClaude, company, upload


async def send_email(client, body: bytes):
    return await client.post(f"{API}/inbound/email", content=body)


@pytest.mark.parametrize("path,body", [
    ("/companies/{id}/metrics", '{"name": "arr", "value": 1e999, "as_of": "2026-01-01"}'),
    ("/companies/{id}/cashflows", '{"kind": "investment", "amount": 1e999, "on_date": "2026-01-01"}'),
    ("/deals", '{"company_id": "{id}", "amount": 1e999}'),
    ("/companies/{id}/metrics", '{"name": "arr", "value": NaN, "as_of": "2026-01-01"}'),
])
async def test_infinite_numbers_are_refused_and_pages_keep_loading(client, path, body):
    cid = await company(client)
    reply = await client.post(API + path.replace("{id}", cid), content=body.replace("{id}", cid),
                              headers={"content-type": "application/json"})
    assert reply.status_code == 422, reply.text
    for page in ("/dashboard", "/analytics", "/portfolio", "/deals"):
        assert (await client.get(API + page)).status_code == 200, page


async def test_metrics_cannot_be_dated_in_the_future(client):
    cid = await company(client)
    reply = await client.post(f"{API}/companies/{cid}/metrics",
                              json={"name": "cash", "value": 1, "as_of": "2999-01-01"})
    assert reply.status_code == 422


async def test_names_are_trimmed_and_cannot_be_blank(client):
    await company(client, "Acme")
    assert (await client.post(f"{API}/companies", json={"name": "   "})).status_code == 422
    assert (await client.post(f"{API}/companies", json={"name": " Acme "})).status_code == 409
    assert (await client.post(f"{API}/tasks", json={"title": "  "})).status_code == 422


def test_thesis_sectors_match_whole_words():
    fits = lambda wanted, sector: thesis_fit({"sectors": [wanted]}, sector, "Seed", None)[0]["fits"]  # noqa: E731
    assert not fits("AI", "Retail")
    assert not fits("Tech", "Biotech")
    assert fits("AI", "AI/ML")
    assert fits("Financial Services", "financial services")
    assert fits("Services", "Financial Services")
    assert thesis_fit({"sectors": ["", " "]}, "Retail", "Seed", None) == []


async def test_thesis_cheque_range_must_be_in_order(client):
    reply = await client.put(f"{API}/firm/thesis", json={"min_check": 10, "max_check": 1})
    assert reply.status_code == 422


async def test_non_ascii_secrets_are_refused_not_crashed_on(client):
    header = "Bearer é".encode("latin-1")
    assert (await client.get("/api/metrics", headers=[(b"authorization", header)])).status_code == 404


async def test_email_with_an_unknown_charset_is_still_read(client):
    await company(client)
    reply = await send_email(client, b"From: a@b.com\r\nSubject: [Acme] hi\r\n"
                                     b"Content-Type: text/plain; charset=bogus-1\r\n\r\nRevenue doubled.\r\n")
    assert reply.status_code == 200, reply.text
    assert reply.json()["added"] == ["Email - hi.txt"]


async def test_html_only_email_is_filed_as_text(client):
    cid = await company(client)
    reply = await send_email(client, b"From: a@b.com\r\nSubject: [Acme] update\r\nContent-Type: text/html\r\n\r\n"
                                     b"<style>p{color:red}</style><p>ARR is 2 million &amp; rising.</p>\r\n")
    assert reply.json()["added"] == ["Email - update.txt"]
    document = (await client.get(f"{API}/companies/{cid}/documents")).json()[0]
    content = (await client.get(f"{API}/documents/{document['id']}/file")).text
    assert "ARR is 2 million & rising." in content
    assert "color" not in content and "<p>" not in content


async def test_a_job_that_keeps_killing_its_worker_is_given_up(client):
    cid = await company(client)
    await upload(client, cid)
    async with SessionLocal() as db:
        # What a crash leaves behind: still "running", long ago, with every attempt used.
        await db.execute(update(Job).values(status="running", attempts=jobs.MAX_ATTEMPTS,
                                            locked_at=now() - jobs.STALE_AFTER * 2))
        await db.commit()
    assert await jobs.run_next() is False
    async with SessionLocal() as db:
        job = (await db.execute(select(Job))).scalar_one()
    assert job.status == "failed"
    assert (await client.get(f"{API}/companies/{cid}/documents")).json()[0]["status"] == "failed"


async def test_document_text_never_enters_the_copilot_instructions(client, monkeypatch):
    seen = {}

    class Recorder(FakeClaude):
        async def stream(self, system, prompt):
            seen.update(system=system, prompt=prompt)
            yield "ok"

    from app.routers import companies

    monkeypatch.setattr(companies, "get_llm", lambda: Recorder())
    cid = await company(client)
    await upload(client, cid)
    await jobs.run_pending()
    await client.post(f"{API}/copilot", json={"query": "gross margin", "company_id": cid})
    assert "840,000" not in seen["system"]
    assert "840,000" in seen["prompt"] and "gross margin" in seen["prompt"]


def test_the_example_env_file_has_no_comment_that_would_become_a_value():
    example = Path(__file__).parents[2] / ".env.example"
    assert not re.findall(r"^(?:# )?\w+=[ \t]+#.*$", example.read_text(), re.MULTILINE)
