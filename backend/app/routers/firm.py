import asyncio
import uuid
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, HTTPException, Response
from pydantic import BaseModel, ConfigDict, EmailStr, Field, StringConstraints, model_validator
from sqlalchemy import select

from ..core import mail
from ..core.config import settings
from ..core.database import GENESIS, entry_hash
from ..core.erase import erase_firm, release_lapsed_invitation
from ..core.links import NO_PASSWORD, new_link
from ..deps import COOKIE, DB, Admin, Auth, Limit, Offset
from ..models import MAX_AMOUNT, ROLES, AccessToken, ApiToken, AuditLog, Membership, User, now
from .auth import confirm_password

router = APIRouter(prefix="/firm", tags=["firm"])


class Thesis(BaseModel):
    sectors: list[str] = Field(default_factory=list, max_length=30)
    stages: list[str] = Field(default_factory=list, max_length=10)
    min_check: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    max_check: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    quorum: int = Field(default=3, ge=1, le=25)


class ThesisIn(Thesis):
    sectors: list[Annotated[str, StringConstraints(max_length=80)]] = Field(default_factory=list, max_length=30)
    stages: list[Annotated[str, StringConstraints(max_length=40)]] = Field(default_factory=list, max_length=10)
    min_check: float | None = Field(default=None, ge=0, le=MAX_AMOUNT, allow_inf_nan=False)
    max_check: float | None = Field(default=None, ge=0, le=MAX_AMOUNT, allow_inf_nan=False)

    # Checked on the way in only, so a range saved before this rule can still be read and fixed.
    @model_validator(mode="after")
    def check_range(self):
        if self.min_check is not None and self.max_check is not None and self.min_check > self.max_check:
            raise ValueError("The smallest cheque is larger than the largest")
        return self


class Security(BaseModel):
    require_mfa: bool = False


ASSIGNABLE = "^(viewer|member|admin)$"  # a firm keeps the one owner it signed up with


class RoleChange(BaseModel):
    role: str = Field(pattern=ASSIGNABLE)


