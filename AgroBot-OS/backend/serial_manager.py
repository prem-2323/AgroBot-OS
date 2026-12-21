"""Single-worker UART serial manager with simulation and hardware modes."""
import queue
import threading
import time
from dataclasses import dataclass, field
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
    last_error: Optional[str] = None
    last_heartbeat_ms: float = 0.0
    heartbeat_count: int = 0


class SerialManager:
    """Thread-safe single-worker serial command dispatcher."""

    def __init__(self, db: Database, on_comm_fault: Optional[Callable[[str], None]] = None) -> None:
        self._db = db
        self._on_comm_fault = on_comm_fault
        self._queue: queue.Queue[str] = queue.Queue(maxsize=256)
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

    def start(self) -> None:
        if self._worker_thread and self._worker_thread.is_alive():
            return
        self._stop_event.clear()
        self._worker_thread = threading.Thread(target=self._worker_loop, name="serial-worker", daemon=True)
        self._heartbeat_thread = threading.Thread(target=self._heartbeat_loop, name="serial-heartbeat", daemon=True)
        self._worker_thread.start()
        self._heartbeat_thread.start()
        mode_str = "SIMULATION" if settings.simulation_mode else f"HARDWARE ({settings.serial_port})"
        self._db.add_event("INFO", "serial", f"SerialManager started in {mode_str} mode")

    def stop(self) -> None:
        self._stop_event.set()
        # Send immediate stop before closing
        self._enqueue_nowait("STOP")
        self._enqueue_nowait("PUMP:0")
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
        try:
            self._queue.put_nowait(cmd)
        except queue.Full:
            # Drop oldest if full, prioritize safety commands
            try:
                self._queue.get_nowait()
                self._queue.put_nowait(cmd)
            except Exception:
                pass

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

    def send_reset_estop(self) -> None:
        self.send_command("RESET_ESTOP")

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
                "last_error": self.status.last_error,
                "heartbeat_count": self.status.heartbeat_count,
            }

    def _heartbeat_loop(self) -> None:
        interval = max(0.05, settings.heartbeat_interval_ms / 1000.0)
        while not self._stop_event.is_set():
            self._enqueue_nowait("HEARTBEAT")
            time.sleep(interval)

    def _worker_loop(self) -> None:
        while not self._stop_event.is_set():
            try:
                cmd = self._queue.get(timeout=0.1)
            except queue.Empty:
                if settings.simulation_mode:
                    self._sim_tick()
                continue

            if settings.simulation_mode:
                self._handle_simulated_command(cmd)
            else:
                self._handle_hardware_command(cmd)

    def _sim_tick(self) -> None:
        now = time.monotonic()
        with self._lock:
            if (now - self._sim_last_hb) * 1000.0 > settings.watchdog_timeout_ms:
                self.status.comm_timed_out = True
                self.status.left_speed = 0
                self.status.right_speed = 0
                self.status.pump_on = False
            if self._sim_pump_on_at and (now - self._sim_pump_on_at) >= 5.0:
                self.status.pump_on = False
                self._sim_pump_on_at = None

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
                parts = cmd.split(":")
                if len(parts) == 3:
                    try:
                        left = int(parts[1])
                        right = int(parts[2])
                        if -100 <= left <= 100 and -100 <= right <= 100:
                            self.status.left_speed = left
                            self.status.right_speed = right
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

    def _ensure_port(self) -> bool:
        if self._serial and self._serial.is_open:
            return True
        try:
            self._serial = serial.Serial(
                port=settings.serial_port,
                baudrate=settings.serial_baud,
                timeout=0.15,
                write_timeout=0.2,
            )
            with self._lock:
                self.status.connected = True
                self.status.last_error = None
            self._db.add_event("INFO", "serial", f"Connected to ESP32 on {settings.serial_port}")
            return True
        except Exception as exc:
            with self._lock:
                self.status.connected = False
                self.status.last_error = str(exc)
            return False

    def _handle_hardware_command(self, cmd: str) -> None:
        if not self._ensure_port():
            time.sleep(0.25)
            return
        try:
            assert self._serial is not None
            self._serial.write((cmd + "\n").encode("utf-8"))
            line = self._serial.readline().decode("utf-8", errors="replace").strip()
            with self._lock:
                self.status.connected = True
                self.status.last_error = None
                if line:
                    self.status.last_ack = line
                if cmd == "HEARTBEAT":
                    self.status.heartbeat_count += 1
                    self.status.comm_timed_out = False
                elif cmd == "STOP":
                    self.status.left_speed = 0
                    self.status.right_speed = 0
                elif cmd == "ESTOP":
                    self.status.estop_latched = True
                    self.status.left_speed = 0
                    self.status.right_speed = 0
                    self.status.pump_on = False
                elif cmd == "RESET_ESTOP":
                    self.status.estop_latched = False
                elif cmd.startswith("MOVE:") and line.startswith("ACK:MOVE:"):
                    parts = cmd.split(":")
                    self.status.left_speed = int(parts[1])
                    self.status.right_speed = int(parts[2])
                elif cmd.startswith("PUMP:") and line.startswith("ACK:PUMP:"):
                    self.status.pump_on = cmd.endswith(":1")
                elif cmd.startswith("LIGHT:") and line.startswith("ACK:LIGHT:"):
                    self.status.light_on = cmd.endswith(":1")
        except Exception as exc:
            self._close_port()
            with self._lock:
                self.status.connected = False
                self.status.left_speed = 0
                self.status.right_speed = 0
                self.status.last_error = str(exc)
            if self._on_comm_fault:
                self._on_comm_fault(f"UART communication error: {exc}")
