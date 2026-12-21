"""Optional local operator PIN authentication."""
import secrets
import time
import threading
from typing import Optional, Set
from fastapi import Header, HTTPException, status

from config import settings


class AuthManager:
    def __init__(self) -> None:
        self._active_tokens: dict[str, float] = {}
        self._lock = threading.Lock()
        self._attempts: list[float] = []

    def login(self, pin: str) -> str:
        with self._lock:
            now = time.monotonic()
            self._attempts = [t for t in self._attempts if now - t < 60]
            if len(self._attempts) >= 10:
                raise HTTPException(status_code=429, detail="Too many login attempts")
            self._attempts.append(now)
        if not settings.operator_pin or not secrets.compare_digest(pin, settings.operator_pin):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid operator PIN",
            )
        token = secrets.token_urlsafe(24)
        with self._lock:
            self._active_tokens[token] = time.monotonic() + 8 * 3600
        return token

    def verify(self, authorization: Optional[str]) -> None:
        if not settings.requires_auth:
            return
        if not authorization or not authorization.startswith("Bearer "):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Operator authentication required",
            )
        token = authorization.removeprefix("Bearer ").strip()
        with self._lock:
            valid = self._active_tokens.get(token, 0) > time.monotonic()
        if not valid:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or expired session token",
            )


auth_manager = AuthManager()


def require_operator(authorization: Optional[str] = Header(default=None)) -> None:
    auth_manager.verify(authorization)
