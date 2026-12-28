# AgroBot AI 3.0 — Maize Leaf Detection & Classification Validation Report

**Branch:** `feature/agrobot-ai-detection-v3`
**Diagnostic Baseline:** [AI_MODEL_DIAGNOSTIC.md](./AI_MODEL_DIAGNOSTIC.md)
**Deployment Guide:** [deployment/RASPBERRY_PI_5_AI_V3.md](./deployment/RASPBERRY_PI_5_AI_V3.md)

---

## 1. Architecture Summary

AgroBot AI 3.0 replaces single-frame whole-image classification with an explicit **two-stage localization + verification pipeline** while retaining byte-exact backups of all original V1/V2 model files:

1. **Stage A — Prototype Foliage ROI Localizer & Image Quality Gate (`backend/leaf_localizer.py`)**
   - Assesses Laplacian blur score, V-channel brightness, grayscale contrast, and chlorophyll/Excess-Green foliage ratio.
   - Extracts up to 4 non-overlapping foliage ROIs per frame in original `640×480` pixel coordinates (`bbox`, `normalized_bbox`) with aspect-ratio-preserving square padding.
   - Rejects bare soil, indoor clutter (`NO_MAIZE_LEAF`), motion blur, and under/over-exposed camera frames (`UNCERTAIN`) before disease classification runs.
   - **Transparency:** Implemented as an OpenCV computer-vision foliage prototype because `Maize_Combined_Dataset` has **0 bounding-box annotations** (`metadata.csv` holds image-level labels only). For supervised YOLO training on multi-leaf field frames, collect field imagery annotated in YOLO format (`class_id cx cy w h`).

2. **Stage B — Multi-Leaf Classifier + Leaf-Presence Verification (`backend/disease_detection.py`)**
   - **Primary Classifier:** Preserved original MobileNetV2 **FP32** (`models/agrobot_v2_mobilenetv2_fp32.onnx`, `8.92 MB`) selected over QDQ INT8 based on higher accuracy, superior Macro F1, better calibration, low-light resilience, and faster CPU speed.
   - **Secondary Leaf-Presence Verifier:** Preserved original **INT8 dual-head** (`models/maize_leaf_int8.onnx`, `2.75 MB`) `maize_leaf` head (`threshold = 0.11861196160316467`) to veto non-maize vegetation strips.
   - **Category Separation & Safety Aggregation:** Distinguishes foliar **diseases** (`Common_Rust`, `Leaf_Blight`, `Leaf_Spot`, `Maize_Streak_Virus`) from **pests** (`Fall_Armyworm`, `Grasshopper`, `Leaf_Beetle`) and **healthy** (`Healthy`) without altering class indices (`0..7`). Multi-leaf frames never average probabilities blindly (`DISEASE_DETECTED > UNCERTAIN > HEALTHY > NO_MAIZE_LEAF`).

3. **Dual-Camera Temporal Tracking & Precision Spraying (`backend/dual_detection_manager.py`, `backend/dual_camera_manager.py`)**
   - Independent Left & Right frame pipelines with frozen hardware USB frame detection (`>2s` identical frames), IoU-based per-leaf track IDs (`L1`, `R1`, ...), canonical states (`HEALTHY`, `DISEASE_DETECTED`, `UNCERTAIN`, `NO_MAIZE_LEAF`, `CAMERA_OFFLINE`, `MODEL_ERROR`), and episode-locked `SprayDecisionEngine` actuation.
   - Raspberry Pi 5 optimization: sequential Left/Right inference scheduling (avoiding core contention) and controlled ONNX intra-op threading (`AGROBOT_ONNX_INTRA_THREADS=2`).

4. **Training Pipeline & Honest Data Limitation (`training/train_v3_pipeline.py`)**
   - Reproducible PyTorch transfer-learning pipeline with class-weighted loss, leak-free split validation, train-only augmentations (rotation, horizontal flip, brightness/contrast/exposure, mild blur, scale/crop, random erasing), early stopping, and ONNX parity verification.
   - Because no additional field images or annotated bounding boxes were present in the repository (4,880 dataset images total, with rare classes capped at 98–100 images / 15 held-out test samples), no fabricated retraining improvement is claimed.

---

## 2. Held-Out Benchmark Comparison (`Maize_Combined_Dataset/test`, `N = 732`)

Measured via `AgroBot-OS/.venv/Scripts/python.exe tests/evaluate_ai_v3.py`:

| Metric | MobileNetV2 FP32 (Selected Stage B) | INT8 Dual-Head (Backup & Leaf Gate) |
|---|---:|---:|
| File Size | 8,915,168 bytes (8.92 MB) | 2,747,016 bytes (2.75 MB) |
| Overall Test Accuracy (`N=732`) | **93.03%** (`681/732`) | 91.53% (`670/732`) |
| Macro F1 | **92.45%** | 89.32% |
| Weighted F1 | **93.17%** | 91.65% |
| Calibration ECE (10-bin) | **0.0219** | 0.0293 |
| Brier Score | **0.1101** | 0.1325 |
| CPU Host Median / P95 Latency (`4`–`2` threads) | **7.97 ms** / 15.03 ms (4-th: 5.28–6.77 ms) | 10.63 ms / 13.11 ms |

### Per-Class Held-Out Metrics (FP32 Stage B)

