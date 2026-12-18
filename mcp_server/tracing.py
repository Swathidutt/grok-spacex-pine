"""Optional Langfuse tracing for Pine tool calls.

When LANGFUSE_PUBLIC_KEY + LANGFUSE_SECRET_KEY are set, every wrapped tool call
becomes a live `tool` observation (flushed immediately so the demo UI updates).
Without keys, wrappers are no-ops — tools keep working offline / in tests.
"""

from __future__ import annotations

import functools
import inspect
import logging
import os
from typing import Any, Awaitable, Callable, TypeVar

log = logging.getLogger("pine.tracing")

F = TypeVar("F", bound=Callable[..., Any])

_client: Any | None = None
_tried = False


def get_langfuse():
    """Singleton Langfuse client, or None if keys are missing / init failed."""
    global _client, _tried
    if _tried:
        return _client
    _tried = True
    if not (os.getenv("LANGFUSE_PUBLIC_KEY") and os.getenv("LANGFUSE_SECRET_KEY")):
        return None
    host = os.getenv("LANGFUSE_HOST", "").split("#", 1)[0].strip()
    if host:
        os.environ.setdefault("LANGFUSE_BASE_URL", host)
    try:
        from langfuse import get_client

        _client = get_client()
        return _client
    except Exception as exc:  # noqa: BLE001 - tracing must never block tools
        log.warning("Langfuse disabled: %s", exc)
        _client = None
        return None


def reset_langfuse_for_tests() -> None:
    """Drop the cached client so tests can toggle keys."""
    global _client, _tried
    _client = None
    _tried = False


def _session_id() -> str | None:
    try:
        from monitor import incident as incident_state

        active = incident_state.get()
        if active and active.get("incident_id"):
            return str(active["incident_id"])
    except Exception:  # noqa: BLE001
        pass
    return None


def _safe_payload(value: Any, *, limit: int = 4000) -> Any:
    """Keep Langfuse payloads small; never raise on weird types."""
    try:
        import json

        raw = json.dumps(value, default=str)
        if len(raw) <= limit:
            return value
        return {"truncated": raw[:limit], "bytes": len(raw)}
    except Exception:  # noqa: BLE001
        return {"repr": repr(value)[:limit]}


def tool_input(args: tuple[Any, ...], kwargs: dict[str, Any]) -> Any:
    if args and kwargs:
        return _safe_payload({"args": args, "kwargs": kwargs})
    if args:
        return _safe_payload(args[0] if len(args) == 1 else args)
    return _safe_payload(kwargs)


def _flush(lf: Any) -> None:
    try:
        lf.flush()
    except Exception as exc:  # noqa: BLE001
        log.warning("Langfuse flush failed: %s", exc)


def _score_verdict(lf: Any, result: Any) -> None:
    if not (isinstance(result, dict) and result.get("verdict")):
        return
    try:
        reasons = result.get("reasons") or []
        comment = "; ".join(str(r) for r in reasons)[:500]
        lf.score_current_trace(
            name="verdict",
            value=str(result["verdict"]),
            data_type="CATEGORICAL",
            comment=comment or None,
        )
    except Exception as exc:  # noqa: BLE001
        log.warning("Langfuse verdict score failed: %s", exc)


async def trace_tool_call(
    name: str,
    run: Callable[[], Awaitable[Any]],
    *,
    input: Any | None = None,
    source: str = "pine",
) -> Any:
    """Run an async tool body inside a Langfuse tool observation (or bare if disabled)."""
    lf = get_langfuse()
    if lf is None:
        return await run()

    try:
        from langfuse import propagate_attributes

        from mcp_server import config
    except Exception as exc:  # noqa: BLE001
        log.warning("Langfuse import failed (%s); running without trace", exc)
        return await run()

    tool_input = _safe_payload(input) if input is not None else None
    session = _session_id()
    tags = ["pine", "tool", getattr(config, "DEMO_MODE", "live"), source]
    attrs: dict[str, Any] = {
        "tags": tags,
        "trace_name": name,
        "metadata": {"source": source, "tool": name},
    }
    if session:
        attrs["session_id"] = session

    try:
        observation_cm = lf.start_as_current_observation(
            as_type="tool",
            name=name,
            input=tool_input,
            metadata={"source": source},
        )
    except Exception as exc:  # noqa: BLE001
        log.warning("Langfuse open failed (%s); running without trace", exc)
        return await run()

    try:
        with observation_cm as obs:
            with propagate_attributes(**attrs):
                try:
                    result = await run()
                except Exception as exc:
                    try:
                        obs.update(
                            level="ERROR",
                            status_message=f"{type(exc).__name__}: {exc}",
                            output={"ok": False, "error": type(exc).__name__},
                        )
                    except Exception:  # noqa: BLE001
                        pass
                    raise
                try:
                    obs.update(output=_safe_payload(result))
                    if name == "risk_verdict":
                        _score_verdict(lf, result)
                except Exception as upd_exc:  # noqa: BLE001
                    log.warning("Langfuse update failed: %s", upd_exc)
                return result
    finally:
        _flush(lf)


def traced_tool(fn: F) -> F:
    """Decorator / wrapper: async tool → Langfuse `tool` observation per call."""

    if not inspect.iscoroutinefunction(fn):
        raise TypeError(f"traced_tool expects an async function, got {fn!r}")

    @functools.wraps(fn)
    async def wrapper(*args: Any, **kwargs: Any) -> Any:
        return await trace_tool_call(
            fn.__name__,
            lambda: fn(*args, **kwargs),
            input=tool_input(args, kwargs),
            source="mcp",
        )

    return wrapper  # type: ignore[return-value]
