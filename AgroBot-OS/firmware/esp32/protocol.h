#ifndef AGROBOT_PROTOCOL_H
#define AGROBOT_PROTOCOL_H

#include <Arduino.h>
#include "motors.h"
#include "relays.h"
#include "safety.h"

// ============================================================================
// AgroBot OS V1 - UART Command Protocol Parser
// Supported commands (newline-terminated):
//   MOVE:<left>:<right>   (-100..100)
//   STOP
//   PUMP:<0|1>
//   LIGHT:<0|1>
//   HEARTBEAT
//   ESTOP
//   RESET_ESTOP
//   STATUS
// ============================================================================

constexpr size_t CMD_BUF_SIZE = 96;

struct ProtocolParser {
  char buffer[CMD_BUF_SIZE];
  size_t length = 0;
  bool discarding = false;
};

inline bool parseStrictInt(const char* str, int& outVal) {
  if (!str || *str == '\0') return false;
  char* endPtr = nullptr;
  long val = strtol(str, &endPtr, 10);
  if (*endPtr != '\0') return false;
  if (val < -1000 || val > 1000) return false;
  outVal = static_cast<int>(val);
  return true;
}

inline void sendStatus(Stream& uart, const MotorController& mc, const RelayController& rc, const SafetyState& safety) {
  uart.print("STATUS:L=");
  uart.print(mc.left.appliedSpeed);
  uart.print(",R=");
  uart.print(mc.right.appliedSpeed);
  uart.print(",PUMP=");
  uart.print(rc.pumpOn ? 1 : 0);
  uart.print(",LIGHT=");
  uart.print(rc.lightOn ? 1 : 0);
  uart.print(",ESTOP=");
  uart.print(safety.estopLatched ? 1 : 0);
  uart.print(",COMM_TIMEOUT=");
  uart.print(safety.commTimedOut ? 1 : 0);
  uart.print(",FAULT=");
  uart.println(safety.lastFaultReason);
}

inline void handleCommandLine(
    const char* rawLine,
    Stream& uart,
    MotorController& mc,
    RelayController& rc,
    SafetyState& safety,
    unsigned long nowMs) {
  char line[CMD_BUF_SIZE];
  strncpy(line, rawLine, CMD_BUF_SIZE - 1);
  line[CMD_BUF_SIZE - 1] = '\0';

  // Trim trailing whitespace/CR/LF
  size_t len = strlen(line);
  while (len > 0 && (line[len - 1] == '\r' || line[len - 1] == '\n' || line[len - 1] == ' ')) {
    line[--len] = '\0';
  }
  if (len == 0) return;

  if (strcmp(line, "HEARTBEAT") == 0) {
    safetyFeedHeartbeat(safety, nowMs);
    uart.println("ACK:HEARTBEAT");
    return;
  }

  if (strcmp(line, "ESTOP") == 0) {
    safetyLatchEstop(safety, nowMs, "CMD_ESTOP");
    motorsStopImmediate(mc);
    relaysEmergencyOff(rc);
    uart.println("ACK:ESTOP");
    return;
  }

  if (strcmp(line, "RESET_ESTOP") == 0) {
    // Resetting E-STOP keeps motors stopped until an explicit new MOVE command
    motorsStopImmediate(mc);
    safetyResetEstop(safety);
    uart.println("ACK:RESET_ESTOP");
    return;
  }

  if (strcmp(line, "STOP") == 0) {
    motorsStopImmediate(mc);
    uart.println("ACK:STOP");
    return;
  }

  if (strcmp(line, "STATUS") == 0) {
    sendStatus(uart, mc, rc, safety);
    return;
  }

  if (strncmp(line, "MOVE:", 5) == 0) {
    if (rc.pumpOn) {
      motorsStopImmediate(mc);
      uart.println("ERR:PUMP_ACTIVE");
      return;
    }
    if (safety.estopLatched) {
      motorsStopImmediate(mc);
      uart.println("ERR:ESTOP_LATCHED");
      return;
    }
    if (!safetyIsMovementAllowed(safety, nowMs)) {
      motorsStopImmediate(mc);
      uart.println("ERR:NO_HEARTBEAT");
      return;
    }

    char* firstColon = strchr(line + 5, ':');
    if (!firstColon) {
      uart.println("ERR:BAD_MOVE_FORMAT");
      return;
    }
    *firstColon = '\0';
    const char* leftStr = line + 5;
    const char* rightStr = firstColon + 1;

    int leftVal = 0;
    int rightVal = 0;
    if (!parseStrictInt(leftStr, leftVal) || !parseStrictInt(rightStr, rightVal)) {
      uart.println("ERR:BAD_MOVE_ARGS");
      return;
    }
    if (leftVal < -100 || leftVal > 100 || rightVal < -100 || rightVal > 100) {
      uart.println("ERR:SPEED_OUT_OF_RANGE");
      return;
    }

    safetyFeedMotorCmd(safety, nowMs);
    motorsSetTarget(mc, leftVal, rightVal, nowMs);
    uart.print("ACK:MOVE:");
    uart.print(leftVal);
    uart.print(":");
    uart.println(rightVal);
    return;
  }

  if (strncmp(line, "PUMP:", 5) == 0) {
    int val = -1;
    if (!parseStrictInt(line + 5, val) || (val != 0 && val != 1)) {
      uart.println("ERR:BAD_PUMP_ARG");
      return;
    }
    if (val == 1 && (safety.estopLatched || safety.commTimedOut ||
                    mc.left.targetSpeed != 0 || mc.right.targetSpeed != 0)) {
      relaySetPump(rc, false, nowMs);
      uart.println("ERR:PUMP_BLOCKED_BY_SAFETY");
      return;
    }
    relaySetPump(rc, val == 1, nowMs);
    uart.print("ACK:PUMP:");
    uart.println(val);
    return;
  }

  if (strncmp(line, "LIGHT:", 6) == 0) {
    int val = -1;
    if (!parseStrictInt(line + 6, val) || (val != 0 && val != 1)) {
      uart.println("ERR:BAD_LIGHT_ARG");
      return;
    }
    relaySetLight(rc, val == 1);
    uart.print("ACK:LIGHT:");
    uart.println(val);
    return;
  }

  uart.print("ERR:UNKNOWN_CMD:");
  uart.println(line);
}

inline void protocolPoll(
    ProtocolParser& parser,
    Stream& uart,
    MotorController& mc,
    RelayController& rc,
    SafetyState& safety,
    unsigned long nowMs) {
  while (uart.available() > 0) {
    char c = static_cast<char>(uart.read());
    if (c == '\n') {
      if (!parser.discarding) {
        parser.buffer[parser.length] = '\0';
        handleCommandLine(parser.buffer, uart, mc, rc, safety, nowMs);
      }
      parser.length = 0;
      parser.discarding = false;
    } else if (c != '\r' && !parser.discarding) {
      if (parser.length < CMD_BUF_SIZE - 1) {
        parser.buffer[parser.length++] = c;
      } else {
        // Buffer overflow guard: discard oversized line
        parser.length = 0;
        parser.discarding = true;
        uart.println("ERR:CMD_TOO_LONG");
      }
    }
  }
}

#endif // AGROBOT_PROTOCOL_H
