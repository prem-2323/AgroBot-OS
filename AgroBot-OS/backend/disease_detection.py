"""AgroBot AI 3.0 two-stage maize leaf localization and disease/pest classification engine."""
import json
import threading
import time
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from typing import Any, Dict, List, Optional

import cv2
import numpy as np
import onnxruntime as ort
from PIL import Image, ImageOps

from config import settings
from database import Database
from leaf_localizer import ImageQualityMetrics, LeafLocalizer, LeafROI

SIZE = 224
MEAN = np.array([0.485, 0.456, 0.406], np.float32)
STD = np.array([0.229, 0.224, 0.225], np.float32)

DEFAULT_CATEGORIES: Dict[str, str] = {
    "Common_Rust": "disease",
    "Fall_Armyworm": "pest",
    "Grasshopper": "pest",
    "Healthy": "healthy",
    "Leaf_Beetle": "pest",
    "Leaf_Blight": "disease",
    "Leaf_Spot": "disease",
    "Maize_Streak_Virus": "disease",
}


class DiseaseDetector:
    """Two-stage inference: Stage A Foliage ROI Localizer + Stage B FP32 classifier & INT8 leaf verifier."""

    def __init__(self, db: Database) -> None:
        self._db = db
        self._lock = threading.Lock()
        self._fp32_session: Optional[ort.InferenceSession] = None
        self._fp32_input: str = "input"
        self._int8_session: Optional[ort.InferenceSession] = None
        self._int8_input: str = "image"
        self._int8_is_dual: bool = True

        self._config: Dict[str, Any] = {}
        self.model_loaded: bool = False
        self.model_name: str = ""
        self.model_variant: str = "fp32"
        self.model_load_ms: float = 0.0
        self.last_result: Optional[Dict[str, Any]] = None

        self.localizer = LeafLocalizer(
            min_blur=settings.ai_min_blur_score,
            min_brightness=settings.ai_min_brightness,
            max_leaves=settings.ai_max_leaves_per_frame,
        )

        settings.captures_dir.mkdir(parents=True, exist_ok=True)
        try:
            self._load_model()
        except Exception as exc:
            self._db.add_event("ERROR", "ai", f"Failed to initialize inference: {exc}")

    def _build_session(self, path: Path) -> ort.InferenceSession:
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = max(1, int(settings.onnx_intra_threads))
        opts.inter_op_num_threads = 1
        opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        return ort.InferenceSession(str(path), opts, providers=["CPUExecutionProvider"])

    def _load_model(self) -> None:
        t0 = time.perf_counter()
        model_json_path = settings.models_dir / "model.json"
        if model_json_path.exists():
            self._config = json.loads(model_json_path.read_text(encoding="utf-8"))
        else:
            labels_path = settings.models_dir / "labels.txt"
            classes = labels_path.read_text(encoding="utf-8").splitlines() if labels_path.exists() else []
            self._config = {"classes": classes, "leaf_threshold": 0.11861196160316467}

        fp32_name = self._config.get("model", "agrobot_v2_mobilenetv2_fp32.onnx")
        int8_name = self._config.get("backup_int8_model", "maize_leaf_int8.onnx")

        fp32_path = settings.models_dir / fp32_name
        int8_path = settings.models_dir / int8_name

        # Fallback if model.json points to INT8 only
        if not fp32_path.exists() and fp32_name == "maize_leaf_int8.onnx":
            alt_fp32 = settings.models_dir / "agrobot_v2_mobilenetv2_fp32.onnx"
            if alt_fp32.exists():
                fp32_path = alt_fp32
        elif fp32_name == "maize_leaf_int8.onnx":
            int8_path = fp32_path

        if fp32_path.exists() and fp32_path.name != int8_name and settings.ai_model_variant != "int8":
            self._fp32_session = self._build_session(fp32_path)
            self._fp32_input = self._fp32_session.get_inputs()[0].name

        if int8_path.exists():
            self._int8_session = self._build_session(int8_path)
            self._int8_input = self._int8_session.get_inputs()[0].name
            self._int8_is_dual = len(self._int8_session.get_outputs()) >= 2

        if self._fp32_session is not None:
            self.model_loaded = True
            self.model_name = fp32_path.name
            self.model_variant = "fp32"
        elif self._int8_session is not None:
            self.model_loaded = True
            self.model_name = int8_path.name
            self.model_variant = "int8"
        else:
            self._db.add_event("ERROR", "ai", f"No ONNX model found in {settings.models_dir}")
            return

        self.model_load_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        self._db.add_event(
            "INFO",
            "ai",
            f"AI 3.0 loaded primary={self.model_name} ({self.model_variant}), "
            f"verifier={int8_path.name if self._int8_session else 'none'} in {self.model_load_ms}ms",
        )

    def _category_for(self, condition: Optional[str]) -> Optional[str]:
        if not condition:
            return None
        cats = self._config.get("class_categories", DEFAULT_CATEGORIES)
        return cats.get(condition, "disease")

    @staticmethod
    def _preprocess_pil(img: Image.Image) -> np.ndarray:
        rgb = ImageOps.exif_transpose(img).convert("RGB")
        rgb = rgb.resize((SIZE, SIZE), Image.Resampling.BILINEAR)
        pixels = np.asarray(rgb, dtype=np.float32) / 255.0
        return np.ascontiguousarray(((pixels - MEAN) / STD).transpose(2, 0, 1))

    @staticmethod
    def _preprocess_bgr(frame: np.ndarray) -> np.ndarray:
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        return DiseaseDetector._preprocess_pil(Image.fromarray(rgb))

    def _run_tensor(self, tensor: np.ndarray) -> Dict[str, Any]:
        """Run Stage B tensor classification + leaf-presence check on a single 224x224 tensor."""
        if not self.model_loaded:
            return {"status": "error", "v3_state": "MODEL_ERROR", "reason": "model_not_loaded"}

        channel_ranges = np.ptp(tensor, axis=(1, 2)) * STD
        if channel_ranges.max() <= 2.0 / 255.0:
            return {
                "status": "no_maize_leaf",
                "v3_state": "NO_MAIZE_LEAF",
                "reason": "featureless_frame",
                "confidence": 0.0,
            }

        t0 = time.perf_counter()
        leaf_score: Optional[float] = None
        int8_probs: Optional[np.ndarray] = None
        fp32_probs: Optional[np.ndarray] = None

        with self._lock:
            if self._int8_session is not None:
                outs = self._int8_session.run(None, {self._int8_input: tensor[None]})
                if self._int8_is_dual and len(outs) >= 2:
                    int8_probs = outs[0][0]
                    leaf_score = float(outs[1].item())
                else:
                    int8_probs = outs[0][0]
            if self._fp32_session is not None:
                fp32_outs = self._fp32_session.run(None, {self._fp32_input: tensor[None]})
                fp32_probs = fp32_outs[0][0]

        latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)

        leaf_threshold = float(self._config.get("leaf_threshold", 0.11861196160316467))
        if leaf_score is not None and leaf_score < leaf_threshold:
            return {
                "status": "no_maize_leaf",
                "v3_state": "NO_MAIZE_LEAF",
                "condition": None,
                "category": None,
                "confidence": 0.0,
                "maize_leaf_score": round(leaf_score, 5),
                "latency_ms": latency_ms,
                "reason": "Below maize leaf presence threshold",
            }

        raw_scores = fp32_probs if fp32_probs is not None else int8_probs
        if raw_scores is None:
            return {"status": "error", "v3_state": "MODEL_ERROR", "reason": "empty_model_output"}

        if np.all(raw_scores >= 0) and np.isclose(raw_scores.sum(), 1.0, atol=1e-3):
            probs = raw_scores
        else:
            exp = np.exp(raw_scores - np.max(raw_scores))
            probs = exp / exp.sum()

        classes = self._config.get("classes", [])
        order = np.argsort(probs)[::-1][:3]
        predictions = [
            {
                "condition": classes[i] if i < len(classes) else f"class_{i}",
                "category": self._category_for(classes[i] if i < len(classes) else None),
                "confidence": round(float(probs[i]), 5),
            }
            for i in order
        ]
        best = predictions[0]
        confident = best["confidence"] >= settings.confidence_threshold
        cond = best["condition"] if confident else None
        cat = self._category_for(cond) if cond else "uncertain"
        v3_state = (
            "UNCERTAIN"
            if not confident
            else ("HEALTHY" if cond == "Healthy" else "DISEASE_DETECTED")
        )
        return {
            "status": "maize_leaf" if confident else "uncertain",
            "v3_state": v3_state,
            "condition": cond,
            "category": cat,
            "confidence": best["confidence"],
            "top_predictions": predictions,
            "maize_leaf_score": round(leaf_score, 5) if leaf_score is not None else None,
            "latency_ms": latency_ms,
            "confidence_threshold": settings.confidence_threshold,
            "model_variant": self.model_variant,
            "reason": None if confident else "Below the configured confidence threshold",
        }

    def _inspect_localized(
        self,
        frame_bgr: np.ndarray,
        source: str,
        save_capture: bool,
        notes: str,
        camera_side: str,
        log_to_db: bool,
        update_last_result: bool,
    ) -> Dict[str, Any]:
        if not self.model_loaded:
            return {
                "status": "error",
                "v3_state": "MODEL_ERROR",
                "condition": None,
                "category": None,
                "confidence": 0.0,
                "leaf_count": 0,
                "leaves": [],
                "reason": "ONNX model not loaded",
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }

        t_total0 = time.perf_counter()
        quality, rois = self.localizer.localize(frame_bgr, source=source)

        if not rois:
            result = {
                "status": "no_maize_leaf",
                "v3_state": "NO_MAIZE_LEAF",
                "condition": None,
                "category": None,
                "confidence": 0.0,
                "top_predictions": [],
                "maize_leaf_score": 0.0,
                "latency_ms": round((time.perf_counter() - t_total0) * 1000.0, 2),
                "confidence_threshold": settings.confidence_threshold,
                "model_variant": self.model_variant,
                "localization_method": "prototype_foliage_roi",
                "quality": quality.to_dict(),
                "leaf_count": 0,
                "leaves": [],
                "reason": "No maize foliage ROI detected",
            }
            return self._finalize_record(
                frame_bgr, result, save_capture, notes, camera_side, source, log_to_db, update_last_result
            )

        # Reject blurry / dark / featureless camera frames cleanly rather than misclassifying as Healthy
        if source == "camera" and not quality.quality_ok:
            result: Dict[str, Any] = {
                "status": "uncertain",
                "v3_state": "UNCERTAIN",
                "condition": None,
                "category": "uncertain",
                "confidence": 0.0,
                "top_predictions": [],
                "maize_leaf_score": None,
                "latency_ms": round((time.perf_counter() - t_total0) * 1000.0, 2),
                "confidence_threshold": settings.confidence_threshold,
                "model_variant": self.model_variant,
                "localization_method": "prototype_foliage_roi",
                "quality": quality.to_dict(),
                "leaf_count": len(rois),
                "leaves": [],
                "reason": f"Image quality check failed: {quality.reason}",
            }
            return self._finalize_record(
                frame_bgr, result, save_capture, notes, camera_side, source, log_to_db, update_last_result
            )

        leaf_results: List[Dict[str, Any]] = []
        valid_leaves: List[Dict[str, Any]] = []

        for roi in rois:
            tensor = self._preprocess_bgr(roi.crop_bgr)
            res = self._run_tensor(tensor)
            roi_ok = True
            if source == "camera" and roi.blur_score < settings.ai_min_blur_score * 0.7:
                roi_ok = False
                res = {
                    **res,
                    "status": "uncertain",
                    "v3_state": "UNCERTAIN",
                    "condition": None,
                    "category": "uncertain",
                    "reason": "ROI out of focus",
                }
            entry: Dict[str, Any] = {
                "leaf_index": roi.leaf_index,
                "bbox": roi.bbox,
                "normalized_bbox": roi.normalized_bbox,
                "area_ratio": roi.area_ratio,
                "foliage_ratio": roi.foliage_ratio,
                "blur_score": roi.blur_score,
                "brightness": roi.brightness,
                "quality_ok": roi_ok and quality.quality_ok,
                "is_fallback_full_frame": roi.is_fallback_full_frame,
                "status": res.get("status", "uncertain"),
                "v3_state": res.get("v3_state", "UNCERTAIN"),
                "condition": res.get("condition"),
                "category": res.get("category"),
                "confidence": res.get("confidence", 0.0),
                "maize_leaf_score": res.get("maize_leaf_score"),
                "top_predictions": res.get("top_predictions", []),
                "latency_ms": res.get("latency_ms"),
                "reason": res.get("reason"),
            }
            if entry["v3_state"] != "NO_MAIZE_LEAF":
                leaf_results.append(entry)
                valid_leaves.append(entry)
            else:
                leaf_results.append(entry)

        total_latency_ms = round((time.perf_counter() - t_total0) * 1000.0, 2)

        # Safety-first aggregation without blind confidence averaging:
        # Disease/pest > Uncertain > Healthy > No maize leaf
        diseased_leaves = [l for l in valid_leaves if l["v3_state"] == "DISEASE_DETECTED"]
        uncertain_leaves = [l for l in valid_leaves if l["v3_state"] == "UNCERTAIN"]
        healthy_leaves = [l for l in valid_leaves if l["v3_state"] == "HEALTHY"]

        if diseased_leaves:
            primary = max(diseased_leaves, key=lambda l: float(l.get("confidence") or 0.0))
            agg_status = "maize_leaf"
            agg_v3 = "DISEASE_DETECTED"
            agg_reason = (
                f"{len(diseased_leaves)}/{len(valid_leaves)} maize leaf ROI(s) show "
                f"{primary['condition']} ({primary['category']})"
            )
        elif uncertain_leaves:
            primary = max(uncertain_leaves, key=lambda l: float(l.get("confidence") or 0.0))
            agg_status = "uncertain"
            agg_v3 = "UNCERTAIN"
            agg_reason = primary.get("reason") or "Leaf prediction below confidence threshold"
        elif healthy_leaves:
            primary = max(healthy_leaves, key=lambda l: float(l.get("confidence") or 0.0))
            agg_status = "maize_leaf"
            agg_v3 = "HEALTHY"
            agg_reason = f"{len(healthy_leaves)}/{len(valid_leaves)} maize leaf ROI(s) healthy"
        else:
            max_leaf_score = max(
                (float(l.get("maize_leaf_score") or 0.0) for l in leaf_results),
                default=0.0,
            )
            result = {
                "status": "no_maize_leaf",
                "v3_state": "NO_MAIZE_LEAF",
                "condition": None,
                "category": None,
                "confidence": 0.0,
                "top_predictions": [],
                "maize_leaf_score": round(max_leaf_score, 5),
                "latency_ms": total_latency_ms,
                "confidence_threshold": settings.confidence_threshold,
                "model_variant": self.model_variant,
                "localization_method": "prototype_foliage_roi",
                "quality": quality.to_dict(),
                "leaf_count": 0,
                "leaves": leaf_results,
                "reason": "Localized foliage rejected by maize leaf presence head",
            }
            return self._finalize_record(
                frame_bgr, result, save_capture, notes, camera_side, source, log_to_db, update_last_result
            )

        result = {
            "status": agg_status,
            "v3_state": agg_v3,
            "condition": primary.get("condition"),
            "category": primary.get("category"),
            "confidence": primary.get("confidence", 0.0),
            "top_predictions": primary.get("top_predictions", []),
            "maize_leaf_score": primary.get("maize_leaf_score"),
            "latency_ms": total_latency_ms,
            "confidence_threshold": settings.confidence_threshold,
            "model_variant": self.model_variant,
            "localization_method": "prototype_foliage_roi",
            "quality": quality.to_dict(),
            "leaf_count": len(valid_leaves),
            "leaves": valid_leaves,
            "reason": agg_reason if agg_v3 != "HEALTHY" else None,
        }
        return self._finalize_record(
            frame_bgr, result, save_capture, notes, camera_side, source, log_to_db, update_last_result
        )

    def _finalize_record(
        self,
        frame_bgr: np.ndarray,
        result: Dict[str, Any],
        save_capture: bool,
        notes: str,
        camera_side: str,
        source: str,
        log_to_db: bool,
        update_last_result: bool,
    ) -> Dict[str, Any]:
        image_rel_path: Optional[str] = None
        if save_capture:
            ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_%f")
            prefix = "upload" if source == "upload" else "leaf"
            filename = f"{prefix}_{camera_side}_{ts}.jpg"
            cv2.imwrite(str(settings.captures_dir / filename), frame_bgr)
            image_rel_path = f"/captures/{filename}"

        inspection_id: Optional[int] = None
        if log_to_db:
            inspection_id = self._db.add_inspection(
                status=result.get("status", "unknown"),
                condition=result.get("condition"),
                confidence=result.get("confidence"),
                maize_leaf_score=result.get("maize_leaf_score"),
                image_path=image_rel_path,
                notes=notes,
                latency_ms=result.get("latency_ms"),
                source=source,
                simulation=settings.simulation_mode,
                camera_side=camera_side,
            )

        result["inspection_id"] = inspection_id
        result["image_path"] = image_rel_path
        result["timestamp"] = datetime.now(timezone.utc).isoformat()
        result["simulation"] = settings.simulation_mode
        result["source"] = source
        result["camera_side"] = camera_side
        if update_last_result:
            self.last_result = result
        return result

    def inspect_bgr_frame(
        self,
        frame: np.ndarray,
        save_capture: bool = True,
        notes: str = "",
        camera_side: str = "left",
        source: str = "camera",
        log_to_db: bool = True,
        update_last_result: bool = True,
    ) -> Dict[str, Any]:
        return self._inspect_localized(
            frame_bgr=frame,
            source=source,
            save_capture=save_capture,
            notes=notes,
            camera_side=camera_side,
            log_to_db=log_to_db,
            update_last_result=update_last_result,
        )

    def inspect_image_bytes(
        self,
        data: bytes,
        save_capture: bool = True,
        camera_side: str = "left",
    ) -> Dict[str, Any]:
        with Image.open(BytesIO(data)) as img:
            rgb = ImageOps.exif_transpose(img).convert("RGB")
            bgr = cv2.cvtColor(np.asarray(rgb), cv2.COLOR_RGB2BGR)
        return self._inspect_localized(
            frame_bgr=bgr,
            source="upload",
            save_capture=save_capture,
            notes="Uploaded image inspection",
            camera_side=camera_side,
            log_to_db=True,
            update_last_result=True,
        )
