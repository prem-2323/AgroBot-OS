/*
 * ============================================================================
 * AgroBot OS - Arduino Uno Dual-L298N Actuator & Safety Controller Firmware
 * ============================================================================
 * Target MCU: Arduino Uno (ATmega328P) over USB Serial @ 115200 baud
 *
 * FIXED HARDWARE PIN MAPPING (DO NOT MODIFY):
 *   Wheel L298N:
 *     ENA (Left PWM)  -> D5
 *     ENB (Right PWM) -> D6
 *     IN1 (Left DirA) -> D7
 *     IN2 (Left DirB) -> D8
 *     IN3 (Right DirA)-> D9
 *     IN4 (Right DirB)-> D10
 *
 *   Pump L298N (2 Independent Water Pumps):
 *     Pump ENA (Left Enable)  -> A4
 *     Pump ENB (Right Enable) -> A5
 *     Pump IN1 (Left +)       -> A0
 *     Pump IN2 (Left -)       -> A1
 *     Pump IN3 (Right +)      -> A2
 *     Pump IN4 (Right -)      -> A3
 *
 *   Spray Indicator / Work LEDs:
 *     Left LED  -> D11
 *     Right LED -> D12
 *     Status    -> LED_BUILTIN (D13)
 * ============================================================================
 */

#include <Arduino.h>

// ----------------------------------------------------------------------------
// Pin Definitions (Exact Fixed Mapping)
// ----------------------------------------------------------------------------
constexpr uint8_t WHEEL_ENA = 5;
constexpr uint8_t WHEEL_ENB = 6;
constexpr uint8_t WHEEL_IN1 = 7;
constexpr uint8_t WHEEL_IN2 = 8;
constexpr uint8_t WHEEL_IN3 = 9;
constexpr uint8_t WHEEL_IN4 = 10;

constexpr uint8_t PUMP_IN1  = A0;
constexpr uint8_t PUMP_IN2  = A1;
constexpr uint8_t PUMP_IN3  = A2;
constexpr uint8_t PUMP_IN4  = A3;
constexpr uint8_t PUMP_ENA  = A4;
constexpr uint8_t PUMP_ENB  = A5;

constexpr uint8_t LEFT_LED_PIN  = 11;
constexpr uint8_t RIGHT_LED_PIN = 12;

// ----------------------------------------------------------------------------
// Safety & Protocol Constants
// ----------------------------------------------------------------------------
constexpr unsigned long SERIAL_BAUD          = 115200UL;
constexpr unsigned long WATCHDOG_TIMEOUT_MS  = 500UL;   // Require HEARTBEAT every 100ms
constexpr unsigned long MOTOR_CMD_TIMEOUT_MS = 500UL;   // Stop wheels if MOVE stops arriving
constexpr unsigned long PUMP_MAX_DURATION_MS = 5000UL;  // Hard firmware cap per pump cycle
constexpr unsigned long DIR_DEADTIME_MS      = 30UL;    // H-bridge shoot-through protection
constexpr uint8_t MAX_PWM_VALUE              = 255;

// ----------------------------------------------------------------------------
// Controller State
// ----------------------------------------------------------------------------
bool estopLatched = true;      // Safe startup: latched until host handshakes & resets
bool commTimedOut = false;
bool heartbeatReceived = false;

int currentLeftSpeed  = 0;     // -100..100
int currentRightSpeed = 0;     // -100..100
int targetLeftSpeed   = 0;
int targetRightSpeed  = 0;
int8_t lastLeftDir    = 0;
int8_t lastRightDir   = 0;
unsigned long leftDeadUntilMs  = 0;
unsigned long rightDeadUntilMs = 0;

bool leftPumpOn  = false;
bool rightPumpOn = false;
unsigned long leftPumpStartedMs  = 0;
unsigned long rightPumpStartedMs = 0;

bool leftLightOn  = false;
bool rightLightOn = false;

unsigned long lastHeartbeatMs = 0;
unsigned long lastMoveCmdMs   = 0;
unsigned long lastBlinkMs     = 0;
bool statusLedState           = false;

char rxBuffer[96];
uint8_t rxLen = 0;

// ----------------------------------------------------------------------------
// Low-Level Actuator Helpers
// ----------------------------------------------------------------------------
bool parseSignedInt(const char *s, int &out) {
  if (s == nullptr || *s == '\0') return false;
  bool neg = false;
  if (*s == '-') {
    neg = true;
    s++;
  } else if (*s == '+') {
    s++;
  }
  if (*s == '\0') return false;
  long val = 0;
  while (*s != '\0') {
    if (*s < '0' || *s > '9') return false;
    val = val * 10 + (*s - '0');
    if (val > 1000L) return false;
    s++;
  }
  out = static_cast<int>(neg ? -val : val);
  return true;
}

