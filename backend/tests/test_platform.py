import asyncio
import base64
import hashlib
import json
import os
from datetime import UTC, datetime, timedelta
from email.message import EmailMessage
from urllib.parse import parse_qs, urlsplit

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import HTTPException
from sqlalchemy import select

from app.core import oidc, storage, totp, vault
from app.core.config import settings
from app.core.database import SessionLocal
from app.core.security import limiter
from app.engine import crm, embeddings, jobs
from app.models import Integration

from .conftest import new_client, sign_up

API = "/api/v1"
ISSUER = "https://idp.example.com"


async def company(client, **fields):
    response = await client.post(f"{API}/companies", json={"name": "Ledgerline", **fields})
    assert response.status_code == 201, response.text
    return response.json()["id"]


# Single sign-on


@pytest.fixture
def provider(monkeypatch):
    """A stand-in identity provider with a real signing key."""
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    claims = {"sub": "abc", "email": "ada@example.com", "email_verified": True}
    seen = {}

    for name, value in (("OIDC_ISSUER", ISSUER), ("OIDC_CLIENT_ID", "vl"), ("OIDC_CLIENT_SECRET", "shh")):
        monkeypatch.setattr(settings, name, value)
    monkeypatch.setattr(settings, "ALLOW_SIGNUP", False)

    def handle(request: httpx.Request):
        if request.url.path == "/.well-known/openid-configuration":
            return httpx.Response(200, json={"issuer": ISSUER, "authorization_endpoint": f"{ISSUER}/auth",
                                             "token_endpoint": f"{ISSUER}/token", "jwks_uri": f"{ISSUER}/keys"})
        form = parse_qs(request.content.decode())
        challenge = base64.urlsafe_b64encode(hashlib.sha256(form["code_verifier"][0].encode()).digest())
        assert challenge.decode().rstrip("=") == seen["code_challenge"]  # PKCE
        now = datetime.now(UTC)
        token = jwt.encode({"iss": ISSUER, "aud": "vl", "exp": now + timedelta(minutes=5),
                            "nonce": seen["nonce"], **claims}, key, algorithm="RS256")
        return httpx.Response(200, json={"id_token": token})

    real = httpx.AsyncClient
    monkeypatch.setattr(oidc.httpx, "AsyncClient",
                        lambda **kw: real(**({"transport": httpx.MockTransport(handle)} | kw)))

    async def signing_key(uri, token):
        return key.public_key()

    monkeypatch.setattr(oidc, "_signing_key", signing_key)
    return claims, seen


async def sso_login(browser, seen):
    start = await browser.get(f"{API}/auth/sso/start")
    assert start.status_code == 303
    query = {k: v[0] for k, v in parse_qs(urlsplit(start.headers["location"]).query).items()}
    seen.update(query)
    return await browser.get(f"{API}/auth/sso/callback", params={"code": "c", "state": query["state"]})


async def test_sso_signs_in_an_invited_address_only(client, provider):
    claims, seen = provider
    async with new_client() as browser:
        response = await sso_login(browser, seen)
        assert response.headers["location"] == "/dashboard"
        assert (await browser.get(f"{API}/auth/me")).json()["email"] == "ada@example.com"

    # Another provider account that claims the same address is not the linked one.
    claims["sub"] = "someone-else"
    async with new_client() as browser:
        assert (await sso_login(browser, seen)).headers["location"] == "/login?sso=refused"

    claims.update(sub="new", email="stranger@example.com")
    async with new_client() as browser:
        assert (await sso_login(browser, seen)).headers["location"] == "/login?sso=unknown"
        assert (await browser.get(f"{API}/auth/me")).status_code == 401

    claims.update(email="ada@example.com", email_verified=False)
    async with new_client() as browser:
        assert (await sso_login(browser, seen)).headers["location"] == "/login?sso=refused"


async def test_sso_rejects_a_forged_state(client, provider):
    async with new_client() as browser:
        await browser.get(f"{API}/auth/sso/start")
        response = await browser.get(f"{API}/auth/sso/callback", params={"code": "c", "state": "forged"})
        assert response.headers["location"] == "/login?sso=expired"


