"""
test_app.py
-----------
Automated unit and API integration tests for the Smart Helmet Detection System.
Run with:
    pytest -v
"""

import io
import os
import sqlite3
import tempfile
import zipfile
import pytest

import database
from app import create_app
from simulation_logic import evaluate_permission, get_truth_table


@pytest.fixture()
def client():
    """Provide a Flask test client backed by a fresh temporary SQLite DB."""
    tmp_dir = tempfile.mkdtemp()
    db_path = os.path.join(tmp_dir, "test_smart_helmet.db")
    app = create_app(db_path=db_path)
    app.config["TESTING"] = True
    with app.test_client() as test_client:
        yield test_client
    if os.path.exists(db_path):
        os.remove(db_path)
    if os.path.isdir(tmp_dir):
        os.rmdir(tmp_dir)


# ---------------------------------------------------------------------------
# 1. Pure Logic Truth Table Tests (Helmet ON / OFF)
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    "helmet_on, expected_granted, expected_status",
    [
        (True, True, "PERMISSION GRANTED"),
        (False, False, "PERMISSION DENIED"),
    ],
)
def test_permission_truth_table(helmet_on, expected_granted, expected_status):
    res = evaluate_permission(helmet_on)
    assert res.permission_granted is expected_granted
    assert res.permission_status_text == expected_status
    assert res.helmet_status_text == ("DETECTED" if helmet_on else "NOT DETECTED")


def test_truth_table_contains_two_rows():
    table = get_truth_table()
    assert len(table) == 2
    assert sum(1 for row in table if row["permission_granted"]) == 1


# ---------------------------------------------------------------------------
# 2. All Active HTML Pages Load & Removed Strap Routes Return 404
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("route", ["/", "/helmet", "/simulation", "/history", "/about", "/hardware", "/download"])
def test_pages_render_ok(client, route):
    resp = client.get(route)
    assert resp.status_code == 200
    assert b"SMART HELMET" in resp.data


def test_strap_routes_removed(client):
    assert client.get("/strap").status_code == 404
    assert client.post("/api/strap", json={"locked": True}).status_code == 404


def test_pwa_and_download_endpoints(client):
    manifest = client.get("/manifest.json")
    assert manifest.status_code == 200
    assert manifest.get_json()["short_name"] == "Smart Helmet"

    sw = client.get("/sw.js")
    assert sw.status_code == 200
    assert sw.headers.get("Service-Worker-Allowed") == "/"

    zip_resp = client.get("/api/download/project")
    assert zip_resp.status_code == 200
    assert "application/zip" in zip_resp.content_type
    with zipfile.ZipFile(io.BytesIO(zip_resp.data), "r") as zf:
        names = zf.namelist()
        assert any(n.endswith("app.py") for n in names)
        assert any(n.endswith("icon-512.png") for n in names)
        assert any(n.endswith("esp32_smart_helmet_demo.ino") for n in names)
        assert any(n.endswith("HARDWARE_GUIDE_TAMIL.md") for n in names)
        assert not any(n.endswith("strap.html") for n in names)
        assert not any(".venv/" in n or ".venv\\" in n for n in names)
        assert not any(n.endswith(".db") for n in names)

    assert client.get("/api/download/launcher").status_code == 200
    assert client.get("/api/download/exe-builder").status_code == 200
    ino = client.get("/api/download/esp32-code")
    assert ino.status_code == 200
    assert b"L298N" in ino.data

    off_page = client.get("/offline")
    assert off_page.status_code == 200
    assert b"SMART HELMET" in off_page.data
    assert b"localStorage" in off_page.data

    off_dl = client.get("/api/download/offline-app")
    assert off_dl.status_code == 200
    assert "attachment" in off_dl.headers.get("Content-Disposition", "")
    assert b"SmartHelmet-Offline" in off_dl.data or b"Offline App" in off_dl.data