uint8_t speedToPwm(int speedPct) {
  int mag = abs(speedPct);
  if (mag <= 0) return 0;
  if (mag >= 100) return MAX_PWM_VALUE;
  return static_cast<uint8_t>(map(mag, 0, 100, 0, MAX_PWM_VALUE));
}

void applyWheelChannel(uint8_t pwmPin, uint8_t inA, uint8_t inB, int speedPct,
                       int8_t &lastDir, unsigned long &deadUntilMs, unsigned long nowMs) {
  int8_t desiredDir = (speedPct > 0) ? 1 : ((speedPct < 0) ? -1 : 0);

  if (desiredDir == 0) {
    analogWrite(pwmPin, 0);
    digitalWrite(inA, LOW);
    digitalWrite(inB, LOW);
    lastDir = 0;
    return;
  }

  // Enforce brief dead-time when reversing direction to protect L298N
  if (lastDir != 0 && desiredDir != lastDir) {
    analogWrite(pwmPin, 0);
    digitalWrite(inA, LOW);
    digitalWrite(inB, LOW);
    deadUntilMs = nowMs + DIR_DEADTIME_MS;
    lastDir = desiredDir;
    return;
  }

  if (nowMs < deadUntilMs) {
    analogWrite(pwmPin, 0);
    return;
  }

  if (desiredDir > 0) {
    digitalWrite(inA, HIGH);
    digitalWrite(inB, LOW);
  } else {
    digitalWrite(inA, LOW);
    digitalWrite(inB, HIGH);
  }
  analogWrite(pwmPin, speedToPwm(speedPct));
  lastDir = desiredDir;
}

void motorsStopImmediate() {
  targetLeftSpeed = 0;
  targetRightSpeed = 0;
  currentLeftSpeed = 0;
  currentRightSpeed = 0;
  lastLeftDir = 0;
  lastRightDir = 0;
  analogWrite(WHEEL_ENA, 0);
  analogWrite(WHEEL_ENB, 0);
  digitalWrite(WHEEL_IN1, LOW);
  digitalWrite(WHEEL_IN2, LOW);
  digitalWrite(WHEEL_IN3, LOW);
  digitalWrite(WHEEL_IN4, LOW);
}

void setLeftPumpHardware(bool on, unsigned long nowMs) {
  bool wasOn = leftPumpOn;
  leftPumpOn = on;
  if (on) {
    digitalWrite(PUMP_IN1, HIGH);
    digitalWrite(PUMP_IN2, LOW);
    digitalWrite(PUMP_ENA, HIGH);
    // Non-extendable timer: preserve original start timestamp if already ON
    if (!wasOn) {
      leftPumpStartedMs = nowMs;
    }
  } else {
    digitalWrite(PUMP_ENA, LOW);
    digitalWrite(PUMP_IN1, LOW);
    digitalWrite(PUMP_IN2, LOW);
    leftPumpStartedMs = 0;
  }
}

void setRightPumpHardware(bool on, unsigned long nowMs) {
  bool wasOn = rightPumpOn;
  rightPumpOn = on;
  if (on) {
    digitalWrite(PUMP_IN3, HIGH);
    digitalWrite(PUMP_IN4, LOW);
    digitalWrite(PUMP_ENB, HIGH);
    // Non-extendable timer: preserve original start timestamp if already ON
    if (!wasOn) {
      rightPumpStartedMs = nowMs;
    }
  } else {
    digitalWrite(PUMP_ENB, LOW);
    digitalWrite(PUMP_IN3, LOW);
    digitalWrite(PUMP_IN4, LOW);
    rightPumpStartedMs = 0;
  }
}

void pumpsStopImmediate() {
  setLeftPumpHardware(false, 0);
  setRightPumpHardware(false, 0);
}

void setLeftLightHardware(bool on) {
  leftLightOn = on;
  digitalWrite(LEFT_LED_PIN, on ? HIGH : LOW);
}

void setRightLightHardware(bool on) {
  rightLightOn = on;
  digitalWrite(RIGHT_LED_PIN, on ? HIGH : LOW);
}

void lightsOffImmediate() {
  setLeftLightHardware(false);
  setRightLightHardware(false);
}

