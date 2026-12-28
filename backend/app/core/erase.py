"""Removing a person, a whole firm, or an invitation nobody took up.

Everything here uses bulk statements, which skip the audit hooks: an erasure must not write
the erased names into another history.
"""

import asyncio
import logging
import uuid

from sqlalchemy import delete, select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from ..models import (
    AccessToken,
    Analysis,
    ApiToken,
    AuditLog,
    CashFlow,
    Chunk,
    Company,
    Deal,
    DiligenceItem,
    Document,
    Integration,
    Job,
    Membership,
    Metric,
    RateHit,
    ReportLink,
    Task,
    Tenant,
    User,
    Vote,
    now,
)
from . import storage
from .config import settings
from .database import SessionLocal
from .links import NO_PASSWORD

logger = logging.getLogger("venturelens.erase")

# Children before the rows they point to.
FIRM_ROWS = (ReportLink, Job, AccessToken, ApiToken, AuditLog, Chunk, Analysis, DiligenceItem, Vote, Metric,
             CashFlow, Task, Deal, Document, Integration, Company, Membership)


async def anonymise(db: AsyncSession, user_id: uuid.UUID) -> None:
    """Keep the row that records point to; remove everything that says who it was."""
    email = (await db.execute(select(User.email).where(User.id == user_id))).scalar_one()
    await db.execute(delete(RateHit).where(RateHit.key.endswith(f":{email}", autoescape=True)))
    await db.execute(update(User).where(User.id == user_id).values(
        email=f"erased-{user_id}@invalid", full_name="Erased user", password_hash=NO_PASSWORD, totp_secret=None,
        totp_enabled=False, recovery_codes=[], sso_subject=None, session_version=User.session_version + 1))


async def erase_account(db: AsyncSession, user_id: uuid.UUID) -> None:
    await db.execute(delete(Membership).where(Membership.user_id == user_id))
    await db.execute(update(ApiToken).where(ApiToken.user_id == user_id).values(revoked_at=now()))
    await db.execute(update(AccessToken).where(AccessToken.user_id == user_id, AccessToken.used_at.is_(None))
                     .values(used_at=now()))
    await anonymise(db, user_id)
    await db.commit()


async def erase_firm(db: AsyncSession, tenant_id: uuid.UUID) -> None:
    """Every row and file of one firm. The session must already be bound to that firm."""
    if db.bind.dialect.name == "postgresql":
        await db.execute(text("SELECT set_config('app.erasing_tenant', :t, true)"), {"t": str(tenant_id)})
    documents = Document.__table__  # the table, so removed and archived documents are included
    paths = (await db.execute(select(documents.c.path).where(documents.c.tenant_id == tenant_id))).scalars().all()
    people: set[uuid.UUID] = set()
    for column in (Membership.__table__.c.user_id, AccessToken.__table__.c.user_id, ApiToken.__table__.c.user_id,
                   Job.__table__.c.user_id, AuditLog.__table__.c.actor_id):
        found = await db.execute(select(column).where(column.table.c.tenant_id == tenant_id).distinct())
        people.update(user for user in found.scalars() if user)
    for model in FIRM_ROWS:
        table = model.__table__
        await db.execute(delete(table).where(table.c.tenant_id == tenant_id))
    await db.execute(delete(Tenant.__table__).where(Tenant.__table__.c.id == tenant_id))
    gone = []
    for user_id in people:
        if not (await db.execute(select(Membership.id).where(Membership.user_id == user_id))).first():
            await anonymise(db, user_id)
            gone.append(user_id)
    await db.commit()
    for user_id in gone:
        try:  # another firm's history may still point at someone who once worked there
            async with SessionLocal() as other:
                await other.execute(delete(User).where(User.id == user_id))
                await other.commit()
        except IntegrityError:
            logger.info("Kept the empty record of an erased user", extra={"fields": {"user_id": str(user_id)}})
    for path in paths:
        try:
            await asyncio.to_thread(storage.delete, path)
        except Exception:
            logger.exception("Could not erase a stored file of a removed firm")


async def release_lapsed_invitation(db: AsyncSession, user_id: uuid.UUID, password_hash: str) -> bool:
    """Free the email of an invitation that was never accepted and has run out.

    True when the email can be used again. The caller commits.
    """
    # With single sign-on, people use their account without ever setting a password.
    if password_hash != NO_PASSWORD or settings.sso_enabled:
        return False
    live = await db.execute(select(AccessToken.id).where(
        AccessToken.user_id == user_id, AccessToken.used_at.is_(None), AccessToken.expires_at > now()))
    if live.first():
        return False
    await db.execute(delete(Membership).where(Membership.user_id == user_id))
    await db.execute(update(AccessToken).where(AccessToken.user_id == user_id, AccessToken.used_at.is_(None))
                     .values(used_at=now()))
    await db.execute(update(User).where(User.id == user_id).values(email=f"lapsed-{user_id}@invalid"))
    return True