async def test_sso_stays_off_while_sign_up_is_open(client, provider, monkeypatch):
    monkeypatch.setattr(settings, "ALLOW_SIGNUP", True)
    assert (await client.get(f"{API}/auth/sso/start")).status_code == 404


async def test_removing_a_member_revokes_their_tokens(client):
    added = (await client.post(f"{API}/firm/members", json={
        "email": "bo@example.com", "full_name": "Bo", "role": "admin"})).json()
    async with new_client() as bo:
        await bo.post(f"{API}/auth/accept", json={
            "token": added["invite_path"].split("#token=")[-1], "password": "another long password"})
        await bo.post(f"{API}/auth/login", json={"email": "bo@example.com", "password": "another long password"})
        token = (await bo.post(f"{API}/firm/tokens", json={"name": "bo"})).json()["token"]
    assert (await client.delete(f"{API}/firm/members/{added['id']}")).status_code == 204
    assert (await client.get(f"{API}/firm/tokens")).json() == []
    async with new_client() as program:
        response = await program.get(f"{API}/companies", headers={"Authorization": f"Bearer {token}"})
        assert response.status_code == 401


async def test_sso_is_off_unless_configured(client):
    assert (await client.get(f"{API}/auth/sso/start")).status_code == 404
    assert (await client.get(f"{API}/auth/config")).json()["sso"] is None


# Firm-wide two-factor sign-in


async def test_firm_can_require_two_factor(client):
    # An admin without it cannot lock the firm (and themself) out.
    assert (await client.put(f"{API}/firm/security", json={"require_mfa": True})).status_code == 409
    secret = (await client.post(f"{API}/auth/mfa/setup", json={"password": "correct horse battery"})).json()["secret"]
    code = totp.code_at(secret, totp.current_step())
    assert (await client.post(f"{API}/auth/mfa/enable", json={"code": code})).status_code == 200
    assert (await client.put(f"{API}/firm/security", json={"require_mfa": True})).status_code == 200

    added = (await client.post(f"{API}/firm/members", json={
        "email": "bob@example.com", "full_name": "Bob", "role": "member"})).json()
    async with new_client() as bob:
        token = added["invite_path"].split("#token=")[-1].split("#")[-1]
        await bob.post(f"{API}/auth/accept", json={"token": token, "password": "another long password"})
        await bob.post(f"{API}/auth/login", json={"email": "bob@example.com", "password": "another long password"})
        assert (await bob.get(f"{API}/companies")).status_code == 403
        assert (await bob.get(f"{API}/auth/me")).json()["mfa_setup_required"] is True
        secret = (await bob.post(f"{API}/auth/mfa/setup",
                                 json={"password": "another long password"})).json()["secret"]
        await bob.post(f"{API}/auth/mfa/enable", json={"code": totp.code_at(secret, totp.current_step())})
        assert (await bob.get(f"{API}/companies")).status_code == 200
        off = await bob.post(f"{API}/auth/mfa/disable", json={"password": "another long password"})
        assert off.status_code == 409

    # Saving the thesis keeps the security setting.
    await client.put(f"{API}/firm/thesis", json={"sectors": ["Fintech"], "stages": [], "quorum": 2})
    assert (await client.get(f"{API}/firm/security")).json() == {"require_mfa": True}


# API tokens


async def test_api_tokens_have_member_rights_and_can_be_revoked(client):
    token = (await client.post(f"{API}/firm/tokens", json={"name": "mail"})).json()["token"]
    async with new_client() as program:
        program.headers = {"Authorization": f"Bearer {token}"}  # no cookie, no CSRF header
        assert (await program.post(f"{API}/companies", json={"name": "Via token"})).status_code == 201
        assert (await program.post(f"{API}/firm/tokens", json={"name": "x"})).status_code == 403
        assert (await program.post(f"{API}/auth/password", json={
            "current_password": "correct horse battery", "new_password": "a whole new password"})).status_code == 403
        listed = (await client.get(f"{API}/firm/tokens")).json()
        assert listed[0]["last_used_at"]
        assert token not in json.dumps((await client.get(f"{API}/firm/audit")).json())
        assert (await client.delete(f"{API}/firm/tokens/{listed[0]['id']}")).status_code == 204
        assert (await program.get(f"{API}/companies")).status_code == 401


