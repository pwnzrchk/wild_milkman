#include <Arduino.h>
#include <DNSServer.h>
#include <WebServer.h>
#include <WiFi.h>

constexpr uint8_t SERVO_PIN = 23;
constexpr uint8_t BUTTON_PIN = 0;
constexpr uint8_t HEATER_PIN = 25;
constexpr uint8_t RPWM_PIN = 26;
constexpr uint8_t LPWM_PIN = 27;

// Extended upper command. Start with the plate raised.
constexpr int HOME_US = 5000;
constexpr int DOWN_US = 1834;
constexpr uint32_t LOWER_MS = 3000;
constexpr uint32_t HOLD_DOWN_MS = 3000;
constexpr uint32_t RETURN_MS = 10000;
constexpr uint32_t SERVO_STEP_MS = 20;

// The previous sketch commanded 90 mm in 2570 ms from fully retracted.
// Retraction uses the previous 5 s allowance and the actuator's end cutoff.
constexpr int MAX_TRAVEL_MM = 100;
constexpr int CYCLE_TRAVEL_MM = 90;
constexpr int REFERENCE_TRAVEL_MM = 90;
constexpr uint32_t REFERENCE_EXTEND_MS = 2570;
constexpr uint32_t RETRACT_MS = 5000;
constexpr uint32_t MOTOR_PAUSE_MS = 1000;
constexpr uint32_t BUTTON_DEBOUNCE_MS = 30;

constexpr char AP_NAME[] = "Milker";
constexpr char AP_PASSWORD[] = "Milker-7362!";
constexpr char PORTAL_URL[] = "http://192.168.4.1/";
const IPAddress AP_IP(192, 168, 4, 1);
const IPAddress AP_MASK(255, 255, 255, 0);
DNSServer dns;
WebServer server(80);

