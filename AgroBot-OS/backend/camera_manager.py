"""Backward-compatible camera facade delegating to DualCameraManager."""
from dual_camera_manager import DualCameraManager as CameraManager

__all__ = ["CameraManager"]
