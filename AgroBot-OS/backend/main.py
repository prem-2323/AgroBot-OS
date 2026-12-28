"""AgroBot OS V1 - FastAPI Backend & WebSocket Server."""
import asyncio
import csv
import io
import logging
import threading
import json
from pathlib import Path
from contextlib import asynccontextmanager
from typing import Any, Dict, List, Optional

from fastapi import Depends, FastAPI, File, Header, HTTPException, Query, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from PIL import UnidentifiedImageError, Image

from arduino_uno_controller import ArduinoUnoController
from auth import auth_manager, require_operator
from camera_manager import CameraManager
from config import settings
from database import Database
from disease_detection import DiseaseDetector
from dual_camera_manager import DualCameraManager
from dual_detection_manager import DualDetectionManager
from mission_manager import MissionManager
from motor_control import MotorController
from operator_control import lease, require_control
from route_executor import RouteExecutor
from safety_manager import SafetyManager
from serial_manager import SerialManager
from spray_decision_engine import SprayDecisionEngine
from telemetry import collect_system_telemetry
from vision_navigation import VisionNavigator

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("agrobot")


# ---------------------------------------------------------------------------
# Application Services Container
# ---------------------------------------------------------------------------
db = Database(settings.db_path, simulation=settings.simulation_mode)

serial_mgr: ArduinoUnoController
safety_mgr: SafetyManager
motor_ctrl: MotorController
camera_mgr: DualCameraManager
vision_nav: VisionNavigator
disease_detector: DiseaseDetector
dual_detector: DualDetectionManager
spray_engine: SprayDecisionEngine
route_executor: RouteExecutor
mission_mgr: MissionManager
manual_command_lock = threading.Lock()


def _on_estop_callback() -> None:
    serial_mgr.send_estop()
    if route_executor:
        route_executor.stop_route("estopped")
    if mission_mgr:
        mission_mgr.stop_ai_patrol()
        mission_mgr.set_vision_active(False)
    if spray_engine:
        spray_engine.stop_all_sprays("E-STOP latched")
        try:
            spray_engine.set_auto_mode(False, confirmed=True)
        except Exception:
            pass


def _on_comm_fault(reason: str) -> None:
    safety_mgr.trigger_estop(reason)


serial_mgr = ArduinoUnoController(db=db, on_comm_fault=_on_comm_fault)
safety_mgr = SafetyManager(
    db=db,
    on_emergency_stop=_on_estop_callback,
    on_pump_off=lambda: mission_mgr.set_pump(False),
    on_motors_stop=lambda: serial_mgr.send_stop(),
)
motor_ctrl = MotorController(serial_mgr=serial_mgr, safety=safety_mgr)
camera_mgr = DualCameraManager(db=db)
vision_nav = VisionNavigator()
disease_detector = DiseaseDetector(db=db)
dual_detector = DualDetectionManager(cameras=camera_mgr, detector=disease_detector, db=db)
spray_engine = SprayDecisionEngine(
    arduino=serial_mgr,
    safety=safety_mgr,
    detections=dual_detector,
    db=db,
)
safety_mgr.set_dual_pump_active_fn(lambda: spray_engine.get_status()["any_active"])
route_executor = RouteExecutor(motor=motor_ctrl, safety=safety_mgr, db=db)
mission_mgr = MissionManager(
    db=db,
    serial_mgr=serial_mgr,
    safety=safety_mgr,
    motor=motor_ctrl,
    camera=camera_mgr,
    vision=vision_nav,
    detector=disease_detector,
    route_exec=route_executor,
)


@asynccontextmanager
async def lifespan(_: FastAPI):
    serial_mgr.start()
    camera_mgr.start()
    mission_mgr.start()
    spray_engine.start()
    async def supervise_operator():
        while True:
            if lease.release(expired=True):
                await asyncio.to_thread(stop_on_operator_loss)
            await asyncio.sleep(0.1)

    supervisor = asyncio.create_task(supervise_operator())
    db.add_event("INFO", "system", f"AgroBot OS 2.2 started (simulation={settings.simulation_mode})")
    try:
        yield
    finally:
        supervisor.cancel()
        spray_engine.stop()
        mission_mgr.stop()
        camera_mgr.stop()
        serial_mgr.stop()
        db.add_event("INFO", "system", "AgroBot OS 2.2 stopped")


