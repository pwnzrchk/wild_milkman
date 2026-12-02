#include <Arduino.h>

// Original optical endstop: open = LOW, blocked = HIGH.
// No timer or temperature feedback: supervise the heater during testing.
// Heater must be rated for the applied supply voltage; sensor S <= 3.3 V.
constexpr uint8_t RELAY_PIN = 25;
constexpr uint8_t SENSOR_PIN = 14;

int previousSignal = -1;

void setup() {
  pinMode(RELAY_PIN, OUTPUT);
  digitalWrite(RELAY_PIN, LOW);
  pinMode(SENSOR_PIN, INPUT_PULLUP);
  Serial.begin(115200);
  Serial.println("D14 open=0: HEATER ON; blocked=1: HEATER OFF; no timer");
}

void loop() {
  const int signal = digitalRead(SENSOR_PIN);
  const bool heating = signal == LOW;
  digitalWrite(RELAY_PIN, heating ? HIGH : LOW);

  if (signal != previousSignal) {
    Serial.printf("D14=%d | HEATER=%s\n", signal, heating ? "ON" : "OFF");
    previousSignal = signal;
  }
  delay(1);
}
