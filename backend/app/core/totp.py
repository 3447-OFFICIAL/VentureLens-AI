"""Time-based one-time codes (RFC 6238), as used by authenticator apps."""

import base64
import hashlib
import hmac
import secrets
import struct
import time
from urllib.parse import quote

STEP_SECONDS = 30


def new_secret() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode().rstrip("=")


def code_at(secret: str, step: int) -> str:
    key = base64.b32decode(secret + "=" * (-len(secret) % 8))
    digest = hmac.new(key, struct.pack(">Q", step), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    value = struct.unpack(">I", digest[offset:offset + 4])[0] & 0x7FFFFFFF
    return f"{value % 1_000_000:06d}"


def current_step() -> int:
    return int(time.time()) // STEP_SECONDS


def matching_step(secret: str, code: str, after: int) -> int | None:
    """The time step the code belongs to, allowing one step of clock drift. Steps up to
    `after` are refused so that a code cannot be used twice."""
    now = current_step()
    for step in (now - 1, now, now + 1):
        if step > after and hmac.compare_digest(code_at(secret, step).encode(), code.encode()):
            return step
    return None


def otpauth_uri(secret: str, account: str) -> str:
    return f"otpauth://totp/VentureLens:{quote(account)}?secret={secret}&issuer=VentureLens"