class NewMember(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    email: EmailStr
    full_name: str = Field(min_length=1, max_length=120)
    role: str = Field(default="member", pattern=ASSIGNABLE)


class Erase(BaseModel):
    password: str = Field(default="", max_length=200)  # single sign-on accounts have none
    firm_name: str = Field(max_length=120)


@router.post("/erase", status_code=204)
async def erase(body: Erase, context: Auth, response: Response, db: DB):
    """Delete the firm, everything in it and its people's accounts. There is no undo."""
    if context.role != "owner":
        raise HTTPException(403, "Only the owner can delete the firm")
    if context.user.password_hash != NO_PASSWORD:
        await confirm_password(context.user, body.password)
    if body.firm_name != context.tenant.name:
        raise HTTPException(422, "Type the firm's name exactly to confirm")
    await erase_firm(db, context.tenant.id)
    response.delete_cookie(COOKIE, path="/")


@router.get("/thesis", response_model=Thesis)
async def get_thesis(context: Auth):
    return context.tenant.settings or {}


@router.put("/thesis", response_model=Thesis)
async def put_thesis(body: ThesisIn, context: Admin, db: DB):
    context.tenant.settings = (context.tenant.settings or {}) | body.model_dump()
    await db.commit()
    return body


@router.get("/security", response_model=Security)
async def get_security(context: Auth):
    return context.tenant.settings or {}


@router.put("/security", response_model=Security)
async def put_security(body: Security, context: Admin, db: DB):
    if body.require_mfa and context.via == "password" and not context.user.totp_enabled:
        raise HTTPException(409, "Turn on two-factor sign-in for your own account first")
    if context.via == "token":
        raise HTTPException(403, "API tokens cannot change security settings")
    context.tenant.settings = (context.tenant.settings or {}) | body.model_dump()
    await db.commit()
    return body


@router.get("/members")
async def members(context: Auth, db: DB):
    rows = (await db.execute(
        select(User, Membership.role).join(Membership, Membership.user_id == User.id)
        .where(Membership.tenant_id == context.tenant.id).order_by(Membership.created_at)
    )).all()
    return [{"id": str(u.id), "email": u.email, "full_name": u.full_name, "role": role} for u, role in rows]


async def _email_invite(to: str, firm: str, path: str) -> None:
    await asyncio.to_thread(mail.send, to, f"Join {firm} on VentureLens",
                            f"Set your password within seven days:\n\n{settings.APP_URL}{path}\n")


@router.post("/members", status_code=201)
async def add_member(body: NewMember, context: Admin, tasks: BackgroundTasks, db: DB):
    email = body.email.lower()
    user = (await db.execute(select(User).where(User.email == email))).scalar_one_or_none()
    if user and (await db.execute(select(Membership.id).where(Membership.user_id == user.id))).first():
        ours = (await db.execute(select(Membership.id).where(
            Membership.user_id == user.id, Membership.tenant_id == context.tenant.id))).first()
        if ours or not await release_lapsed_invitation(db, user.id, user.password_hash):
            raise HTTPException(409, "That email already has an account")
        db.expunge(user)
        user = None
    if not user:
        user = User(email=email, full_name=body.full_name, password_hash=NO_PASSWORD)
        db.add(user)
        await db.flush()
    else:  # removed earlier: the old password and second factor do not carry over
        user.password_hash, user.totp_enabled, user.totp_secret = NO_PASSWORD, False, None
        user.full_name, user.recovery_codes = body.full_name, []
        user.session_version += 1
    db.add(Membership(user_id=user.id, tenant_id=context.tenant.id, role=body.role))
    path = new_link(db, context.tenant.id, user.id, "invite")
    await db.commit()
    if settings.SMTP_HOST:
        tasks.add_task(_email_invite, email, context.tenant.name, path)
    # Shown once to the admin, who can pass it on if there is no email.
    return {"id": str(user.id), "invite_path": path, "emailed": bool(settings.SMTP_HOST)}


async def _manageable(db, context, user_id: uuid.UUID) -> tuple[User, Membership]:
    """A member this admin may act on: admins cannot take over the owner or each other."""
    row = (await db.execute(select(User, Membership).join(Membership, Membership.user_id == User.id).where(
        Membership.tenant_id == context.tenant.id, User.id == user_id))).first()
    if not row:
        raise HTTPException(404, "Member not found")
    if ROLES.index(row[1].role) >= ROLES.index(context.role):
        raise HTTPException(403, "You can only do this for members below your own role")
    return row[0], row[1]


@router.patch("/members/{user_id}", status_code=204)
async def change_role(user_id: uuid.UUID, body: RoleChange, context: Admin, db: DB):
    """Takes effect on the member's next request: the role is read every time."""
    _, membership = await _manageable(db, context, user_id)
    membership.role = body.role
    await db.commit()


@router.post("/members/{user_id}/reset-link", status_code=201)
async def reset_link(user_id: uuid.UUID, context: Admin, db: DB):
    user, _ = await _manageable(db, context, user_id)
    path = new_link(db, context.tenant.id, user.id, "invite" if user.password_hash == NO_PASSWORD else "reset")
    await db.commit()
    return {"path": path}


@router.delete("/members/{user_id}/mfa", status_code=204)
async def clear_mfa(user_id: uuid.UUID, context: Admin, db: DB):
    """For a member who lost their authenticator and recovery codes."""
    user, _ = await _manageable(db, context, user_id)
    user.totp_enabled, user.totp_secret, user.recovery_codes = False, None, []
    user.session_version += 1
    await db.commit()


@router.delete("/members/{user_id}", status_code=204)
async def remove_member(user_id: uuid.UUID, context: Admin, db: DB):
    target = (await db.execute(select(Membership).where(
        Membership.tenant_id == context.tenant.id, Membership.user_id == user_id))).scalar_one_or_none()
    if not target:
        raise HTTPException(404, "Member not found")
    if target.role == "owner" or target.user_id == context.user.id:
        raise HTTPException(400, "The owner and your own account cannot be removed")
    await _manageable(db, context, user_id)
    # Outstanding links must not come back to life if the person is added again.
    links = (await db.execute(select(AccessToken).where(
        AccessToken.tenant_id == context.tenant.id, AccessToken.user_id == user_id,
        AccessToken.used_at.is_(None)))).scalars()
    for link in links:
        link.used_at = now()
    tokens = (await db.execute(select(ApiToken).where(
        ApiToken.tenant_id == context.tenant.id, ApiToken.user_id == user_id,
        ApiToken.revoked_at.is_(None)))).scalars()
    for token in tokens:
        token.revoked_at = now()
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
