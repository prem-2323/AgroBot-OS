#ifndef AGROBOT_PINS_H
#define AGROBOT_PINS_H

// ============================================================================
// AgroBot OS V1 - ESP32 Pin & Hardware Configuration
// ============================================================================
// WARNING: Do NOT finalize physical wiring or energize motors until the actual
// H-bridge motor driver, motor voltage, stall current, and relay trigger logic
// (active-LOW vs active-HIGH) have been verified on your bench.
// ============================================================================

// Raspberry Pi 5 <-> ESP32 3.3V GPIO UART (Serial2)
// Pi Physical Pin 8  (TX) -> ESP32 GPIO16 (RX2)
// Pi Physical Pin 10 (RX) -> ESP32 GPIO17 (TX2)
// Pi Physical Pin 6  (GND)-> ESP32 GND
constexpr int UART_RX_PIN = 16;
constexpr int UART_TX_PIN = 17;
constexpr unsigned long UART_BAUD = 115200;
// Use USB-to-serial on a classic ESP32 DevKit; set false for GPIO UART2.
constexpr bool USE_USB_SERIAL = true;

// H-Bridge Motor Driver (Differential Drive: Left pair & Right pair)
// Adjust GPIO assignments to match your verified H-bridge driver.
constexpr int LEFT_MOTOR_IN1 = 26;
constexpr int LEFT_MOTOR_IN2 = 27;
constexpr int LEFT_MOTOR_PWM_PIN = 25;

constexpr int RIGHT_MOTOR_IN1 = 33;
constexpr int RIGHT_MOTOR_IN2 = 32;
constexpr int RIGHT_MOTOR_PWM_PIN = 14;

// ESP32 LEDC PWM Settings
constexpr int PWM_FREQ_HZ = 20000;
constexpr int PWM_RESOLUTION_BITS = 8; // 0..255
constexpr int LEFT_PWM_CHANNEL = 0;
constexpr int RIGHT_PWM_CHANNEL = 1;

// 4-Channel Relay Module (Pump + LED Lights + 2 Spare)
// Most opto-isolated 4-channel relay boards are active-LOW (LOW = ON).
// Verify with your multimeter/relay LED before connecting the pump!
constexpr bool RELAY_ACTIVE_LOW = true;
constexpr int RELAY_PUMP_PIN = 18;
constexpr int RELAY_LIGHT_PIN = 19;
constexpr int RELAY_AUX1_PIN = 21;
constexpr int RELAY_AUX2_PIN = 22;

// Onboard Status LED
constexpr int STATUS_LED_PIN = 2;

#endif // AGROBOT_PINS_H
