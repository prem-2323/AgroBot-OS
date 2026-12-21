"""Optional local operator PIN authentication."""
import secrets
from typing import Optional, Set
from fastapi import Header, HTTPException, status

from config import settings


class AuthManager:
    def __init__(self) -> None:
        self._active_tokens: Set[str] = set()

    def login(self, pin: str) -> str:
        if not secrets.compare_digest(pin, settings.operator_pin):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid operator PIN",
            )
        token = secrets.token_urlsafe(24)
        self._active_tokens.add(token)
        return token

    def verify(self, authorization: Optional[str]) -> None:
        if not settings.auth_enabled:
            return
        if not authorization or not authorization.startswith("Bearer "):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Operator authentication required",
            )
        token = authorization.removeprefix("Bearer ").strip()
        if token not in self._active_tokens:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or expired session token",
            )


auth_manager = AuthManager()


def require_operator(authorization: Optional[str] = Header(default=None)) -> None:
    auth_manager.verify(authorization)
