"""Centralized safety manager for AgroBot OS V1."""
import threading
import time
from typing import Callable, Optional

from config import settings
from database import Database


class SafetyManager:
    def __init__(
        self,
        db: Database,
        on_emergency_stop: Optional[Callable[[], None]] = None,
        on_pump_off: Optional[Callable[[], None]] = None,
        on_motors_stop: Optional[Callable[[], None]] = None,
    ) -> None:
        self._db = db
        self._lock = threading.Lock()
        self._on_emergency_stop = on_emergency_stop
        self._on_pump_off = on_pump_off
        self._on_motors_stop = on_motors_stop

        self.estop_latched: bool = False
        self.estop_generation: int = 0
        self.estop_reason: Optional[str] = None
        self.last_manual_cmd_at: float = 0.0
        self.pump_started_at: Optional[float] = None
        self.manual_active: bool = False
        self._dual_pump_active_fn: Optional[Callable[[], bool]] = None

    def set_dual_pump_active_fn(self, fn: Callable[[], bool]) -> None:
        self._dual_pump_active_fn = fn

    def trigger_estop(self, reason: str = "Operator Emergency Stop") -> None:
        with self._lock:
            self.estop_latched = True
            self.estop_generation += 1
            self.estop_reason = reason
            self.manual_active = False
            self.pump_started_at = None
        if self._on_emergency_stop:
            self._on_emergency_stop()
        self._db.add_event("CRITICAL", "safety", f"E-STOP latched: {reason}")

    def reset_estop(self, expected_generation: Optional[int] = None) -> bool:
        """Clear E-STOP latch without resuming any prior movement."""
        with self._lock:
            if expected_generation is not None and expected_generation != self.estop_generation:
                return False
            self.estop_latched = False
            self.estop_reason = None
            self.manual_active = False
        self._db.add_event("WARNING", "safety", "E-STOP reset (robot remains stationary)")
        return True

    def is_movement_allowed(self) -> bool:
        with self._lock:
            return not self.estop_latched

    def is_any_pump_active(self) -> bool:
        with self._lock:
            legacy = self.pump_started_at is not None
        dual = bool(self._dual_pump_active_fn and self._dual_pump_active_fn())
        return legacy or dual

    def is_motor_allowed(self) -> bool:
        with self._lock:
            if self.estop_latched:
                return False
            legacy = self.pump_started_at is not None
        dual = bool(self._dual_pump_active_fn and self._dual_pump_active_fn())
        if (legacy or dual) and not settings.allow_move_while_spraying:
            return False
        return True

    def is_simultaneous_motor_allowed(self) -> bool:
        return self.is_motor_allowed()

    def clamp_speed(self, speed: int) -> int:
        limit = max(0, min(100, settings.max_motor_speed))
        return max(-limit, min(limit, int(speed)))

    def mark_manual_command(self) -> None:
        with self._lock:
            self.last_manual_cmd_at = time.monotonic()
            self.manual_active = True

    def clear_manual_command(self) -> None:
        with self._lock:
            self.manual_active = False

    def mark_pump_state(self, on: bool) -> None:
        with self._lock:
            self.pump_started_at = time.monotonic() if on else None

    def check_periodic_safety(self) -> None:
        """Enforce manual command expiry and pump max duration."""
        now = time.monotonic()
        stop_motors = False
        stop_pump = False

        with self._lock:
            if self.manual_active and (now - self.last_manual_cmd_at) * 1000.0 > settings.manual_cmd_timeout_ms:
                self.manual_active = False
                stop_motors = True

            if self.pump_started_at is not None and (now - self.pump_started_at) >= settings.pump_max_duration_sec:
                self.pump_started_at = None
                stop_pump = True

        if stop_motors and self._on_motors_stop:
            self._on_motors_stop()
        if stop_pump:
            self._db.add_event("WARNING", "safety", "Pump auto-shutoff: max duration reached")
            if self._on_pump_off:
                self._on_pump_off()
