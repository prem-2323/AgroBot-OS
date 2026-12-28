# AgroBot OS 2.2 – Final End-to-End Engineering Audit

**Branch:** `fix/agrobot-end-to-end-engineering-audit` (branched from `main` at `eddaf4f`)  
**Target Hardware:** Raspberry Pi 5 (8GB) + Arduino Uno (ATmega328P) + 2 × L298N + 4 DC Gear Motors + 2 Independent Water Pumps + 2 USB Cameras + 2 LEDs

---

## 1. Critical Bug List & Root Causes

| # | Area | Critical Defect | Root Cause | Resolution |
|---|---|---|---|---|
| 1 | Arduino Firmware | LED activation (`LIGHT_LEFT:1`, `LIGHT_RIGHT:1`, `LIGHT:1`) succeeded while E-STOP was latched or communication timed out | Light command handlers omitted `estopLatched \|\| commTimedOut` checks | Added safety guard returning `ERR:LIGHT_BLOCKED` and forcing LEDs OFF when latched or timed out |
| 2 | Arduino Firmware & Sim | Repeated `PUMP_LEFT:1` / `PUMP_RIGHT:1` extended the 5.0s hard pump timeout indefinitely | `setLeftPumpHardware` / `setRightPumpHardware` (and simulated controller) overwrote `leftPumpStartedMs` / `rightPumpStartedMs` even when already ON | Made start timestamps non-extendable (`if (!wasOn)` only) |
| 3 | Arduino Firmware & Sim | Malformed `MOVE:` payloads (e.g., `MOVE:30abc:20`, `MOVE::`, `MOVE:10:20:30`) were accepted via partial `atoi()` | Used `atoi()` without checking full string digits or extra colons | Added strict `parseSignedInt()` rejecting non-numeric suffixes, empty tokens, extra colons, and overflow |
| 4 | Arduino Firmware & Sim | `RESET_ESTOP` could be accepted before an actual `HEARTBEAT` arrived after boot | `lastHeartbeatMs` initialized to `millis()` at startup without tracking `heartbeatReceived` | Added `heartbeatReceived` flag (cleared on watchdog timeout) required by `RESET_ESTOP` |
| 5 | Python Serial Controller | Any valid Arduino `ERR:` rejection (`ERR:BAD_MOVE`, `ERR:ESTOP_LATCHED`, `ERR:PUMP_BLOCKED`) closed the USB port and marked Arduino disconnected | `_exchange()` raised `RuntimeError` for `ERR:` lines, caught by `_handle_hardware_command()` which invoked `_report_fault()` | Separated `ArduinoRejectedError` (valid rejection, preserves USB connection, syncs safety flags) from `TimeoutError` / `SerialException` / `MalformedResponseError` |
| 6 | Python Serial Controller | `MalformedResponseError` vs `STATUS` parsing errors and initial handshake `STATUS` sync | Initial `_ensure_port()` did not apply parsed `STATUS` fields and `estop_latched` started `False` in hardware init | Added `_parse_and_apply_status_locked()`, initialized `estop_latched=not settings.simulation_mode`, and synced hardware `EVENT:PUMP_*_TIMEOUT` |
| 7 | Motor & Safety Policy | `SafetyManager.is_motor_allowed()` ignored `allow_move_while_spraying`, while `RouteExecutor` and `MissionManager` checked `is_movement_allowed()` | Legacy `pump_started_at` check was separate from dual-camera `SprayDecisionEngine` and `allow_move_while_spraying` | Unified `SafetyManager.is_motor_allowed()` across `MotorController`, `RouteExecutor`, `MissionManager`, and `main.py` using `_dual_pump_active_fn` + `allow_move_while_spraying` |
| 8 | Mission Exclusivity | Manual driving and mission controllers could conflict if mission state flags weren't all checked | `dispatch_manual_move()` only checked `mode != "manual"` and `set_vision_active(True)` did not stop active route/patrol | Added explicit mutual-exclusion checks in `dispatch_manual_move()` and `MissionManager.set_vision_active(True)` |
| 9 | Precision Spray Engine | Persistent disease continuously re-sprayed after every cooldown expiry | Duplicate prevention relied only on nullable `inspection_id`, which refreshed every 3s in auto mode | Implemented per-side detection-episode state machine (`episode_id`, `episode_active`, `episode_condition`) in `DualDetectionManager` + `last_sprayed_episode_id` in `SprayDecisionEngine` |
| 10 | Precision Spray Engine | Firmware 5s pump hard-timeout wasn't synced back into `SprayDecisionEngine` state | `step_once()` only checked `now - started_at >= duration_sec`, not `arduino_st["left_pump_on"]` | Synced hardware pump OFF back to `SidePumpState.active` and cooldown when Arduino reports pump OFF |
| 11 | Frontend UI | `SmartSpraying.tsx`, `ManualDrive.tsx`, `RouteBuilder.tsx`, and `HardwareMonitoring.tsx` relied partially on legacy `state.spray.active` and misrepresented live camera status | Dual-camera & dual-pump fields existed in snapshot but weren't wired consistently across all pages | Updated `SmartSpraying.tsx` with full dual-pump, dual-camera, confidence, decision, cooldown, Arduino ACK, and E-stop cards; aligned `ManualDrive`, `RouteBuilder`, and `HardwareMonitoring` |

