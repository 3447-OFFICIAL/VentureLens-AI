import pytest
from sqlalchemy import select, text

from app.core.database import SessionLocal, TenantViolation, bind_tenant
from app.engine import jobs
from app.engine.graph import Assessment, Challenges, Claim
from app.models import AuditLog, Company, Tenant
from tests.conftest import POSTGRES, new_client

API = "/api/v1"
TEXT = b"Annual recurring revenue reached 840,000 dollars with 11 paying customers. Gross margin is 58 percent."


async def company(client, name="Acme"):
    response = await client.post(f"{API}/companies", json={"name": name, "sector": "Fintech"})
    assert response.status_code == 201, response.text
    return response.json()["id"]


async def upload(client, company_id, content=TEXT, name="room.txt"):
    return await client.post(f"{API}/companies/{company_id}/documents", files={"file": (name, content)})


async def test_one_firm_cannot_reach_another(client, other):
    cid = await company(client)
    deal = (await client.post(f"{API}/deals", json={"company_id": cid})).json()
    document = (await upload(client, cid)).json()
    await jobs.run_pending()
    assert (await other.get(f"{API}/companies")).json() == []
    assert (await other.get(f"{API}/deals")).json() == []
    for path in (f"/companies/{cid}", f"/documents/{document['id']}/file", f"/companies/{cid}/metrics"):
        assert (await other.get(API + path)).status_code == 404, path
    patched = await other.patch(f"{API}/deals/{deal['id']}", json={"stage": "Passed", "version": 1})
    assert patched.status_code == 404
    assert (await other.post(f"{API}/search", json={"query": "revenue"})).json()["results"] == []
    assert (await other.post(f"{API}/deals", json={"company_id": cid})).status_code == 404


async def test_sessions_without_a_firm_see_and_write_nothing(client):
    await company(client)
    async with SessionLocal() as db:
        assert (await db.execute(select(Company))).all() == []
        db.add(Company(name="Orphan"))
        with pytest.raises(TenantViolation):
            await db.commit()


@pytest.mark.skipif(not POSTGRES, reason="row-level security needs Postgres")
async def test_database_blocks_raw_sql_across_firms(client, other):
    cid = await company(client)
    async with SessionLocal() as db:
        assert (await db.execute(text("SELECT count(*) FROM companies"))).scalar_one() == 0
    async with SessionLocal() as db:
        eve = (await db.execute(select(Tenant.id).where(Tenant.name == "Eve Partners"))).scalar_one()
        await bind_tenant(db, eve)
        stolen = await db.execute(text("UPDATE companies SET name = 'x' WHERE id = :id"), {"id": cid})
        assert stolen.rowcount == 0
    async with SessionLocal() as db:
        ada = (await db.execute(select(Tenant.id).where(Tenant.name == "Ada Capital"))).scalar_one()
        await bind_tenant(db, ada)
        with pytest.raises(Exception, match="append-only"):
            await db.execute(text("DELETE FROM audit_logs"))


async def test_cookie_writes_need_the_csrf_header(client):
    del client.headers["X-Requested-With"]
    assert (await client.post(f"{API}/companies", json={"name": "Acme"})).status_code == 403


async def test_login_is_rate_limited_and_generic():
    async with new_client() as anonymous:
        body = {"email": "nobody@example.com", "password": "wrong password here"}
        codes = [(await anonymous.post(f"{API}/auth/login", json=body)).status_code for _ in range(6)]
        assert codes == [401] * 5 + [429]
        assert (await anonymous.get(f"{API}/companies")).status_code == 401


async def test_viewers_cannot_write_and_removal_is_immediate(client):
    added = (await client.post(f"{API}/firm/members", json={
        "email": "v@example.com", "full_name": "V", "role": "viewer"})).json()
    async with new_client() as viewer:
        await viewer.post(f"{API}/auth/accept", json={
            "token": added["invite_path"].split("#token=")[1], "password": "viewer password"})
        await viewer.post(f"{API}/auth/login", json={"email": "v@example.com", "password": "viewer password"})
        assert (await viewer.get(f"{API}/companies")).status_code == 200
        assert (await viewer.post(f"{API}/companies", json={"name": "Nope"})).status_code == 403
        assert (await client.delete(f"{API}/firm/members/{added['id']}")).status_code == 204
        assert (await viewer.get(f"{API}/companies")).status_code == 401
    log = (await client.get(f"{API}/firm/audit")).json()
    assert [e["action"] for e in log if e["resource"] == "memberships"] == ["delete", "create"]


async def test_uploads_are_checked(client):
    cid = await company(client)
    assert (await upload(client, cid, name="x.exe")).status_code == 415
    assert (await upload(client, cid, content=b"not a pdf", name="x.pdf")).status_code == 415
    assert (await upload(client, cid, name="../../etc/passwd.txt")).json()["filename"] == "passwd.txt"
    assert (await upload(client, cid)).status_code == 409


class FakeClaude:
    model = "fake-model"
    usage: dict = {}

    async def structured(self, system, prompt, schema):
        if schema is Challenges:
            return Challenges(challenges=[])
        chunk_id = prompt.split('<chunk id="')[1].split('"')[0]
        return Assessment(rating=90, claims=[
            Claim(claim="Revenue is real", chunk_id=chunk_id, quote="Annual recurring revenue reached 840,000"),
            Claim(claim="Made up", chunk_id=chunk_id, quote="Profitable for five straight years")])

    async def text(self, system, prompt):
        return "Bull and bear."


