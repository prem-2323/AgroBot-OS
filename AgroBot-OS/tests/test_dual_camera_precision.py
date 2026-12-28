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


def test_phase2_3_parser_light_interlock_nonextendable_timer_and_err_handling(tmp_db, monkeypatch):
    from arduino_uno_controller import ArduinoRejectedError, MalformedResponseError

    ctrl = ArduinoUnoController(tmp_db)
    ctrl._handle_simulated_command("ESTOP")
    # 1. RESET_ESTOP without HEARTBEAT rejected
    ctrl._handle_simulated_command("RESET_ESTOP")
    assert ctrl.get_status()["last_ack"] == "ERR:NO_HEARTBEAT"
    assert ctrl.get_status()["estop_latched"] is True

    # 2. LED blocked while ESTOP latched
    ctrl._handle_simulated_command("LIGHT_LEFT:1")
    assert ctrl.get_status()["last_ack"] == "ERR:LIGHT_BLOCKED"
    assert ctrl.get_status()["left_light_on"] is False

    # 3. HEARTBEAT then RESET_ESTOP succeeds
    ctrl._handle_simulated_command("HEARTBEAT")
    ctrl._handle_simulated_command("RESET_ESTOP")
    assert ctrl.get_status()["estop_latched"] is False

    # 4. Malformed MOVE commands rejected (no partial atoi)
    for bad_move in ("MOVE:30abc:20", "MOVE:10:20:30", "MOVE::", "MOVE:101:0", "MOVE:bad"):
        ctrl._handle_simulated_command(bad_move)
        assert ctrl.get_status()["last_ack"] == "ERR:BAD_MOVE"
        assert ctrl.get_status()["left_speed"] == 0 and ctrl.get_status()["right_speed"] == 0

    ctrl._handle_simulated_command("NO_SUCH_CMD")
    assert ctrl.get_status()["last_ack"] == "ERR:UNKNOWN_CMD"

    # 5. Non-extendable pump timer on repeated PUMP_LEFT:1
    ctrl._handle_simulated_command("PUMP_LEFT:1")
    first_start = ctrl._sim_left_pump_at
    assert first_start is not None
    time.sleep(0.05)
    ctrl._handle_simulated_command("PUMP_LEFT:1")
    assert ctrl._sim_left_pump_at == first_start
    ctrl._sim_left_pump_at = time.monotonic() - 5.1
    ctrl._sim_tick()
    assert ctrl.get_status()["left_pump_on"] is False

    # 6. Hardware mode: ERR: response must NOT drop USB serial connection
    class FakeErrSerial:
        def __init__(self):
            self.is_open = True
            self.lines = deque([b"ERR:BAD_MOVE\n", b"STATUS:CORRUPT\n"])

        def write(self, data):
            pass

        def readline(self):
            return self.lines.popleft() if self.lines else b""

        def close(self):
            self.is_open = False

    monkeypatch.setattr(settings, "simulation_mode", False)
    try:
        ctrl._serial = FakeErrSerial()
        with ctrl._lock:
            ctrl.status.connected = True
            ctrl.status.estop_latched = False
            ctrl.status.comm_timed_out = False
        with ctrl._pending:
            ctrl._blocked = False
        ok = ctrl._handle_hardware_command("MOVE:bad:cmd", ctrl._estop_generation)
        assert ok is False
        assert ctrl.get_status()["connected"] is True  # Link stays open!
        assert ctrl.get_status()["last_error"] == "ERR:BAD_MOVE"

        # Malformed STATUS payload DOES trigger _report_fault & disconnect
        with pytest.raises(MalformedResponseError):
            with ctrl._lock:
                ctrl._parse_and_apply_status_locked("STATUS:CORRUPT")
    finally:
        monkeypatch.setattr(settings, "simulation_mode", True)
        ctrl._serial = None


