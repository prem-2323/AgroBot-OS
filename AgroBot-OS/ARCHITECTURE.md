# Architecture

```mermaid
flowchart LR
  B[Browser / React console] <-->|REST controls and WebSocket telemetry| P[FastAPI on Raspberry Pi 5]
  P --> D[(SQLite inspections, mission and event history)]
  C[USB camera] --> O[OpenCV frame pipeline]
  O --> P
  O --> A[ONNX Runtime / INT8 MobileNetV2]
  A --> P
  O --> V[Crop row segmentation and PID]
  V --> M[Mission coordinator and safety]
  P --> M
  M --> Q[Prioritized serial command queue]
  Q <-->|ACK, heartbeat, STATUS| E[ESP32 firmware]
  E --> H[H-bridge PWM]
  E --> R[Water relay and lights]
```

## Runtime responsibilities

| Layer | Responsibility |
|---|---|
| Browser | Twelve views, operator lease heartbeat, release/focus-loss handling, accessible theme, CSV/report navigation |
| FastAPI | JSON request validation, authorization, lease control, stream, telemetry snapshots, diagnostics and persistence |
| Camera manager | One shared capture thread, JPEG stream, frame age and real measured frame rate |
| Model | RGB 224×224 ImageNet normalized tensor, eight condition probabilities and maize-presence score |
| Mission coordinator | Mutually exclusive manual/route/vision/patrol modes; motor/spray interlocks; timing and approval |
| Serial manager | Single worker, prioritized stop queue, coalesced movement, exact ACK, reconnect handshake and status polling |
| ESP32 | Independent heartbeat and movement expirations, E-stop latch, direction dead-time and pump cap |

The HTTP control endpoint requires a current single-operator lease in hardware mode. Telemetry WebSocket is read-only. The browser renews the lease while focused; loss expires or releases it and stops actuators. On physical startup/reconnection the ESP32 receives E-stop, heartbeat and status handshake before reset is allowed.

## Storage

SQLite tables contain inspections, missions, routes, event logs and spray requests. Existing inspections migrate in place with nullable latency and simulation fields plus a legacy source tag. Historic entries without provenance appear as Legacy. New inspections retain environment and source; missions and event logs also carry the environment. Each DB operation opens and closes its connection under a lock. Captures are saved by timestamp.

## Simulation

Physical serial and relay outputs are disabled. Generated crop-row and leaf views demonstrate UI integration, while uploaded real dataset images use actual ONNX inference. System resource values are measured on the host. The virtual serial controller is separate from hardware validation.