def test_legacy_db_migration_drops_strap_columns():
    tmp_dir = tempfile.mkdtemp()
    db_path = os.path.join(tmp_dir, "legacy.db")
    try:
        conn = sqlite3.connect(db_path)
        conn.execute("""
            CREATE TABLE system_state (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                helmet_detected INTEGER NOT NULL DEFAULT 0,
                strap_locked INTEGER NOT NULL DEFAULT 0,
                engine_running INTEGER NOT NULL DEFAULT 0,
                updated_at TEXT NOT NULL
            )
        """)
        conn.execute(
            "INSERT INTO system_state VALUES (1, 1, 1, 0, '2026-01-01 10:00:00')"
        )
        conn.execute("""
            CREATE TABLE simulation_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL,
                helmet_status TEXT NOT NULL,
                strap_status TEXT NOT NULL,
                permission_result TEXT NOT NULL,
                is_granted INTEGER NOT NULL,
                reason TEXT NOT NULL
            )
        """)
        conn.execute(
            "INSERT INTO simulation_history (timestamp, helmet_status, strap_status, permission_result, is_granted, reason) "
            "VALUES ('2026-01-01 10:00:00', 'DETECTED', 'LOCKED', 'START PERMISSION GRANTED', 1, 'Legacy entry')"
        )
        conn.commit()
        conn.close()

        database.init_db(db_path)
        state = database.get_state(db_path)
        assert state["helmet_detected"] is True
        assert state["speed_kmh"] == 0
        hist = database.get_history(db_path=db_path)
        assert len(hist) == 1
        assert "strap_status" not in hist[0]
    finally:
        if os.path.exists(db_path):
            os.remove(db_path)
        if os.path.isdir(tmp_dir):
            os.rmdir(tmp_dir)


# ---------------------------------------------------------------------------
# 3. End-to-End API Simulation Lifecycle
# ---------------------------------------------------------------------------
def test_full_simulation_lifecycle(client):
    # Switch to manual mode to test explicit START REQUEST lifecycle counts
    client.post("/api/auto-start", json={"enabled": False})

    state_resp = client.get("/api/state").get_json()
    assert state_resp["state"]["helmet_detected"] is False
    assert state_resp["state"]["permission_granted"] is False
    assert state_resp["state"]["engine_running"] is False
    assert state_resp["state"]["auto_start_enabled"] is False

    # OFF -> START DENIED
    r1 = client.post("/api/start-request").get_json()
    assert r1["granted"] is False
    assert r1["result_message"] == "START PERMISSION DENIED"

    # ON -> START GRANTED
    client.post("/api/helmet", json={"detected": True})
    r2 = client.post("/api/start-request").get_json()
    assert r2["granted"] is True
    assert r2["result_message"] == "START PERMISSION GRANTED"
    assert r2["state"]["engine_running"] is True

    # Fail-safe cutoff when helmet turns OFF
    cutoff = client.post("/api/helmet", json={"detected": False}).get_json()
    assert cutoff["state"]["engine_running"] is False
    assert cutoff["state"]["speed_kmh"] == 0

    # History, filtering, CSV export, delete & reset
    # 3 entries: manual OFF (denied), manual ON (granted), fail-safe auto-stop (denied)
    all_hist = client.get("/api/history").get_json()
    assert all_hist["count"] == 3
    assert all_hist["stats"]["granted_count"] == 1
    assert all_hist["stats"]["denied_count"] == 2

    csv_resp = client.get("/api/history/export")
    assert csv_resp.status_code == 200
    assert b"Strap Status" not in csv_resp.data
    assert b"START PERMISSION GRANTED" in csv_resp.data

    entry_id = all_hist["history"][0]["id"]
    assert client.delete(f"/api/history/{entry_id}").status_code == 200
    assert client.delete("/api/history/99999").status_code == 404

    rs_sensors = client.post("/api/reset", json={"clear_history": False}).get_json()
    assert rs_sensors["state"]["stats"]["total_tests"] == 2

    rs_all = client.post("/api/reset", json={"clear_history": True}).get_json()
    assert rs_all["state"]["stats"]["total_tests"] == 0


# ---------------------------------------------------------------------------
# 4. Simulated Bike Start / Stop / Speed Check
# ---------------------------------------------------------------------------
def test_bike_start_stop_and_speed_control(client):
    assert client.post("/api/speed", json={"speed": 40}).status_code == 400

    client.post("/api/helmet", json={"detected": True})
    started = client.post("/api/start-request").get_json()
    assert started["state"]["engine_running"] is True
    assert started["state"]["speed_kmh"] == 0
    assert started["state"]["gear"] == "N"
    assert started["state"]["rpm"] == 1250

    s50 = client.post("/api/speed", json={"speed": 50}).get_json()
    assert s50["state"]["speed_kmh"] == 50
    assert s50["state"]["gear"] == "3"
    assert s50["state"]["is_overspeed"] is False

    s95 = client.post("/api/speed", json={"delta": 45}).get_json()
    assert s95["state"]["speed_kmh"] == 95
    assert s95["state"]["is_overspeed"] is True
    assert s95["state"]["max_speed_kmh"] == 95

    # Clamp upper speed to 120
    s_top = client.post("/api/speed", json={"speed": 200}).get_json()
    assert s_top["state"]["speed_kmh"] == 120
    assert s_top["state"]["gear"] == "5"

    # Helmet OFF while moving -> auto-stop & 0 km/h
    cutoff = client.post("/api/helmet", json={"detected": False}).get_json()
    assert cutoff["state"]["engine_running"] is False
    assert cutoff["state"]["speed_kmh"] == 0
    assert cutoff["state"]["gear"] == "N"

    # Manual stop resets speed & RPM
    client.post("/api/helmet", json={"detected": True})
    client.post("/api/start-request")
    client.post("/api/speed", json={"speed": 30})
    stopped = client.post("/api/stop-engine").get_json()
    assert stopped["state"]["engine_running"] is False
    assert stopped["state"]["speed_kmh"] == 0
    assert stopped["state"]["rpm"] == 0


