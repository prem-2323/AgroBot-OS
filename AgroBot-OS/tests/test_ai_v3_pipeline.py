"""AgroBot AI 3.0 Pipeline Unit & Integration Tests."""
import sys
import time
from pathlib import Path

import cv2
import numpy as np
import pytest

BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from arduino_uno_controller import ArduinoUnoController
from config import BASE_DIR, settings
from database import Database
from disease_detection import DiseaseDetector
from dual_camera_manager import DualCameraManager
from dual_detection_manager import DualDetectionManager
from leaf_localizer import LeafLocalizer
from safety_manager import SafetyManager
from spray_decision_engine import SprayDecisionEngine


@pytest.fixture
def tmp_db(tmp_path):
    return Database(tmp_path / "ai_v3_test.db", simulation=True)


def test_stage_a_localizer_multi_leaf_soil_and_quality():
    localizer = LeafLocalizer()
    rust = cv2.imread(str(BASE_DIR / "resources" / "samples" / "Common_Rust.jpg"))
    healthy = cv2.imread(str(BASE_DIR / "resources" / "samples" / "Healthy.jpg"))

    # 1. Multi-leaf composite in brown soil -> locates 2 distinct ROIs in 640x480 coordinates
    comp = np.full((480, 640, 3), (42, 58, 72), dtype=np.uint8)
    comp[40:220, 40:260] = cv2.resize(rust, (220, 180))
    comp[210:430, 360:600] = cv2.resize(healthy, (240, 220))
    quality, rois = localizer.localize(comp, source="camera")
    assert quality.quality_ok is True
    assert len(rois) == 2
    for roi in rois:
        x1, y1, x2, y2 = roi.bbox
        assert 0 <= x1 < x2 <= 640 and 0 <= y1 < y2 <= 480
        assert roi.crop_bgr.shape[0] == roi.crop_bgr.shape[1]  # square aspect-safe crop

    # 2. Bare brown soil noise -> zero foliage ROIs
    rng = np.random.default_rng(7)
    soil = np.full((480, 640, 3), (38, 55, 72), dtype=np.uint8) + rng.integers(0, 20, (480, 640, 3), dtype=np.uint8)
    q_soil, rois_soil = localizer.localize(soil, source="camera")
    assert len(rois_soil) == 0
    assert q_soil.quality_ok is False  # low contrast featureless texture

    # 3. Blurry and dark camera frames fail quality gate
    blur = cv2.GaussianBlur(rust, (15, 15), 5)
    q_blur, _ = localizer.localize(blur, source="camera")
    assert q_blur.quality_ok is False and "motion_blur" in (q_blur.reason or "")

    dark = (rust.astype(np.float32) * 0.2).astype(np.uint8)
    q_dark, _ = localizer.localize(dark, source="camera")
    assert q_dark.quality_ok is False and "low_illumination" in (q_dark.reason or "")


def test_stage_b_multi_leaf_aggregation_prevents_false_healthy(tmp_db):
    det = DiseaseDetector(tmp_db)
    rust = cv2.imread(str(BASE_DIR / "resources" / "samples" / "Common_Rust.jpg"))
    healthy = cv2.imread(str(BASE_DIR / "resources" / "samples" / "Healthy.jpg"))

    comp = np.full((480, 640, 3), (42, 58, 72), dtype=np.uint8)
    comp[40:220, 40:260] = cv2.resize(rust, (220, 180))
    comp[210:430, 360:600] = cv2.resize(healthy, (240, 220))

    res = det.inspect_bgr_frame(comp, save_capture=False, source="camera", log_to_db=False)
    assert res["v3_state"] == "DISEASE_DETECTED"
    assert res["condition"] == "Common_Rust"
    assert res["category"] == "disease"
    assert res["leaf_count"] == 2
    assert len(res["leaves"]) == 2
    states = {leaf["v3_state"] for leaf in res["leaves"]}
    assert "DISEASE_DETECTED" in states and "HEALTHY" in states

    # Pest sample distinguishes pest vs disease category cleanly
    armyworm_bytes = (BASE_DIR / "resources" / "samples" / "Fall_Armyworm.jpg").read_bytes()
    res_pest = det.inspect_image_bytes(armyworm_bytes, save_capture=False)
    assert res_pest["condition"] == "Fall_Armyworm"
    assert res_pest["category"] == "pest"
    assert res_pest["v3_state"] == "DISEASE_DETECTED"


def test_dual_tracking_and_v3_states_with_spray_integration(tmp_db, monkeypatch):
    monkeypatch.setattr(settings, "detection_stability_frames", 2)
    monkeypatch.setattr(settings, "spray_cooldown_sec", 0.5)
    cams = DualCameraManager(tmp_db)
    det = DiseaseDetector(tmp_db)
    dual_det = DualDetectionManager(cams, det, tmp_db)
    arduino = ArduinoUnoController(tmp_db)
    safety = SafetyManager(tmp_db)
    engine = SprayDecisionEngine(arduino, safety, dual_det, tmp_db)

    rust = cv2.imread(str(BASE_DIR / "resources" / "samples" / "Common_Rust.jpg"))
    healthy = cv2.imread(str(BASE_DIR / "resources" / "samples" / "Healthy.jpg"))
    left_frame = np.full((480, 640, 3), (42, 58, 72), dtype=np.uint8)
    left_frame[80:360, 120:460] = cv2.resize(rust, (340, 280))
    right_frame = np.full((480, 640, 3), (42, 58, 72), dtype=np.uint8)
    right_frame[80:360, 120:460] = cv2.resize(healthy, (340, 280))

    arduino.start()
    try:
        arduino.send_reset_estop()
        time.sleep(0.08)
        engine.set_auto_mode(True, confirmed=True)

        # Frame 1 & Frame 2 on both sides -> left confirmed DISEASE_DETECTED, right HEALTHY
        for seq in (1, 2):
            with cams.left._lock:
                cams.left._latest_frame = left_frame.copy()
                cams.left._last_frame_at = time.monotonic()
                cams.left._frame_seq = seq
                cams.left._healthy = True
            with cams.right._lock:
                cams.right._latest_frame = right_frame.copy()
                cams.right._last_frame_at = time.monotonic()
                cams.right._frame_seq = seq
                cams.right._healthy = True
            st = engine.step_once()

        assert st["decision"] == "LEFT"
        assert st["left"]["active"] is True and st["right"]["active"] is False
        l_det = dual_det.get_side_status("left")
        r_det = dual_det.get_side_status("right")
        assert l_det["v3_state"] == "DISEASE_DETECTED"
        assert r_det["v3_state"] == "HEALTHY"
        assert l_det["leaves"][0]["track_id"] == "L1"
        assert r_det["leaves"][0]["track_id"] == "R1"
    finally:
        engine.stop()
        arduino.stop()
