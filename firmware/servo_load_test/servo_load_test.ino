#include <Arduino.h>

// Arduino-ESP32 3.x. D23 signal, servo powered directly by regulated 5 V,
// common GND. Heater disabled on D25. Start without a load or linkage.
constexpr uint8_t SERVO_PIN = 23;
constexpr uint8_t RELAY_PIN = 25;
constexpr uint32_t PERIOD_US = 20000;
constexpr uint32_t COUNTS = 65536;
constexpr int MIN_US = 1300;
constexpr int MAX_US = 1700;
constexpr int STEP_US = 20;
int pulseUs = 1500;
bool enabled = false;
bool fault = false;

void writeTarget() {
  const uint32_t duty = (uint64_t(pulseUs) * COUNTS + PERIOD_US / 2) / PERIOD_US;
  if (!ledcWrite(SERVO_PIN, duty)) {
    ledcDetach(SERVO_PIN);
    pinMode(SERVO_PIN, OUTPUT);
    digitalWrite(SERVO_PIN, LOW);
    enabled = false;
    fault = true;
    Serial.println("PWM ERROR: reset required");
    return;
  }
  Serial.printf("Target=%d us (command only, no position feedback)\n", pulseUs);
}

void setup() {
  pinMode(RELAY_PIN, OUTPUT);
  digitalWrite(RELAY_PIN, LOW);
  Serial.begin(115200);
  if (!ledcAttach(SERVO_PIN, 50, 16) || !ledcWrite(SERVO_PIN, 0)) {
    ledcDetach(SERVO_PIN);
    pinMode(SERVO_PIN, OUTPUT);
    digitalWrite(SERVO_PIN, LOW);
    fault = true;
    Serial.println("PWM ERROR: reset required");
    return;
  }
  Serial.println("WAIT: no servo pulses until n");
  Serial.println("n=center; +=step; -=step; d=release torque (support load first)");
}

void loop() {
  if (Serial.available() && !fault) {
    const char command = char(Serial.read());
    if (command == 'n') {
      pulseUs = 1500;
      enabled = true;
      writeTarget();
    } else if (command == 'd') {
      ledcWrite(SERVO_PIN, 0);
      enabled = false;
      Serial.println("RELEASED: no holding torque");
    } else if (command == '+' || command == '-') {
      if (!enabled) {
        Serial.println("Send n first (moves to center)");
      } else {
        const int next = pulseUs + (command == '+' ? STEP_US : -STEP_US);
        if (next < MIN_US || next > MAX_US) {
          Serial.println("Test range limit reached");
        } else {
          pulseUs = next;
          writeTarget();
        }
      }
    }
  }
  delay(1);
}
