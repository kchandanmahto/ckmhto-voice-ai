import math
import secrets
import threading
import time
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import HTTPException, Request, status
from pwdlib import PasswordHash

from app.config import ACCESS_TOKEN_MINUTES, JWT_AUDIENCE, JWT_ISSUER, get_jwt_secret

password_hasher = PasswordHash.recommended()
_DUMMY_PASSWORD_HASH = password_hasher.hash(secrets.token_urlsafe(32))


def hash_password(password: str) -> str:
    return password_hasher.hash(password)


def verify_password(password: str, password_hash: str | None) -> bool:
    if password_hash is None:
        password_hasher.verify(password, _DUMMY_PASSWORD_HASH)
        return False
    return password_hasher.verify(password, password_hash)


def create_access_token(user_id: str) -> tuple[str, int]:
    now = datetime.now(timezone.utc)
    expires_in = ACCESS_TOKEN_MINUTES * 60
    token = jwt.encode(
        {
            "sub": user_id,
            "iss": JWT_ISSUER,
            "aud": JWT_AUDIENCE,
            "iat": now,
            "exp": now + timedelta(seconds=expires_in),
            "jti": secrets.token_urlsafe(16),
        },
        get_jwt_secret(),
        algorithm="HS256",
    )
    return token, expires_in


def decode_access_token(token: str) -> str:
    claims = jwt.decode(
        token,
        get_jwt_secret(),
        algorithms=["HS256"],
        audience=JWT_AUDIENCE,
        issuer=JWT_ISSUER,
        options={"require": ["sub", "exp", "iat", "iss", "aud"]},
    )
    subject = claims.get("sub")
    if not isinstance(subject, str) or not subject:
        raise jwt.InvalidTokenError("Invalid token subject.")
    return subject


class InMemoryRateLimiter:
    """Per-process sliding window limiter; use a shared store when scaling out."""

    def __init__(self, max_clients: int = 10000) -> None:
        self._requests: dict[tuple[str, str], deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()
        self._max_clients = max_clients

    def reset(self) -> None:
        with self._lock:
            self._requests.clear()

    def enforce(self, request: Request, scope: str, limit: int, window_seconds: int) -> None:
        client = request.client.host if request.client else "unknown"
        key = (scope, client)
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            if key not in self._requests and len(self._requests) >= self._max_clients:
                stale_keys = [
                    stored_key
                    for stored_key, stored_times in self._requests.items()
                    if not stored_times or stored_times[-1] <= cutoff
                ]
                for stale_key in stale_keys:
                    del self._requests[stale_key]
                if len(self._requests) >= self._max_clients:
                    raise HTTPException(
                        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                        detail="Too many requests. Please try again later.",
                        headers={"Retry-After": str(window_seconds)},
                    )
            timestamps = self._requests[key]
            while timestamps and timestamps[0] <= cutoff:
                timestamps.popleft()
            if len(timestamps) >= limit:
                retry_after = max(1, math.ceil(window_seconds - (now - timestamps[0])))
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Too many requests. Please try again later.",
                    headers={"Retry-After": str(retry_after)},
                )
            timestamps.append(now)


rate_limiter = InMemoryRateLimiter()


def rate_limit(scope: str, limit: int, window_seconds: int):
    def dependency(request: Request) -> None:
        rate_limiter.enforce(request, scope, limit, window_seconds)

    return dependency
