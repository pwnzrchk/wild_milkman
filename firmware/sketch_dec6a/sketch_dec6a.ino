#include <Arduino.h>

constexpr uint8_t SERVO_PIN = 23;
constexpr uint8_t BUTTON_PIN = 0;
constexpr uint8_t HEATER_PIN = 25;
constexpr uint8_t RPWM_PIN = 26;
constexpr uint8_t LPWM_PIN = 27;

// Previous lid positions. HOME_US is the upper position command.
constexpr int HOME_US = 2500;
constexpr int DOWN_US = 1834;  // Same lower command as in the working test.
constexpr uint32_t STEP_INTERVAL_MS = 20;
constexpr uint32_t LOWER_MS = 3000;
constexpr uint32_t RETURN_MS = 4500;
constexpr uint32_t HOLD_DOWN_MS = 3000;

// Start fully retracted. Nominal 90 mm at 35 mm/s takes about 2570 ms.
// Measure the actual stroke under load and adjust this time if needed.
constexpr uint32_t EXTEND_MS = 2570;
// Allow enough time to return to the built-in retracted limit.
constexpr uint32_t RETRACT_MS = 5000;
constexpr uint32_t MOTOR_PAUSE_MS = 1000;

constexpr uint32_t FRAME_US = 20000;
constexpr uint32_t PWM_LEVELS = 1UL << 16;

bool pwmReady = false;
bool buttonReleased = false;

bool setPosition(int pulseUs) {
  const uint32_t duty = (uint32_t(pulseUs) * PWM_LEVELS + FRAME_US / 2) / FRAME_US;
  return ledcWrite(SERVO_PIN, duty);
}

bool moveSmoothly(int fromUs, int toUs, uint32_t durationMs) {
  const uint32_t startedAt = millis();
  while (true) {
    const uint32_t elapsedMs = millis() - startedAt;
    if (elapsedMs >= durationMs) {
      return setPosition(toUs);
    }

    const float progress = float(elapsedMs) / durationMs;
    // The requested position starts and ends with zero slope.
    const float eased = progress * progress * (3.0f - 2.0f * progress);
    const int pulseUs = lroundf(fromUs + (toUs - fromUs) * eased);
    if (!setPosition(pulseUs)) {
      return false;
    }
    delay(STEP_INTERVAL_MS);
  }
}

void setup() {
  for (const uint8_t pin : {HEATER_PIN, RPWM_PIN, LPWM_PIN}) {
    pinMode(pin, OUTPUT);
    digitalWrite(pin, LOW);
  }

  pinMode(BUTTON_PIN, INPUT_PULLUP);
  pinMode(SERVO_PIN, OUTPUT);
  digitalWrite(SERVO_PIN, LOW);
  pwmReady = ledcAttach(SERVO_PIN, 50, 16) && ledcWrite(SERVO_PIN, 0);
  digitalWrite(HEATER_PIN, HIGH);  // Heat independently of the BOOT cycle.
}

void loop() {
  if (!pwmReady) {
    delay(10);
    return;
  }

  if (digitalRead(BUTTON_PIN) == HIGH) {
    buttonReleased = true;
    delay(1);
    return;
  }

  delay(30);
  if (!buttonReleased || digitalRead(BUTTON_PIN) != LOW) {
    return;
  }

  // One cycle per press. Require a release after the cycle.
  buttonReleased = false;
  if (!moveSmoothly(HOME_US, DOWN_US, LOWER_MS)) {
    pwmReady = false;
    return;
  }

  delay(HOLD_DOWN_MS);
  pwmReady = moveSmoothly(DOWN_US, HOME_US, RETURN_MS);

  if (!pwmReady) {
    return;
  }

  for (int pass = 0; pass < 2; ++pass) {
    if (pass > 0) {
      delay(MOTOR_PAUSE_MS);
    }

    digitalWrite(RPWM_PIN, HIGH);
    delay(EXTEND_MS);
    digitalWrite(RPWM_PIN, LOW);
    delay(MOTOR_PAUSE_MS);

    digitalWrite(LPWM_PIN, HIGH);
    delay(RETRACT_MS);
    digitalWrite(LPWM_PIN, LOW);
  }
  // LEDC continues holding the upper lid position.
}