def test_phase9_complete_scenarios_a_through_j(tmp_db, monkeypatch):
    """Verify scenarios A-J end-to-end with episode duplicate prevention & safety policy."""
    monkeypatch.setattr(settings, "detection_stability_frames", 2)
    monkeypatch.setattr(settings, "spray_cooldown_sec", 0.15)
    monkeypatch.setattr(settings, "pump_max_duration_sec", 2.0)
    monkeypatch.setattr(settings, "confidence_threshold", 0.65)

    arduino = ArduinoUnoController(tmp_db)
    safety = SafetyManager(tmp_db)
    cams = DualCameraManager(tmp_db)
    detector = DiseaseDetector(tmp_db)
    dual_det = DualDetectionManager(cams, detector, tmp_db)
    engine = SprayDecisionEngine(arduino, safety, dual_det, tmp_db)
    safety.set_dual_pump_active_fn(lambda: engine.get_status()["any_active"])

    # Mock frames + inference outcomes deterministically across scenarios A-G
    import numpy as np
    f1 = np.full((240, 320, 3), 50, dtype=np.uint8)
    seq_counter = {"left": 0, "right": 0}
    desired_raw = {
        "left": {"status": "maize_leaf", "condition": "Healthy", "confidence": 0.95, "latency_ms": 5.0},
        "right": {"status": "maize_leaf", "condition": "Healthy", "confidence": 0.95, "latency_ms": 5.0},
    }

    def push_fresh_frames(left_online=True, right_online=True):
        for side, online in (("left", left_online), ("right", right_online)):
            ch = cams.get_channel(side)
            with ch._lock:
                if online:
                    seq_counter[side] += 1
                    ch._latest_frame = f1
                    ch._last_frame_at = time.monotonic()
                    ch._frame_seq = seq_counter[side]
                    ch._healthy = True
                else:
                    ch._latest_frame = None
                    ch._healthy = False

    def fake_inspect(frame, save_capture=False, notes="", camera_side="left", source="camera", log_to_db=False, update_last_result=False):
        r = dict(desired_raw[camera_side])
        r["camera_side"] = camera_side
        r["inspection_id"] = seq_counter[camera_side]
        return r

    monkeypatch.setattr(detector, "inspect_bgr_frame", fake_inspect)

    arduino.start()
    try:
        arduino.send_reset_estop()
        time.sleep(0.1)
        engine.configure(pulse_duration_sec=0.5, cooldown_sec=0.15)
        engine.set_auto_mode(True, confirmed=True)

        # D: Both healthy -> both pumps OFF
        push_fresh_frames(True, True)
        engine.step_once()
        assert engine.get_status()["decision"] == "NONE"
        assert engine.get_status()["left"]["active"] is False
        assert engine.get_status()["right"]["active"] is False

        # A: Left camera detects disease (2 consecutive fresh frames) -> only left pump + LED
        desired_raw["left"] = {"status": "maize_leaf", "condition": "Common_Rust", "confidence": 0.91, "latency_ms": 5.0}
        push_fresh_frames(True, True)
        engine.step_once()
        assert engine.get_status()["left"]["active"] is False  # only 1 frame so far
        push_fresh_frames(True, True)
        engine.step_once()
        time.sleep(0.05)
        st = engine.get_status()
        assert st["decision"] == "LEFT"
        assert st["left"]["active"] is True and st["left"]["led_on"] is True
        assert st["right"]["active"] is False and st["right"]["led_on"] is False

        # G: Disease remains continuously visible -> after pulse + cooldown, SAME episode must NOT re-spray!
        ep_a_triggers = st["left"]["trigger_count"]
        time.sleep(0.75)  # wait past 0.5s pulse + 0.15s cooldown
        push_fresh_frames(True, True)
        engine.step_once()
        push_fresh_frames(True, True)
        engine.step_once()
        assert engine.get_status()["left"]["trigger_count"] == ep_a_triggers

        # Clear episode (becomes healthy), then new disease episode allows spraying again
        desired_raw["left"] = {"status": "maize_leaf", "condition": "Healthy", "confidence": 0.95, "latency_ms": 5.0}
        push_fresh_frames(True, True)
        engine.step_once()

        # B: Right camera detects disease -> only right pump + LED
        desired_raw["right"] = {"status": "maize_leaf", "condition": "Leaf_Blight", "confidence": 0.89, "latency_ms": 5.0}
        push_fresh_frames(True, True)
        engine.step_once()
        push_fresh_frames(True, True)
        engine.step_once()
        st = engine.get_status()
        assert st["decision"] == "RIGHT"
        assert st["right"]["active"] is True and st["right"]["led_on"] is True
        assert st["left"]["active"] is False

        # Reset & C: Both cameras detect disease -> both pumps ON
        time.sleep(0.75)
        engine.step_once()  # stops expired right pump and starts 0.15s cooldown
        desired_raw["right"] = {"status": "maize_leaf", "condition": "Healthy", "confidence": 0.95, "latency_ms": 5.0}
        push_fresh_frames(True, True)
        engine.step_once()
        time.sleep(0.55)  # allow minimum clamped cooldown (0.5s) to expire before next disease episode

        desired_raw["left"] = {"status": "maize_leaf", "condition": "Common_Rust", "confidence": 0.92, "latency_ms": 5.0}
        desired_raw["right"] = {"status": "maize_leaf", "condition": "Leaf_Spot", "confidence": 0.90, "latency_ms": 5.0}
        push_fresh_frames(True, True)
        engine.step_once()
        push_fresh_frames(True, True)
        engine.step_once()
        st = engine.get_status()
        assert st["decision"] == "BOTH"
        assert st["left"]["active"] is True and st["right"]["active"] is True

        # J: Simultaneous movement allowed when allow_move_while_spraying=True, blocked when False
        monkeypatch.setattr(settings, "allow_move_while_spraying", True)
        assert safety.is_motor_allowed() is True
        monkeypatch.setattr(settings, "allow_move_while_spraying", False)
        assert safety.is_motor_allowed() is False
        monkeypatch.setattr(settings, "allow_move_while_spraying", True)

        # I: E-stop activated during movement & spraying -> all outputs switch OFF
        safety.trigger_estop("Scenario I E-stop")
        engine.step_once()
        arduino.send_estop()
        time.sleep(0.05)
        st = engine.get_status()
        ard = arduino.get_status()
        assert st["left"]["active"] is False and st["right"]["active"] is False
        assert ard["estop_latched"] is True
        assert ard["left_speed"] == 0 and ard["right_speed"] == 0

        # Re-arm, wait for post-E-stop cooldown (0.5s), and test E (Left offline, Right diseased) & F (Uncertain)
        safety.reset_estop(safety.estop_generation)
        arduino.send_reset_estop()
        time.sleep(0.55)
        engine.set_auto_mode(True, confirmed=True)
        desired_raw["right"] = {"status": "maize_leaf", "condition": "Healthy", "confidence": 0.95, "latency_ms": 5.0}
        push_fresh_frames(False, True)
        engine.step_once()

        desired_raw["right"] = {"status": "maize_leaf", "condition": "Leaf_Blight", "confidence": 0.90, "latency_ms": 5.0}
        push_fresh_frames(False, True)
        engine.step_once()
        push_fresh_frames(False, True)
        engine.step_once()
        st = engine.get_status()
        assert st["decision"] == "RIGHT"
        assert st["left"]["active"] is False
        assert st["right"]["active"] is True

        # F: Confidence below threshold -> uncertain -> no spray
        time.sleep(0.75)
        engine.step_once()
        desired_raw["right"] = {"status": "uncertain", "condition": None, "confidence": 0.42, "latency_ms": 5.0}
        push_fresh_frames(True, True)
        desired_raw["left"] = {"status": "uncertain", "condition": None, "confidence": 0.40, "latency_ms": 5.0}
        engine.step_once()
        st = engine.get_status()
        assert st["decision"] == "UNCERTAIN"
        assert st["left"]["active"] is False and st["right"]["active"] is False

        # H: USB communication lost -> all physical actuators switch OFF
        arduino._report_fault("Scenario H USB disconnect")
        engine.step_once()
        ard = arduino.get_status()
        assert ard["connected"] is False
        assert ard["left_speed"] == 0 and ard["right_speed"] == 0
        assert ard["left_pump_on"] is False and ard["right_pump_on"] is False
    finally:
        engine.stop()
        arduino.stop()