app = FastAPI(title="AgroBot OS", version="2.2.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["Authorization", "Content-Type", "X-AgroBot-Client", "X-AgroBot-Sequence"],
)

settings.captures_dir.mkdir(parents=True, exist_ok=True)
app.mount("/captures", StaticFiles(directory=str(settings.captures_dir)), name="captures")
resources = Path(__file__).resolve().parent.parent / "resources"
if resources.exists():
    app.mount("/resources", StaticFiles(directory=str(resources)), name="resources")


# ---------------------------------------------------------------------------
# Pydantic Request Schemas
# ---------------------------------------------------------------------------
class LoginRequest(BaseModel):
    pin: str


class ModeRequest(BaseModel):
    mode: str


class MotorMoveRequest(BaseModel):
    direction: Optional[str] = None
    speed: int = Field(default=30, ge=0, le=100)
    left: Optional[int] = Field(default=None, ge=-100, le=100)
    right: Optional[int] = Field(default=None, ge=-100, le=100)


class RelayRequest(BaseModel):
    on: bool
    duration_sec: float = Field(default=2.0, ge=0.5, le=5.0)


class RouteStepSchema(BaseModel):
    direction: str
    speed: int = Field(ge=0, le=100)
    duration: float = Field(gt=0, le=30)


class RouteSaveRequest(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    steps: List[RouteStepSchema]


class RouteExecuteRequest(BaseModel):
    name: str = Field(default="Custom Mission")
    steps: List[RouteStepSchema]


class SprayApproveRequest(BaseModel):
    inspection_id: int
    duration_sec: float = Field(default=2.0, ge=0.5, le=5.0)


class AIPatrolStartRequest(BaseModel):
    move_duration_sec: float = Field(default=2.0, ge=0.5, le=15.0)
    move_speed: int = Field(default=28, ge=10, le=75)
    spray_duration_sec: float = Field(default=2.0, ge=0.5, le=5.0)
    auto_spray_water: bool = False
    auto_spray_confirmed: bool = False
    max_cycles: int = Field(default=5, ge=1, le=50)


class AIPatrolDecisionRequest(BaseModel):
    decision: str


class SettingsUpdateRequest(BaseModel):
    max_motor_speed: Optional[int] = Field(default=None, ge=10, le=100)
    default_motor_speed: Optional[int] = Field(default=None, ge=10, le=100)
    pump_max_duration_sec: Optional[float] = Field(default=None, ge=0.5, le=5.0)
    confidence_threshold: Optional[float] = Field(default=None, ge=0.3, le=0.99)
    vision_min_confidence: Optional[float] = Field(default=None, ge=0.1, le=0.95)
    vision_base_speed: Optional[int] = Field(default=None, ge=10, le=60)
    detection_stability_frames: Optional[int] = Field(default=None, ge=1, le=10)
    spray_pulse_duration_sec: Optional[float] = Field(default=None, ge=0.5, le=5.0)
    spray_cooldown_sec: Optional[float] = Field(default=None, ge=0.5, le=30.0)
    allow_move_while_spraying: Optional[bool] = None


class SideSprayRequest(BaseModel):
    duration_sec: Optional[float] = Field(default=None, ge=0.5, le=5.0)


class AutoSprayModeRequest(BaseModel):
    enabled: bool
    confirmed: bool = False
    pulse_duration_sec: Optional[float] = Field(default=None, ge=0.5, le=5.0)
    cooldown_sec: Optional[float] = Field(default=None, ge=0.5, le=30.0)


class SimScenarioRequest(BaseModel):
    left: Optional[str] = None
    right: Optional[str] = None


def build_state_snapshot() -> Dict[str, Any]:
    arduino_st = serial_mgr.get_status()
    spray_st = spray_engine.get_status()
    legacy_spray = mission_mgr.get_spray_status()
    combined_spray_active = bool(legacy_spray["active"] or spray_st["any_active"])
    return {
        "app": settings.app_name,
        "simulation_mode": settings.simulation_mode,
        "mode": mission_mgr.mode,
        "operator": lease.status(),
        "spray": {
            "active": combined_spray_active,
            "legacy_active": legacy_spray["active"],
            "simulation": settings.simulation_mode,
            "physical_output_enabled": not settings.simulation_mode,
        },
        "dual_spray": spray_st,
        "vision_active": mission_mgr.vision_active,
        "vision": mission_mgr.last_vision_result,
        "esp32": arduino_st,
        "arduino": arduino_st,
        "safety": {
            "estop_latched": safety_mgr.estop_latched,
            "estop_reason": safety_mgr.estop_reason,
            "max_motor_speed": settings.max_motor_speed,
            "pump_max_duration_sec": settings.pump_max_duration_sec,
            "allow_move_while_spraying": settings.allow_move_while_spraying,
        },
        "camera": camera_mgr.get_status(),
        "cameras": camera_mgr.get_status(),
        "dual_detection": dual_detector.get_all_status(),
        "route": route_executor.get_status(),
        "ai": {
            "model_loaded": disease_detector.model_loaded,
            "model_name": disease_detector.model_name,
            "model_variant": disease_detector.model_variant,
            "model_load_ms": disease_detector.model_load_ms,
            "localization_method": "prototype_foliage_roi",
            "last_result": disease_detector.last_result,
        },
        "ai_patrol": mission_mgr.get_ai_patrol_status(),
        "telemetry": collect_system_telemetry(),
    }


# ---------------------------------------------------------------------------
# Auth & Status Endpoints
# ---------------------------------------------------------------------------
@app.post("/api/auth/login")
def login(req: LoginRequest):
    token = auth_manager.login(req.pin)
    return {"token": token, "auth_enabled": settings.requires_auth}


def stop_on_operator_loss() -> None:
    if (not settings.simulation_mode or safety_mgr.manual_active or route_executor.running or mission_mgr.vision_active
            or mission_mgr.ai_patrol.get("running") or mission_mgr.get_spray_status()["active"]
            or spray_engine.get_status()["any_active"]):
        safety_mgr.trigger_estop("Operator connection lost")


def ensure_actuators_ready() -> None:
    if not settings.simulation_mode and not serial_mgr.get_status()["connected"]:
        raise HTTPException(503, "Arduino Uno is unavailable")
    if not safety_mgr.is_motor_allowed():
        if safety_mgr.estop_latched:
            raise HTTPException(409, "Movement blocked: E-STOP is latched")
        raise HTTPException(409, "Stop water spraying before moving")


@app.post("/api/control/heartbeat", dependencies=[Depends(require_operator)])
def operator_heartbeat(x_agrobot_client: str = Header(...)):
    lease.heartbeat(x_agrobot_client)
    return lease.status()


@app.post("/api/control/release", dependencies=[Depends(require_operator)])
def operator_release(x_agrobot_client: str = Header(...)):
    if lease.release(x_agrobot_client):
        stop_on_operator_loss()
    return lease.status()


@app.get("/api/health")
def health():
    return {"status": "ok", "version": app.version, "simulation": settings.simulation_mode,
            "auth_enabled": settings.requires_auth, "camera": camera_mgr.get_status(),
            "esp32": serial_mgr.get_status(), "operator": lease.status(),
            "model_loaded": disease_detector.model_loaded}


@app.get("/api/status")
def get_status():
    return build_state_snapshot()


@app.post("/api/mode", dependencies=[Depends(require_control)])
def set_mode(req: ModeRequest):
    try:
        mode = mission_mgr.switch_mode(req.mode)
        return {"mode": mode}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


# ---------------------------------------------------------------------------
# Motor, Relay & Safety Endpoints
# ---------------------------------------------------------------------------
@app.post("/api/motor/move", dependencies=[Depends(require_control)])
def move_motor(req: MotorMoveRequest, x_agrobot_client: Optional[str] = Header(None),
               x_agrobot_sequence: Optional[int] = Header(None, ge=1)):
    with manual_command_lock:
        if not lease.accept_motion(x_agrobot_client, x_agrobot_sequence):
            raise HTTPException(409, "Stale movement command")
        return dispatch_manual_move(req)


def dispatch_manual_move(req: MotorMoveRequest):
    if not safety_mgr.is_movement_allowed():
        raise HTTPException(status_code=409, detail="Movement blocked: E-STOP is latched")
    if mission_mgr.mode != "manual" or route_executor.running or mission_mgr.vision_active or mission_mgr.ai_patrol.get("running"):
        raise HTTPException(409, detail="Select manual mode and stop active missions before driving")
    if not safety_mgr.is_motor_allowed():
        raise HTTPException(status_code=409, detail="Select manual mode and stop spraying before driving")
    if not settings.simulation_mode and not serial_mgr.get_status()["connected"]:
        raise HTTPException(503, "Arduino Uno is unavailable")

    if req.left is not None and req.right is not None:
        l, r = motor_ctrl.move_differential(req.left, req.right, is_manual=True)
    elif req.direction:
        try:
            l, r = motor_ctrl.move_direction(req.direction, req.speed, is_manual=True)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
    else:
        raise HTTPException(status_code=400, detail="Provide direction or left/right speeds")

    return {"left": l, "right": r}


@app.post("/api/motor/stop", dependencies=[Depends(require_operator)])
def stop_motor(x_agrobot_client: Optional[str] = Header(None),
               x_agrobot_sequence: Optional[int] = Header(None, ge=1)):
    with manual_command_lock:
        lease.accept_motion(x_agrobot_client, x_agrobot_sequence)
        motor_ctrl.stop()
    if mission_mgr.mode == "route" and route_executor.running:
        route_executor.stop_route()
    if mission_mgr.vision_active:
        mission_mgr.set_vision_active(False)
    if mission_mgr.ai_patrol.get("running"):
        mission_mgr.stop_ai_patrol()
    return {"stopped": True}


@app.post("/api/relay/pump", dependencies=[Depends(require_control)])
def control_pump(req: RelayRequest):
    if req.on and spray_engine.get_status()["auto_mode_enabled"]:
        raise HTTPException(status_code=409, detail="Disable automatic spraying before manual pump control")
    try:
        if req.on:
            return mission_mgr.timed_spray(req.duration_sec)
        mission_mgr.set_pump(False)
        return {"active": False, "simulation": settings.simulation_mode}
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc))


