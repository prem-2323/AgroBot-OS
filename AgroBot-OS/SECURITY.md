# Security and operational controls

- Hardware mode requires a nonempty configured operator PIN and a bearer session. Tokens are random and expire after eight hours; failed login attempts are rate limited. Choose a unique PIN and restrict access to the service.
- A single client lease and 30 command/s limit constrain normal HTTP actuator commands. Operator heartbeat expiry, browser release, and E-stop disable active operation.
- The telemetry WebSocket accepts no movement or spray commands. Its Origin is checked; CORS uses configured explicit origins.
- E-stop is intentionally available without login to prioritize shutdown. Reset needs authorization, an active lease and controller acknowledgement.
- Startup and reconnect force the physical controller to E-stop before permitting explicit reset. Lost ACK or serial exceptions revoke movement and queue state.
- Serial commands use range validation and exact ACK matching. Firmware heartbeat and motor-command expiry are independent from the browser.
- SQLite stores local operational records; capture URLs, reports and telemetry are readable on the local network. Deploy only on trusted LANs or a properly secured reverse proxy/VPN if wider access is needed. Built-in TLS, user roles and audit-identifying accounts are outside the current prototype.
- Keep .env private; do not include real operator PINs in version control or fellowship screenshots. Do not expose the rover control port to the public internet.
- Uploaded bytes are bounded and invalid images rejected; generated filenames are controlled by the server.
- A physical emergency power cutoff remains essential. A software or network stop cannot replace validated electrical interlocks.

The listed controls are software design features tested in simulation and with mocked communications. They require independent hardware acceptance before real field deployment.