# Email intake


def mail(subject="Deck [Ledgerline]", sender="founder@ledgerline.io"):
    message = EmailMessage()
    message["From"], message["To"], message["Subject"] = sender, "deals@fund.example", subject
    message.set_content("Annual recurring revenue is 1.2 million dollars.")
    message.add_attachment(b"month,revenue\n1,100\n", maintype="text", subtype="csv", filename="../kpis.csv")
    message.add_attachment(b"MZ", maintype="application", subtype="octet-stream", filename="run.exe")
    return message.as_bytes()


async def send(client, raw):
    return await client.post(f"{API}/inbound/email", content=raw, headers={"Content-Type": "message/rfc822"})


async def test_email_fills_the_data_room(client, other):
    company_id = await company(client, website="https://www.ledgerline.io")
    response = await send(client, mail())
    assert response.status_code == 200, response.text
    assert response.json()["added"] == ["Email - Deck.txt", "kpis.csv"]
    documents = (await client.get(f"{API}/companies/{company_id}/documents")).json()
    assert {d["source_type"] for d in documents} == {"company"}
    # Sent again: reported, not duplicated.
    again = (await send(client, mail())).json()
    assert again["added"] == [] and len(again["skipped"]) == 2
    # Matched by the sender's domain when the subject has no tag.
    assert (await send(client, mail(subject="Update"))).json()["company_id"] == company_id
    assert (await send(client, mail(subject="Hi", sender="x@elsewhere.com"))).status_code == 422
    assert (await send(client, b"not an email")).status_code == 415
    # Another firm has no such company.
    assert (await send(other, mail())).status_code == 422


# CRM import


async def test_crm_import_adds_only_new_companies(client, monkeypatch):
    await company(client, website="https://ledgerline.io")

    def handle(request: httpx.Request):
        assert request.headers["authorization"] == "Bearer hubspot-secret"
        assert request.url.host == "api.hubapi.com"
        if "after" not in request.url.params:
            return httpx.Response(200, json={"paging": {"next": {"after": "2"}}, "results": [
                {"properties": {"name": "Ledger Line Inc", "domain": "ledgerline.io"}},
                {"properties": {"name": "Acme", "domain": "acme.test", "industry": "COMPUTER_SOFTWARE"}}]})
        return httpx.Response(200, json={"results": [{"properties": {"name": None}}]})

    real = httpx.AsyncClient
    monkeypatch.setattr(crm.httpx, "AsyncClient",
                        lambda **kw: real(**({"transport": httpx.MockTransport(handle)} | kw)))
    assert (await client.post(f"{API}/integrations/hubspot/sync")).status_code == 409
    await client.put(f"{API}/integrations/hubspot", json={"token": "hubspot-secret"})
    assert (await client.post(f"{API}/integrations/hubspot/sync")).json() == {"created": 1, "skipped": 2}
    names = {c["name"]: c for c in (await client.get(f"{API}/companies")).json()}
    assert names["Acme"]["sector"] == "Computer Software"
    async with SessionLocal() as db:
        saved = (await db.execute(select(Integration.secret))).scalar_one_or_none()
    if saved:  # row-level security hides it from an unscoped session on Postgres
        assert "hubspot-secret" not in saved
    assert vault.unseal(vault.seal("x")) == "x"


async def test_crm_will_not_follow_a_foreign_next_page(monkeypatch):
    def handle(request):
        return httpx.Response(200, json={"data": [], "pagination": {"nextUrl": "https://evil.example/x"}})

    real = httpx.AsyncClient
    monkeypatch.setattr(crm.httpx, "AsyncClient",
                        lambda **kw: real(**({"transport": httpx.MockTransport(handle)} | kw)))
    with pytest.raises(crm.CRMError):
        await crm.fetch_companies("affinity", "token")


# Search by meaning