@app.post("/api/relay/light", dependencies=[Depends(require_control)])
def control_light(req: RelayRequest):
    try:
        state = mission_mgr.set_light(req.on)
        return {"light_on": state}
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc))


@app.post("/api/estop")
def emergency_stop():
    safety_mgr.trigger_estop("Dashboard Emergency Stop")
    return {"estop_latched": True}


@app.post("/api/estop/reset", dependencies=[Depends(require_control)])
def reset_estop():
    generation = safety_mgr.estop_generation
    if not serial_mgr.send_reset_estop():
        raise HTTPException(503, "ESP32 did not acknowledge reset")
    if not safety_mgr.reset_estop(generation):
        serial_mgr.send_estop()
        raise HTTPException(409, "A newer emergency stop was triggered during reset")
    return {"estop_latched": False}


# ---------------------------------------------------------------------------
# Camera & Vision Navigation Endpoints
# ---------------------------------------------------------------------------
@app.get("/api/camera/stream")
def camera_stream():
    return StreamingResponse(
        camera_mgr.mjpeg_generator(),
        media_type="multipart/x-mixed-replace; boundary=frame",
    )


@app.get("/api/camera/snapshot")
def camera_snapshot():
    jpeg = camera_mgr.get_latest_jpeg()
    if jpeg is None:
        raise HTTPException(status_code=503, detail="Camera frame unavailable")
    return StreamingResponse(io.BytesIO(jpeg), media_type="image/jpeg")


