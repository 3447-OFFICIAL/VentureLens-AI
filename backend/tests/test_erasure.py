"""Erasing a firm or an account, and invitations that were never accepted."""

from datetime import timedelta
from pathlib import Path

from sqlalchemy import select, text, update

from app.core.config import settings
from app.core.database import SessionLocal, engine
from app.engine import jobs
from app.models import AccessToken, Membership, Tenant, User, now

from .conftest import POSTGRES, new_client, sign_up

API = "/api/v1"
PASSWORD = "correct horse battery"
FIRM_TABLES = ("companies", "deals", "documents", "chunks", "analyses", "diligence_items", "ic_votes", "metrics",
               "cash_flows", "tasks", "audit_logs", "integrations", "access_tokens", "api_tokens", "report_links",
               "jobs", "memberships")


async def fill(client):
    """One of everything a firm can own, including the history that refuses ordinary deletes."""
    cid = (await client.post(f"{API}/companies", json={"name": "Acme"})).json()["id"]
    upload = await client.post(f"{API}/companies/{cid}/documents", files={"file": (
        "d.txt", b"Founders led the team. Revenue reached 840,000 dollars.", "text/plain")})
    assert upload.status_code == 202
    await client.post(f"{API}/companies/{cid}/analyses")
    await jobs.run_pending()
    await client.post(f"{API}/companies/{cid}/metrics", json={"name": "arr", "value": 1, "as_of": "2025-01-01"})
    await client.post(f"{API}/companies/{cid}/report-link")
    await client.post(f"{API}/firm/tokens", json={"name": "t"})
    member = await client.post(f"{API}/firm/members", json={"email": "bo@example.com", "full_name": "Bo"})
    return cid, member.json()


async def count(tenant, table):
    async with engine.begin() as connection:
        if POSTGRES:
            await connection.execute(text("SELECT set_config('app.tenant_id', :t, true)"), {"t": str(tenant)})
            value = str(tenant)
        else:
            value = tenant.replace("-", "")
        statement = text(f"SELECT count(*) FROM {table} WHERE tenant_id = :t")  # noqa: S608
        return (await connection.execute(statement, {"t": value})).scalar_one()


def files(document_id):
    return list(Path(settings.STORAGE_DIR).rglob(f"{document_id}*"))


async def accept(invite_path):
    async with new_client() as person:
        response = await person.post(f"{API}/auth/accept", json={
            "token": invite_path.split("token=")[1], "password": PASSWORD})
    assert response.status_code == 204, response.text


async def test_erasing_a_firm_leaves_nothing_of_it_and_nothing_else_changes(client, other):
    cid, _ = await fill(client)
    firm = (await client.get(f"{API}/auth/me")).json()["firm"]["id"]
    other_firm = (await other.get(f"{API}/auth/me")).json()["firm"]["id"]
    await other.post(f"{API}/companies", json={"name": "Stays"})
    document = (await client.get(f"{API}/companies/{cid}/documents")).json()[0]["id"]
    assert files(document) and await count(firm, "analyses") and await count(firm, "audit_logs")

    response = await client.post(f"{API}/firm/erase", json={"password": PASSWORD, "firm_name": "Ada Capital"})
    assert response.status_code == 204, response.text

    assert {table: await count(firm, table) for table in FIRM_TABLES} == {table: 0 for table in FIRM_TABLES}
    assert files(document) == []
    async with SessionLocal() as db:
        assert [str(t) for t in (await db.execute(select(Tenant.id))).scalars()] == [other_firm]
        emails = sorted((await db.execute(select(User.email))).scalars())
    assert not {"ada@example.com", "bo@example.com"} & set(emails)
    assert await count(other_firm, "companies") == 1
    assert (await client.get(f"{API}/auth/me")).status_code == 401
    async with new_client() as again:
        await sign_up(again, "ada@example.com", "Ada Again")


async def test_only_the_owner_with_the_right_password_and_name_can_erase(client):
    _, member = await fill(client)
    erase = f"{API}/firm/erase"
    assert (await client.post(erase, json={"password": "wrong wrong wrong", "firm_name": "Ada Capital"})
            ).status_code == 403
    assert (await client.post(erase, json={"password": PASSWORD, "firm_name": "ada"})).status_code == 422
    await accept(member["invite_path"])
    async with new_client() as bo:
        await bo.post(f"{API}/auth/login", json={"email": "bo@example.com", "password": PASSWORD})
        assert (await bo.post(erase, json={"password": PASSWORD, "firm_name": "Ada Capital"})).status_code == 403
    assert len((await client.get(f"{API}/companies")).json()) == 1


async def test_a_member_can_erase_their_own_account_and_the_records_stay(client):
    _, member = await fill(client)
    await accept(member["invite_path"])
    async with new_client() as bo:
        await bo.post(f"{API}/auth/login", json={"email": "bo@example.com", "password": PASSWORD})
        await bo.post(f"{API}/companies", json={"name": "Bo's find"})
        assert (await bo.post(f"{API}/auth/erase", json={"password": PASSWORD})).status_code == 204
        assert (await bo.get(f"{API}/auth/me")).status_code == 401
    names = [m["full_name"] for m in (await client.get(f"{API}/firm/members")).json()]
    assert "Bo" not in names
    audit = (await client.get(f"{API}/firm/audit")).json()
    assert "Bo" not in {entry["actor"] for entry in audit}
    assert (await client.get(f"{API}/firm/audit/verify")).json()["intact"]
    assert len((await client.get(f"{API}/companies")).json()) == 2
    async with new_client() as again:
        await sign_up(again, "bo@example.com", "Bo Ventures")
    # An owner erases the firm instead: it cannot be left without one.
    assert (await client.post(f"{API}/auth/erase", json={"password": PASSWORD})).status_code == 409


async def expire_invitations():
    async with SessionLocal() as db:
        await db.execute(update(AccessToken).values(expires_at=now() - timedelta(minutes=1)))
        await db.commit()


async def test_an_unaccepted_invitation_stops_blocking_the_email_when_it_expires(client, other):
    invite = {"email": "kim@example.com", "full_name": "Kim"}
    assert (await client.post(f"{API}/firm/members", json=invite)).status_code == 201
    assert (await other.post(f"{API}/firm/members", json=invite)).status_code == 409
    await expire_invitations()
    assert (await other.post(f"{API}/firm/members", json=invite)).status_code == 201
    async with SessionLocal() as db:
        kim = (await db.execute(select(User.id).where(User.email == "kim@example.com"))).scalar_one()
        assert len((await db.execute(select(Membership.id).where(Membership.user_id == kim))).all()) == 1
    await expire_invitations()
    async with new_client() as person:
        await sign_up(person, "kim@example.com", "Kim Capital")


async def test_an_accepted_account_is_never_released(client, other):
    member = (await client.post(f"{API}/firm/members", json={"email": "kim@example.com", "full_name": "Kim"})).json()
    await accept(member["invite_path"])
    await expire_invitations()
    invite = {"email": "kim@example.com", "full_name": "Kim"}
    assert (await other.post(f"{API}/firm/members", json=invite)).status_code == 409
