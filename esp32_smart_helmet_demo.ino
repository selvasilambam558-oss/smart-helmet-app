/*
 * esp32_smart_helmet_demo.ino
 * ---------------------------
 * SAFE TABLETOP COLLEGE DEMO: ESP32 + L298N + Small DC Toy Motor
 * Connects wirelessly to the Smart Helmet Flask Dashboard over Wi-Fi.
 *
 * SAFETY WARNING:
 *   This code is ONLY for a small tabletop DC toy motor / LED demonstration.
 *   NEVER connect this circuit to a real motorcycle ignition, starter, or throttle!
 *
 * What this does:
 *   1. Reads an optional IR Helmet Sensor (GPIO 34) and updates POST /api/helmet
 *      (Set ENABLE_IR_SENSOR = false if you want to control Helmet ON/OFF from website).
 *   2. Polls GET /api/state every 500 ms from your laptop Flask server.
 *   3. Maps simulated speed (0 - 120 km/h) -> L298N PWM (0 - 255) on a TOY DC wheel.
 *   4. Lights Green LED when Helmet ON & Bike Running; Red LED when Helmet OFF.
 *   5. Beeps Overspeed Buzzer whenever speed exceeds your custom Speed Limit.
 *   6. Fail-safe: Stops the toy DC motor immediately if Wi-Fi/API disconnects > 3 sec.
 *
 * Arduino IDE Libraries needed:
 *   - ArduinoJson (by Benoit Blanchon) - install via Library Manager
 *   - Built-in ESP32 WiFi & HTTPClient libraries
 */

#include <WiFi.h>
#include <HTTPClient.h>
#include <ArduinoJson.h>

// ===================== 1. CONFIGURE YOUR WI-FI & LAPTOP IP =====================
const char* WIFI_SSID     = "YOUR_HOTSPOT_NAME";     // Change to your Wi-Fi / Mobile Hotspot name
const char* WIFI_PASSWORD = "YOUR_HOTSPOT_PASSWORD"; // Change to your password
const char* SERVER_BASE   = "http://192.168.1.100:5000"; // Replace with your laptop IPv4 address

// IR proximity sensor enabled by default so putting on the helmet auto-starts the demo bike!
const bool ENABLE_IR_SENSOR = true;
const unsigned long IR_DEBOUNCE_MS = 150;

// ===================== 2. PIN DEFINITIONS (ESP32) =====================
const int PIN_L298N_ENA   = 25;  // PWM speed pin -> L298N ENA (remove jumper on ENA!)
const int PIN_L298N_IN1   = 26;  // Direction pin 1 -> L298N IN1
const int PIN_L298N_IN2   = 27;  // Direction pin 2 -> L298N IN2

const int PIN_LED_GREEN   = 14;  // Green LED (Helmet ON & Bike Running)
const int PIN_LED_RED     = 12;  // Red LED (Helmet OFF / Locked)
const int PIN_BUZZER      = 13;  // Active Buzzer (Overspeed Warning)
const int PIN_IR_SENSOR   = 34;  // Optional IR Proximity Sensor OUT pin (active LOW)

// PWM settings (8-bit resolution: 0 - 255)
const int PWM_FREQ        = 1000;
const int PWM_RES         = 8;
const int PWM_CHANNEL     = 0;   // Used by ESP32 Arduino Core 2.x

const unsigned long POLL_INTERVAL_MS   = 500;
const unsigned long FAILSAFE_TIMEOUT_MS = 3000;

unsigned long lastPollMs    = 0;
unsigned long lastSuccessMs = 0;
unsigned long lastIrChangeMs = 0;
bool rawIrPrev              = false;
bool lastIrState            = false;
bool hasSentInitialIr       = false;

// ===================== HELPER: SET MOTOR PWM (Core 2.x & 3.x safe) =====================
void setMotorPwm(int duty) {
  int safeDuty = constrain(duty, 0, 255);
  if (safeDuty == 0) {
    digitalWrite(PIN_L298N_IN1, LOW);
    digitalWrite(PIN_L298N_IN2, LOW);
  } else {
    // Forward rotation for tabletop toy wheel
    digitalWrite(PIN_L298N_IN1, HIGH);
    digitalWrite(PIN_L298N_IN2, LOW);
  }

#if defined(ESP_ARDUINO_VERSION_MAJOR) && ESP_ARDUINO_VERSION_MAJOR >= 3
  ledcWrite(PIN_L298N_ENA, safeDuty);
#else
  ledcWrite(PWM_CHANNEL, safeDuty);
#endif
}