async def test_search_by_meaning_finds_passages_without_shared_words(client, monkeypatch):
    async def fake(texts, input_type):
        return [[1.0, 0.0] if ("churn" in t or "leaving" in t) else [0.0, 1.0] for t in texts]

    monkeypatch.setattr(settings, "VOYAGE_API_KEY", "test")
    monkeypatch.setattr(embeddings, "embed", fake)
    company_id = await company(client)
    for name, text in (("a.txt", b"Logo churn was low this year."), ("b.txt", b"The office is in Lisbon.")):
        await client.post(f"{API}/companies/{company_id}/documents", files={"file": (name, text)})
    await jobs.run_pending()
    query = {"company_id": company_id, "query": "customers leaving"}
    found = (await client.post(f"{API}/search", json=query)).json()["results"]
    assert found[0]["filename"] == "a.txt"

    async def broken(texts, input_type):
        raise httpx.ConnectError("down")

    monkeypatch.setattr(embeddings, "embed", broken)
    found = (await client.post(f"{API}/search", json={"company_id": company_id, "query": "Lisbon"})).json()["results"]
    assert [f["filename"] for f in found] == ["b.txt"]  # keyword search still works


# Shared rate limits and file storage


async def test_rate_limit_holds_under_concurrency(client):
    results = await asyncio.gather(*(limiter.check("k", 3, 60) for _ in range(8)), return_exceptions=True)
    assert sum(r is None for r in results) == 3
    assert all(isinstance(r, HTTPException) and r.status_code == 429 for r in results if r)
    await limiter.reset("k")
    await limiter.check("k", 3, 60)


async def test_files_can_live_in_s3(client, monkeypatch):
    from moto import mock_aws

    for name, value in (("AWS_ACCESS_KEY_ID", "test"), ("AWS_SECRET_ACCESS_KEY", "test")):
        monkeypatch.setenv(name, value)
    monkeypatch.setattr(settings, "S3_BUCKET", "vault")
    monkeypatch.setattr(settings, "S3_REGION", "us-east-1")
    with mock_aws():
        storage._s3.cache_clear()
        storage._s3().create_bucket(Bucket="vault")
        company_id = await company(client)
        uploaded = await client.post(f"{API}/companies/{company_id}/documents",
                                     files={"file": ("note.txt", b"Gross margin is 70 percent.")})
        assert uploaded.status_code == 202, uploaded.text
        await jobs.run_pending()
        download = await client.get(f"{API}/documents/{uploaded.json()['id']}/file")
        assert download.content == b"Gross margin is 70 percent."
        found = await client.post(f"{API}/search", json={"company_id": company_id, "query": "margin"})
        assert found.json()["results"]
    storage._s3.cache_clear()


# Portfolio reporting links


async def test_a_company_reports_its_numbers_through_a_link(client, other):
    company_id = await company(client)
    assert (await other.post(f"{API}/companies/{company_id}/report-link")).status_code == 404
    token = (await client.post(f"{API}/companies/{company_id}/report-link")).json()["path"].split("#token=")[1]
    async with new_client() as founder:
        described = await founder.post(f"{API}/report/describe", json={"token": token})
        assert described.json() == {"company": "Ledgerline", "firm": "Ada Capital"}
        body = {"token": token, "as_of": "2026-06-30", "values": {"cash": 900000, "monthly_burn": 100000}}
        assert (await founder.post(f"{API}/report", json=body)).status_code == 204
        assert (await founder.post(f"{API}/report", json=body | {"as_of": "2999-01-01"})).status_code == 422
        assert (await founder.post(f"{API}/report", json=body | {"values": {"cash": -1}})).status_code == 422
        assert (await founder.get(f"{API}/companies/{company_id}/metrics")).status_code == 401  # nothing readable

        recorded = (await client.get(f"{API}/companies/{company_id}/metrics")).json()
        assert recorded["runway_months"] == 9.0
        assert {m["source"] for m in recorded["history"]} == {"company"}
        assert (await client.get(f"{API}/firm/audit/verify")).json()["intact"]

        # A newer link replaces the old one, and either can be turned off.
        newer = (await client.post(f"{API}/companies/{company_id}/report-link")).json()["path"].split("#token=")[1]
        assert (await founder.post(f"{API}/report", json=body)).status_code == 400
        await client.delete(f"{API}/companies/{company_id}/report-link")
        assert (await founder.post(f"{API}/report", json=body | {"token": newer})).status_code == 400


