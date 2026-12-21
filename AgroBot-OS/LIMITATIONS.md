# Limitations

- Supervised timed routes and crop-row vision do not measure distance or provide reliable obstacle avoidance. No ultrasonic, GPS, IMU or encoder readings are present.
- Camera classification applies to a close-up image of maize. It can confuse pathogens, symptoms, insects, other grasses and distant leaves. Crop condition confidence is a model score; field confirmation is needed.
- Dataset imbalance and restricted negative sources limit generalization. The additional runtime uncertainty threshold has not been validated in actual fields.
- Only water is used for the demonstration. Spray request logs record software intent and environment, not volume, pressure, flow or confirmed application. Existing legacy spray flags may reflect V1 behavior.
- The physical ESP32 serial link, firmware flashing, PWM direction, relay polarity, stall current, driver heating and power-cutoff behavior require bench verification. A single L298N may be unsuitable for four motors.
- The host telemetry reflects the machine running the backend. Raspberry Pi latency, CPU temperature and camera throughput require on-device measurement.
- The default application is local-network software with PIN authorization for control, not an internet-facing multi-tenant service. The dashboard retains a stale snapshot labelled disconnected if its WebSocket stops.
- Runtime calibration applies until backend restart; connection, camera and mode deployment changes use .env and service restart.
- Legacy records predating environment/latency tags are displayed as legacy. Team and mentor details are editable browser-local preferences.
- Grad-CAM is unavailable in the exported ONNX INT8 runner. No new model or field trial was inferred from the documented evaluations.
