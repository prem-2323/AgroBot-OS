"""Stage A — Prototype Foliage ROI Localizer & Image Quality Gate (OpenCV).

IMPORTANT HONESTY & LIMITATION NOTE:
`Maize_Combined_Dataset` contains 4,880 image-level classification labels and ZERO
bounding-box annotations (verified: no YOLO .txt, VOC .xml, or COCO .json files).
Therefore this module implements a deterministic computer-vision prototype foliage
ROI localizer rather than a claimed supervised object detector (e.g. YOLOv8).
For future field-trained detection, annotate maize leaves across field frames in
YOLO format (`class_id cx cy w h`) covering single, partial, and overlapping leaves.
"""
from dataclasses import asdict, dataclass
from typing import Any, Dict, List, Optional, Tuple

import cv2
import numpy as np

from config import settings


@dataclass
class ImageQualityMetrics:
    quality_ok: bool
    blur_score: float
    brightness: float
    contrast: float
    foliage_ratio: float
    reason: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class LeafROI:
    leaf_index: int
    bbox: List[int]  # [x1, y1, x2, y2] in original image pixels
    normalized_bbox: List[float]  # [nx1, ny1, nx2, ny2] in 0..1
    area_ratio: float
    foliage_ratio: float
    blur_score: float
    brightness: float
    is_fallback_full_frame: bool
    crop_bgr: np.ndarray


