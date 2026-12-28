"""Mode coordinator, vision-nav loop, and AI agriculture spray workflow."""
import threading
import time
from typing import Any, Dict, Optional

from camera_manager import CameraManager
from config import settings
from database import Database
from disease_detection import DiseaseDetector
from motor_control import MotorController
from route_executor import RouteExecutor
from safety_manager import SafetyManager
from serial_manager import SerialManager
from vision_navigation import VisionNavigator


VALID_MODES = ("manual", "route", "vision", "ai")


class MissionManager:
    def __init__(
        self,
        db: Database,
        serial_mgr: SerialManager,
        safety: SafetyManager,
        motor: MotorController,
        camera: CameraManager,
        vision: VisionNavigator,
        detector: DiseaseDetector,
        route_exec: RouteExecutor,
    ) -> None:
        self._db = db
        self._serial = serial_mgr
        self._safety = safety
        self._motor = motor
        self._camera = camera
        self._vision = vision
        self._detector = detector
        self._route_exec = route_exec

        self._lock = threading.Lock()
        self.mode: str = "manual"
        self.vision_active: bool = False
        self.last_vision_result: Dict[str, Any] = {
            "valid": False,
            "steering_error": 0.0,
            "confidence": 0.0,
            "recommended_action": "STOP",
            "reason": "Vision navigation idle",
        }
        self._latest_vision_overlay: Optional[bytes] = None
        self._stop_event = threading.Event()
        self._bg_thread: Optional[threading.Thread] = None
        self._pump_lock = threading.RLock()
        self._pump_active = False
        self._pump_generation = 0

        # Autonomous AI Leaf-Detect -> Wait -> Spray -> Move Patrol state
        self._patrol_stop = threading.Event()
        self._patrol_decision_event = threading.Event()
        self._patrol_decision: Optional[str] = None  # "spray" | "skip"
        self._patrol_thread: Optional[threading.Thread] = None
        self.ai_patrol: Dict[str, Any] = {
            "running": False,
            "phase": "idle",
            "cycle": 0,
            "max_cycles": 0,
            "auto_spray_water": False,
            "move_speed": 28,
            "move_duration_sec": 2.0,
            "spray_duration_sec": 2.0,
            "last_inspection": None,
            "message": "AI Patrol idle",
        }

    def start(self) -> None:
        self._stop_event.clear()
        self._bg_thread = threading.Thread(target=self._control_loop, name="mission-loop", daemon=True)
        self._bg_thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        self.stop_ai_patrol()
        self.set_vision_active(False)
        self._route_exec.stop_route()
        self._motor.stop()
        if self._bg_thread:
            self._bg_thread.join(timeout=1.5)

    def switch_mode(self, new_mode: str) -> str:
        m = new_mode.lower().strip()
        if m not in VALID_MODES:
            raise ValueError(f"Invalid mode '{new_mode}'. Must be one of {VALID_MODES}")

        # Safety: always stop motors, pump, route, patrol, and vision before switching modes
        self.stop_ai_patrol()
        self.set_vision_active(False)
        self._route_exec.stop_route()
        self._motor.stop()
        self.set_pump(False)

        with self._lock:
            self.mode = m

        if settings.simulation_mode:
            if m == "ai":
                self._camera.set_sim_scene("leaf")
            else:
                self._camera.set_sim_scene("rows")

        self._db.add_event("INFO", "mission", f"Switched operating mode to '{m}'")
        return m

    def set_vision_active(self, active: bool) -> bool:
        if active and not self._safety.is_motor_allowed():
            raise RuntimeError("Cannot start vision navigation while E-STOP or spray interlock is active")
        if active:
            self.stop_ai_patrol()
            self._route_exec.stop_route()
        with self._lock:
            self.vision_active = active
        if active:
            self._vision.reset_pid()
            self._db.add_event("INFO", "vision", "Started supervised camera crop-row navigation")
        else:
            self._motor.stop()
            self._db.add_event("INFO", "vision", "Stopped camera navigation")
        return active

    def set_pump(self, on: bool) -> bool:
        with self._pump_lock:
            if on and (not self._safety.is_movement_allowed() or
                       (not settings.simulation_mode and not self._serial.get_status()["connected"])):
                raise RuntimeError("Pump blocked by safety or communication state")
            if on and self._pump_active:
                raise RuntimeError("A spray cycle is already active")
            if self._pump_active == on:
                return on
            if not settings.simulation_mode:
                if on:
                    if not self._serial.send_command_verified("PUMP:1", timeout=0.6):
                        raise RuntimeError("Arduino Uno did not acknowledge PUMP:1")
                else:
                    self._serial.send_pump(False)
            self._pump_active = on
            self._pump_generation += 1
            self._safety.mark_pump_state(on)
            self._db.add_spray_event(settings.simulation_mode, "requested_on" if on else "requested_off")
            self._db.add_event("INFO", "relay", f"{'Simulated spray' if settings.simulation_mode else 'Pump command'} {'ON' if on else 'OFF'}")
        return on

    def get_spray_status(self) -> Dict[str, Any]:
        with self._pump_lock:
            return {"active": self._pump_active, "simulation": settings.simulation_mode,
                    "physical_output_enabled": not settings.simulation_mode}

    def timed_spray(self, seconds: float, inspection_id: Optional[int] = None) -> Dict[str, Any]:
        dur = max(0.5, min(5.0, settings.pump_max_duration_sec, float(seconds)))
        if self._route_exec.running or self.vision_active or self.ai_patrol.get("running"):
            raise RuntimeError("Stop the active mission before initiating manual spray")
        self._motor.stop()
        with self._pump_lock:
            self.set_pump(True)
            generation = self._pump_generation
            self._db.add_spray_event(settings.simulation_mode, "timed_request", dur, inspection_id)

        def turn_off() -> None:
            time.sleep(dur)
            with self._pump_lock:
                if self._pump_generation == generation:
                    self.set_pump(False)

        threading.Thread(target=turn_off, daemon=True).start()
        return {"inspection_id": inspection_id, "requested": True, "simulation": settings.simulation_mode,
                "duration_sec": dur}

    def set_light(self, on: bool) -> bool:
        if on and not self._safety.is_movement_allowed():
            raise RuntimeError("LED lights blocked while E-STOP is latched")
        if settings.simulation_mode:
            self._serial.send_light(on)
        else:
            if not self._serial.send_command_verified(f"LIGHT:{1 if on else 0}", timeout=0.6):
                raise RuntimeError("Arduino Uno did not acknowledge light command")
        self._db.add_event("INFO", "relay", f"LED lights turned {'ON' if on else 'OFF'}")
        return on

    def approve_spray(self, inspection_id: int, duration_sec: float = 2.0) -> Dict[str, Any]:
        row = self._db.get_inspection(inspection_id)
        if not row or row["status"] != "maize_leaf" or row["condition"] == "Healthy":
            raise ValueError("A confirmed non-healthy maize inspection is required")
        if not settings.simulation_mode and (row["simulation"] != 0 or row["source"] != "camera"):
            raise ValueError("Physical spray requires a local hardware camera inspection")
        return self.timed_spray(duration_sec, inspection_id)

    def get_vision_overlay_jpeg(self) -> Optional[bytes]:
        with self._lock:
            return self._latest_vision_overlay or self._camera.get_latest_jpeg()

    def get_ai_patrol_status(self) -> Dict[str, Any]:
        with self._lock:
            return dict(self.ai_patrol)

    def start_ai_patrol(
        self,
        move_duration_sec: float = 2.0,
        move_speed: int = 28,
        spray_duration_sec: float = 2.0,
        auto_spray_water: bool = False,
        max_cycles: int = 5,
    ) -> Dict[str, Any]:
        if not self._safety.is_movement_allowed():
            raise RuntimeError("Cannot start AI patrol while E-STOP is latched")
        self.stop_ai_patrol()
        self.set_vision_active(False)
        self._route_exec.stop_route()

        with self._lock:
            self.mode = "ai"
            self._camera.set_sim_scene("leaf")
            self.ai_patrol = {
                "running": True,
                "phase": "moving",
                "cycle": 0,
                "max_cycles": max(1, min(50, int(max_cycles))),
                "auto_spray_water": bool(auto_spray_water),
                "move_speed": max(10, min(settings.max_motor_speed, int(move_speed))),
                "move_duration_sec": max(0.5, min(15.0, float(move_duration_sec))),
                "spray_duration_sec": max(0.5, min(5.0, settings.pump_max_duration_sec, float(spray_duration_sec))),
                "last_inspection": None,
                "message": "Starting AI Leaf-Inspect & Spray Patrol",
            }

        self._patrol_stop.clear()
        self._patrol_decision_event.clear()
        self._patrol_decision = None
        self._patrol_thread = threading.Thread(target=self._ai_patrol_loop, name="ai-patrol", daemon=True)
        self._patrol_thread.start()
        self._db.add_event("INFO", "ai", "Started AI Leaf-Detect -> Wait -> Spray -> Move patrol")
        return self.get_ai_patrol_status()

    def stop_ai_patrol(self) -> None:
        self._patrol_stop.set()
        self._patrol_decision = "skip"
        self._patrol_decision_event.set()
        if self._patrol_thread and self._patrol_thread.is_alive() and threading.current_thread() != self._patrol_thread:
            self._patrol_thread.join(timeout=1.5)
        self._motor.stop()
        self.set_pump(False)
        with self._lock:
            if self.ai_patrol.get("running"):
                self.ai_patrol["running"] = False
                self.ai_patrol["phase"] = "stopped"
                self.ai_patrol["message"] = "AI Patrol stopped"

    def respond_ai_patrol(self, decision: str) -> Dict[str, Any]:
        dec = decision.lower().strip()
        if dec not in ("spray", "skip"):
            raise ValueError("Decision must be 'spray' or 'skip'")
        with self._lock:
            if not self.ai_patrol.get("running") or self.ai_patrol.get("phase") != "awaiting_spray_approval":
                raise RuntimeError("AI Patrol is not waiting for spray approval")
        self._patrol_decision = dec
        self._patrol_decision_event.set()
        return self.get_ai_patrol_status()

    def _sleep_interruptible(self, seconds: float) -> bool:
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if self._patrol_stop.is_set() or self._stop_event.is_set() or not self._safety.is_movement_allowed():
                return False
            time.sleep(0.1)
        return True

    def _ai_patrol_loop(self) -> None:
        cfg = self.get_ai_patrol_status()
        max_cycles = cfg["max_cycles"]
        move_dur = cfg["move_duration_sec"]
        move_spd = cfg["move_speed"]
        spray_dur = cfg["spray_duration_sec"]
        auto_spray = cfg["auto_spray_water"]
        mission_id = self._db.start_mission("AI Leaf-Spray Patrol", "ai", f"{max_cycles} cycles")
        t_start = time.monotonic()
        final_status = "completed"

        try:
            for cycle in range(1, max_cycles + 1):
                if time.monotonic() - t_start >= settings.max_mission_duration_sec:
                    final_status = "timeout"
                    break
                if self._patrol_stop.is_set() or not self._safety.is_movement_allowed():
                    final_status = "estopped" if self._safety.estop_latched else "stopped"
                    break

                # 1. WAIT & INSPECT LEAF
                self._motor.stop()
                with self._lock:
                    self.ai_patrol["cycle"] = cycle
                    self.ai_patrol["phase"] = "waiting_inspect"
                    self.ai_patrol["message"] = f"Cycle {cycle}/{max_cycles}: Stopped, inspecting leaf..."

                if not self._sleep_interruptible(0.8):
                    final_status = "stopped"
                    break

                frame, age_ms = self._camera.get_latest_frame()
                if frame is None or age_ms > settings.camera_stale_ms:
                    final_status = "camera_fault"
                    with self._lock:
                        self.ai_patrol["message"] = "Stopped: Camera frame unavailable or stale"
                    break

                result = self._detector.inspect_bgr_frame(frame, save_capture=True, notes=f"AI Patrol cycle {cycle}")
                with self._lock:
                    self.ai_patrol["last_inspection"] = result

                needs_spray = result.get("status") == "maize_leaf" and result.get("condition") != "Healthy"

                # 2. SPRAY IF DISEASED (wait for approval or auto-spray water)
                if needs_spray:
                    do_spray = auto_spray
                    if not auto_spray:
                        with self._lock:
                            self.ai_patrol["phase"] = "awaiting_spray_approval"
                            self.ai_patrol["message"] = (
                                f"Cycle {cycle}: Detected {result.get('condition')} — waiting for operator spray approval"
                            )
                        self._patrol_decision_event.clear()
                        approval_deadline = time.monotonic() + 60
                        while not self._patrol_decision_event.is_set() and time.monotonic() < approval_deadline:
                            if self._patrol_stop.is_set() or not self._safety.is_movement_allowed():
                                break
                            time.sleep(0.1)
                        if self._patrol_stop.is_set() or not self._safety.is_movement_allowed():
                            final_status = "estopped" if self._safety.estop_latched else "stopped"
                            break
                        if not self._patrol_decision_event.is_set():
                            final_status = "approval_timeout"
                            break
                        do_spray = self._patrol_decision_event.is_set() and self._patrol_decision == "spray"

                    if do_spray:
                        with self._lock:
                            self.ai_patrol["phase"] = "spraying"
                            self.ai_patrol["message"] = f"Cycle {cycle}: Spraying water for {spray_dur:.1f}s..."
                        self.set_pump(True)
                        self._db.add_spray_event(settings.simulation_mode, "patrol_request", spray_dur, result.get("inspection_id"))
                        ok = self._sleep_interruptible(spray_dur)
                        self.set_pump(False)
                        if not ok:
                            final_status = "stopped"
                            break
                        # Brief drip settle pause before moving
                        if not self._sleep_interruptible(0.5):
                            final_status = "stopped"
                            break

                # 3. MOVE TO NEXT PLANT
                with self._lock:
                    self.ai_patrol["phase"] = "moving"
                    self.ai_patrol["message"] = f"Cycle {cycle}/{max_cycles}: Moving forward for {move_dur:.1f}s..."

                move_end = time.monotonic() + move_dur
                while time.monotonic() < move_end:
                    if self._patrol_stop.is_set() or not self._safety.is_movement_allowed():
                        final_status = "estopped" if self._safety.estop_latched else "stopped"
                        break
                    self._motor.move_direction("forward", move_spd, is_manual=False)
                    time.sleep(0.1)
                self._motor.stop()
                if final_status != "completed":
                    break
        except Exception as exc:
            final_status = "failed"
            self._db.add_event("ERROR", "ai", f"Patrol failed: {exc}")
        finally:
            self._motor.stop()
            self.set_pump(False)
            elapsed = round(time.monotonic() - t_start, 2)
            self._db.finish_mission(mission_id, final_status, elapsed)
            with self._lock:
                self.ai_patrol["running"] = False
                self.ai_patrol["phase"] = final_status
                self.ai_patrol["message"] = f"Patrol {final_status} ({elapsed}s)"
            self._db.add_event("INFO", "ai", f"AI Patrol finished: {final_status} ({elapsed}s)")

    def _control_loop(self) -> None:
        while not self._stop_event.is_set():
            self._safety.check_periodic_safety()

            with self._lock:
                cur_mode = self.mode
                vis_on = self.vision_active

            if cur_mode == "vision":
                frame, age_ms = self._camera.get_latest_frame()
                res = self._vision.process_frame(frame, age_ms, settings.camera_stale_ms)
                with self._lock:
                    self._latest_vision_overlay = res.overlay_jpeg
                    self.last_vision_result = {
                        "valid": res.valid,
                        "steering_error": res.steering_error,
                        "steering_output": res.steering_output,
                        "confidence": res.confidence,
                        "recommended_action": res.recommended_action,
                        "left_speed": res.left_speed,
                        "right_speed": res.right_speed,
                        "reason": res.reason,
                    }
                if vis_on:
                    if not self._safety.is_motor_allowed() or not res.valid:
                        self._motor.stop()
                    else:
                        self._motor.move_differential(res.left_speed, res.right_speed, is_manual=False)

            time.sleep(0.1)
