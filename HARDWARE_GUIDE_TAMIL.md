# ESP32 + L298N சிறிய Toy DC Motor Demo வழிகாட்டி

> **பாதுகாப்பு எச்சரிக்கை:** இந்த circuit **மேசையில் வைக்கும் சிறிய Toy DC Motor Demo-வுக்கு மட்டும்!** இதை உண்மையான பைக் இக்னிஷன், ஸ்டார்ட்டர் அல்லது த்ராட்டிலில் **ஒருபோதும் இணைக்கக் கூடாது.**

---

## 1. தேவையான பொருட்கள் (Components List & Approx Cost)

| # | பொருள் (Component) | அளவு | தோராய விலை (₹) |
| :--- | :--- | :---: | :---: |
| 1 | **ESP32 DevKit V1** (Wi-Fi Board) | 1 | ₹400 – ₹500 |
| 2 | **L298N Motor Driver Module** | 1 | ₹120 – ₹180 |
| 3 | **12V / 6V Geared DC Toy Motor + Wheel** | 1 | ₹150 – ₹250 |
| 4 | **IR Proximity Sensor Module** *(Optional)* | 1 | ₹40 – ₹60 |
| 5 | **Green LED + Red LED** (with 220Ω resistors) | 2 | ₹20 |
| 6 | **5V Active Buzzer** (Overspeed Alert) | 1 | ₹30 |
| 7 | **9V / 12V External Adapter** (DC Motor power) | 1 | ₹150 – ₹200 |
| 8 | **Breadboard + Jumper Wires** | 1 set | ₹120 |
| | **மொத்தம் (Total Estimate)** | | **~ ₹1,030 – ₹1,360** |

---

## 2. Block Diagram (எப்படி வேலை செய்யும்?)

```text
  [Smart Helmet Website (Laptop Flask Server)]
                 |  (Wi-Fi / Mobile Hotspot)
                 v
            [ ESP32 ]  <--- (Optional) [ IR Helmet Sensor ]
           /    |    \
          v     v     v
     [L298N]  [LEDs] [Buzzer - Overspeed Alert!]
        |
        v
  [Toy DC Motor Wheel]  (0 - 120 km/h  ==>  PWM 0 - 255)
```

---

## 3. Wiring Table (இணைப்பு விவரங்கள்)

| ESP32 Pin | இணைக்க வேண்டிய இடம் | வேலை |
| :--- | :--- | :--- |
| `GPIO 25` | `L298N → ENA` *(ENA jumper-ஐ எடுக்கவும்!)* | PWM வேகக் கட்டுப்பாடு |
| `GPIO 26` | `L298N → IN1` | மோட்டார் திசை 1 |
| `GPIO 27` | `L298N → IN2` | மோட்டார் திசை 2 |
| `GPIO 14` | `Green LED (+)` (220Ω resistor வழியாக) | Helmet ON & Bike Running |
| `GPIO 12` | `Red LED (+)` (220Ω resistor வழியாக) | Helmet OFF / Locked |
| `GPIO 13` | `Active Buzzer (+)` | Overspeed எச்சரிக்கை |
| `GPIO 34` | `IR Sensor → OUT` *(Auto-Start)* | Helmet போட்டவுடன் **Bike Auto-Start!** |
| `GND` | `L298N GND` + LED/Buzzer GND | **Common Ground (மிக முக்கியம்!)** |

- **DC Motor Power:** 12V Adapter `+` → `L298N 12V`, Adapter `-` → `L298N GND`.
- **Toy DC Motor Wires:** `L298N OUT1` & `OUT2`-ல் இணைக்கவும்.

---

## 4. Flask Server-ஐ Wi-Fi-ல் இயக்குவது எப்படி?

Laptop மற்றும் ESP32 இரண்டையும் **ஒரே Mobile Hotspot / Wi-Fi**-ல் இணைக்கவும்.

1. PowerShell-ல் உங்கள் Laptop IPv4 முகவரியை பாருங்கள்:
   ```powershell
   ipconfig
   ```
   *(உதாரணம்: `192.168.43.50`)*

2. Flask Server-ஐ Hotspot-ல் அனைவரும் அணுகும்படி start செய்யுங்கள்:
   ```powershell
   cd "C:\Users\acer\Downloads\smart-helmet-system"
   $env:FLASK_HOST="0.0.0.0"
   .\.venv\Scripts\python.exe app.py
   ```

---

## 5. ESP32-ல் Code Upload செய்வது எப்படி?

1. **Arduino IDE** திறந்து `esp32_smart_helmet_demo.ino` கோப்பை open செய்யவும்.
2. **Tools → Board → ESP32 Dev Module** தேர்ந்தெடுக்கவும்.
3. **Library Manager** மூலம் **`ArduinoJson`** install செய்யவும்.
4. Code-ல் கீழ்கண்ட 3 வரிகளை மட்டும் மாற்றவும்:
   ```cpp
   const char* WIFI_SSID     = "உங்கள்_HOTSPOT_பெயர்";
   const char* WIFI_PASSWORD = "உங்கள்_PASSWORD";
   const char* SERVER_BASE   = "http://192.168.43.50:5000";
   ```
5. **Upload** செய்து, **Serial Monitor (115200 baud)** திறந்து check செய்யவும்.
6. இப்போது Website-ல் `Helmet ON` → `Bike Start` → `City 30 / Highway 90` மாற்றினால், மேசையில் உள்ள **Toy Wheel சுழலும் வேகம் உடனே மாறும்**, Speed Limit-ஐ தாண்டினால் **Buzzer ஒலிக்கும்!**
