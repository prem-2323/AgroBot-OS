"""Comprehensive tests for Dual-Camera AI Detection, Side Spray Engine & Arduino Uno Protocol."""
from collections import deque
import sys
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from arduino_uno_controller import ArduinoUnoController
from config import BASE_DIR, settings
from database import Database
from disease_detection import DiseaseDetector
from dual_camera_manager import DualCameraManager
from dual_detection_manager import DualDetectionManager
from main import app
from safety_manager import SafetyManager
from spray_decision_engine import SprayDecisionEngine


@pytest.fixture
def tmp_db(tmp_path):
    return Database(tmp_path / "dual_test.db", simulation=True)


def test_arduino_uno_serial_protocol_commands_and_status(tmp_db):
    ctrl = ArduinoUnoController(tmp_db)
    ctrl._handle_simulated_command("HEARTBEAT")
    ctrl._handle_simulated_command("RESET_ESTOP")

    # Independent pumps
    ctrl._handle_simulated_command("PUMP_LEFT:1")
    st = ctrl.get_status()
    assert st["left_pump_on"] is True
    assert st["right_pump_on"] is False
    assert st["last_ack"] == "ACK:PUMP_LEFT:1"

    ctrl._handle_simulated_command("PUMP_RIGHT:1")
    st = ctrl.get_status()
    assert st["left_pump_on"] is True and st["right_pump_on"] is True

    ctrl._handle_simulated_command("PUMP_LEFT:0")
    assert ctrl.get_status()["left_pump_on"] is False
    assert ctrl.get_status()["right_pump_on"] is True

    # Side commands
    for side, exp_l, exp_r in [
        ("LEFT", True, False),
        ("RIGHT", False, True),
        ("BOTH", True, True),
        ("OFF", False, False),
    ]:
        ctrl._handle_simulated_command(f"PUMP_SIDE:{side}")
        st = ctrl.get_status()
        assert st["left_pump_on"] is exp_l
        assert st["right_pump_on"] is exp_r
        assert st["last_ack"] == f"ACK:PUMP_SIDE:{side}"

    # LEDs
    ctrl._handle_simulated_command("LIGHT_LEFT:1")
    ctrl._handle_simulated_command("LIGHT_RIGHT:1")
    assert ctrl.get_status()["left_light_on"] is True
    assert ctrl.get_status()["right_light_on"] is True
    ctrl._handle_simulated_command("LIGHT_LEFT:0")
    assert ctrl.get_status()["left_light_on"] is False
    ctrl._handle_simulated_command("LIGHT_SIDE:OFF")
    assert ctrl.get_status()["right_light_on"] is False

    # STATUS formatting & MOVE/STOP
    ctrl._handle_simulated_command("MOVE:35:-35")
    ctrl._handle_simulated_command("STATUS")
    assert "STATUS:L=35,R=-35,PL=0,PR=0,LL=0,LR=0,ESTOP=0,COMM_TIMEOUT=0" == ctrl.get_status()["last_ack"]
    ctrl._handle_simulated_command("STOP")
    assert ctrl.get_status()["left_speed"] == 0 and ctrl.get_status()["right_speed"] == 0


def test_arduino_hardware_mock_ack_and_disconnect(tmp_db, monkeypatch):
    class FakeUnoSerial:
        def __init__(self):
            self.is_open = True
            self.lines = deque([
                b"ACK:PUMP_LEFT:1\n",
                b"STATUS:L=20,R=20,PL=1,PR=0,LL=1,LR=0,ESTOP=0,COMM_TIMEOUT=0\n",
            ])
            self.sent = []

        def write(self, data):
            self.sent.append(data)

        def readline(self):
            return self.lines.popleft() if self.lines else b""

        def close(self):
            self.is_open = False

    ctrl = ArduinoUnoController(tmp_db)
    ctrl._serial = FakeUnoSerial()
    assert ctrl._exchange("PUMP_LEFT:1") == "ACK:PUMP_LEFT:1"
    status_line = ctrl._exchange("STATUS")
    assert "PL=1,PR=0" in status_line

    # Missing ACK raises TimeoutError and never claims success
    with pytest.raises(TimeoutError):
        ctrl._exchange("PUMP_RIGHT:1")

    # Fault disconnects and latches ESTOP + zeroes pumps/motors
    monkeypatch.setattr(settings, "simulation_mode", False)
    try:
        ctrl._report_fault("USB cable unplugged")
        st = ctrl.get_status()
        assert st["connected"] is False
        assert st["estop_latched"] is True
        assert st["left_pump_on"] is False and st["right_pump_on"] is False
        assert ctrl.send_command_verified("PUMP_LEFT:1", timeout=0.05) is False
    finally:
        monkeypatch.setattr(settings, "simulation_mode", True)


