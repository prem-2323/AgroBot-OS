"""Hardware telemetry via psutil (no fabricated sensor values)."""
import platform
import time
from pathlib import Path
from typing import Any, Dict, Optional
import psutil


def _read_pi_temperature_c() -> Optional[float]:
    # 1. Standard Raspberry Pi Linux thermal zone
    thermal_file = Path("/sys/class/thermal/thermal_zone0/temp")
    if thermal_file.exists():
        try:
            raw = thermal_file.read_text(encoding="utf-8").strip()
            return round(float(raw) / 1000.0, 1)
        except Exception:
            pass

    # 2. psutil sensors_temperatures (Linux)
    if hasattr(psutil, "sensors_temperatures"):
        try:
            temps = psutil.sensors_temperatures()
            for key in ("cpu_thermal", "coretemp", "k10temp", "acpitz"):
                entries = temps.get(key)
                if entries:
                    return round(float(entries[0].current), 1)
        except Exception:
            pass

    return None


def collect_system_telemetry() -> Dict[str, Any]:
    mem = psutil.virtual_memory()
    disk = psutil.disk_usage("/")
    return {
        "cpu_percent": round(float(psutil.cpu_percent(interval=None)), 1),
        "ram_percent": round(float(mem.percent), 1),
        "ram_used_gb": round(mem.used / (1024 ** 3), 2),
        "ram_total_gb": round(mem.total / (1024 ** 3), 2),
        "disk_percent": round(float(disk.percent), 1),
        "temperature_c": _read_pi_temperature_c(),
        "uptime_sec": max(0, int(time.time() - psutil.boot_time())),
        "disk_free_gb": round(disk.free / (1024 ** 3), 2),
        "platform": platform.system(),
        "arch": platform.machine(),
    }
