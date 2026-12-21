# AgroBot OS 2.0 — QA report

## Test environment

Windows x64 laptop, Python 3.11, Node 22, npm 12, ONNX Runtime 1.32.0, Chromium via Playwright, Arduino CLI with ESP32 core 4.0.0. Runtime tests use a temporary database and captures directory, explicitly force simulation mode and do not open an actual serial device. Firmware is compiled without uploading or energizing outputs.

## Results

| Check | Result | Evidence |
|---|---|---|
| Backend unit/integration tests | PASS | 15 tests |
| SQLite migration | PASS | Existing legacy row retained, defaults/provenance and counts verified |
| Motor command limits and directions | PASS | Signed commands clamped; E-stop blocks motion |
| Watchdog/estop | PASS | Simulated loss latches stop; fresh heartbeat alone does not restore motion; stale reset rejected |
| Serial command and ACK mock | PASS | Exact ACK, timeout, event parsing, priority queue purging delayed motion |
| Route validation, pause/resume | PASS | Simulated timed execution and mission completion |
| Operator lease / security | PASS | Competing clients blocked, release and expiry, rate limit, test-mode hardware PIN authentication |
| AI inference | PASS | Actual ONNX session, uploaded sample, invalid upload path, stored latency, health and reports |
| Simulation spray | PASS | Explicit automatic confirmation, virtual timer/activity, physical pump flag stays off |
| REST and WebSocket | PASS | Status, snapshot inspection, CSV, telemetry and validation |
| Frontend lint and TypeScript | PASS | Strict type and unused-symbol checks |
| Frontend production build | PASS | Vite build, largest JS chunk below 500 kB, locally bundled Inter |
| Browser desktop + mobile routes | PASS | All 12 routes at 1440×900 and 390×844; no page overflow |
| Browser tablet | PASS | 800×1000 overview |
| Browser controls | PASS | Hold/release, timed route pause/resume/stop, sample inference, simulated water, E-stop/reset and theme |
| Browser console | PASS | No errors or uncaught exceptions during smoke test |
| Python package integrity | PASS | pip check found no broken requirements |
| npm production audit | PASS | 0 reported vulnerabilities at test time |
| Full held-out model check | PASS | 681/732 FP32, 671/732 INT8 reproduced |
| Dataset integrity | PASS | 4,880 image SHA256 values match metadata; 0 cross-split groups |
| ESP32 firmware compile | PASS | esp32:esp32:esp32, core 4.0.0; 303,583 B flash (23%), 23,676 B global RAM (7%) |

A Starlette deprecation warning about the test client's HTTPX integration was emitted; all tests completed successfully. The compiler and browser checks used the final source. Browser smoke screenshots are in docs/screenshots and show temporary simulation records, not field measurements.

## Reproduction

From the full project root after running start.ps1 -Install (stop the server for testing if desired):

```powershell
.\AgroBot-OS\.venv\Scripts\python.exe -m pytest -q AgroBot-OS/tests
.\AgroBot-OS\.venv\Scripts\python.exe -m pip check
npm --prefix AgroBot-OS/frontend run lint
npm --prefix AgroBot-OS/frontend run build
npm --prefix AgroBot-OS/frontend audit --omit=dev
.\AgroBot-OS\.venv\Scripts\python.exe -m pip install playwright
.\AgroBot-OS\.venv\Scripts\python.exe -m playwright install chromium
.\AgroBot-OS\.venv\Scripts\python.exe AgroBot-OS/tests/browser_smoke.py
.\AgroBot-OS\.venv\Scripts\python.exe AgroBot-OS/tests/evaluate_models.py
```

With the ESP32 Arduino core installed, compile without opening a serial port or uploading:

```powershell
arduino-cli compile --fqbn esp32:esp32:esp32 AgroBot-OS/firmware/esp32
```

## Screenshots

[Overview](docs/screenshots/overview.png) · [Crop scanner](docs/screenshots/crop-scanner.png) · [Model centre](docs/screenshots/model-centre.png) · [Mobile light theme](docs/screenshots/mobile-overview.png)

## Physical tests pending / skipped intentionally

Pi 5 deployment/on-device inference benchmark, physical ESP32 firmware upload and serial protocol on real hardware, USB disconnect and watchdog motor response, combined motor stall current, driver thermal margin, safe relay/pump wiring, physical power cutoff, camera performance under field lighting and agronomic field screening. These require the actual components, power isolation and supervision. See HARDWARE_SETUP.md. Simulation and compile results provide software evidence only.
