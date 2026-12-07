#include <Arduino.h>
#include <esp_timer.h>
#include <DNSServer.h>
#include <WebServer.h>
#include <WiFi.h>

constexpr uint8_t SERVO_PIN = 23;
constexpr uint8_t BUTTON_PIN = 0;
constexpr uint8_t HEATER_PIN = 25;
constexpr uint8_t RPWM_PIN = 26;
constexpr uint8_t LPWM_PIN = 27;
constexpr uint8_t UPPER_FLAG_PIN = 14;
constexpr uint8_t LOWER_FLAG_PIN = 21;
constexpr uint32_t FLAG_STABLE_MS = 150;
constexpr uint32_t UPPER_TIMEOUT_MS = 1500;
constexpr uint32_t SETTLE_MS = 250;

// Extended upper command. Start with the plate raised.
constexpr int HOME_US = 5000;
constexpr int DOWN_US = 1834;
constexpr uint32_t LOWER_MS = 3000;
constexpr uint32_t HOLD_DOWN_MS = 50000;
constexpr uint32_t RETURN_MS = 10000;
constexpr uint32_t SERVO_STEP_MS = 20;

// The previous sketch commanded 90 mm in 2570 ms from fully retracted.
// Retraction uses the previous 5 s allowance and the actuator's end cutoff.
constexpr int MAX_TRAVEL_MM = 100;
constexpr int CYCLE_TRAVEL_MM = 100;
constexpr int REFERENCE_TRAVEL_MM = 90;
constexpr uint32_t REFERENCE_EXTEND_MS = 2570;
constexpr uint32_t RETRACT_MS = 5000;
constexpr uint32_t MOTOR_PAUSE_MS = 500;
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
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="theme-color" content="#f5f5f7">
<title>Молочник</title>
<style>
  :root{font:16px/1.4 -apple-system,BlinkMacSystemFont,system-ui,sans-serif;color:#1d1d1f;background:#f5f5f7;--sub:#595960;--blue:#0067cb;--line:#dfdfe4}
  *{box-sizing:border-box}
  body{margin:0}
  main{max-width:44rem;margin:auto;padding:clamp(22px,5vw,48px) 16px max(24px,env(safe-area-inset-bottom))}
  header{margin:0 4px 20px}
  h1,h2,p{margin:0}
  h1{font-size:clamp(34px,6vw,48px);letter-spacing:-.055em;line-height:1.15}
  h2{font-size:19px;letter-spacing:-.025em}
  #status{margin-top:7px;color:var(--sub)}
  .cards{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px}
  section{min-width:0;padding:18px;background:white;border-radius:20px;box-shadow:0 2px 9px rgba(28,31,39,.045)}
  .wide{grid-column:1/-1}
  .row,.readout{display:flex;align-items:center;justify-content:space-between;gap:12px}
  .row,.controls{margin-top:14px}
  .controls,.segments{display:grid;grid-template-columns:1fr 1fr;gap:8px}
  button,input{font:inherit}
  button{appearance:none;min-height:44px;padding:8px 10px;border:0;border-radius:12px;background:#eff3f8;color:#075ea9;font-weight:600;cursor:pointer}
  button:disabled{color:#737780;background:#f2f3f5;cursor:default}
  button:active:enabled{filter:brightness(.93)}
  button:focus-visible,input:focus-visible{outline:3px solid #1a77d2;outline-offset:2px}
  .segments{margin:12px 0 8px;padding:3px;gap:0;background:#eeeef1;border-radius:14px}
  .segments button{background:transparent;color:var(--sub)}
  .segments button[aria-pressed=true]{background:#fff;color:#171719;box-shadow:0 1px 4px #0002}
  .segments button:disabled[aria-pressed=false]{color:#787881}
  .note,.value,label{font-size:15px;color:var(--sub)}
  .value{margin-top:3px}
  .readout{border-top:1px solid var(--line);margin-top:14px;padding-top:12px;font-size:15px}
  #upper{display:inline-flex;align-items:center;gap:7px;font-weight:600}
  #upper::before{content:"";width:8px;height:8px;flex:none;border-radius:50%;background:#a2a2a9}
  #upper[data-state=blocked]::before{background:#24834c}
  #upper[data-state=pending]::before{background:#c47b00}
  input{width:6rem;min-height:44px;padding:7px 10px;text-align:center;color:inherit;background:#fafafc;border:1px solid var(--line);border-radius:10px;font-variant-numeric:tabular-nums}
  #cycle{margin-top:16px;width:100%;min-height:50px;color:#fff;background:var(--blue);border-radius:15px}
  #cycle:disabled{background:#e4e4ea;color:#737780}
  #message:not(:empty){margin:12px 2px 0;padding:12px 14px;background:#fff3dd;color:#6b4304;border-radius:12px}
  .timeline{background:#162431;color:#f2f6fa;font-variant-numeric:tabular-nums}
  .timeline strong{display:inline-block;font-size:32px;margin-top:8px}
  .timeline progress{width:100%;height:8px;display:block;margin:10px 0 4px;appearance:none;border:0;border-radius:4px;background:#354653;color:#71e1ce}
  progress::-webkit-progress-bar{background:#354653;border-radius:4px}
  progress::-webkit-progress-value{background:#71e1ce;border-radius:4px}
  progress::-moz-progress-bar{background:#71e1ce}
  .ticks{display:flex;justify-content:space-between;font:12px ui-monospace,monospace;color:#bed1da}
  #heatBudget{margin-top:12px;font-size:14px}
  @media(max-width:540px){.cards{grid-template-columns:1fr;gap:10px}section{padding:16px}}
</style>
</head>
<body>
<main>
  <header><h1>Молочник</h1><p id="status" role="status">Подключение…</p></header>
  <div class="cards">
    <section class="wide">
      <h2 id="mode-title">Режим</h2>
      <div class="segments" role="group" aria-labelledby="mode-title">
        <button id="safe" aria-pressed="false" disabled>Безопасный</button>
        <button id="free" aria-pressed="false" disabled>Свободный</button>
      </div>
      <p class="note" id="modeHelp"></p>
      <div class="readout"><span>Верхний датчик</span><span id="upper">—</span></div>
    </section>
    <section class="wide timeline">
      <h2>Ресурс нагрева</h2>
      <strong id="quota">—</strong><span> / 2:00</span>
      <progress id="track" max="120" value="0" aria-label="Доступное время нагрева"></progress>
      <div class="ticks"><span>0:00</span><span>1:00</span><span>2:00</span></div>
      <p id="heatBudget"></p>
    </section>
    <section>
      <h2>Лента</h2>
      <p class="value" id="heater">—</p>
  
      <div class="controls"><button id="on" disabled>Включить</button><button id="off" disabled>Выключить</button></div>
    </section>
    <section>
      <h2>Пластинка</h2>
      <p class="value" id="lid">—</p>
      <div class="controls"><button id="down" disabled>Опустить</button><button id="up" disabled>Поднять</button></div>
    </section>
    <section class="wide">
      <h2>Валик</h2>
      <form id="roller">
        <div class="row"><label for="mm">Ход, мм <span id="range"></span></label><input id="mm" type="number" inputmode="numeric" min="1" step="1" required disabled></div>
        <div class="controls"><button id="forward" disabled>Вперёд</button><button id="back" type="button" disabled>Назад</button></div>
      </form>
    </section>
  </div>
  <button id="cycle" disabled>Полный цикл</button>
  <p id="message" role="status"></p>
</main>
<script>
  const el = id => document.getElementById(id);
  let state, pending = false, revision = 0;

  const clock = seconds => Math.floor(seconds / 60) + ':' + String(seconds % 60).padStart(2, '0');

  function render() {
    const available = state && !state.busy && !state.fault && !pending;
    const rollerAvailable = available && state.rollerReady;
    el('status').textContent = state ? state.status + (state.stageLeft ? ' · ' + clock(state.stageLeft) : '') : 'Связь с ESP32 потеряна';
    el('heater').textContent = state ? (state.heater ? 'Нагрев включён' : 'Нагрев выключен') : '—';
    el('quota').textContent = state ? clock(state.heatLeft) : '—';
    el('track').value = state ? state.heatLeft : 0;
    el('heatBudget').textContent = !state ? 'Нет данных' : !state.fullRelease ? 'Весь запас доступен · окно 4:30' :
      'При выключенной ленте · пополнение через ' + clock(state.nextRelease) +
      ' · полный запас через ' + clock(state.fullRelease) + ' · окно 4:30';
    el('lid').textContent = state ? state.lid : '—';
    el('upper').textContent = !state ? '—' : !state.upperBlocked ? 'Свободен' : state.upper ? 'Перекрыт' : 'Проверка…';
    el('upper').dataset.state = !state || !state.upperBlocked ? 'clear' : state.upper ? 'blocked' : 'pending';
    el('modeHelp').textContent = !state ? '' : state.safe
      ? 'Валик может двигаться только при подтверждённом верхнем положении пластинки.'
      : 'Проверка флажка отключена.';
    for (const mode of ['safe', 'free']) {
      const selected = Boolean(state && state.safe === (mode === 'safe'));
      el(mode).setAttribute('aria-pressed', String(selected));
      el(mode).disabled = !state || state.busy || pending || selected;
    }
    el('on').disabled = !state || pending || state.cycleActive || state.heater || (state.safe && !state.heatAvailable);
    el('off').disabled = !state || pending || !state.heater;
    el('up').disabled = !available;
    el('down').disabled = !available || state.rollerExtended;
    el('cycle').disabled = !available || state.rollerExtended;
    el('forward').disabled = !rollerAvailable || state.rollerExtended;
    el('back').disabled = !rollerAvailable || !state.rollerExtended;
    el('mm').disabled = !available || state.rollerExtended;
    if (state) {
      el('mm').max = state.maxMm;
      if (!el('mm').value && document.activeElement !== el('mm')) el('mm').value = state.cycleMm;
      el('range').textContent = '(1–' + state.maxMm + ')';
    }
  }

  async function refresh() {
    const requestedAt = ++revision;
    let next;
    try {
      const response = await fetch('/api/status', {cache:'no-store'});
      if (response.ok) next = await response.json();
    } catch (_) {}
    if (requestedAt === revision) {
      state = next;
      render();
    }
  }

  async function command(action, value = '') {
    if (pending) return;
    pending = true;
    ++revision;
    el('message').textContent = '';
    render();
    try {
      const response = await fetch('/api/command', {
        method:'POST', headers:{'X-Milker-Control':'1'}, body:new URLSearchParams({action, value})
      });
      if (!response.ok) el('message').textContent = await response.text();
    } catch (_) {
      el('message').textContent = 'Связь потеряна. Проверь состояние установки.';
    }
    await refresh();
    pending = false;
    render();
  }

  for (const mode of ['safe','free']) el(mode).onclick = () => command('mode', mode);
  for (const value of ['on','off']) el(value).onclick = () => command('heater', value);
  for (const action of ['up','down','back','cycle']) el(action).onclick = () => command(action);
  el('roller').onsubmit = event => {
    event.preventDefault();
    if (!el('forward').disabled) command('forward', el('mm').value);
  };
  async function poll() {
    if (!pending) await refresh();
    setTimeout(poll, 350);
  }
  poll();
</script>
</body>
</html>)HTML";

enum class Phase : uint8_t {
  Idle, Preheating, Lowering, Holding, Raising, Settling, Extending, BeforeReverse, Retracting, AfterReverse
};

// A separate server task keeps slow HTTP clients off the motion timer.
// Both tasks lock this mutex before reading or changing shared control state.
SemaphoreHandle_t controlMutex = nullptr;
Phase phase = Phase::Idle;
bool heaterOn = false;
bool servoFault = false;
bool fullCycle = false;
bool needsPreheat = false;
unsigned passesRemaining = 0;
constexpr uint32_t CYCLE_MOTOR_PAUSE_MS = 200;
bool lidCommanded = false;
bool rollerExtended = false;
int lidUs = HOME_US;
int servoStartUs = HOME_US;
uint32_t phaseStartedAt = 0;
uint32_t lastServoStepAt = 0;
uint32_t extendMs = 0;
bool safeMode = true;
bool upperBlocked = false;
bool upperConfirmed = false;
bool lidMayBeUp = true;  // Initially the installation is parked with the plate up.
uint32_t upperChangedAt = 0;
const char* motionNotice = nullptr;

// Keep the partially overlapping oldest second in full (conservative by <1 s).
// Sum actual on-time in microseconds, including short pulses and free mode.
constexpr uint32_t SECOND_US = 1000000;
constexpr uint16_t HEAT_BUCKETS = 271;
constexpr uint32_t HEAT_LIMIT_US = 120 * SECOND_US;
constexpr uint32_t HEAT_STOP_MARGIN_US = 10000;  // Motion loop normally ticks every 2 ms.
uint32_t heatBuckets[HEAT_BUCKETS] = {};
uint32_t heatUsedUs = 0;
uint64_t heatUpdatedUs = 0;

void accountHeat(uint64_t now) {
  // After a long gap only the last 271 calendar seconds can matter.
  if (now - heatUpdatedUs >= uint64_t(HEAT_BUCKETS) * SECOND_US) {
    memset(heatBuckets, 0, sizeof(heatBuckets));
    heatUsedUs = 0;
    heatUpdatedUs = (now / SECOND_US - (HEAT_BUCKETS - 1)) * SECOND_US;
  }
  while (heatUpdatedUs < now) {
    const uint64_t second = heatUpdatedUs / SECOND_US;
    const uint64_t boundary = (second + 1) * SECOND_US;
    const uint64_t end = now < boundary ? now : boundary;
    if (heaterOn) {
      const uint32_t delta = end - heatUpdatedUs;
      heatBuckets[second % HEAT_BUCKETS] += delta;
      heatUsedUs += delta;
    }
    heatUpdatedUs = end;
    if (end == boundary) {
      uint32_t& expired = heatBuckets[(second + 1) % HEAT_BUCKETS];
      heatUsedUs -= expired;
      expired = 0;
    }
  }
}

bool heatAvailable() {
  return heatUsedUs < HEAT_LIMIT_US - HEAT_STOP_MARGIN_US;
}

void enforceHeatLimit() {
  accountHeat(esp_timer_get_time());
  if (safeMode && heaterOn && !heatAvailable()) {
    digitalWrite(HEATER_PIN, LOW);
    heaterOn = false;
  }
}

void sampleUpper(uint32_t now) {
  const bool blocked = digitalRead(UPPER_FLAG_PIN) == HIGH;
  if (blocked != upperBlocked) {
    upperBlocked = blocked;
    upperChangedAt = now;
  }
  upperConfirmed = blocked && now - upperChangedAt >= FLAG_STABLE_MS;
}

bool rollerReady() {
  if (safeMode) return lidMayBeUp && upperConfirmed;
  return lidCommanded && lidUs == HOME_US;
}

void setPhase(Phase next, uint32_t now) {
  phase = next;
  phaseStartedAt = now;
}

bool setServoPosition(int pulseUs) {
  constexpr uint32_t FRAME_US = 20000;
  constexpr uint32_t PWM_LEVELS = 1UL << 16;
  const uint32_t duty = (uint32_t(pulseUs) * PWM_LEVELS + FRAME_US / 2) / FRAME_US;
  if (!ledcWrite(SERVO_PIN, duty)) {
    fullCycle = false;
    servoFault = true;
    phase = Phase::Idle;
    return false;
  }
  lidUs = pulseUs;
  lidCommanded = true;
  return true;
}

void startLidMove(Phase direction, uint32_t now) {
  motionNotice = nullptr;
  lidMayBeUp = false;
  servoStartUs = lidUs;
  lastServoStepAt = now - SERVO_STEP_MS;
  setPhase(direction, now);
}

void startRoller(int mm, uint32_t now) {
  motionNotice = nullptr;
  extendMs = (uint32_t(mm) * REFERENCE_EXTEND_MS + REFERENCE_TRAVEL_MM / 2) / REFERENCE_TRAVEL_MM;
  digitalWrite(LPWM_PIN, LOW);
  digitalWrite(RPWM_PIN, HIGH);
  setPhase(Phase::Extending, now);
}

void startRollerReturn(uint32_t now) {
  motionNotice = nullptr;
  digitalWrite(RPWM_PIN, LOW);
  digitalWrite(LPWM_PIN, HIGH);
  setPhase(Phase::Retracting, now);
}

void setHeat(bool on) {
  accountHeat(esp_timer_get_time());
  digitalWrite(HEATER_PIN, on ? HIGH : LOW);
  heaterOn = on;
}

void startPreheat(uint32_t now) {
  needsPreheat = false;
  setHeat(true);
  setPhase(Phase::Preheating, now);
}

bool startFullCycle(uint32_t now) {
  if (safeMode && heatUsedUs != 0) {
    motionNotice = "Для непрерывного прогрева нужны все 120 с. Выключи ленту и дождись восстановления лимита.";
    return false;
  }
  if (safeMode && upperBlocked && !rollerReady()) {
    motionNotice = "Проверь верхний флажок: подъём не подтверждён.";
    return false;
  }
  setHeat(false);
  motionNotice = nullptr;
  fullCycle = true;
  passesRemaining = 2;
  needsPreheat = true;
  if (rollerReady()) startPreheat(now);
  else startLidMove(Phase::Raising, now);
  return true;
}

void updateMotion(uint32_t now) {
  const uint32_t elapsed = now - phaseStartedAt;
  const bool rollerInMotion = phase == Phase::Extending || phase == Phase::Retracting ||
                              phase == Phase::BeforeReverse ||
                              (phase == Phase::AfterReverse && fullCycle && passesRemaining);
  if (safeMode && rollerInMotion && !upperConfirmed) {
    digitalWrite(RPWM_PIN, LOW);
    digitalWrite(LPWM_PIN, LOW);
    rollerExtended = phase != Phase::AfterReverse;  // A completed return stays retracted. Only an explicit return can clear it.
    fullCycle = false;
    motionNotice = !rollerExtended ? "Второй проход отменён: пропал верхний флажок." : "Валик остановлен: пропал верхний флажок. После подтверждения нажми «Назад».";
    setPhase(Phase::Idle, now);
    return;
  }

  switch (phase) {
    case Phase::Idle:
      break;

    case Phase::Preheating:
      if (safeMode && !upperConfirmed) {
        setHeat(false);
        fullCycle = false;
        motionNotice = "Прогрев остановлен: пропал верхний флажок.";
        setPhase(Phase::Idle, now);
      } else if (elapsed >= HEAT_LIMIT_US / 1000 || !heaterOn) {
        setHeat(false);
        startLidMove(Phase::Lowering, now);
      }
      break;

    case Phase::Lowering:
    case Phase::Raising: {
      const bool lowering = phase == Phase::Lowering;
      if (safeMode && !lowering && upperBlocked) {
        // Keep the last holding pulse. Do not drive farther into the stop.
        setPhase(Phase::Settling, now);
        break;
      }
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
      if (elapsed >= HOLD_DOWN_MS) {
        if (safeMode && upperBlocked) {
          fullCycle = false;
          motionNotice = "Цикл остановлен: верхний датчик перекрыт до подъёма.";
          setPhase(Phase::Idle, now);
        } else {
          startLidMove(Phase::Raising, now);
        }
      }
      break;

    case Phase::Settling:
      if (safeMode ? upperConfirmed : elapsed >= SETTLE_MS) {
        lidMayBeUp = true;
        if (fullCycle && needsPreheat) startPreheat(now);
        else if (fullCycle) startRoller(CYCLE_TRAVEL_MM, now);
        else setPhase(Phase::Idle, now);
      } else if (safeMode && elapsed >= UPPER_TIMEOUT_MS) {
        fullCycle = false;
        motionNotice = "Подъём не подтверждён верхним датчиком. Валик заблокирован.";
        setPhase(Phase::Idle, now);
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
      if (elapsed >= (fullCycle ? CYCLE_MOTOR_PAUSE_MS : MOTOR_PAUSE_MS)) {
        if (fullCycle) {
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
        if (fullCycle) --passesRemaining;
        setPhase(Phase::AfterReverse, now);
      }
      break;

    case Phase::AfterReverse:
      if (elapsed >= (fullCycle ? CYCLE_MOTOR_PAUSE_MS : MOTOR_PAUSE_MS)) {
        if (fullCycle && passesRemaining && rollerReady()) startRoller(CYCLE_TRAVEL_MM, now);
        else {
          if (fullCycle && passesRemaining) motionNotice = "Второй проход отменён: пропал верхний флажок.";
          fullCycle = false;
          setPhase(Phase::Idle, now);
        }
      }
      break;
  }
}

const char* statusText() {
  if (servoFault) return "Ошибка сигнала серво";
  if (motionNotice) return motionNotice;
  switch (phase) {
    case Phase::Preheating: return "Прогрев поднятой пластины";
    case Phase::Idle: return rollerExtended ? "Валик впереди. Нажми «Назад» для возврата." : "Готово";
    case Phase::Lowering: return "Пластинка опускается";
    case Phase::Holding: return "Пауза внизу";
    case Phase::Raising: return "Пластинка поднимается";
    case Phase::Settling: return safeMode ? "Ожидание верхнего флажка" : "Пластинка поднимается";
    case Phase::Extending: return "Валик едет вперёд";
    case Phase::Retracting: return "Валик возвращается";
    default: return "Пауза валика";
  }
}

void sendStatus() {
  char json[900];
  xSemaphoreTake(controlMutex, portMAX_DELAY);
  enforceHeatLimit();
  const char* lidText = "Положение не подтверждено";
  if (phase == Phase::Lowering || phase == Phase::Raising || phase == Phase::Settling) {
    lidText = "Движется";
  } else if (!servoFault) {
    if (safeMode && rollerReady()) lidText = "Поднята";
    else if (lidCommanded && lidUs == DOWN_US) {
      // Butter thickness can keep the lower flag clear. It never gates motion.
      lidText = safeMode && digitalRead(LOWER_FLAG_PIN) == HIGH ? "Опущена" : "Задано нижнее";
    } else if (!safeMode && rollerReady()) lidText = "Задано верхнее";
  }
  // Project release of the current history, assuming no additional heating.
  unsigned nextRelease = 0, fullRelease = 0;
  uint32_t remaining = heatUsedUs;
  const uint64_t second = heatUpdatedUs / SECOND_US;
  for (unsigned i = 1; i <= HEAT_BUCKETS && remaining; ++i) {
    const uint32_t expires = heatBuckets[(second + i) % HEAT_BUCKETS];
    if (!expires) continue;
    remaining -= expires;
    if (!nextRelease && (heatAvailable() || remaining < HEAT_LIMIT_US - HEAT_STOP_MARGIN_US)) nextRelease = i;
    fullRelease = i;
  }
  const uint32_t duration = phase == Phase::Preheating ? HEAT_LIMIT_US / 1000 :
                            phase == Phase::Holding ? HOLD_DOWN_MS : 0;
  const uint32_t elapsed = millis() - phaseStartedAt;
  const unsigned stageLeft = elapsed < duration ? (duration - elapsed + 999) / 1000 : 0;
  snprintf(json, sizeof(json),
           "{\"cycleActive\":%s,\"stageLeft\":%u,\"nextRelease\":%u,\"fullRelease\":%u,\"heatAvailable\":%s,\"heatLeft\":%u,\"heater\":%s,\"busy\":%s,\"fault\":%s,\"rollerReady\":%s,"
           "\"safe\":%s,\"upperBlocked\":%s,\"upper\":%s,"
           "\"rollerExtended\":%s,\"maxMm\":%d,\"cycleMm\":%d,"
           "\"status\":\"%s\",\"lid\":\"%s\"}",
           fullCycle ? "true" : "false", stageLeft, nextRelease, fullRelease,
           heatAvailable() ? "true" : "false",
           heatAvailable() ? (HEAT_LIMIT_US - heatUsedUs + SECOND_US - 1) / SECOND_US : 0U,
           heaterOn ? "true" : "false", phase == Phase::Idle ? "false" : "true",
           servoFault ? "true" : "false", rollerReady() ? "true" : "false",
           safeMode ? "true" : "false", upperBlocked ? "true" : "false",
           upperConfirmed ? "true" : "false", rollerExtended ? "true" : "false",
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
  sampleUpper(now);
  enforceHeatLimit();
  if (action == "heater" && (value == "on" || value == "off")) {
    if (value == "on" && fullCycle) {
      code = 409;
      response = "Во время цикла нагревом управляет ESP32.";
    } else if (value == "on" && safeMode && !heatAvailable()) {
      code = 409;
      response = "Лимит нагрева исчерпан. Дождись освобождения времени.";
    } else {
      setHeat(value == "on");
      if (phase == Phase::Preheating && !heaterOn) {
        fullCycle = false;
        motionNotice = "Прогрев отменён вручную.";
        setPhase(Phase::Idle, now);
      }
    }
  } else if (action == "mode" && (value == "safe" || value == "free")) {
    if (phase != Phase::Idle) {
      code = 409;
      response = "Смена режима доступна после остановки.";
    } else {
      safeMode = value == "safe";
      enforceHeatLimit();
      motionNotice = nullptr;
    }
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
  } else if (safeMode && action == "up" && upperBlocked) {
    code = 409;
    response = "Подъём заблокирован: верхний датчик уже перекрыт.";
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
      startRoller(mm, now);
    } else if (rollerExtended) {
      startRollerReturn(now);
    } else {
      code = 409;
      response = "Валик уже сзади.";
    }
  } else if (action == "cycle") {
    if (!startFullCycle(now)) {
      code = 409;
      response = motionNotice;
    }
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
  pinMode(UPPER_FLAG_PIN, INPUT_PULLDOWN);
  pinMode(LOWER_FLAG_PIN, INPUT_PULLDOWN);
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
    sampleUpper(now);
    enforceHeatLimit();
    handleBoot(now);
    updateMotion(now);
    xSemaphoreGive(controlMutex);
  }
  delay(2);
}
