#include <Arduino.h>

// Optical sensors: LOW = open, HIGH = blocked.
constexpr uint8_t FLAG_1 = 21, FLAG_2 = 14;
constexpr uint8_t RPWM = 26, LPWM = 27, HEATER = 25, SERVO = 23;
constexpr uint32_t FLAG_STABLE_MS = 150;
// The actuator's built-in cutoffs stop the motor at the ends of travel.
constexpr uint32_t EXTEND_MS = 5000, RETRACT_MS = 5000, MOTOR_PAUSE_MS = 1000;
constexpr bool CONTINUOUS_SERVO = false;  // Installed MG996R is positional.
constexpr uint16_t SERVO_START_US = 1500, SERVO_END_US = 1700;
constexpr uint16_t SERVO_NEUTRAL_US = 1500, SERVO_RUN_US = 1700;
constexpr uint16_t SERVO_STEP_US = 20;
constexpr uint32_t SERVO_STEP_MS = 20;
constexpr uint32_t SERVO_RETURN_MS = 250;

enum class Mode : uint8_t { Idle = 0, Heat = 1, Actuator = 2, Servo = 3 };
enum class MotorPhase : uint8_t { WaitForward, Forward, WaitReverse, Reverse };

Mode observed = Mode::Idle, active = Mode::Idle;
uint32_t observedSince = 0, servoSince = 0;
uint16_t servoUs = SERVO_START_US;
bool servoAttached = false;
bool servoReturning = false;
uint32_t servoReturnSince = 0;
MotorPhase motorPhase = MotorPhase::WaitForward;
uint32_t motorStartedAt = 0, motorStoppedAt = 0;
bool motorCommanded = false;

Mode readFlags() {
  return static_cast<Mode>((digitalRead(FLAG_1) == HIGH ? 1 : 0) |
                           (digitalRead(FLAG_2) == HIGH ? 2 : 0));
}

void detachServo() {
  if (servoAttached) ledcDetach(SERVO);
  servoAttached = false;
  servoReturning = false;
  pinMode(SERVO, OUTPUT);
  digitalWrite(SERVO, LOW);
}

void writeServo(uint16_t us) {
  const uint32_t duty = (uint32_t(us) * 65536UL + 10000UL) / 20000UL;
  if (!ledcWrite(SERVO, duty)) {
    detachServo();
    Serial.println("SERVO PWM ERROR");
  }
}

void stepServo() {
  const uint16_t next = servoUs + SERVO_STEP_US;
  servoUs = next < SERVO_END_US ? next : SERVO_END_US;
  writeServo(servoUs);
}

void stopMotor(uint32_t now) {
  digitalWrite(RPWM, LOW);
  digitalWrite(LPWM, LOW);
  if (motorCommanded) motorStoppedAt = now;
  motorCommanded = false;
}

void startMotor(bool forward, uint32_t now) {
  digitalWrite(forward ? LPWM : RPWM, LOW);
  digitalWrite(forward ? RPWM : LPWM, HIGH);
  motorStartedAt = now;
  motorCommanded = true;
  motorPhase = forward ? MotorPhase::Forward : MotorPhase::Reverse;
  Serial.println(forward ? "ACTUATOR FORWARD" : "ACTUATOR REVERSE");
}

void updateMotor(uint32_t now) {
  switch (motorPhase) {
    case MotorPhase::WaitForward:
      if (now - motorStoppedAt >= MOTOR_PAUSE_MS) startMotor(true, now);
      break;

    case MotorPhase::Forward:
      if (now - motorStartedAt >= EXTEND_MS) {
        stopMotor(now);
        motorPhase = MotorPhase::WaitReverse;
      }
      break;

    case MotorPhase::WaitReverse:
      if (now - motorStoppedAt >= MOTOR_PAUSE_MS) startMotor(false, now);
      break;

    case MotorPhase::Reverse:
      if (now - motorStartedAt >= RETRACT_MS) {
        stopMotor(now);
        motorPhase = MotorPhase::WaitForward;
      }
      break;
  }
}

void stopOutputs(uint32_t now) {
  stopMotor(now);
  digitalWrite(HEATER, LOW);

  if (active == Mode::Servo && servoAttached) {
    if (CONTINUOUS_SERVO) {
      writeServo(SERVO_NEUTRAL_US);
    } else {
      servoUs = SERVO_START_US;
      writeServo(servoUs);
      if (servoAttached) {
        servoReturnSince = now;
        servoReturning = true;
        Serial.println("SERVO RETURN");
      }
    }
  }
}

void enterMode(Mode mode, uint32_t now) {
  stopOutputs(now);
  active = mode;

  switch (mode) {
    case Mode::Idle:
      Serial.println("IDLE");
      break;

    case Mode::Heat:
      digitalWrite(HEATER, HIGH);
      Serial.println("HEAT ON");
      break;

    case Mode::Actuator:
      motorPhase = MotorPhase::WaitForward;
      break;

    case Mode::Servo:
      if (!servoAttached) servoAttached = ledcAttach(SERVO, 50, 16);
      if (servoAttached) {
        servoSince = now;
        if (CONTINUOUS_SERVO) {
          writeServo(SERVO_RUN_US);
          if (servoAttached) Serial.println("SERVO FORWARD");
        } else if (servoUs < SERVO_END_US) {
          stepServo();
          if (servoAttached) Serial.println("SERVO FORWARD");
        } else {
          writeServo(servoUs);
          if (servoAttached) Serial.println("SERVO ALREADY AT TARGET");
        }
      } else {
        Serial.println("SERVO PWM ERROR");
      }
      break;
  }
}

void setup() {
  const uint8_t outputs[] = {RPWM, LPWM, HEATER, SERVO};
  for (uint8_t pin : outputs) {
    pinMode(pin, OUTPUT);
    digitalWrite(pin, LOW);
  }

  pinMode(FLAG_1, INPUT_PULLDOWN);
  pinMode(FLAG_2, INPUT_PULLDOWN);
  Serial.begin(115200);
  observed = readFlags();
  observedSince = millis();
  motorStoppedAt = observedSince - MOTOR_PAUSE_MS;
  Serial.println("FLAGS READY");
}

void loop() {
  const uint32_t now = millis();
  const Mode sample = readFlags();

  if (sample != observed) {
    observed = sample;
    observedSince = now;
  }

  // Stop the current output on release before accepting the next combination.
  if (sample != active && active != Mode::Idle) enterMode(Mode::Idle, now);

  // Keep other outputs off while the servo is commanded back to its start.
  if (servoReturning) {
    if (now - servoReturnSince < SERVO_RETURN_MS) return;
    detachServo();
  }

  if (sample != active &&
      (sample == Mode::Servo || now - observedSince >= FLAG_STABLE_MS)) {
    enterMode(sample, now);
  }

  if (active == Mode::Actuator) updateMotor(now);

  // Positional servo: move in one direction, resume from the last command.
  if (!CONTINUOUS_SERVO && active == Mode::Servo && servoAttached &&
      servoUs < SERVO_END_US && now - servoSince >= SERVO_STEP_MS) {
    servoSince = now;
    stepServo();
  }
}