# Limits and concurrent writes


async def test_oversized_requests_are_refused(client, monkeypatch):
    big = b"x" * ((settings.MAX_UPLOAD_MB + 2) * 1024 * 1024)
    assert (await client.post(f"{API}/inbound/email", content=big)).status_code == 413

    async def chunks():
        for start in range(0, len(big), 1 << 20):
            yield big[start:start + (1 << 20)]

    assert (await client.post(f"{API}/inbound/email", content=chunks())).status_code == 413


async def test_two_requests_cannot_create_the_same_company(client):
    results = await asyncio.gather(*(client.post(f"{API}/companies", json={"name": n})
                                     for n in ("Acme", "acme", "ACME")))
    assert sorted(r.status_code for r in results) == [201, 409, 409]
    other_id = await company(client)
    assert (await client.patch(f"{API}/companies/{other_id}", json={"name": "aCme"})).status_code == 409


async def test_repeat_clicks_queue_one_analysis(client):
    company_id = await company(client)
    url = f"{API}/companies/{company_id}/analyses"
    together = await asyncio.gather(*(client.post(url) for _ in range(4)))
    assert [r.status_code for r in together] == [202] * 4
    assert len({r.json()["id"] for r in together}) == 1
    await jobs.run_pending()  # it finishes, so a new run is allowed again
    assert (await client.post(url)).json()["id"] != together[0].json()["id"]


async def test_the_same_file_uploaded_twice_at_once_is_kept_once(client):
    company_id = await company(client)
    url = f"{API}/companies/{company_id}/documents"

    def send():
        return client.post(url, files={"file": ("notes.txt", b"Revenue grew.", "text/plain")})

    results = await asyncio.gather(send(), send(), send())
    assert sorted(r.status_code for r in results) == [202, 409, 409]
    [document] = (await client.get(url)).json()
    assert (await client.delete(f"{API}/documents/{document['id']}")).status_code == 204
    assert (await send()).status_code == 202  # a removed file can be added again


async def test_money_moved_after_a_valuation_changes_the_value(client):
    company_id = await company(client)
    url = f"{API}/companies/{company_id}/cashflows"

    async def book(kind, amount, on_date):
        body = {"kind": kind, "amount": amount, "on_date": on_date, "reference": f"{kind}-{on_date}"}
        assert (await client.post(url, json=body)).status_code == 201
        return (await client.get(url)).json()["performance"]

    await book("investment", 100, "2025-01-01")
    assert (await book("valuation", 200, "2025-06-01"))["nav"] == 200
    assert (await book("investment", 50, "2025-07-01"))["nav"] == 250
    exited = await book("distribution", 250, "2025-08-01")
    assert (exited["nav"], exited["moic"]) == (0, 1.67)
    assert (await book("distribution", 10, "2025-09-01"))["nav"] == 0  # never below nothing


@pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"), reason="the lock is Postgres only")
async def test_one_approval_closes_only_one_deal(client):
    company_id = await company(client)
    assert (await client.put(f"{API}/firm/thesis", json={"quorum": 1})).status_code == 200
    deals = [(await client.post(f"{API}/deals", json={"company_id": company_id})).json() for _ in range(3)]
    vote = {"vote": "YES", "conviction": 8}
    assert (await client.put(f"{API}/companies/{company_id}/ic/vote", json=vote)).status_code == 200
    results = await asyncio.gather(*(client.patch(
        f"{API}/deals/{d['id']}", json={"stage": "Closed", "version": d["version"]}) for d in deals))
    assert sorted(r.status_code for r in results) == [200, 409, 409]


async def test_open_tasks_come_before_finished_ones(client):
    for title, status in (("Old", "done"), ("New", "todo")):
        assert (await client.post(f"{API}/tasks", json={"title": title, "status": status})).status_code == 201
    assert [t["title"] for t in (await client.get(f"{API}/tasks")).json()] == ["New", "Old"]