void latchEstop(const char *reasonEvent) {
  estopLatched = true;
  motorsStopImmediate();
  pumpsStopImmediate();
  lightsOffImmediate();
  if (reasonEvent != nullptr) {
    Serial.println(reasonEvent);
  }
}

void printStatus() {
  Serial.print(F("STATUS:L="));
  Serial.print(currentLeftSpeed);
  Serial.print(F(",R="));
  Serial.print(currentRightSpeed);
  Serial.print(F(",PL="));
  Serial.print(leftPumpOn ? 1 : 0);
  Serial.print(F(",PR="));
  Serial.print(rightPumpOn ? 1 : 0);
  Serial.print(F(",LL="));
  Serial.print(leftLightOn ? 1 : 0);
  Serial.print(F(",LR="));
  Serial.print(rightLightOn ? 1 : 0);
  Serial.print(F(",ESTOP="));
  Serial.print(estopLatched ? 1 : 0);
  Serial.print(F(",COMM_TIMEOUT="));
  Serial.println(commTimedOut ? 1 : 0);
}

// ----------------------------------------------------------------------------
// Serial Command Handler
// ----------------------------------------------------------------------------
void handleCommand(const char *rawCmd, unsigned long nowMs) {
  char cmd[96];
  strncpy(cmd, rawCmd, sizeof(cmd) - 1);
  cmd[sizeof(cmd) - 1] = '\0';

  // Trim trailing whitespace
  int len = strlen(cmd);
  while (len > 0 && (cmd[len - 1] == '\r' || cmd[len - 1] == '\n' || cmd[len - 1] == ' ')) {
    cmd[--len] = '\0';
  }
  if (len == 0) return;

  if (strcmp(cmd, "HEARTBEAT") == 0) {
    lastHeartbeatMs = nowMs;
    commTimedOut = false;
    heartbeatReceived = true;
    Serial.println(F("ACK:HEARTBEAT"));
    return;
  }

  if (strcmp(cmd, "ESTOP") == 0) {
    latchEstop(nullptr);
    Serial.println(F("ACK:ESTOP"));
    return;
  }

  if (strcmp(cmd, "RESET_ESTOP") == 0) {
    if (!heartbeatReceived || commTimedOut || (nowMs - lastHeartbeatMs) > WATCHDOG_TIMEOUT_MS) {
      Serial.println(F("ERR:NO_HEARTBEAT"));
      return;
    }
    estopLatched = false;
    lastHeartbeatMs = nowMs;
    motorsStopImmediate();
    pumpsStopImmediate();
    Serial.println(F("ACK:RESET_ESTOP"));
    return;
  }

  if (strcmp(cmd, "STOP") == 0) {
    motorsStopImmediate();
    Serial.println(F("ACK:STOP"));
    return;
  }

  if (strcmp(cmd, "STATUS") == 0) {
    printStatus();
    return;
  }

  if (strncmp(cmd, "MOVE:", 5) == 0) {
    if (estopLatched) {
      motorsStopImmediate();
      Serial.println(F("ERR:ESTOP_LATCHED"));
      return;
    }
    if (commTimedOut) {
      motorsStopImmediate();
      Serial.println(F("ERR:NO_HEARTBEAT"));
      return;
    }
    char *sep = strchr(cmd + 5, ':');
    if (!sep || strchr(sep + 1, ':') != nullptr) {
      Serial.println(F("ERR:BAD_MOVE"));
      return;
    }
    *sep = '\0';
    int left = 0;
    int right = 0;
    if (!parseSignedInt(cmd + 5, left) || !parseSignedInt(sep + 1, right) ||
        left < -100 || left > 100 || right < -100 || right > 100) {
      Serial.println(F("ERR:BAD_MOVE"));
      return;
    }
    targetLeftSpeed = left;
    targetRightSpeed = right;
    currentLeftSpeed = left;
    currentRightSpeed = right;
    lastMoveCmdMs = nowMs;
    Serial.print(F("ACK:MOVE:"));
    Serial.print(left);
    Serial.print(':');
    Serial.println(right);
    return;
  }

  if (strcmp(cmd, "PUMP_LEFT:1") == 0) {
    if (estopLatched || commTimedOut) {
      setLeftPumpHardware(false, 0);
      Serial.println(F("ERR:PUMP_BLOCKED"));
      return;
    }
    setLeftPumpHardware(true, nowMs);
    Serial.println(F("ACK:PUMP_LEFT:1"));
    return;
  }
  if (strcmp(cmd, "PUMP_LEFT:0") == 0) {
    setLeftPumpHardware(false, 0);
    Serial.println(F("ACK:PUMP_LEFT:0"));
    return;
  }

  if (strcmp(cmd, "PUMP_RIGHT:1") == 0) {
    if (estopLatched || commTimedOut) {
      setRightPumpHardware(false, 0);
      Serial.println(F("ERR:PUMP_BLOCKED"));
      return;
    }
    setRightPumpHardware(true, nowMs);
    Serial.println(F("ACK:PUMP_RIGHT:1"));
    return;
  }
  if (strcmp(cmd, "PUMP_RIGHT:0") == 0) {
    setRightPumpHardware(false, 0);
    Serial.println(F("ACK:PUMP_RIGHT:0"));
    return;
  }

  if (strcmp(cmd, "PUMP_SIDE:LEFT") == 0) {
    if (estopLatched || commTimedOut) {
      pumpsStopImmediate();
      Serial.println(F("ERR:PUMP_BLOCKED"));
      return;
    }
    setLeftPumpHardware(true, nowMs);
    setRightPumpHardware(false, 0);
    Serial.println(F("ACK:PUMP_SIDE:LEFT"));
    return;
  }
  if (strcmp(cmd, "PUMP_SIDE:RIGHT") == 0) {
    if (estopLatched || commTimedOut) {
      pumpsStopImmediate();
      Serial.println(F("ERR:PUMP_BLOCKED"));
      return;
    }
    setLeftPumpHardware(false, 0);
    setRightPumpHardware(true, nowMs);
    Serial.println(F("ACK:PUMP_SIDE:RIGHT"));
    return;
  }
  if (strcmp(cmd, "PUMP_SIDE:BOTH") == 0) {
    if (estopLatched || commTimedOut) {
      pumpsStopImmediate();
      Serial.println(F("ERR:PUMP_BLOCKED"));
      return;
    }
    setLeftPumpHardware(true, nowMs);
    setRightPumpHardware(true, nowMs);
    Serial.println(F("ACK:PUMP_SIDE:BOTH"));
    return;
  }
  if (strcmp(cmd, "PUMP_SIDE:OFF") == 0) {
    pumpsStopImmediate();
    Serial.println(F("ACK:PUMP_SIDE:OFF"));
    return;
  }

  // Legacy PUMP:0 / PUMP:1 support
  if (strcmp(cmd, "PUMP:1") == 0) {
    if (estopLatched || commTimedOut) {
      pumpsStopImmediate();
      Serial.println(F("ERR:PUMP_BLOCKED"));
      return;
    }
    setLeftPumpHardware(true, nowMs);
    setRightPumpHardware(true, nowMs);
    Serial.println(F("ACK:PUMP:1"));
    return;
  }
  if (strcmp(cmd, "PUMP:0") == 0) {
    pumpsStopImmediate();
    Serial.println(F("ACK:PUMP:0"));
    return;
  }

  if (strcmp(cmd, "LIGHT_LEFT:1") == 0) {
    if (estopLatched || commTimedOut) {
      setLeftLightHardware(false);
      Serial.println(F("ERR:LIGHT_BLOCKED"));
      return;
    }
    setLeftLightHardware(true);
    Serial.println(F("ACK:LIGHT_LEFT:1"));
    return;
  }
  if (strcmp(cmd, "LIGHT_LEFT:0") == 0) {
    setLeftLightHardware(false);
    Serial.println(F("ACK:LIGHT_LEFT:0"));
    return;
  }
  if (strcmp(cmd, "LIGHT_RIGHT:1") == 0) {
    if (estopLatched || commTimedOut) {
      setRightLightHardware(false);
      Serial.println(F("ERR:LIGHT_BLOCKED"));
      return;
    }
    setRightLightHardware(true);
    Serial.println(F("ACK:LIGHT_RIGHT:1"));
    return;
  }
  if (strcmp(cmd, "LIGHT_RIGHT:0") == 0) {
    setRightLightHardware(false);
    Serial.println(F("ACK:LIGHT_RIGHT:0"));
    return;
  }
  if (strcmp(cmd, "LIGHT_SIDE:OFF") == 0) {
    lightsOffImmediate();
    Serial.println(F("ACK:LIGHT_SIDE:OFF"));
    return;
  }
  if (strcmp(cmd, "LIGHT:1") == 0) {
    if (estopLatched || commTimedOut) {
      lightsOffImmediate();
      Serial.println(F("ERR:LIGHT_BLOCKED"));
      return;
    }
    setLeftLightHardware(true);
    setRightLightHardware(true);
    Serial.println(F("ACK:LIGHT:1"));
    return;
  }
  if (strcmp(cmd, "LIGHT:0") == 0) {
    lightsOffImmediate();
    Serial.println(F("ACK:LIGHT:0"));
    return;
  }

  Serial.println(F("ERR:UNKNOWN_CMD"));
}