@app.get("/api/camera/vision-overlay")
def vision_overlay_snapshot():
    jpeg = mission_mgr.get_vision_overlay_jpeg()
    if jpeg is None:
        raise HTTPException(status_code=503, detail="Vision overlay unavailable")
    return StreamingResponse(io.BytesIO(jpeg), media_type="image/jpeg")


@app.post("/api/vision/start", dependencies=[Depends(require_control)])
def start_vision_nav():
    ensure_actuators_ready()
    try:
        if mission_mgr.mode != "vision":
            mission_mgr.switch_mode("vision")
        mission_mgr.set_vision_active(True)
        return {"vision_active": True}
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc))


@app.post("/api/vision/stop", dependencies=[Depends(require_operator)])
def stop_vision_nav():
    mission_mgr.set_vision_active(False)
    return {"vision_active": False}


# ---------------------------------------------------------------------------
# Route Builder & Execution Endpoints
# ---------------------------------------------------------------------------
@app.get("/api/routes")
def list_routes():
    return {"routes": db.get_routes()}


@app.post("/api/routes", dependencies=[Depends(require_operator)])
def save_route(req: RouteSaveRequest):
    try:
        steps = [s.model_dump() for s in req.steps]
        route_executor.validate_steps(steps)
        saved = db.save_route(req.name, steps)
        return saved
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.delete("/api/routes/{route_id}", dependencies=[Depends(require_operator)])
def delete_route(route_id: int):
    if not db.delete_route(route_id):
        raise HTTPException(status_code=404, detail="Route not found")
    return {"deleted": True}


