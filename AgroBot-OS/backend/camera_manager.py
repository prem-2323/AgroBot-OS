"""Single shared USB webcam capture pipeline with realistic simulation frames."""
import math
import threading
import time
from typing import Generator, Optional, Tuple

import cv2
import numpy as np

from config import settings
from database import Database


class CameraManager:
    def __init__(self, db: Database) -> None:
        self._db = db
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._cap: Optional[cv2.VideoCapture] = None

        self._latest_frame: Optional[np.ndarray] = None
        self._latest_jpeg: Optional[bytes] = None
        self._last_frame_at: float = 0.0
        self._fps: float = 0.0
        self._healthy: bool = False
        self._last_error: Optional[str] = None
        self._sim_scene: str = "rows"  # 'rows' or 'leaf'

    def set_sim_scene(self, scene: str) -> None:
        if scene in ("rows", "leaf"):
            self._sim_scene = scene

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._capture_loop, name="camera-capture", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread:
            self._thread.join(timeout=1.5)
        if self._cap is not None:
            try:
                self._cap.release()
            except Exception:
                pass
            self._cap = None

    def get_latest_frame(self) -> Tuple[Optional[np.ndarray], float]:
        with self._lock:
            if self._latest_frame is None:
                return None, 0.0
            age_ms = (time.monotonic() - self._last_frame_at) * 1000.0
            return self._latest_frame.copy(), age_ms

    def get_latest_jpeg(self) -> Optional[bytes]:
        with self._lock:
            return self._latest_jpeg

    def get_status(self) -> dict:
        with self._lock:
            age_ms = (time.monotonic() - self._last_frame_at) * 1000.0 if self._last_frame_at > 0 else None
            resolution = (f"{self._latest_frame.shape[1]}x{self._latest_frame.shape[0]}"
                          if self._latest_frame is not None else "Unavailable")
            return {
                "healthy": self._healthy and age_ms is not None and age_ms <= settings.camera_stale_ms,
                "simulation": settings.simulation_mode,
                "fps": round(self._fps, 1),
                "frame_age_ms": round(age_ms, 1) if age_ms is not None else None,
                "resolution": resolution,
                "last_error": self._last_error,
            }

    def mjpeg_generator(self) -> Generator[bytes, None, None]:
        interval = 1.0 / max(5, min(25, settings.camera_fps))
        while not self._stop_event.is_set():
            jpeg = self.get_latest_jpeg()
            if jpeg is not None:
                yield (
                    b"--frame\r\n"
                    b"Content-Type: image/jpeg\r\n\r\n" + jpeg + b"\r\n"
                )
            time.sleep(interval)

    def _capture_loop(self) -> None:
        target_interval = 1.0 / max(5, settings.camera_fps)
        frame_count = 0
        fps_start = time.monotonic()

        while not self._stop_event.is_set():
            loop_start = time.monotonic()
            frame: Optional[np.ndarray] = None

            if settings.simulation_mode:
                frame = self._generate_sim_frame(loop_start)
                err = None
            else:
                frame, err = self._read_hardware_frame()

            if frame is not None:
                ok, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 80])
                if ok:
                    frame_count += 1
                    with self._lock:
                        self._latest_frame = frame
                        self._latest_jpeg = buf.tobytes()
                        self._last_frame_at = time.monotonic()
                        self._healthy = True
                        self._last_error = None
            else:
                with self._lock:
                    self._healthy = False
                    self._last_error = err or "Camera frame unavailable"

            elapsed_fps = time.monotonic() - fps_start
            if elapsed_fps >= 1.0:
                with self._lock:
                    self._fps = frame_count / elapsed_fps
                frame_count = 0
                fps_start = time.monotonic()

            sleep_time = target_interval - (time.monotonic() - loop_start)
            if sleep_time > 0:
                time.sleep(sleep_time)

    def _read_hardware_frame(self) -> Tuple[Optional[np.ndarray], Optional[str]]:
        if self._cap is None or not self._cap.isOpened():
            self._cap = cv2.VideoCapture(settings.camera_index)
            self._cap.set(cv2.CAP_PROP_FRAME_WIDTH, settings.camera_width)
            self._cap.set(cv2.CAP_PROP_FRAME_HEIGHT, settings.camera_height)
            if not self._cap.isOpened():
                return None, f"Unable to open USB camera index {settings.camera_index}"
        ok, frame = self._cap.read()
        if not ok or frame is None:
            return None, "Failed to read frame from USB camera"
        return frame, None

    def _generate_sim_frame(self, t: float) -> np.ndarray:
        w, h = settings.camera_width, settings.camera_height
        img = np.zeros((h, w, 3), dtype=np.uint8)

        if self._sim_scene == "leaf":
            # Synthetic close-up maize leaf on dark soil background for AI inspection demo
            img[:] = (28, 36, 32)
            pts = np.array([[60, 420], [180, 220], [340, 110], [560, 70], [490, 260], [290, 390]], np.int32)
            cv2.fillPoly(img, [pts], (38, 130, 48))
            cv2.line(img, (90, 400), (520, 95), (90, 195, 105), 4)
            # Subtle simulated lesions
            cv2.ellipse(img, (310, 235), (22, 10), -25, 0, 360, (42, 85, 140), -1)
            cv2.ellipse(img, (395, 175), (16, 8), -20, 0, 360, (35, 78, 135), -1)
            cv2.putText(img, "SIMULATED MAIZE LEAF VIEW", (16, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (200, 240, 200), 2)
            return img

        # Perspective soil + maize crop rows for vision navigation demo
        img[: int(h * 0.32), :] = (115, 145, 110)  # distant horizon / canopy
        img[int(h * 0.32) :, :] = (42, 58, 72)     # soil furrow

        sway = int(32 * math.sin(t * 0.7))
        # Left crop row polygon
        left_row = np.array([
            [int(w * 0.36) + sway // 2, int(h * 0.32)],
            [int(w * 0.43) + sway // 2, int(h * 0.32)],
            [int(w * 0.25) + sway, h],
            [int(w * 0.03) + sway, h],
        ], np.int32)
        # Right crop row polygon
        right_row = np.array([
            [int(w * 0.57) + sway // 2, int(h * 0.32)],
            [int(w * 0.64) + sway // 2, int(h * 0.32)],
            [int(w * 0.97) + sway, h],
            [int(w * 0.75) + sway, h],
        ], np.int32)

        cv2.fillPoly(img, [left_row], (35, 150, 45))
        cv2.fillPoly(img, [right_row], (35, 155, 48))

        # Add leaf texture blobs along rows
        for i in range(6):
            frac = i / 5.0
            y = int(h * 0.38 + frac * (h * 0.55))
            lx = int(w * (0.37 - 0.22 * frac) + sway * (0.5 + 0.5 * frac))
            rx = int(w * (0.63 + 0.22 * frac) + sway * (0.5 + 0.5 * frac))
            r = int(12 + 16 * frac)
            cv2.circle(img, (lx, y), r, (45, 180, 60), -1)
            cv2.circle(img, (rx, y), r, (45, 180, 60), -1)

        cv2.putText(img, "SIMULATED CROP ROW CAM 01", (16, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (215, 250, 215), 2)
        return img
