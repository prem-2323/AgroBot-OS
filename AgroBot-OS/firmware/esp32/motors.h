#ifndef AGROBOT_MOTORS_H
#define AGROBOT_MOTORS_H

#include <Arduino.h>
#include <esp_arduino_version.h>
#include "pins.h"
#include "safety.h"

// ============================================================================
// AgroBot OS V1 - Differential Drive H-Bridge Motor Controller
// Supports signed speeds [-100, 100] with non-blocking direction dead-time.
// ============================================================================

struct MotorChannel {
  int in1Pin;
  int in2Pin;
  int pwmPin;
  int pwmChannel;
  int targetSpeed;        // -100..100
  int appliedSpeed;       // -100..100
  int lastDir;            // -1, 0, +1
  bool inDeadTime;
  unsigned long deadTimeUntilMs;
};

struct MotorController {
  MotorChannel left;
  MotorChannel right;
};

inline int signOf(int v) {
  if (v > 0) return 1;
  if (v < 0) return -1;
  return 0;
}

inline void writeChannelHardware(const MotorChannel& ch, int speed) {
  int clamped = constrain(speed, -100, 100);
  if (clamped == 0) {
    digitalWrite(ch.in1Pin, LOW);
    digitalWrite(ch.in2Pin, LOW);
#if ESP_ARDUINO_VERSION_MAJOR >= 3
    ledcWrite(ch.pwmPin, 0);
#else
    ledcWrite(ch.pwmChannel, 0);
#endif
    return;
  }

  int pwmDuty = map(abs(clamped), 0, 100, 0, (1 << PWM_RESOLUTION_BITS) - 1);
  if (clamped > 0) {
    digitalWrite(ch.in1Pin, HIGH);
    digitalWrite(ch.in2Pin, LOW);
  } else {
    digitalWrite(ch.in1Pin, LOW);
    digitalWrite(ch.in2Pin, HIGH);
  }
#if ESP_ARDUINO_VERSION_MAJOR >= 3
  ledcWrite(ch.pwmPin, pwmDuty);
#else
  ledcWrite(ch.pwmChannel, pwmDuty);
#endif
}

inline void initChannel(MotorChannel& ch, int in1, int in2, int pwmPin, int pwmCh) {
  ch.in1Pin = in1;
  ch.in2Pin = in2;
  ch.pwmPin = pwmPin;
  ch.pwmChannel = pwmCh;
  ch.targetSpeed = 0;
  ch.appliedSpeed = 0;
  ch.lastDir = 0;
  ch.inDeadTime = false;
  ch.deadTimeUntilMs = 0;

  pinMode(in1, OUTPUT);
  pinMode(in2, OUTPUT);
  digitalWrite(in1, LOW);
  digitalWrite(in2, LOW);

#if ESP_ARDUINO_VERSION_MAJOR >= 3
  ledcAttachChannel(pwmPin, PWM_FREQ_HZ, PWM_RESOLUTION_BITS, pwmCh);
  ledcWrite(pwmPin, 0);
#else
  ledcSetup(pwmCh, PWM_FREQ_HZ, PWM_RESOLUTION_BITS);
  ledcAttachPin(pwmPin, pwmCh);
  ledcWrite(pwmCh, 0);
#endif
}

inline void motorsInit(MotorController& mc) {
  initChannel(mc.left, LEFT_MOTOR_IN1, LEFT_MOTOR_IN2, LEFT_MOTOR_PWM_PIN, LEFT_PWM_CHANNEL);
  initChannel(mc.right, RIGHT_MOTOR_IN1, RIGHT_MOTOR_IN2, RIGHT_MOTOR_PWM_PIN, RIGHT_PWM_CHANNEL);
}

inline void motorsStopImmediate(MotorController& mc) {
  mc.left.targetSpeed = 0;
  mc.left.appliedSpeed = 0;
  mc.left.lastDir = 0;
  mc.left.inDeadTime = false;
  writeChannelHardware(mc.left, 0);

  mc.right.targetSpeed = 0;
  mc.right.appliedSpeed = 0;
  mc.right.lastDir = 0;
  mc.right.inDeadTime = false;
  writeChannelHardware(mc.right, 0);
}

inline void setChannelTarget(MotorChannel& ch, int speed, unsigned long nowMs) {
  int clamped = constrain(speed, -100, 100);
  int newDir = signOf(clamped);

  // Enforce dead time if reversing direction directly
  if (ch.lastDir != 0 && newDir != 0 && ch.lastDir != newDir) {
    writeChannelHardware(ch, 0);
    ch.appliedSpeed = 0;
    ch.inDeadTime = true;
    ch.deadTimeUntilMs = nowMs + DIRECTION_DEADTIME_MS;
  }

  ch.targetSpeed = clamped;
}

inline void motorsSetTarget(MotorController& mc, int leftSpeed, int rightSpeed, unsigned long nowMs) {
  setChannelTarget(mc.left, leftSpeed, nowMs);
  setChannelTarget(mc.right, rightSpeed, nowMs);
}

inline void updateChannel(MotorChannel& ch, unsigned long nowMs) {
  if (ch.inDeadTime) {
    if ((long)(nowMs - ch.deadTimeUntilMs) < 0) {
      return; // Still waiting for dead time to elapse
    }
    ch.inDeadTime = false;
  }

  if (ch.appliedSpeed != ch.targetSpeed) {
    writeChannelHardware(ch, ch.targetSpeed);
    ch.appliedSpeed = ch.targetSpeed;
    ch.lastDir = signOf(ch.targetSpeed);
  }
}

inline void motorsUpdate(MotorController& mc, unsigned long nowMs) {
  updateChannel(mc.left, nowMs);
  updateChannel(mc.right, nowMs);
}

#endif // AGROBOT_MOTORS_H