@app.post("/api/routes/execute", dependencies=[Depends(require_control)])
def execute_route(req: RouteExecuteRequest):
    ensure_actuators_ready()
    try:
        if mission_mgr.mode != "route":
            mission_mgr.switch_mode("route")
        route_executor.start_route(req.name, [s.model_dump() for s in req.steps])
        return {"started": True, "name": req.name}
    except (ValueError, RuntimeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/routes/stop", dependencies=[Depends(require_operator)])
def stop_route():
    route_executor.stop_route()
    return {"stopped": True}


@app.post("/api/routes/pause", dependencies=[Depends(require_control)])
def pause_route():
    try:
        route_executor.pause_route()
        return route_executor.get_status()
    except RuntimeError as exc:
        raise HTTPException(409, str(exc))


@app.post("/api/routes/resume", dependencies=[Depends(require_control)])
def resume_route():
    try:
        route_executor.resume_route()
        return route_executor.get_status()
    except RuntimeError as exc:
        raise HTTPException(409, str(exc))


# ---------------------------------------------------------------------------
# AI Disease Detection & Spray Approval Endpoints
# ---------------------------------------------------------------------------
@app.post("/api/disease/inspect-live", dependencies=[Depends(require_operator)])
def inspect_live_frame():
    frame, age_ms = camera_mgr.get_latest_frame()
    if frame is None or age_ms > settings.camera_stale_ms:
        raise HTTPException(status_code=503, detail="Live camera frame unavailable or stale")
    if route_executor.running or mission_mgr.vision_active or mission_mgr.ai_patrol.get("running"):
        raise HTTPException(409, "Stop active missions before inspecting a live snapshot")
    motor_ctrl.stop()
    return disease_detector.inspect_bgr_frame(frame, save_capture=True, notes="Live camera inspection")


@app.post("/api/disease/inspect-upload", dependencies=[Depends(require_operator)])
async def inspect_uploaded_image(file: UploadFile = File(...)):
    data = await file.read(settings.max_upload_bytes + 1)
    if not data:
        raise HTTPException(status_code=400, detail="Empty image upload")
    if len(data) > settings.max_upload_bytes:
        raise HTTPException(413, "Image exceeds the upload limit")
    try:
        return await asyncio.to_thread(disease_detector.inspect_image_bytes, data, True)
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError):
        raise HTTPException(400, "Invalid or oversized image")


@app.post("/api/disease/spray", dependencies=[Depends(require_control)])
def approve_spray(req: SprayApproveRequest):
    try:
        return mission_mgr.approve_spray(req.inspection_id, req.duration_sec)
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(400, str(exc))


@app.get("/api/disease/history")
def disease_history(limit: int = Query(100, ge=1, le=1000)):
    return {"inspections": db.get_inspections(limit=limit)}


