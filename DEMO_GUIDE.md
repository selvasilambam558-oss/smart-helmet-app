# College Demonstration & Viva Guide

**Project:** SMART HELMET – HELMET AND STRAP DETECTION SYSTEM  
**Duration:** ~5 minutes live walkthrough

---

## Pre-Demo Checklist
1. Close any unused tabs and maximize your browser window (100% zoom).
2. Double-click `run_windows.bat` (or run `.\.venv\Scripts\python.exe app.py`).
3. Confirm **`http://127.0.0.1:5000`** loads cleanly.
4. Click **Reset → Full Reset** so counters start cleanly at `0`.

---

## Live Demonstration Flow

### Step 1: Home Dashboard (`/`)
- Point out the custom **Smart Helmet** logo, dark automotive theme, live permission pill in the top bar, and the 4 KPI cards (`0` total tests initially).
- Mention that **both** sensors start in the safe default state: `NOT DETECTED` and `UNLOCKED`.

### Step 2: Helmet Detection Page (`/helmet`)
- Click **`Helmet ON`** → visor illuminates green, signal switches to `HIGH (1) • IR LOCKED`, status shows **`DETECTED`**.
- Click **`Helmet OFF`** → visor dims red, status switches back to **`NOT DETECTED`**.
- Explain that the button sends a real `POST /api/helmet` JSON request to the Python Flask backend and saves state in SQLite.

### Step 3: Strap Detection Page (`/strap`)
- Click **`Strap LOCK`** → buckle halves visually slide together and glow green (`LOCKED`).
- Click **`Strap UNLOCK`** → buckle slides apart and glows red (`UNLOCKED`).
- Emphasize *why* a strap sensor is essential: wearing an unfastened helmet fails to protect the rider during impact.

### Step 4: Simulation Control & Bike Dashboard (`/simulation`)
Walk the examiner through all **4 Truth Table scenarios** using either the manual switches or the **Quick Demo Scenarios** buttons, pressing **`START REQUEST`** after each:

1. **Case 4 (Both OFF):** `OFF + UNLOCKED` → **`START PERMISSION DENIED`** (red shake animation, needle stays at 0 RPM).
2. **Case 3 (Helmet Only):** `ON + UNLOCKED` → **`START PERMISSION DENIED`** (reason: strap is unlocked).
3. **Case 2 (Strap Only):** `OFF + LOCKED` → **`START PERMISSION DENIED`** (reason: helmet is not detected).
4. **Case 1 (Both ON):** `ON + LOCKED` → **`START PERMISSION GRANTED`** (green cluster glow, tachometer needle sweeps to simulated `1,250 RPM` idle, ignition badge turns ON).

**Bonus Safety Demo:** While the simulated engine is ON, click **`Strap UNLOCK`**. Show how the backend's fail-safe interlock immediately returns the virtual ignition to **STANDBY**!

### Step 5: Simulation History (`/history`)
- Show all 4 logged tests with exact **date & time**, Helmet/Strap badges, outcome, and detailed reason.
- Demo the **Granted / Denied** filter buttons and the live **search box**.
- Click **`Export CSV`** to download a real spreadsheet report of your test session.
- Show the **`Reset Simulation`** modal (explain the difference between *Sensors Only* and *Full Reset*).

### Step 6: About Project (`/about`)
- Briefly present the **System Architecture Workflow**, **Truth Table**, **Technology Stack**, and **Safety Disclaimer** (strictly software simulation — never touches a real vehicle).

---

## Common Viva Questions & Model Answers

**Q1: Does this control a real motorcycle?**  
*No. It is strictly a laptop-based software simulation. All sensor inputs and ignition readouts are simulated in Python Flask and SQLite for safe demonstration.*

**Q2: What logic decides bike start permission?**  
*Strict boolean **AND** logic in `simulation_logic.py`: `permission = helmet_detected and strap_locked`. If either condition is false, permission is denied.*

**Q3: Why did you separate `simulation_logic.py`, `database.py`, and `app.py`?**  
*Separation of concerns makes the code modular, beginner-friendly, and easy to unit-test. For example, `test_app.py` tests the truth table directly without needing a browser.*

**Q4: What happens if I refresh the browser page?**  
*All sensor statuses, engine state, and simulation logs remain intact because every change is stored persistently in the SQLite database (`instance/smart_helmet.db`).*
