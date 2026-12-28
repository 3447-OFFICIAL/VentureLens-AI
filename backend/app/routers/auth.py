import asyncio
import secrets
from datetime import UTC
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request, Response
from pydantic import BaseModel, EmailStr, Field, StringConstraints, field_validator
from sqlalchemy import select, update

from ..core import mail, totp
from ..core.config import settings
from ..core.database import bind_tenant
from ..core.erase import erase_account, release_lapsed_invitation
from ..core.links import NO_PASSWORD, digest, new_link
from ..core.security import DUMMY_HASH, client_ip, create_token, hash_password, limiter, read_token, verify_password
from ..deps import COOKIE, CSRF_HEADER, DB, Auth
from ..models import AccessToken, ApiToken, Membership, Tenant, User, now

router = APIRouter(prefix="/auth", tags=["auth"])
RECOVERY_CODES = 8


def check_password(value: str) -> str:
    if len(value) < 10 or len(value.encode()) > 72:
        raise ValueError("Password must be 10 to 72 characters")
    return value


# Not used for passwords, whose spaces count.
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]


class Signup(BaseModel):
    email: EmailStr
    password: str
    full_name: Name
    firm_name: Name

    _password = field_validator("password")(check_password)


class Login(BaseModel):
    email: EmailStr
    password: str
    code: str | None = Field(default=None, max_length=20)  # authenticator or recovery code


class Accept(BaseModel):
    token: str = Field(min_length=20, max_length=200)
    password: str

    _password = field_validator("password")(check_password)


class ChangePassword(BaseModel):
    current_password: str
    new_password: str

    _password = field_validator("new_password")(check_password)


class Forgot(BaseModel):
    email: EmailStr


class Erase(BaseModel):
    password: str = Field(default="", max_length=200)  # single sign-on accounts have none


class Confirm(BaseModel):
    password: str


class Code(BaseModel):
    code: str = Field(min_length=6, max_length=20)


def start_session(response: Response, user: User, tenant_id, sso: bool = False) -> dict:
    token = create_token(user.id, tenant_id, user.session_version, sso)
    response.set_cookie(COOKIE, token, httponly=True, secure=settings.cookie_secure, samesite="strict",
                        max_age=settings.SESSION_HOURS * 3600, path="/")
    return {"access_token": token, "token_type": "bearer"}


def use_second_factor(user: User, code: str) -> bool:
    """Accept a current authenticator code, or spend one recovery code."""
    code = code.replace(" ", "").lower()
    step = totp.matching_step(user.totp_secret, code, user.totp_last_step)
    if step is not None:
        user.totp_last_step = step
        return True
    hashed = digest(code)
    if hashed in user.recovery_codes:
        user.recovery_codes = [c for c in user.recovery_codes if c != hashed]
        return True
    return False


async def confirm_password(user: User, password: str) -> None:
    await limiter.check(f"confirm:{user.id}", 10, 900)
    # 403, not 401: the session is fine, only this confirmation failed.
    if not await verify_password(password, user.password_hash):
        raise HTTPException(403, "That password is not correct")


@router.get("/config")
async def config():
    return {"signup": settings.ALLOW_SIGNUP, "email": bool(settings.SMTP_HOST),
            "sso": settings.OIDC_NAME if settings.sso_enabled else None}


@router.post("/signup", status_code=201)
async def signup(body: Signup, request: Request, response: Response, db: DB):
    if not settings.ALLOW_SIGNUP:
        raise HTTPException(403, "Sign-up is closed. Ask your firm's admin for an account.")
    await limiter.check(f"signup:{client_ip(request)}", 10, 3600)
    email = body.email.lower()
    taken = (await db.execute(select(User.id, User.password_hash).where(User.email == email))).first()
    if taken and not await release_lapsed_invitation(db, *taken):
        raise HTTPException(409, "That email already has an account")
    tenant = Tenant(name=body.firm_name)
    user = User(email=email, full_name=body.full_name, password_hash=await hash_password(body.password))
    db.add_all([tenant, user])
    await db.flush()
    db.add(Membership(user_id=user.id, tenant_id=tenant.id, role="owner"))
    await db.commit()
    return start_session(response, user, tenant.id)


@router.post("/login")
async def login(body: Login, request: Request, response: Response, db: DB):
    email = body.email.lower()
    key = f"login:{client_ip(request)}:{email}"
    await limiter.check(key, 5, 900)
    user = (await db.execute(select(User).where(User.email == email).with_for_update())).scalar_one_or_none()
    stored = user.password_hash if user and user.password_hash != NO_PASSWORD else DUMMY_HASH
    valid = await verify_password(body.password, stored)
    membership = None
    if user and valid:
        membership = (await db.execute(
            select(Membership).where(Membership.user_id == user.id).order_by(Membership.created_at)
        )).scalars().first()
    if not membership:
        raise HTTPException(401, "Incorrect email or password")
    if user.totp_enabled:
        if not body.code:
            await limiter.reset(key)
            raise HTTPException(401, "mfa_required")
        # Per account as well, so guessing codes from many addresses is also limited.
        await limiter.check(f"mfa:{user.id}", 10, 900)
        if not use_second_factor(user, body.code):
            raise HTTPException(401, "That code is not correct")
        await db.commit()
    await limiter.reset(key)
    return start_session(response, user, membership.tenant_id)


async def revoke_api_tokens(db, user_id) -> None:
    """A new password usually means the old one leaked, and with it any token made then."""
    tokens = (await db.execute(select(ApiToken).where(
        ApiToken.user_id == user_id, ApiToken.revoked_at.is_(None)))).scalars()
    for token in tokens:
        token.revoked_at = now()