@app.post("/api/ai-patrol/start", dependencies=[Depends(require_control)])
def start_ai_patrol(req: AIPatrolStartRequest):
    ensure_actuators_ready()
    if spray_engine.get_status()["auto_mode_enabled"]:
        raise HTTPException(409, "Disable automatic dual-camera spraying before starting AI patrol")
    if req.auto_spray_water and not req.auto_spray_confirmed:
        raise HTTPException(400, "Confirm automatic water spraying explicitly")
    try:
        return mission_mgr.start_ai_patrol(
            move_duration_sec=req.move_duration_sec,
            move_speed=req.move_speed,
            spray_duration_sec=req.spray_duration_sec,
            auto_spray_water=req.auto_spray_water,
            max_cycles=req.max_cycles,
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc))


@app.post("/api/ai-patrol/stop", dependencies=[Depends(require_operator)])
def stop_ai_patrol():
    mission_mgr.stop_ai_patrol()
    return mission_mgr.get_ai_patrol_status()


@app.post("/api/ai-patrol/decision", dependencies=[Depends(require_control)])
def respond_ai_patrol(req: AIPatrolDecisionRequest):
    try:
        return mission_mgr.respond_ai_patrol(req.decision)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc))


# ---------------------------------------------------------------------------
# Missions, Logs, Reports & Settings Endpoints
# ---------------------------------------------------------------------------
@app.get("/api/missions")
def list_missions(limit: int = Query(100, ge=1, le=1000)):
    return {"missions": db.get_missions(limit=limit)}


@app.get("/api/logs")
def list_logs(limit: int = Query(100, ge=1, le=1000)):
    return {"logs": db.get_events(limit=limit)}


@app.get("/api/reports/summary")
def reports_summary():
    return {
        "disease_stats": db.get_disease_stats(),
        **db.get_totals(),
        **db.get_side_analytics(),
    }


# ---------------------------------------------------------------------------
# Dual-Camera, Dual-Detection, Side Spray & Arduino Hardware Endpoints
# ---------------------------------------------------------------------------
@app.get("/api/cameras/status")
def dual_cameras_status():
    return camera_mgr.get_status()


@app.get("/api/cameras/left/stream")
def left_camera_stream():
    return StreamingResponse(
        camera_mgr.mjpeg_generator("left"),
        media_type="multipart/x-mixed-replace; boundary=frame",
    )


@app.get("/api/cameras/right/stream")
def right_camera_stream():
    return StreamingResponse(
        camera_mgr.mjpeg_generator("right"),
        media_type="multipart/x-mixed-replace; boundary=frame",
    )


@app.post("/api/cameras/left/inspect", dependencies=[Depends(require_operator)])
def inspect_left_camera():
    st = dual_detector.inspect_side("left", save_capture=True, notes="Manual LEFT camera inspection")
    if not st["camera_healthy"]:
        raise HTTPException(status_code=503, detail=st.get("reason") or "Left camera offline")
    return st


@app.post("/api/cameras/right/inspect", dependencies=[Depends(require_operator)])
def inspect_right_camera():
    st = dual_detector.inspect_side("right", save_capture=True, notes="Manual RIGHT camera inspection")
    if not st["camera_healthy"]:
        raise HTTPException(status_code=503, detail=st.get("reason") or "Right camera offline")
    return st


@app.post("/api/cameras/sim-scenario", dependencies=[Depends(require_operator)])
def set_camera_sim_scenario(req: SimScenarioRequest):
    if not settings.simulation_mode:
        raise HTTPException(status_code=400, detail="Simulation scenarios are only available in simulation mode")
    if req.left is not None:
        camera_mgr.set_sim_scene(req.left, side="left")
    if req.right is not None:
        camera_mgr.set_sim_scene(req.right, side="right")
    return camera_mgr.get_status()


@app.get("/api/detection/side-status")
def detection_side_status():
    return dual_detector.get_all_status()


@app.post("/api/spray/left", dependencies=[Depends(require_control)])
def spray_left_pump(req: SideSprayRequest = SideSprayRequest()):
    try:
        return spray_engine.manual_spray("left", req.duration_sec)
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc))


