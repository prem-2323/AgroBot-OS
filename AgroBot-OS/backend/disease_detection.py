"""ONNX maize leaf disease classification engine (reuses AgroBot INT8/FP32 models)."""
import json
import threading
import time
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from typing import Any, Dict, Optional

import cv2
import numpy as np
import onnxruntime as ort
from PIL import Image, ImageOps

from config import settings
from database import Database

SIZE = 224
MEAN = np.array([0.485, 0.456, 0.406], np.float32)
STD = np.array([0.229, 0.224, 0.225], np.float32)


class DiseaseDetector:
    def __init__(self, db: Database) -> None:
        self._db = db
        self._lock = threading.Lock()
        self._session: Optional[ort.InferenceSession] = None
        self._config: Dict[str, Any] = {}
        self._is_dual_head: bool = True
        self._input_name: str = "image"
        self.model_loaded: bool = False
        self.model_name: str = ""
        self.last_result: Optional[Dict[str, Any]] = None

        settings.captures_dir.mkdir(parents=True, exist_ok=True)
        try:
            self._load_model()
        except Exception as exc:
            self._db.add_event("ERROR", "ai", f"Failed to initialize inference: {exc}")

    def _load_model(self) -> None:
        model_json_path = settings.models_dir / "model.json"
        if model_json_path.exists():
            self._config = json.loads(model_json_path.read_text(encoding="utf-8"))
            model_path = settings.models_dir / self._config.get("model", "maize_leaf_int8.onnx")
        else:
            labels_path = settings.models_dir / "labels.txt"
            classes = labels_path.read_text(encoding="utf-8").splitlines() if labels_path.exists() else []
            self._config = {"classes": classes, "leaf_threshold": 0.1186}
            model_path = settings.models_dir / "maize_leaf_int8.onnx"

        if not model_path.exists():
            self._db.add_event("ERROR", "ai", f"ONNX model not found at {model_path}")
            return

        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 4
        opts.inter_op_num_threads = 1
        self._session = ort.InferenceSession(str(model_path), opts, providers=["CPUExecutionProvider"])
        inputs = self._session.get_inputs()
        outputs = self._session.get_outputs()
        self._input_name = inputs[0].name
        self._is_dual_head = len(outputs) >= 2
        self.model_loaded = True
        self.model_name = model_path.name
        self._db.add_event("INFO", "ai", f"Loaded ONNX model {self.model_name} (dual_head={self._is_dual_head})")

    @staticmethod
    def _preprocess_pil(img: Image.Image) -> np.ndarray:
        rgb = ImageOps.exif_transpose(img).convert("RGB")
        rgb = rgb.resize((SIZE, SIZE), Image.Resampling.BILINEAR)
        pixels = np.asarray(rgb, dtype=np.float32) / 255.0
        return np.ascontiguousarray(((pixels - MEAN) / STD).transpose(2, 0, 1))

    @staticmethod
    def _preprocess_bgr(frame: np.ndarray) -> np.ndarray:
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        pil_img = Image.fromarray(rgb)
        return DiseaseDetector._preprocess_pil(pil_img)

    def _run_tensor(self, tensor: np.ndarray) -> Dict[str, Any]:
        if not self._session:
            return {"status": "error", "reason": "model_not_loaded"}

        channel_ranges = np.ptp(tensor, axis=(1, 2)) * STD
        if channel_ranges.max() <= 2.0 / 255.0:
            return {"status": "no_maize_leaf", "reason": "featureless_frame", "confidence": 0.0}

        t0 = time.perf_counter()
        with self._lock:
            outputs = self._session.run(None, {self._input_name: tensor[None]})
        latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)

        classes = self._config.get("classes", [])
        if self._is_dual_head:
            conditions, leaf = outputs[0], outputs[1]
            leaf_score = float(leaf.item())
            if leaf_score < float(self._config.get("leaf_threshold", 0.1186)):
                return {
                    "status": "no_maize_leaf",
                    "condition": None,
                    "confidence": 0.0,
                    "maize_leaf_score": round(leaf_score, 5),
                    "latency_ms": latency_ms,
                }
            probs = conditions[0]
        else:
            logits = outputs[0][0]
            if np.all(logits >= 0) and np.isclose(logits.sum(), 1.0, atol=1e-3):
                probs = logits
            else:
                exp = np.exp(logits - np.max(logits))
                probs = exp / exp.sum()
            leaf_score = None
        order = np.argsort(probs)[::-1][:3]
        predictions = [{"condition": classes[i] if i < len(classes) else f"class_{i}",
                        "confidence": round(float(probs[i]), 5)} for i in order]
        best = predictions[0]
        confident = best["confidence"] >= settings.confidence_threshold
        return {
            "status": "maize_leaf" if confident else "uncertain",
            "condition": best["condition"] if confident else None,
            "confidence": best["confidence"],
            "top_predictions": predictions,
            "maize_leaf_score": round(leaf_score, 5) if leaf_score is not None else None,
            "latency_ms": latency_ms,
            "confidence_threshold": settings.confidence_threshold,
            "reason": None if confident else "Below the configured confidence threshold",
        }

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
        tensor = self._preprocess_bgr(frame)
        result = self._run_tensor(tensor)

        image_rel_path: Optional[str] = None
        if save_capture:
            ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_%f")
            filename = f"leaf_{camera_side}_{ts}.jpg"
            out_path = settings.captures_dir / filename
            cv2.imwrite(str(out_path), frame)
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

    def inspect_image_bytes(
        self,
        data: bytes,
        save_capture: bool = True,
        camera_side: str = "left",
    ) -> Dict[str, Any]:
        with Image.open(BytesIO(data)) as img:
            tensor = self._preprocess_pil(img)
            rgb = ImageOps.exif_transpose(img).convert("RGB")
            bgr = cv2.cvtColor(np.asarray(rgb), cv2.COLOR_RGB2BGR)

        result = self._run_tensor(tensor)
        image_rel_path: Optional[str] = None
        if save_capture:
            ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_%f")
            filename = f"upload_{camera_side}_{ts}.jpg"
            cv2.imwrite(str(settings.captures_dir / filename), bgr)
            image_rel_path = f"/captures/{filename}"

        inspection_id = self._db.add_inspection(
            status=result.get("status", "unknown"),
            condition=result.get("condition"),
            confidence=result.get("confidence"),
            maize_leaf_score=result.get("maize_leaf_score"),
            image_path=image_rel_path,
            notes="Uploaded image inspection",
            latency_ms=result.get("latency_ms"),
            source="upload",
            simulation=settings.simulation_mode,
            camera_side=camera_side,
        )
        result["inspection_id"] = inspection_id
        result["image_path"] = image_rel_path
        result["timestamp"] = datetime.now(timezone.utc).isoformat()
        result["simulation"] = settings.simulation_mode
        result["source"] = "upload"
        result["camera_side"] = camera_side
        self.last_result = result
        return result