def test_dual_camera_independent_capture_and_disconnect(tmp_db):
    cams = DualCameraManager(tmp_db)
    cams.set_sim_scene("diseased", side="left")
    cams.set_sim_scene("healthy", side="right")
    cams.start()
    try:
        deadline = time.monotonic() + 3.0
        while time.monotonic() < deadline:
            st = cams.get_status()
            if st["left"]["healthy"] and st["right"]["healthy"]:
                break
            time.sleep(0.05)

        st = cams.get_status()
        assert st["left"]["healthy"] is True
        assert st["right"]["healthy"] is True
        assert st["all_healthy"] is True

        # Disconnect left camera independently; right stays healthy
        cams.set_sim_scene("offline", side="left")
        time.sleep(0.15)
        st = cams.get_status()
        assert st["left"]["healthy"] is False
        assert st["right"]["healthy"] is True
        assert st["all_healthy"] is False
    finally:
        cams.stop()


def test_spray_decision_engine_all_cases_and_safety(tmp_db, monkeypatch):
    monkeypatch.setattr(settings, "detection_stability_frames", 2)
    monkeypatch.setattr(settings, "spray_cooldown_sec", 0.4)
    monkeypatch.setattr(settings, "pump_max_duration_sec", 0.5)

    arduino = ArduinoUnoController(tmp_db)
    safety = SafetyManager(tmp_db)
    cams = DualCameraManager(tmp_db)
    detector = DiseaseDetector(tmp_db)
    dual_det = DualDetectionManager(cams, detector, tmp_db)
    engine = SprayDecisionEngine(arduino, safety, dual_det, tmp_db)

    arduino.start()
    try:
        arduino.send_reset_estop()
        time.sleep(0.1)

        # Case 1: Left diseased (2 consecutive frames) + Right healthy -> LEFT only
        diseased_raw = {"status": "maize_leaf", "condition": "Common_Rust", "confidence": 0.92, "latency_ms": 12.0}
        healthy_raw = {"status": "maize_leaf", "condition": "Healthy", "confidence": 0.94, "latency_ms": 11.0}
        l_st = dual_det.record_external_result("left", diseased_raw)
        assert l_st["stable_disease_confirmed"] is False  # only 1 frame so far
        l_st = dual_det.record_external_result("left", diseased_raw)
        r_st = dual_det.record_external_result("right", healthy_raw)
        assert l_st["stable_disease_confirmed"] is True
        dec, _ = engine.evaluate_decision(l_st, r_st)
        assert dec == "LEFT"

        # Case 2: Left healthy + Right diseased -> RIGHT only
        l_st = dual_det.record_external_result("left", healthy_raw)
        dual_det.record_external_result("right", diseased_raw)
        r_st = dual_det.record_external_result("right", diseased_raw)
        dec, _ = engine.evaluate_decision(l_st, r_st)
        assert dec == "RIGHT"

        # Case 3: Both diseased -> BOTH
        dual_det.record_external_result("left", diseased_raw)
        l_st = dual_det.record_external_result("left", diseased_raw)
        dec, _ = engine.evaluate_decision(l_st, r_st)
        assert dec == "BOTH"

        # Case 4: Both healthy -> NONE
        l_st = dual_det.record_external_result("left", healthy_raw)
        r_st = dual_det.record_external_result("right", healthy_raw)
        dec, _ = engine.evaluate_decision(l_st, r_st)
        assert dec == "NONE"

        # Case 5: Uncertain / Camera offline -> UNCERTAIN (never sprays affected side)
        uncertain_raw = {"status": "uncertain", "condition": None, "confidence": 0.42, "latency_ms": 10.0}
        l_st = dual_det.record_external_result("left", uncertain_raw)
        dec, _ = engine.evaluate_decision(l_st, r_st)
        assert dec == "UNCERTAIN"

        l_offline = dual_det.record_external_result("left", healthy_raw, camera_healthy=False)
        assert l_offline["status"] == "camera_offline"
        dec, _ = engine.evaluate_decision(l_offline, r_st)
        assert dec == "UNCERTAIN"

        # Manual spray timeout & E-stop cutoff
        engine.manual_spray("left", 0.4)
        assert engine.get_status()["left"]["active"] is True
        time.sleep(0.55)
        engine.step_once()
        assert engine.get_status()["left"]["active"] is False

        # Auto mode requires explicit confirmation
        with pytest.raises(ValueError):
            engine.set_auto_mode(True, confirmed=False)
        engine.set_auto_mode(True, confirmed=True)
        assert engine.get_status()["auto_mode_enabled"] is True

        # Manual spray while auto mode disabled, then E-stop cutoff
        engine.set_auto_mode(False, confirmed=True)
        engine.manual_spray("both", 2.0)
        assert engine.get_status()["left"]["active"] is True and engine.get_status()["right"]["active"] is True
        safety.trigger_estop("Test E-stop")
        engine.step_once()
        st = engine.get_status()
        assert st["auto_mode_enabled"] is False
        assert st["left"]["active"] is False and st["right"]["active"] is False

        # Re-clear E-stop, enable auto mode, verify manual spray is blocked while auto active, then E-stop disables auto
        safety.reset_estop(safety.estop_generation)
        engine.set_auto_mode(True, confirmed=True)
        assert engine.get_status()["auto_mode_enabled"] is True
        with pytest.raises(RuntimeError):
            engine.manual_spray("both", 2.0)
        safety.trigger_estop("Test E-stop 2")
        engine.step_once()
        assert engine.get_status()["auto_mode_enabled"] is False
    finally:
        engine.stop()
        arduino.stop()


