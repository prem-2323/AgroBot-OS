#ifndef AGROBOT_SAFETY_H
#define AGROBOT_SAFETY_H

#include <Arduino.h>

// ============================================================================
// AgroBot OS V1 - Safety & Watchdog State
// ============================================================================

constexpr unsigned long HEARTBEAT_TIMEOUT_MS = 500;   // Stop if Pi heartbeat lost > 500ms
constexpr unsigned long MOTOR_CMD_EXPIRY_MS = 600;    // Independent movement expiry
constexpr unsigned long PUMP_MAX_ON_MS = 5000;        // Max continuous pump activation (5s)
constexpr unsigned long DIRECTION_DEADTIME_MS = 40;   // H-bridge shoot-through protection

struct SafetyState {
  bool estopLatched = false;
  bool commTimedOut = false;
  unsigned long lastHeartbeatMs = 0;
  unsigned long lastMotorCmdMs = 0;
  unsigned long lastFaultMs = 0;
  const char* lastFaultReason = "NONE";
};

inline void safetyInit(SafetyState& state, unsigned long nowMs) {
  state.estopLatched = true;
  state.commTimedOut = true; // Start stationary until Pi establishes heartbeat
  state.lastHeartbeatMs = 0;
  state.lastMotorCmdMs = 0;
  state.lastFaultMs = nowMs;
  state.lastFaultReason = "STARTUP_WAIT_HEARTBEAT";
}

inline void safetyLatchEstop(SafetyState& state, unsigned long nowMs, const char* reason) {
  state.estopLatched = true;
  state.lastFaultMs = nowMs;
  state.lastFaultReason = reason;
}

inline bool safetyResetEstop(SafetyState& state) {
  state.estopLatched = false;
  state.lastFaultReason = "NONE";
  return true;
}

inline void safetyFeedHeartbeat(SafetyState& state, unsigned long nowMs) {
  state.lastHeartbeatMs = nowMs;
  state.commTimedOut = false;
}

inline void safetyFeedMotorCmd(SafetyState& state, unsigned long nowMs) {
  state.lastMotorCmdMs = nowMs;
}

inline bool safetyIsMovementAllowed(const SafetyState& state, unsigned long nowMs) {
  if (state.estopLatched) return false;
  if (state.lastHeartbeatMs == 0) return false;
  if ((nowMs - state.lastHeartbeatMs) > HEARTBEAT_TIMEOUT_MS) return false;
  return true;
}

inline bool safetyCheckTimeouts(SafetyState& state, unsigned long nowMs) {
  bool faultTriggered = false;
  if (state.lastHeartbeatMs > 0 && (nowMs - state.lastHeartbeatMs) > HEARTBEAT_TIMEOUT_MS) {
    if (!state.commTimedOut) {
      state.commTimedOut = true;
      state.estopLatched = true;  // A renewed heartbeat must never resume movement.
      state.lastFaultMs = nowMs;
      state.lastFaultReason = "HEARTBEAT_TIMEOUT";
      faultTriggered = true;
    }
  }
  if (state.lastMotorCmdMs > 0 && (nowMs - state.lastMotorCmdMs) > MOTOR_CMD_EXPIRY_MS) {
    // Movement command expired independently
    faultTriggered = true;
    state.lastMotorCmdMs = 0;
  }
  return faultTriggered;
}

#endif // AGROBOT_SAFETY_H