---

## 2. Files Modified

- `AgroBot-OS/firmware/arduino_uno/arduino_uno.ino`
- `AgroBot-OS/backend/arduino_uno_controller.py`
- `AgroBot-OS/backend/dual_detection_manager.py`
- `AgroBot-OS/backend/spray_decision_engine.py`
- `AgroBot-OS/backend/safety_manager.py`
- `AgroBot-OS/backend/mission_manager.py`
- `AgroBot-OS/backend/route_executor.py`
- `AgroBot-OS/backend/main.py`
- `AgroBot-OS/frontend/src/types.ts`
- `AgroBot-OS/frontend/src/pages/Dashboard.tsx`
- `AgroBot-OS/frontend/src/pages/SmartSpraying.tsx`
- `AgroBot-OS/frontend/src/pages/ManualDrive.tsx`
- `AgroBot-OS/frontend/src/pages/RouteBuilder.tsx`
- `AgroBot-OS/frontend/src/pages/HardwareMonitoring.tsx`
- `AgroBot-OS/tests/test_agrobot.py`
- `AgroBot-OS/tests/test_dual_camera_precision.py`
- `AgroBot-OS/docs/screenshots/overview.png`, `crop-scanner.png`, `mobile-overview.png`

---

## 3. Arduino Uno Compilation Results (ATmega328P)

Command executed:
```powershell
arduino-cli compile --fqbn arduino:avr:uno AgroBot-OS\firmware\arduino_uno
```
Observed output:
- **Status:** Compiled cleanly with 0 errors and 0 warnings (`arduino:avr` 1.8.8)
- **Program Storage:** `6708 bytes` (20% of 32,256 bytes maximum)
- **Dynamic Memory (SRAM):** `598 bytes` (29% of 2,048 bytes maximum; 1,450 bytes free)

Fixed pin mapping verified intact:
- Wheel L298N: `ENA=D5`, `ENB=D6`, `IN1=D7`, `IN2=D8`, `IN3=D9`, `IN4=D10`
- Pump L298N: `ENA=A4`, `ENB=A5`, `IN1=A0`, `IN2=A1`, `IN3=A2`, `IN4=A3`
- LEDs: `LEFT=D11`, `RIGHT=D12`

---

## 4. Serial Protocol Compatibility Results

Verified alignment between `arduino_uno.ino` and `ArduinoUnoController`:
- **Baud / Framing:** `115200` baud, `\n`-terminated ASCII.
- **Commands & ACKs:** `HEARTBEAT`, `ESTOP`, `RESET_ESTOP`, `STOP`, `STATUS`, `MOVE:<l>:<r>`, `PUMP_LEFT:0|1`, `PUMP_RIGHT:0|1`, `PUMP_SIDE:LEFT|RIGHT|BOTH|OFF`, `LIGHT_LEFT:0|1`, `LIGHT_RIGHT:0|1`, `LIGHT_SIDE:OFF` (plus legacy `PUMP:0|1`, `LIGHT:0|1`).
- **`STATUS` Format:** `STATUS:L=<l>,R=<r>,PL=<0|1>,PR=<0|1>,LL=<0|1>,LR=<0|1>,ESTOP=<0|1>,COMM_TIMEOUT=<0|1>`, validated strictly by `_parse_and_apply_status_locked()`.
- **Error Separation:** `ERR:ESTOP_LATCHED`, `ERR:NO_HEARTBEAT`, `ERR:PUMP_BLOCKED`, `ERR:LIGHT_BLOCKED`, `ERR:BAD_MOVE`, `ERR:UNKNOWN_CMD` are handled as `ArduinoRejectedError` without breaking the USB serial connection.

---

## 5. Backend & Automated Test Results