def test_dual_camera_api_endpoints_and_simultaneous_motion():
    settings.simulation_mode = True
    headers = {"X-AgroBot-Client": "dual-qa-op"}
    with TestClient(app) as client:
        client.post("/api/control/heartbeat", headers=headers).raise_for_status()
        client.post("/api/estop/reset", headers=headers).raise_for_status()
        client.post("/api/mode", json={"mode": "manual"}, headers=headers).raise_for_status()

        # Set simulation scenarios: Left diseased, Right healthy
        r_sc = client.post("/api/cameras/sim-scenario", json={"left": "diseased", "right": "healthy"}, headers=headers)
        assert r_sc.status_code == 200
        time.sleep(0.25)

        assert client.get("/api/cameras/status").status_code == 200
        assert client.get("/api/detection/side-status").status_code == 200
        assert client.get("/api/spray/side-status").status_code == 200
        assert client.get("/api/hardware/arduino").status_code == 200
        hw = client.get("/api/hardware/status").json()
        assert "arduino" in hw and "cameras" in hw and "spray" in hw

        # Inspect left and right independently
        r_l = client.post("/api/cameras/left/inspect", headers=headers)
        assert r_l.status_code == 200
        assert r_l.json()["camera_side"] == "left"
        r_r = client.post("/api/cameras/right/inspect", headers=headers)
        assert r_r.status_code == 200
        assert r_r.json()["camera_side"] == "right"

        # Simultaneous rover movement + targeted left spraying
        r_spray = client.post("/api/spray/left", json={"duration_sec": 1.5}, headers=headers)
        assert r_spray.status_code == 200
        assert r_spray.json()["left"]["active"] is True
        assert r_spray.json()["right"]["active"] is False

        r_move = client.post("/api/motor/move", json={"direction": "forward", "speed": 30}, headers=headers)
        assert r_move.status_code == 200
        assert r_move.json() == {"left": 30, "right": 30}

        # Stop spray and motors
        assert client.post("/api/spray/stop", headers=headers).status_code == 200
        assert client.post("/api/motor/stop", headers=headers).status_code == 200

        # Auto-mode confirmation gate
        assert client.post("/api/spray/auto-mode", json={"enabled": True, "confirmed": False}, headers=headers).status_code == 400
        assert client.post("/api/spray/auto-mode", json={"enabled": True, "confirmed": True}, headers=headers).status_code == 200
        assert client.post("/api/spray/auto-mode", json={"enabled": False, "confirmed": True}, headers=headers).status_code == 200

        # Left camera offline -> 503 on inspect-left while right stays healthy
        client.post("/api/cameras/sim-scenario", json={"left": "offline", "right": "healthy"}, headers=headers).raise_for_status()
        time.sleep(0.15)
        assert client.post("/api/cameras/left/inspect", headers=headers).status_code == 503
        assert client.post("/api/cameras/right/inspect", headers=headers).status_code == 200

        # Restore healthy scenes
        client.post("/api/cameras/sim-scenario", json={"left": "rows", "right": "rows"}, headers=headers).raise_for_status()
        client.post("/api/control/release", headers=headers)


