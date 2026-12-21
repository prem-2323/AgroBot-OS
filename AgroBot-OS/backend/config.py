"""Configuration settings for AgroBot OS V1."""
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="AGROBOT_",
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "AgroBot OS V1"
    host: str = "0.0.0.0"
    port: int = 8000

    # Simulation mode: when True, never opens physical UART or energizes outputs
    simulation_mode: bool = True

    # Raspberry Pi 5 GPIO UART (/dev/serial0 or /dev/ttyAMA0 on Pi 5)
    serial_port: str = "/dev/serial0"
    serial_baud: int = 115200

    # USB Webcam
    camera_index: int = 0
    camera_width: int = 640
    camera_height: int = 480
    camera_fps: int = 20
    camera_stale_ms: int = 1000

    # Safety & Timing
    heartbeat_interval_ms: int = 100
    watchdog_timeout_ms: int = 500
    manual_cmd_timeout_ms: int = 450
    max_motor_speed: int = 75
    default_motor_speed: int = 30
    pump_max_duration_sec: float = 4.0
    max_route_step_sec: float = 30.0
    max_mission_duration_sec: float = 300.0

    # Paths
    models_dir: Path = BASE_DIR / "models"
    data_dir: Path = BASE_DIR / "data"
    captures_dir: Path = BASE_DIR / "data" / "captures"
    missions_dir: Path = BASE_DIR / "data" / "missions"
    db_path: Path = BASE_DIR / "data" / "agrobot.db"
    frontend_dist_dir: Path = BASE_DIR / "frontend" / "dist"

    # Optional local operator PIN authentication
    auth_enabled: bool = False
    operator_pin: str = "1234"


settings = Settings()