def test_passive_live_detection_runs_without_spraying_when_auto_mode_off(tmp_db, monkeypatch):
    """Live online cameras auto-inspect fresh frames continuously without spraying when auto_mode_enabled=False."""
    import numpy as np

    cams = DualCameraManager(tmp_db)
    detector = DiseaseDetector(tmp_db)
    dual_det = DualDetectionManager(cams, detector, tmp_db)
    arduino = ArduinoUnoController(tmp_db)
    safety = SafetyManager(tmp_db)
    engine = SprayDecisionEngine(arduino, safety, dual_det, tmp_db)

    frame = np.full((240, 320, 3), 70, dtype=np.uint8)
    with cams.left._lock:
        cams.left._latest_frame = frame
        cams.left._last_frame_at = time.monotonic()
        cams.left._frame_seq = 1
        cams.left._healthy = True

    monkeypatch.setattr(
        detector,
        "inspect_bgr_frame",
        lambda *args, **kwargs: {
            "status": "maize_leaf",
            "condition": "Common_Rust",
            "confidence": 0.91,
            "latency_ms": 4.0,
        },
    )

    arduino.start()
    try:
        arduino.send_reset_estop()
        time.sleep(0.05)
        st = engine.step_once()
        assert st["auto_mode_enabled"] is False
        assert st["decision"] == "NONE"
        assert st["left"]["active"] is False and st["right"]["active"] is False
        det_left = dual_det.get_side_status("left")
        assert det_left["status"] == "diseased"
        assert det_left["condition"] == "Common_Rust"
        assert det_left["consecutive_disease_frames"] == 1
    finally:
        engine.stop()
        arduino.stop()


