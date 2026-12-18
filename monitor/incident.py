"""Active-incident state shared between the monitor and other processes (agent, tracing).

Stored as JSON in .pine_state/active_incident.json at the repo root, so the LiveKit
agent and the MCP server can read which incident is live (e.g. for the Langfuse session id).
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

STATE_DIR = Path(__file__).resolve().parent.parent / ".pine_state"


def _path() -> Path:
    return STATE_DIR / "active_incident.json"


def create(event: dict[str, Any], reading: dict[str, Any]) -> dict[str, Any]:
    incident = {
        "incident_id": f"incident-{event['asset'].lower()}-{event['event'].lower()}-{time.strftime('%H%M%S')}",
        "event": event["event"],
        "asset": event["asset"],
        "price": event["price"],
        "change_24h_pct": event["change_24h_pct"],
        "reasons": event["reasons"],
        "source": reading.get("source"),
        "note": reading.get("note"),
        "detected_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
    }
    STATE_DIR.mkdir(exist_ok=True)
    _path().write_text(json.dumps(incident, indent=2))
    return incident


def get() -> dict[str, Any] | None:
    try:
        return json.loads(_path().read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return None


def clear() -> None:
    _path().unlink(missing_ok=True)
