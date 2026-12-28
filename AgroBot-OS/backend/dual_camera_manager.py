"""Dual independent USB camera capture pipelines (LEFT & RIGHT) with simulation support."""
import math
import os
import threading
import time
from pathlib import Path
from typing import Dict, Generator, Optional, Tuple

import cv2
import numpy as np

from config import BASE_DIR, settings
from database import Database

VALID_SCENES = ("rows", "leaf", "healthy", "diseased", "uncertain", "offline")


class CameraChannel:
    """Single independent camera capture pipeline for either 'left' or 'right' side."""

    def __init__(self, side: str, device_index: int, db: Database) -> None:
        self.side = side
        self.device_index = device_index
        self._db = db
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._cap: Optional[cv2.VideoCapture] = None

        self._latest_frame: Optional[np.ndarray] = None
        self._latest_jpeg: Optional[bytes] = None
        self._last_frame_at: float = 0.0
        self._frame_seq: int = 0
        self._fps: float = 0.0
        self._healthy: bool = False
        self._frozen: bool = False
        self._prev_hw_sig: Optional[bytes] = None
        self._frozen_streak: int = 0
        self._last_error: Optional[str] = None
        self._sim_scene: str = "rows" if side == "left" else "rows"
        self._sample_cache: Dict[str, np.ndarray] = {}

    def set_sim_scene(self, scene: str) -> None:
        if scene in VALID_SCENES:
            self._sim_scene = scene
            if scene == "offline":
                with self._lock:
                    self._healthy = False
                    self._latest_frame = None
                    self._latest_jpeg = None
                    self._last_error = f"{self.side.upper()} camera simulated disconnect"

    def get_sim_scene(self) -> str:
        return self._sim_scene

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._capture_loop,
            name=f"camera-{self.side}",
            daemon=True,
        )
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

    def get_latest_frame_with_seq(self) -> Tuple[Optional[np.ndarray], float, int]:
        with self._lock:
            if self._latest_frame is None:
                return None, 0.0, self._frame_seq
            age_ms = (time.monotonic() - self._last_frame_at) * 1000.0
            return self._latest_frame.copy(), age_ms, self._frame_seq

    def get_latest_jpeg(self) -> Optional[bytes]:
        with self._lock:
            return self._latest_jpeg

    def _uses_hardware(self) -> bool:
        if not settings.simulation_mode:
            return True
        if not settings.use_hardware_camera:
            return False
        sides = settings.hardware_camera_sides.lower().strip()
        return sides == "both" or self.side in sides.split(",")

    def get_status(self) -> dict:
        with self._lock:
            age_ms = (time.monotonic() - self._last_frame_at) * 1000.0 if self._last_frame_at > 0 else None
            resolution = (
                f"{self._latest_frame.shape[1]}x{self._latest_frame.shape[0]}"
                if self._latest_frame is not None
                else "Unavailable"
            )
            healthy = self._healthy and age_ms is not None and age_ms <= settings.camera_stale_ms
            hw = self._uses_hardware()
            return {
                "side": self.side,
                "device_index": self.device_index,
                "healthy": healthy,
                "frozen": self._frozen,
                "simulation": not hw,
                "sim_scene": self._sim_scene if not hw else None,
                "fps": round(self._fps, 1),
                "frame_age_ms": round(age_ms, 1) if age_ms is not None else None,
                "frame_seq": self._frame_seq,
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
            err: Optional[str] = None

            if not self._uses_hardware():
                if self._sim_scene == "offline":
                    frame = None
                    err = f"{self.side.upper()} camera disconnected (simulated)"
                else:
                    frame = self._generate_sim_frame(loop_start)
            else:
                frame, err = self._read_hardware_frame()

            if frame is not None:
                is_frozen_hw = False
                if self._uses_hardware():
                    sig = frame[::16, ::16].tobytes()
                    if sig == self._prev_hw_sig:
                        self._frozen_streak += 1
                    else:
                        self._prev_hw_sig = sig
                        self._frozen_streak = 0
                    if self._frozen_streak >= max(30, settings.camera_fps * 2):
                        is_frozen_hw = True
                else:
                    self._frozen_streak = 0
                    self._prev_hw_sig = None

                if is_frozen_hw:
                    with self._lock:
                        self._frozen = True
                        self._healthy = False
                        self._last_error = f"{self.side.upper()} hardware camera feed frozen"
                else:
                    ok, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 80])
                    if ok:
                        frame_count += 1
                        with self._lock:
                            self._frozen = False
                            self._latest_frame = frame
                            self._latest_jpeg = buf.tobytes()
                            self._last_frame_at = time.monotonic()
                            self._frame_seq += 1
                            self._healthy = True
                            self._last_error = None
            else:
                with self._lock:
                    self._frozen = False
                    self._healthy = False
                    self._latest_frame = None
                    self._latest_jpeg = None
                    self._last_error = err or f"{self.side.upper()} camera frame unavailable"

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
            self._cap = (
                cv2.VideoCapture(self.device_index, cv2.CAP_DSHOW)
                if os.name == "nt"
                else cv2.VideoCapture(self.device_index)
            )
            try:
                self._cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
                if os.name != "nt":
                    self._cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
            except Exception:
                pass
            self._cap.set(cv2.CAP_PROP_FRAME_WIDTH, settings.camera_width)
            self._cap.set(cv2.CAP_PROP_FRAME_HEIGHT, settings.camera_height)
            if not self._cap.isOpened():
                return None, f"Unable to open {self.side.upper()} USB camera index {self.device_index}"
        ok, frame = self._cap.read()
        if not ok or frame is None:
            try:
                self._cap.release()
            except Exception:
                pass
            self._cap = None
            return None, f"Failed to read frame from {self.side.upper()} USB camera"
        return frame, None

    def _load_sample_bgr(self, sample_name: str) -> Optional[np.ndarray]:
        if sample_name in self._sample_cache:
            return self._sample_cache[sample_name].copy()
        path = Path(BASE_DIR) / "resources" / "samples" / sample_name
        if not path.exists():
            return None
        img = cv2.imread(str(path))
        if img is not None:
            img = cv2.resize(img, (settings.camera_width, settings.camera_height))
            self._sample_cache[sample_name] = img
            return img.copy()
        return None

    def _generate_sim_frame(self, t: float) -> np.ndarray:
        w, h = settings.camera_width, settings.camera_height
        label_tag = f"SIM {self.side.upper()} CAM"

        if self._sim_scene == "healthy":
            sample = self._load_sample_bgr("Healthy.jpg")
            if sample is not None:
                cv2.putText(sample, f"{label_tag} · HEALTHY SAMPLE", (14, 28),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.62, (200, 255, 210), 2)
                return sample

        if self._sim_scene == "diseased":
            sample_file = "Common_Rust.jpg" if self.side == "left" else "Leaf_Blight.jpg"
            sample = self._load_sample_bgr(sample_file)
            if sample is not None:
                cv2.putText(sample, f"{label_tag} · DISEASE SAMPLE", (14, 28),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.62, (160, 210, 255), 2)
                return sample

        if self._sim_scene == "uncertain":
            # Low-detail blurry/ambiguous neutral scene that triggers uncertain/non-maize gate
            img = np.full((h, w, 3), (62, 68, 65), dtype=np.uint8)
            cv2.circle(img, (w // 2, h // 2), 95, (74, 88, 78), -1)
            cv2.putText(img, f"{label_tag} · AMBIGUOUS SCENE", (14, 28),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.62, (180, 220, 255), 2)
            return img

        img = np.zeros((h, w, 3), dtype=np.uint8)
        if self._sim_scene == "leaf":
            img[:] = (28, 36, 32)
            pts = np.array([[60, 420], [180, 220], [340, 110], [560, 70], [490, 260], [290, 390]], np.int32)
            cv2.fillPoly(img, [pts], (38, 130, 48))
            cv2.line(img, (90, 400), (520, 95), (90, 195, 105), 4)
            cv2.ellipse(img, (310, 235), (22, 10), -25, 0, 360, (42, 85, 140), -1)
            cv2.putText(img, f"{label_tag} · LEAF VIEW", (16, 30),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.65, (200, 240, 200), 2)
            return img

        # Perspective soil + maize crop rows
        img[: int(h * 0.32), :] = (115, 145, 110)
        img[int(h * 0.32) :, :] = (42, 58, 72)
        phase = 0.0 if self.side == "left" else 1.2
        sway = int(28 * math.sin(t * 0.7 + phase))
        left_row = np.array([
            [int(w * 0.36) + sway // 2, int(h * 0.32)],
            [int(w * 0.43) + sway // 2, int(h * 0.32)],
            [int(w * 0.25) + sway, h],
            [int(w * 0.03) + sway, h],
        ], np.int32)
        right_row = np.array([
            [int(w * 0.57) + sway // 2, int(h * 0.32)],
            [int(w * 0.64) + sway // 2, int(h * 0.32)],
            [int(w * 0.97) + sway, h],
            [int(w * 0.75) + sway, h],
        ], np.int32)
        cv2.fillPoly(img, [left_row], (35, 150, 45))
        cv2.fillPoly(img, [right_row], (35, 155, 48))
        for i in range(6):
            frac = i / 5.0
            y = int(h * 0.38 + frac * (h * 0.55))
            lx = int(w * (0.37 - 0.22 * frac) + sway * (0.5 + 0.5 * frac))
            rx = int(w * (0.63 + 0.22 * frac) + sway * (0.5 + 0.5 * frac))
            r = int(12 + 16 * frac)
            cv2.circle(img, (lx, y), r, (45, 180, 60), -1)
            cv2.circle(img, (rx, y), r, (45, 180, 60), -1)
        cv2.putText(img, f"{label_tag} · ROW VIEW", (16, 30),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.65, (215, 250, 215), 2)
        return img


class DualCameraManager:
    """Coordinator for independent LEFT and RIGHT USB camera pipelines."""

    def __init__(self, db: Database) -> None:
        self._db = db
        self.left = CameraChannel("left", settings.left_camera_index, db)
        self.right = CameraChannel("right", settings.right_camera_index, db)

    def get_channel(self, side: str) -> CameraChannel:
        s = side.lower().strip()
        if s == "left":
            return self.left
        if s == "right":
            return self.right
        raise ValueError(f"Invalid camera side '{side}'. Expected 'left' or 'right'.")

    def set_sim_scene(self, scene: str, side: Optional[str] = None) -> None:
        if side is None:
            self.left.set_sim_scene(scene)
            self.right.set_sim_scene(scene)
        else:
            self.get_channel(side).set_sim_scene(scene)

    def start(self) -> None:
        self.left.start()
        self.right.start()
        self._db.add_event(
            "INFO",
            "camera",
            f"DualCameraManager started (left={settings.left_camera_index}, right={settings.right_camera_index}, sim={settings.simulation_mode})",
        )

    def stop(self) -> None:
        self.left.stop()
        self.right.stop()

    def get_latest_frame(self, side: str = "left") -> Tuple[Optional[np.ndarray], float]:
        return self.get_channel(side).get_latest_frame()

    def get_latest_jpeg(self, side: str = "left") -> Optional[bytes]:
        return self.get_channel(side).get_latest_jpeg()

    def mjpeg_generator(self, side: str = "left") -> Generator[bytes, None, None]:
        return self.get_channel(side).mjpeg_generator()

    def get_status(self) -> dict:
        left_st = self.left.get_status()
        right_st = self.right.get_status()
        return {
            # Legacy top-level fields preserve backward compatibility with V1/2.0 UI & tests
            "healthy": left_st["healthy"] or right_st["healthy"],
            "all_healthy": left_st["healthy"] and right_st["healthy"],
            "simulation": settings.simulation_mode,
            "fps": left_st["fps"] if left_st["healthy"] else right_st["fps"],
            "frame_age_ms": left_st["frame_age_ms"] if left_st["healthy"] else right_st["frame_age_ms"],
            "resolution": left_st["resolution"] if left_st["healthy"] else right_st["resolution"],
            "last_error": left_st["last_error"] or right_st["last_error"],
            "left": left_st,
            "right": right_st,
        }