Command executed:
```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_agrobot.py tests/test_dual_camera_precision.py -v
```
- **Result:** **24 / 24 PASSED** in `15.04s`:
  - All 15 existing tests in `tests/test_agrobot.py` passed.
  - All 9 tests in `tests/test_dual_camera_precision.py` passed, including:
    - Arduino Uno protocol commands, mock ACK/disconnect, non-extendable pump timers, strict `MOVE` parser, LED interlock, `ERR:` non-disconnect handling, and malformed `STATUS` fault handling.
    - Independent Left/Right camera capture & single-camera disconnect isolation.
    - Verified-ACK stale-match prevention & cross-prefix pump queue coalescing.
    - Fresh-frame gate, camera-drop pump shutoff, and manual/auto mode mutual exclusion.
    - Complete Scenarios **A through J** (Left disease, Right disease, Both diseased, Both healthy, Left offline + Right healthy, Uncertain below threshold, Continuous-disease episode duplicate prevention, USB communication loss shutdown, E-STOP during motion + spray, and simultaneous motion + spray policy).

---

## 6. Frontend Build & Browser Smoke Results

- **TypeScript Check (`npx tsc --noEmit`):** Passed with 0 errors.
- **Production Build (`npm run build`):** Passed in `9.62s` (`dist/` bundle generated).
- **Playwright Browser Smoke (`tests/browser_smoke.py`):** Passed across all **12 desktop (`1440×900`)**, **12 mobile (`390×844`)**, and **tablet (`800×1000`)** routes with 0 console or page errors, verifying motion release, route pause/resume, ONNX inference, simulated spray, E-STOP/reset, and theme switching.

---

## 7. Remaining Physical Hardware Validation Tasks

All automated checks above ran in simulation or against mock serial streams. The following require physical bench hardware:
1. Flashing `arduino_uno.ino` onto the actual Arduino Uno over USB.
2. Verifying USB serial handshake, 100 ms heartbeat, and 500 ms watchdog cutoff with 12 V actuator power isolated.
3. Measuring stall/running current and thermal rise across both L298N drivers (4 DC gear motors + 2 pumps).
4. Verifying simultaneous dual USB webcam (`640×480`) throughput, CPU load, and USB bus bandwidth on Raspberry Pi 5.
5. Verifying real-world wheel direction, pump polarity, LED indicators, physical E-STOP cutoff switch, and field maize screening accuracy.

---

## 8. Raspberry Pi 5 Deployment Instructions

```bash
# 1. Flash Arduino Uno (with 12 V motor/pump battery disconnected)
arduino-cli upload -p /dev/ttyACM0 --fqbn arduino:avr:uno AgroBot-OS/firmware/arduino_uno

# 2. Configure Raspberry Pi 5 permissions & environment
cd /home/pi/AgroBot-OS
sudo usermod -aG dialout,video $USER
ls -l /dev/serial/by-id/ /dev/video*

cp .env.example .env
# Edit .env:
#   AGROBOT_SIMULATION_MODE=false
#   AGROBOT_SERIAL_PORT=/dev/ttyACM0
#   AGROBOT_LEFT_CAMERA_INDEX=0
#   AGROBOT_RIGHT_CAMERA_INDEX=1
#   AGROBOT_ALLOW_MOVE_WHILE_SPRAYING=true
#   AGROBOT_AUTH_ENABLED=true
#   AGROBOT_OPERATOR_PIN=<strong-pin>

# 3. Install & run
bash install.sh
bash start.sh
```

---

## 9. Final Hardware Bench Test Checklist

- [ ] **Power Isolation:** Verify 12 V motor/pump rails are fused and isolated via physical E-STOP switch before USB connection.
- [ ] **Arduino Handshake:** Connect Uno USB; verify `/api/hardware/arduino` shows `connected: true`, `estop_latched: true`, and `heartbeat_count` increasing at ~10 Hz.
- [ ] **USB Disconnect Fault:** Unplug Uno USB while armed; verify all motors/pumps/LEDs cut off within 500 ms and backend latches E-STOP.
- [ ] **Dual USB Cameras:** Verify `/api/cameras/status` reports both `left` and `right` healthy at `640×480` without USB bandwidth drops; unplug one camera and confirm only that side reports offline.
- [ ] **Left / Right / Both Pumps & LEDs:** With water-only reservoir, verify `Left Pump` (`A0/A1/A4` + `D11`), `Right Pump` (`A2/A3/A5` + `D12`), `Both Pumps`, and 5.0s firmware / 4.0s software auto-shutoff.
- [ ] **Drive & Simultaneous Spray (Wheels Lifted):** Verify `D5–D10` wheel directions, 30 ms reversal dead-time, 500 ms move timeout, and driving while side pumps spray (`AGROBOT_ALLOW_MOVE_WHILE_SPRAYING=true`).
- [ ] **Auto Precision Spray Dry Run:** Enable Automatic Spraying with confirmation; present diseased/healthy/non-maize leaves to each camera and verify episode-level single-shot spraying and cooldown behavior.