class LeafLocalizer:
    """Locates maize foliage regions and rejects blank, blurry, dark, or non-foliar frames."""

    def __init__(
        self,
        min_blur: float = 12.0,
        min_brightness: float = 35.0,
        max_brightness: float = 240.0,
        min_contrast: float = 8.0,
        min_roi_area_ratio: float = 0.02,
        min_roi_foliage_ratio: float = 0.14,
        max_leaves: int = 4,
    ) -> None:
        self.min_blur = min_blur
        self.min_brightness = min_brightness
        self.max_brightness = max_brightness
        self.min_contrast = min_contrast
        self.min_roi_area_ratio = min_roi_area_ratio
        self.min_roi_foliage_ratio = min_roi_foliage_ratio
        self.max_leaves = max_leaves

    @staticmethod
    def _compute_foliage_masks(frame_bgr: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
        """Return (strict_green_mask, combined_leaf_mask) at frame resolution."""
        hsv = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2HSV)
        b, g, r = cv2.split(frame_bgr.astype(np.int16))
        exg = 2 * g - r - b

        # Strict chlorophyll green mask (excludes bare brown soil where R > G)
        green_hsv = (
            (hsv[:, :, 0] >= 26)
            & (hsv[:, :, 0] <= 94)
            & (hsv[:, :, 1] >= 36)
            & (hsv[:, :, 2] >= 28)
        )
        green_exg = (exg > 18) & (g > r + 6) & (g > b + 6)
        green_mask = ((green_hsv | green_exg).astype(np.uint8)) * 255

        # Remove isolated salt-and-pepper noise (e.g., soil sensor noise)
        k_open = np.ones((5, 5), dtype=np.uint8)
        green_clean = cv2.morphologyEx(green_mask, cv2.MORPH_OPEN, k_open)

        # Chlorotic / rust / necrotic lesion pixels connected inside/near green foliage
        lesion_hsv = (
            (hsv[:, :, 0] >= 10)
            & (hsv[:, :, 0] <= 28)
            & (hsv[:, :, 1] >= 42)
            & (hsv[:, :, 2] >= 38)
        ).astype(np.uint8) * 255
        green_halo = cv2.dilate(green_clean, np.ones((25, 25), dtype=np.uint8))
        connected_lesions = cv2.bitwise_and(lesion_hsv, green_halo)

        combined = cv2.bitwise_or(green_clean, connected_lesions)
        k_close = np.ones((15, 15), dtype=np.uint8)
        combined = cv2.morphologyEx(combined, cv2.MORPH_CLOSE, k_close)
        combined = cv2.morphologyEx(combined, cv2.MORPH_OPEN, k_open)
        return green_clean, combined

    def assess_quality(
        self,
        frame_bgr: np.ndarray,
        foliage_ratio: Optional[float] = None,
        source: str = "camera",
    ) -> ImageQualityMetrics:
        gray = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2GRAY)
        hsv = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2HSV)
        blur_score = float(cv2.Laplacian(gray, cv2.CV_64F).var())
        brightness = float(hsv[:, :, 2].mean())
        contrast = float(gray.std())
        if foliage_ratio is None:
            green_clean, _ = self._compute_foliage_masks(frame_bgr)
            foliage_ratio = float((green_clean > 0).mean())

        reasons: List[str] = []
        blur_gate = float(getattr(settings, "ai_min_blur_score", self.min_blur))
        if source == "upload":
            # Soft-background close-up uploads can have lower whole-frame variance
            blur_gate = min(blur_gate, 4.0)
        if contrast < self.min_contrast:
            reasons.append("featureless_or_occluded_frame")
        if brightness < float(getattr(settings, "ai_min_brightness", self.min_brightness)):
            reasons.append("low_illumination")
        elif brightness > self.max_brightness:
            reasons.append("overexposed_frame")
        if blur_score < blur_gate:
            reasons.append("motion_blur_or_out_of_focus")

        return ImageQualityMetrics(
            quality_ok=len(reasons) == 0,
            blur_score=round(blur_score, 2),
            brightness=round(brightness, 2),
            contrast=round(contrast, 2),
            foliage_ratio=round(foliage_ratio, 4),
            reason=", ".join(reasons) if reasons else None,
        )

    @staticmethod
    def _square_aspect_crop(frame_bgr: np.ndarray, x1: int, y1: int, x2: int, y2: int) -> np.ndarray:
        """Crop ROI preserving aspect ratio by padding into a square before resizing."""
        crop = frame_bgr[y1:y2, x1:x2]
        ch, cw = crop.shape[:2]
        if ch == cw or ch == 0 or cw == 0:
            return crop
        side = max(ch, cw)
        pad_top = (side - ch) // 2
        pad_bottom = side - ch - pad_top
        pad_left = (side - cw) // 2
        pad_right = side - cw - pad_left
        # Replicate edge pixels slightly damped to avoid artificial black borders
        return cv2.copyMakeBorder(
            crop, pad_top, pad_bottom, pad_left, pad_right, cv2.BORDER_REFLECT_101
        )

    @staticmethod
    def _bbox_iou(a: List[int], b: List[int]) -> float:
        ix1 = max(a[0], b[0])
        iy1 = max(a[1], b[1])
        ix2 = min(a[2], b[2])
        iy2 = min(a[3], b[3])
        inter = max(0, ix2 - ix1) * max(0, iy2 - iy1)
        if inter <= 0:
            return 0.0
        area_a = max(1, (a[2] - a[0]) * (a[3] - a[1]))
        area_b = max(1, (b[2] - b[0]) * (b[3] - b[1]))
        return inter / float(area_a + area_b - inter)

    def localize(
        self,
        frame_bgr: np.ndarray,
        source: str = "camera",
    ) -> Tuple[ImageQualityMetrics, List[LeafROI]]:
        """Run Stage A quality checks + foliage ROI extraction in original pixel coordinates."""
        if frame_bgr is None or frame_bgr.size == 0:
            return ImageQualityMetrics(False, 0.0, 0.0, 0.0, 0.0, "empty_frame"), []

        h, w = frame_bgr.shape[:2]
        frame_area = float(h * w)
        green_clean, combined_mask = self._compute_foliage_masks(frame_bgr)
        frame_foliage_ratio = float((green_clean > 0).mean())
        quality = self.assess_quality(frame_bgr, foliage_ratio=frame_foliage_ratio, source=source)

        contours, _ = cv2.findContours(combined_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        candidates: List[Tuple[float, List[int], float]] = []
        min_dim = max(24, int(min(h, w) * 0.08))

        for cnt in contours:
            area = cv2.contourArea(cnt)
            if area / frame_area < self.min_roi_area_ratio:
                continue
            x, y, bw, bh = cv2.boundingRect(cnt)
            if bw < min_dim or bh < min_dim:
                continue
            pad_x = max(6, int(bw * 0.08))
            pad_y = max(6, int(bh * 0.08))
            x1 = max(0, x - pad_x)
            y1 = max(0, y - pad_y)
            x2 = min(w, x + bw + pad_x)
            y2 = min(h, y + bh + pad_y)
            roi_green = float((green_clean[y1:y2, x1:x2] > 0).mean())
            if roi_green < self.min_roi_foliage_ratio:
                continue
            candidates.append((area, [x1, y1, x2, y2], roi_green))

        candidates.sort(key=lambda item: item[0], reverse=True)
        selected: List[Tuple[List[int], float]] = []
        for _, box, roi_green in candidates:
            if any(self._bbox_iou(box, prev_box) > 0.55 for prev_box, _ in selected):
                continue
            selected.append((box, roi_green))
            if len(selected) >= self.max_leaves:
                break

        rois: List[LeafROI] = []
        for idx, (box, roi_green) in enumerate(selected):
            x1, y1, x2, y2 = box
            crop = self._square_aspect_crop(frame_bgr, x1, y1, x2, y2)
            crop_gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
            crop_hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)
            rois.append(
                LeafROI(
                    leaf_index=idx + 1,
                    bbox=[x1, y1, x2, y2],
                    normalized_bbox=[
                        round(x1 / w, 4),
                        round(y1 / h, 4),
                        round(x2 / w, 4),
                        round(y2 / h, 4),
                    ],
                    area_ratio=round(((x2 - x1) * (y2 - y1)) / frame_area, 4),
                    foliage_ratio=round(roi_green, 4),
                    blur_score=round(float(cv2.Laplacian(crop_gray, cv2.CV_64F).var()), 2),
                    brightness=round(float(crop_hsv[:, :, 2].mean()), 2),
                    is_fallback_full_frame=False,
                    crop_bgr=crop,
                )
            )

        # For close-up uploads (e.g., heavily blighted leaves or dataset images where whole frame IS the leaf)
        if not rois and source == "upload" and quality.contrast >= self.min_contrast:
            rois.append(
                LeafROI(
                    leaf_index=1,
                    bbox=[0, 0, w, h],
                    normalized_bbox=[0.0, 0.0, 1.0, 1.0],
                    area_ratio=1.0,
                    foliage_ratio=round(frame_foliage_ratio, 4),
                    blur_score=quality.blur_score,
                    brightness=quality.brightness,
                    is_fallback_full_frame=True,
                    crop_bgr=frame_bgr.copy(),
                )
            )

        return quality, rois
