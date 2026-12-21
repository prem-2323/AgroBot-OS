# Hardware setup and bench acceptance

## Components

Raspberry Pi 5, classic ESP32 DevKit, L298N module, four DC gear motors, 12 V motor battery, USB camera, relay module and water-only spray assembly. Motor ratings, relay polarity and actual module current/thermal performance must be established by bench measurements.

## Serial connection

Prefer the ESP32's USB-to-serial connector. Use a data-capable cable and verify the stable device path with `ls -l /dev/serial/by-id/` or `ls -l /dev/ttyUSB* /dev/ttyACM*`. Grant the service user access to the selected serial device (Raspberry Pi OS commonly uses the dialout group). The firmware defaults to USB serial at 115200 baud. In an Arduino IDE select the actual board and matching serial port; The PWM implementation selects the pre-3.x or newer core API. Compile-only validation passed on ESP32 Arduino core 4.0.0. Upload `firmware/esp32/esp32.ino` with motors and spray power isolated.

The optional GPIO UART2 fallback requires changing USE_USB_SERIAL in pins.h and configuring the Pi's appropriate header UART overlay. Default ESP32 UART pins are RX GPIO16 and TX GPIO17. Cross TX and RX at 3.3 V logic with common signal ground; verify actual Pi 5 UART device/header mapping before connecting.

| ESP32 pin | Signal |
|---|---|
| 26, 27, 25 | Left IN1, IN2, enable PWM |
| 33, 32, 14 | Right IN1, IN2, enable PWM |
| 18 | Pump relay |
| 19 | Lights relay |
| 21, 22 | Spare relays held off |
| 2 | Status LED |

Verify pin availability for the specific ESP32 board. The relay active level is configured in pins.h; the default is active-low. Use safe external biasing so outputs remain de-energized during reset and boot, and compatible isolation/interface circuitry for the actual relay board.

## Power and L298N

The 12 V battery is the motor-side source only, subject to motor voltage rating. For the Pi 5 and its USB camera/serial devices, use a regulated USB-C supply supporting the manufacturer's recommended 5 V / 5 A Power Delivery profile. Reference: [Raspberry Pi 5 specifications](https://www.raspberrypi.com/products/raspberry-pi-5/). Power the ESP32 using its board's documented USB or dedicated logic supply; check the exact board's power options before connecting external power. Reference: [ESP32-DevKitC documentation](https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32/esp32-devkitc/user_guide.html). Do not attach 12 V to either logic supply. Confirm grounding, fusing, wire gauge, isolation and motor transient protection with an electrical supervisor. Remove enable jumpers if the actual L298N board provides them and PWM control is intended. Keep power disconnected while wiring.

The L298 chip is a dual bridge; ST specifies an absolute maximum DC current of 2 A per channel under the datasheet conditions, with separate thermal and power limits. Board heat sinking, voltage drop and load conditions can reduce usable current substantially. Two motors on one bridge have combined stall current; four unknown motors cannot be approved from the battery voltage alone. Measure each motor's rated and stalled current safely with a current-limited supply and choose a driver rated for the combined load. Source: [ST L298 datasheet](https://www.st.com/resource/en/datasheet/l298.pdf).

A physical, rated emergency power cutoff must isolate the motor and pump power circuits. Verify physical cutoff operation independently of the dashboard.

## Staged manual bench tests (pending)

1. With actuator power disconnected, verify UART handshake, ACK/STATUS, startup latch and reconnection behavior on the real Pi and ESP32.
2. Verify relay active level and idle state, including boot, reset and link loss, with a meter and a safe isolated test load.
3. Confirm actual motor voltage, per-motor stall current, combined channel current and driver temperature. Inspect fuses and supply capacity.
4. Lift wheels off the ground, use current limiting and a low PWM limit, and verify direction and stop on command release, E-stop and USB disconnect.
5. With a safe water-only mechanism and isolated electrical connections, verify maximum pump on-time and physical shutdown.
6. Test camera freshness, Pi temperature, latency and real field lighting. Run only supervised low-speed trials in a clear area.

No physical results were inferred from the automated simulation suite.
