"""Invite and reset links. Only a hash of the token is stored."""

import hashlib
import secrets
from datetime import timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from ..models import AccessToken, now

NO_PASSWORD = "!"  # noqa: S105 (marks an account whose invite is not yet accepted)
LIFETIME = {"invite": timedelta(days=7), "reset": timedelta(hours=1)}


def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def new_link(db: AsyncSession, tenant_id, user_id, kind: str) -> str:
    """Returns a path. The token sits after '#', so it never reaches server logs."""
    token = secrets.token_urlsafe(32)
    db.add(AccessToken(tenant_id=tenant_id, user_id=user_id, kind=kind, token_hash=digest(token),
                       expires_at=now() + LIFETIME[kind]))
    return f"/accept#token={token}"
