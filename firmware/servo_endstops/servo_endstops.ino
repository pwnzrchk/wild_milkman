#include <Arduino.h>

// Arduino-ESP32 3.x. Positional servo: D23; optical endstops: D12 and D14.
// First test without the mechanical linkage. Endstop S must be 0-3.3 V.
// Keep the D12 slot clear during upload/reset (GPIO12 is a boot strap pin).
constexpr uint8_t SERVO_PIN = 23;
constexpr uint8_t ENDSTOP_1_PIN = 12;
constexpr uint8_t ENDSTOP_2_PIN = 14;
constexpr int BLOCKED_LEVEL = HIGH;  // Verified: clear = LOW, blocked = HIGH.

constexpr int MOVE_DIRECTION = 1;  // Set -1 for the opposite direction.
constexpr uint16_t START_PULSE_US = 1500;
constexpr uint16_t MIN_PULSE_US = 1000;
constexpr uint16_t MAX_PULSE_US = 2000;
constexpr uint16_t STEP_US = 2;
constexpr uint32_t STEP_INTERVAL_MS = 20;
constexpr uint32_t MAX_RUN_TIME_MS = 10000;
constexpr uint32_t AUTO_START_DELAY_MS = 1000;
constexpr uint32_t STATUS_INTERVAL_MS = 500;

constexpr uint32_t PWM_FREQUENCY_HZ = 50;
constexpr uint8_t PWM_BITS = 16;
constexpr uint32_t PERIOD_US = 1000000UL / PWM_FREQUENCY_HZ;
constexpr uint32_t PWM_COUNTS = 1UL << PWM_BITS;

static_assert(MOVE_DIRECTION == 1 || MOVE_DIRECTION == -1);
static_assert(MIN_PULSE_US < START_PULSE_US && START_PULSE_US < MAX_PULSE_US);
static_assert(STEP_US > 0 && STEP_INTERVAL_MS > 0 && MAX_RUN_TIME_MS > 0);
bool moving = false;
bool pwmFault = false;
bool autoStartPending = true;
uint16_t targetPulseUs = START_PULSE_US;
uint32_t bootedAtMs = 0;
uint32_t startedAtMs = 0;
uint32_t lastStepAtMs = 0;
uint32_t lastStatusAtMs = 0;
int previousSignal1 = -1;
int previousSignal2 = -1;

bool endstopBlocked() {
  return digitalRead(ENDSTOP_1_PIN) == BLOCKED_LEVEL ||
         digitalRead(ENDSTOP_2_PIN) == BLOCKED_LEVEL;
}

void failPwm() {
  moving = false;
  pwmFault = true;
  autoStartPending = false;
  ledcDetach(SERVO_PIN);
  pinMode(SERVO_PIN, OUTPUT);
  digitalWrite(SERVO_PIN, LOW);
  Serial.println("ERROR: PWM failed; reset required");
}

bool writePulse(uint16_t pulseUs) {
  const uint32_t duty =
      (static_cast<uint64_t>(pulseUs) * PWM_COUNTS + PERIOD_US / 2) /
      PERIOD_US;
  if (!ledcWrite(SERVO_PIN, duty)) {
    failPwm();
    return false;
  }
  return true;
}

void stopMotion(const char* reason) {
  moving = false;
  autoStartPending = false;
  // Leave PWM running: hold the last commanded position.
  Serial.printf("STOP: %s | D12=%d | D14=%d | pulse=%u us\n", reason,
                digitalRead(ENDSTOP_1_PIN), digitalRead(ENDSTOP_2_PIN),
                static_cast<unsigned>(targetPulseUs));
}

void startMotion() {
  if (pwmFault) {
    Serial.println("START rejected: PWM error; reset required");
    return;
  }
  if (endstopBlocked()) {
    Serial.println("START rejected: clear both endstops first");
    return;
  }
  if (moving) {
    return;
  }
  if ((MOVE_DIRECTION > 0 && targetPulseUs >= MAX_PULSE_US) ||
      (MOVE_DIRECTION < 0 && targetPulseUs <= MIN_PULSE_US)) {
    Serial.println("START rejected: commanded travel limit reached");
    return;
  }
  if (!writePulse(targetPulseUs)) {
    return;
  }
  moving = true;
  autoStartPending = false;
  startedAtMs = lastStepAtMs = millis();
  Serial.println("RUN: stop on D12 or D14; x = manual stop");
}

void reportStatus() {
  const uint32_t now = millis();
  const int signal1 = digitalRead(ENDSTOP_1_PIN);
  const int signal2 = digitalRead(ENDSTOP_2_PIN);
  if (signal1 != previousSignal1 || signal2 != previousSignal2 ||
      static_cast<uint32_t>(now - lastStatusAtMs) >= STATUS_INTERVAL_MS) {
    const char* state = pwmFault ? "ERROR" : moving ? "RUN"
                                       : autoStartPending ? "WAIT" : "STOP";
    Serial.printf("D12=%d | D14=%d | state=%s | target=%u us\n", signal1,
                  signal2, state, static_cast<unsigned>(targetPulseUs));
    previousSignal1 = signal1;
    previousSignal2 = signal2;
    lastStatusAtMs = now;
  }
}

void setup() {
  Serial.begin(115200);
  pinMode(ENDSTOP_1_PIN, INPUT_PULLUP);
  pinMode(ENDSTOP_2_PIN, INPUT_PULLUP);
  if (!ledcAttach(SERVO_PIN, PWM_FREQUENCY_HZ, PWM_BITS) ||
      !ledcWrite(SERVO_PIN, 0)) {
    failPwm();
    return;
  }
  // Do not call ledcReadFreq() at zero duty (Arduino-ESP32 3.3.12).
  bootedAtMs = millis();
  Serial.println("AUTO: start after 1 second when both endstops are clear");
  Serial.println("Stop stays latched; s = resume, x = stop, EN = new test");
  reportStatus();
}

void loop() {
  if (moving && endstopBlocked()) {
    stopMotion("optical endstop");
  }

  // Process one character per pass to keep checking the sensors frequently.
  if (Serial.available() > 0) {
    const char command = static_cast<char>(Serial.read());
    if (command == 's' || command == 'S') {
      startMotion();
    } else if ((command == 'x' || command == 'X') &&
               (moving || autoStartPending)) {
      stopMotion("manual command");
    }
  }

  if (autoStartPending && !endstopBlocked() &&
      static_cast<uint32_t>(millis() - bootedAtMs) >= AUTO_START_DELAY_MS) {
    startMotion();
  }

  if (moving) {
    const uint32_t now = millis();
    if (static_cast<uint32_t>(now - startedAtMs) >= MAX_RUN_TIME_MS) {
      stopMotion("timeout");
    } else if (static_cast<uint32_t>(now - lastStepAtMs) >= STEP_INTERVAL_MS) {
      // Check again immediately before issuing the next position command.
      if (endstopBlocked()) {
        stopMotion("optical endstop");
      } else {
        const int nextPulse = targetPulseUs + MOVE_DIRECTION * STEP_US;
        if (nextPulse < MIN_PULSE_US || nextPulse > MAX_PULSE_US) {
          stopMotion("commanded travel limit");
        } else if (writePulse(static_cast<uint16_t>(nextPulse))) {
          targetPulseUs = static_cast<uint16_t>(nextPulse);
          lastStepAtMs = now;
          if (targetPulseUs == MIN_PULSE_US || targetPulseUs == MAX_PULSE_US) {
            stopMotion("commanded travel limit");
          }
        }
      }
    }
  }
  reportStatus();
  delay(1);
}
