"""Supervised timed route executor (no wheel encoders or IMU)."""
import threading
import time
from typing import Any, Dict, List, Optional

from config import settings
from database import Database
from motor_control import MotorController
from safety_manager import SafetyManager


class RouteExecutor:
    def __init__(self, motor: MotorController, safety: SafetyManager, db: Database) -> None:
        self._motor = motor
        self._safety = safety
        self._db = db

        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._pause_event = threading.Event()
        self._thread: Optional[threading.Thread] = None

        self.running: bool = False
        self.route_name: Optional[str] = None
        self.current_step_index: int = -1
        self.total_steps: int = 0
        self.step_remaining_sec: float = 0.0
        self.mission_id: Optional[int] = None

    def validate_steps(self, steps: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        if not steps:
            raise ValueError("Route must contain at least one movement step")
        validated = []
        total_dur = 0.0
        for idx, step in enumerate(steps):
            direction = str(step.get("direction", "stop")).lower().strip()
            speed = int(step.get("speed", settings.default_motor_speed))
            duration = float(step.get("duration", 1.0))

            if duration <= 0 or duration > settings.max_route_step_sec:
                raise ValueError(f"Step {idx + 1} duration must be in (0, {settings.max_route_step_sec}] seconds")
            if speed < 0 or speed > 100:
                raise ValueError(f"Step {idx + 1} speed must be 0..100%")

            # Validate direction
            self._motor.direction_to_speeds(direction, speed)
            clamped_speed = min(speed, settings.max_motor_speed)
            total_dur += duration
            validated.append({
                "direction": direction,
                "speed": clamped_speed,
                "duration": round(duration, 2),
            })

        if total_dur > settings.max_mission_duration_sec:
            raise ValueError(f"Total route duration {total_dur:.1f}s exceeds max {settings.max_mission_duration_sec}s")
        return validated

    def start_route(self, name: str, steps: List[Dict[str, Any]]) -> None:
        if not self._safety.is_movement_allowed():
            raise RuntimeError("Cannot start route while E-STOP is latched")
        validated = self.validate_steps(steps)
        self.stop_route()

        self._stop_event.clear()
        self._pause_event.clear()
        with self._lock:
            self.running = True
            self.route_name = name
            self.current_step_index = 0
            self.total_steps = len(validated)
            self.mission_id = self._db.start_mission(name=name, mode="route", notes=f"{len(validated)} timed steps")

        self._db.add_event("INFO", "route", f"Started timed route '{name}' ({len(validated)} steps)")
        self._thread = threading.Thread(target=self._run_loop, args=(validated,), name="route-executor", daemon=True)
        self._thread.start()

    def stop_route(self, status_label: str = "stopped") -> None:
        self._stop_event.set()
        self._pause_event.clear()
        if self._thread and self._thread.is_alive() and threading.current_thread() != self._thread:
            self._thread.join(timeout=1.5)
        self._motor.stop()
        with self._lock:
            was_running = self.running
            mid = self.mission_id
            self.running = False
            self.current_step_index = -1
            self.step_remaining_sec = 0.0
            self.mission_id = None
        if was_running and mid is not None:
            self._db.finish_mission(mid, status_label, 0.0)

    def get_status(self) -> Dict[str, Any]:
        with self._lock:
            return {
                "running": self.running,
                "paused": self.running and self._pause_event.is_set(),
                "route_name": self.route_name,
                "current_step_index": self.current_step_index,
                "total_steps": self.total_steps,
                "step_remaining_sec": round(self.step_remaining_sec, 1),
            }

    def pause_route(self) -> None:
        with self._lock:
            if not self.running:
                raise RuntimeError("No active route")
            self._pause_event.set()
        self._motor.stop()
        self._db.add_event("INFO", "route", "Route paused")

    def resume_route(self) -> None:
        with self._lock:
            if not self.running or not self._safety.is_movement_allowed():
                raise RuntimeError("No safe route to resume")
            self._pause_event.clear()
        self._db.add_event("INFO", "route", "Route resumed")

    def _run_loop(self, steps: List[Dict[str, Any]]) -> None:
        mission_start = time.monotonic()
        final_status = "completed"
        try:
            for idx, step in enumerate(steps):
                if self._stop_event.is_set() or not self._safety.is_movement_allowed():
                    final_status = "estopped" if self._safety.estop_latched else "stopped"
                    break

                with self._lock:
                    self.current_step_index = idx
                    self.step_remaining_sec = step["duration"]

                remaining = step["duration"]
                previous = time.monotonic()
                self._db.add_event("INFO", "route", f"Step {idx + 1}: {step['direction']} ({remaining:.1f}s)")
                while remaining > 0:
                    if self._stop_event.is_set() or not self._safety.is_movement_allowed():
                        final_status = "estopped" if self._safety.estop_latched else "stopped"
                        break
                    if (time.monotonic() - mission_start) > settings.max_mission_duration_sec:
                        final_status = "timeout"
                        self._db.add_event("WARNING", "route", "Route mission timeout reached")
                        break

                    now = time.monotonic()
                    with self._lock:
                        paused = self._pause_event.is_set()
                        if not paused:
                            self._motor.move_direction(step["direction"], step["speed"], is_manual=False)
                            remaining = max(0.0, remaining - (now - previous))
                        self.step_remaining_sec = remaining
                    previous = now
                    time.sleep(0.1)

                if final_status != "completed":
                    break
        except Exception as exc:
            final_status = "failed"
            self._db.add_event("ERROR", "route", str(exc))
        finally:
            self._motor.stop()
            elapsed = round(time.monotonic() - mission_start, 2)
            with self._lock:
                mid = self.mission_id
                rname = self.route_name
                self.running = False
                self.current_step_index = -1
                self.step_remaining_sec = 0.0
                self.mission_id = None
            if mid is not None:
                self._db.finish_mission(mid, final_status, elapsed)
            self._db.add_event("INFO", "route", f"Route '{rname}' finished: {final_status} ({elapsed}s)")
