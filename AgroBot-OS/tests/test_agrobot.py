"""Comprehensive software & simulation test suite for AgroBot OS V1."""
import sys
import time
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from config import settings
from database import Database
from main import app
from motor_control import MotorController
from route_executor import RouteExecutor
from safety_manager import SafetyManager
from serial_manager import SerialManager
from vision_navigation import VisionNavigator


@pytest.fixture
def tmp_db(tmp_path):
    return Database(tmp_path / "test.db")


def test_motor_speed_limits_and_directions(tmp_db):
    serial_mgr = SerialManager(tmp_db)
    safety = SafetyManager(tmp_db)
    motor = MotorController(serial_mgr, safety)

    # Clamped to settings.max_motor_speed (75)
    l, r = motor.direction_to_speeds("forward", 100)
    assert l == settings.max_motor_speed and r == settings.max_motor_speed

    l_back, r_back = motor.direction_to_speeds("backward", 100)
    assert l_back == -settings.max_motor_speed and r_back == -settings.max_motor_speed

    with pytest.raises(ValueError):
        motor.direction_to_speeds("fly_up", 30)


def test_uart_protocol_and_estop_latch(tmp_db):
    serial_mgr = SerialManager(tmp_db)
    serial_mgr._handle_simulated_command("HEARTBEAT")
    serial_mgr._handle_simulated_command("MOVE:30:30")
    st = serial_mgr.get_status()
    assert st["left_speed"] == 30
    assert st["right_speed"] == 30
    assert st["last_ack"] == "ACK:MOVE:30:30"

    # E-STOP latches and zeroes motors
    serial_mgr._handle_simulated_command("ESTOP")
    st = serial_mgr.get_status()
    assert st["estop_latched"] is True
    assert st["left_speed"] == 0
    assert st["right_speed"] == 0

    # Movement blocked while latched
    serial_mgr._handle_simulated_command("MOVE:25:25")
    st = serial_mgr.get_status()
    assert st["left_speed"] == 0
    assert st["last_ack"] == "ERR:ESTOP_LATCHED"

    # Resetting E-STOP keeps motors stationary
    serial_mgr._handle_simulated_command("RESET_ESTOP")
    st = serial_mgr.get_status()
    assert st["estop_latched"] is False
    assert st["left_speed"] == 0
    assert st["right_speed"] == 0

    # Invalid MOVE format rejected
    serial_mgr._handle_simulated_command("MOVE:bad")
    assert serial_mgr.get_status()["last_ack"] == "ERR:BAD_MOVE"


def test_communication_watchdog_timeout(tmp_db):
    serial_mgr = SerialManager(tmp_db)
    serial_mgr._handle_simulated_command("HEARTBEAT")
    serial_mgr._handle_simulated_command("MOVE:20:20")
    assert serial_mgr.get_status()["comm_timed_out"] is False

    # Simulate elapsed time past watchdog timeout
    serial_mgr._sim_last_hb = time.monotonic() - 1.0
    serial_mgr._sim_tick()
    st = serial_mgr.get_status()
    assert st["comm_timed_out"] is True
    assert st["estop_latched"] is True
    assert st["left_speed"] == 0
    assert st["right_speed"] == 0
    serial_mgr._handle_simulated_command("HEARTBEAT")
    serial_mgr._handle_simulated_command("MOVE:20:20")
    assert serial_mgr.get_status()["left_speed"] == 0


def test_pump_safety_timeout(tmp_db):
    pump_off_called = []
    safety = SafetyManager(tmp_db, on_pump_off=lambda: pump_off_called.append(True))
    safety.mark_pump_state(True)
    safety.pump_started_at = time.monotonic() - (settings.pump_max_duration_sec + 0.5)
    safety.check_periodic_safety()
    assert len(pump_off_called) == 1
    assert safety.pump_started_at is None


def test_vision_navigation_camera_failure_and_invalid_results():
    nav = VisionNavigator()

    # Missing frame -> STOP
    res_none = nav.process_frame(None, 0.0, 1000.0)
    assert res_none.valid is False
    assert res_none.recommended_action == "STOP"
    assert res_none.left_speed == 0 and res_none.right_speed == 0

    # Stale frame -> STOP
    blank = np.zeros((480, 640, 3), dtype=np.uint8)
    res_stale = nav.process_frame(blank, 1500.0, 1000.0)
    assert res_stale.valid is False
    assert res_stale.recommended_action == "STOP"

    # Featureless/non-green frame -> low confidence -> STOP
    res_blank = nav.process_frame(blank, 10.0, 1000.0)
    assert res_blank.valid is False
    assert res_blank.recommended_action == "STOP"


def test_route_validation_and_execution(tmp_db):
    serial_mgr = SerialManager(tmp_db)
    safety = SafetyManager(tmp_db)
    motor = MotorController(serial_mgr, safety)
    executor = RouteExecutor(motor, safety, tmp_db)

    with pytest.raises(ValueError):
        executor.validate_steps([])

    with pytest.raises(ValueError):
        executor.validate_steps([{"direction": "forward", "speed": 30, "duration": 999}])

    valid = executor.validate_steps([{"direction": "forward", "speed": 95, "duration": 1.0}])
    assert valid[0]["speed"] == settings.max_motor_speed