async def test_a_quote_can_be_read_in_its_source(client):
    company_id = await company(client)
    words = " ".join(f"item{n}" for n in range(400))  # long enough for several passages
    text = words.replace("item120 item121", "Net revenue retention\nwas 117 percent")
    sent = await client.post(f"{API}/companies/{company_id}/documents",
                             files={"file": ("long.txt", text.encode(), "text/plain")})
    document_id = sent.json()["id"]
    await jobs.run_pending()
    hit = (await client.post(f"{API}/search", json={"query": "retention", "company_id": company_id})
           ).json()["results"][0]
    url = f"{API}/chunks/{hit['chunk_id']}"
    quote = {"quote": "net revenue  retention was 117 PERCENT"}

    shown = (await client.get(url, params=quote)).json()
    assert shown["quote"] == "Net revenue retention\nwas 117 percent"
    passage = shown["before"] + shown["quote"] + shown["after"]
    assert passage in text and len(passage) > len(hit["text"])  # neighbours joined, nothing repeated
    assert (await client.get(url, params={"quote": "never written"})).json()["quote"] == ""

    async with new_client() as other:
        await sign_up(other, "x@other.example.com", "Other Capital")
        assert (await other.get(url, params=quote)).status_code == 404

    await client.delete(f"{API}/documents/{document_id}")
    assert (await client.get(url, params=quote)).status_code == 404


async def test_views_across_companies(client):
    company_id = await company(client)
    await client.post(f"{API}/companies/{company_id}/diligence/template")
    await client.post(f"{API}/deals", json={"company_id": company_id, "stage": "IC", "amount": 500000})
    for name, value in (("arr", 840000), ("monthly_burn", 100000), ("cash", 600000)):
        await client.post(f"{API}/companies/{company_id}/metrics",
                          json={"name": name, "value": value, "as_of": "2026-01-31"})

    queue = (await client.get(f"{API}/diligence", params={"limit": 3})).json()
    assert [i["severity"] for i in queue] == ["Critical", "Critical", "High"]
    assert (await client.get(f"{API}/diligence", params={"status": "Passed"})).json() == []
    assert len((await client.get(f"{API}/diligence", params={"q": "cap table"})).json()) == 1

    await client.put(f"{API}/companies/{company_id}/ic/vote", json={"vote": "YES", "conviction": 8})
    waiting = (await client.get(f"{API}/committee")).json()
    assert waiting[0]["votes"] == 1 and waiting[0]["my_vote"] == "YES" and waiting[0]["decision"] == "Pending quorum"

    row = (await client.get(f"{API}/analytics")).json()[0]
    assert row["runway_months"] == 6.0 and row["deal_stage"] == "IC" and row["sector"]
    before = (await client.get(f"{API}/analytics", params={"known_at": "2020-01-01T00:00:00Z"})).json()[0]
    assert before["arr"] is None
    await client.post(f"{API}/deals", json={"company_id": company_id, "stage": "Lead"})
    row = (await client.get(f"{API}/analytics")).json()[0]
    assert row["deal_stages"] == ["IC", "Lead"] and row["deal_stage"] == "Lead"  # every deal is counted
    export = await client.get(f"{API}/analytics/export.csv")
    assert export.text.splitlines()[0].startswith("name,sector") and "840000" in export.text

    async with new_client() as other:
        await sign_up(other, "x@other.example.com", "Other Capital")
        for path in ("diligence", "committee", "analytics"):
            assert (await other.get(f"{API}/{path}")).json() == []


async def test_analyses_page_with_an_offset(client):
    company_id = await company(client)
    await client.post(f"{API}/companies/{company_id}/documents",
                      files={"file": ("room.txt", b"Annual recurring revenue reached 840,000 dollars.", "text/plain")})
    await jobs.run_pending()
    for _ in range(2):
        await client.post(f"{API}/companies/{company_id}/analyses")
        await jobs.run_pending()
    every = (await client.get(f"{API}/analyses")).json()
    second = (await client.get(f"{API}/analyses", params={"limit": 1, "offset": 1})).json()
    assert len(every) == 2 and second == every[1:2]
