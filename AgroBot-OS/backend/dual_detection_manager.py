"""Independent LEFT and RIGHT camera maize disease detection & stability tracking."""
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
import threading
import time
from typing import Any, Dict, List, Optional

from config import settings
from database import Database
from disease_detection import DiseaseDetector
from dual_camera_manager import DualCameraManager


@dataclass
class SideDetectionState:
    camera_side: str
    camera_healthy: bool = False
    status: str = "camera_offline"  # healthy | diseased | uncertain | no_maize_leaf | camera_offline
    raw_status: str = "camera_offline"
    condition: Optional[str] = None
    confidence: float = 0.0
    maize_leaf_score: Optional[float] = None
    top_predictions: List[Dict[str, Any]] = field(default_factory=list)
    latency_ms: Optional[float] = None
    timestamp: Optional[str] = None
    consecutive_disease_frames: int = 0
    stable_disease_confirmed: bool = False
    episode_id: int = 0
    episode_active: bool = False
    episode_condition: Optional[str] = None
    last_frame_seq: int = -1
    inspection_id: Optional[int] = None
    image_path: Optional[str] = None
    reason: Optional[str] = None


class DualDetectionManager:
    """Runs the existing ONNX DiseaseDetector independently on LEFT and RIGHT cameras."""

    def __init__(
        self,
        cameras: DualCameraManager,
        detector: DiseaseDetector,
        db: Database,
    ) -> None:
        self._cameras = cameras
        self._detector = detector
        self._db = db
        self._lock = threading.Lock()
        self._states: Dict[str, SideDetectionState] = {
            "left": SideDetectionState(camera_side="left"),
            "right": SideDetectionState(camera_side="right"),
        }
        self._last_db_log_at: Dict[str, float] = {"left": 0.0, "right": 0.0}
        self._last_logged_key: Dict[str, tuple] = {"left": (), "right": ()}

    def get_side_status(self, side: str) -> Dict[str, Any]:
        s = side.lower().strip()
        if s not in self._states:
            raise ValueError(f"Invalid side '{side}'")
        cam_status = self._cameras.get_channel(s).get_status()
        with self._lock:
            st = self._states[s]
            if not cam_status["healthy"]:
                # Never treat a missing/disconnected camera as healthy
                st.camera_healthy = False
                st.status = "camera_offline"
                st.raw_status = "camera_offline"
                st.condition = None
                st.confidence = 0.0
                st.consecutive_disease_frames = 0
                st.stable_disease_confirmed = False
                st.episode_active = False
                st.episode_condition = None
                st.reason = cam_status["last_error"] or "Camera offline"
            else:
                st.camera_healthy = True
                if st.status == "camera_offline":
                    st.status = "uncertain"
                    st.raw_status = "awaiting_scan"
                    st.reason = "Camera online · awaiting inspection"
            return asdict(st)

    def get_all_status(self) -> Dict[str, Any]:
        return {
            "left": self.get_side_status("left"),
            "right": self.get_side_status("right"),
            "confidence_threshold": settings.confidence_threshold,
            "stability_frames_required": settings.detection_stability_frames,
            "model_loaded": self._detector.model_loaded,
            "model_name": self._detector.model_name,
        }

    def inspect_side(
        self,
        side: str,
        save_capture: bool = True,
        require_fresh_frame: bool = False,
        notes: str = "",
    ) -> Dict[str, Any]:
        s = side.lower().strip()
        channel = self._cameras.get_channel(s)
        frame, age_ms, seq = channel.get_latest_frame_with_seq()

        if frame is None or age_ms > settings.camera_stale_ms:
            with self._lock:
                st = self._states[s]
                st.camera_healthy = False
                st.status = "camera_offline"
                st.raw_status = "camera_offline"
                st.condition = None
                st.confidence = 0.0
                st.consecutive_disease_frames = 0
                st.stable_disease_confirmed = False
                st.episode_active = False
                st.episode_condition = None
                st.timestamp = datetime.now(timezone.utc).isoformat()
                st.reason = "Camera frame unavailable or stale"
                return asdict(st)

        with self._lock:
            prev_seq = self._states[s].last_frame_seq
            if require_fresh_frame and seq == prev_seq:
                return asdict(self._states[s])

        if not self._detector.model_loaded:
            with self._lock:
                st = self._states[s]
                st.camera_healthy = True
                st.status = "uncertain"
                st.raw_status = "error"
                st.condition = None
                st.confidence = 0.0
                st.consecutive_disease_frames = 0
                st.stable_disease_confirmed = False
                st.timestamp = datetime.now(timezone.utc).isoformat()
                st.reason = "ONNX model not loaded"
                return asdict(st)

        # Run ONNX inference without writing every auto-loop tick to disk/DB unless changed or manual
        raw = self._detector.inspect_bgr_frame(
            frame,
            save_capture=save_capture,
            notes=notes or f"{s.upper()} camera inspection",
            camera_side=s,
            source="camera",
            log_to_db=save_capture,
            update_last_result=save_capture,
        )
        if not save_capture:
            key = (raw.get("status"), raw.get("condition"))
            now = time.monotonic()
            if key != self._last_logged_key[s] or (now - self._last_db_log_at[s]) >= 3.0:
                self._last_logged_key[s] = key
                self._last_db_log_at[s] = now
                raw["inspection_id"] = self._db.add_inspection(
                    status=raw.get("status", "unknown"),
                    condition=raw.get("condition"),
                    confidence=raw.get("confidence"),
                    maize_leaf_score=raw.get("maize_leaf_score"),
                    image_path=None,
                    notes=f"Auto-detection ({s.upper()})",
                    latency_ms=raw.get("latency_ms"),
                    source="camera",
                    simulation=settings.simulation_mode,
                    camera_side=s,
                )
        return self._apply_raw_result(s, seq, raw)

    def inspect_uploaded_for_side(self, side: str, data: bytes) -> Dict[str, Any]:
        s = side.lower().strip()
        if s not in self._states:
            raise ValueError(f"Invalid side '{side}'")
        raw = self._detector.inspect_image_bytes(data, save_capture=True, camera_side=s)
        with self._lock:
            seq = self._states[s].last_frame_seq + 1
        return self._apply_raw_result(s, seq, raw, camera_healthy=True)

    def record_external_result(self, side: str, raw: Dict[str, Any], camera_healthy: bool = True) -> Dict[str, Any]:
        s = side.lower().strip()
        if s not in self._states:
            raise ValueError(f"Invalid side '{side}'")
        with self._lock:
            seq = self._states[s].last_frame_seq + 1
        return self._apply_raw_result(s, seq, raw, camera_healthy=camera_healthy)

    def _apply_raw_result(
        self,
        side: str,
        seq: int,
        raw: Dict[str, Any],
        camera_healthy: bool = True,
    ) -> Dict[str, Any]:
        raw_status = raw.get("status", "uncertain")
        condition = raw.get("condition")
        confidence = float(raw.get("confidence") or 0.0)
        required_frames = max(1, settings.detection_stability_frames)

        with self._lock:
            st = self._states[side]
            st.camera_healthy = camera_healthy
            st.raw_status = raw_status
            st.condition = condition
            st.confidence = confidence
            st.maize_leaf_score = raw.get("maize_leaf_score")
            st.top_predictions = raw.get("top_predictions", [])
            st.latency_ms = raw.get("latency_ms")
            st.timestamp = raw.get("timestamp") or datetime.now(timezone.utc).isoformat()
            st.last_frame_seq = seq
            st.inspection_id = raw.get("inspection_id")
            st.image_path = raw.get("image_path")
            st.reason = raw.get("reason")

            if not camera_healthy:
                st.status = "camera_offline"
                st.consecutive_disease_frames = 0
                st.stable_disease_confirmed = False
                st.episode_active = False
                st.episode_condition = None
            elif raw_status == "maize_leaf" and condition == "Healthy":
                st.status = "healthy"
                st.consecutive_disease_frames = 0
                st.stable_disease_confirmed = False
                st.episode_active = False
                st.episode_condition = None
            elif raw_status == "maize_leaf" and condition and confidence >= settings.confidence_threshold:
                st.status = "diseased"
                st.consecutive_disease_frames += 1
                st.stable_disease_confirmed = st.consecutive_disease_frames >= required_frames
                if st.stable_disease_confirmed:
                    if not st.episode_active or st.episode_condition != condition:
                        st.episode_id += 1
                        st.episode_active = True
                        st.episode_condition = condition
            elif raw_status == "no_maize_leaf":
                st.status = "no_maize_leaf"
                st.consecutive_disease_frames = 0
                st.stable_disease_confirmed = False
                st.episode_active = False
                st.episode_condition = None
                st.reason = st.reason or "No maize leaf detected"
            else:
                st.status = "uncertain"
                st.consecutive_disease_frames = 0
                st.stable_disease_confirmed = False
                st.episode_active = False
                st.episode_condition = None
                st.reason = st.reason or "Below confidence threshold"

            return asdict(st)

    def inspect_both(self, save_capture: bool = False, require_fresh_frame: bool = True) -> Dict[str, Any]:
        left = self.inspect_side("left", save_capture=save_capture, require_fresh_frame=require_fresh_frame)
        right = self.inspect_side("right", save_capture=save_capture, require_fresh_frame=require_fresh_frame)
        return {"left": left, "right": right}
