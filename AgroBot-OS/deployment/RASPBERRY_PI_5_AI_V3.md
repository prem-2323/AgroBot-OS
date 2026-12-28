# AgroBot AI 3.0 — Raspberry Pi 5 (8GB) Deployment & Installation Guide

## 1. Hardware Target
- **Compute:** Raspberry Pi 5 (8GB RAM, 64-bit Raspberry Pi OS Bookworm)
- **Motor & Spray Controller:** Arduino Uno (ATmega328P) over USB Serial (`115200` baud, `/dev/ttyACM0` or `/dev/ttyUSB0`)
- **Dual Cameras:** Left USB Camera (`AGROBOT_LEFT_CAMERA_INDEX=0`), Right USB Camera (`AGROBOT_RIGHT_CAMERA_INDEX=1`), `640×480` MJPG stream
- **Power:** Regulated 5V/5A USB-C PD supply for Pi 5 + separate 12V battery for 2× L298N drivers

## 2. Clean Installation Steps
```bash
git clone https://github.com/prem-2323/AgroBot-OS.git
cd AgroBot-OS
git checkout feature/agrobot-ai-detection-v3

sudo apt-get update
sudo apt-get install -y python3-venv python3-opencv libopenblas0 libgl1 nodejs npm

python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r AgroBot-OS/backend/requirements.txt

cd AgroBot-OS/frontend
npm install
npm run build
cd ..
```

## 3. Recommended Environment Configuration (`AgroBot-OS/.env`)
```ini
AGROBOT_SIMULATION_MODE=false
AGROBOT_SERIAL_PORT=/dev/ttyACM0
AGROBOT_SERIAL_BAUD=115200
AGROBOT_USE_HARDWARE_CAMERA=true
AGROBOT_HARDWARE_CAMERA_SIDES=both
AGROBOT_LEFT_CAMERA_INDEX=0
AGROBOT_RIGHT_CAMERA_INDEX=1
AGROBOT_CAMERA_WIDTH=640
AGROBOT_CAMERA_HEIGHT=480
AGROBOT_CAMERA_FPS=20
AGROBOT_CAMERA_STALE_MS=1000

# AgroBot AI 3.0 Settings
AGROBOT_AI_MODEL_VARIANT=fp32
AGROBOT_ONNX_INTRA_THREADS=2
AGROBOT_AI_MAX_LEAVES_PER_FRAME=4
AGROBOT_AI_MIN_BLUR_SCORE=12.0
AGROBOT_AI_MIN_BRIGHTNESS=35.0
AGROBOT_CONFIDENCE_THRESHOLD=0.65
AGROBOT_DETECTION_STABILITY_FRAMES=2
AGROBOT_SPRAY_PULSE_DURATION_SEC=2.0
AGROBOT_SPRAY_COOLDOWN_SEC=4.0
AGROBOT_AUTO_SPRAY_INTERVAL_SEC=0.4
AGROBOT_ALLOW_MOVE_WHILE_SPRAYING=true
```

## 4. Raspberry Pi 5 CPU & Memory Optimization Design
- **Sequential Alternated Scheduling:** `SprayDecisionEngine` inspects Left Camera and Right Camera sequentially (`_detections.inspect_side("left")` then `"right"`), preventing simultaneous ONNX Runtime thread oversubscription on the 4-core Cortex-A76 CPU.
- **Controlled Threading:** `AGROBOT_ONNX_INTRA_THREADS=2`, `inter_op_num_threads=1`.
- **Fresh-Frame / Stale-Frame Gating:** Unchanged `frame_seq` frames are skipped; frames older than `1000 ms` or frozen hardware USB streams trigger `CAMERA_OFFLINE` and immediately halt spraying on that side.
- **Dual-Head + FP32 Tradeoff:** FP32 (`8.92 MB`) is default because host verification measured `+1.50%` higher accuracy (`93.03%` vs `91.53%`), `+3.13%` higher Macro F1 (`92.45%` vs `89.32%`), and `~2×` lower CPU inference latency than QDQ INT8 (`5.28 ms` vs `12.43 ms` on host). *Actual Raspberry Pi 5 ARM64 NEON FPS, CPU load, and temperature remain pending physical Pi 5 device measurement.*

## 5. Run Verification Bench Before Enabling Physical Pumps
```bash
sudo usermod -aG dialout,video $USER
cd AgroBot-OS
.venv/bin/python tests/evaluate_ai_v3.py
.venv/bin/python -m pytest tests/ -v
```
Start backend (or enable `deployment/agrobot.service`):
```bash
cd AgroBot-OS/backend
../.venv/bin/python -m uvicorn main:app --host 0.0.0.0 --port 8000
```
