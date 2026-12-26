"""API tokens, CRM imports and email intake."""

import email
import re
import secrets
import uuid
from email import policy
from email.utils import getaddresses
from html.parser import HTMLParser
from urllib.parse import urlsplit

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from ..core import vault
from ..core.config import settings
from ..core.links import digest
from ..core.security import limiter
from ..deps import DB, Admin, Writer, find
from ..engine import crm
from ..engine.retrieval import ALLOWED_EXTENSIONS
from ..models import ApiToken, Company, Document, Integration, User, now
from .companies import CompanyIn, store_document

router = APIRouter(tags=["integrations"])
MAX_TOKENS = 20


class TokenIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=80)


class Secret(BaseModel):
    token: str = Field(min_length=8, max_length=500)


# API tokens let other programs (a mail rule, a scheduler, a CRM workflow) call this API.


@router.get("/firm/tokens")
async def list_tokens(context: Admin, db: DB):
    rows = (await db.execute(
        select(ApiToken, User.full_name).join(User, User.id == ApiToken.user_id)
        .where(ApiToken.tenant_id == context.tenant.id, ApiToken.revoked_at.is_(None))
        .order_by(ApiToken.created_at))).all()
    return [{"id": str(t.id), "name": t.name, "created_by": name, "created_at": t.created_at,
             "last_used_at": t.last_used_at} for t, name in rows]


@router.post("/firm/tokens", status_code=201)
async def create_token(body: TokenIn, context: Admin, db: DB):
    active = (await db.execute(select(ApiToken.id).where(
        ApiToken.tenant_id == context.tenant.id, ApiToken.revoked_at.is_(None)))).all()
    if len(active) >= MAX_TOKENS:
        raise HTTPException(409, "Revoke a token before creating another")
    value = f"vl_{secrets.token_urlsafe(32)}"
    db.add(ApiToken(tenant_id=context.tenant.id, user_id=context.user.id, name=body.name,
                    token_hash=digest(value)))
    await db.commit()
    return {"token": value}  # shown once; only its hash is kept


@router.delete("/firm/tokens/{token_id}", status_code=204)
async def revoke_token(token_id: uuid.UUID, context: Admin, db: DB):
    token = (await db.execute(select(ApiToken).where(
        ApiToken.id == token_id, ApiToken.tenant_id == context.tenant.id))).scalar_one_or_none()
    if not token:
        raise HTTPException(404, "Token not found")
    token.revoked_at = now()
    await db.commit()


# CRM


def _provider(name: str) -> str:
    if name not in crm.PROVIDERS:
        raise HTTPException(404, "Unknown CRM")
    return name


async def _integration(db, provider: str) -> Integration | None:
    return (await db.execute(select(Integration).where(Integration.provider == provider))).scalar_one_or_none()


@router.get("/integrations")
async def list_integrations(context: Writer, db: DB):
    saved = {i.provider: i for i in (await db.execute(select(Integration))).scalars()}
    return [{"provider": name, "connected": name in saved,
             "last_synced_at": saved[name].last_synced_at if name in saved else None}
            for name in crm.PROVIDERS]


@router.put("/integrations/{provider}", status_code=204)
async def connect(provider: str, body: Secret, context: Admin, db: DB):
    existing = await _integration(db, _provider(provider))
    if existing:
        existing.secret = vault.seal(body.token)
    else:
        db.add(Integration(provider=provider, secret=vault.seal(body.token)))
    await db.commit()


@router.delete("/integrations/{provider}", status_code=204)
async def disconnect(provider: str, context: Admin, db: DB):
    existing = await _integration(db, _provider(provider))
    if existing:
        await db.delete(existing)
        await db.commit()


def _host(url: str | None) -> str:
    return (urlsplit(url or "").hostname or "").removeprefix("www.")


@router.post("/integrations/{provider}/sync")
async def sync(provider: str, context: Writer, db: DB):
    """Add companies the CRM has and VentureLens lacks. Existing companies are never overwritten."""
    integration = await _integration(db, _provider(provider))
    token = integration and vault.unseal(integration.secret)
    if not token:
        raise HTTPException(409, "Connect this CRM first (or enter its token again)")
    await limiter.check(f"crm:{context.tenant.id}", 12, 3600)
    await db.commit()  # release the connection while the CRM answers
    try:
        incoming = await crm.fetch_companies(provider, token)
    except crm.CRMError as error:
        raise HTTPException(502, str(error)) from None

    existing = (await db.execute(select(Company.name, Company.website))).all()
    names = {name.lower() for name, _ in existing}
    hosts = {_host(site) for _, site in existing} - {""}
    created, skipped = 0, 0
    for item in incoming:
        name = (item["name"] or "").strip()[:160]
        host = _host(item["website"])
        if not name or name.lower() in names or (host and host in hosts):
            skipped += 1
            continue
        website = item["website"] if item["website"] and len(item["website"]) <= 300 else None
        db.add(Company(**CompanyIn(name=name, website=website, sector=(item["sector"] or "")[:80] or None,
                                   description=(item["description"] or "")[:4000] or None).model_dump()))
        names.add(name.lower())
        hosts.add(host)
        hosts.discard("")
        created += 1
    integration.last_synced_at = now()
    await db.commit()
    return {"created": created, "skipped": skipped}


