# AgroBot AI 3.0 — Phase 1 Diagnostic Report

Generated on branch `feature/agrobot-ai-detection-v3` from live inspection of the codebase, packaged ONNX models, `Maize_Combined_Dataset`, and host runtime benchmarks.

---

## 1. Inspected Artifacts & Model Specifications

| Artifact | Purpose | Input Tensor | Output Tensor(s) | File Size |
|---|---|---|---|---:|
| `model/agrobot_v2_mobilenetv2_fp32.onnx` | Original MobileNetV2 FP32 8-class classifier | `input`: `float32[batch, 3, 224, 224]` | `probabilities`: `float32[batch, 8]` | 8,915,168 B |
| `AgroBot-OS/models/maize_leaf_int8.onnx` | V2 QDQ-INT8 dual-head classifier + presence head | `image`: `float32[1, 3, 224, 224]` | `conditions`: `float32[1, 8]`, `maize_leaf`: `float32[1, 1]` | 2,747,016 B |
| `model/maize_combined_mobilenetv2.pt` | Source PyTorch MobileNetV2 weights | — | — | 9,186,840 B |
| `AgroBot-OS/models/labels.txt` / `model.json` | 8-class index map & validation leaf threshold (`0.11861196160316467`) | — | — | — |

### Verified Preprocessing & Tensor Contract
1. **Color space:** Camera captures `BGR` (`cv2.VideoCapture` / `DualCameraManager`) → converted via `cv2.cvtColor(..., cv2.COLOR_BGR2RGB)` or `ImageOps.exif_transpose(img).convert("RGB")`.
2. **Resizing:** Original `evaluate_models.py` and `build_model.py` used `PIL.Image.Resampling.BILINEAR` directly to `(224, 224)`. Replacing PIL bilinear with OpenCV `cv2.INTER_LINEAR` slightly reduces held-out accuracy on FP32 (`681/732 = 93.03%` vs `679/732 = 92.76%`), so exact PIL bilinear resampling is retained inside each localized crop.
3. **Normalization:** `[0, 255]` → `float32 / 255.0`, ImageNet channel normalization `mean = [0.485, 0.456, 0.406]`, `std = [0.229, 0.224, 0.225]`, NCHW layout `[1, 3, 224, 224]`.
4. **Class Index Mapping (unchanged):**
   - **Foliar Diseases (4):** `[0] Common_Rust`, `[5] Leaf_Blight`, `[6] Leaf_Spot`, `[7] Maize_Streak_Virus`
   - **Pests (3):** `[1] Fall_Armyworm`, `[2] Grasshopper`, `[4] Leaf_Beetle`
   - **Healthy (1):** `[3] Healthy`
5. **Thresholds:** Original `leaf_threshold = 0.11861196160316467`; runtime disease confidence threshold = `0.65`.

---

## 2. Dataset Audit (`Maize_Combined_Dataset`)

- **Total images:** `4,880` across `8` classes (`train: 3,415`, `val: 733`, `test: 732`). Zero SHA-256 mismatches (`4,880/4,880` verified) and `0` cross-split group leakage.
- **Bounding-box annotations:** **None.** Zero YOLO `.txt`, Pascal VOC `.xml`, or COCO `.json` annotation files exist in `Maize_Combined_Dataset`; `metadata.csv` holds image-level labels only. Therefore, a supervised object detector (YOLO) cannot be trained from this dataset without first annotating leaf bounding boxes on multi-leaf field frames.
- **Class imbalance:** Dominant classes (`Common_Rust` 1,306; `Healthy` 1,260; `Leaf_Blight` 1,244; `Leaf_Spot` 672) outnumber rare pest/viral classes (`Maize_Streak_Virus` 98 / 15 test; `Fall_Armyworm` 100 / 15; `Grasshopper` 100 / 15; `Leaf_Beetle` 100 / 15) by ~13:1.
- **Near-duplicates & label conflicts:** `18` perceptual-hash near-duplicate pairs and `6` cross-class exact/near-duplicate conflict entries in `conflicting_labels_review.csv` (`Leaf_Blight` vs `Leaf_Spot`).

---

## 3. Empirical Baseline Comparison (`N = 732` Held-Out Test Set)

Measured with `ONNX Runtime 1.32.0` (`CPUExecutionProvider`, 4 threads) on identical `PIL.Image.Resampling.BILINEAR` preprocessing:

