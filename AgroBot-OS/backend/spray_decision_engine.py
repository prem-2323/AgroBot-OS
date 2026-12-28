"""Automatic & manual side-specific spray decision engine for LEFT / RIGHT / BOTH pumps."""
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import threading
import time
from typing import Any, Dict, Optional

from arduino_uno_controller import ArduinoUnoController
from config import settings
from database import Database
from dual_detection_manager import DualDetectionManager
from safety_manager import SafetyManager


VALID_DECISIONS = ("NONE", "LEFT", "RIGHT", "BOTH", "UNCERTAIN")


@dataclass
class SidePumpState:
    side: str
    active: bool = False
    led_on: bool = False
    started_at: float = 0.0
    duration_sec: float = 0.0
    cooldown_until: float = 0.0
    last_spray_iso: Optional[str] = None
    last_inspection_id: Optional[int] = None
    last_sprayed_episode_id: Optional[int] = None
    last_condition: Optional[str] = None
    trigger_count: int = 0
    triggered_by_auto: bool = False


class SprayDecisionEngine:
    """Evaluates left/right maize detections and drives independent pumps & LEDs safely."""

    def __init__(
        self,
        arduino: ArduinoUnoController,
        safety: SafetyManager,
        detections: DualDetectionManager,
        db: Database,
    ) -> None:
        self._arduino = arduino
        self._safety = safety
        self._detections = detections
        self._db = db

        self._lock = threading.RLock()
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None

        self.auto_mode_enabled: bool = False
        self.live_detection_enabled: bool = True
        self.decision: str = "NONE"
        self.decision_reason: str = "Idle"
        self.pulse_duration_sec: float = settings.spray_pulse_duration_sec
        self.cooldown_sec: float = settings.spray_cooldown_sec
        self.last_event_summary: Optional[str] = None

        self._pumps: Dict[str, SidePumpState] = {
            "left": SidePumpState(side="left"),
            "right": SidePumpState(side="right"),
        }

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._loop, name="spray-decision-engine", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        self.set_auto_mode(False, confirmed=True)
        self.stop_all_sprays(reason="Engine shutdown")
        if self._thread:
            self._thread.join(timeout=1.5)

    def set_auto_mode(self, enabled: bool, confirmed: bool = False) -> Dict[str, Any]:
        if enabled and not confirmed:
            raise ValueError("Automatic spraying requires explicit operator confirmation")
        if enabled and not self._safety.is_movement_allowed():
            raise RuntimeError("Cannot enable automatic spraying while E-STOP is latched")
        if enabled and not settings.simulation_mode and not self._arduino.get_status()["connected"]:
            raise RuntimeError("Cannot enable automatic spraying while Arduino Uno is disconnected")
        with self._lock:
            self.auto_mode_enabled = bool(enabled)
            if not enabled:
                self.decision = "NONE"
                self.decision_reason = "Automatic mode disabled"
                self._stop_side_locked("left", reason="Auto mode disabled")
                self._stop_side_locked("right", reason="Auto mode disabled")
                self._sync_leds_locked(False, False)
            else:
                self.decision_reason = "Automatic dual-camera monitoring active"
        self._db.add_event("INFO", "spray", f"Automatic dual-spray mode {'ENABLED' if enabled else 'DISABLED'}")
        return self.get_status()

    def configure(self, pulse_duration_sec: Optional[float] = None, cooldown_sec: Optional[float] = None) -> None:
        with self._lock:
            if pulse_duration_sec is not None:
                self.pulse_duration_sec = max(0.5, min(settings.pump_max_duration_sec, float(pulse_duration_sec)))
            if cooldown_sec is not None:
                self.cooldown_sec = max(0.5, min(30.0, float(cooldown_sec)))

    @staticmethod
    def evaluate_decision(left_st: Dict[str, Any], right_st: Dict[str, Any]) -> tuple[str, str]:
        """Pure side decision logic:
        - LEFT DISEASE + RIGHT HEALTHY -> LEFT
        - LEFT HEALTHY + RIGHT DISEASE -> RIGHT
        - BOTH DISEASED -> BOTH
        - BOTH HEALTHY -> NONE
        - UNCERTAIN / CAMERA FAILURE -> do not spray affected side; UNCERTAIN if neither confirmed
        """
        l_ok = bool(left_st.get("camera_healthy"))
        r_ok = bool(right_st.get("camera_healthy"))
        l_confirmed = l_ok and bool(left_st.get("stable_disease_confirmed"))
        r_confirmed = r_ok and bool(right_st.get("stable_disease_confirmed"))

        if l_confirmed and r_confirmed:
            return "BOTH", f"Confirmed disease on both sides ({left_st.get('condition')} / {right_st.get('condition')})"
        if l_confirmed:
            r_note = "right healthy" if right_st.get("status") == "healthy" else f"right {right_st.get('status')} (blocked)"
            return "LEFT", f"Left disease ({left_st.get('condition')}); {r_note}"
        if r_confirmed:
            l_note = "left healthy" if left_st.get("status") == "healthy" else f"left {left_st.get('status')} (blocked)"
            return "RIGHT", f"Right disease ({right_st.get('condition')}); {l_note}"

        if left_st.get("status") in ("uncertain", "camera_offline") or right_st.get("status") in ("uncertain", "camera_offline"):
            return "UNCERTAIN", f"Left={left_st.get('status')}, Right={right_st.get('status')} — spraying withheld"

        return "NONE", "No confirmed disease on either side"

    def _send_verified_or_raise(self, cmd: str) -> None:
        if settings.simulation_mode:
            self._arduino.send_command(cmd)
            return
        if not self._arduino.send_command_verified(cmd, timeout=0.6):
            raise RuntimeError(f"Arduino Uno did not acknowledge command: {cmd}")

    def _sync_leds_locked(self, left_on: bool, right_on: bool) -> None:
        if self._pumps["left"].led_on != left_on:
            self._pumps["left"].led_on = left_on
            self._arduino.send_light_left(left_on)
        if self._pumps["right"].led_on != right_on:
            self._pumps["right"].led_on = right_on
            self._arduino.send_light_right(right_on)

    def _activate_side_locked(
        self,
        side: str,
        duration_sec: float,
        action_label: str,
        inspection_id: Optional[int] = None,
        condition: Optional[str] = None,
        bypass_cooldown: bool = False,
        is_auto: bool = False,
        episode_id: Optional[int] = None,
    ) -> bool:
        now = time.monotonic()
        p = self._pumps[side]
        if not self._safety.is_movement_allowed():
            raise RuntimeError("Spray blocked: E-STOP is latched")
        if not settings.simulation_mode and not self._arduino.get_status()["connected"]:
            raise RuntimeError("Spray blocked: Arduino Uno is disconnected")
        if p.active:
            return False
        if not bypass_cooldown:
            if now < p.cooldown_until:
                return False
            if episode_id is None or episode_id <= 0 or p.last_sprayed_episode_id == episode_id:
                return False

        dur = max(0.5, min(5.0, settings.pump_max_duration_sec, float(duration_sec)))
        cmd = "PUMP_LEFT:1" if side == "left" else "PUMP_RIGHT:1"
        self._send_verified_or_raise(cmd)
        if side == "left":
            self._arduino.send_light_left(True)
        else:
            self._arduino.send_light_right(True)

        p.active = True
        p.led_on = True
        p.started_at = now
        p.duration_sec = dur
        p.last_spray_iso = datetime.now(timezone.utc).isoformat()
        p.last_inspection_id = inspection_id
        if is_auto and episode_id is not None:
            p.last_sprayed_episode_id = episode_id
        p.last_condition = condition
        p.trigger_count += 1
        p.triggered_by_auto = is_auto
        self.last_event_summary = f"{action_label} ({side.upper()} for {dur:.1f}s)"
        self._db.add_spray_event(
            settings.simulation_mode,
            action_label,
            dur,
            inspection_id,
            notes=condition or "",
            side=side,
        )
        self._db.add_event(
            "INFO",
            "spray",
            f"{'Simulated' if settings.simulation_mode else 'Hardware'} {side.upper()} spray ON ({dur:.1f}s)",
        )
        return True

    def _stop_side_locked(self, side: str, reason: str = "Completed") -> bool:
        p = self._pumps[side]
        was_active = p.active
        if was_active:
            now = time.monotonic()
            p.active = False
            p.cooldown_until = now + self.cooldown_sec
            cmd = "PUMP_LEFT:0" if side == "left" else "PUMP_RIGHT:0"
            self._arduino.send_command(cmd)
            if side == "left":
                self._arduino.send_light_left(False)
            else:
                self._arduino.send_light_right(False)
            p.led_on = False
            self._db.add_spray_event(
                settings.simulation_mode,
                f"stop_{side}",
                notes=reason,
                side=side,
            )
            self._db.add_event("INFO", "spray", f"{side.upper()} spray OFF: {reason}")
        return was_active

    def manual_spray(self, side: str, duration_sec: Optional[float] = None) -> Dict[str, Any]:
        s = side.lower().strip()
        if s not in ("left", "right", "both"):
            raise ValueError("Spray side must be 'left', 'right', or 'both'")
        dur = self.pulse_duration_sec if duration_sec is None else float(duration_sec)
        dur = max(0.5, min(5.0, settings.pump_max_duration_sec, dur))

        with self._lock:
            if self.auto_mode_enabled:
                raise RuntimeError("Disable automatic spraying before manual pump control")
            if s == "both":
                if not self._safety.is_movement_allowed():
                    raise RuntimeError("Spray blocked: E-STOP is latched")
                if not settings.simulation_mode and not self._arduino.get_status()["connected"]:
                    raise RuntimeError("Spray blocked: Arduino Uno is disconnected")
                self._send_verified_or_raise("PUMP_SIDE:BOTH")
                now = time.monotonic()
                iso = datetime.now(timezone.utc).isoformat()
                for side_key in ("left", "right"):
                    p = self._pumps[side_key]
                    p.active = True
                    p.led_on = True
                    p.started_at = now
                    p.duration_sec = dur
                    p.last_spray_iso = iso
                    p.trigger_count += 1
                    p.triggered_by_auto = False
                self._arduino.send_light_left(True)
                self._arduino.send_light_right(True)
                self.last_event_summary = f"manual_spray_both ({dur:.1f}s)"
                self._db.add_spray_event(settings.simulation_mode, "manual_spray_both", dur, side="both")
                self._db.add_event("INFO", "spray", f"Manual BOTH spray ON ({dur:.1f}s)")
            else:
                self._activate_side_locked(
                    s,
                    dur,
                    f"manual_spray_{s}",
                    bypass_cooldown=True,
                )
            return self.get_status()

    def stop_all_sprays(self, reason: str = "Operator stop") -> Dict[str, Any]:
        with self._lock:
            l_was = self._pumps["left"].active
            r_was = self._pumps["right"].active
            if l_was or r_was:
                self._arduino.send_pump_side("OFF")
                self._arduino.send_light_off()
            now = time.monotonic()
            for side_key in ("left", "right"):
                p = self._pumps[side_key]
                if p.active:
                    p.cooldown_until = now + self.cooldown_sec
                p.active = False
                p.led_on = False
            if l_was or r_was:
                self._db.add_spray_event(settings.simulation_mode, "manual_stop_all", notes=reason, side="both")
                self._db.add_event("INFO", "spray", f"All sprays stopped: {reason}")
            return self.get_status()

    def step_once(self) -> Dict[str, Any]:
        """Single deterministic evaluation & safety enforcement step (also callable from unit tests)."""
        now = time.monotonic()

        # 1. Always enforce E-STOP, Arduino disconnect, camera offline, and max duration
        with self._lock:
            estop = not self._safety.is_movement_allowed()
            arduino_st = self._arduino.get_status()
            arduino_ok = settings.simulation_mode or arduino_st["connected"]
            if estop or not arduino_ok:
                reason = "E-STOP latched" if estop else "Arduino link lost"
                self._stop_side_locked("left", reason=reason)
                self._stop_side_locked("right", reason=reason)
                if estop:
                    self.auto_mode_enabled = False
                self.decision = "NONE"
                self.decision_reason = reason
                return self.get_status()

            for side_key in ("left", "right"):
                p = self._pumps[side_key]
                hw_pump_key = "left_pump_on" if side_key == "left" else "right_pump_on"
                if p.active and (now - p.started_at) >= p.duration_sec:
                    self._stop_side_locked(side_key, reason="Pulse duration reached")
                elif p.active and not settings.simulation_mode and (now - p.started_at) >= 0.2 and not arduino_st.get(hw_pump_key, False):
                    p.active = False
                    p.led_on = False
                    p.cooldown_until = now + self.cooldown_sec
                    self._arduino.send_light_left(False) if side_key == "left" else self._arduino.send_light_right(False)
                    self._db.add_spray_event(settings.simulation_mode, f"hw_timeout_{side_key}", notes="Arduino pump off", side=side_key)
                elif p.active and p.triggered_by_auto:
                    cam_st = self._detections.get_side_status(side_key)
                    if not cam_st["camera_healthy"]:
                        self._stop_side_locked(side_key, reason=f"{side_key.upper()} camera became unavailable")

            auto_on = self.auto_mode_enabled
            live_detect = self.live_detection_enabled
            pulse_dur = self.pulse_duration_sec

        if not auto_on:
            if live_detect:
                for side_key in ("left", "right"):
                    ch = self._detections._cameras.get_channel(side_key)
                    frame, age_ms, _seq = ch.get_latest_frame_with_seq()
                    if frame is not None and age_ms <= settings.camera_stale_ms:
                        self._detections.inspect_side(side_key, save_capture=False, require_fresh_frame=True)
                with self._lock:
                    if not self.auto_mode_enabled:
                        self.decision = "NONE"
                        self.decision_reason = "Live AI monitoring active · enable Automatic Mode to spray"
            return self.get_status()

        # 2. Evaluate fresh left/right camera detections (never falsely confirm repeated frozen frames)
        det = self._detections.inspect_both(save_capture=False, require_fresh_frame=True)
        left_st = det["left"]
        right_st = det["right"]
        decision, reason = self.evaluate_decision(left_st, right_st)

        with self._lock:
            self.decision = decision
            self.decision_reason = reason

            # Stop pump immediately if its side is no longer confirmed diseased or camera went offline
            if decision not in ("LEFT", "BOTH") and self._pumps["left"].active:
                self._stop_side_locked("left", reason="Left detection cleared or unavailable")
            if decision not in ("RIGHT", "BOTH") and self._pumps["right"].active:
                self._stop_side_locked("right", reason="Right detection cleared or unavailable")

            # Activate target side(s) respecting cooldown & detection-episode duplicate prevention
            if decision == "LEFT":
                try:
                    self._activate_side_locked(
                        "left",
                        pulse_dur,
                        "auto_spray_left",
                        inspection_id=left_st.get("inspection_id"),
                        condition=left_st.get("condition"),
                        is_auto=True,
                        episode_id=left_st.get("episode_id"),
                    )
                except RuntimeError as exc:
                    self.decision_reason = str(exc)
            elif decision == "RIGHT":
                try:
                    self._activate_side_locked(
                        "right",
                        pulse_dur,
                        "auto_spray_right",
                        inspection_id=right_st.get("inspection_id"),
                        condition=right_st.get("condition"),
                        is_auto=True,
                        episode_id=right_st.get("episode_id"),
                    )
                except RuntimeError as exc:
                    self.decision_reason = str(exc)
            elif decision == "BOTH":
                l_id = left_st.get("inspection_id")
                r_id = right_st.get("inspection_id")
                l_ep = left_st.get("episode_id")
                r_ep = right_st.get("episode_id")
                now_t = time.monotonic()
                l_ready = (
                    not self._pumps["left"].active
                    and now_t >= self._pumps["left"].cooldown_until
                    and bool(l_ep)
                    and self._pumps["left"].last_sprayed_episode_id != l_ep
                )
                r_ready = (
                    not self._pumps["right"].active
                    and now_t >= self._pumps["right"].cooldown_until
                    and bool(r_ep)
                    and self._pumps["right"].last_sprayed_episode_id != r_ep
                )
                if l_ready and r_ready:
                    try:
                        self._send_verified_or_raise("PUMP_SIDE:BOTH")
                        self._arduino.send_light_left(True)
                        self._arduino.send_light_right(True)
                        iso = datetime.now(timezone.utc).isoformat()
                        for sk, st_obj in (("left", left_st), ("right", right_st)):
                            p = self._pumps[sk]
                            p.active = True
                            p.led_on = True
                            p.started_at = now_t
                            p.duration_sec = pulse_dur
                            p.last_spray_iso = iso
                            p.last_inspection_id = st_obj.get("inspection_id")
                            p.last_sprayed_episode_id = st_obj.get("episode_id")
                            p.last_condition = st_obj.get("condition")
                            p.trigger_count += 1
                            p.triggered_by_auto = True
                        self.last_event_summary = f"auto_spray_both ({pulse_dur:.1f}s)"
                        self._db.add_spray_event(
                            settings.simulation_mode,
                            "auto_spray_both",
                            pulse_dur,
                            notes=f"{left_st.get('condition')} / {right_st.get('condition')}",
                            side="both",
                        )
                    except RuntimeError as exc:
                        self.decision_reason = str(exc)
                else:
                    if l_ready:
                        self._activate_side_locked("left", pulse_dur, "auto_spray_left", l_id, left_st.get("condition"), is_auto=True, episode_id=l_ep)
                    if r_ready:
                        self._activate_side_locked("right", pulse_dur, "auto_spray_right", r_id, right_st.get("condition"), is_auto=True, episode_id=r_ep)

        return self.get_status()

    def _loop(self) -> None:
        while not self._stop_event.is_set():
            try:
                self.step_once()
            except Exception as exc:
                self._db.add_event("ERROR", "spray", f"Decision engine loop error: {exc}")
            time.sleep(max(0.1, settings.auto_spray_interval_sec))

    def get_status(self) -> Dict[str, Any]:
        now = time.monotonic()
        with self._lock:
            def _side_dict(s: str) -> Dict[str, Any]:
                p = self._pumps[s]
                d = asdict(p)
                d["remaining_sec"] = round(max(0.0, p.duration_sec - (now - p.started_at)), 1) if p.active else 0.0
                d["cooldown_remaining_sec"] = round(max(0.0, p.cooldown_until - now), 1) if not p.active and now < p.cooldown_until else 0.0
                return d

            left_d = _side_dict("left")
            right_d = _side_dict("right")
            return {
                "auto_mode_enabled": self.auto_mode_enabled,
                "decision": self.decision,
                "decision_reason": self.decision_reason,
                "pulse_duration_sec": self.pulse_duration_sec,
                "cooldown_sec": self.cooldown_sec,
                "max_duration_sec": settings.pump_max_duration_sec,
                "simulation": settings.simulation_mode,
                "any_active": left_d["active"] or right_d["active"],
                "last_event_summary": self.last_event_summary,
                "left": left_d,
                "right": right_d,
            }