async def test_analysis_keeps_only_verified_claims(client, monkeypatch):
    monkeypatch.setattr(jobs, "get_llm", lambda: FakeClaude())
    cid = await company(client)
    await upload(client, cid)
    await jobs.run_pending()
    job = (await client.post(f"{API}/companies/{cid}/analyses")).json()
    await jobs.run_pending()
    job = (await client.get(f"{API}/jobs/{job['id']}")).json()
    assert job["status"] == "done", job
    analysis = (await client.get(f"{API}/analyses/{job['analysis_id']}")).json()
    assert analysis["score"] is not None and analysis["model"] == "fake-model"
    assert "Revenue is real" in analysis["memo"] and "Made up" not in analysis["memo"]
    assert analysis["result"]["provenance"]["documents"][0]["sha256"]


async def test_without_a_key_there_is_evidence_but_no_score(client):
    cid = await company(client)
    await upload(client, cid)
    await jobs.run_pending()
    await client.post(f"{API}/companies/{cid}/analyses")
    await jobs.run_pending()
    [analysis] = (await client.get(f"{API}/analyses")).json()
    assert analysis["score"] is None and analysis["model"] is None
    answer = (await client.post(f"{API}/copilot", json={"query": "gross margin"})).text
    assert "event: sources" in answer and "ANTHROPIC_API_KEY" in answer


async def test_a_deal_cannot_close_without_the_committee(client):
    cid = await company(client)
    deal = (await client.post(f"{API}/deals", json={"company_id": cid, "amount": 100})).json()
    await client.put(f"{API}/firm/thesis", json={"quorum": 1})
    close = {"stage": "Closed", "version": deal["version"]}
    assert (await client.patch(f"{API}/deals/{deal['id']}", json=close)).status_code == 409
    vote = await client.put(f"{API}/companies/{cid}/ic/vote", json={"vote": "YES", "conviction": 8})
    assert vote.json()["decision"] == "Approved"
    assert (await client.patch(f"{API}/deals/{deal['id']}", json=close)).status_code == 200
    stale = await client.patch(f"{API}/deals/{deal['id']}", json={"amount": 5, "version": deal["version"]})
    assert stale.status_code == 409
    reopened = await client.patch(f"{API}/deals/{deal['id']}", json={"stage": "Lead", "version": 2})
    assert reopened.status_code == 409
    # A follow-on round needs its own approval.
    follow_on = await client.post(f"{API}/deals", json={"company_id": cid, "stage": "Closed"})
    assert follow_on.status_code == 409


async def test_history_is_point_in_time_and_bookings_are_idempotent(client):
    cid = await company(client)
    metric = {"name": "arr", "value": 100, "as_of": "2026-01-31"}
    await client.post(f"{API}/companies/{cid}/metrics", json=metric)
    before = (await client.get(f"{API}/companies/{cid}/metrics")).json()["history"][0]["recorded_at"]
    await client.post(f"{API}/companies/{cid}/metrics", json=metric | {"value": 80})
    assert (await client.get(f"{API}/companies/{cid}/metrics")).json()["latest"]["arr"] == 80
    past = await client.get(f"{API}/companies/{cid}/metrics", params={"known_at": before})
    assert past.json()["latest"]["arr"] == 100
    flow = {"kind": "investment", "amount": 500, "on_date": "2025-01-01", "reference": "wire-1"}
    assert (await client.post(f"{API}/companies/{cid}/cashflows", json=flow)).status_code == 201
    assert (await client.post(f"{API}/companies/{cid}/cashflows", json=flow)).status_code == 409
    assert (await client.get(f"{API}/portfolio")).json()["fund"]["invested"] == 500


async def test_tampering_with_the_audit_trail_is_detected(client):
    await company(client)
    await company(client, "Beta")
    assert (await client.get(f"{API}/firm/audit/verify")).json()["intact"] is True
    if POSTGRES:
        return  # the trigger refuses the edit; covered above
    async with SessionLocal() as db:
        await db.execute(text("UPDATE audit_logs SET action = 'delete' WHERE seq = 1"))
        await db.commit()
    report = (await client.get(f"{API}/firm/audit/verify")).json()
    assert report["intact"] is False and report["broken_at"] == 1


async def test_failed_jobs_retry_then_give_up(client, monkeypatch):
    async def broken(db, job):
        raise RuntimeError("secret internal detail")

    monkeypatch.setitem(jobs.HANDLERS, jobs.ANALYSE, broken)
    cid = await company(client)
    job = (await client.post(f"{API}/companies/{cid}/analyses")).json()
    await jobs.run_pending()
    status = (await client.get(f"{API}/jobs/{job['id']}")).json()
    assert (status["status"], status["attempts"]) == ("queued", 1)
    assert "secret" not in str(status)


async def test_operations_endpoints(client):
    ready = await client.get("/api/ready")
    assert ready.status_code == 200 and ready.headers["x-content-type-options"] == "nosniff"
    assert (await client.get("/api/metrics")).status_code == 404
    metrics = await client.get("/api/metrics", headers={"Authorization": "Bearer test-metrics"})
    assert 'route="/api/ready"' in metrics.text
    async with SessionLocal() as db:
        assert (await db.execute(select(AuditLog))).all() == []  # no firm bound, nothing visible