def test_audit_verified_ack_no_stale_match_and_queue_coalescing(tmp_db, monkeypatch):
    ctrl = ArduinoUnoController(tmp_db)
    ctrl._handle_simulated_command("HEARTBEAT")
    ctrl._handle_simulated_command("RESET_ESTOP")

    # Queue coalescing: PUMP_LEFT:0 drops pending PUMP_SIDE:LEFT / PUMP_SIDE:BOTH
    ctrl.send_command("PUMP_SIDE:BOTH")
    ctrl.send_command("PUMP_LEFT:0")
    assert "PUMP_SIDE:BOTH" not in list(ctrl._queue)
    assert "PUMP_LEFT:0" in list(ctrl._queue)

    # Queue coalescing: PUMP_SIDE:RIGHT drops pending PUMP_LEFT:1
    ctrl.send_command("PUMP_LEFT:1")
    ctrl.send_command("PUMP_SIDE:RIGHT")
    assert "PUMP_LEFT:1" not in list(ctrl._queue)
    assert "PUMP_SIDE:RIGHT" in list(ctrl._queue)

    # Hardware mode verified ACK must NOT match stale last_command_ack
    monkeypatch.setattr(settings, "simulation_mode", False)
    try:
        ctrl._serial = object()  # non-None dummy to pass connected check; no worker running -> times out
        with ctrl._lock:
            ctrl.status.connected = True
            ctrl.status.comm_timed_out = False
            ctrl.status.last_command_ack = "ACK:PUMP_LEFT:1"
        with ctrl._pending:
            ctrl._blocked = False
        assert ctrl.send_command_verified("PUMP_LEFT:1", timeout=0.08) is False
    finally:
        monkeypatch.setattr(settings, "simulation_mode", True)
        ctrl._serial = None


def test_audit_fresh_frame_gate_camera_drop_shutoff_and_mode_conflicts(tmp_db, monkeypatch):
    # 1. Fresh-frame gate prevents repeated identical frame from confirming 2 consecutive frames
    monkeypatch.setattr(settings, "detection_stability_frames", 2)
    cams = DualCameraManager(tmp_db)
    detector = DiseaseDetector(tmp_db)
    dual_det = DualDetectionManager(cams, detector, tmp_db)

    import numpy as np
    fake_frame = np.full((240, 320, 3), 80, dtype=np.uint8)
    with cams.left._lock:
        cams.left._latest_frame = fake_frame
        cams.left._last_frame_at = time.monotonic()
        cams.left._frame_seq = 10
        cams.left._healthy = True

    first = dual_det.inspect_side("left", save_capture=False, require_fresh_frame=True)
    second = dual_det.inspect_side("left", save_capture=False, require_fresh_frame=True)
    assert first["last_frame_seq"] == 10
    assert second["last_frame_seq"] == 10  # skipped duplicate frame

    # 2. Active auto-spray stops affected side when its camera goes offline
    arduino = ArduinoUnoController(tmp_db)
    safety = SafetyManager(tmp_db)
    engine = SprayDecisionEngine(arduino, safety, dual_det, tmp_db)
    arduino.start()
    try:
        arduino.send_reset_estop()
        time.sleep(0.1)
        with engine._lock:
            p_l = engine._pumps["left"]
            p_l.active = True
            p_l.triggered_by_auto = True
            p_l.started_at = time.monotonic()
            p_l.duration_sec = 4.0
        with cams.left._lock:
            cams.left._healthy = False
            cams.left._latest_frame = None
        engine.step_once()
        assert engine.get_status()["left"]["active"] is False
    finally:
        engine.stop()
        arduino.stop()

    # 3. Manual vs Automatic spray mutual exclusion over API
    settings.simulation_mode = True
    headers = {"X-AgroBot-Client": "conflict-check"}
    with TestClient(app) as client:
        client.post("/api/control/heartbeat", headers=headers).raise_for_status()
        client.post("/api/estop/reset", headers=headers).raise_for_status()
        client.post("/api/spray/auto-mode", json={"enabled": True, "confirmed": True}, headers=headers).raise_for_status()
        assert client.post("/api/spray/left", json={"duration_sec": 1.0}, headers=headers).status_code == 409
        assert client.post("/api/relay/pump", json={"on": True, "duration_sec": 1.0}, headers=headers).status_code == 409
        assert client.post("/api/ai-patrol/start", json={"max_cycles": 1}, headers=headers).status_code == 409
        client.post("/api/spray/auto-mode", json={"enabled": False, "confirmed": True}, headers=headers).raise_for_status()
        client.post("/api/control/release", headers=headers)