def test_custom_speed_limit_alert(client):
    # Invalid limits return 400
    assert client.post("/api/speed-limit", json={}).status_code == 400
    assert client.post("/api/speed-limit", json={"limit": 10}).status_code == 400
    assert client.post("/api/speed-limit", json={"limit": 200}).status_code == 400
    assert client.post("/api/speed-limit", json={"limit": "abc"}).status_code == 400

    # Set speed to 55 km/h with default limit 80 -> SAFE
    client.post("/api/helmet", json={"detected": True})
    client.post("/api/start-request")
    s55 = client.post("/api/speed", json={"speed": 55}).get_json()
    assert s55["state"]["speed_limit_kmh"] == 80
    assert s55["state"]["is_overspeed"] is False

    # Lower custom speed limit to 50 -> immediately flips to OVERSPEED!
    lim50 = client.post("/api/speed-limit", json={"limit": 50}).get_json()
    assert lim50["success"] is True
    assert lim50["state"]["speed_limit_kmh"] == 50
    assert lim50["state"]["is_overspeed"] is True
    assert "OVERSPEED" in lim50["state"]["speed_zone_label"]

    # Raise limit to 70 -> back to SAFE!
    lim70 = client.post("/api/speed-limit", json={"limit": 70}).get_json()
    assert lim70["state"]["is_overspeed"] is False


def test_ir_sensor_auto_start_mode(client):
    # Auto-start must be ON by default
    initial = client.get("/api/state").get_json()["state"]
    assert initial["auto_start_enabled"] is True
    assert initial["engine_running"] is False

    # Simulated ESP32 IR sensor detects helmet -> bike AUTO-STARTS immediately!
    on_resp = client.post("/api/helmet", json={"detected": True, "source": "ir_sensor"}).get_json()
    assert on_resp["success"] is True
    assert on_resp["auto_started"] is True
    assert on_resp["state"]["helmet_detected"] is True
    assert on_resp["state"]["engine_running"] is True
    assert on_resp["state"]["rpm"] == 1250

    # Speed works right away without clicking Bike Start
    spd = client.post("/api/speed", json={"speed": 40}).get_json()
    assert spd["state"]["speed_kmh"] == 40

    # IR sensor sees helmet removed -> bike AUTO-STOPS & drops speed to 0 km/h
    off_resp = client.post("/api/helmet", json={"detected": False, "source": "ir_sensor"}).get_json()
    assert off_resp["auto_stopped"] is True
    assert off_resp["state"]["engine_running"] is False
    assert off_resp["state"]["speed_kmh"] == 0

    # Both auto-start and auto-stop events are logged in SQLite history
    hist = client.get("/api/history").get_json()
    assert hist["count"] == 2
    assert "IR Sensor" in hist["history"][0]["reason"]
    assert "IR Sensor" in hist["history"][1]["reason"]

    # Turning Auto-Start OFF restores manual Bike Start mode
    client.post("/api/auto-start", json={"enabled": False})
    manual_on = client.post("/api/helmet", json={"detected": True, "source": "ir_sensor"}).get_json()
    assert manual_on["auto_started"] is False
    assert manual_on["state"]["engine_running"] is False
    assert client.post("/api/auto-start", json={}).status_code == 400


def test_invalid_inputs_return_400(client):
    assert client.post("/api/helmet", json={}).status_code == 400
    assert client.post("/api/helmet", json={"detected": "maybe"}).status_code == 400
    assert client.post("/api/speed", json={"speed": "fast"}).status_code == 400
    assert client.get("/api/history?limit=abc").status_code == 400


def test_404_html_and_api(client):
    assert client.get("/does-not-exist").status_code == 404
    api_resp = client.get("/api/does-not-exist")
    assert api_resp.status_code == 404
    assert api_resp.get_json()["success"] is False
