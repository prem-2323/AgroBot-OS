# AgroBot OS V1

Vision-Based AI Agricultural Rover with Wireless Control and Semi-Autonomous Navigation — designed for **Raspberry Pi 5 (8GB)**, **ESP32**, **USB Webcam**, **H-Bridge Motor Driver**, **4-Channel Relay**, **Water Pump**, and **LED Lights** (no ultrasonic sensors, wheel encoders, IMU, or GPS required).

## Quick Start (Windows / Laptop Simulation Mode)

1. **Backend:**
   ```bash
   cd AgroBot-OS/backend
   python -m uvicorn main:app --host 0.0.0.0 --port 8000
   ```
2. **Open Dashboard:** Visit `http://localhost:8000` (with built `frontend/dist`) or run Vite dev server (`cd AgroBot-OS/frontend && npm run dev`).

## Raspberry Pi 5 Deployment

1. Copy `AgroBot-OS/` to `/home/pi/AgroBot-OS`.
2. Run `./install.sh`.
3. Edit `.env` and set `AGROBOT_SIMULATION_MODE=false`.
4. Start with `./start.sh` or install `deployment/agrobot.service` to `/etc/systemd/system/`.
5. Access from any phone/laptop on the local Wi-Fi or Pi hotspot at `http://<RASPBERRY_PI_IP>:8000`.
