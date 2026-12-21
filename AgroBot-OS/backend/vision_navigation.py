"""Experimental OpenCV crop-row / marked-path navigation engine."""
import time
from dataclasses import dataclass
from typing import Optional, Tuple

import cv2
import numpy as np
from config import settings


@dataclass
class VisionNavResult:
    valid: bool
    steering_error: float  # -1.0 (left) .. +1.0 (right)
    steering_output: float
    confidence: float      # 0.0 .. 1.0
    recommended_action: str  # 'STRAIGHT', 'TURN_LEFT', 'TURN_RIGHT', 'STOP'
    left_speed: int
    right_speed: int
    reason: str
    overlay_jpeg: Optional[bytes] = None


class VisionNavigator:
    def __init__(self) -> None:
        self.hsv_lower = np.array([30, 45, 35], dtype=np.uint8)
        self.hsv_upper = np.array([95, 255, 255], dtype=np.uint8)
        self.min_confidence: float = settings.vision_min_confidence
        self.base_speed: int = settings.vision_base_speed
        self.kp: float = 0.85
        self.ki: float = 0.02
        self.kd: float = 0.18
        self._integral: float = 0.0
        self._prev_error: float = 0.0
        self._prev_time: float = time.monotonic()

    def reset_pid(self) -> None:
        self._integral = 0.0
        self._prev_error = 0.0
        self._prev_time = time.monotonic()

    def process_frame(self, frame: Optional[np.ndarray], frame_age_ms: float, max_age_ms: float) -> VisionNavResult:
        if frame is None or frame_age_ms > max_age_ms:
            self.reset_pid()
            return VisionNavResult(
                valid=False,
                steering_error=0.0,
                steering_output=0.0,
                confidence=0.0,
                recommended_action="STOP",
                left_speed=0,
                right_speed=0,
                reason="Stale or missing camera frame",
            )

        h, w = frame.shape[:2]
        roi_top = int(h * 0.42)
        roi = frame[roi_top:h, :]
        roi_h, roi_w = roi.shape[:2]

        # 1. HSV segmentation for green crop rows
        hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
        mask = cv2.inRange(hsv, self.hsv_lower, self.hsv_upper)
        kernel = np.ones((5, 5), np.uint8)
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel)
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)

        # 2. Perspective transform (bird's-eye view of crop lane)
        src_pts = np.float32([
            [roi_w * 0.18, 0],
            [roi_w * 0.82, 0],
            [roi_w * 0.98, roi_h - 1],
            [roi_w * 0.02, roi_h - 1],
        ])
        dst_pts = np.float32([
            [0, 0],
            [roi_w, 0],
            [roi_w, roi_h],
            [0, roi_h],
        ])
        mat = cv2.getPerspectiveTransform(src_pts, dst_pts)
        warped_mask = cv2.warpPerspective(mask, mat, (roi_w, roi_h))

        # 3. Estimate left and right crop-row peaks in warped space
        hist = np.sum(warped_mask > 0, axis=0).astype(np.float32)
        mid_x = roi_w // 2
        left_hist = hist[:mid_x]
        right_hist = hist[mid_x:]

        left_peak = int(np.argmax(left_hist)) if left_hist.size > 0 else 0
        right_peak = int(np.argmax(right_hist)) + mid_x if right_hist.size > 0 else roi_w - 1

        left_strength = float(left_hist[left_peak]) / max(1.0, roi_h) if left_hist.size > 0 else 0.0
        right_strength = float(right_hist[right_peak - mid_x]) / max(1.0, roi_h) if right_hist.size > 0 else 0.0

        lane_width_ratio = (right_peak - left_peak) / float(roi_w)
        confidence = min(1.0, (left_strength + right_strength) * 0.65)
        if lane_width_ratio < 0.18 or lane_width_ratio > 0.95:
            confidence *= 0.4

        # 4. Path centerline & PID steering
        path_center_x = (left_peak + right_peak) / 2.0
        error = (path_center_x - mid_x) / float(mid_x)  # -1..+1

        now = time.monotonic()
        dt = max(0.02, min(0.5, now - self._prev_time))
        self._prev_time = now

        if confidence < self.min_confidence:
            self.reset_pid()
            overlay = self._draw_overlay(frame, roi_top, left_peak, right_peak, int(path_center_x), confidence, "STOP", error)
            return VisionNavResult(
                valid=False,
                steering_error=round(error, 3),
                steering_output=0.0,
                confidence=round(confidence, 3),
                recommended_action="STOP",
                left_speed=0,
                right_speed=0,
                reason=f"Low path confidence ({confidence:.2f} < {self.min_confidence:.2f})",
                overlay_jpeg=overlay,
            )

        self._integral = max(-0.5, min(0.5, self._integral + error * dt))
        derivative = (error - self._prev_error) / dt
        self._prev_error = error

        steer = max(-1.0, min(1.0, self.kp * error + self.ki * self._integral + self.kd * derivative))
        diff = int(round(steer * self.base_speed * 0.75))
        left_spd = max(-100, min(100, self.base_speed + diff))
        right_spd = max(-100, min(100, self.base_speed - diff))

        if abs(error) < 0.08:
            action = "STRAIGHT"
        elif error < 0:
            action = "TURN_LEFT"
        else:
            action = "TURN_RIGHT"

        overlay = self._draw_overlay(frame, roi_top, left_peak, right_peak, int(path_center_x), confidence, action, error)
        return VisionNavResult(
            valid=True,
            steering_error=round(error, 3),
            steering_output=round(steer, 3),
            confidence=round(confidence, 3),
            recommended_action=action,
            left_speed=left_spd,
            right_speed=right_spd,
            reason="Path tracked",
            overlay_jpeg=overlay,
        )

    @staticmethod
    def _draw_overlay(
        frame: np.ndarray,
        roi_top: int,
        left_x: int,
        right_x: int,
        center_x: int,
        confidence: float,
        action: str,
        error: float,
    ) -> Optional[bytes]:
        vis = frame.copy()
        h, w = vis.shape[:2]
        cv2.line(vis, (0, roi_top), (w, roi_top), (0, 180, 120), 2)
        cv2.line(vis, (left_x, roi_top), (left_x, h), (34, 197, 94), 2)
        cv2.line(vis, (right_x, roi_top), (right_x, h), (34, 197, 94), 2)
        cv2.line(vis, (w // 2, roi_top), (w // 2, h), (180, 180, 180), 1)
        cv2.line(vis, (center_x, roi_top), (center_x, h), (0, 230, 255), 3)
        cv2.arrowedLine(vis, (w // 2, h - 24), (center_x, roi_top + 30), (0, 230, 255), 2)

        color = (34, 197, 94) if action != "STOP" else (0, 80, 255)
        cv2.putText(
            vis,
            f"NAV: {action} | CONF: {confidence:.0%} | ERR: {error:+.2f}",
            (14, h - 14),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.55,
            color,
            2,
        )
        ok, buf = cv2.imencode(".jpg", vis, [cv2.IMWRITE_JPEG_QUALITY, 80])
        return buf.tobytes() if ok else None
