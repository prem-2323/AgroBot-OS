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
    assert st["left_speed"] == 0
    assert st["right_speed"] == 0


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
                "max_cycles": 2,
            },
        )
        assert r_patrol.status_code == 200
        assert r_patrol.json()["running"] is True
        time.sleep(0.3)
        r_stop_patrol = client.post("/api/ai-patrol/stop")
        assert r_stop_patrol.status_code == 200
        assert r_stop_patrol.json()["running"] is False