# Email


async def _match_company(db, message, company_id: uuid.UUID | None) -> Company:
    if company_id:
        return await find(db, Company, company_id)
    companies = (await db.execute(select(Company))).scalars().all()
    subject = str(message.get("subject", ""))
    for tag in re.findall(r"\[([^\]]+)\]", subject):
        for company in companies:
            if company.name.lower() == tag.strip().lower():
                return company
    addresses = getaddresses([str(v) for h in ("from", "to", "cc") for v in message.get_all(h, [])])
    domains = {address.rpartition("@")[2].lower() for _, address in addresses}
    matches = [c for c in companies if _host(c.website) and _host(c.website) in domains]
    if len(matches) == 1:
        return matches[0]
    raise HTTPException(422, "No single company matches. Put [Company name] in the subject.")


class _HTMLText(HTMLParser):
    """The readable words of an HTML email."""

    HIDDEN = ("script", "style", "title")
    BLOCKS = ("br", "div", "h1", "h2", "h3", "h4", "li", "p", "table", "tr")

    def __init__(self):
        super().__init__()
        self.pieces: list[str] = []
        self.hidden = 0

    def handle_starttag(self, tag, attrs):
        self.hidden += tag in self.HIDDEN
        if tag in self.BLOCKS:
            self.pieces.append("\n")
        elif tag in ("td", "th"):
            self.pieces.append(" ")

    def handle_endtag(self, tag):
        if tag in self.HIDDEN and self.hidden:
            self.hidden -= 1
        elif tag in self.BLOCKS:
            self.pieces.append("\n")

    def handle_data(self, data):
        if not self.hidden:
            self.pieces.append(data)


def _body_text(message) -> str:
    """The plain text part, or the words of the HTML one when that is all there is."""
    body = message.get_body(preferencelist=("plain", "html"))
    if body is None:
        return ""
    try:
        content = body.get_content()
    except (LookupError, ValueError):  # a charset Python does not know
        content = (body.get_payload(decode=True) or b"").decode("utf-8", "replace")
    if body.get_content_subtype() == "html":
        parser = _HTMLText()
        parser.feed(content)
        parser.close()
        lines = (" ".join(line.split()) for line in "".join(parser.pieces).splitlines())
        content = "\n".join(line for line in lines if line)
    return content.strip()


def _parts(message) -> list[tuple[str, bytes]]:
    subject = str(message.get("subject", "")) or "no subject"
    stem = re.sub(r"[^\w\- ]+", "", re.sub(r"\[[^\]]*\]", "", subject)).strip()[:80] or "message"
    found = []
    text = _body_text(message)
    if text:
        header = "".join(f"{h.title()}: {message.get(h)}\n" for h in ("from", "date", "subject") if message.get(h))
        found.append((f"Email - {stem}.txt", f"{header}\n{text}".encode()))
    for part in message.iter_attachments():
        name = part.get_filename() or ""
        payload = part.get_payload(decode=True)
        if payload and name.lower().endswith(ALLOWED_EXTENSIONS):
            found.append((name, payload))
    return found


@router.post("/inbound/email")
async def inbound_email(request: Request, context: Writer, db: DB, company_id: uuid.UUID | None = None):
    """Body: one raw email (message/rfc822). Its text and attachments go to the data room."""
    await limiter.check(f"email:{context.tenant.id}", 300, 3600)
    limit = settings.MAX_UPLOAD_MB * 1024 * 1024
    raw = bytearray()
    async for piece in request.stream():
        raw += piece
        if len(raw) > limit:
            raise HTTPException(413, f"Emails are limited to {settings.MAX_UPLOAD_MB} MB")
    message = email.message_from_bytes(bytes(raw), policy=policy.default)
    if not message.get("subject") and not message.get("from"):
        raise HTTPException(415, "That is not an email message")
    company = await _match_company(db, message, company_id)
    added: list[Document] = []
    skipped = []
    for name, content in _parts(message):
        try:
            # Email is the company's own word unless a person says otherwise.
            added.append(await store_document(db, context, company.id, name, content, "company"))
        except HTTPException as error:
            skipped.append(f"{name}: {error.detail}")
    await db.commit()
    return {"company_id": str(company.id), "company": company.name,
            "added": [d.filename for d in added], "skipped": skipped}
