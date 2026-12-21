"""AgroBot OS V1 - FastAPI Backend & WebSocket Server."""
import asyncio
import csv
import io
import logging
from contextlib import asynccontextmanager
from typing import Any, Dict, List, Optional

from fastapi import Depends, FastAPI, File, HTTPException, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from auth import auth_manager, require_operator
from camera_manager import CameraManager
from config import settings
from database import Database
from disease_detection import DiseaseDetector
from mission_manager import MissionManager
from motor_control import MotorController
from route_executor import RouteExecutor
from safety_manager import SafetyManager
from serial_manager import SerialManager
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
db = Database(settings.db_path)

serial_mgr: SerialManager
safety_mgr: SafetyManager
motor_ctrl: MotorController
camera_mgr: CameraManager
vision_nav: VisionNavigator
disease_detector: DiseaseDetector
route_executor: RouteExecutor
mission_mgr: MissionManager


def _on_estop_callback() -> None:
    if route_executor:
        route_executor.stop_route("estopped")
    if mission_mgr:
        mission_mgr.stop_ai_patrol()
        mission_mgr.set_vision_active(False)
    serial_mgr.send_estop()


def _on_comm_fault(reason: str) -> None:
    safety_mgr.trigger_estop(reason)


serial_mgr = SerialManager(db=db, on_comm_fault=_on_comm_fault)
safety_mgr = SafetyManager(
    db=db,
    on_emergency_stop=_on_estop_callback,
    on_pump_off=lambda: serial_mgr.send_pump(False),
    on_motors_stop=lambda: serial_mgr.send_stop(),
)
motor_ctrl = MotorController(serial_mgr=serial_mgr, safety=safety_mgr)
camera_mgr = CameraManager(db=db)
vision_nav = VisionNavigator()
disease_detector = DiseaseDetector(db=db)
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
    db.add_event("INFO", "system", f"AgroBot OS V1 started (simulation={settings.simulation_mode})")
    yield
    mission_mgr.stop()
    camera_mgr.stop()
    serial_mgr.stop()
    db.add_event("INFO", "system", "AgroBot OS V1 stopped cleanly")


app = FastAPI(title="AgroBot OS V1", version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

settings.captures_dir.mkdir(parents=True, exist_ok=True)
app.mount("/captures", StaticFiles(directory=str(settings.captures_dir)), name="captures")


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
    max_cycles: int = Field(default=5, ge=1, le=50)


class AIPatrolDecisionRequest(BaseModel):
    decision: str


class SettingsUpdateRequest(BaseModel):
    max_motor_speed: Optional[int] = Field(default=None, ge=10, le=100)
    default_motor_speed: Optional[int] = Field(default=None, ge=10, le=100)
    pump_max_duration_sec: Optional[float] = Field(default=None, ge=0.5, le=10.0)
    vision_min_confidence: Optional[float] = Field(default=None, ge=0.1, le=0.95)
    vision_base_speed: Optional[int] = Field(default=None, ge=10, le=60)


def build_state_snapshot() -> Dict[str, Any]:
    return {
        "app": settings.app_name,
        "simulation_mode": settings.simulation_mode,
        "mode": mission_mgr.mode,
        "vision_active": mission_mgr.vision_active,
        "vision": mission_mgr.last_vision_result,
        "esp32": serial_mgr.get_status(),
        "safety": {
            "estop_latched": safety_mgr.estop_latched,
            "estop_reason": safety_mgr.estop_reason,
            "max_motor_speed": settings.max_motor_speed,
            "pump_max_duration_sec": settings.pump_max_duration_sec,
        },
        "camera": camera_mgr.get_status(),
        "route": route_executor.get_status(),
        "ai": {
            "model_loaded": disease_detector.model_loaded,
            "model_name": disease_detector.model_name,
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
    return {"token": token, "auth_enabled": settings.auth_enabled}


@app.get("/api/status")
def get_status():
    return build_state_snapshot()


@app.post("/api/mode", dependencies=[Depends(require_operator)])
def set_mode(req: ModeRequest):
    try:
        mode = mission_mgr.switch_mode(req.mode)
        return {"mode": mode}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


# ---------------------------------------------------------------------------
# Motor, Relay & Safety Endpoints
# ---------------------------------------------------------------------------
@app.post("/api/motor/move", dependencies=[Depends(require_operator)])
def move_motor(req: MotorMoveRequest):
    if not safety_mgr.is_movement_allowed():
        raise HTTPException(status_code=409, detail="Movement blocked: E-STOP is latched")
    if mission_mgr.mode != "manual":
        mission_mgr.switch_mode("manual")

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
def stop_motor():
    motor_ctrl.stop()
    return {"stopped": True}


@app.post("/api/relay/pump", dependencies=[Depends(require_operator)])
def control_pump(req: RelayRequest):
    try:
        state = mission_mgr.set_pump(req.on)
        return {"pump_on": state}
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc))


@app.post("/api/relay/light", dependencies=[Depends(require_operator)])
def control_light(req: RelayRequest):
    state = mission_mgr.set_light(req.on)
    return {"light_on": state}


@app.post("/api/estop")
def emergency_stop():
    safety_mgr.trigger_estop("Dashboard Emergency Stop")
    return {"estop_latched": True}


@app.post("/api/estop/reset", dependencies=[Depends(require_operator)])
def reset_estop():
    safety_mgr.reset_estop()
    serial_mgr.send_reset_estop()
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


@app.post("/api/vision/start", dependencies=[Depends(require_operator)])
def start_vision_nav():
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


@app.post("/api/routes/execute", dependencies=[Depends(require_operator)])
def execute_route(req: RouteExecuteRequest):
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


# ---------------------------------------------------------------------------
# AI Disease Detection & Spray Approval Endpoints
# ---------------------------------------------------------------------------
@app.post("/api/disease/inspect-live", dependencies=[Depends(require_operator)])
def inspect_live_frame():
    frame, age_ms = camera_mgr.get_latest_frame()
    if frame is None or age_ms > settings.camera_stale_ms:
        raise HTTPException(status_code=503, detail="Live camera frame unavailable or stale")
    motor_ctrl.stop()
    return disease_detector.inspect_bgr_frame(frame, save_capture=True, notes="Live camera inspection")


@app.post("/api/disease/inspect-upload", dependencies=[Depends(require_operator)])
async def inspect_uploaded_image(file: UploadFile = File(...)):
    data = await file.read()
    if not data:
        raise HTTPException(status_code=400, detail="Empty image upload")
    return disease_detector.inspect_image_bytes(data, save_capture=True)


@app.post("/api/disease/spray", dependencies=[Depends(require_operator)])
def approve_spray(req: SprayApproveRequest):
    try:
        return mission_mgr.approve_spray(req.inspection_id, req.duration_sec)
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc))


