"""Single-worker UART serial manager with simulation and hardware modes."""
from collections import deque
import threading
import time
from dataclasses import dataclass
from typing import Callable, Optional

import serial

from config import settings
from database import Database


@dataclass
class ESP32Status:
    connected: bool = False
    simulation: bool = True
    port: str = ""
    left_speed: int = 0
    right_speed: int = 0
    pump_on: bool = False
    light_on: bool = False
    estop_latched: bool = False
    comm_timed_out: bool = False
    last_ack: str = ""
    last_command_ack: str = ""
    last_error: Optional[str] = None
    last_heartbeat_ms: float = 0.0
    ack_latency_ms: Optional[float] = None
    heartbeat_count: int = 0


class SerialManager:
    """Thread-safe single-worker serial command dispatcher."""

    def __init__(self, db: Database, on_comm_fault: Optional[Callable[[str], None]] = None) -> None:
        self._db = db
        self._on_comm_fault = on_comm_fault
        self._queue: deque[str] = deque()
        self._pending = threading.Condition()
        self._blocked = not settings.simulation_mode
        self._estop_generation = 0
        self._reset_ack = threading.Event()
        self._fault_reported = False
        self._stop_event = threading.Event()
        self._worker_thread: Optional[threading.Thread] = None
        self._heartbeat_thread: Optional[threading.Thread] = None
        self._serial: Optional[serial.Serial] = None
        self._lock = threading.Lock()

        self.status = ESP32Status(
            connected=settings.simulation_mode,
            simulation=settings.simulation_mode,
            port="SIMULATION" if settings.simulation_mode else settings.serial_port,
        )
        # Virtual ESP32 state for simulation mode
        self._sim_last_hb = time.monotonic()
        self._sim_pump_on_at: Optional[float] = None
        self._sim_last_move: Optional[float] = None

    def start(self) -> None:
        if self._worker_thread and self._worker_thread.is_alive():
            return
        self._stop_event.clear()
        if settings.simulation_mode:
            self._sim_last_hb = time.monotonic()
        self._worker_thread = threading.Thread(target=self._worker_loop, name="serial-worker", daemon=True)
        self._heartbeat_thread = threading.Thread(target=self._heartbeat_loop, name="serial-heartbeat", daemon=True)
        self._worker_thread.start()
        self._heartbeat_thread.start()
        mode_str = "SIMULATION" if settings.simulation_mode else f"HARDWARE ({settings.serial_port})"
        self._db.add_event("INFO", "serial", f"SerialManager started in {mode_str} mode")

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

    def _enqueue_nowait(self, cmd: str) -> None:
        with self._pending:
            if cmd == "ESTOP":
                self._blocked = True
                self._estop_generation += 1
                self._queue.clear()
                self._queue.appendleft(cmd)
            elif cmd == "STOP":
                self._queue = deque(c for c in self._queue if not c.startswith("MOVE:") and c != "STOP")
                self._queue.insert(1 if self._queue and self._queue[0] == "ESTOP" else 0, cmd)
            elif cmd == "PUMP:0":
                self._queue = deque(c for c in self._queue if not c.startswith("PUMP:"))
                self._queue.insert(1 if self._queue and self._queue[0] == "ESTOP" else 0, cmd)
            elif cmd == "RESET_ESTOP":
                self._queue.append(cmd)
            elif cmd.startswith("MOVE:") or cmd == "PUMP:1":
                if self._blocked:
                    return
                prefix = cmd.split(":")[0] + ":"
                self._queue = deque(c for c in self._queue if not c.startswith(prefix))
                self._queue.append(cmd)
            elif cmd not in self._queue and len(self._queue) < 32:
                self._queue.append(cmd)
            self._pending.notify()

    def send_command(self, cmd: str) -> None:
        cmd = cmd.strip()
        if not cmd:
            return
        self._enqueue_nowait(cmd)

    def send_move(self, left: int, right: int) -> None:
        left_c = max(-100, min(100, int(left)))
        right_c = max(-100, min(100, int(right)))
        self.send_command(f"MOVE:{left_c}:{right_c}")

    def send_stop(self) -> None:
        self.send_command("STOP")

    def send_pump(self, on: bool) -> None:
        self.send_command(f"PUMP:{1 if on else 0}")

    def send_light(self, on: bool) -> None:
        self.send_command(f"LIGHT:{1 if on else 0}")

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
                "left_speed": self.status.left_speed,
                "right_speed": self.status.right_speed,
                "pump_on": self.status.pump_on,
                "light_on": self.status.light_on,
                "estop_latched": self.status.estop_latched,
                "comm_timed_out": self.status.comm_timed_out,
                "last_ack": self.status.last_ack,
                "last_command_ack": self.status.last_command_ack,
                "last_error": self.status.last_error,
                "heartbeat_count": self.status.heartbeat_count,
                "ack_latency_ms": self.status.ack_latency_ms,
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
                if cmd != "HEARTBEAT":
                    with self._lock:
                        self.status.last_command_ack = self.status.last_ack
                if cmd == "RESET_ESTOP":
                    with self._pending:
                        if generation == self._estop_generation:
                            self._blocked = False
                            self._reset_ack.set()
            else:
                self._handle_hardware_command(cmd, generation)

    def _sim_tick(self) -> None:
        now = time.monotonic()
        fault = False
        with self._lock:
            if (now - self._sim_last_hb) * 1000.0 > settings.watchdog_timeout_ms:
                fault = not self.status.comm_timed_out
                self.status.comm_timed_out = True
                self.status.estop_latched = True
                self.status.left_speed = 0
                self.status.right_speed = 0
                self.status.pump_on = False
            if self._sim_pump_on_at and (now - self._sim_pump_on_at) >= 5.0:
                self.status.pump_on = False
                self._sim_pump_on_at = None
            if self._sim_last_move is not None and (now - self._sim_last_move) >= 0.6:
                self.status.left_speed = self.status.right_speed = 0
                self._sim_last_move = None
        if fault and self._on_comm_fault:
            threading.Thread(target=self._on_comm_fault, args=("Simulated controller heartbeat expired",), daemon=True).start()

    def _handle_simulated_command(self, cmd: str) -> None:
        now = time.monotonic()
        with self._lock:
            self.status.connected = True
            self.status.simulation = True
            self.status.port = "SIMULATION"

            if cmd == "HEARTBEAT":
                self._sim_last_hb = now
                self.status.comm_timed_out = False
                self.status.heartbeat_count += 1
                self.status.last_ack = "ACK:HEARTBEAT"
                return

            if cmd == "ESTOP":
                self.status.estop_latched = True
                self.status.left_speed = 0
                self.status.right_speed = 0
                self.status.pump_on = False
                self._sim_pump_on_at = None
                self.status.last_ack = "ACK:ESTOP"
                return

            if cmd == "RESET_ESTOP":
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
                if len(parts) == 3:
                    try:
                        left = int(parts[1])
                        right = int(parts[2])
                        if -100 <= left <= 100 and -100 <= right <= 100:
                            self.status.left_speed = left
                            self.status.right_speed = right
                            self._sim_last_move = now
                            self.status.last_ack = f"ACK:MOVE:{left}:{right}"
                            return
                    except ValueError:
                        pass
                self.status.last_ack = "ERR:BAD_MOVE"
                return

            if cmd.startswith("PUMP:"):
                val = cmd.split(":")[1] if ":" in cmd else "0"
                if val == "1" and self.status.estop_latched:
                    self.status.pump_on = False
                    self.status.last_ack = "ERR:PUMP_BLOCKED"
                    return
                self.status.pump_on = val == "1"
                self._sim_pump_on_at = now if self.status.pump_on else None
                self.status.last_ack = f"ACK:PUMP:{1 if self.status.pump_on else 0}"
                return

            if cmd.startswith("LIGHT:"):
                val = cmd.split(":")[1] if ":" in cmd else "0"
                self.status.light_on = val == "1"
                self.status.last_ack = f"ACK:LIGHT:{1 if self.status.light_on else 0}"
                return

    def _exchange(self, cmd: str) -> str:
        assert self._serial is not None
        start = time.monotonic()
        self._serial.write((cmd + "\n").encode("ascii"))
        deadline = start + 0.35
        expected = "STATUS:" if cmd == "STATUS" else f"ACK:{cmd}"
        while time.monotonic() < deadline:
            line = self._serial.readline().decode("utf-8", errors="replace").strip()
            if line.startswith("EVENT:"):
                self._db.add_event("WARNING", "esp32", line)
            elif line.startswith("ERR:"):
                raise RuntimeError(line)
            elif line == expected or (cmd == "STATUS" and line.startswith(expected)):
                with self._lock:
                    self.status.last_ack = line
                    if cmd not in ("HEARTBEAT", "STATUS"):
                        self.status.last_command_ack = line
                    self.status.ack_latency_ms = round((time.monotonic() - start) * 1000, 2)
                return line
        raise TimeoutError(f"No acknowledgement for {cmd.split(':')[0]}")

    def _report_fault(self, reason: str) -> None:
        self._close_port()
        with self._pending:
            self._blocked = True
            self._estop_generation += 1
            self._queue.clear()
        with self._lock:
            self.status.connected = False
            self.status.comm_timed_out = True
            self.status.estop_latched = True
            self.status.left_speed = self.status.right_speed = 0
            self.status.pump_on = False
            self.status.last_error = reason
        if not self._fault_reported:
            self._fault_reported = True
            self._db.add_event("ERROR", "serial", reason)
            if self._on_comm_fault:
                threading.Thread(target=self._on_comm_fault, args=(reason,), daemon=True).start()

    def _ensure_port(self) -> bool:
        if self._serial and self._serial.is_open:
            return True
        try:
            self._serial = serial.Serial(port=settings.serial_port, baudrate=settings.serial_baud,
                                         timeout=0.05, write_timeout=0.15)
            # ESP32 USB boards may reset when opened. Wait for boot before handshaking.
            time.sleep(1.5)
            self._serial.reset_input_buffer()
            self._exchange("ESTOP")
            self._exchange("HEARTBEAT")
            self._exchange("STATUS")
            with self._pending:
                self._queue.clear()
                self._blocked = True
            with self._lock:
                self.status.connected = True
                self.status.estop_latched = True
                self.status.comm_timed_out = False
                self.status.last_error = None
            self._fault_reported = False
            self._db.add_event("INFO", "serial", f"ESP32 connected on {settings.serial_port}; outputs latched off")
            if self._on_comm_fault:
                threading.Thread(target=self._on_comm_fault, args=("ESP32 link established; reset required",), daemon=True).start()
            return True
        except Exception as exc:
            self._report_fault(f"ESP32 unavailable: {exc}")
            time.sleep(0.25)
            return False

    def _handle_hardware_command(self, cmd: str, generation: Optional[int] = None) -> None:
        reconnecting = self._serial is None or not self._serial.is_open
        if not self._ensure_port() or reconnecting:
            return  # discard every command queued prior to the fresh handshake
        with self._pending:
            blocked = self._blocked
            generation = self._estop_generation if generation is None else generation
        if blocked and (cmd.startswith("MOVE:") or cmd == "PUMP:1"):
            return
        try:
            self._exchange(cmd)
            with self._lock:
                self.status.connected = True
                self.status.last_error = None
                if cmd == "HEARTBEAT":
                    self.status.heartbeat_count += 1
                    self.status.comm_timed_out = False
                    self.status.last_heartbeat_ms = time.monotonic()
                elif cmd == "STOP":
                    self.status.left_speed = self.status.right_speed = 0
                elif cmd == "ESTOP":
                    self.status.estop_latched = True
                    self.status.left_speed = self.status.right_speed = 0
                    self.status.pump_on = False
                elif cmd == "RESET_ESTOP":
                    self.status.estop_latched = False
                elif cmd.startswith("MOVE:"):
                    self.status.left_speed, self.status.right_speed = map(int, cmd.split(":")[1:])
                elif cmd.startswith("PUMP:"):
                    self.status.pump_on = cmd.endswith(":1")
                elif cmd.startswith("LIGHT:"):
                    self.status.light_on = cmd.endswith(":1")
            if cmd == "RESET_ESTOP":
                with self._pending:
                    if generation == self._estop_generation:
                        self._blocked = False
                        self._reset_ack.set()
            if cmd == "HEARTBEAT" and self.status.heartbeat_count % 5 == 0:
                line = self._exchange("STATUS")
                values = dict(item.split("=", 1) for item in line[7:].split(","))
                with self._lock:
                    self.status.left_speed = int(values["L"])
                    self.status.right_speed = int(values["R"])
                    self.status.pump_on = values["PUMP"] == "1"
                    self.status.light_on = values["LIGHT"] == "1"
                    self.status.estop_latched = values["ESTOP"] == "1"
                    self.status.comm_timed_out = values["COMM_TIMEOUT"] == "1"
                if values["COMM_TIMEOUT"] == "1":
                    raise RuntimeError("ESP32 watchdog timed out")
                with self._pending:
                    expected_latch = self._blocked
                if values["ESTOP"] == "1" and not expected_latch:
                    raise RuntimeError("ESP32 independently latched E-STOP")
        except Exception as exc:
            self._report_fault(f"UART command fault: {exc}")
