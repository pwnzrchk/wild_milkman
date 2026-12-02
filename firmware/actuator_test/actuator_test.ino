#include <Arduino.h>

// User-confirmed wiring, 2026-10-21, classic ESP32-WROOM DevKit:
// RPWM -> D26-S; LPWM -> D27-S; R_EN -> D32-V; L_EN -> D33-V.
// VCC -> VP-V; GND -> VP-G. V is the supply rail, not a GPIO.
// Verify V = 5 V; GND common with ESP32 and motor supply.
// B+/B- = motor-rated supply; M+/M- = two actuator motor wires.
// R_IS/L_IS unused. EN always HIGH; add 10 kOhm pull-downs to GND
// on RPWM and LPWM to define the stop inputs while ESP32 resets.
constexpr uint8_t RPWM_PIN = 26;
constexpr uint8_t LPWM_PIN = 27;
constexpr uint8_t HEATER_PIN = 25;  // Keep the heater command off during this test.
constexpr uint8_t SERVO_PIN = 23;   // No position pulses during this test.
constexpr uint8_t BOOT_BUTTON_PIN = 0;  // Onboard BOOT, active LOW.

// Full supply voltage for a short pulse, no speed/position/current feedback.
// e/r are opposite directions; which one extends depends on motor polarity.
constexpr uint32_t PULSE_MS = 300;
constexpr uint32_t PAUSE_MS = 1000;
constexpr uint32_t BUTTON_DEBOUNCE_MS = 30;
bool moving = false;
bool nextButtonDirectionE = true;
int buttonRaw = HIGH;
int buttonStable = HIGH;
uint32_t buttonChangedAt = 0;
uint32_t startedAt = 0;
uint32_t stoppedAt = 0;

void stopMotor() {
  // EN stays HIGH: both outputs LOW short the motor through low-side FETs.
  // Electrical braking, not isolation or a mechanical holding brake.
  digitalWrite(RPWM_PIN, LOW);
  digitalWrite(LPWM_PIN, LOW);
  moving = false;
  stoppedAt = millis();
}

void startMotor(bool directionE) {
  // Only accepted while stopped and after PAUSE_MS; no immediate reversal.
  stopMotor();
  startedAt = millis();
  digitalWrite(RPWM_PIN, directionE ? HIGH : LOW);
  digitalWrite(LPWM_PIN, directionE ? LOW : HIGH);
  moving = true;
  nextButtonDirectionE = !directionE;
  Serial.println(directionE ? "RUN E: 300 ms" : "RUN R: 300 ms");
}

void processBootButton() {
  const uint32_t now = millis();
  const int raw = digitalRead(BOOT_BUTTON_PIN);
  if (raw != buttonRaw) {
    buttonRaw = raw;
    buttonChangedAt = now;
  }
  if (raw == buttonStable ||
      static_cast<uint32_t>(now - buttonChangedAt) < BUTTON_DEBOUNCE_MS) {
    return;
  }
  buttonStable = raw;
  if (buttonStable != LOW) return;  // Press edge only; holding never repeats.

  if (moving) {
    stopMotor();
    Serial.println("STOP: BOOT button");
  } else if (static_cast<uint32_t>(now - stoppedAt) >= PAUSE_MS) {
    startMotor(nextButtonDirectionE);
  } else {
    Serial.println("IGNORED: wait 1 s after stop, then press BOOT again");
  }
}

void setup() {
  pinMode(HEATER_PIN, OUTPUT);
  digitalWrite(HEATER_PIN, LOW);
  pinMode(SERVO_PIN, OUTPUT);
  digitalWrite(SERVO_PIN, LOW);
  pinMode(RPWM_PIN, OUTPUT);
  digitalWrite(RPWM_PIN, LOW);
  pinMode(LPWM_PIN, OUTPUT);
  stopMotor();
  pinMode(BOOT_BUTTON_PIN, INPUT_PULLUP);
  buttonRaw = buttonStable = digitalRead(BOOT_BUTTON_PIN);
  buttonChangedAt = millis();
  Serial.begin(115200);
  Serial.println("IBT-2: RPWM=D26-S, LPWM=D27-S; EN tied to V (verify 5 V)");
  Serial.println("STOP. Verify wiring! e/r = opposite 300 ms pulses; x = stop");
  Serial.println("No autostart. 1 s pause after stop. External endstops unused.");
  Serial.println("BOOT: alternating 300 ms pulses; press while moving to stop.");
}

void loop() {
  if (moving && static_cast<uint32_t>(millis() - startedAt) >= PULSE_MS) {
    stopMotor();
    // Discard queued commands so old input cannot restart the motor.
    while (Serial.available() > 0) Serial.read();
    Serial.println("STOP: pulse complete");
  }

  processBootButton();

  // One byte per pass keeps the motion timeout responsive.
  if (Serial.available() > 0) {
    const char command = static_cast<char>(Serial.read());
    if (command == 'x' || command == 'X') {
      stopMotor();
      while (Serial.available() > 0) Serial.read();
      Serial.println("STOP: command");
    } else if (command == 'e' || command == 'E' ||
               command == 'r' || command == 'R') {
      if (!moving &&
          static_cast<uint32_t>(millis() - stoppedAt) >= PAUSE_MS) {
        startMotor(command == 'e' || command == 'E');
      } else {
        Serial.println("IGNORED: moving or 1 s pause; send again later");
      }
    }
  }
}
