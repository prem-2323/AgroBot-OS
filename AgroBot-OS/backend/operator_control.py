"""A single operator lease with bounded command rate and dead-man heartbeat."""
import threading
import time
from collections import deque
from collections.abc import Iterator

from fastapi import Header, HTTPException

from auth import auth_manager
from config import settings


class OperatorLease:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.owner: str | None = None
        self.last_seen = 0.0
        self.commands: deque[float] = deque()
        self.motion_sequence = 0

    def heartbeat(self, client: str) -> None:
        if not client or len(client) > 100:
            raise HTTPException(400, "A valid operator client ID is required")
        with self._lock:
            if self.owner not in (None, client):
                raise HTTPException(409, "Another operator currently holds the controls")
            self.owner = client
            self.last_seen = time.monotonic()

    def command(self, client: str | None) -> None:
        if settings.simulation_mode and not client:
            return  # local scripted simulation clients
        with self._lock:
            now = time.monotonic()
            if not client or self.owner != client or now - self.last_seen > settings.operator_timeout_sec:
                raise HTTPException(409, "Acquire the operator connection before commanding the rover")
            while self.commands and now - self.commands[0] >= 1:
                self.commands.popleft()
            if len(self.commands) >= 30:
                raise HTTPException(429, "Control command rate exceeded")
            self.commands.append(now)

    def release(self, client: str | None = None, expired: bool = False) -> bool:
        with self._lock:
            if self.owner is None:
                return False
            if expired:
                if time.monotonic() - self.last_seen <= settings.operator_timeout_sec:
                    return False
            elif self.owner != client:
                return False
            self.owner = None
            self.last_seen = 0
            self.commands.clear()
            self.motion_sequence = 0
            return True

    def accept_motion(self, client: str | None, sequence: int | None) -> bool:
        if sequence is None:
            return True
        with self._lock:
            if self.owner != client or sequence <= self.motion_sequence:
                return False
            self.motion_sequence = sequence
            return True

    def status(self) -> dict:
        with self._lock:
            return {"active": self.owner is not None and time.monotonic() - self.last_seen <= settings.operator_timeout_sec,
                    "timeout_sec": settings.operator_timeout_sec}


lease = OperatorLease()
_control_lock = threading.Lock()


def require_control(authorization: str | None = Header(None),
                    x_agrobot_client: str | None = Header(None)) -> Iterator[None]:
    auth_manager.verify(authorization)
    # Regular operations are serialized to avoid concurrent mode changes.
    # Emergency and stop endpoints bypass this dependency.
    with _control_lock:
        lease.command(x_agrobot_client)
        yield