@router.post("/logout", status_code=204)
async def logout(request: Request, response: Response, db: DB):
    """Ends the session on the server too, so a copied cookie stops working. All devices sign out."""
    token = request.cookies.get(COOKIE)
    ids = read_token(token) if token else None
    if ids and CSRF_HEADER in request.headers:
        user_id, _, version, _ = ids
        await db.execute(update(User).where(User.id == user_id, User.session_version == version)
                         .values(session_version=version + 1))
        await db.commit()
    response.delete_cookie(COOKIE, path="/")


@router.post("/accept", status_code=204)
async def accept(body: Accept, request: Request, db: DB):
    """Set a password from an invite or reset link."""
    await limiter.check(f"accept:{client_ip(request)}", 20, 3600)
    link = (await db.execute(select(AccessToken).where(AccessToken.token_hash == digest(body.token))
                             .with_for_update())).scalar_one_or_none()
    expires = link and (link.expires_at if link.expires_at.tzinfo else link.expires_at.replace(tzinfo=UTC))
    member = link and (await db.execute(select(Membership.id).where(
        Membership.user_id == link.user_id, Membership.tenant_id == link.tenant_id))).first()
    if not link or link.used_at or expires < now() or not member:
        raise HTTPException(400, "This link is no longer valid. Ask your admin for a new one.")
    user = (await db.execute(select(User).where(User.id == link.user_id))).scalar_one()
    await bind_tenant(db, link.tenant_id, user.id)
    user.password_hash = await hash_password(body.password)
    user.session_version += 1
    await revoke_api_tokens(db, user.id)
    others = (await db.execute(select(AccessToken).where(
        AccessToken.user_id == user.id, AccessToken.tenant_id == link.tenant_id,
        AccessToken.used_at.is_(None)))).scalars()
    for other in others:
        other.used_at = now()
    await db.commit()


async def _email_reset(to: str, path: str) -> None:
    await asyncio.to_thread(mail.send, to, "Reset your VentureLens password",
                            f"Set a new password within one hour:\n\n{settings.APP_URL}{path}\n\n"
                            "If you did not ask for this, ignore this email.")


@router.post("/forgot", status_code=202)
async def forgot(body: Forgot, request: Request, tasks: BackgroundTasks, db: DB):
    """Always answers the same way, so it does not reveal who has an account."""
    if not settings.SMTP_HOST:
        raise HTTPException(503, "Email is not set up. Ask your firm's admin for a reset link.")
    email = body.email.lower()
    await limiter.check(f"forgot:{client_ip(request)}", 10, 3600)
    await limiter.check(f"forgot:{email}", 3, 3600)
    row = (await db.execute(select(User.id, Membership.tenant_id).join(Membership, Membership.user_id == User.id)
                            .where(User.email == email))).first()
    if row:
        await bind_tenant(db, row.tenant_id, row.id)
        path = new_link(db, row.tenant_id, row.id, "reset")
        await db.commit()
        tasks.add_task(_email_reset, email, path)


@router.post("/password")
async def change_password(body: ChangePassword, context: Auth, response: Response, db: DB):
    await confirm_password(context.user, body.current_password)
    context.user.password_hash = await hash_password(body.new_password)
    context.user.session_version += 1
    await revoke_api_tokens(db, context.user.id)
    await db.commit()
    # Other devices are signed out; this one gets a fresh session.
    return start_session(response, context.user, context.tenant.id, sso=context.via == "sso")


@router.post("/erase", status_code=204)
async def erase_my_account(body: Erase, context: Auth, response: Response, db: DB):
    """Remove who you are. Your work stays with the firm, under "Erased user"."""
    if context.role == "owner":
        raise HTTPException(409, "The owner deletes the whole firm instead, so it is never left without one")
    if context.user.password_hash != NO_PASSWORD:
        await confirm_password(context.user, body.password)
    await erase_account(db, context.user.id)
    response.delete_cookie(COOKIE, path="/")


@router.post("/mfa/setup")
async def mfa_setup(body: Confirm, context: Auth, db: DB):
    await confirm_password(context.user, body.password)
    if context.user.totp_enabled:
        raise HTTPException(409, "Two-factor sign-in is already on")
    context.user.totp_secret = totp.new_secret()
    await db.commit()
    return {"secret": context.user.totp_secret,
            "uri": totp.otpauth_uri(context.user.totp_secret, context.user.email)}


@router.post("/mfa/enable")
async def mfa_enable(body: Code, context: Auth, db: DB):
    user = context.user
    await limiter.check(f"mfa:{user.id}", 10, 900)
    step = user.totp_secret and totp.matching_step(user.totp_secret, body.code.replace(" ", ""), 0)
    if not step or user.totp_enabled:
        raise HTTPException(403, "That code is not correct")
    codes = [secrets.token_hex(5) for _ in range(RECOVERY_CODES)]
    user.totp_enabled, user.totp_last_step = True, step
    user.recovery_codes = [digest(c) for c in codes]
    await db.commit()
    return {"recovery_codes": codes}  # shown once


@router.post("/mfa/disable", status_code=204)
async def mfa_disable(body: Confirm, context: Auth, db: DB):
    await confirm_password(context.user, body.password)
    if (context.tenant.settings or {}).get("require_mfa"):
        raise HTTPException(409, "Your firm requires two-factor sign-in, so it cannot be turned off")
    context.user.totp_enabled, context.user.totp_secret, context.user.recovery_codes = False, None, []
    await db.commit()


@router.get("/me")
async def me(context: Auth):
    return {
        "id": str(context.user.id), "email": context.user.email, "full_name": context.user.full_name,
        "role": context.role, "firm": {"id": str(context.tenant.id), "name": context.tenant.name},
        "ai_enabled": bool(settings.ANTHROPIC_API_KEY), "mfa_enabled": context.user.totp_enabled,
        "mfa_setup_required": context.needs_mfa_setup,
    }
