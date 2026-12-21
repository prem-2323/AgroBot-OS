# AgroBot OS V1 — Hardware Wiring & Safety Guide

> **CRITICAL SAFETY NOTICE:** Do NOT finalize physical wiring or energize motors until you have verified your actual H-bridge motor driver model, motor voltage/stall current, and 4-channel relay trigger polarity (active-LOW vs active-HIGH) on a bench power supply.

## 1. Raspberry Pi 5 ↔ ESP32 (3.3V GPIO UART)

Using GPIO UART avoids USB-serial Wi-Fi interference on Raspberry Pi 5:

| Raspberry Pi 5 Header | ESP32 DevKit | Signal |
| --- | --- | --- |
| Physical Pin 8 (GPIO14 TXD) | GPIO16 (RX2) | Pi TX → ESP32 RX |
| Physical Pin 10 (GPIO15 RXD) | GPIO17 (TX2) | Pi RX ← ESP32 TX |
| Physical Pin 6 (GND) | GND | Common Ground |

- **UART Settings:** `115200` baud, `8N1`, `3.3V` logic (never connect 5V directly to Pi/ESP32 UART pins).
- Enable Raspberry Pi 5 UART via `sudo raspi-config` → Interface Options → Serial Port → Disable login shell over serial, Enable serial port hardware. Verify `/dev/serial0` or `/dev/ttyAMA0`.

## 2. ESP32 ↔ H-Bridge Motor Driver (Default Pins in `pins.h`)

| Function | ESP32 GPIO |
| --- | --- |
| Left Motor IN1 | GPIO26 |
| Left Motor IN2 | GPIO27 |
| Left Motor PWM (ENA) | GPIO25 |
| Right Motor IN1 | GPIO33 |
| Right Motor IN2 | GPIO32 |
| Right Motor PWM (ENB) | GPIO14 |

## 3. ESP32 ↔ 4-Channel Relay Module

| Function | ESP32 GPIO |
| --- | --- |
| Water Pump Relay | GPIO18 |
| LED Lights Relay | GPIO19 |
| Aux 1 (Spare) | GPIO21 |
| Aux 2 (Spare) | GPIO22 |

- Keep `RELAY_ACTIVE_LOW = true` in `firmware/esp32/pins.h` for standard opto-isolated relay boards, or set `false` if your board triggers on HIGH.

## 4. Physical Motor Power Emergency Cutoff

Install a **physical inline toggle/E-stop switch** (rated for your motor battery's stall current) between the motor battery positive terminal and the H-bridge motor supply input. Software E-STOP latches PWM to 0, but a physical cutoff switch guarantees zero motor/pump power during bench testing or emergencies.
