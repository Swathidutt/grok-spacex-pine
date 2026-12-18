"""Shared fixtures for offline Pine MCP tests."""

from __future__ import annotations

import pytest

from mcp_server.tools import prices


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture(autouse=True)
def _reset_price_state(tmp_path, monkeypatch):
    """Isolate cache + in-memory overrides/search between tests; never hit disk cache."""
    monkeypatch.setattr("mcp_server.config.CACHE_DIR", tmp_path)
    monkeypatch.setattr("mcp_server.tools.prices.config.CACHE_DIR", tmp_path)
    prices._overrides.clear()
    prices._search_cache.clear()
    yield
    prices._overrides.clear()
    prices._search_cache.clear()
