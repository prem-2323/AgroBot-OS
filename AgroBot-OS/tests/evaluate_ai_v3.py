"""AgroBot AI 3.0 Complete Held-Out Benchmark & 17-Scenario Stress Validator."""
import csv
import json
import sys
import time
from pathlib import Path
from typing import Any, Dict, List

import cv2
import numpy as np
import onnxruntime as ort
from PIL import Image, ImageOps

AGROBOT_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = AGROBOT_ROOT.parent
DATASET_DIR = REPO_ROOT / "Maize_Combined_Dataset"
sys.path.insert(0, str(AGROBOT_ROOT / "backend"))

from database import Database  # noqa: E402
from disease_detection import DiseaseDetector  # noqa: E402
from dual_camera_manager import DualCameraManager  # noqa: E402
from dual_detection_manager import DualDetectionManager  # noqa: E402
from safety_manager import SafetyManager  # noqa: E402
from arduino_uno_controller import ArduinoUnoController  # noqa: E402
from spray_decision_engine import SprayDecisionEngine  # noqa: E402


MEAN = np.array([0.485, 0.456, 0.406], np.float32)
STD = np.array([0.229, 0.224, 0.225], np.float32)


def prep_pil_tensor(path: Path) -> np.ndarray:
    with Image.open(path) as im:
        rgb = ImageOps.exif_transpose(im).convert("RGB").resize((224, 224), Image.Resampling.BILINEAR)
        px = np.asarray(rgb, dtype=np.float32) / 255.0
    return np.ascontiguousarray(((px - MEAN) / STD).transpose(2, 0, 1))[None]


def compute_metrics(y_true: np.ndarray, probs: np.ndarray, labels: List[str]) -> Dict[str, Any]:
    pred = probs.argmax(axis=1)
    n = len(y_true)
    cm = np.zeros((len(labels), len(labels)), dtype=int)
    for yt, yp in zip(y_true, pred):
        cm[yt, yp] += 1

    per_class = []
    f1s, sups = [], []
    for i, lbl in enumerate(labels):
        tp = int(cm[i, i])
        fp = int(cm[:, i].sum() - tp)
        fn = int(cm[i, :].sum() - tp)
        tn = int(n - tp - fp - fn)
        prec = tp / max(1, tp + fp)
        rec = tp / max(1, tp + fn)
        f1 = 2 * prec * rec / max(1e-9, prec + rec)
        fpr = fp / max(1, fp + tn)
        fnr = fn / max(1, fn + tp)
        sup = int(cm[i, :].sum())
        f1s.append(f1)
        sups.append(sup)
        per_class.append({
            "label": lbl,
            "precision": round(prec, 4),
            "recall": round(rec, 4),
            "f1": round(f1, 4),
            "fpr": round(fpr, 4),
            "fnr": round(fnr, 4),
            "support": sup,
        })

    confs = probs.max(axis=1)
    cors = (pred == y_true).astype(float)
    ece = 0.0
    for b in range(10):
        lo, hi = b / 10.0, (b + 1) / 10.0
        m = (confs >= lo) & (confs < hi if b < 9 else confs <= 1.0)
        if m.any():
            ece += float(m.mean() * abs(cors[m].mean() - confs[m].mean()))
    brier = float(np.mean(np.sum((probs - np.eye(len(labels))[y_true]) ** 2, axis=1)))
    return {
        "count": n,
        "accuracy": round(float((pred == y_true).mean()) * 100.0, 2),
        "macro_f1": round(float(np.mean(f1s)) * 100.0, 2),
        "weighted_f1": round(float(np.average(f1s, weights=sups)) * 100.0, 2),
        "ece": round(ece, 4),
        "brier_score": round(brier, 4),
        "per_class": per_class,
        "confusion_matrix": cm.tolist(),
    }


