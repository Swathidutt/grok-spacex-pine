"""Demo scenario harness — the five golden paths judges should see."""

from __future__ import annotations

from typing import Any


def __getattr__(name: str) -> Any:
    if name in {"SCENARIOS", "run_all", "run_scenario"}:
        from mcp_server.scenarios import harness

        return getattr(harness, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


__all__ = ["SCENARIOS", "run_all", "run_scenario"]
