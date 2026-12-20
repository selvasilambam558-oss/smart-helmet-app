# SMART HELMET – HELMET DETECTION SYSTEM

A complete **Final Year College Project** built with **Python 3, Flask, SQLite, HTML5, CSS3, Bootstrap 5, and JavaScript** — complete with **PWA App Install**, **Downloadable Package**, **Bike Start / Stop / Speed Check**, **Custom Overspeed Limit**, **IR Auto-Start Mode**, and a **Safe Tabletop ESP32 + L298N Toy DC Motor Demo Kit**.

> **Safety Notice:** This project is **strictly a software simulation & safe tabletop DC toy motor demo** for academic evaluation. It does **not** connect to, signal, or control any real motorcycle ignition, starter relay, or throttle.

---

## Main Features

1. **Home Dashboard (`/`)** – Custom Smart Helmet logo, KPI stats (Total, Granted, Denied, Approval Rate), live Helmet & Permission cards, compact Virtual Bike Status & Speed strip, Truth Table highlighter, and recent logs.
2. **Helmet Detection (`/helmet`)** – Interactive SVG helmet proximity sensor (`Helmet ON` / `OFF`), live IR telemetry, and **IR Auto-Start Mode** toggle (`ON` by default).
3. **Simulation Control & Virtual Bike Dashboard (`/simulation`)**
   - Radial animated speedometer (`0 – 120 km/h`), auto **Gear (`N, 1–5`)** & **RPM** calculation, animated road motion bar.
   - **Bike Start**, **Bike Stop**, **Speed Slider**, **`+10` / `-10` / `Brake (0)`**, quick speed presets (`0 / 30 / 60 / 90 / 120`), **`Check Speed`** diagnostic report, and keyboard shortcuts (`W/↑`, `S/↓`, `Space`).
   - **Custom Overspeed Alert Limit (`20 – 120 km/h`)** with live pulsing warning + Web Audio beep.
   - **IR Auto-Start Mode** (`ON` by default): Detecting the helmet automatically starts the simulated bike; removing it stops the bike at `0 km/h`.
4. **History (`/history`)** – SQLite audit log with date/time, search, Granted/Denied filters, per-row delete, **CSV export**, and **Reset Simulation** modal.
5. **About Project (`/about`)** – Project objectives, architecture workflow, truth table, tech stack, and safety disclaimer.
6. **Hardware Demo (`/hardware`)** – Safe tabletop **ESP32 + L298N + Toy DC Motor** block diagram, components list with ₹ estimate, wiring table, copyable Arduino code, and `.ino` download.
7. **Download App (`/download`)** – Installable **PWA** (`manifest.json`, `sw.js`, PNG icons), **Download `SmartHelmet-App.zip`**, **Desktop App Launcher (`launch_app_mode.bat`)**, and **Standalone `.EXE` Builder (`build_exe.bat`)**.

---

## Folder Structure

```text
smart-helmet-system/
├── app.py                              # Flask server, pages, REST API, PWA & download endpoints
├── database.py                         # SQLite schema, auto-migration, state & history CRUD
├── simulation_logic.py                 # Helmet permission, speed, gear, RPM & limit logic
├── requirements.txt                    # Flask==3.1.2, pytest==8.3.5
├── test_app.py                         # 19 automated pytest tests
├── run_windows.bat                     # One-click Windows launcher
├── launch_app_mode.bat                 # Borderless Edge/Chrome desktop app launcher
├── build_exe.bat                       # One-click PyInstaller .exe builder
├── README.md                           # Project guide
├── DEMO_GUIDE.md                       # College viva walkthrough
├── hardware_demo/
│   ├── esp32_smart_helmet_demo.ino     # ESP32 + L298N + IR Auto-Start Arduino code
│   └── HARDWARE_GUIDE_TAMIL.md         # Step-by-step Tamil hardware assembly guide
├── instance/
│   └── smart_helmet.db                 # SQLite database (auto-created)
├── static/
│   ├── css/style.css                   # Dark automotive theme & animations
│   ├── js/app.js                       # Live state sync, polling, speed controls, PWA
│   ├── manifest.json                   # PWA manifest
│   ├── sw.js                           # Service worker (smart-helmet-v4)
│   └── images/                         # logo.svg, icon-192.png, icon-512.png, icon-maskable-512.png
└── templates/
    ├── base.html, index.html, helmet.html, simulation.html
    ├── history.html, about.html, hardware.html, download.html, error.html
```

---

## Quick Start on Windows

### Option 1: Double-Click Launcher
Double-click **`run_windows.bat`** (opens `http://127.0.0.1:5000`).

### Option 2: PowerShell (Laptop + Phone / ESP32 Same Wi-Fi)
```powershell
cd "C:\Users\acer\Downloads\smart-helmet-system"
$env:FLASK_HOST="0.0.0.0"
.\.venv\Scripts\python.exe app.py
```
Then open `http://127.0.0.1:5000` on your laptop, or `http://<laptop-ip>:5000` on your phone.

### Run Automated Tests
```powershell
.\.venv\Scripts\python.exe -m pytest -v
```
*(19 passed)*