// ===================== HELPER: SEND IR SENSOR (WITH DEBOUNCE) TO FLASK =====================
void syncIrSensor() {
  if (!ENABLE_IR_SENSOR || WiFi.status() != WL_CONNECTED) return;

  // Most IR obstacle modules output LOW when helmet/head is placed near sensor
  bool reading = (digitalRead(PIN_IR_SENSOR) == LOW);
  if (reading != rawIrPrev) {
    rawIrPrev = reading;
    lastIrChangeMs = millis();
  }
  if ((millis() - lastIrChangeMs) < IR_DEBOUNCE_MS) return;

  if (hasSentInitialIr && reading == lastIrState) return;

  HTTPClient http;
  String url = String(SERVER_BASE) + "/api/helmet";
  http.begin(url);
  http.addHeader("Content-Type", "application/json");
  String payload = reading
    ? "{\"detected\":true,\"source\":\"ir_sensor\"}"
    : "{\"detected\":false,\"source\":\"ir_sensor\"}";

  int code = http.POST(payload);
  http.end();

  if (code == 200) {
    lastIrState = reading;
    hasSentInitialIr = true;
    Serial.printf("[IR] Helmet %s -> Flask auto-start/stop synced!\n", reading ? "ON (BIKE START)" : "OFF (BIKE STOP)");
  }
}

// ===================== HELPER: POLL FLASK /api/state =====================
void pollDashboardState() {
  if (WiFi.status() != WL_CONNECTED) return;

  HTTPClient http;
  String url = String(SERVER_BASE) + "/api/state";
  http.setTimeout(1500);
  http.begin(url);

  int httpCode = http.GET();
  if (httpCode != 200) {
    http.end();
    Serial.printf("[HTTP] GET /api/state failed, code=%d\n", httpCode);
    return;
  }

  String body = http.getString();
  http.end();

  JsonDocument doc;
  DeserializationError err = deserializeJson(doc, body);
  if (err || !doc["success"].as<bool>()) {
    Serial.println("[JSON] Failed to parse state response.");
    return;
  }

  JsonObject state = doc["state"];
  bool helmetOn     = state["helmet_detected"] | false;
  bool engineOn     = state["engine_running"]  | false;
  int  speedKmh     = state["speed_kmh"]       | 0;
  int  speedLimit   = state["speed_limit_kmh"] | 80;
  bool isOverspeed  = state["is_overspeed"]    | false;

  lastSuccessMs = millis();

  // Status LEDs
  digitalWrite(PIN_LED_GREEN, (helmetOn && engineOn) ? HIGH : LOW);
  digitalWrite(PIN_LED_RED,   helmetOn ? LOW : HIGH);

  // Overspeed Buzzer Alert
  digitalWrite(PIN_BUZZER, (engineOn && isOverspeed) ? HIGH : LOW);

  // Toy DC Motor Speed (PWM 0 - 255)
  if (!helmetOn || !engineOn || speedKmh <= 0) {
    setMotorPwm(0);
  } else {
    // Map 1-120 km/h -> 75-255 so small DC geared motor starts smoothly
    int pwm = map(speedKmh, 1, 120, 75, 255);
    setMotorPwm(pwm);
  }

  Serial.printf(
    "[SYNC] Helmet=%s | Engine=%s | Speed=%d km/h (Limit %d) | Overspeed=%s\n",
    helmetOn ? "ON" : "OFF",
    engineOn ? "ON" : "OFF",
    speedKmh,
    speedLimit,
    isOverspeed ? "YES!" : "NO"
  );
}

// ===================== SETUP =====================
void setup() {
  Serial.begin(115200);
  delay(200);
  Serial.println("\n=== SMART HELMET TABLETOP DEMO (ESP32 + L298N) ===");

  pinMode(PIN_L298N_IN1, OUTPUT);
  pinMode(PIN_L298N_IN2, OUTPUT);
  pinMode(PIN_LED_GREEN, OUTPUT);
  pinMode(PIN_LED_RED, OUTPUT);
  pinMode(PIN_BUZZER, OUTPUT);
  if (ENABLE_IR_SENSOR) {
    pinMode(PIN_IR_SENSOR, INPUT);
  }

#if defined(ESP_ARDUINO_VERSION_MAJOR) && ESP_ARDUINO_VERSION_MAJOR >= 3
  ledcAttach(PIN_L298N_ENA, PWM_FREQ, PWM_RES);
#else
  ledcSetup(PWM_CHANNEL, PWM_FREQ, PWM_RES);
  ledcAttachPin(PIN_L298N_ENA, PWM_CHANNEL);
#endif

  setMotorPwm(0);
  digitalWrite(PIN_LED_RED, HIGH);
  digitalWrite(PIN_LED_GREEN, LOW);
  digitalWrite(PIN_BUZZER, LOW);

  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  Serial.print("Connecting to Wi-Fi");
  while (WiFi.status() != WL_CONNECTED) {
    delay(400);
    Serial.print(".");
  }
  Serial.printf("\nConnected! ESP32 IP: %s\n", WiFi.localIP().toString().c_str());
  lastSuccessMs = millis();
}

// ===================== LOOP =====================
void loop() {
  unsigned long now = millis();

  if (now - lastPollMs >= POLL_INTERVAL_MS) {
    lastPollMs = now;
    syncIrSensor();
    pollDashboardState();
  }

  // Fail-safe: stop toy motor & silence buzzer if server unreachable > 3 sec
  if (now - lastSuccessMs > FAILSAFE_TIMEOUT_MS) {
    setMotorPwm(0);
    digitalWrite(PIN_LED_GREEN, LOW);
    digitalWrite(PIN_LED_RED, HIGH);
    digitalWrite(PIN_BUZZER, LOW);
  }
}