@app.post("/api/spray/right", dependencies=[Depends(require_control)])
def spray_right_pump(req: SideSprayRequest = SideSprayRequest()):
    try:
        return spray_engine.manual_spray("right", req.duration_sec)
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc))


@app.post("/api/spray/both", dependencies=[Depends(require_control)])
def spray_both_pumps(req: SideSprayRequest = SideSprayRequest()):
    try:
        return spray_engine.manual_spray("both", req.duration_sec)
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc))


@app.post("/api/spray/stop", dependencies=[Depends(require_operator)])
def spray_stop_all():
    if mission_mgr.get_spray_status()["active"]:
        mission_mgr.set_pump(False)
    return spray_engine.stop_all_sprays("Operator spray stop")


@app.get("/api/spray/side-status")
def spray_side_status():
    return spray_engine.get_status()


@app.post("/api/spray/auto-mode", dependencies=[Depends(require_control)])
def set_spray_auto_mode(req: AutoSprayModeRequest):
    if req.enabled and (mission_mgr.get_spray_status()["active"] or mission_mgr.ai_patrol.get("running")):
        raise HTTPException(status_code=409, detail="Stop active AI patrol or manual spray before enabling automatic side spraying")
    try:
        spray_engine.configure(req.pulse_duration_sec, req.cooldown_sec)
        return spray_engine.set_auto_mode(req.enabled, confirmed=req.confirmed)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc))


@app.get("/api/hardware/arduino")
def hardware_arduino_status():
    return serial_mgr.get_status()


@app.get("/api/hardware/status")
def hardware_full_status():
    return {
        "simulation_mode": settings.simulation_mode,
        "arduino": serial_mgr.get_status(),
        "cameras": camera_mgr.get_status(),
        "spray": spray_engine.get_status(),
        "safety": {
            "estop_latched": safety_mgr.estop_latched,
            "estop_reason": safety_mgr.estop_reason,
            "max_motor_speed": settings.max_motor_speed,
            "pump_max_duration_sec": settings.pump_max_duration_sec,
            "allow_move_while_spraying": settings.allow_move_while_spraying,
        },
        "raspberry_pi": collect_system_telemetry(),
    }


@app.get("/api/analytics")
def analytics(start: str = "", end: str = "9999", label: str = "",
              environment: str = Query("", pattern="^(|simulation|hardware|legacy)$")):
    return db.analytics(start, end, label, environment)


@app.get("/api/spray/history")
def spray_history(limit: int = Query(100, ge=1, le=1000)):
    return {"events": db.get_spray_events(limit)}


@app.get("/api/models")
def model_information():
    manifest = resources / "model_information.json"
    if not manifest.exists():
        raise HTTPException(503, "Evaluation artifacts unavailable")
    return json.loads(manifest.read_text(encoding="utf-8"))


@app.get("/api/reports/export.csv")
def export_reports_csv(start: str = "", end: str = "9999", label: str = "",
                       environment: str = Query("", pattern="^(|simulation|hardware|legacy)$")):
    inspections = db.analytics(start, end, label, environment)["inspections"]
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["id", "timestamp", "status", "condition", "confidence", "maize_leaf_score", "sprayed", "spray_duration_sec", "image_path", "latency_ms", "source", "simulation"])
    for row in inspections:
        writer.writerow([
            row["id"],
            row["timestamp"],
            row["status"],
            row["condition"] or "",
            row["confidence"] or 0.0,
            row["maize_leaf_score"] or 0.0,
            row["sprayed"],
            row["spray_duration_sec"],
            row["image_path"] or "",
            row["latency_ms"], row["source"], row["simulation"],
        ])
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=agrobot_inspections.csv"},
    )