constexpr char PAGE[] PROGMEM = R"HTML(<!doctype html>
<html lang="ru">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Молочник</title>
<style>
  *{box-sizing:border-box} body{font:17px system-ui,sans-serif;margin:0;background:#f4efe4;color:#231e17}
  main{max-width:30rem;margin:auto;padding:24px 16px} h1{margin:0 0 12px}
  section{background:#fffaf0;border:1px solid #ded3bb;border-radius:12px;padding:14px;margin:12px 0}
  h2{font-size:1.12rem;margin:0 0 10px} p{margin:0 0 10px}
  button,input{font:inherit;border:1px solid #7c6e55;border-radius:8px;padding:10px;margin:2px;min-height:44px}
  button{background:#fffdf8;color:inherit} button:disabled{opacity:.45}
  input{width:6rem} .primary{background:#2f432b;color:white;width:100%;margin:0}
  #message{min-height:1.5em;margin-top:8px;color:#8b301d}
</style>
<main>
  <h1>Молочник</h1>
  <p id="status" aria-live="polite">Подключение…</p>
  <section>
    <h2>Лента</h2>
    <p id="heater">—</p>
    <button id="on" disabled>Включить</button>
    <button id="off" disabled>Выключить</button>
  </section>
  <section>
    <h2>Пластинка</h2>
    <p id="lid">—</p>
    <button id="down" disabled>Опустить</button>
    <button id="up" disabled>Поднять</button>
  </section>
  <section>
    <h2>Валик</h2>
    <form id="roller">
      <label for="mm">Ход, мм</label>
      <input id="mm" type="number" inputmode="numeric" min="1" step="1" required>
      <button id="forward" disabled>Вперёд</button>
      <button id="back" type="button" disabled>Назад</button>
    </form>
    <small id="range"></small>
  </section>
  <button id="cycle" class="primary" disabled>Полный цикл</button>
  <p id="message" role="status"></p>
</main>
<script>
  const el = id => document.getElementById(id);
  let state, pending = false;

  function render() {
    const available = state && !state.busy && !state.fault && !pending;
    el('status').textContent = state ? state.status : 'Связь с ESP32 потеряна';
    el('heater').textContent = state ? (state.heater ? 'Включена' : 'Выключена') : '—';
    el('lid').textContent = state ? state.lid : '—';
    el('on').disabled = !state || pending || state.heater;
    el('off').disabled = !state || pending || !state.heater;
    el('up').disabled = !available;
    el('down').disabled = el('cycle').disabled = !available || state.rollerExtended;
    el('forward').disabled = !available || !state.rollerReady || state.rollerExtended;
    el('back').disabled = !available || !state.rollerReady || !state.rollerExtended;
    el('mm').disabled = !available || state.rollerExtended;
    if (state) {
      el('mm').max = state.maxMm;
      if (!el('mm').value && !el('mm').matches(':focus')) el('mm').value = state.cycleMm;
      el('range').textContent = '1–' + state.maxMm + ' мм. Начинай со втянутого штока.';
    }
  }

  async function refresh() {
    try {
      const response = await fetch('/api/status', {cache: 'no-store'});
      if (!response.ok) throw Error();
      state = await response.json();
    } catch (_) {
      state = undefined;
    }
    render();
  }

  async function command(action, value = '') {
    if (pending) return;
    pending = true;
    render();
    el('message').textContent = '';
    try {
      const response = await fetch('/api/command', {
        method: 'POST',
        headers: {'X-Milker-Control': '1'},
        body: new URLSearchParams({action, value})
      });
      if (!response.ok) el('message').textContent = await response.text();
    } catch (_) {
      el('message').textContent = 'Связь потеряна. Проверь состояние установки.';
    }
    await refresh();
    pending = false;
    render();
  }

  el('on').onclick = () => command('heater', 'on');
  el('off').onclick = () => command('heater', 'off');
  el('down').onclick = () => command('down');
  el('up').onclick = () => command('up');
  el('cycle').onclick = () => command('cycle');
  el('back').onclick = () => command('back');
  el('roller').onsubmit = event => {
    event.preventDefault();
    command('forward', el('mm').value);
  };
  async function poll() {
    if (!pending) await refresh();
    setTimeout(poll, 600);
  }
  poll();
</script>
</html>)HTML";

enum class Phase : uint8_t {
  Idle, Lowering, Holding, Raising, Settling, Extending, BeforeReverse, Retracting, AfterReverse
};

// A separate server task keeps slow HTTP clients off the motion timer.
// Both tasks lock this mutex before reading or changing shared control state.
SemaphoreHandle_t controlMutex = nullptr;
Phase phase = Phase::Idle;
bool heaterOn = false;
bool servoFault = false;
bool fullCycle = false;
bool lidCommanded = false;
bool rollerExtended = false;
int lidUs = HOME_US;
int servoStartUs = HOME_US;
uint32_t phaseStartedAt = 0;
uint32_t lastServoStepAt = 0;
uint32_t extendMs = 0;
int passesLeft = 0;

void setPhase(Phase next, uint32_t now) {
  phase = next;
  phaseStartedAt = now;
}

bool setServoPosition(int pulseUs) {
  constexpr uint32_t FRAME_US = 20000;
  constexpr uint32_t PWM_LEVELS = 1UL << 16;
  const uint32_t duty = (uint32_t(pulseUs) * PWM_LEVELS + FRAME_US / 2) / FRAME_US;
  if (!ledcWrite(SERVO_PIN, duty)) {
    servoFault = true;
    phase = Phase::Idle;
    return false;
  }
  lidUs = pulseUs;
  lidCommanded = true;
  return true;
}

void startLidMove(Phase direction, uint32_t now) {
  servoStartUs = lidUs;
  lastServoStepAt = now - SERVO_STEP_MS;
  setPhase(direction, now);
}

void startRoller(int mm, int passes, uint32_t now) {
  extendMs = (uint32_t(mm) * REFERENCE_EXTEND_MS + REFERENCE_TRAVEL_MM / 2) / REFERENCE_TRAVEL_MM;
  passesLeft = passes;
  digitalWrite(LPWM_PIN, LOW);
  digitalWrite(RPWM_PIN, HIGH);
  setPhase(Phase::Extending, now);
}

void startRollerReturn(uint32_t now) {
  digitalWrite(LPWM_PIN, HIGH);
  setPhase(Phase::Retracting, now);
}

void startFullCycle(uint32_t now) {
  fullCycle = true;
  startLidMove(Phase::Lowering, now);
}

void updateMotion(uint32_t now) {
  const uint32_t elapsed = now - phaseStartedAt;
  switch (phase) {
    case Phase::Idle:
      break;

    case Phase::Lowering:
    case Phase::Raising: {
      const bool lowering = phase == Phase::Lowering;
      const int targetUs = lowering ? DOWN_US : HOME_US;
      const uint32_t duration = lowering ? LOWER_MS : RETURN_MS;
      if (elapsed >= duration) {
        if (setServoPosition(targetUs)) {
          if (lowering) {
            setPhase(fullCycle ? Phase::Holding : Phase::Idle, now);
          } else {
            setPhase(Phase::Settling, now);
          }
        }
      } else if (now - lastServoStepAt >= SERVO_STEP_MS) {
        lastServoStepAt = now;
        const float t = float(elapsed) / duration;
        const float eased = t * t * (3.0f - 2.0f * t);
        setServoPosition(lroundf(servoStartUs + (targetUs - servoStartUs) * eased));
      }
      break;
    }

    case Phase::Holding:
      if (elapsed >= HOLD_DOWN_MS) startLidMove(Phase::Raising, now);
      break;

    case Phase::Settling:
      // Give the final upper-position command time to take effect.
      if (elapsed >= 500) {
        if (fullCycle) {
          fullCycle = false;
          startRoller(CYCLE_TRAVEL_MM, 2, now);
        } else {
          setPhase(Phase::Idle, now);
        }
      }
      break;

    case Phase::Extending:
      if (elapsed >= extendMs) {
        digitalWrite(RPWM_PIN, LOW);
        rollerExtended = true;
        setPhase(Phase::BeforeReverse, now);
      }
      break;

    case Phase::BeforeReverse:
      if (elapsed >= MOTOR_PAUSE_MS) {
        if (passesLeft > 0) {
          startRollerReturn(now);
        } else {
          setPhase(Phase::Idle, now);
        }
      }
      break;

    case Phase::Retracting:
      if (elapsed >= RETRACT_MS) {
        digitalWrite(LPWM_PIN, LOW);
        rollerExtended = false;
        if (passesLeft > 0) --passesLeft;
        setPhase(Phase::AfterReverse, now);
      }
      break;

    case Phase::AfterReverse:
      if (elapsed >= MOTOR_PAUSE_MS) {
        if (passesLeft > 0) {
          digitalWrite(RPWM_PIN, HIGH);
          setPhase(Phase::Extending, now);
        } else {
          setPhase(Phase::Idle, now);
        }
      }
      break;
  }
}

bool rollerReady() {
  return lidCommanded && lidUs == HOME_US;
}

const char* statusText() {
  if (servoFault) return "Ошибка сигнала серво";
  switch (phase) {
    case Phase::Idle: return rollerExtended ? "Валик впереди. Нажми «Назад» для возврата." : "Готово";
    case Phase::Lowering: return "Пластинка опускается";
    case Phase::Holding: return "Пауза внизу";
    case Phase::Raising:
    case Phase::Settling: return "Пластинка поднимается";
    case Phase::Extending: return "Валик едет вперёд";
    case Phase::Retracting: return "Валик возвращается";
    default: return "Пауза валика";
  }
}

void sendStatus() {
  char json[384];
  xSemaphoreTake(controlMutex, portMAX_DELAY);
  const char* lidText = "Движется";
  if (servoFault || !lidCommanded) lidText = "Положение не задано";
  else if (phase != Phase::Lowering && phase != Phase::Raising && phase != Phase::Settling) {
    lidText = rollerReady() ? "Задано верхнее" : "Задано нижнее";
  }
  snprintf(json, sizeof(json),
           "{\"heater\":%s,\"busy\":%s,\"fault\":%s,\"rollerReady\":%s,"
           "\"rollerExtended\":%s,\"maxMm\":%d,\"cycleMm\":%d,"
           "\"status\":\"%s\",\"lid\":\"%s\"}",
           heaterOn ? "true" : "false", phase == Phase::Idle ? "false" : "true",
           servoFault ? "true" : "false", rollerReady() ? "true" : "false",
           rollerExtended ? "true" : "false",
           MAX_TRAVEL_MM, CYCLE_TRAVEL_MM, statusText(), lidText);
  xSemaphoreGive(controlMutex);
  server.sendHeader("Cache-Control", "no-store");
  server.send(200, "application/json; charset=utf-8", json);
}

int parseTravelMm(const String& value) {
  if (value.isEmpty() || value.length() > 3) return 0;
  int mm = 0;
  for (char digit : value) {
    if (digit < '0' || digit > '9') return 0;
    mm = mm * 10 + (digit - '0');
  }
  return mm >= 1 && mm <= MAX_TRAVEL_MM ? mm : 0;
}

void handleCommand() {
  // Require a same-origin scripted request. Captive-portal probes, GET and
  // cross-origin form submissions cannot actuate the installation.
  if (server.header("X-Milker-Control") != "1") {
    server.send(403, "text/plain; charset=utf-8", "Открой страницу управления.");
    return;
  }

  const String action = server.arg("action");
  const String value = server.arg("value");
  int code = 200;
  const char* response = "OK";
  xSemaphoreTake(controlMutex, portMAX_DELAY);
  const uint32_t now = millis();
  if (action == "heater" && (value == "on" || value == "off")) {
    heaterOn = value == "on";
    digitalWrite(HEATER_PIN, heaterOn ? HIGH : LOW);
  } else if (action != "cycle" && action != "up" && action != "down" &&
             action != "forward" && action != "back") {
    code = 400;
    response = "Неизвестная команда.";
  } else if (servoFault) {
    code = 503;
    response = "Ошибка сигнала серво.";
  } else if (phase != Phase::Idle) {
    code = 409;
    response = "Дождись окончания движения.";
  } else if (rollerExtended && (action == "cycle" || action == "down" || action == "forward")) {
    code = 409;
    response = "Сначала верни валик кнопкой «Назад».";
  } else if (action == "forward" || action == "back") {
    const int mm = parseTravelMm(value);
    if (action == "forward" && !mm) {
      code = 400;
      response = "Укажи целое число от 1 до 100 мм.";
    } else if (!rollerReady()) {
      code = 409;
      response = "Сначала подними пластинку.";
    } else if (action == "forward") {
      startRoller(mm, 0, now);
    } else if (rollerExtended) {
      startRollerReturn(now);
    } else {
      code = 409;
      response = "Валик уже сзади.";
    }
  } else if (action == "cycle") {
    startFullCycle(now);
  } else {
    startLidMove(action == "up" ? Phase::Raising : Phase::Lowering, now);
  }
  xSemaphoreGive(controlMutex);
  server.send(code, "text/plain; charset=utf-8", response);
}

void handlePortal() {
  if (server.method() != HTTP_GET) {
    server.send(404);
    return;
  }
  server.sendHeader("Location", PORTAL_URL);
  server.send(302);
}

void serveWeb(void*) {
  for (;;) {
    server.handleClient();
    delay(2);
  }
}

// Called with controlMutex held. A press during motion is consumed.
void handleBoot(uint32_t now) {
  static int raw = HIGH;
  static int stable = HIGH;
  static uint32_t changedAt = 0;
  static bool armed = false;

  const int sample = digitalRead(BUTTON_PIN);
  if (sample != raw) {
    raw = sample;
    changedAt = now;
  }
  if (now - changedAt < BUTTON_DEBOUNCE_MS) return;
  if (raw == HIGH) armed = true;
  if (raw != stable) {
    stable = raw;
    if (stable == LOW && armed && !servoFault && phase == Phase::Idle && !rollerExtended) {
      startFullCycle(now);
    }
  }
}

void setup() {
  for (const uint8_t pin : {HEATER_PIN, RPWM_PIN, LPWM_PIN, SERVO_PIN}) {
    pinMode(pin, OUTPUT);
    digitalWrite(pin, LOW);
  }
  pinMode(BUTTON_PIN, INPUT_PULLUP);
  Serial.begin(115200);
  servoFault = !ledcAttach(SERVO_PIN, 50, 16) || !ledcWrite(SERVO_PIN, 0);
  controlMutex = xSemaphoreCreateMutex();
  if (!controlMutex) return;

  WiFi.mode(WIFI_AP);
  if (!WiFi.softAPConfig(AP_IP, AP_IP, AP_MASK) || !WiFi.softAP(AP_NAME, AP_PASSWORD)) {
    Serial.println("Wi-Fi AP failed. BOOT remains available.");
    return;
  }
  WiFi.AP.enableDhcpCaptivePortal();
  dns.start(53, "*", AP_IP);

  const char* headers[] = {"X-Milker-Control"};
  server.collectHeaders(headers, 1);
  server.on("/", HTTP_GET, []() { server.send_P(200, "text/html; charset=utf-8", PAGE); });
  server.on("/api/status", HTTP_GET, sendStatus);
  server.on("/api/command", HTTP_POST, handleCommand);
  server.onNotFound(handlePortal);
  server.begin();
  if (xTaskCreate(serveWeb, "milker-web", 8192, nullptr, 1, nullptr) != pdPASS) {
    Serial.println("Web server task failed. BOOT remains available.");
  } else {
    Serial.println(PORTAL_URL);
  }
}

void loop() {
  if (controlMutex) {
    xSemaphoreTake(controlMutex, portMAX_DELAY);
    const uint32_t now = millis();
    handleBoot(now);
    updateMotion(now);
    xSemaphoreGive(controlMutex);
  }
  delay(2);
}
