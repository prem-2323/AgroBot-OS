"""Dedicated Arduino Uno USB serial controller with simulation and hardware modes."""
from collections import deque
import re
import threading
import time
from dataclasses import dataclass
from typing import Callable, Dict, Optional

import serial

from config import settings
from database import Database


class ArduinoRejectedError(RuntimeError):
    """Valid ERR: safety or syntax rejection returned by Arduino Uno (link remains intact)."""


class MalformedResponseError(RuntimeError):
    """Corrupt or unparseable response received from Arduino Uno."""


@dataclass
class ArduinoStatus:
    connected: bool = False
    simulation: bool = True
    port: str = ""
    baud: int = 115200
    left_speed: int = 0
    right_speed: int = 0
    pump_on: bool = False
    left_pump_on: bool = False
    right_pump_on: bool = False
    light_on: bool = False
    left_light_on: bool = False
    right_light_on: bool = False
    estop_latched: bool = False
    comm_timed_out: bool = False
    last_ack: str = ""
    last_command_ack: str = ""
    last_error: Optional[str] = None
    last_heartbeat_ms: float = 0.0
    last_heartbeat_iso: Optional[str] = None
    ack_latency_ms: Optional[float] = None
    heartbeat_count: int = 0
    reconnect_count: int = 0


class ArduinoUnoController:
    """Thread-safe single-worker USB serial dispatcher for Arduino Uno (2x L298N + 2 LEDs)."""

    def __init__(self, db: Database, on_comm_fault: Optional[Callable[[str], None]] = None) -> None:
        self._db = db
        self._on_comm_fault = on_comm_fault
        self._queue: deque[str] = deque()
        self._pending = threading.Condition()
        self._blocked = not settings.simulation_mode
        self._estop_generation = 0
        self._reset_ack = threading.Event()
        self._waiters: Dict[str, list[tuple[threading.Event, list[bool]]]] = {}
        self._fault_reported = False
        self._stop_event = threading.Event()
        self._worker_thread: Optional[threading.Thread] = None
        self._heartbeat_thread: Optional[threading.Thread] = None
        self._serial: Optional[serial.Serial] = None
        self._lock = threading.Lock()

        self.status = ArduinoStatus(
            connected=settings.simulation_mode,
            simulation=settings.simulation_mode,
            port="SIMULATION" if settings.simulation_mode else settings.serial_port,
            baud=settings.serial_baud,
            estop_latched=not settings.simulation_mode,
        )
        # Virtual Arduino state for simulation mode
        self._sim_last_hb = time.monotonic()
        self._sim_hb_received = False
        self._sim_left_pump_at: Optional[float] = None
        self._sim_right_pump_at: Optional[float] = None
        self._sim_last_move: Optional[float] = None

    def start(self) -> None:
        if self._worker_thread and self._worker_thread.is_alive():
            return
        self._stop_event.clear()
        if settings.simulation_mode:
            self._sim_last_hb = time.monotonic()
        self._worker_thread = threading.Thread(target=self._worker_loop, name="arduino-serial-worker", daemon=True)
        self._heartbeat_thread = threading.Thread(target=self._heartbeat_loop, name="arduino-heartbeat", daemon=True)
        self._worker_thread.start()
        self._heartbeat_thread.start()
        mode_str = "SIMULATION" if settings.simulation_mode else f"HARDWARE ({settings.serial_port} @ {settings.serial_baud})"
        self._db.add_event("INFO", "arduino", f"ArduinoUnoController started in {mode_str} mode")

    def stop(self) -> None:
        self.send_estop()
        deadline = time.monotonic() + 0.5
        while time.monotonic() < deadline and not self.get_status()["estop_latched"]:
            time.sleep(0.02)
        self._stop_event.set()
        with self._pending:
            self._pending.notify_all()
        if self._worker_thread:
            self._worker_thread.join(timeout=1.5)
        if self._heartbeat_thread:
            self._heartbeat_thread.join(timeout=1.5)
        self._close_port()

    def _close_port(self) -> None:
        if self._serial is not None:
            try:
                if self._serial.is_open:
                    self._serial.close()
            except Exception:
                pass
            self._serial = None

    def _fail_all_waiters_locked(self) -> None:
        for entries in self._waiters.values():
            for ev, res in entries:
                res[0] = False
                ev.set()
        self._waiters.clear()

    def _resolve_waiters_locked(self, cmd: str, ok: bool) -> None:
        entries = self._waiters.pop(cmd, [])
        for ev, res in entries:
            res[0] = ok
            ev.set()

    def _enqueue_locked(self, cmd: str) -> bool:
        if cmd == "ESTOP":
            self._blocked = True
            self._estop_generation += 1
            self._queue.clear()
            self._fail_all_waiters_locked()
            self._queue.appendleft(cmd)
        elif cmd == "STOP":
            self._queue = deque(c for c in self._queue if not c.startswith("MOVE:") and c != "STOP")
            self._queue.insert(1 if self._queue and self._queue[0] == "ESTOP" else 0, cmd)
        elif cmd in ("PUMP:0", "PUMP_LEFT:0", "PUMP_RIGHT:0", "PUMP_SIDE:OFF"):
            if cmd in ("PUMP:0", "PUMP_SIDE:OFF"):
                self._queue = deque(
                    c for c in self._queue
                    if not c.startswith(("PUMP:", "PUMP_LEFT:", "PUMP_RIGHT:", "PUMP_SIDE:"))
                )
            elif cmd == "PUMP_LEFT:0":
                self._queue = deque(
                    c for c in self._queue
                    if not c.startswith("PUMP_LEFT:") and c not in ("PUMP_SIDE:LEFT", "PUMP_SIDE:BOTH", "PUMP:1")
                )
            elif cmd == "PUMP_RIGHT:0":
                self._queue = deque(
                    c for c in self._queue
                    if not c.startswith("PUMP_RIGHT:") and c not in ("PUMP_SIDE:RIGHT", "PUMP_SIDE:BOTH", "PUMP:1")
                )
            self._queue.insert(1 if self._queue and self._queue[0] == "ESTOP" else 0, cmd)
        elif cmd == "RESET_ESTOP":
            self._queue.append(cmd)
        elif cmd.startswith("MOVE:"):
            if self._blocked:
                return False
            self._queue = deque(c for c in self._queue if not c.startswith("MOVE:"))
            self._queue.append(cmd)
        elif cmd.startswith(("PUMP:", "PUMP_LEFT:", "PUMP_RIGHT:", "PUMP_SIDE:")):
            if self._blocked:
                return False
            if cmd.startswith(("PUMP_SIDE:", "PUMP:")):
                self._queue = deque(
                    c for c in self._queue
                    if not c.startswith(("PUMP:", "PUMP_LEFT:", "PUMP_RIGHT:", "PUMP_SIDE:"))
                )
            else:
                prefix = cmd.split(":")[0] + ":"
                self._queue = deque(
                    c for c in self._queue
                    if not c.startswith(prefix) and not c.startswith(("PUMP_SIDE:", "PUMP:"))
                )
            self._queue.append(cmd)
        elif cmd not in self._queue and len(self._queue) < 40:
            self._queue.append(cmd)
        self._pending.notify()
        return True

    def _enqueue_nowait(self, cmd: str) -> None:
        with self._pending:
            self._enqueue_locked(cmd)

    def send_command(self, cmd: str) -> None:
        cmd = cmd.strip()
        if not cmd:
            return
        self._enqueue_nowait(cmd)

    def send_command_verified(self, cmd: str, timeout: float = 0.6) -> bool:
        """Send a command and wait for this exact command's ACK from the Arduino worker."""
        cmd = cmd.strip()
        if not cmd:
            return False
        if not self.get_status()["connected"] and not settings.simulation_mode:
            return False
        ev = threading.Event()
        result = [False]
        with self._pending:
            if not self._enqueue_locked(cmd):
                return False
            self._waiters.setdefault(cmd, []).append((ev, result))
        if not ev.wait(timeout):
            with self._pending:
                entries = self._waiters.get(cmd, [])
                self._waiters[cmd] = [(e, r) for (e, r) in entries if e is not ev]
                if not self._waiters[cmd]:
                    self._waiters.pop(cmd, None)
            return False
        return result[0]

    def send_move(self, left: int, right: int) -> None:
        left_c = max(-100, min(100, int(left)))
        right_c = max(-100, min(100, int(right)))
        self.send_command(f"MOVE:{left_c}:{right_c}")

    def send_stop(self) -> None:
        self.send_command("STOP")

    def send_pump(self, on: bool) -> None:
        self.send_command(f"PUMP:{1 if on else 0}")

    def send_pump_left(self, on: bool) -> None:
        self.send_command(f"PUMP_LEFT:{1 if on else 0}")

    def send_pump_right(self, on: bool) -> None:
        self.send_command(f"PUMP_RIGHT:{1 if on else 0}")

    def send_pump_side(self, side: str) -> None:
        s = side.upper().strip()
        if s not in ("LEFT", "RIGHT", "BOTH", "OFF"):
            raise ValueError(f"Unsupported pump side: {side}")
        self.send_command(f"PUMP_SIDE:{s}")

    def send_light(self, on: bool) -> None:
        self.send_command(f"LIGHT:{1 if on else 0}")

    def send_light_left(self, on: bool) -> None:
        self.send_command(f"LIGHT_LEFT:{1 if on else 0}")

    def send_light_right(self, on: bool) -> None:
        self.send_command(f"LIGHT_RIGHT:{1 if on else 0}")

    def send_light_off(self) -> None:
        self.send_command("LIGHT_SIDE:OFF")

    def send_estop(self) -> None:
        self.send_command("ESTOP")

    def send_reset_estop(self) -> bool:
        if not self.get_status()["connected"]:
            return False
        self._reset_ack.clear()
        self.send_command("RESET_ESTOP")
        return self._reset_ack.wait(0.8)

    def get_status(self) -> dict:
        with self._lock:
            return {
                "connected": self.status.connected,
                "simulation": self.status.simulation,
                "port": self.status.port,
                "baud": self.status.baud,
                "left_speed": self.status.left_speed,
                "right_speed": self.status.right_speed,
                "pump_on": self.status.pump_on,
                "left_pump_on": self.status.left_pump_on,
                "right_pump_on": self.status.right_pump_on,
                "light_on": self.status.light_on,
                "left_light_on": self.status.left_light_on,
                "right_light_on": self.status.right_light_on,
                "estop_latched": self.status.estop_latched,
                "comm_timed_out": self.status.comm_timed_out,
                "last_ack": self.status.last_ack,
                "last_command_ack": self.status.last_command_ack,
                "last_error": self.status.last_error,
                "heartbeat_count": self.status.heartbeat_count,
                "last_heartbeat_iso": self.status.last_heartbeat_iso,
                "ack_latency_ms": self.status.ack_latency_ms,
                "reconnect_count": self.status.reconnect_count,
            }

    def _heartbeat_loop(self) -> None:
        interval = max(0.05, settings.heartbeat_interval_ms / 1000.0)
        while not self._stop_event.is_set():
            self._enqueue_nowait("HEARTBEAT")
            time.sleep(interval)

    def _worker_loop(self) -> None:
        while not self._stop_event.is_set():
            with self._pending:
                self._pending.wait_for(lambda: self._queue or self._stop_event.is_set(), timeout=0.05)
                cmd = self._queue.popleft() if self._queue else None
                generation = self._estop_generation
            if settings.simulation_mode:
                self._sim_tick()
            if cmd is None:
                continue
            if settings.simulation_mode:
                self._handle_simulated_command(cmd)
                with self._lock:
                    ack = self.status.last_ack
                    if cmd != "HEARTBEAT":
                        self.status.last_command_ack = ack
                ok = not ack.startswith("ERR:")
                with self._pending:
                    self._resolve_waiters_locked(cmd, ok)
                if cmd == "RESET_ESTOP" and ok:
                    with self._pending:
                        if generation == self._estop_generation:
                            self._blocked = False
                            self._reset_ack.set()
            else:
                ok = self._handle_hardware_command(cmd, generation)
                with self._pending:
                    self._resolve_waiters_locked(cmd, ok)

    def _sync_aggregate_flags_locked(self) -> None:
        self.status.pump_on = self.status.left_pump_on or self.status.right_pump_on
        self.status.light_on = self.status.left_light_on or self.status.right_light_on

    def _sim_tick(self) -> None:
        now = time.monotonic()
        fault = False
        with self._lock:
            if (now - self._sim_last_hb) * 1000.0 > settings.watchdog_timeout_ms:
                fault = not self.status.comm_timed_out
                self.status.comm_timed_out = True
                self._sim_hb_received = False
                self.status.estop_latched = True
                self.status.left_speed = 0
                self.status.right_speed = 0
                self.status.left_pump_on = False
                self.status.right_pump_on = False
                self.status.left_light_on = False
                self.status.right_light_on = False
                self._sync_aggregate_flags_locked()
            if self._sim_left_pump_at and (now - self._sim_left_pump_at) >= 5.0:
                self.status.left_pump_on = False
                self._sim_left_pump_at = None
                self._sync_aggregate_flags_locked()
            if self._sim_right_pump_at and (now - self._sim_right_pump_at) >= 5.0:
                self.status.right_pump_on = False
                self._sim_right_pump_at = None
                self._sync_aggregate_flags_locked()
            if self._sim_last_move is not None and (now - self._sim_last_move) >= 0.6:
                self.status.left_speed = self.status.right_speed = 0
                self._sim_last_move = None
        if fault and self._on_comm_fault:
            threading.Thread(target=self._on_comm_fault, args=("Simulated Arduino heartbeat expired",), daemon=True).start()

    def _handle_simulated_command(self, cmd: str) -> None:
        from datetime import datetime, timezone
        now = time.monotonic()
        with self._lock:
            self.status.connected = True
            self.status.simulation = True
            self.status.port = "SIMULATION"

            if cmd == "HEARTBEAT":
                self._sim_last_hb = now
                self._sim_hb_received = True
                self.status.comm_timed_out = False
                self.status.heartbeat_count += 1
                self.status.last_heartbeat_ms = now
                self.status.last_heartbeat_iso = datetime.now(timezone.utc).isoformat()
                self.status.last_ack = "ACK:HEARTBEAT"
                return

            if cmd == "ESTOP":
                self.status.estop_latched = True
                self.status.left_speed = 0
                self.status.right_speed = 0
                self.status.left_pump_on = False
                self.status.right_pump_on = False
                self.status.left_light_on = False
                self.status.right_light_on = False
                self._sim_left_pump_at = None
                self._sim_right_pump_at = None
                self._sync_aggregate_flags_locked()
                self.status.last_ack = "ACK:ESTOP"
                return

            if cmd == "RESET_ESTOP":
                if not self._sim_hb_received or self.status.comm_timed_out:
                    self.status.last_ack = "ERR:NO_HEARTBEAT"
                    return
                self.status.estop_latched = False
                self.status.left_speed = 0
                self.status.right_speed = 0
                self.status.last_ack = "ACK:RESET_ESTOP"
                return

            if cmd == "STOP":
                self.status.left_speed = 0
                self.status.right_speed = 0
                self.status.last_ack = "ACK:STOP"
                return

            if cmd == "STATUS":
                self.status.last_ack = (
                    f"STATUS:L={self.status.left_speed},R={self.status.right_speed},"
                    f"PL={int(self.status.left_pump_on)},PR={int(self.status.right_pump_on)},"
                    f"LL={int(self.status.left_light_on)},LR={int(self.status.right_light_on)},"
                    f"ESTOP={int(self.status.estop_latched)},COMM_TIMEOUT={int(self.status.comm_timed_out)}"
                )
                return

            if cmd.startswith("MOVE:"):
                if self.status.estop_latched:
                    self.status.left_speed = 0
                    self.status.right_speed = 0
                    self.status.last_ack = "ERR:ESTOP_LATCHED"
                    return
                if self.status.comm_timed_out:
                    self.status.last_ack = "ERR:NO_HEARTBEAT"
                    return
                parts = cmd.split(":")
                if len(parts) == 3 and re.fullmatch(r"[+-]?\d+", parts[1]) and re.fullmatch(r"[+-]?\d+", parts[2]):
                    left = int(parts[1])
                    right = int(parts[2])
                    if -100 <= left <= 100 and -100 <= right <= 100:
                        self.status.left_speed = left
                        self.status.right_speed = right
                        self._sim_last_move = now
                        self.status.last_ack = f"ACK:MOVE:{left}:{right}"
                        return
                self.status.last_ack = "ERR:BAD_MOVE"
                return

            if cmd in ("PUMP_LEFT:0", "PUMP_LEFT:1"):
                on = cmd.endswith(":1")
                if on and (self.status.estop_latched or self.status.comm_timed_out):
                    self.status.left_pump_on = False
                    self._sim_left_pump_at = None
                    self._sync_aggregate_flags_locked()
                    self.status.last_ack = "ERR:PUMP_BLOCKED"
                    return
                was_on = self.status.left_pump_on
                self.status.left_pump_on = on
                if on and not was_on:
                    self._sim_left_pump_at = now
                elif not on:
                    self._sim_left_pump_at = None
                self._sync_aggregate_flags_locked()
                self.status.last_ack = f"ACK:{cmd}"
                return

            if cmd in ("PUMP_RIGHT:0", "PUMP_RIGHT:1"):
                on = cmd.endswith(":1")
                if on and (self.status.estop_latched or self.status.comm_timed_out):
                    self.status.right_pump_on = False
                    self._sim_right_pump_at = None
                    self._sync_aggregate_flags_locked()
                    self.status.last_ack = "ERR:PUMP_BLOCKED"
                    return
                was_on = self.status.right_pump_on
                self.status.right_pump_on = on
                if on and not was_on:
                    self._sim_right_pump_at = now
                elif not on:
                    self._sim_right_pump_at = None
                self._sync_aggregate_flags_locked()
                self.status.last_ack = f"ACK:{cmd}"
                return

            if cmd.startswith("PUMP_SIDE:"):
                side = cmd.split(":", 1)[1]
                if side not in ("LEFT", "RIGHT", "BOTH", "OFF"):
                    self.status.last_ack = "ERR:UNKNOWN_CMD"
                    return
                if side in ("LEFT", "RIGHT", "BOTH") and (self.status.estop_latched or self.status.comm_timed_out):
                    self.status.left_pump_on = False
                    self.status.right_pump_on = False
                    self._sim_left_pump_at = None
                    self._sim_right_pump_at = None
                    self._sync_aggregate_flags_locked()
                    self.status.last_ack = "ERR:PUMP_BLOCKED"
                    return
                was_l = self.status.left_pump_on
                was_r = self.status.right_pump_on
                if side == "LEFT":
                    self.status.left_pump_on = True
                    self.status.right_pump_on = False
                    if not was_l:
                        self._sim_left_pump_at = now
                    self._sim_right_pump_at = None
                elif side == "RIGHT":
                    self.status.left_pump_on = False
                    self.status.right_pump_on = True
                    self._sim_left_pump_at = None
                    if not was_r:
                        self._sim_right_pump_at = now
                elif side == "BOTH":
                    self.status.left_pump_on = True
                    self.status.right_pump_on = True
                    if not was_l:
                        self._sim_left_pump_at = now
                    if not was_r:
                        self._sim_right_pump_at = now
                else:
                    self.status.left_pump_on = False
                    self.status.right_pump_on = False
                    self._sim_left_pump_at = None
                    self._sim_right_pump_at = None
                self._sync_aggregate_flags_locked()
                self.status.last_ack = f"ACK:{cmd}"
                return

            if cmd.startswith("PUMP:"):
                val = cmd.split(":")[1] if ":" in cmd else "0"
                if val == "1" and (self.status.estop_latched or self.status.comm_timed_out):
                    self.status.left_pump_on = False
                    self.status.right_pump_on = False
                    self._sim_left_pump_at = None
                    self._sim_right_pump_at = None
                    self._sync_aggregate_flags_locked()
                    self.status.last_ack = "ERR:PUMP_BLOCKED"
                    return
                on = val == "1"
                was_l = self.status.left_pump_on
                was_r = self.status.right_pump_on
                self.status.left_pump_on = on
                self.status.right_pump_on = on
                if on:
                    if not was_l:
                        self._sim_left_pump_at = now
                    if not was_r:
                        self._sim_right_pump_at = now
                else:
                    self._sim_left_pump_at = None
                    self._sim_right_pump_at = None
                self._sync_aggregate_flags_locked()
                self.status.last_ack = f"ACK:PUMP:{1 if on else 0}"
                return

            if cmd in ("LIGHT_LEFT:0", "LIGHT_LEFT:1"):
                on = cmd.endswith(":1")
                if on and (self.status.estop_latched or self.status.comm_timed_out):
                    self.status.left_light_on = False
                    self._sync_aggregate_flags_locked()
                    self.status.last_ack = "ERR:LIGHT_BLOCKED"
                    return
                self.status.left_light_on = on
                self._sync_aggregate_flags_locked()
                self.status.last_ack = f"ACK:{cmd}"
                return

            if cmd in ("LIGHT_RIGHT:0", "LIGHT_RIGHT:1"):
                on = cmd.endswith(":1")
                if on and (self.status.estop_latched or self.status.comm_timed_out):
                    self.status.right_light_on = False
                    self._sync_aggregate_flags_locked()
                    self.status.last_ack = "ERR:LIGHT_BLOCKED"
                    return
                self.status.right_light_on = on
                self._sync_aggregate_flags_locked()
                self.status.last_ack = f"ACK:{cmd}"
                return

            if cmd == "LIGHT_SIDE:OFF":
                self.status.left_light_on = False
                self.status.right_light_on = False
                self._sync_aggregate_flags_locked()
                self.status.last_ack = "ACK:LIGHT_SIDE:OFF"
                return

            if cmd.startswith("LIGHT:"):
                val = cmd.split(":")[1] if ":" in cmd else "0"
                on = val == "1"
                if on and (self.status.estop_latched or self.status.comm_timed_out):
                    self.status.left_light_on = False
                    self.status.right_light_on = False
                    self._sync_aggregate_flags_locked()
                    self.status.last_ack = "ERR:LIGHT_BLOCKED"
                    return
                self.status.left_light_on = on
                self.status.right_light_on = on
                self._sync_aggregate_flags_locked()
                self.status.last_ack = f"ACK:LIGHT:{1 if on else 0}"
                return

            self.status.last_ack = "ERR:UNKNOWN_CMD"

    def _exchange(self, cmd: str) -> str:
        assert self._serial is not None
        start = time.monotonic()
        self._serial.write((cmd + "\n").encode("ascii"))
        deadline = start + 0.35
        expected = "STATUS:" if cmd == "STATUS" else f"ACK:{cmd}"
        while time.monotonic() < deadline:
            line = self._serial.readline().decode("utf-8", errors="replace").strip()
            if line.startswith("EVENT:"):
                self._db.add_event("WARNING", "arduino", line)
                if line == "EVENT:WATCHDOG_TIMEOUT":
                    raise RuntimeError("Arduino watchdog timed out")
                elif line == "EVENT:PUMP_LEFT_TIMEOUT":
                    with self._lock:
                        self.status.left_pump_on = False
                        self._sync_aggregate_flags_locked()
                elif line == "EVENT:PUMP_RIGHT_TIMEOUT":
                    with self._lock:
                        self.status.right_pump_on = False
                        self._sync_aggregate_flags_locked()
            elif line.startswith("READY:"):
                continue
            elif line.startswith("ERR:"):
                with self._lock:
                    self.status.last_ack = line
                    if cmd not in ("HEARTBEAT", "STATUS"):
                        self.status.last_command_ack = line
                raise ArduinoRejectedError(line)
            elif line == expected or (cmd == "STATUS" and line.startswith(expected)):
                with self._lock:
                    self.status.last_ack = line
                    if cmd not in ("HEARTBEAT", "STATUS"):
                        self.status.last_command_ack = line
                    self.status.ack_latency_ms = round((time.monotonic() - start) * 1000, 2)
                return line
            elif line:
                raise MalformedResponseError(f"Unexpected Arduino response '{line}' for '{cmd}'")
        raise TimeoutError(f"No acknowledgement for {cmd.split(':')[0]}")

    def _parse_and_apply_status_locked(self, line: str) -> Dict[str, str]:
        if not line.startswith("STATUS:"):
            raise MalformedResponseError(f"Malformed STATUS header: {line}")
        try:
            values = dict(item.split("=", 1) for item in line[7:].split(","))
            left = int(values["L"])
            right = int(values["R"])
            estop = values["ESTOP"]
            comm_to = values["COMM_TIMEOUT"]
        except Exception as exc:
            raise MalformedResponseError(f"Malformed STATUS payload '{line}': {exc}") from exc
        if estop not in ("0", "1") or comm_to not in ("0", "1"):
            raise MalformedResponseError(f"Invalid STATUS flags in '{line}'")

        self.status.left_speed = left
        self.status.right_speed = right
        if "PL" in values:
            self.status.left_pump_on = values["PL"] == "1"
            self.status.right_pump_on = values["PR"] == "1"
            self.status.left_light_on = values["LL"] == "1"
            self.status.right_light_on = values["LR"] == "1"
        else:
            p = values.get("PUMP", "0") == "1"
            l = values.get("LIGHT", "0") == "1"
            self.status.left_pump_on = p
            self.status.right_pump_on = p
            self.status.left_light_on = l
            self.status.right_light_on = l
        self._sync_aggregate_flags_locked()
        self.status.estop_latched = estop == "1"
        self.status.comm_timed_out = comm_to == "1"
        return values

    def _report_fault(self, reason: str) -> None:
        self._close_port()
        with self._pending:
            self._blocked = True
            self._estop_generation += 1
            self._queue.clear()
            self._fail_all_waiters_locked()
        with self._lock:
            self.status.connected = False
            self.status.comm_timed_out = True
            self.status.estop_latched = True
            self.status.left_speed = self.status.right_speed = 0
            self.status.left_pump_on = False
            self.status.right_pump_on = False
            self._sync_aggregate_flags_locked()
            self.status.last_error = reason
        if not self._fault_reported:
            self._fault_reported = True
            self._db.add_event("ERROR", "arduino", reason)
            if self._on_comm_fault:
                threading.Thread(target=self._on_comm_fault, args=(reason,), daemon=True).start()

    def _ensure_port(self) -> bool:
        if self._serial and self._serial.is_open:
            return True
        try:
            self._serial = serial.Serial(
                port=settings.serial_port,
                baudrate=settings.serial_baud,
                timeout=0.05,
                write_timeout=0.15,
            )
            # Arduino Uno resets over USB DTR on serial open; wait for bootloader
            time.sleep(2.0)
            self._serial.reset_input_buffer()
            self._exchange("ESTOP")
            self._exchange("HEARTBEAT")
            status_line = self._exchange("STATUS")
            with self._pending:
                self._queue.clear()
                self._blocked = True
            with self._lock:
                self._parse_and_apply_status_locked(status_line)
                self.status.connected = True
                self.status.estop_latched = True
                self.status.comm_timed_out = False
                self.status.last_error = None
                self.status.reconnect_count += 1
            self._fault_reported = False
            self._db.add_event("INFO", "arduino", f"Arduino Uno connected on {settings.serial_port}; outputs latched off")
            if self._on_comm_fault:
                threading.Thread(
                    target=self._on_comm_fault,
                    args=("Arduino Uno link established; reset required",),
                    daemon=True,
                ).start()
            return True
        except Exception as exc:
            self._report_fault(f"Arduino Uno unavailable: {exc}")
            time.sleep(0.25)
            return False

    def _handle_hardware_command(self, cmd: str, generation: Optional[int] = None) -> bool:
        from datetime import datetime, timezone
        reconnecting = self._serial is None or not self._serial.is_open
        if not self._ensure_port() or reconnecting:
            return False
        with self._pending:
            blocked = self._blocked
            generation = self._estop_generation if generation is None else generation
        if blocked and cmd.startswith(("MOVE:", "PUMP:", "PUMP_LEFT:", "PUMP_RIGHT:", "PUMP_SIDE:")):
            if cmd not in ("PUMP:0", "PUMP_LEFT:0", "PUMP_RIGHT:0", "PUMP_SIDE:OFF"):
                return False
        try:
            self._exchange(cmd)
            with self._lock:
                self.status.connected = True
                self.status.last_error = None
                if cmd == "HEARTBEAT":
                    self.status.heartbeat_count += 1
                    self.status.comm_timed_out = False
                    self.status.last_heartbeat_ms = time.monotonic()
                    self.status.last_heartbeat_iso = datetime.now(timezone.utc).isoformat()
                elif cmd == "STOP":
                    self.status.left_speed = self.status.right_speed = 0
                elif cmd == "ESTOP":
                    self.status.estop_latched = True
                    self.status.left_speed = self.status.right_speed = 0
                    self.status.left_pump_on = False
                    self.status.right_pump_on = False
                    self.status.left_light_on = False
                    self.status.right_light_on = False
                elif cmd == "RESET_ESTOP":
                    self.status.estop_latched = False
                elif cmd.startswith("MOVE:"):
                    self.status.left_speed, self.status.right_speed = map(int, cmd.split(":")[1:])
                elif cmd in ("PUMP_LEFT:0", "PUMP_LEFT:1"):
                    self.status.left_pump_on = cmd.endswith(":1")
                elif cmd in ("PUMP_RIGHT:0", "PUMP_RIGHT:1"):
                    self.status.right_pump_on = cmd.endswith(":1")
                elif cmd.startswith("PUMP_SIDE:"):
                    side = cmd.split(":", 1)[1]
                    self.status.left_pump_on = side in ("LEFT", "BOTH")
                    self.status.right_pump_on = side in ("RIGHT", "BOTH")
                elif cmd.startswith("PUMP:"):
                    on = cmd.endswith(":1")
                    self.status.left_pump_on = on
                    self.status.right_pump_on = on
                elif cmd in ("LIGHT_LEFT:0", "LIGHT_LEFT:1"):
                    self.status.left_light_on = cmd.endswith(":1")
                elif cmd in ("LIGHT_RIGHT:0", "LIGHT_RIGHT:1"):
                    self.status.right_light_on = cmd.endswith(":1")
                elif cmd == "LIGHT_SIDE:OFF":
                    self.status.left_light_on = False
                    self.status.right_light_on = False
                elif cmd.startswith("LIGHT:"):
                    on = cmd.endswith(":1")
                    self.status.left_light_on = on
                    self.status.right_light_on = on
                self._sync_aggregate_flags_locked()

            if cmd == "RESET_ESTOP":
                with self._pending:
                    if generation == self._estop_generation:
                        self._blocked = False
                        self._reset_ack.set()

            if cmd == "HEARTBEAT" and self.status.heartbeat_count % 5 == 0:
                line = self._exchange("STATUS")
                with self._lock:
                    values = self._parse_and_apply_status_locked(line)
                if values["COMM_TIMEOUT"] == "1":
                    raise RuntimeError("Arduino watchdog timed out")
                with self._pending:
                    expected_latch = self._blocked
                if values["ESTOP"] == "1" and not expected_latch:
                    raise RuntimeError("Arduino independently latched E-STOP")
            return True
        except ArduinoRejectedError as exc:
            # Valid Arduino rejection (safety interlock or bad syntax) — keep USB link intact!
            err = str(exc)
            with self._lock:
                self.status.last_error = err
                if err == "ERR:ESTOP_LATCHED":
                    self.status.estop_latched = True
                    self.status.left_speed = self.status.right_speed = 0
                elif err == "ERR:NO_HEARTBEAT":
                    self.status.comm_timed_out = True
                elif err == "ERR:PUMP_BLOCKED":
                    self.status.left_pump_on = False
                    self.status.right_pump_on = False
                    self._sync_aggregate_flags_locked()
                elif err == "ERR:LIGHT_BLOCKED":
                    self.status.left_light_on = False
                    self.status.right_light_on = False
                    self._sync_aggregate_flags_locked()
            self._db.add_event("WARNING", "arduino", f"Arduino rejected '{cmd}': {err}")
            return False
        except (serial.SerialException, OSError, TimeoutError, MalformedResponseError, RuntimeError) as exc:
            self._report_fault(f"Arduino UART command fault: {exc}")
            return False
