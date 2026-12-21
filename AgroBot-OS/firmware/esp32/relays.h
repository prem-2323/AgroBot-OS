#ifndef AGROBOT_RELAYS_H
#define AGROBOT_RELAYS_H

#include <Arduino.h>
#include "pins.h"
#include "safety.h"

// ============================================================================
// AgroBot OS V1 - 4-Channel Relay Controller (Water Pump & LED Lights)
// ============================================================================

struct RelayController {
  bool pumpOn = false;
  bool lightOn = false;
  unsigned long pumpActivatedAtMs = 0;
};

inline void writeRelayPin(int pin, bool on) {
  if (RELAY_ACTIVE_LOW) {
    digitalWrite(pin, on ? LOW : HIGH);
  } else {
    digitalWrite(pin, on ? HIGH : LOW);
  }
}

inline void relaysInit(RelayController& rc) {
  writeRelayPin(RELAY_PUMP_PIN, false);
  writeRelayPin(RELAY_LIGHT_PIN, false);
  writeRelayPin(RELAY_AUX1_PIN, false);
  writeRelayPin(RELAY_AUX2_PIN, false);
  pinMode(RELAY_PUMP_PIN, OUTPUT);
  pinMode(RELAY_LIGHT_PIN, OUTPUT);
  pinMode(RELAY_AUX1_PIN, OUTPUT);
  pinMode(RELAY_AUX2_PIN, OUTPUT);

  writeRelayPin(RELAY_PUMP_PIN, false);
  writeRelayPin(RELAY_LIGHT_PIN, false);
  writeRelayPin(RELAY_AUX1_PIN, false);
  writeRelayPin(RELAY_AUX2_PIN, false);

  rc.pumpOn = false;
  rc.lightOn = false;
  rc.pumpActivatedAtMs = 0;
}

inline void relaySetPump(RelayController& rc, bool on, unsigned long nowMs) {
  if (rc.pumpOn == on) return;
  rc.pumpOn = on;
  writeRelayPin(RELAY_PUMP_PIN, on);
  rc.pumpActivatedAtMs = on ? nowMs : 0;
}

inline void relaySetLight(RelayController& rc, bool on) {
  rc.lightOn = on;
  writeRelayPin(RELAY_LIGHT_PIN, on);
}

inline void relaysEmergencyOff(RelayController& rc) {
  relaySetPump(rc, false, 0);
}

inline bool relaysUpdate(RelayController& rc, unsigned long nowMs) {
  // Enforce maximum continuous pump activation duration
  if (rc.pumpOn && rc.pumpActivatedAtMs > 0) {
    if ((nowMs - rc.pumpActivatedAtMs) >= PUMP_MAX_ON_MS) {
      relaySetPump(rc, false, nowMs);
      return true; // Pump auto-shutoff triggered
    }
  }
  return false;
}

#endif // AGROBOT_RELAYS_H