def test_api_endpoints_and_onnx_inspection():
    with TestClient(app) as client:
        res = client.get("/api/status")
        assert res.status_code == 200
        data = res.json()
        assert data["simulation_mode"] is True
        assert data["ai"]["model_loaded"] is True

        # Manual move & stop
        r_move = client.post("/api/motor/move", json={"direction": "forward", "speed": 30})
        assert r_move.status_code == 200
        assert r_move.json() == {"left": 30, "right": 30}

        r_stop = client.post("/api/motor/stop")
        assert r_stop.status_code == 200

        # E-STOP blocks movement until reset
        assert client.post("/api/estop").status_code == 200
        r_blocked = client.post("/api/motor/move", json={"direction": "forward", "speed": 30})
        assert r_blocked.status_code == 409
        assert client.post("/api/estop/reset").status_code == 200

        # Live ONNX inspection
        time.sleep(0.2)
        r_insp = client.post("/api/disease/inspect-live")
        assert r_insp.status_code == 200
        assert "status" in r_insp.json()

        # CSV export
        r_csv = client.get("/api/reports/export.csv")
        assert r_csv.status_code == 200
        assert "inspection_id" in r_csv.text or "maize_leaf_score" in r_csv.text

        # Invalid mode rejected
        r_bad_mode = client.post("/api/mode", json={"mode": "gps_auto"})
        assert r_bad_mode.status_code == 400

        # AI Patrol start & stop
        r_patrol = client.post(
            "/api/ai-patrol/start",
            json={
                "move_duration_sec": 1.0,
                "move_speed": 25,
                "spray_duration_sec": 1.0,
                "auto_spray_water": True,
                "auto_spray_confirmed": True,
                "max_cycles": 2,
            },
        )
        assert r_patrol.status_code == 200
        assert r_patrol.json()["running"] is True
        time.sleep(0.3)
        r_stop_patrol = client.post("/api/ai-patrol/stop")
        assert r_stop_patrol.status_code == 200
        assert r_stop_patrol.json()["running"] is False


def test_v2_inference_lease_and_safety(tmp_db, monkeypatch):
    from main import serial_mgr, safety_mgr, mission_mgr
    from operator_control import lease
    from config import BASE_DIR

    settings.simulation_mode = True
    monkeypatch.setattr(settings, "allow_move_while_spraying", False)
    headers = {"X-AgroBot-Client": "qa-operator"}
    with TestClient(app) as client:
        client.post("/api/control/heartbeat", headers=headers).raise_for_status()
        assert client.post("/api/control/heartbeat", headers={"X-AgroBot-Client": "other"}).status_code == 409
        client.post("/api/estop/reset", headers=headers).raise_for_status()
        client.post("/api/mode", json={"mode": "manual"}, headers=headers).raise_for_status()
        assert client.post("/api/motor/move", json={"left": 20, "right": 20}, headers={"X-AgroBot-Client": "other"}).status_code == 409
        client.post("/api/motor/move", json={"left": 20, "right": 20}, headers=headers).raise_for_status()
        client.post("/api/control/release", headers=headers).raise_for_status()
        assert safety_mgr.estop_latched
        client.post("/api/control/heartbeat", headers=headers).raise_for_status()
        client.post("/api/estop/reset", headers=headers).raise_for_status()

        assert client.post("/api/ai-patrol/start", json={"auto_spray_water": True}, headers=headers).status_code == 400
        result = client.post("/api/relay/pump", json={"on": True, "duration_sec": 0.5}, headers=headers)
        assert result.status_code == 200 and result.json()["simulation"] is True
        assert not serial_mgr.get_status()["pump_on"]
        assert mission_mgr.get_spray_status()["active"]
        assert client.post("/api/motor/move", json={"left": 20, "right": 20}, headers=headers).status_code == 409
        time.sleep(.65)
        assert not mission_mgr.get_spray_status()["active"]
        assert client.get("/api/spray/history").json()["events"]
        assert client.post("/api/disease/inspect-upload", files={"file": ("bad.png", b"bad")}).status_code == 400
        sample = BASE_DIR / "resources" / "samples" / "Common_Rust.jpg"
        with sample.open("rb") as image:
            response = client.post("/api/disease/inspect-upload", files={"file": ("sample.jpg", image, "image/jpeg")})
        assert response.status_code == 200
        assert response.json()["status"] in {"maize_leaf", "uncertain", "no_maize_leaf"}
        assert response.json()["latency_ms"] >= 0
        assert client.get("/api/analytics").json()["inspections"][0]["source"] == "upload"
        assert client.get("/api/models").json()["int8"]["accuracy"] == 91.67
        assert client.get("/api/health").json()["simulation"] is True
        with client.websocket_connect("/ws/telemetry") as web:
            assert web.receive_json()["simulation_mode"] is True
        client.post("/api/control/release", headers=headers)


