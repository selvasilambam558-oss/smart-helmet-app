"""
database.py
-----------
SQLite database layer for the Smart Helmet - Helmet Detection System.

Stores:
1. `system_state`       - Single-row table holding current helmet, engine, and speed states.
2. `simulation_history` - Log of every bike start request with timestamp and outcome.
"""

import os
import sqlite3
from datetime import datetime
from typing import Dict, List, Optional, Tuple

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
INSTANCE_DIR = os.path.join(BASE_DIR, "instance")
DEFAULT_DB_PATH = os.path.join(INSTANCE_DIR, "smart_helmet.db")


def get_connection(db_path: Optional[str] = None) -> sqlite3.Connection:
    """Open a SQLite connection with dictionary-like row access."""
    target_path = db_path or DEFAULT_DB_PATH
    os.makedirs(os.path.dirname(target_path), exist_ok=True)
    conn = sqlite3.connect(target_path)
    conn.row_factory = sqlite3.Row
    return conn


def _table_columns(conn: sqlite3.Connection, table_name: str) -> set:
    return {row["name"] for row in conn.execute(f"PRAGMA table_info({table_name})").fetchall()}


def init_db(db_path: Optional[str] = None) -> None:
    """Create database tables, migrate older schemas cleanly, and seed row id=1."""
    conn = get_connection(db_path)
    try:
        cursor = conn.cursor()

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS system_state (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                helmet_detected INTEGER NOT NULL DEFAULT 0,
                engine_running INTEGER NOT NULL DEFAULT 0,
                speed_kmh INTEGER NOT NULL DEFAULT 0,
                max_speed_kmh INTEGER NOT NULL DEFAULT 0,
                speed_limit_kmh INTEGER NOT NULL DEFAULT 80,
                auto_start_enabled INTEGER NOT NULL DEFAULT 1,
                updated_at TEXT NOT NULL
            )
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS simulation_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL,
                helmet_status TEXT NOT NULL,
                permission_result TEXT NOT NULL,
                is_granted INTEGER NOT NULL,
                reason TEXT NOT NULL
            )
        """)

        # Ensure speed & auto-start columns exist on older DBs
        state_cols = _table_columns(conn, "system_state")
        if "speed_kmh" not in state_cols:
            cursor.execute("ALTER TABLE system_state ADD COLUMN speed_kmh INTEGER NOT NULL DEFAULT 0")
        if "max_speed_kmh" not in state_cols:
            cursor.execute("ALTER TABLE system_state ADD COLUMN max_speed_kmh INTEGER NOT NULL DEFAULT 0")
        if "speed_limit_kmh" not in state_cols:
            cursor.execute("ALTER TABLE system_state ADD COLUMN speed_limit_kmh INTEGER NOT NULL DEFAULT 80")
        if "auto_start_enabled" not in state_cols:
            cursor.execute("ALTER TABLE system_state ADD COLUMN auto_start_enabled INTEGER NOT NULL DEFAULT 1")

        # Clean migration: drop legacy strap_locked column from system_state if present
        state_cols = _table_columns(conn, "system_state")
        if "strap_locked" in state_cols:
            cursor.execute("""
                CREATE TABLE system_state_new (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    helmet_detected INTEGER NOT NULL DEFAULT 0,
                    engine_running INTEGER NOT NULL DEFAULT 0,
                    speed_kmh INTEGER NOT NULL DEFAULT 0,
                    max_speed_kmh INTEGER NOT NULL DEFAULT 0,
                    speed_limit_kmh INTEGER NOT NULL DEFAULT 80,
                    auto_start_enabled INTEGER NOT NULL DEFAULT 1,
                    updated_at TEXT NOT NULL
                )
            """)
            cursor.execute("""
                INSERT INTO system_state_new
                    (id, helmet_detected, engine_running, speed_kmh, max_speed_kmh, speed_limit_kmh, auto_start_enabled, updated_at)
                SELECT id, helmet_detected, engine_running, speed_kmh, max_speed_kmh, speed_limit_kmh, auto_start_enabled, updated_at
                FROM system_state
            """)
            cursor.execute("DROP TABLE system_state")
            cursor.execute("ALTER TABLE system_state_new RENAME TO system_state")

        # Clean migration: drop legacy strap_status column from simulation_history if present
        hist_cols = _table_columns(conn, "simulation_history")
        if "strap_status" in hist_cols:
            cursor.execute("""
                CREATE TABLE simulation_history_new (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    helmet_status TEXT NOT NULL,
                    permission_result TEXT NOT NULL,
                    is_granted INTEGER NOT NULL,
                    reason TEXT NOT NULL
                )
            """)
            cursor.execute("""
                INSERT INTO simulation_history_new (id, timestamp, helmet_status, permission_result, is_granted, reason)
                SELECT id, timestamp, helmet_status, permission_result, is_granted, reason
                FROM simulation_history
            """)
            cursor.execute("DROP TABLE simulation_history")
            cursor.execute("ALTER TABLE simulation_history_new RENAME TO simulation_history")

        # Seed singleton state row if missing
        now_str = _current_timestamp()
        cursor.execute("""
            INSERT OR IGNORE INTO system_state
                (id, helmet_detected, engine_running, speed_kmh, max_speed_kmh, speed_limit_kmh, auto_start_enabled, updated_at)
            VALUES (1, 0, 0, 0, 0, 80, 1, ?)
        """, (now_str,))

        conn.commit()
    finally:
        conn.close()


def _current_timestamp() -> str:
    """Return a clean human-readable local timestamp string."""
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def get_state(db_path: Optional[str] = None) -> Dict[str, object]:
    """Fetch the current helmet, simulated engine, speed, limit, and IR auto-start state."""
    conn = get_connection(db_path)
    try:
        row = conn.execute(
            "SELECT helmet_detected, engine_running, speed_kmh, max_speed_kmh, "
            "speed_limit_kmh, auto_start_enabled, updated_at "
            "FROM system_state WHERE id = 1"
        ).fetchone()
        if row is None:
            init_db(db_path)
            return {
                "helmet_detected": False,
                "engine_running": False,
                "speed_kmh": 0,
                "max_speed_kmh": 0,
                "speed_limit_kmh": 80,
                "auto_start_enabled": True,
                "updated_at": _current_timestamp(),
            }
        return {
            "helmet_detected": bool(row["helmet_detected"]),
            "engine_running": bool(row["engine_running"]),
            "speed_kmh": int(row["speed_kmh"]),
            "max_speed_kmh": int(row["max_speed_kmh"]),
            "speed_limit_kmh": int(row["speed_limit_kmh"]),
            "auto_start_enabled": bool(row["auto_start_enabled"]),
            "updated_at": row["updated_at"],
        }
    finally:
        conn.close()


def update_state(
    helmet_detected: Optional[bool] = None,
    engine_running: Optional[bool] = None,
    speed_kmh: Optional[int] = None,
    max_speed_kmh: Optional[int] = None,
    speed_limit_kmh: Optional[int] = None,
    auto_start_enabled: Optional[bool] = None,
    db_path: Optional[str] = None,
) -> Dict[str, object]:
    """
    Update one or more fields in `system_state`.
    Automatically stops the simulated engine and resets speed to 0 if Helmet turns OFF.
    """
    current = get_state(db_path)
    new_helmet = bool(current["helmet_detected"]) if helmet_detected is None else bool(helmet_detected)
    new_engine = bool(current["engine_running"]) if engine_running is None else bool(engine_running)
    new_speed = int(current["speed_kmh"]) if speed_kmh is None else max(0, min(120, int(speed_kmh)))
    new_max_speed = (
        int(current["max_speed_kmh"])
        if max_speed_kmh is None
        else max(0, min(120, int(max_speed_kmh)))
    )
    new_limit = (
        int(current["speed_limit_kmh"])
        if speed_limit_kmh is None
        else max(20, min(120, int(speed_limit_kmh)))
    )
    new_auto_start = (
        bool(current["auto_start_enabled"])
        if auto_start_enabled is None
        else bool(auto_start_enabled)
    )

    # Safety interlock: stop engine & drop speed to 0 immediately when helmet is removed
    if not new_helmet:
        new_engine = False
        new_speed = 0

    if not new_engine:
        new_speed = 0

    if new_speed > new_max_speed:
        new_max_speed = new_speed

    updated_at = _current_timestamp()

    conn = get_connection(db_path)
    try:
        conn.execute(
            """
            UPDATE system_state
            SET helmet_detected = ?, engine_running = ?,
                speed_kmh = ?, max_speed_kmh = ?, speed_limit_kmh = ?,
                auto_start_enabled = ?, updated_at = ?
            WHERE id = 1
            """,
            (int(new_helmet), int(new_engine), new_speed, new_max_speed, new_limit, int(new_auto_start), updated_at),
        )
        conn.commit()
    finally:
        conn.close()

    return {
        "helmet_detected": new_helmet,
        "engine_running": new_engine,
        "speed_kmh": new_speed,
        "max_speed_kmh": new_max_speed,
        "speed_limit_kmh": new_limit,
        "auto_start_enabled": new_auto_start,
        "updated_at": updated_at,
    }


def add_history_entry(
    helmet_status: str,
    permission_result: str,
    is_granted: bool,
    reason: str,
    db_path: Optional[str] = None,
) -> Dict[str, object]:
    """Insert a new start simulation test record and return it."""
    timestamp = _current_timestamp()
    conn = get_connection(db_path)
    try:
        cursor = conn.execute(
            """
            INSERT INTO simulation_history
                (timestamp, helmet_status, permission_result, is_granted, reason)
            VALUES (?, ?, ?, ?, ?)
            """,
            (timestamp, helmet_status, permission_result, int(bool(is_granted)), reason),
        )
        entry_id = cursor.lastrowid
        conn.commit()
        return {
            "id": entry_id,
            "timestamp": timestamp,
            "helmet_status": helmet_status,
            "permission_result": permission_result,
            "is_granted": bool(is_granted),
            "reason": reason,
        }
    finally:
        conn.close()


def get_history(
    status_filter: str = "all",
    search: str = "",
    limit: Optional[int] = None,
    db_path: Optional[str] = None,
) -> List[Dict[str, object]]:
    """Return simulation history rows, newest first, with optional filtering."""
    query = (
        "SELECT id, timestamp, helmet_status, permission_result, is_granted, reason "
        "FROM simulation_history WHERE 1=1"
    )
    params: List[object] = []

    if status_filter == "granted":
        query += " AND is_granted = 1"
    elif status_filter == "denied":
        query += " AND is_granted = 0"

    clean_search = search.strip()
    if clean_search:
        like_term = f"%{clean_search}%"
        query += " AND (timestamp LIKE ? OR helmet_status LIKE ? OR reason LIKE ?)"
        params.extend([like_term, like_term, like_term])

    query += " ORDER BY id DESC"

    if limit is not None and limit > 0:
        query += " LIMIT ?"
        params.append(int(limit))

    conn = get_connection(db_path)
    try:
        rows = conn.execute(query, params).fetchall()
        return [
            {
                "id": row["id"],
                "timestamp": row["timestamp"],
                "helmet_status": row["helmet_status"],
                "permission_result": row["permission_result"],
                "is_granted": bool(row["is_granted"]),
                "reason": row["reason"],
            }
            for row in rows
        ]
    finally:
        conn.close()


def get_stats(db_path: Optional[str] = None) -> Dict[str, object]:
    """Calculate total, granted, denied counts and approval percentage."""
    conn = get_connection(db_path)
    try:
        row = conn.execute(
            """
            SELECT
                COUNT(*) AS total,
                COALESCE(SUM(CASE WHEN is_granted = 1 THEN 1 ELSE 0 END), 0) AS granted,
                COALESCE(SUM(CASE WHEN is_granted = 0 THEN 1 ELSE 0 END), 0) AS denied
            FROM simulation_history
            """
        ).fetchone()
        total = int(row["total"])
        granted = int(row["granted"])
        denied = int(row["denied"])
        approval_rate = round((granted / total) * 100, 1) if total > 0 else 0.0

        last_row = conn.execute(
            "SELECT timestamp, permission_result, is_granted FROM simulation_history ORDER BY id DESC LIMIT 1"
        ).fetchone()
        last_test = None
        if last_row is not None:
            last_test = {
                "timestamp": last_row["timestamp"],
                "permission_result": last_row["permission_result"],
                "is_granted": bool(last_row["is_granted"]),
            }

        return {
            "total_tests": total,
            "granted_count": granted,
            "denied_count": denied,
            "approval_rate": approval_rate,
            "last_test": last_test,
        }
    finally:
        conn.close()


def delete_history_entry(entry_id: int, db_path: Optional[str] = None) -> bool:
    """Delete a single history row by ID. Returns True if a row was removed."""
    conn = get_connection(db_path)
    try:
        cursor = conn.execute("DELETE FROM simulation_history WHERE id = ?", (int(entry_id),))
        conn.commit()
        return cursor.rowcount > 0
    finally:
        conn.close()


def reset_simulation(clear_history: bool = True, db_path: Optional[str] = None) -> Tuple[int, Dict[str, object]]:
    """
    Reset helmet sensor, engine, and speed to safe OFF state.
    When `clear_history` is True, also clears all saved simulation logs.
    """
    deleted_count = 0
    conn = get_connection(db_path)
    try:
        if clear_history:
            cursor = conn.execute("DELETE FROM simulation_history")
            deleted_count = cursor.rowcount
            conn.execute("DELETE FROM sqlite_sequence WHERE name = 'simulation_history'")
        now_str = _current_timestamp()
        conn.execute(
            """
            UPDATE system_state
            SET helmet_detected = 0, engine_running = 0,
                speed_kmh = 0, max_speed_kmh = 0, speed_limit_kmh = 80,
                auto_start_enabled = 1, updated_at = ?
            WHERE id = 1
            """,
            (now_str,),
        )
        conn.commit()
    finally:
        conn.close()

    return deleted_count, get_state(db_path)
