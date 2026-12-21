# AgroBot OS 2.0 — submission report

## Summary

The existing V1 project has been upgraded into a locally hosted, evaluator-friendly precision agriculture prototype with twelve integrated React views, a navy/emerald visual system, Inter Variable typography, Lucide icons, responsive layouts, live data, light and dark modes, and a dedicated fullscreen presentation. The original models and dataset are retained as the evidence baseline.

## Before and after

| Area | V1 | OS 2.0 |
|---|---|---|
| Operator console | Nine screens | Twelve responsive operational and evaluator pages, design system and notifications |
| Driving | Direction and WebSocket commands | Single-operator HTTP control, press/hold joystick, release stop, sequenced motion and acknowledgements |
| Missions | Timed routes, stop | Editing, save, start, pause/resume, progress, route logs and supervised vision tab |
| AI | Class and confidence | Top comparisons, presence rejection, uncertain status, latency, live/upload/sample scanning |
| Crop reference | Existing labels | Eight-class library with held-out image examples and linked detection history |
| Spray | Relay toggle and patrol | Bounded requested duration, simulation relay isolation, explicit automatic confirmation and request history |
| Analytics | Basic class summary | Date/class/environment filters, distribution, trends, confidence, mission outcomes, export and print |
| Models | Files and separate reports | Verified metrics, local holdout repro, size/CPU comparison, split distribution, confusion matrices and class metrics |
| Hardware | Basic telemetry | Host CPU, RAM, storage, uptime, real temperature availability, ACK latency, camera and serial diagnostics |
| Connection and safety | FIFO commands | USB-first serial, exact ACK and STATUS, prioritized E-stop/stop, independent firmware watchdog latch, operator lease |
| Deployment | Shell scripts and brief README | Windows simulation startup, Pi/systemd and ESP32 setup, architecture, security and evidence documentation |

## Architecture

The Pi or laptop runs FastAPI, shared OpenCV capture, ONNX Runtime, mission coordination and SQLite. React receives telemetry through a read-only WebSocket and submits ordinary commands through the authenticated HTTP control API. On intended hardware, a USB serial worker communicates with the ESP32 and receives acknowledgements/status. ESP32 owns PWM, relay outputs, independent movement expiry, heartbeat timeout and E-stop latch. See [ARCHITECTURE.md](ARCHITECTURE.md).

## Files and deliverables

- **Frontend modified:** index.html, package.json, package-lock.json, vite.config.ts, App.tsx, index.css, main.tsx, types.ts, services/api.ts, hooks/useAgroBotSocket.ts; pages Dashboard, ManualDrive, RouteBuilder, DiseaseDetection, HardwareMonitoring, Reports and Settings.
- **Frontend created:** ui.tsx and pages About, DiseaseLibrary, ModelCentre, Presentation, SmartSpraying.
- **Backend modified:** auth, camera_manager, config, database, disease_detection, main, mission_manager, motor_control, route_executor, safety_manager, serial_manager, telemetry and vision_navigation modules.
- **Backend created:** operator_control.py.
- **Firmware modified:** esp32.ino and motors.h, pins.h, protocol.h, relays.h, safety.h.
- **Deployment:** .env.example, install.sh, start.sh, deployment/agrobot.service; new start.ps1.
- **Tests:** expanded test_agrobot.py; new conftest.py, browser_smoke.py, evaluate_models.py.
- **Evidence:** resources/model_information.json, eight representative held-out images, copies of original confusion matrices, browser screenshots.
- **Documentation:** repository README; product README, ARCHITECTURE, HARDWARE_SETUP, API_DOCUMENTATION, AI_MODEL_REPORT, TEST_REPORT, DEMO_GUIDE, TROUBLESHOOTING, SECURITY, LIMITATIONS, CHANGELOG, SUBMISSION_CHECKLIST and this report.

A Git checkpoint for the committed V1 baseline is available on codex/agrobot-v1-checkpoint (73c0d43). The upgrade is on codex/agrobot-os-2.0. A pre-existing edit to the dataset Colab pipeline remains in the working tree.

## Evidence and testing

Both original and INT8 ONNX artifacts ran on Windows CPU against the 732 held-out maize images and reproduced 681/732 (93.03%) and 671/732 (91.67%) respectively. All 4,880 dataset images matched their recorded SHA256. The dual-head INT8 file is 2.75 MB. The additional 0.65 runtime confidence policy designates 41 images uncertain and reports 646 correct predictions among 691 accepted images on the local held-out check.

The UI production build, strict TypeScript lint/check, backend tests and Chromium desktop/mobile smoke tests passed. Firmware compile-only testing passed for an ESP32 board profile. The test report contains the individual results, commands and pending physical tests. See [AI_MODEL_REPORT.md](AI_MODEL_REPORT.md) and [TEST_REPORT.md](TEST_REPORT.md).

## Start the project

From the full repository root, double-click `AgroBot-OS\Launch_AgroBot_Demo.bat` for one-click Windows simulation, or run:

```powershell
powershell -ExecutionPolicy Bypass -File .\AgroBot-OS\start.ps1 -Install
```

Open http://localhost:8000. Subsequent launches omit -Install. For the Pi use bash install.sh then bash start.sh inside the product directory; complete hardware setup first.

## Remaining validation and known limits

The development and test environment used laptop simulation with actual model inference and software tests. The physical Pi and ESP32 link, motor voltage/stall current, L298N suitability, relay polarity and pump power, E-stop cutoff, real camera/field performance and on-device latency require bench testing. The firmware was compiled only. No wheel encoders, GPS, IMU or ultrasonic sensor hardware is present. No measured distance, autonomous obstacle avoidance or physical spray delivery is claimed. Model confidence is a screening score, and Grad-CAM is unavailable in the INT8 export. Complete team and mentor information in the About page before fellowship presentation.

Use [SUBMISSION_CHECKLIST.md](SUBMISSION_CHECKLIST.md) for final readiness and [DEMO_GUIDE.md](DEMO_GUIDE.md) for the evaluator walkthrough.
