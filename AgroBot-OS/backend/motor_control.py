"""Motor command controller with bounded differential drive kinematics."""
from typing import Tuple

from safety_manager import SafetyManager
from serial_manager import SerialManager


DIRECTION_MAP = {
    "forward": (1.0, 1.0),
    "backward": (-1.0, -1.0),
    "rotate_left": (-0.7, 0.7),
    "rotate_right": (0.7, -0.7),
    "left": (0.45, 1.0),
    "right": (1.0, 0.45),
    "stop": (0.0, 0.0),
}


class MotorController:
    def __init__(self, serial_mgr: SerialManager, safety: SafetyManager) -> None:
        self._serial = serial_mgr
        self._safety = safety

    def direction_to_speeds(self, direction: str, speed: int) -> Tuple[int, int]:
        dir_key = direction.lower().strip()
        if dir_key not in DIRECTION_MAP:
            raise ValueError(f"Unsupported direction: {direction}")
        base_speed = max(0, min(100, abs(int(speed))))
        l_mult, r_mult = DIRECTION_MAP[dir_key]
        left = self._safety.clamp_speed(round(base_speed * l_mult))
        right = self._safety.clamp_speed(round(base_speed * r_mult))
        return left, right

    def move_differential(self, left: int, right: int, is_manual: bool = False) -> Tuple[int, int]:
        if not self._safety.is_movement_allowed():
            self.stop()
            return 0, 0
        c_left = self._safety.clamp_speed(left)
        c_right = self._safety.clamp_speed(right)
        if is_manual:
            self._safety.mark_manual_command()
        self._serial.send_move(c_left, c_right)
        return c_left, c_right

    def move_direction(self, direction: str, speed: int, is_manual: bool = False) -> Tuple[int, int]:
        if direction.lower().strip() == "stop":
            self.stop()
            return 0, 0
        left, right = self.direction_to_speeds(direction, speed)
        return self.move_differential(left, right, is_manual=is_manual)

    def stop(self) -> None:
        self._safety.clear_manual_command()
        self._serial.send_stop()
