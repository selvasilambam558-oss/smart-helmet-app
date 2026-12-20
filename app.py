"""
app.py
------
Main Flask web server for the Final Year College Project:
    SMART HELMET - HELMET DETECTION SYSTEM

This is STRICTLY a laptop-based software simulation. It does not interface
with any real motorcycle ignition, starter relay, or hardware.
"""

import csv
import io
import os
import sys
import zipfile
from datetime import datetime
from typing import Any, Dict

from flask import (
    Flask,
    Response,
    jsonify,
    render_template,
    request,
    send_from_directory,
)

import database
from simulation_logic import (
    MAX_SIMULATED_SPEED,
    MAX_SPEED_LIMIT,
    MIN_SPEED_LIMIT,
    build_state_payload,
    evaluate_permission,
    get_truth_table,
)


def _resource_dir() -> str:
    """Resolve templates/static path for both normal Python and PyInstaller .exe builds."""
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return sys._MEIPASS  # type: ignore[attr-defined]
    return os.path.dirname(os.path.abspath(__file__))


def _app_root_dir() -> str:
    """Resolve writable folder (next to .exe when frozen, or project folder otherwise)."""
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


def create_app(db_path: str = None) -> Flask:
    """Application factory so tests can safely pass an isolated SQLite DB."""
    res_dir = _resource_dir()
    app = Flask(
        __name__,
        template_folder=os.path.join(res_dir, "templates"),
        static_folder=os.path.join(res_dir, "static"),
    )
    app.config["JSON_SORT_KEYS"] = False
    default_db = os.path.join(_app_root_dir(), "instance", "smart_helmet.db")
    app.config["DB_PATH"] = db_path or default_db

    # Ensure database tables exist and older schemas are migrated cleanly
    database.init_db(app.config["DB_PATH"])

    def _current_payload() -> Dict[str, Any]:
        """Helper to assemble the latest full system snapshot."""
        state = database.get_state(app.config["DB_PATH"])
        stats = database.get_stats(app.config["DB_PATH"])
        payload = build_state_payload(
            helmet_detected=bool(state["helmet_detected"]),
            engine_running=bool(state["engine_running"]),
            stats=stats,
            speed_kmh=int(state.get("speed_kmh", 0)),
            max_speed_kmh=int(state.get("max_speed_kmh", 0)),
            speed_limit_kmh=int(state.get("speed_limit_kmh", 80)),
            auto_start_enabled=bool(state.get("auto_start_enabled", True)),
        )
        payload["updated_at"] = state["updated_at"]
        return payload

    def _parse_bool(value: Any, field_name: str) -> bool:
        """Strictly validate a boolean parameter coming from JSON input."""
        if isinstance(value, bool):
            return value
        if isinstance(value, int) and value in (0, 1):
            return bool(value)
        if isinstance(value, str):
            lowered = value.strip().lower()
            if lowered in ("true", "1", "on", "yes", "detected"):
                return True
            if lowered in ("false", "0", "off", "no", "not detected"):
                return False
        raise ValueError(f"Invalid boolean value for '{field_name}'. Expected true or false.")

    # ------------------------------------------------------------------
    # Inject live state into all templates
    # ------------------------------------------------------------------
    @app.context_processor
    def inject_global_context() -> Dict[str, Any]:
        return {
            "app_state": _current_payload(),
            "current_year": datetime.now().year,
            "active_endpoint": request.endpoint or "",
        }

    # ------------------------------------------------------------------
    # Page Routes
    # ------------------------------------------------------------------
    @app.route("/")
    def index():
        """1. Home Dashboard."""
        recent_history = database.get_history(limit=5, db_path=app.config["DB_PATH"])
        return render_template(
            "index.html",
            page_title="Home Dashboard",
            recent_history=recent_history,
            truth_table=get_truth_table(),
        )

    @app.route("/helmet")
    def helmet_page():
        """2. Helmet Detection Simulation Page."""
        return render_template("helmet.html", page_title="Helmet Detection")

    @app.route("/simulation")
    def simulation_page():
        """3. Simulation Control & Virtual Bike Dashboard Page."""
        recent_history = database.get_history(limit=6, db_path=app.config["DB_PATH"])
        return render_template(
            "simulation.html",
            page_title="Simulation Control",
            recent_history=recent_history,
            truth_table=get_truth_table(),
        )

    @app.route("/history")
    def history_page():
        """4. Simulation History & Logs Page."""
        history_rows = database.get_history(db_path=app.config["DB_PATH"])
        return render_template(
            "history.html",
            page_title="Simulation History",
            history_rows=history_rows,
        )

    @app.route("/about")
    def about_page():
        """5. About Project Page."""
        return render_template(
            "about.html",
            page_title="About Project",
            truth_table=get_truth_table(),
        )

    @app.route("/download")
    def download_page():
        """6. Download & Install App Page."""
        return render_template(
            "download.html",
            page_title="Download App",
        )

    @app.route("/hardware")
    def hardware_page():
        """7. Tabletop ESP32 + L298N DC Motor Hardware Demo Page."""
        ino_path = os.path.join(_app_root_dir(), "hardware_demo", "esp32_smart_helmet_demo.ino")
        esp32_code = ""
        if os.path.isfile(ino_path):
            with open(ino_path, "r", encoding="utf-8") as f:
                esp32_code = f.read()
        return render_template(
            "hardware.html",
            page_title="Hardware Demo",
            esp32_code=esp32_code,
        )

    @app.route("/offline")
    def offline_app_page():
        """Standalone offline Smart Helmet app page (also cached by Service Worker)."""
        return send_from_directory(
            _app_root_dir(),
            "SmartHelmet-Offline-App.html",
            mimetype="text/html",
        )

    # ------------------------------------------------------------------
    # PWA Root-Scope Files & Downloadable App Endpoints
    # ------------------------------------------------------------------
    @app.route("/manifest.json")
    def pwa_manifest():
        return send_from_directory(
            app.static_folder,
            "manifest.json",
            mimetype="application/manifest+json",
        )

    @app.route("/sw.js")
    def pwa_service_worker():
        resp = send_from_directory(
            app.static_folder,
            "sw.js",
            mimetype="application/javascript",
        )
        resp.headers["Service-Worker-Allowed"] = "/"
        resp.headers["Cache-Control"] = "no-cache"
        return resp

    @app.route("/api/download/project")
    def api_download_project_zip():
        """Package and download the clean Smart Helmet app as a ZIP file."""
        project_root = _resource_dir() if getattr(sys, "frozen", False) else _app_root_dir()
        excluded_dirs = {".venv", "venv", "__pycache__", ".pytest_cache", "build", "dist", ".git", "instance"}
        excluded_exts = {".pyc", ".pyo", ".spec", ".db", ".sqlite", ".sqlite3"}

        zip_buffer = io.BytesIO()
        with zipfile.ZipFile(zip_buffer, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for root, dirs, files in os.walk(project_root):
                dirs[:] = [d for d in dirs if d not in excluded_dirs]
                for fname in files:
                    ext = os.path.splitext(fname)[1].lower()
                    if ext in excluded_exts:
                        continue
                    full_path = os.path.join(root, fname)
                    rel_path = os.path.relpath(full_path, project_root)
                    zf.write(full_path, arcname=os.path.join("smart-helmet-system", rel_path))

        zip_buffer.seek(0)
        return Response(
            zip_buffer.getvalue(),
            mimetype="application/zip",
            headers={"Content-Disposition": "attachment; filename=SmartHelmet-App.zip"},
        )

    @app.route("/api/download/launcher")
    def api_download_launcher():
        launcher_path = os.path.join(_app_root_dir(), "launch_app_mode.bat")
        if not os.path.isfile(launcher_path):
            return jsonify({"success": False, "error": "Launcher script not found."}), 404
        with open(launcher_path, "rb") as f:
            content = f.read()
        return Response(
            content,
            mimetype="application/octet-stream",
            headers={"Content-Disposition": "attachment; filename=Launch-SmartHelmet-App.bat"},
        )

    @app.route("/api/download/exe-builder")
    def api_download_exe_builder():
        script_path = os.path.join(_app_root_dir(), "build_exe.bat")
        if not os.path.isfile(script_path):
            return jsonify({"success": False, "error": "EXE builder script not found."}), 404
        with open(script_path, "rb") as f:
            content = f.read()
        return Response(
            content,
            mimetype="application/octet-stream",
            headers={"Content-Disposition": "attachment; filename=build_exe.bat"},
        )

    @app.route("/api/download/esp32-code")
    def api_download_esp32_code():
        """Download the safe tabletop ESP32 + L298N DC motor Arduino sketch (.ino)."""
        ino_path = os.path.join(_app_root_dir(), "hardware_demo", "esp32_smart_helmet_demo.ino")
        if not os.path.isfile(ino_path):
            return jsonify({"success": False, "error": "ESP32 sketch not found."}), 404
        with open(ino_path, "rb") as f:
            content = f.read()
        return Response(
            content,
            mimetype="text/plain",
            headers={"Content-Disposition": "attachment; filename=esp32_smart_helmet_demo.ino"},
        )

    @app.route("/api/download/offline-app")
    def api_download_offline_app():
        """Download the single-file offline Smart Helmet app (works anytime with NO server!)."""
        offline_path = os.path.join(_app_root_dir(), "SmartHelmet-Offline-App.html")
        if not os.path.isfile(offline_path):
            return jsonify({"success": False, "error": "Offline app file not found."}), 404
        with open(offline_path, "rb") as f:
            content = f.read()
        return Response(
            content,
            mimetype="text/html",
            headers={"Content-Disposition": "attachment; filename=SmartHelmet-Offline-App.html"},
        )

    # ------------------------------------------------------------------
    # REST API Routes (Real-Time Backend State & Persistence)
    # ------------------------------------------------------------------
    @app.route("/api/state", methods=["GET"])
    def api_get_state():
        return jsonify({"success": True, "state": _current_payload()})

    @app.route("/api/helmet", methods=["POST"])
    def api_set_helmet():
        """
        Toggle Helmet detection ON (True) or OFF (False).
        Works from both the website buttons and ESP32 IR sensor (GPIO 34).
        When Auto-Start on Helmet ON is enabled, detecting the helmet immediately
        starts the simulated bike and logs the event in SQLite history.
        """
        data = request.get_json(silent=True)
        if not data or "detected" not in data:
            return jsonify({
                "success": False,
                "error": "Missing required JSON field 'detected' (true/false).",
            }), 400

        try:
            detected = _parse_bool(data["detected"], "detected")
        except ValueError as exc:
            return jsonify({"success": False, "error": str(exc)}), 400

        source = str(data.get("source", "dashboard")).strip().lower()
        source_label = "IR Sensor" if source == "ir_sensor" else "Simulation"

        previous = database.get_state(app.config["DB_PATH"])
        auto_start_on = bool(previous.get("auto_start_enabled", True))
        auto_started = False
        auto_stopped = False

        if detected and auto_start_on:
            was_running = bool(previous["engine_running"])
            database.update_state(
                helmet_detected=True,
                engine_running=True,
                db_path=app.config["DB_PATH"],
            )
            if not was_running:
                auto_started = True
                res = evaluate_permission(True)
                database.add_history_entry(
                    helmet_status=res.helmet_status_text,
                    permission_result=res.start_message,
                    is_granted=True,
                    reason=f"Auto-started via {source_label}: Helmet detected (ON).",
                    db_path=app.config["DB_PATH"],
                )
        elif not detected:
            was_running = bool(previous["engine_running"])
            database.update_state(
                helmet_detected=False,
                engine_running=False,
                speed_kmh=0,
                db_path=app.config["DB_PATH"],
            )
            if was_running:
                auto_stopped = True
                res = evaluate_permission(False)
                database.add_history_entry(
                    helmet_status=res.helmet_status_text,
                    permission_result=res.start_message,
                    is_granted=False,
                    reason=f"Auto-stopped via {source_label}: Helmet removed (OFF).",
                    db_path=app.config["DB_PATH"],
                )
        else:
            database.update_state(helmet_detected=detected, db_path=app.config["DB_PATH"])

        payload = _current_payload()
        if auto_started:
            msg = f"Helmet DETECTED ({source_label}) — Simulated Bike AUTO-STARTED!"
        elif auto_stopped:
            msg = f"Helmet OFF ({source_label}) — Simulated Bike AUTO-STOPPED (0 km/h)!"
        elif detected:
            msg = "Helmet status updated: DETECTED (ON)"
        else:
            msg = "Helmet status updated: NOT DETECTED (OFF)"

        return jsonify({
            "success": True,
            "auto_started": auto_started,
            "auto_stopped": auto_stopped,
            "message": msg,
            "state": payload,
        })

    @app.route("/api/auto-start", methods=["POST"])
    def api_set_auto_start():
        """Enable or disable automatic simulated bike start when IR/helmet detects ON."""
        data = request.get_json(silent=True)
        if not data or "enabled" not in data:
            return jsonify({
                "success": False,
                "error": "Missing required JSON field 'enabled' (true/false).",
            }), 400

        try:
            enabled = _parse_bool(data["enabled"], "enabled")
        except ValueError as exc:
            return jsonify({"success": False, "error": str(exc)}), 400

        database.update_state(auto_start_enabled=enabled, db_path=app.config["DB_PATH"])
        payload = _current_payload()
        msg = (
            "IR Auto-Start ENABLED: Helmet ON will automatically start the simulated bike."
            if enabled
            else "IR Auto-Start DISABLED: Press Bike Start manually after Helmet ON."
        )
        return jsonify({"success": True, "message": msg, "state": payload})

    @app.route("/api/start-request", methods=["POST"])
    def api_start_request():
        """
        Evaluate a simulated bike START REQUEST using helmet detection,
        save the result in SQLite history, and update the simulated engine state.
        """
        current = database.get_state(app.config["DB_PATH"])
        result = evaluate_permission(helmet_detected=bool(current["helmet_detected"]))

        database.update_state(
            engine_running=result.permission_granted,
            db_path=app.config["DB_PATH"],
        )

        entry = database.add_history_entry(
            helmet_status=result.helmet_status_text,
            permission_result=result.start_message,
            is_granted=result.permission_granted,
            reason=result.reason,
            db_path=app.config["DB_PATH"],
        )

        return jsonify({
            "success": True,
            "granted": result.permission_granted,
            "result_message": result.start_message,
            "reason": result.reason,
            "entry": entry,
            "state": _current_payload(),
        })

    @app.route("/api/stop-engine", methods=["POST"])
    def api_stop_engine():
        """Stop the simulated virtual bike engine, reset speed to 0 km/h, and return to standby."""
        database.update_state(
            engine_running=False,
            speed_kmh=0,
            db_path=app.config["DB_PATH"],
        )
        return jsonify({
            "success": True,
            "message": "Simulated bike STOPPED. Speed dropped to 0 km/h (Standby).",
            "state": _current_payload(),
        })

    @app.route("/api/speed", methods=["POST"])
    def api_set_speed():
        """
        Update the simulated bike speed (0-120 km/h).
        Accepts JSON {"speed": int} or {"delta": int}.
        Only works when the simulated bike engine is running (Helmet ON + BIKE START).
        """
        current = database.get_state(app.config["DB_PATH"])
        if not current["engine_running"]:
            return jsonify({
                "success": False,
                "error": "Start the simulated bike first (Helmet ON + BIKE START).",
            }), 400

        data = request.get_json(silent=True) or {}
        if "speed" in data:
            raw_val = data["speed"]
            if isinstance(raw_val, bool):
                return jsonify({"success": False, "error": "Invalid 'speed' value. Provide a number between 0 and 120."}), 400
            try:
                target_speed = int(round(float(raw_val)))
            except (TypeError, ValueError):
                return jsonify({"success": False, "error": "Invalid 'speed' value. Provide a number between 0 and 120."}), 400
        elif "delta" in data:
            raw_delta = data["delta"]
            if isinstance(raw_delta, bool):
                return jsonify({"success": False, "error": "Invalid 'delta' value."}), 400
            try:
                delta = int(round(float(raw_delta)))
            except (TypeError, ValueError):
                return jsonify({"success": False, "error": "Invalid 'delta' value."}), 400
            target_speed = int(current["speed_kmh"]) + delta
        else:
            return jsonify({"success": False, "error": "Provide 'speed' or 'delta' in JSON body."}), 400

        target_speed = max(0, min(MAX_SIMULATED_SPEED, target_speed))
        database.update_state(speed_kmh=target_speed, db_path=app.config["DB_PATH"])
        payload = _current_payload()

        if payload["is_overspeed"]:
            msg = f"OVERSPEED WARNING! Simulated speed: {payload['speed_kmh']} km/h (Gear {payload['gear']})"
        elif payload["speed_kmh"] == 0:
            msg = "Simulated speed: 0 km/h (Engine idling safely)"
        else:
            msg = f"Simulated speed updated: {payload['speed_kmh']} km/h (Gear {payload['gear']})"

        return jsonify({"success": True, "message": msg, "state": payload})

    @app.route("/api/speed-limit", methods=["POST"])
    def api_set_speed_limit():
        """Set a custom overspeed alert limit (20-120 km/h)."""
        data = request.get_json(silent=True) or {}
        if "limit" not in data or isinstance(data["limit"], bool):
            return jsonify({
                "success": False,
                "error": f"Provide JSON field 'limit' between {MIN_SPEED_LIMIT} and {MAX_SPEED_LIMIT}.",
            }), 400

        try:
            new_limit = int(round(float(data["limit"])))
        except (TypeError, ValueError):
            return jsonify({
                "success": False,
                "error": f"Invalid 'limit' value. Provide a number between {MIN_SPEED_LIMIT} and {MAX_SPEED_LIMIT}.",
            }), 400

        if new_limit < MIN_SPEED_LIMIT or new_limit > MAX_SPEED_LIMIT:
            return jsonify({
                "success": False,
                "error": f"Speed limit must be between {MIN_SPEED_LIMIT} and {MAX_SPEED_LIMIT} km/h.",
            }), 400

        database.update_state(speed_limit_kmh=new_limit, db_path=app.config["DB_PATH"])
        payload = _current_payload()
        msg = (
            f"Speed limit set to {new_limit} km/h — OVERSPEED ALERT active!"
            if payload["is_overspeed"]
            else f"Overspeed alert limit updated to {new_limit} km/h."
        )
        return jsonify({"success": True, "message": msg, "state": payload})

    @app.route("/api/history", methods=["GET"])
    def api_get_history():
        status_filter = request.args.get("status", "all").strip().lower()
        if status_filter not in ("all", "granted", "denied"):
            status_filter = "all"

        search = request.args.get("q", "")
        raw_limit = request.args.get("limit", "").strip()
        limit = None
        if raw_limit:
            try:
                parsed_limit = int(raw_limit)
                if parsed_limit > 0:
                    limit = min(parsed_limit, 500)
            except ValueError:
                return jsonify({"success": False, "error": "Invalid 'limit' query parameter."}), 400

        rows = database.get_history(
            status_filter=status_filter,
            search=search,
            limit=limit,
            db_path=app.config["DB_PATH"],
        )
        return jsonify({
            "success": True,
            "count": len(rows),
            "history": rows,
            "stats": database.get_stats(app.config["DB_PATH"]),
        })

    @app.route("/api/history/<int:entry_id>", methods=["DELETE"])
    def api_delete_history_entry(entry_id: int):
        deleted = database.delete_history_entry(entry_id, db_path=app.config["DB_PATH"])
        if not deleted:
            return jsonify({"success": False, "error": f"History record #{entry_id} not found."}), 404
        return jsonify({
            "success": True,
            "message": f"Deleted simulation record #{entry_id}.",
            "state": _current_payload(),
        })

    @app.route("/api/history/export", methods=["GET"])
    def api_export_history_csv():
        rows = database.get_history(db_path=app.config["DB_PATH"])
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow([
            "Test ID",
            "Date & Time",
            "Helmet Status",
            "Permission Result",
            "Outcome",
            "Details / Reason",
        ])
        for row in rows:
            writer.writerow([
                row["id"],
                row["timestamp"],
                row["helmet_status"],
                row["permission_result"],
                "GRANTED" if row["is_granted"] else "DENIED",
                row["reason"],
            ])

        csv_bytes = output.getvalue()
        filename = f"smart_helmet_history_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
        return Response(
            csv_bytes,
            mimetype="text/csv",
            headers={"Content-Disposition": f"attachment; filename={filename}"},
        )

    @app.route("/api/reset", methods=["POST"])
    def api_reset_simulation():
        data = request.get_json(silent=True) or {}
        clear_history = True
        if "clear_history" in data:
            try:
                clear_history = _parse_bool(data["clear_history"], "clear_history")
            except ValueError as exc:
                return jsonify({"success": False, "error": str(exc)}), 400

        deleted_count, _ = database.reset_simulation(
            clear_history=clear_history,
            db_path=app.config["DB_PATH"],
        )
        message = (
            f"Simulation reset complete. Helmet set to OFF and {deleted_count} log(s) cleared."
            if clear_history
            else "Helmet reset to OFF. History records preserved."
        )
        return jsonify({
            "success": True,
            "message": message,
            "deleted_count": deleted_count,
            "state": _current_payload(),
        })

    # ------------------------------------------------------------------
    # Error Handlers
    # ------------------------------------------------------------------
    def _is_api_request() -> bool:
        return request.path.startswith("/api/")

    @app.errorhandler(404)
    def handle_not_found(_error):
        if _is_api_request():
            return jsonify({"success": False, "error": "API endpoint not found."}), 404
        return render_template("error.html", code=404, title="Page Not Found",
                               message="The dashboard page you requested does not exist."), 404

    @app.errorhandler(405)
    def handle_method_not_allowed(_error):
        if _is_api_request():
            return jsonify({"success": False, "error": "HTTP method not allowed for this endpoint."}), 405
        return render_template("error.html", code=405, title="Method Not Allowed",
                               message="That action is not supported on this route."), 405

    @app.errorhandler(500)
    def handle_server_error(_error):
        if _is_api_request():
            return jsonify({"success": False, "error": "Internal server error occurred."}), 500
        return render_template("error.html", code=500, title="Internal Server Error",
                               message="An unexpected error occurred in the simulation backend."), 500

    return app


app = create_app()

if __name__ == "__main__":
    import threading
    import webbrowser

    host = os.environ.get("FLASK_HOST", "127.0.0.1")
    port = int(os.environ.get("FLASK_PORT", "5000"))
    url = f"http://{host}:{port}"
    print("=" * 65)
    print("  SMART HELMET - HELMET DETECTION SYSTEM")
    print("  Software Simulation Only (No Real Vehicle Hardware)")
    print(f"  Dashboard URL: {url}")
    print("=" * 65)

    if getattr(sys, "frozen", False):
        threading.Timer(1.2, lambda: webbrowser.open(url)).start()

    app.run(host=host, port=port, debug=False)