| Metric | MobileNetV2 FP32 | INT8 Dual-Head | Delta (FP32 − INT8) |
|---|---:|---:|---:|
| Top-1 Accuracy | **93.03%** (`681/732`) | 91.53% (`670/732`) / 91.67% (`671/732` in `evaluate_models.py`) | **+1.50%** |
| Macro F1 | **0.9245** | 0.8932 | **+0.0313** |
| Weighted F1 | **0.9317** | 0.9165 | **+0.0152** |
| ECE (10-bin calibration) | **0.0219** | 0.0293 | **−0.0074 (better)** |
| Brier Score | **0.1101** | 0.1325 | **−0.0224 (better)** |
| Median CPU Latency (host) | **6.77 ms** (P95 `7.23 ms`) | 12.68 ms (P95 `13.73 ms`) | **1.87× faster** |
| Per-class `Fall_Armyworm` F1 / Recall | **0.9286** / 86.67% | 0.7692 / **66.67%** (33.3% FNR) | **+0.1594 F1** |
| Per-class `Leaf_Spot` F1 / Recall | **0.8387** / 91.00% | 0.7923 / 82.00% (18.0% FNR) | **+0.0464 F1** |

*Note on accuracy discrepancy vs `AI_MODEL_REPORT.md`: `evaluate_models.py` reported `671/732` (`91.67%`) on INT8 using PIL tensor input, whereas raw `cv2.imdecode`→`PIL` in the diagnostic script produced `670/732` (`91.53%`) due to JPEG decode minor pixel rounding on 1 boundary image. Both show identical trends.*

---

## 4. Confirmed Root Causes of Live Camera Misclassification

Diagnostic tests against synthetic rover-camera edge cases (`640×480` soil, indoor background, multi-leaf frame, low light, and Gaussian motion blur) and the live laptop webcam exposed five actual failure mechanisms:

1. **Image-level classifier receives whole `640×480` scene without leaf localization (`multi_leaf_in_soil`):**
   - Directly resizing a `640×480` multi-leaf frame containing one `Common_Rust` leaf + one `Healthy` leaf + brown soil background to `224×224` squashes aspect ratio by 25% and blends soil and leaves together.
   - **Observed failure:** INT8 predicted **`Healthy` (`0.862`)**, completely missing the infected leaf (false negative). FP32 output dropped to `Common_Rust (0.583)` (below the `0.65` threshold → uncertain).
2. **Permissive out-of-distribution `leaf_threshold = 0.1186` accepts soil and indoor clutter:**
   - The INT8 `maize_leaf` presence head was trained only against `beans` + `ImageNet-10`, not agricultural soil, stubble, or indoor webcam walls.
   - **Observed failure:** Synthetic brown `soil_noise` scored `maize_leaf = 0.5455` (`4.6×` threshold) and classified as **`Healthy (0.998)`** (INT8) / **`Common_Rust (0.998)`** (FP32). Live indoor laptop webcam also scored `maize_leaf = 0.7133` → **`Healthy (0.757)`**.
3. **INT8 quantization degrades low-light accuracy & CPU speed:**
   - On `dark_rust_25pct` (25% brightness `Common_Rust`), INT8 flipped to **`Healthy (0.592)`**, whereas FP32 cleanly preserved **`Common_Rust (0.956)`**.
   - On CPU (`ONNX Runtime 1.32.0`), QDQ INT8 runs nearly **2× slower** (`12.68 ms` vs `6.77 ms` for FP32).
4. **No image quality gate (motion blur / underexposure / overexposure):**
   - On `blur_rust` (Gaussian motion blur smoothing pustules), **both** INT8 (`0.872`) and FP32 (`0.912`) misclassified blurred `Common_Rust` as **`Healthy`**. Without blur/illumination gating, a moving rover turns blurred diseased leaves into false `Healthy` readings.
5. **No multi-leaf tracking or category differentiation:**
   - Single-box whole-frame predictions cannot return per-leaf bounding boxes, leaf counts, or separate foliar disease (`Common_Rust`, `Leaf_Blight`, `Leaf_Spot`, `Maize_Streak_Virus`) from pest detections (`Fall_Armyworm`, `Grasshopper`, `Leaf_Beetle`).

---

## 5. Required Architecture Corrections (AI 3.0)

1. **Stage A — Prototype Foliage ROI Localizer & Image Quality Gate (`backend/leaf_localizer.py`):** Explicitly documented prototype computer-vision foliage ROI + blur/brightness/contrast gate (no fabricated YOLO training without annotations). Isolates individual leaf bounding boxes in original `640×480` coordinates, rejects blurry/dark/featureless frames, and blocks soil/indoor clutter with zero foliar structure.
2. **Stage B — FP32 Primary Classifier + INT8 Verification (`backend/disease_detection.py`):** Retain `maize_leaf_int8.onnx` as backup/auxiliary presence check, promote verified `agrobot_v2_mobilenetv2_fp32.onnx` (`93.03%` accuracy, `6.77 ms` CPU, better calibration & low-light resilience) as primary Stage B per-leaf classifier, run per-ROI inference on each localized leaf crop with aspect-safe framing, distinguish diseases vs pests, and enforce safety-first multi-leaf aggregation.
