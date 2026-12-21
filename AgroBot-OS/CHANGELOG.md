# Changelog

## 2.1.0

### Product Polish & Evaluator Experience
- Original AgroBot SVG logo, custom favicon, lightweight startup splash, collapsible desktop sidebar, and mobile drawer backdrop.
- Command-centre Overview dashboard with live CPU/RAM telemetry graph, mission progress, recent crop inspections, alerts, and quick actions.
- Deterministic Canvas agricultural field simulation (perspective maize rows, agricultural soil, simulated spray cones, crop-row overlay, and toggleable top-down rover minimap) with explicit simulation labeling and backend stream fallback.
- Enhanced Rover Control with keyboard activity pills, signed left/right PWM bars, direction indicator, camera fullscreen mode, persistent E-stop, and safety event history.
- Polished AI Crop Scanner with drag-and-drop upload, image preview, top-3 probability bars, maize-presence badge, general management guidance, and printable inspection report.
- Interactive 11-node System Architecture diagram distinguishing implemented software from pending physical hardware validation.
- Expanded 12-slide Presentation Mode with 90-second Quick Demo and 5-minute Full Demo tracks, keyboard shortcuts, and progress bar.
- Added one-click Windows simulation launcher (`Launch_AgroBot_Demo.bat`) and `ATTRIBUTIONS.md`.

## 2.0.0

### Operator experience
- Responsive navy/emerald light and dark console, twelve integrated pages, consistent controls and status feedback.
- Dedicated disease library with held-out examples and educational links, AI model centre, presentation mode and editable project team details.
- Route editing, progress, pause and resume, refreshed mission logs, and filtered analytics/CSV/print.

### Safety and connectivity
- Authenticated single-operator lease, HTTP control command rate limits, focus-loss release and WebSocket telemetry isolation.
- Prioritized serial queue with motion coalescing, exact acknowledgement, status polling and reconnect E-stop handshake.
- USB-first ESP32 transport, fixed overflow handling, PWM core compatibility and pump/motor interlocks.
- Timed spray requests, simulation-only activity, explicit auto-patrol confirmation, structured request history and approval timeout.

### AI and persistence
- Verified original and INT8 results, actual local CPU benchmarks, additional configurable confidence rejection and top predictions.
- SQLite migrations for inference latency, environment and source, bounded image uploads, date-filtered analytics and model resources.

### Deployment and QA
- Windows simulation startup script, Pi deployment and bench checklists, API, architecture, security, limitations and evaluator guide.
- Automated simulation, model inference, lease, serial and mission tests.
