"""Single sign-on with any OpenID Connect provider (Google, Microsoft Entra, Okta and others)."""

import asyncio
import base64
import hashlib
import secrets
from urllib.parse import urlencode

import httpx
import jwt

from .config import settings


class SSOError(Exception):
    pass


def redirect_uri() -> str:
    return f"{settings.APP_URL.rstrip('/')}/api/v1/auth/sso/callback"


async def _discover() -> dict:
    async with httpx.AsyncClient(timeout=10) as client:
        response = await client.get(f"{settings.OIDC_ISSUER.rstrip('/')}/.well-known/openid-configuration")
        response.raise_for_status()
        return response.json()


async def authorization_url(state: str, nonce: str, verifier: str) -> str:
    discovery = await _discover()
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    return discovery["authorization_endpoint"] + "?" + urlencode({
        "response_type": "code", "client_id": settings.OIDC_CLIENT_ID, "redirect_uri": redirect_uri(),
        "scope": "openid email profile", "state": state, "nonce": nonce,
        "code_challenge": challenge, "code_challenge_method": "S256"})


async def _signing_key(jwks_uri: str, token: str):
    return (await asyncio.to_thread(jwt.PyJWKClient(jwks_uri, timeout=10).get_signing_key_from_jwt, token)).key


async def identity(code: str, verifier: str, nonce: str) -> tuple[str, str]:
    """(subject, verified email) from a validated ID token."""
    try:
        discovery = await _discover()
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.post(discovery["token_endpoint"], data={
                "grant_type": "authorization_code", "code": code, "redirect_uri": redirect_uri(),
                "client_id": settings.OIDC_CLIENT_ID, "client_secret": settings.OIDC_CLIENT_SECRET,
                "code_verifier": verifier})
            response.raise_for_status()
            token = response.json()["id_token"]
        claims = jwt.decode(
            token, await _signing_key(discovery["jwks_uri"], token), algorithms=["RS256", "ES256"],
            audience=settings.OIDC_CLIENT_ID, issuer=discovery["issuer"],
            options={"require": ["exp", "iss", "aud", "sub"]})
    except (httpx.HTTPError, jwt.PyJWTError, KeyError, ValueError) as error:
        raise SSOError("The provider's answer could not be verified") from error
    if not secrets.compare_digest(str(claims.get("nonce", "")), nonce):
        raise SSOError("The sign-in does not match this browser")
    email = str(claims.get("email", "")).lower()
    # An unverified address could belong to anyone.
    verified = claims.get("email_verified")
    trusted = settings.OIDC_TRUST_EMAIL and verified is None
    if not email or not (trusted or verified in (True, "true")):
        raise SSOError("The provider did not confirm this email address")
    return f"{claims['iss']}|{claims['sub']}", email
