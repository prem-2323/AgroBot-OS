"""Environment configuration for AgroBot OS 2.0."""
from pathlib import Path
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="AGROBOT_",
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "AgroBot OS 2.2"
    host: str = "0.0.0.0"
    port: int = 8000

    # Simulation mode: when True, never opens physical UART or energizes outputs
    simulation_mode: bool = True

    # Arduino Uno USB Serial (/dev/ttyACM0 or /dev/ttyUSB0 on Raspberry Pi 5)
    serial_port: str = "/dev/ttyACM0"
    serial_baud: int = 115200

    # Dual USB Webcams (Left & Right)
    camera_index: int = 0
    left_camera_index: int = 0
    right_camera_index: int = 1
    use_hardware_camera: bool = False
    hardware_camera_sides: str = "both"  # "both" | "left" | "right"
    camera_width: int = 640
    camera_height: int = 480
    camera_fps: int = 20
    camera_stale_ms: int = 1000

    # Detection stability & Dual Spray Decision Engine
    detection_stability_frames: int = Field(2, ge=1, le=10)
    spray_pulse_duration_sec: float = Field(2.0, ge=0.5, le=5.0)
    spray_cooldown_sec: float = Field(4.0, ge=0.5, le=30.0)
    auto_spray_interval_sec: float = Field(0.4, ge=0.1, le=5.0)
    allow_move_while_spraying: bool = True

    # Safety & Timing
    heartbeat_interval_ms: int = 100
    watchdog_timeout_ms: int = 500
    manual_cmd_timeout_ms: int = 450
    max_motor_speed: int = Field(75, ge=10, le=100)
    default_motor_speed: int = Field(30, ge=10, le=100)
    pump_max_duration_sec: float = Field(4.0, ge=0.5, le=5.0)
    max_route_step_sec: float = 30.0
    max_mission_duration_sec: float = 300.0
    operator_timeout_sec: float = 1.5
    confidence_threshold: float = Field(0.65, ge=0.3, le=0.99)
    ai_model_variant: str = "fp32"  # "fp32" | "int8"
    ai_min_blur_score: float = Field(12.0, ge=1.0, le=500.0)
    ai_min_brightness: float = Field(35.0, ge=5.0, le=120.0)
    ai_max_leaves_per_frame: int = Field(4, ge=1, le=8)
    onnx_intra_threads: int = Field(2, ge=1, le=8)
    vision_min_confidence: float = Field(0.35, ge=0.1, le=0.95)
    vision_base_speed: int = Field(24, ge=10, le=60)
    max_upload_bytes: int = 10 * 1024 * 1024
    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]

    # Paths
    models_dir: Path = BASE_DIR / "models"
    data_dir: Path = BASE_DIR / "data"
    captures_dir: Path = BASE_DIR / "data" / "captures"
    missions_dir: Path = BASE_DIR / "data" / "missions"
    db_path: Path = BASE_DIR / "data" / "agrobot.db"
    frontend_dist_dir: Path = BASE_DIR / "frontend" / "dist"

    # Optional local operator PIN authentication
    auth_enabled: bool = False
    operator_pin: str = ""

    @property
    def requires_auth(self) -> bool:
        return self.auth_enabled or not self.simulation_mode


settings = Settings()
