# Arduino Uno Serial Protocol Specification (`AGROBOT_UNO_V1`)

- **Transport:** USB Serial (`115200` baud, `8N1`, newline `\n` terminated ASCII commands)
- **Default Raspberry Pi 5 Device:** `/dev/ttyACM0` (overridable via `AGROBOT_SERIAL_PORT`)
- **Firmware:** `firmware/arduino_uno/arduino_uno.ino`

## Startup & Watchdog Handshake

1. On USB serial open, Arduino Uno resets and initializes all wheel motors, both pumps, and both LEDs **OFF** with `estopLatched = true`.
2. Arduino prints `READY:AGROBOT_UNO_V1`.
3. Backend (`ArduinoUnoController`) waits for bootloader reset, clears input buffer, and executes:
   - `ESTOP` -> expects `ACK:ESTOP`
   - `HEARTBEAT` -> expects `ACK:HEARTBEAT`
   - `STATUS` -> expects `STATUS:...`
4. Backend sends `HEARTBEAT` every `100 ms`.
5. If Arduino does not receive `HEARTBEAT` within `500 ms`, it sets `commTimedOut = true`, latches `estopLatched = true`, stops all 4 wheel motors and both pumps immediately, and prints `EVENT:WATCHDOG_TIMEOUT`.

## Command Reference

| Command | Arguments / Range | Expected Reply | Behavior |
|---|---|---|---|
| `HEARTBEAT` | — | `ACK:HEARTBEAT` | Resets 500 ms communication watchdog |
| `MOVE:<left>:<right>` | `-100..100` signed PWM % | `ACK:MOVE:<l>:<r>` | Drives Wheel L298N (`D5..D10`); blocked if E-STOP or timeout |
| `STOP` | — | `ACK:STOP` | Stops wheel motors immediately; pumps operate independently |
| `PUMP_LEFT:0` / `PUMP_LEFT:1` | `0` OFF, `1` ON | `ACK:PUMP_LEFT:0\|1` | Controls Left Pump (`A0/A1/A4`) |
| `PUMP_RIGHT:0` / `PUMP_RIGHT:1` | `0` OFF, `1` ON | `ACK:PUMP_RIGHT:0\|1` | Controls Right Pump (`A2/A3/A5`) |
| `PUMP_SIDE:LEFT` | — | `ACK:PUMP_SIDE:LEFT` | Left Pump ON, Right Pump OFF |
| `PUMP_SIDE:RIGHT` | — | `ACK:PUMP_SIDE:RIGHT` | Left Pump OFF, Right Pump ON |
| `PUMP_SIDE:BOTH` | — | `ACK:PUMP_SIDE:BOTH` | Both Pumps ON |
| `PUMP_SIDE:OFF` | — | `ACK:PUMP_SIDE:OFF` | Both Pumps OFF |
| `LIGHT_LEFT:0` / `LIGHT_LEFT:1` | `0` OFF, `1` ON | `ACK:LIGHT_LEFT:0\|1` | Controls Left LED (`D11`) |
| `LIGHT_RIGHT:0` / `LIGHT_RIGHT:1` | `0` OFF, `1` ON | `ACK:LIGHT_RIGHT:0\|1` | Controls Right LED (`D12`) |
| `LIGHT_SIDE:OFF` | — | `ACK:LIGHT_SIDE:OFF` | Both LEDs OFF |
| `ESTOP` | — | `ACK:ESTOP` | Latches E-STOP; zeroes all motors, pumps, and LEDs |
| `RESET_ESTOP` | — | `ACK:RESET_ESTOP` | Clears E-STOP latch; outputs stay OFF until commanded |
| `STATUS` | — | `STATUS:L=...,R=...,PL=...,PR=...,LL=...,LR=...,ESTOP=...,COMM_TIMEOUT=...` | Returns full actuator & safety telemetry |

## Error & Asynchronous Event Messages

- `ERR:ESTOP_LATCHED` — `MOVE` rejected while E-STOP is latched.
- `ERR:NO_HEARTBEAT` — `MOVE` rejected while watchdog is timed out.
- `ERR:PUMP_BLOCKED` — Pump activation rejected while E-STOP or watchdog timeout is active.
- `ERR:BAD_MOVE` — Out-of-range or malformed `MOVE` payload.
- `ERR:UNKNOWN_CMD` — Unrecognized command string.
- `EVENT:WATCHDOG_TIMEOUT` — Host heartbeat missed for > 500 ms; emergency shutdown triggered.
- `EVENT:PUMP_LEFT_TIMEOUT` / `EVENT:PUMP_RIGHT_TIMEOUT` — Firmware 5000 ms hard pump cap triggered.