def test_priority_queue_drops_pending_motion(tmp_db):
    serial_mgr = SerialManager(tmp_db)
    serial_mgr.send_move(30, 30)
    serial_mgr.send_pump(True)
    serial_mgr.send_estop()
    serial_mgr.send_stop()
    serial_mgr.send_pump(False)
    serial_mgr.send_move(40, 40)
    assert list(serial_mgr._queue)[0] == "ESTOP"
    assert not any(c.startswith("MOVE:") or c == "PUMP:1" for c in serial_mgr._queue)


def test_serial_acknowledgement_mock(tmp_db):
    from collections import deque
    class FakeSerial:
        def __init__(self):
            self.lines = deque([b"EVENT:PUMP_AUTO_OFF_TIMEOUT\n", b"ACK:MOVE:20:20\n"])
            self.sent = []
        def write(self, data):
            self.sent.append(data)
        def readline(self):
            return self.lines.popleft() if self.lines else b""
    serial_mgr = SerialManager(tmp_db)
    serial_mgr._serial = FakeSerial()
    assert serial_mgr._exchange("MOVE:20:20") == "ACK:MOVE:20:20"
    assert serial_mgr._serial.sent == [b"MOVE:20:20\n"]
    assert serial_mgr.get_status()["ack_latency_ms"] >= 0
    with pytest.raises(TimeoutError):
        serial_mgr._exchange("STOP")


def test_pause_resume_timed_route(tmp_db):
    serial_mgr = SerialManager(tmp_db)
    safety = SafetyManager(tmp_db)
    executor = RouteExecutor(MotorController(serial_mgr, safety), safety, tmp_db)
    serial_mgr.start()
    try:
        executor.start_route("QA", [{"direction":"forward","speed":25,"duration":0.8}])
        time.sleep(0.15)
        executor.pause_route()
        remaining = executor.get_status()["step_remaining_sec"]
        time.sleep(0.25)
        assert executor.get_status()["paused"]
        assert executor.get_status()["step_remaining_sec"] == remaining
        assert serial_mgr.get_status()["left_speed"] == 0
        executor.resume_route()
        deadline = time.monotonic() + 2
        while executor.running and time.monotonic() < deadline:
            time.sleep(.05)
        assert not executor.running
        assert tmp_db.get_missions()[0]["status"] == "completed"
    finally:
        executor.stop_route()
        serial_mgr.stop()


def test_operator_lease_expiry_and_rate_limit(monkeypatch):
    from fastapi import HTTPException
    from operator_control import OperatorLease
    controller = OperatorLease()
    controller.heartbeat("operator")
    for _ in range(30):
        controller.command("operator")
    with pytest.raises(HTTPException) as limited:
        controller.command("operator")
    assert limited.value.status_code == 429
    controller.last_seen = time.monotonic() - settings.operator_timeout_sec - 1
    assert controller.release(expired=True)
    with pytest.raises(HTTPException):
        controller.command("operator")


def test_hardware_authentication_without_hardware(monkeypatch):
    from fastapi import HTTPException
    from auth import AuthManager
    monkeypatch.setattr(settings, "simulation_mode", False)
    monkeypatch.setattr(settings, "operator_pin", "local-test-secret")
    auth = AuthManager()
    with pytest.raises(HTTPException):
        auth.verify(None)
    with pytest.raises(HTTPException):
        auth.login("incorrect")
    auth.verify("Bearer " + auth.login("local-test-secret"))


def test_new_estop_cannot_be_reset_by_stale_request(tmp_db):
    safety = SafetyManager(tmp_db)
    safety.trigger_estop("first")
    generation = safety.estop_generation
    safety.trigger_estop("second")
    assert not safety.reset_estop(generation)
    assert safety.estop_latched and safety.estop_reason == "second"
    assert safety.reset_estop(safety.estop_generation)


def test_legacy_database_migration(tmp_path):
    import sqlite3
    path = tmp_path / "legacy.db"
    with sqlite3.connect(path) as conn:
        conn.execute("""CREATE TABLE inspections (
            id INTEGER PRIMARY KEY, timestamp TEXT NOT NULL, status TEXT NOT NULL,
            condition TEXT, confidence REAL, maize_leaf_score REAL, image_path TEXT,
            sprayed INTEGER NOT NULL DEFAULT 0, spray_duration_sec REAL DEFAULT 0, notes TEXT
        )""")
        conn.execute("INSERT INTO inspections (timestamp, status, condition) VALUES ('2026-01-01', 'maize_leaf', 'Healthy')")
    db = Database(path)
    legacy = db.get_inspections()[0]
    assert legacy["condition"] == "Healthy" and legacy["source"] == "legacy"
    assert legacy["latency_ms"] is None and legacy["simulation"] is None
    assert db.get_totals()["total_inspections"] == 1