// ----------------------------------------------------------------------------
// Arduino Setup & Main Loop
// ----------------------------------------------------------------------------
void setup() {
  pinMode(WHEEL_ENA, OUTPUT);
  pinMode(WHEEL_ENB, OUTPUT);
  pinMode(WHEEL_IN1, OUTPUT);
  pinMode(WHEEL_IN2, OUTPUT);
  pinMode(WHEEL_IN3, OUTPUT);
  pinMode(WHEEL_IN4, OUTPUT);

  pinMode(PUMP_ENA, OUTPUT);
  pinMode(PUMP_ENB, OUTPUT);
  pinMode(PUMP_IN1, OUTPUT);
  pinMode(PUMP_IN2, OUTPUT);
  pinMode(PUMP_IN3, OUTPUT);
  pinMode(PUMP_IN4, OUTPUT);

  pinMode(LEFT_LED_PIN, OUTPUT);
  pinMode(RIGHT_LED_PIN, OUTPUT);
  pinMode(LED_BUILTIN, OUTPUT);

  // All outputs strictly OFF on startup
  motorsStopImmediate();
  pumpsStopImmediate();
  lightsOffImmediate();

  Serial.begin(SERIAL_BAUD);
  unsigned long nowMs = millis();
  lastHeartbeatMs = nowMs;
  lastMoveCmdMs = nowMs;
  estopLatched = true;
  Serial.println(F("READY:AGROBOT_UNO_V1"));
}

