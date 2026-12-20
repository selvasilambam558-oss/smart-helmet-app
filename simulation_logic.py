"""
simulation_logic.py
-------------------
Pure Python safety logic for the Smart Helmet - Helmet Detection System.

This module implements a helmet-only safety permission rule strictly for software
simulation. It does NOT connect to, signal, or control any real motorcycle hardware.
"""

from dataclasses import dataclass
from typing import Dict, Any

MAX_SIMULATED_SPEED = 120
DEFAULT_SPEED_LIMIT = 80
MIN_SPEED_LIMIT = 20
MAX_SPEED_LIMIT = 120
OVERSPEED_THRESHOLD = DEFAULT_SPEED_LIMIT


@dataclass(frozen=True)
class PermissionResult:
    """Represents the evaluated safety permission state."""
    helmet_detected: bool
    permission_granted: bool
    helmet_status_text: str
    permission_status_text: str
    start_message: str
    reason: str
    failed_conditions: list


def evaluate_permission(helmet_detected: bool) -> PermissionResult:
    """
    Evaluate bike start permission using Helmet detection status.

    Truth Table:
        Helmet ON  (True)  -> PERMISSION GRANTED
        Helmet OFF (False) -> PERMISSION DENIED
    """
    helmet_on = bool(helmet_detected)
    helmet_text = "DETECTED" if helmet_on else "NOT DETECTED"

    failed_conditions = []
    if not helmet_on:
        failed_conditions.append("Helmet is not detected (OFF)")

    if helmet_on:
        permission_text = "PERMISSION GRANTED"
        start_message = "START PERMISSION GRANTED"
        reason = "Safety check passed: Helmet detected (ON)."
    else:
        permission_text = "PERMISSION DENIED"
        start_message = "START PERMISSION DENIED"
        reason = "Safety interlock active: Helmet is not detected (OFF)."

    return PermissionResult(
        helmet_detected=helmet_on,
        permission_granted=helmet_on,
        helmet_status_text=helmet_text,
        permission_status_text=permission_text,
        start_message=start_message,
        reason=reason,
        failed_conditions=failed_conditions,
    )


def get_truth_table() -> list:
    """Return both logical helmet states for display in the UI."""
    rows = []
    for helmet_on in (True, False):
        res = evaluate_permission(helmet_on)
        rows.append({
            "helmet_detected": res.helmet_detected,
            "helmet_label": "ON" if res.helmet_detected else "OFF",
            "helmet_status": res.helmet_status_text,
            "permission_granted": res.permission_granted,
            "permission_status": res.permission_status_text,
            "reason": res.reason,
        })
    return rows


def calculate_bike_telemetry(
    engine_running: bool,
    speed_kmh: int,
    speed_limit_kmh: int = DEFAULT_SPEED_LIMIT,
) -> Dict[str, Any]:
    """
    Compute realistic simulated gear, RPM, and safety zone from speed and custom limit.
    All values are strictly software-simulated for college demo purposes.
    """
    limit = max(MIN_SPEED_LIMIT, min(MAX_SPEED_LIMIT, int(speed_limit_kmh)))
    running = bool(engine_running)
    if not running:
        return {
            "speed_kmh": 0,
            "gear": "N",
            "rpm": 0,
            "speed_zone": "OFF",
            "speed_zone_label": "ENGINE STANDBY",
            "is_overspeed": False,
            "overspeed_limit": limit,
        }

    clamped = max(0, min(MAX_SIMULATED_SPEED, int(round(speed_kmh))))
    caution_start = max(10, int(round(limit * 0.8)))

    if clamped == 0:
        gear = "N"
        rpm = 1250
        zone = "IDLE"
        zone_label = "IDLE • READY"
    elif clamped <= 20:
        gear = "1"
        rpm = 1800 + int((clamped / 20) * 2600)
        zone = "SAFE"
        zone_label = "SAFE SPEED"
    elif clamped <= 40:
        gear = "2"
        rpm = 2600 + int(((clamped - 20) / 20) * 2800)
        zone = "SAFE"
        zone_label = "SAFE SPEED"
    elif clamped <= 65:
        gear = "3"
        rpm = 3200 + int(((clamped - 40) / 25) * 3200)
        zone = "SAFE"
        zone_label = "CRUISE SAFE"
    elif clamped <= 95:
        gear = "4"
        rpm = 4200 + int(((clamped - 65) / 30) * 4100)
        zone = "SAFE"
        zone_label = "HIGHWAY CRUISE"
    else:
        gear = "5"
        rpm = 6800 + int(((clamped - 95) / 25) * 3600)
        zone = "SAFE"
        zone_label = "HIGH SPEED"

    # Override safety zone dynamically based on user's chosen speed limit
    is_overspeed = clamped > limit
    if clamped > 0:
        if is_overspeed:
            zone = "OVERSPEED"
            zone_label = f"OVERSPEED (> {limit} km/h)"
        elif clamped >= caution_start:
            zone = "MODERATE"
            zone_label = f"CAUTION • NEAR {limit} km/h"
        else:
            zone = "SAFE"
            zone_label = f"SAFE (LIMIT {limit})"

    return {
        "speed_kmh": clamped,
        "gear": gear,
        "rpm": rpm,
        "speed_zone": zone,
        "speed_zone_label": zone_label,
        "is_overspeed": is_overspeed,
        "overspeed_limit": limit,
    }


def build_state_payload(
    helmet_detected: bool,
    engine_running: bool,
    stats: Dict[str, Any],
    speed_kmh: int = 0,
    max_speed_kmh: int = 0,
    speed_limit_kmh: int = DEFAULT_SPEED_LIMIT,
    auto_start_enabled: bool = True,
) -> Dict[str, Any]:
    """Build a complete JSON-serializable state snapshot for the frontend."""
    result = evaluate_permission(helmet_detected)
    safe_engine_running = bool(engine_running) and result.permission_granted
    limit = max(MIN_SPEED_LIMIT, min(MAX_SPEED_LIMIT, int(speed_limit_kmh)))
    telemetry = calculate_bike_telemetry(safe_engine_running, speed_kmh, limit)

    return {
        "helmet_detected": result.helmet_detected,
        "helmet_status": result.helmet_status_text,
        "permission_granted": result.permission_granted,
        "permission_status": result.permission_status_text,
        "start_message": result.start_message,
        "reason": result.reason,
        "failed_conditions": result.failed_conditions,
        "engine_running": safe_engine_running,
        "auto_start_enabled": bool(auto_start_enabled),
        "speed_kmh": telemetry["speed_kmh"],
        "max_speed_kmh": max(0, int(max_speed_kmh)),
        "gear": telemetry["gear"],
        "rpm": telemetry["rpm"],
        "speed_zone": telemetry["speed_zone"],
        "speed_zone_label": telemetry["speed_zone_label"],
        "is_overspeed": telemetry["is_overspeed"],
        "overspeed_limit": limit,
        "speed_limit_kmh": limit,
        "max_speed_limit": MAX_SIMULATED_SPEED,
        "stats": stats,
        "simulation_notice": "Software simulation only — no real vehicle hardware connected.",
    }
