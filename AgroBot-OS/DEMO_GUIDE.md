# Evaluator demonstration guide

## Prepare

Start the Windows simulation using start.ps1. Open the console at localhost:8000. Keep the browser focused when testing motion. The amber SIMULATION status identifies the generated camera and virtual controller; uploaded dataset images use actual inference.

## Suggested 5–7 minute demonstration

1. **Overview** — Explain the host resource readings, virtual ESP32, camera state, real stored inspection counts and event history.
2. **Rover Control** — Choose Manual; hold the joystick or W/A/S/D, then release. Show the signed commands and ACK. Trigger E-stop and verify movement is blocked; reset explicitly.
3. **Autonomous Missions** — Create a short timed route; save, start, pause, resume and stop it. Show vision tracking in the simulated crop-row scene and explain sensor limitations.
4. **AI Crop Scanner** — Select a held-out sample, click Analyze example and review the result, confidence, top predictions and latency. Try a non-maize or featureless photograph to demonstrate rejection. Use a real sample for model demonstration because the generated simulation scene is not a validated maize photograph.
5. **Disease Library** — Explore all eight labels and use the Detection history links.
6. **Smart Spraying** — Request a bounded simulated water action, verify expiry and view request logs. For patrol start with operator approval; automatic mode requires the confirmation checkbox. The actual physical relay stays disabled.
7. **Field Analytics and AI Model Centre** — Show real records, filter dates/classes, export CSV and explain the reproduced model performance.
8. **Presentation Mode** — Enter fullscreen, step through architecture, AI evidence, demonstration links and roadmap. Exit fullscreen to explore the full console.

Complete team and mentor details in About AgroBot before the evaluator session. Team identity is not prefilled.

## Troubleshooting during the demonstration

If controls are locked, confirm the backend connection, browser focus, current mode and E-stop status. Close an extra control tab or wait the lease timeout. Return to the Overview after testing and stop running missions. Use the simulation launcher for all evaluator laptop trials.