void loop() {
  unsigned long nowMs = millis();

  // 1. Non-blocking serial line parser
  while (Serial.available() > 0) {
    char c = static_cast<char>(Serial.read());
    if (c == '\n') {
      rxBuffer[rxLen] = '\0';
      handleCommand(rxBuffer, nowMs);
      rxLen = 0;
    } else if (c != '\r') {
      if (rxLen < sizeof(rxBuffer) - 1) {
        rxBuffer[rxLen++] = c;
      } else {
        // Overflow protection: discard oversized malformed line
        rxLen = 0;
      }
    }
  }

  // 2. Communication watchdog (stops motors, pumps and LEDs on host loss)
  if ((nowMs - lastHeartbeatMs) > WATCHDOG_TIMEOUT_MS) {
    if (!commTimedOut) {
      commTimedOut = true;
      heartbeatReceived = false;
      latchEstop("EVENT:WATCHDOG_TIMEOUT");
    }
  }

  // 3. Independent motor command timeout (stops wheels if MOVE stops arriving)
  if ((currentLeftSpeed != 0 || currentRightSpeed != 0) &&
      (nowMs - lastMoveCmdMs) > MOTOR_CMD_TIMEOUT_MS) {
    motorsStopImmediate();
  }

  // 4. Drive wheel motors only when safe
  if (!estopLatched && !commTimedOut) {
    applyWheelChannel(WHEEL_ENA, WHEEL_IN1, WHEEL_IN2, targetLeftSpeed,
                      lastLeftDir, leftDeadUntilMs, nowMs);
    applyWheelChannel(WHEEL_ENB, WHEEL_IN3, WHEEL_IN4, targetRightSpeed,
                      lastRightDir, rightDeadUntilMs, nowMs);
  } else {
    motorsStopImmediate();
  }

  // 5. Independent firmware maximum spray duration per pump
  if (leftPumpOn && (nowMs - leftPumpStartedMs) >= PUMP_MAX_DURATION_MS) {
    setLeftPumpHardware(false, 0);
    Serial.println(F("EVENT:PUMP_LEFT_TIMEOUT"));
  }
  if (rightPumpOn && (nowMs - rightPumpStartedMs) >= PUMP_MAX_DURATION_MS) {
    setRightPumpHardware(false, 0);
    Serial.println(F("EVENT:PUMP_RIGHT_TIMEOUT"));
  }

  // 6. Status LED blink (fast = fault/estop, slow = healthy)
  unsigned long blinkPeriod = (estopLatched || commTimedOut) ? 150UL : 800UL;
  if ((nowMs - lastBlinkMs) >= blinkPeriod) {
    lastBlinkMs = nowMs;
    statusLedState = !statusLedState;
    digitalWrite(LED_BUILTIN, statusLedState ? HIGH : LOW);
  }
}
