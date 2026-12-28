# Arduino Uno + dual L298N integration

This branch adds a separate Uno firmware target; the existing ESP32 firmware is preserved.

## Existing wiring retained
- Wheel driver: ENA D5, ENB D6, IN1 D7, IN2 D8, IN3 D9, IN4 D10.
- Pump driver: ENA A4, ENB A5, IN1 A0, IN2 A1, IN3 A2, IN4 A3.
- Optional left/right LEDs: D11 and D12 (new wiring, not assumed connected).

The two wheel motors on each side are paralleled on one H-bridge channel. Check each motor's stall current and the combined current against the L298N board, connectors, wiring and supply. If the current is too high, do not parallel them on one channel; use a suitably rated driver.

Use separate correctly rated motor and pump supplies. Join supply negative, L298N grounds and Arduino GND. Never power motors or pumps from the Uno 5V pin. Remove L298N ENA/ENB jumpers when the enable pins are connected to the Uno. A4/A5 are used as digital ON/OFF enables, not PWM.

## Serial protocol
115200 baud, newline-terminated:
- Existing commands: HEARTBEAT, MOVE:left:right, STOP, PUMP:0|1, LIGHT:0|1, ESTOP, RESET_ESTOP, STATUS.
- Side-specific additions: PUMP_LEFT:0|1, PUMP_RIGHT:0|1, PUMP_SIDE:LEFT|RIGHT|BOTH|OFF, LIGHT_LEFT:0|1, LIGHT_RIGHT:0|1, LIGHT_SIDE:LEFT|RIGHT|BOTH|OFF.

Boot is E-stop latched, outputs OFF. Heartbeat timeout is 500 ms; movement refresh timeout is 450 ms; each pump has a 3-second hardware maximum. STOP and ESTOP turn both pumps off. RESET_ESTOP never resumes motion.

## Backend compatibility and limitations
The current backend's existing PUMP:1 command starts both pumps, so the firmware is backward compatible. The current frontend/API has only a single pump control; it does not yet select left/right pumps based on camera inference. The existing CameraManager opens one camera only. Dual-camera inference and side-to-side pump selection require a separate backend/API/frontend integration and hardware validation; this firmware alone does not implement automatic detection-based spraying.

For initial tests, keep actuator power isolated and pumps dry. Verify STATUS, heartbeat, E-stop and STOP before powering wheels; test raised wheels at low speed, then water pumps with clean water. Do not use pesticides until flow, pressure, nozzle, weather, emergency-stop and supervised spray validation are complete.