@app.get("/api/settings")
def get_settings():
    return {
        "simulation_mode": settings.simulation_mode,
        "serial_port": settings.serial_port,
        "serial_baud": settings.serial_baud,
        "camera_index": settings.camera_index,
        "left_camera_index": settings.left_camera_index,
        "right_camera_index": settings.right_camera_index,
        "max_motor_speed": settings.max_motor_speed,
        "default_motor_speed": settings.default_motor_speed,
        "pump_max_duration_sec": settings.pump_max_duration_sec,
        "heartbeat_interval_ms": settings.heartbeat_interval_ms,
        "watchdog_timeout_ms": settings.watchdog_timeout_ms,
        "vision_min_confidence": vision_nav.min_confidence,
        "vision_base_speed": vision_nav.base_speed,
        "auth_enabled": settings.requires_auth,
        "confidence_threshold": settings.confidence_threshold,
        "detection_stability_frames": settings.detection_stability_frames,
        "spray_pulse_duration_sec": settings.spray_pulse_duration_sec,
        "spray_cooldown_sec": settings.spray_cooldown_sec,
        "allow_move_while_spraying": settings.allow_move_while_spraying,
        "camera_width": settings.camera_width,
        "camera_height": settings.camera_height,
        "camera_fps": settings.camera_fps,
        "leaf_threshold": disease_detector._config.get("leaf_threshold"),
    }


@app.post("/api/settings", dependencies=[Depends(require_control)])
def update_settings(req: SettingsUpdateRequest):
    if req.max_motor_speed is not None:
        settings.max_motor_speed = req.max_motor_speed
    if req.default_motor_speed is not None:
        settings.default_motor_speed = req.default_motor_speed
    if req.pump_max_duration_sec is not None:
        settings.pump_max_duration_sec = req.pump_max_duration_sec
    if req.confidence_threshold is not None:
        settings.confidence_threshold = req.confidence_threshold
    if req.vision_min_confidence is not None:
        vision_nav.min_confidence = req.vision_min_confidence
    if req.vision_base_speed is not None:
        vision_nav.base_speed = req.vision_base_speed
    if req.detection_stability_frames is not None:
        settings.detection_stability_frames = req.detection_stability_frames
    if req.spray_pulse_duration_sec is not None:
        settings.spray_pulse_duration_sec = req.spray_pulse_duration_sec
        spray_engine.configure(pulse_duration_sec=req.spray_pulse_duration_sec)
    if req.spray_cooldown_sec is not None:
        settings.spray_cooldown_sec = req.spray_cooldown_sec
        spray_engine.configure(cooldown_sec=req.spray_cooldown_sec)
    if req.allow_move_while_spraying is not None:
        settings.allow_move_while_spraying = req.allow_move_while_spraying
    db.add_event("INFO", "settings", "Updated runtime safety/calibration settings")
    return get_settings()


# ---------------------------------------------------------------------------
# WebSocket Live Telemetry & Control
# ---------------------------------------------------------------------------
@app.websocket("/ws/telemetry")
async def ws_telemetry(websocket: WebSocket):
    origin = websocket.headers.get("origin")
    host = websocket.headers.get("host")
    if origin and origin not in settings.cors_origins and origin not in (f"http://{host}", f"https://{host}"):
        await websocket.close(code=1008)
        return
    await websocket.accept()
    stop_rx = asyncio.Event()

    async def rx_loop() -> None:
        try:
            while not stop_rx.is_set():
                # Telemetry socket is read-only. All actuator commands use the
                # authenticated, rate-limited HTTP control API.
                await websocket.receive_text()
        except WebSocketDisconnect:
            stop_rx.set()
        except Exception:
            stop_rx.set()

    rx_task = asyncio.create_task(rx_loop())
    try:
        while not stop_rx.is_set():
            await websocket.send_json(build_state_snapshot())
            await asyncio.sleep(0.2)
    except WebSocketDisconnect:
        pass
    finally:
        stop_rx.set()
        rx_task.cancel()


# ---------------------------------------------------------------------------
# Serve Built React Frontend (SPA Fallback)
# ---------------------------------------------------------------------------
if settings.frontend_dist_dir.exists():
    assets_dir = settings.frontend_dist_dir / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    @app.get("/{full_path:path}")
    async def serve_spa(full_path: str):
        if full_path.startswith("api/") or full_path.startswith("ws/"):
            return JSONResponse({"detail": "Not found"}, status_code=404)
        index_file = settings.frontend_dist_dir / "index.html"
        if index_file.exists():
            return FileResponse(str(index_file))
        return JSONResponse({"detail": "Frontend not built"}, status_code=404)
