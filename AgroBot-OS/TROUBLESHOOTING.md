# AgroBot OS V1 — Troubleshooting Guide

1. **ESP32 not responding over UART (`/dev/serial0`)**
   - Verify Pi Physical Pin 8 (TX) connects to ESP32 GPIO16 (RX2) and Pin 10 (RX) to GPIO17 (TX2), with common GND on Pin 6.
   - Confirm `raspi-config` has serial login shell disabled and serial hardware enabled.
   - Check `ls -l /dev/serial* /dev/ttyAMA*` and update `AGROBOT_SERIAL_PORT` in `.env`.

2. **USB Webcam stream not showing**
   - Check `ls /dev/video*` on Raspberry Pi 5. Try `AGROBOT_CAMERA_INDEX=0` or `1`.
   - Ensure no other process is holding the camera device.

3. **Motors spin in the wrong direction**
   - Swap the two motor leads on that channel's H-bridge output, or swap `IN1`/`IN2` in `firmware/esp32/pins.h`.

4. **Frontend shows "Simulation Mode" on Raspberry Pi**
   - Edit `.env` and set `AGROBOT_SIMULATION_MODE=false`, then restart `agrobot.service`.

5. **E-STOP stays latched after clearing fault**
   - This is intentional safety behavior. Click **RESET E-STOP** in the top bar; the robot remains stationary until a new movement command is issued.
