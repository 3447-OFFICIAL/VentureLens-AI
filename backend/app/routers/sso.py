import logging
import secrets
from datetime import UTC, datetime, timedelta

import jwt
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import RedirectResponse
from sqlalchemy import select

from ..core import oidc
from ..core.config import settings
from ..core.database import bind_tenant
from ..core.security import client_ip, limiter
from ..deps import DB
from ..models import Membership, User
from .auth import start_session

logger = logging.getLogger("venturelens.sso")
router = APIRouter(prefix="/auth/sso", tags=["auth"])
FLOW_COOKIE, FLOW_PATH = "vl_sso", "/api/v1/auth/sso"


def _require_sso() -> None:
    if not settings.sso_enabled:
        raise HTTPException(404, "Single sign-on is not set up")


def _fail(reason: str) -> RedirectResponse:
    response = RedirectResponse(f"/login?sso={reason}", status_code=303)
    response.delete_cookie(FLOW_COOKIE, path=FLOW_PATH)
    return response


@router.get("/start")
async def start(request: Request):
    _require_sso()
    await limiter.check(f"sso:{client_ip(request)}", 30, 900)
    flow = {"state": secrets.token_urlsafe(24), "nonce": secrets.token_urlsafe(24),
            "verifier": secrets.token_urlsafe(48), "exp": datetime.now(UTC) + timedelta(minutes=10)}
    try:
        url = await oidc.authorization_url(flow["state"], flow["nonce"], flow["verifier"])
    except Exception:
        logger.exception("Could not reach the sign-on provider")
        return _fail("unavailable")
    response = RedirectResponse(url, status_code=303)
    # Lax, because the browser must send it when the provider redirects back.
    response.set_cookie(FLOW_COOKIE, jwt.encode(flow, settings.SECRET_KEY, algorithm="HS256"), httponly=True,
                        secure=settings.cookie_secure, samesite="lax", max_age=600, path=FLOW_PATH)
    return response


@router.get("/callback")
async def callback(request: Request, db: DB, code: str = "", state: str = ""):
    _require_sso()
    try:
        flow = jwt.decode(request.cookies.get(FLOW_COOKIE, ""), settings.SECRET_KEY, algorithms=["HS256"],
                          options={"require": ["exp", "state", "nonce", "verifier"]})
    except jwt.PyJWTError:
        return _fail("expired")
    if not code or not secrets.compare_digest(flow["state"].encode(), state.encode()):
        return _fail("expired")
    try:
        subject, email = await oidc.identity(code, flow["verifier"], flow["nonce"])
    except oidc.SSOError as error:
        logger.warning("Single sign-on refused: %s", error)
        return _fail("refused")
    user = (await db.execute(select(User).where(User.sso_subject == subject))).scalar_one_or_none()
    if user is None:
        user = (await db.execute(select(User).where(User.email == email))).scalar_one_or_none()
        # Once linked, a different provider account with the same address is not accepted.
        if user and user.sso_subject:
            return _fail("refused")
    membership = user and (await db.execute(select(Membership).where(Membership.user_id == user.id)
                                            .order_by(Membership.created_at))).scalars().first()
    if not membership:
        return _fail("unknown")  # accounts are by invitation only
    if not user.sso_subject:
        await bind_tenant(db, membership.tenant_id, user.id)
        user.sso_subject = subject
        await db.commit()
    response = RedirectResponse("/dashboard", status_code=303)
    start_session(response, user, membership.tenant_id, sso=True)
    response.delete_cookie(FLOW_COOKIE, path=FLOW_PATH)
    return response
