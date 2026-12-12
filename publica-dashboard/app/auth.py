"""Authentication, scrypt passwords, signed session cookies, and IP rate limiting."""

from __future__ import annotations

from collections import deque
import hashlib
import hmac
from pathlib import Path
import secrets
import time
from fastapi import Depends, HTTPException, Request, status

from .config import Settings, get_settings

SESSION_COOKIE_NAME = "publica_session"
SESSION_TTL_SECONDS = 7 * 24 * 3600


def hash_password(plain_password: str, salt_hex: str | None = None) -> str:
    """Hash a password with scrypt using format scrypt:<salt_hex>:<hash_hex>."""
    salt = bytes.fromhex(salt_hex) if salt_hex else secrets.token_bytes(16)
    derived = hashlib.scrypt(
        plain_password.encode("utf-8"),
        salt=salt,
        n=16384,
        r=8,
        p=1,
        dklen=32,
    )
    return f"scrypt:{salt.hex()}:{derived.hex()}"


def verify_password(plain_password: str, stored_hash: str) -> bool:
    """Verify a password against a stored scrypt:<salt>:<hash> digest in constant time."""
    if not stored_hash or not stored_hash.startswith("scrypt:"):
        return False
    parts = stored_hash.split(":")
    if len(parts) != 3:
        return False
    _, salt_hex, expected_hex = parts
    try:
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(expected_hex)
    except ValueError:
        return False
    derived = hashlib.scrypt(
        plain_password.encode("utf-8"),
        salt=salt,
        n=16384,
        r=8,
        p=1,
        dklen=len(expected),
    )
    return hmac.compare_digest(derived, expected)


def get_effective_password_hash(db_path: Path, settings: Settings) -> str:
    """Return password hash from DB app_settings override if set, falling back to env hash."""
    from . import db

    try:
        app_cfg = db.get_app_settings(db_path)
        override = str(app_cfg.get("admin_password_hash") or "").strip()
        if override.startswith("scrypt:"):
            return override
    except Exception:
        pass
    return settings.admin_password_hash


def create_session_token(secret: str, ttl_seconds: int = SESSION_TTL_SECONDS) -> str:
    """Issue a signed session cookie value: <exp_epoch>.<nonce>.<sig_hex>."""
    exp = int(time.time()) + ttl_seconds
    nonce = secrets.token_hex(12)
    payload = f"{exp}.{nonce}"
    sig = hmac.new(secret.encode("utf-8"), payload.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{payload}.{sig}"


def verify_session_token(token: str | None, secret: str) -> bool:
    """Verify HMAC signature and expiration of a session cookie value."""
    if not token or not secret:
        return False
    parts = token.split(".")
    if len(parts) != 3:
        return False
    exp_str, nonce, sig = parts
    if not exp_str.isdigit() or not nonce:
        return False
    if int(exp_str) < int(time.time()):
        return False
    payload = f"{exp_str}.{nonce}"
    expected_sig = hmac.new(secret.encode("utf-8"), payload.encode("utf-8"), hashlib.sha256).hexdigest()
    return hmac.compare_digest(sig, expected_sig)


class LoginRateLimiter:
    """In-memory sliding-window rate limiter against brute-force logins."""

    def __init__(self, max_attempts: int = 5, window_sec: int = 300) -> None:
        self.max_attempts = max_attempts
        self.window_sec = window_sec
        self._attempts: dict[str, deque[float]] = {}

    def _prune(self, ip: str, now: float) -> deque[float]:
        dq = self._attempts.setdefault(ip, deque())
        cutoff = now - self.window_sec
        while dq and dq[0] < cutoff:
            dq.popleft()
        return dq

    def is_blocked(self, ip: str) -> bool:
        dq = self._prune(ip, time.time())
        return len(dq) >= self.max_attempts

    def record_failure(self, ip: str) -> int:
        now = time.time()
        dq = self._prune(ip, now)
        dq.append(now)
        return len(dq)

    def clear(self, ip: str) -> None:
        self._attempts.pop(ip, None)


login_limiter = LoginRateLimiter(max_attempts=5, window_sec=300)


def get_client_ip(request: Request) -> str:
    """Extract client IP honoring Cloudflare CF-Connecting-IP and X-Forwarded-For."""
    cf_ip = request.headers.get("cf-connecting-ip", "").strip()
    if cf_ip:
        return cf_ip
    xff = request.headers.get("x-forwarded-for", "").strip()
    if xff:
        return xff.split(",")[0].strip()
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


def require_auth(
    request: Request,
    settings: Settings = Depends(get_settings),
) -> str:
    """Authorize requests authenticated via valid session cookie or X-API-Key header."""
    api_key_hdr = request.headers.get("x-api-key", "").strip()
    if api_key_hdr and settings.api_key and hmac.compare_digest(api_key_hdr, settings.api_key):
        return "api_key"

    cookie_val = request.cookies.get(SESSION_COOKIE_NAME)
    if verify_session_token(cookie_val, settings.session_secret):
        return "session"

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Autenticação necessária.",
    )