@app.get("/api/disease/history")
def disease_history(limit: int = 100):
    return {"inspections": db.get_inspections(limit=limit)}


@app.post("/api/ai-patrol/start", dependencies=[Depends(require_operator)])
def start_ai_patrol(req: AIPatrolStartRequest):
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


@app.post("/api/ai-patrol/decision", dependencies=[Depends(require_operator)])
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
def list_missions(limit: int = 100):
    return {"missions": db.get_missions(limit=limit)}


@app.get("/api/logs")
def list_logs(limit: int = 100):
    return {"logs": db.get_events(limit=limit)}


@app.get("/api/reports/summary")
def reports_summary():
    return {
        "disease_stats": db.get_disease_stats(),
        "total_inspections": len(db.get_inspections(limit=1000)),
        "total_missions": len(db.get_missions(limit=1000)),
    }


@app.get("/api/reports/export.csv")
def export_reports_csv():
    inspections = db.get_inspections(limit=5000)
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["id", "timestamp", "status", "condition", "confidence", "maize_leaf_score", "sprayed", "spray_duration_sec", "image_path"])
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
        "max_motor_speed": settings.max_motor_speed,
        "default_motor_speed": settings.default_motor_speed,
        "pump_max_duration_sec": settings.pump_max_duration_sec,
        "heartbeat_interval_ms": settings.heartbeat_interval_ms,
        "watchdog_timeout_ms": settings.watchdog_timeout_ms,
        "vision_min_confidence": vision_nav.min_confidence,
        "vision_base_speed": vision_nav.base_speed,
        "auth_enabled": settings.auth_enabled,
    }


@app.post("/api/settings", dependencies=[Depends(require_operator)])
def update_settings(req: SettingsUpdateRequest):
    if req.max_motor_speed is not None:
        settings.max_motor_speed = req.max_motor_speed
    if req.default_motor_speed is not None:
        settings.default_motor_speed = req.default_motor_speed
    if req.pump_max_duration_sec is not None:
        settings.pump_max_duration_sec = req.pump_max_duration_sec
    if req.vision_min_confidence is not None:
        vision_nav.min_confidence = req.vision_min_confidence
    if req.vision_base_speed is not None:
        vision_nav.base_speed = req.vision_base_speed
    db.add_event("INFO", "settings", "Updated runtime safety/calibration settings")
    return get_settings()


# ---------------------------------------------------------------------------
# WebSocket Live Telemetry & Control
# ---------------------------------------------------------------------------
@app.websocket("/ws/telemetry")
async def ws_telemetry(websocket: WebSocket):
    await websocket.accept()
    stop_rx = asyncio.Event()

    async def rx_loop() -> None:
        try:
            while not stop_rx.is_set():
                msg = await websocket.receive_json()
                action = msg.get("action")
                if action == "move" and safety_mgr.is_movement_allowed():
                    left = int(msg.get("left", 0))
                    right = int(msg.get("right", 0))
                    motor_ctrl.move_differential(left, right, is_manual=True)
                elif action == "stop":
                    motor_ctrl.stop()
                elif action == "estop":
                    safety_mgr.trigger_estop("WebSocket E-STOP")
        except WebSocketDisconnect:
            stop_rx.set()
            motor_ctrl.stop()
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
