# AgroBot OS 2.0 submission checklist

## Implementation and software readiness

- [x] Inspect V1 implementation, dependencies, full dataset and model artifacts.
- [x] Create Git checkpoint codex/agrobot-v1-checkpoint and upgrade branch codex/agrobot-os-2.0.
- [x] Implement twelve integrated responsive views and full-screen presentation.
- [x] Verify baseline and INT8 evaluation accuracy and file sizes.
- [x] Implement configurable uncertainty rejection, per-inspection latency, top predictions and sample image inference.
- [x] Add serialized operator commands, sequence protection, timeout, E-stop and spray interlocks.
- [x] Migrate SQLite records with environment and inference provenance; add date/class/environment filters and export.
- [x] Prepare USB-first ESP32 firmware, wiring tables and independent safety latch.
- [x] Provide Windows simulation launcher and Linux/Pi deployment instructions.
- [x] Run production build, TypeScript lint/check, dependency checks, backend and browser smoke tests.
- [x] Compile ESP32 firmware using installed toolchain (compile only).
- [x] Create model report, API, architecture, security, troubleshooting, limitations, demo and test reports with actual screenshots.

## Fellowship presentation preparation

- [x] Demonstrate simulation with no physical outputs.
- [x] Show original and INT8 metrics, actual laptop benchmark and limitations.
- [x] Include editable project team and mentor information.
- [ ] Enter the actual team, mentor and institution details.
- [ ] Complete any institution-specific application forms and reviewer presentation requirements.

## Physical hardware acceptance (pending)

- [ ] Verify actual Pi 5/ESP32 link and firmware flash with actuator power isolated.
- [ ] Determine each motor's rated voltage and stall current; validate driver channel current/thermal margin.
- [ ] Verify relay trigger polarity, reset behavior, power isolation and physical E-stop.
- [ ] Test wheel direction at low PWM with wheels lifted and current limiting.
- [ ] Verify disconnect/watchdog shutdown and manual spray timeout with a safe water-only bench arrangement.
- [ ] Measure Pi inference latency, temperature, camera performance and supervised field accuracy.

Software is prepared for the laptop evaluator demonstration. Hardware and field readiness depend on the pending acceptance steps in HARDWARE_SETUP.md.
