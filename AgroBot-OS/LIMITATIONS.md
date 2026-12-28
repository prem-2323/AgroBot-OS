# Limitations

- Supervised timed routes and crop-row vision do not measure distance or provide reliable obstacle avoidance. No ultrasonic, GPS, IMU or encoder readings are present.
- Camera classification applies to a close-up image of maize. It can confuse pathogens, symptoms, insects, other grasses and distant leaves. Crop condition confidence is a model score; field confirmation is needed.
- Dataset imbalance and restricted negative sources limit generalization. The additional runtime uncertainty threshold has not been validated in actual fields.
- Only water is used for the demonstration. Spray request logs record software intent and environment, not volume, pressure, flow or confirmed application. Existing legacy spray flags may reflect V1 behavior.
- The physical Arduino Uno serial link (115200 baud, `/dev/ttyACM0`), firmware flashing, PWM direction, L298N current/thermal margins for 4 DC motors + 2 pumps, and physical emergency power-cutoff require bench verification on the assembled chassis.
- Dual USB camera bandwidth, hardware indices (`0`/`1`), Raspberry Pi 5 CPU temperature, and simultaneous inference throughput require on-device measurement on Raspberry Pi 5.
- `agrobot_uno.ino` was authored against standard ATmega328P Arduino Uno APIs; physical board compilation/flashing was not executed because `arduino-cli` is not installed in this Windows test environment.
- The default application is local-network software with PIN authorization for control, not an internet-facing multi-tenant service. The dashboard retains a stale snapshot labelled disconnected if its WebSocket stops.
- Runtime calibration applies until backend restart; connection, camera and mode deployment changes use .env and service restart.
- Legacy records predating environment/latency tags are displayed as legacy. Team and mentor details are editable browser-local preferences.
- Grad-CAM is unavailable in the exported ONNX INT8 runner. No new model or field trial was inferred from the documented evaluations.
