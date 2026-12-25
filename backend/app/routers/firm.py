import secrets
import uuid

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select

from ..core.database import GENESIS, entry_hash
from ..core.security import hash_password
from ..deps import DB, Admin, Auth, Limit, Offset
from ..models import AuditLog, Membership, User

router = APIRouter(prefix="/firm", tags=["firm"])


class Thesis(BaseModel):
    sectors: list[str] = Field(default_factory=list, max_length=30)
    stages: list[str] = Field(default_factory=list, max_length=10)
    min_check: float | None = Field(default=None, ge=0)
    max_check: float | None = Field(default=None, ge=0)
    quorum: int = Field(default=3, ge=1, le=25)


class NewMember(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=1, max_length=120)
    role: str = Field(default="member", pattern="^(viewer|member|admin)$")


@router.get("/thesis", response_model=Thesis)
async def get_thesis(context: Auth):
    return context.tenant.settings or {}


@router.put("/thesis", response_model=Thesis)
async def put_thesis(body: Thesis, context: Admin, db: DB):
    context.tenant.settings = body.model_dump()
    await db.commit()
    return body


@router.get("/members")
async def members(context: Auth, db: DB):
    rows = (await db.execute(
        select(User, Membership.role).join(Membership, Membership.user_id == User.id)
        .where(Membership.tenant_id == context.tenant.id).order_by(Membership.created_at)
    )).all()
    return [{"id": str(u.id), "email": u.email, "full_name": u.full_name, "role": role} for u, role in rows]


@router.post("/members", status_code=201)
async def add_member(body: NewMember, context: Admin, db: DB):
    email = body.email.lower()
    if (await db.execute(select(User.id).where(User.email == email))).first():
        raise HTTPException(409, "That email already has an account")
    password = secrets.token_urlsafe(15)
    user = User(email=email, full_name=body.full_name, password_hash=hash_password(password))
    db.add(user)
    await db.flush()
    db.add(Membership(user_id=user.id, tenant_id=context.tenant.id, role=body.role))
    await db.commit()
    # Shown once. Email invitations are on the roadmap.
    return {"id": str(user.id), "temporary_password": password}


@router.delete("/members/{user_id}", status_code=204)
async def remove_member(user_id: uuid.UUID, context: Admin, db: DB):
    target = (await db.execute(select(Membership).where(
        Membership.tenant_id == context.tenant.id, Membership.user_id == user_id))).scalar_one_or_none()
    if not target:
        raise HTTPException(404, "Member not found")
    if target.role == "owner" or target.user_id == context.user.id:
        raise HTTPException(400, "The owner and your own account cannot be removed")
    await db.delete(target)
    await db.commit()


@router.get("/audit")
async def audit(context: Admin, db: DB, limit: Limit = 100, offset: Offset = 0):
    rows = (await db.execute(
        select(AuditLog, User.full_name).outerjoin(User, User.id == AuditLog.actor_id)
        .order_by(AuditLog.seq.desc()).limit(limit).offset(offset)
    )).all()
    return [{"seq": log.seq, "at": log.at, "actor": name or "system", "action": log.action,
             "resource": log.resource, "resource_id": str(log.resource_id), "changes": log.changes}
            for log, name in rows]


@router.get("/audit/verify")
async def verify_audit(context: Admin, db: DB):
    """Recompute the hash chain. Keep head_hash somewhere else to also detect a truncated tail."""
    entries = (await db.execute(select(AuditLog).order_by(AuditLog.seq))).scalars()
    previous, count = GENESIS, 0
    for entry in entries:
        count += 1
        if entry.seq != count or entry.prev_hash != previous or entry.hash != entry_hash(entry):
            return {"intact": False, "entries": count, "broken_at": entry.seq, "head_hash": None}
        previous = entry.hash
    return {"intact": True, "entries": count, "broken_at": None, "head_hash": previous}
