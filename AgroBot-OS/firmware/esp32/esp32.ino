#include <Arduino.h>
#include "pins.h"
#include "safety.h"
#include "motors.h"
#include "relays.h"
#include "protocol.h"

// ============================================================================
// AgroBot OS V1 - ESP32 Actuator & Safety Firmware
// Communicates with Raspberry Pi 5 over 3.3V GPIO UART2 at 115200 baud.
// ============================================================================

HardwareSerial PiSerial(2);
Stream& controlSerial = USE_USB_SERIAL ? static_cast<Stream&>(Serial) : static_cast<Stream&>(PiSerial);

MotorController motors;
RelayController relays;
SafetyState safety;
ProtocolParser parser;

unsigned long lastBlinkMs = 0;
bool ledState = false;

void setup() {
  // Initialize safe stationary outputs first
  motorsInit(motors);
  relaysInit(relays);

  pinMode(STATUS_LED_PIN, OUTPUT);
  digitalWrite(STATUS_LED_PIN, LOW);

  Serial.begin(UART_BAUD);
  if (!USE_USB_SERIAL) PiSerial.begin(UART_BAUD, SERIAL_8N1, UART_RX_PIN, UART_TX_PIN);

  safetyInit(safety, millis());
  controlSerial.println("READY:AGROBOT_ESP32_V2");
}

void loop() {
  unsigned long nowMs = millis();

  // 1. Poll incoming UART commands from Raspberry Pi 5
  protocolPoll(parser, controlSerial, motors, relays, safety, nowMs);

  // 2. Enforce communication watchdog & independent motor command expiry
  if (safetyCheckTimeouts(safety, nowMs)) {
    motorsStopImmediate(motors);
    if (safety.commTimedOut) {
      relaysEmergencyOff(relays);
    }
  }

  // 3. Non-blocking motor direction dead-time and PWM updates
  if (safetyIsMovementAllowed(safety, nowMs)) {
    motorsUpdate(motors, nowMs);
  } else {
    motorsStopImmediate(motors);
  }

  // 4. Enforce maximum pump activation duration
  if (relaysUpdate(relays, nowMs)) {
    controlSerial.println("EVENT:PUMP_AUTO_OFF_TIMEOUT");
  }

  // 5. Heartbeat status LED (fast blink on fault/estop, slow blink when healthy)
  unsigned long blinkInterval = (safety.estopLatched || safety.commTimedOut) ? 150 : 800;
  if ((nowMs - lastBlinkMs) >= blinkInterval) {
    lastBlinkMs = nowMs;
    ledState = !ledState;
    digitalWrite(STATUS_LED_PIN, ledState ? HIGH : LOW);
  }
}
