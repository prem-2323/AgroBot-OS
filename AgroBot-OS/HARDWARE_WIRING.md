# Hardware Pin Mapping & Raspberry Pi 5 Wiring

## System Components

- **Main Controller:** Raspberry Pi 5 (8GB RAM)
- **Actuator / Safety Controller:** Arduino Uno (USB Serial @ 115200 baud)
- **Motor Drivers:** 2 × L298N Dual H-Bridge Modules
- **Drivetrain:** 4 × DC Gear Motors (2 left motors wired in parallel on Wheel L298N Channel A; 2 right motors on Channel B)
- **Spraying:** 2 × Independent Water Spray Pumps (Pump L298N Channel A & Channel B)
- **Cameras:** 2 × USB Cameras (Left = index `0`, Right = index `1`)
- **Lighting:** 2 × Spray / Inspection LEDs (Left & Right)

## Fixed Arduino Uno Pin Mapping (Non-Negotiable)

### Wheel L298N (Drive Motors)

| Arduino Uno Pin | Wheel L298N Pin | Function |
|---|---|---|
| `D5` (PWM) | `ENA` | Left Drive Pair Speed (PWM 0–255) |
| `D6` (PWM) | `ENB` | Right Drive Pair Speed (PWM 0–255) |
| `D7` | `IN1` | Left Pair Direction A |
| `D8` | `IN2` | Left Pair Direction B |
| `D9` | `IN3` | Right Pair Direction A |
| `D10` | `IN4` | Right Pair Direction B |

### Pump L298N (Left & Right Water Pumps)

| Arduino Uno Pin | Pump L298N Pin | Function |
|---|---|---|
| `A4` | `ENA` | Left Pump Enable |
| `A5` | `ENB` | Right Pump Enable |
| `A0` | `IN1` | Left Pump Forward (+) |
| `A1` | `IN2` | Left Pump Return (-) |
| `A2` | `IN3` | Right Pump Forward (+) |
| `A3` | `IN4` | Right Pump Return (-) |

### LEDs & Status

| Arduino Uno Pin | Signal | Function |
|---|---|---|
| `D11` | `LEFT_LED` | Left Spray/Inspection LED |
| `D12` | `RIGHT_LED` | Right Spray/Inspection LED |
| `D13` | `LED_BUILTIN` | Watchdog / E-Stop Heartbeat Status LED |

## Raspberry Pi 5 Setup

1. Connect Arduino Uno to a Raspberry Pi 5 USB port; verify `/dev/ttyACM0` (or `/dev/ttyUSB0`) with `ls -l /dev/serial/by-id/`.
2. Connect Left USB Camera (`AGROBOT_LEFT_CAMERA_INDEX=0`) and Right USB Camera (`AGROBOT_RIGHT_CAMERA_INDEX=1`) to separate USB ports (or powered USB 3.0 hub if bus bandwidth requires).
3. Flash `firmware/arduino_uno/arduino_uno.ino` to the Arduino Uno at 115200 baud with motor/pump battery isolated.
4. Ensure user is in the `dialout` and `video` groups:
   ```bash
   sudo usermod -aG dialout,video $USER
   ```
5. Copy `.env.example` to `.env`, set `AGROBOT_SIMULATION_MODE=false`, `AGROBOT_SERIAL_PORT=/dev/ttyACM0`, `AGROBOT_AUTH_ENABLED=true`, and set a strong `AGROBOT_OPERATOR_PIN`.
6. Follow staged bench verification in [HARDWARE_SETUP.md](HARDWARE_SETUP.md) before energizing 12V actuator rails.
