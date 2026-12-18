"""Task 22: Langfuse tool tracing — no-op without keys; spans + flush when enabled."""

from __future__ import annotations

import asyncio
from contextlib import contextmanager
from typing import Any, Iterator
from unittest.mock import MagicMock

import pytest

from mcp_server import tracing


def run(coro):
    return asyncio.run(coro)


@pytest.fixture(autouse=True)
def _fresh_client(monkeypatch):
    monkeypatch.delenv("LANGFUSE_PUBLIC_KEY", raising=False)
    monkeypatch.delenv("LANGFUSE_SECRET_KEY", raising=False)
    tracing.reset_langfuse_for_tests()
    yield
    tracing.reset_langfuse_for_tests()


def test_noop_without_keys():
    calls: list[str] = []

    async def body() -> dict[str, Any]:
        calls.append("ran")
        return {"ok": True}

    assert run(tracing.trace_tool_call("get_price", body, input={"asset": "ETH"})) == {"ok": True}
    assert calls == ["ran"]


def test_traced_tool_preserves_name_and_doc():
    @tracing.traced_tool
    async def check_domain(url: str) -> dict[str, Any]:
        """Look up a website."""
        return {"ok": True, "url": url}

    assert check_domain.__name__ == "check_domain"
    assert "website" in (check_domain.__doc__ or "")
    assert run(check_domain("https://example.com"))["url"] == "https://example.com"


def _patch_langfuse(monkeypatch, lf: MagicMock) -> MagicMock:
    """Install a fake client + no-op propagate_attributes; return the observation mock."""
    obs = MagicMock()
    obs.__enter__ = MagicMock(return_value=obs)
    obs.__exit__ = MagicMock(return_value=False)
    lf.start_as_current_observation.return_value = obs
    lf.flush = MagicMock()
    lf.score_current_trace = MagicMock()

    monkeypatch.setattr(tracing, "get_langfuse", lambda: lf)

    @contextmanager
    def fake_propagate(**_kwargs: Any) -> Iterator[None]:
        yield None

    import langfuse

    monkeypatch.setattr(langfuse, "propagate_attributes", fake_propagate)
    return obs


def test_span_created_and_flushed(monkeypatch):
    lf = MagicMock()
    obs = _patch_langfuse(monkeypatch, lf)

    async def body() -> dict[str, Any]:
        return {"ok": True, "verdict": "DANGER", "reasons": ["PHISHING_SITE: listed"]}

    out = run(
        tracing.trace_tool_call(
            "risk_verdict",
            body,
            input={"url": "evil.example"},
            source="agent",
        )
    )
    assert out["verdict"] == "DANGER"
    lf.start_as_current_observation.assert_called_once()
    kwargs = lf.start_as_current_observation.call_args.kwargs
    assert kwargs["as_type"] == "tool"
    assert kwargs["name"] == "risk_verdict"
    obs.update.assert_called()
    lf.score_current_trace.assert_called_once()
    assert lf.score_current_trace.call_args.kwargs["value"] == "DANGER"
    lf.flush.assert_called()


def test_tool_error_still_raised_after_trace(monkeypatch):
    lf = MagicMock()
    obs = _patch_langfuse(monkeypatch, lf)

    async def boom() -> dict[str, Any]:
        raise RuntimeError("api down")

    with pytest.raises(RuntimeError, match="api down"):
        run(tracing.trace_tool_call("get_price", boom))
    obs.update.assert_called()
    assert obs.update.call_args.kwargs.get("level") == "ERROR"
    lf.flush.assert_called()


def test_langfuse_open_failure_still_runs_tool(monkeypatch):
    lf = MagicMock()
    lf.start_as_current_observation.side_effect = RuntimeError("otel broken")
    lf.flush = MagicMock()
    monkeypatch.setattr(tracing, "get_langfuse", lambda: lf)

    async def body() -> dict[str, Any]:
        return {"ok": True, "fallback": True}

    assert run(tracing.trace_tool_call("get_price", body)) == {"ok": True, "fallback": True}
