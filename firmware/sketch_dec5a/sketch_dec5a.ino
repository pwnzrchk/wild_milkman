#include <Arduino.h>

constexpr uint8_t SERVO_PIN = 23;
constexpr uint8_t BUTTON_PIN = 0;  // BOOT, active LOW

// Adjust these two positions with the horn disconnected from the lid.
// Swap them if the lid opens in the opposite direction.
constexpr int CLOSED_US = 1000;
constexpr int OPEN_US = 2000;
constexpr int STEP_US = 20;

bool pwmReady = false;
bool buttonSample = HIGH;
bool buttonState = HIGH;
uint32_t buttonChangedAt = 0;

void setPosition(int pulseUs) {
  // 50 Hz means a 20 000 us period. LEDC uses 16-bit duty.
  const uint32_t duty = (uint32_t(pulseUs) * 65536u + 10000u) / 20000u;
  ledcWrite(SERVO_PIN, duty);
}

void moveTo(int fromUs, int toUs) {
  const int step = fromUs < toUs ? STEP_US : -STEP_US;
  for (int pulseUs = fromUs; pulseUs != toUs;) {
    const int next = pulseUs + step;
    pulseUs = step > 0 ? min(next, toUs) : max(next, toUs);
    setPosition(pulseUs);
    delay(20);
  }
}

void setup() {
  // Keep the heater and both actuator commands LOW during this test.
  for (uint8_t pin : {25, 26, 27}) {
    pinMode(pin, OUTPUT);
    digitalWrite(pin, LOW);
  }

  pinMode(BUTTON_PIN, INPUT_PULLUP);
  buttonSample = buttonState = digitalRead(BUTTON_PIN);

  pinMode(SERVO_PIN, OUTPUT);
  digitalWrite(SERVO_PIN, LOW);
  pwmReady = ledcAttach(SERVO_PIN, 50, 16) && ledcWrite(SERVO_PIN, 0);
}

void loop() {
  if (!pwmReady) {
    delay(10);
    return;
  }

  const bool sample = digitalRead(BUTTON_PIN);
  if (sample != buttonSample) {
    buttonSample = sample;
    buttonChangedAt = millis();
  }

  if (sample != buttonState && millis() - buttonChangedAt >= 30) {
    buttonState = sample;
    if (buttonState == LOW) {
      setPosition(CLOSED_US);
      delay(750);
      moveTo(CLOSED_US, OPEN_US);
      delay(1000);
      moveTo(OPEN_US, CLOSED_US);

      // Ignore any press that began during the cycle.
      buttonSample = buttonState = digitalRead(BUTTON_PIN);
      buttonChangedAt = millis();
    }
  }

  delay(1);
}