def main() -> None:
    labels = (AGROBOT_ROOT / "models" / "labels.txt").read_text(encoding="utf-8").splitlines()
    with (DATASET_DIR / "metadata.csv").open(encoding="utf-8-sig") as f:
        test_rows = [r for r in csv.DictReader(f) if r["split"] == "test"]

    s_fp32 = ort.InferenceSession(str(AGROBOT_ROOT / "models" / "agrobot_v2_mobilenetv2_fp32.onnx"), providers=["CPUExecutionProvider"])
    s_int8 = ort.InferenceSession(str(AGROBOT_ROOT / "models" / "maize_leaf_int8.onnx"), providers=["CPUExecutionProvider"])

    y_true = []
    fp32_probs, int8_probs = [], []
    for row in test_rows:
        y_true.append(labels.index(row["class_name"]))
        t = prep_pil_tensor(DATASET_DIR / row["rel_path"])
        fp32_probs.append(s_fp32.run(None, {"input": t})[0][0])
        int8_probs.append(s_int8.run(None, {"image": t})[0][0])

    y_arr = np.array(y_true)
    fp32_arr = np.array(fp32_probs)
    int8_arr = np.array(int8_probs)

    # Latency benchmark (30 runs)
    sample_t = prep_pil_tensor(DATASET_DIR / test_rows[0]["rel_path"])
    def bench(sess, inp_name):
        for _ in range(5):
            sess.run(None, {inp_name: sample_t})
        times = []
        for _ in range(30):
            t0 = time.perf_counter()
            sess.run(None, {inp_name: sample_t})
            times.append((time.perf_counter() - t0) * 1000.0)
        return {"median_ms": round(float(np.median(times)), 2), "p95_ms": round(float(np.percentile(times, 95)), 2)}

    # Evaluate full AI 3.0 pipeline across all 17 Phase 10 scenarios
    tmp_db_path = AGROBOT_ROOT / "data" / "_eval_v3.db"
    db = Database(tmp_db_path, simulation=True)
    det = DiseaseDetector(db)

    samples_dir = AGROBOT_ROOT / "resources" / "samples"
    scenarios: Dict[str, Any] = {}
    for cls_name in labels:
        p = samples_dir / f"{cls_name}.jpg"
        r = det.inspect_image_bytes(p.read_bytes(), save_capture=False)
        scenarios[cls_name] = {
            "v3_state": r.get("v3_state"),
            "condition": r.get("condition"),
            "category": r.get("category"),
            "confidence": r.get("confidence"),
            "leaf_count": r.get("leaf_count"),
            "latency_ms": r.get("latency_ms"),
        }

    # Stress scenarios 9-14
    rng = np.random.default_rng(42)
    soil = np.full((480, 640, 3), (38, 55, 72), dtype=np.uint8) + rng.integers(0, 25, size=(480, 640, 3), dtype=np.uint8)
    non_maize = np.full((480, 640, 3), (120, 125, 130), dtype=np.uint8)
    cv2.rectangle(non_maize, (60, 60), (300, 380), (180, 160, 140), -1)
    rust = cv2.imread(str(samples_dir / "Common_Rust.jpg"))
    healthy = cv2.imread(str(samples_dir / "Healthy.jpg"))
    multi = np.full((480, 640, 3), (42, 58, 72), dtype=np.uint8)
    multi[50:230, 40:260] = cv2.resize(rust, (220, 180))
    multi[210:430, 360:600] = cv2.resize(healthy, (240, 220))
    partial = np.full((480, 640, 3), (42, 58, 72), dtype=np.uint8)
    partial[260:480, 410:640] = cv2.resize(rust, (230, 220))
    blurred = cv2.GaussianBlur(rust, (15, 15), 5)
    dark = (rust.astype(np.float32) * 0.25).astype(np.uint8)

    for key, frame in [
        ("non_maize_indoor", non_maize),
        ("soil_background", soil),
        ("multi_leaf", multi),
        ("partial_leaf", partial),
        ("blurred_leaf", blurred),
        ("low_light_leaf", dark),
    ]:
        r = det.inspect_bgr_frame(frame, save_capture=False, source="camera", log_to_db=False)
        scenarios[key] = {
            "v3_state": r.get("v3_state"),
            "condition": r.get("condition"),
            "confidence": r.get("confidence"),
            "leaf_count": r.get("leaf_count"),
            "reason": r.get("reason"),
            "latency_ms": r.get("latency_ms"),
        }

    # Dual-camera & simulated spray checks (scenarios 15-17)
    cams = DualCameraManager(db)
    dual_det = DualDetectionManager(cams, det, db)
    arduino = ArduinoUnoController(db)
    safety = SafetyManager(db)
    engine = SprayDecisionEngine(arduino, safety, dual_det, db)
    cams.set_sim_scene("diseased", "left")
    cams.set_sim_scene("healthy", "right")
    cams.start()
    arduino.start()
    try:
        arduino.send_reset_estop()
        time.sleep(0.35)
        engine.set_auto_mode(True, confirmed=True)
        for _ in range(3):
            with cams.left._lock:
                cams.left._frame_seq += 1
            with cams.right._lock:
                cams.right._frame_seq += 1
            time.sleep(0.05)
            st = engine.step_once()
        scenarios["dual_cam_left_disease_spray"] = {
            "decision": st["decision"],
            "left_pump": st["left"]["active"],
            "right_pump": st["right"]["active"],
            "left_v3": dual_det.get_side_status("left")["v3_state"],
            "right_v3": dual_det.get_side_status("right")["v3_state"],
        }
    finally:
        engine.stop()
        arduino.stop()
        cams.stop()

    tmp_db_path.unlink(missing_ok=True)

    output = {
        "fp32_test": compute_metrics(y_arr, fp32_arr, labels),
        "int8_test": compute_metrics(y_arr, int8_arr, labels),
        "latency_host": {
            "fp32": bench(s_fp32, "input"),
            "int8": bench(s_int8, "image"),
        },
        "phase10_scenarios": scenarios,
    }
    print(json.dumps(output, indent=2))


if __name__ == "__main__":
    main()
