# AgroBot OS 2.0
**Precision agricultural robotics | BIRAC E-YUVA Fellowship prototype**

AgroBot combines a locally hosted rover control console, camera-based maize screening, supervised route execution and a water-only spray demonstration. A Raspberry Pi 5 runs FastAPI, OpenCV, ONNX Runtime and SQLite. An ESP32 handles signed motor PWM, relay commands and independent watchdogs.

## Quick start — Windows laptop simulation

From the repository root:

```powershell
powershell -ExecutionPolicy Bypass -File .\AgroBot-OS\start.ps1 -Install
```

Open [http://localhost:8000](http://localhost:8000). Subsequent starts use `powershell -ExecutionPolicy Bypass -File .\AgroBot-OS\start.ps1`. The Windows script forces simulation; no serial port or physical outputs are opened. For a development frontend, run `npm run dev` in `AgroBot-OS/frontend` while the backend runs. Visit localhost:5173.

### Manual startup

```powershell
cd AgroBot-OS
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
cd frontend
npm ci
npm run build
cd ..\backend
$env:AGROBOT_SIMULATION_MODE = "true"
..\.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000
```

The production frontend is served by FastAPI. Interactive API documentation is available at `/docs`.

## Raspberry Pi 5 deployment

Use Raspberry Pi OS 64-bit with Python 3.11+ and supported Node.js/npm. Copy the complete AgroBot-OS directory, including models and resources, to the Pi.

```bash
cd ~/AgroBot-OS
bash install.sh
# Edit .env for the target hardware and select a unique operator PIN.
bash start.sh
```

First run in simulation. With actuator power isolated, complete [HARDWARE_SETUP.md](HARDWARE_SETUP.md). Then set `AGROBOT_SIMULATION_MODE=false`, `AGROBOT_SERIAL_PORT=/dev/serial/by-id/<your-device>` (or the verified ttyUSB/ttyACM path), and `AGROBOT_OPERATOR_PIN` in .env. Restart. Hardware mode requires operator authentication and an explicit E-stop reset after link establishment.

On a trusted local network, use the Pi's IP address or configured hostname and port 8000. Discover it with `hostname -I`. For automatic startup, edit the user and absolute install paths in `deployment/agrobot.service`, then:

```bash
sudo cp deployment/agrobot.service /etc/systemd/system/agrobot.service
sudo systemctl daemon-reload
sudo systemctl enable --now agrobot.service
sudo journalctl -u agrobot.service -f
```

## Evaluation evidence

- Baseline MobileNetV2: 93.03% held-out accuracy (732 maize images).
- INT8 dual-head model: 671/732 (91.67%) accepted and correctly classified, 2,747,016 bytes.
- 4,880 clean maize images, eight labels; 3,415 training, 733 validation, 732 test images.
- Laptop inference results and the configured uncertainty policy are explained in [AI_MODEL_REPORT.md](AI_MODEL_REPORT.md).

## Documentation

[Architecture](ARCHITECTURE.md) · [Hardware setup](HARDWARE_SETUP.md) · [API](API_DOCUMENTATION.md) · [Model report](AI_MODEL_REPORT.md) · [Test report](TEST_REPORT.md) · [Demo guide](DEMO_GUIDE.md) · [Troubleshooting](TROUBLESHOOTING.md) · [Security](SECURITY.md) · [Limitations](LIMITATIONS.md) · [Changelog](CHANGELOG.md) · [Submission checklist](SUBMISSION_CHECKLIST.md)

The application remains a supervised prototype. The software evaluation and laptop simulation are distinct from physical field validation.