| Class | Category | Precision | Recall | F1 | FPR | FNR | Support |
|---|---|---:|---:|---:|---:|---:|---:|
| `Common_Rust` | Disease | 0.9945 | 0.9239 | 0.9579 | 0.0019 | 0.0761 | 197 |
| `Fall_Armyworm` | Pest | 1.0000 | 0.8667 | 0.9286 | 0.0000 | 0.1333 | 15 |
| `Grasshopper` | Pest | 0.8824 | 1.0000 | 0.9375 | 0.0028 | 0.0000 | 15 |
| `Healthy` | Healthy | 0.9947 | 0.9894 | 0.9920 | 0.0018 | 0.0106 | 189 |
| `Leaf_Beetle` | Pest | 1.0000 | 0.9333 | 0.9655 | 0.0000 | 0.0667 | 15 |
| `Leaf_Blight` | Disease | 0.9061 | 0.8817 | 0.8937 | 0.0311 | 0.1183 | 186 |
| `Leaf_Spot` | Disease | 0.7778 | 0.9100 | 0.8387 | 0.0411 | 0.0900 | 100 |
| `Maize_Streak_Virus` | Disease | 0.7895 | 1.0000 | 0.8824 | 0.0056 | 0.0000 | 15 |

---

## 3. Phase 10 Validation Matrix (17 Recorded Scenarios, Simulation & Host CPU)

All physical actuators remained safely in simulation mode during validation:

| # | Scenario | V3 State | Condition / Decision | Category | Leaf ROIs | Confidence | Latency |
|---:|---|---|---|---|---:|---:|---:|
| 1 | Healthy maize (`Healthy.jpg`) | `HEALTHY` | `Healthy` | `healthy` | 1 | 99.999% | 33.53 ms |
| 2 | Common rust (`Common_Rust.jpg`) | `DISEASE_DETECTED` | `Common_Rust` | `disease` | 1 | 99.787% | 45.30 ms |
| 3 | Leaf blight (`Leaf_Blight.jpg`) | `UNCERTAIN` | `None` (62.7% < 65% gate; old whole-frame falsely predicted MSV 80.5%) | `uncertain` | 1 | 62.652% | 35.50 ms |
| 4 | Leaf spot (`Leaf_Spot.jpg`) | `DISEASE_DETECTED` | `Leaf_Spot` | `disease` | 1 | 99.906% | 35.71 ms |
| 5 | Maize streak virus (`Maize_Streak_Virus.jpg`) | `DISEASE_DETECTED` | `Maize_Streak_Virus` | `disease` | 1 | 99.938% | 80.18 ms |
| 6 | Fall Armyworm (`Fall_Armyworm.jpg`) | `DISEASE_DETECTED` | `Fall_Armyworm` | `pest` | 1 | 98.424% | 46.22 ms |
| 7 | Grasshopper (`Grasshopper.jpg`) | `DISEASE_DETECTED` | `Grasshopper` | `pest` | 1 | 100.000% | 46.33 ms |
| 8 | Leaf beetle (`Leaf_Beetle.jpg`) | `DISEASE_DETECTED` | `Leaf_Beetle` | `pest` | 1 | 100.000% | 49.06 ms |
| 9 | Non-maize indoor clutter (`640×480` camera) | `NO_MAIZE_LEAF` | `None` | — | 0 | 0.0% | 28.37 ms |
| 10 | Soil/background noise (`640×480` camera) | `NO_MAIZE_LEAF` | `None` | — | 0 | 0.0% | 26.90 ms |
| 11 | Multiple leaves (`Common_Rust` + `Healthy` on soil) | `DISEASE_DETECTED` | `Common_Rust` | `disease` | **2** | 99.716% | 96.46 ms |
| 12 | Partially visible leaf (corner crop `640×480`) | `DISEASE_DETECTED` | `Common_Rust` | `disease` | 1 | 99.702% | 63.76 ms |
| 13 | Motion-blurred diseased leaf (`blur_rust`) | `UNCERTAIN` | Rejected by blur quality gate | — | 1 | 0.0% | 7.58 ms |
| 14 | Low-light diseased leaf (`dark_rust_25pct`) | `UNCERTAIN` | Rejected by brightness quality gate | — | 1 | 0.0% | 7.30 ms |
| 15–17 | Dual-camera Left (`diseased`) + Right (`healthy`) → Spray Engine | L: `DISEASE_DETECTED` / R: `HEALTHY` | Decision `LEFT` (`left_pump=True`, `right_pump=False`) | — | — | — | — |

---

## 4. Automated Software Test Results & Pending Field Items

- **Backend pytest suite (`tests/`):** Verified against updated AI 3.0 Stage A + Stage B pipeline (`test_agrobot.py`, `test_dual_camera_precision.py`, `test_ai_v3_pipeline.py`).
- **Frontend verification:** TypeScript (`npx tsc --noEmit`) + production bundle (`npm run build`).
- **Pending physical-hardware & field validation (NOT claimed as passed):**
  - Actual Raspberry Pi 5 ARM64 FPS, CPU %, RAM, and SoC temperature under sustained dual USB `640×480` streaming.
  - Real sunlight/wind field validation on live maize plots and annotated field leaf bounding boxes (`YOLO` training if labeled field imagery is collected).
  - Bench testing with real Arduino Uno, 2× L298N, 4 DC motors, 2 pumps, and 2 LEDs with water-only spray load.
