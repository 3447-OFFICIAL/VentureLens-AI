from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, EmailStr, Field, field_validator
from sqlalchemy import select

from ..core.config import settings
from ..core.security import DUMMY_HASH, client_ip, create_token, hash_password, limiter, verify_password
from ..deps import COOKIE, DB, Auth
from ..models import Membership, Tenant, User

router = APIRouter(prefix="/auth", tags=["auth"])


def check_password(value: str) -> str:
    if len(value) < 10 or len(value.encode()) > 72:
        raise ValueError("Password must be 10 to 72 characters")
    return value


class Signup(BaseModel):
    email: EmailStr
    password: str
    full_name: str = Field(min_length=1, max_length=120)
    firm_name: str = Field(min_length=1, max_length=120)

    _password = field_validator("password")(check_password)


class Login(BaseModel):
    email: EmailStr
    password: str


def start_session(response: Response, user: User, tenant_id) -> dict:
    token = create_token(user.id, tenant_id)
    response.set_cookie(COOKIE, token, httponly=True, secure=settings.cookie_secure, samesite="strict",
                        max_age=settings.SESSION_HOURS * 3600, path="/")
    return {"access_token": token, "token_type": "bearer"}


@router.post("/signup", status_code=201)
async def signup(body: Signup, request: Request, response: Response, db: DB):
    if not settings.ALLOW_SIGNUP:
        raise HTTPException(403, "Sign-up is closed. Ask your firm's admin for an account.")
    limiter.check(f"signup:{client_ip(request)}", 10, 3600)
    email = body.email.lower()
    if (await db.execute(select(User.id).where(User.email == email))).first():
        raise HTTPException(409, "That email already has an account")
    tenant = Tenant(name=body.firm_name)
    user = User(email=email, full_name=body.full_name, password_hash=hash_password(body.password))
    db.add_all([tenant, user])
    await db.flush()
    db.add(Membership(user_id=user.id, tenant_id=tenant.id, role="owner"))
    await db.commit()
    return start_session(response, user, tenant.id)


@router.post("/login")
async def login(body: Login, request: Request, response: Response, db: DB):
    email = body.email.lower()
    key = f"login:{client_ip(request)}:{email}"
    limiter.check(key, 5, 900)
    user = (await db.execute(select(User).where(User.email == email))).scalar_one_or_none()
    valid = verify_password(body.password, user.password_hash if user else DUMMY_HASH)
    membership = None
    if user and valid:
        membership = (await db.execute(
            select(Membership).where(Membership.user_id == user.id).order_by(Membership.created_at)
        )).scalars().first()
    if not membership:
        raise HTTPException(401, "Incorrect email or password")
    limiter.reset(key)
    return start_session(response, user, membership.tenant_id)


@router.post("/logout", status_code=204)
async def logout(response: Response):
    response.delete_cookie(COOKIE, path="/")


@router.get("/me")
async def me(context: Auth):
    return {
        "id": str(context.user.id), "email": context.user.email, "full_name": context.user.full_name,
        "role": context.role, "firm": {"id": str(context.tenant.id), "name": context.tenant.name},
        "ai_enabled": bool(settings.ANTHROPIC_API_KEY),
    }
