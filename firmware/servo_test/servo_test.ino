#include <Arduino.h>

// Standalone test: servo signal on D23, regulated 5 V on servo power,
// servo GND connected to ESP32 GND. Disconnect the mechanical linkage.
// Uses the Arduino-ESP32 3.x LEDC API; no servo library is needed.
constexpr uint8_t SERVO_PIN = 23;
constexpr uint32_t PWM_FREQUENCY_HZ = 50;
constexpr uint8_t PWM_BITS = 16;
constexpr uint32_t PERIOD_US = 1000000UL / PWM_FREQUENCY_HZ;
constexpr uint32_t PWM_COUNTS = 1UL << PWM_BITS;

uint32_t pulseToDuty(uint16_t pulse) {
  return (static_cast<uint64_t>(pulse) * PWM_COUNTS + PERIOD_US / 2) /
         PERIOD_US;
}

void stopWithError(const char* message) {
  ledcDetach(SERVO_PIN);
  pinMode(SERVO_PIN, OUTPUT);
  digitalWrite(SERVO_PIN, LOW);
  Serial.println(message);
  while (true) {
    delay(1000);
  }
}

void setup() {
  Serial.begin(115200);
  delay(300);

  if (!ledcAttach(SERVO_PIN, PWM_FREQUENCY_HZ, PWM_BITS)) {
    stopWithError("ERROR: PWM setup failed on D23");
  }

  // Arduino-ESP32 3.3.12 returns 0 from ledcReadFreq() at zero duty.
  // Start a neutral pulse and wait for one PWM period before checking it.
  if (!ledcWrite(SERVO_PIN, pulseToDuty(1500))) {
    stopWithError("ERROR: initial PWM write failed on D23");
  }
  delay(30);

  if (ledcReadFreq(SERVO_PIN) != PWM_FREQUENCY_HZ) {
    stopWithError("ERROR: PWM frequency is not 50 Hz");
  }
  Serial.println("PWM OK: D23, 50 Hz; test without endstops");
}

void loop() {
  const uint16_t pulses[] = {1500, 1300, 1500, 1700};

  for (uint16_t pulse : pulses) {
    const uint32_t duty = pulseToDuty(pulse);

    if (!ledcWrite(SERVO_PIN, duty)) {
      stopWithError("ERROR: PWM write failed on D23");
    }
    delay(30);
    if (ledcRead(SERVO_PIN) != duty) {
      stopWithError("ERROR: PWM duty verification failed on D23");
    }

    Serial.printf("D23: pulse=%u us, duty=%lu, frequency=%lu Hz\n",
                  static_cast<unsigned>(pulse),
                  static_cast<unsigned long>(ledcRead(SERVO_PIN)),
                  static_cast<unsigned long>(ledcReadFreq(SERVO_PIN)));
    delay(1970);
  }
}
