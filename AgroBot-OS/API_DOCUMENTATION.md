# API documentation

Base URL is the origin hosting the AgroBot console. Interactive OpenAPI is served at /docs and /openapi.json.

## Connection and authorization

| Endpoint | Method | Purpose |
|---|---|---|
| /api/health | GET | Version, model, camera, serial and operator health |
| /api/status | GET | Complete state snapshot |
| /api/auth/login | POST | PIN authentication, returns bearer token |
| /api/control/heartbeat | POST | Acquire/renew lease with X-AgroBot-Client |
| /api/control/release | POST | Release matching lease and stop active operation |
| /ws/telemetry | WS | Read-only snapshots every 200 ms |

Hardware commands require the bearer token and active client lease. Browser clients send X-AgroBot-Client and renew every 400 ms. The lease expires after 1.5 seconds by default. Browser motion requests add monotonically increasing X-AgroBot-Sequence values to prevent delayed movement commands from overriding a newer stop. Local scripted simulation clients without a client ID remain supported. E-stop is accepted without authentication; reset requires an acknowledged controller reset and authorization. Control requests are limited to 30 per second per lease.

## Controls and operation

| Path | Method | JSON fields |
|---|---|---|
| /api/mode | POST | mode: manual, route, vision, ai |
| /api/motor/move | POST | direction and speed, or left and right signed PWM |
| /api/motor/stop | POST | — |
| /api/estop | POST | — |
| /api/estop/reset | POST | — |
| /api/relay/pump | POST | on, duration_sec (0.5–5; configured cap applies) |
| /api/relay/light | POST | on |
| /api/routes | GET/POST | name, steps on POST |
| /api/routes/{id} | DELETE | — |
| /api/routes/execute | POST | name, steps [{direction,speed,duration}] |
| /api/routes/pause / resume / stop | POST | — |
| /api/vision/start / stop | POST | — |
| /api/ai-patrol/start | POST | move_duration_sec, move_speed, spray_duration_sec, max_cycles, auto_spray_water, auto_spray_confirmed |
| /api/ai-patrol/decision | POST | decision: spray or skip |
| /api/ai-patrol/stop | POST | — |

Steps have positive duration up to 30 s and routes are limited to 300 s. PWM is clamped to the configured maximum. Patrol automatic water use requires explicit confirmation. Spray events report requested actions; simulated output never energizes a relay.

## Camera, AI and data

| Endpoint | Method | Purpose |
|---|---|---|
| /api/camera/stream | GET | multipart MJPEG |
| /api/camera/snapshot | GET | JPEG |
| /api/camera/vision-overlay | GET | Experimental navigation visualization |
| /api/disease/inspect-live | POST | Capture latest fresh frame |
| /api/disease/inspect-upload | POST | Multipart file, max 10 MiB |
| /api/disease/spray | POST | inspection_id, duration_sec (validated) |
| /api/disease/history | GET | Recent inspections |
| /api/spray/history | GET | Spray request events |
| /api/missions | GET | Mission records |
| /api/logs | GET | Structured system events |
| /api/analytics | GET | start, end (exclusive), label, environment filters |
| /api/reports/export.csv | GET | Same filters, CSV |
| /api/models | GET | Evaluation and dataset manifest |
| /api/settings | GET/POST | Runtime calibration fields |

Inspect responses may be maize_leaf, no_maize_leaf, uncertain or error, with condition where supported, top predictions, confidence, leaf score and actual inference latency. Standard FastAPI errors provide detail with HTTP 400, 401, 409, 413, 422, 429 or 503 depending on cause. Bad uploads and stale camera frames are rejected.
