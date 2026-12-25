import uuid
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, HTTPException, Query, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .core.database import bind_tenant, get_db
from .core.security import read_token
from .models import ROLES, Company, Membership, Tenant, User

COOKIE = "vl_session"
CSRF_HEADER = "x-requested-with"

DB = Annotated[AsyncSession, Depends(get_db)]
Limit = Annotated[int, Query(ge=1, le=500)]
Offset = Annotated[int, Query(ge=0)]


@dataclass
class Context:
    user: User
    tenant: Tenant
    role: str


async def current_context(request: Request, db: DB) -> Context:
    header = request.headers.get("authorization", "")
    token = header[7:] if header.lower().startswith("bearer ") else None
    if not token:
        token = request.cookies.get(COOKIE)
        # A custom header cannot be sent cross-site without a CORS preflight, which we never allow.
        if token and request.method not in ("GET", "HEAD", "OPTIONS") and CSRF_HEADER not in request.headers:
            raise HTTPException(403, "Missing X-Requested-With header")
    ids = read_token(token) if token else None
    if not ids:
        raise HTTPException(401, "Sign in to continue")
    user_id, tenant_id, version = ids
    # Membership is re-read on every request, so removing someone takes effect at once.
    row = (await db.execute(
        select(User, Tenant, Membership.role)
        .join(Membership, Membership.user_id == User.id)
        .join(Tenant, Tenant.id == Membership.tenant_id)
        .where(User.id == user_id, Membership.tenant_id == tenant_id)
    )).first()
    if not row or row[0].session_version != version:
        raise HTTPException(401, "Sign in to continue")
    await bind_tenant(db, tenant_id, user_id)
    return Context(*row)


Auth = Annotated[Context, Depends(current_context)]


def require(minimum: str):
    async def check(context: Auth) -> Context:
        if ROLES.index(context.role) < ROLES.index(minimum):
            raise HTTPException(403, f"This needs the {minimum} role or higher")
        return context

    return Depends(check)


Writer = Annotated[Context, require("member")]
Admin = Annotated[Context, require("admin")]


async def find(db: AsyncSession, model, item_id: uuid.UUID):
    """Load one row of the current firm, or 404. Never use db.get(): it can skip the filter."""
    item = (await db.execute(select(model).where(model.id == item_id))).scalar_one_or_none()
    if item is None:
        raise HTTPException(404, f"{model.__name__} not found")
    return item


async def check_refs(db: AsyncSession, context: Context, company_id=None, assignee_id=None) -> None:
    """Reject ids that point outside the firm before they are stored."""
    if company_id:
        await find(db, Company, company_id)
    if assignee_id:
        member = (await db.execute(select(Membership.id).where(
            Membership.user_id == assignee_id, Membership.tenant_id == context.tenant.id
        ))).first()
        if not member:
            raise HTTPException(422, "Assignee is not a member of this firm")


def apply_patch(item, body, required: tuple = ()) -> None:
    """Copy the fields the client sent. A version that no longer matches means someone else saved first."""
    changes = body.model_dump(exclude_unset=True)
    expected = changes.pop("version", None)
    if expected is not None and expected != item.version:
        raise HTTPException(409, "Someone else changed this. Reload and try again.")
    for key, value in changes.items():
        if value is None and key in required:
            raise HTTPException(422, f"{key} cannot be empty")
        setattr(item, key, value)
