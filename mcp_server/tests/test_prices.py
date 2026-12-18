"""Offline unit tests for mcp_server.tools.prices."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from unittest.mock import AsyncMock

import httpx
import pytest

from mcp_server.tools import prices

TS = 1_710_000_000  # fixed unix timestamp for deterministic as_of


def _live_row(
    price: float = 2500.0,
    change: float = 1.5,
    mcap: float = 3.0e11,
    vol: float = 1.5e10,
    ts: int = TS,
) -> dict[str, Any]:
    return {
        "usd": price,
        "usd_24h_change": change,
        "usd_market_cap": mcap,
        "usd_24h_vol": vol,
        "last_updated_at": ts,
    }


def _make_get_json(calls: list[tuple[str, dict[str, Any]]] | None = None):
    """Route fake CoinGecko responses by path; append (path, params) to calls."""

    log = calls if calls is not None else []

    async def fake(path: str, params: dict[str, Any]) -> Any:
        log.append((path, dict(params)))
        if path == "/search":
            q = (params.get("query") or "").lower()
            return {
                "coins": [
                    {"id": "some-other", "symbol": "zzz", "name": "Other"},
                    {"id": f"{q}-id", "symbol": q, "name": f"{q.title()} Coin"},
                ]
            }
        if path == "/simple/price":
            cg_id = params["ids"]
            return {cg_id: _live_row()}
        if path.startswith("/simple/token_price/"):
            addr = params["contract_addresses"]
            return {addr: _live_row(price=1.23, change=-0.5, mcap=1e9, vol=1e7)}
        if path.startswith("/coins/") and path.endswith("/history"):
            return {
                "name": "Ethereum",
                "market_data": {
                    "current_price": {"usd": 2100.0},
                    "market_cap": {"usd": 2.5e11},
                    "total_volume": {"usd": 1.2e10},
                },
            }
        raise AssertionError(f"unexpected path: {path}")

    return fake


@pytest.mark.anyio
@pytest.mark.parametrize(
    "asset, expected_id, expected_symbol, expected_name",
    [
        ("ETH", "ethereum", "ETH", "Ethereum"),
        ("eth", "ethereum", "ETH", "Ethereum"),
        ("ethereum", "ethereum", "ETH", "Ethereum"),
        ("usd-coin", "usd-coin", "USDC", "USD Coin"),
        ("USDC", "usd-coin", "USDC", "USD Coin"),
    ],
)
async def test_resolve_known_assets(monkeypatch, asset, expected_id, expected_symbol, expected_name):
    calls: list = []
    monkeypatch.setattr(prices, "_get_json", _make_get_json(calls))
    cg_id, symbol, name = await prices._resolve(asset)
    assert (cg_id, symbol, name) == (expected_id, expected_symbol, expected_name)
    assert calls == []  # known maps do not hit the network


@pytest.mark.anyio
async def test_resolve_unknown_via_search(monkeypatch):
    calls: list = []
    monkeypatch.setattr(prices, "_get_json", _make_get_json(calls))
    cg_id, symbol, name = await prices._resolve("xyzcoin")
    assert cg_id == "xyzcoin-id"
    assert symbol == "XYZCOIN"
    assert name == "Xyzcoin Coin"
    assert calls == [("/search", {"query": "xyzcoin"})]


@pytest.mark.anyio
async def test_live_current_price_shape_and_cache(monkeypatch, tmp_path):
    monkeypatch.setattr("mcp_server.tools.prices.config.DEMO_MODE", "live")
    monkeypatch.setattr(prices, "_get_json", _make_get_json())

    result = await prices.get_price("ETH")

    assert result["ok"] is True
    assert result["price"] == 2500.0
    assert result["change_24h_pct"] == 1.5
    assert result["market_cap"] == 3.0e11
    assert result["volume_24h"] == 1.5e10
    assert result["as_of"] == datetime.fromtimestamp(TS, tz=timezone.utc).isoformat()
    assert result["source"] == "coingecko-live"
    assert result["stale"] is False
    assert result["asset"] == "ETH"
    assert result["coingecko_id"] == "ethereum"
    assert result["name"] == "Ethereum"

    cache_file = tmp_path / "prices" / "current_ethereum_usd.json"
    assert cache_file.exists()
    cached = __import__("json").loads(cache_file.read_text())
    assert cached["price"] == 2500.0
    assert "fetched_at" in cached


@pytest.mark.anyio
async def test_live_failure_falls_back_to_cache(monkeypatch, tmp_path):
    monkeypatch.setattr("mcp_server.tools.prices.config.DEMO_MODE", "live")

    # Seed cache as a prior successful live response would.
    prices._write_cache(
        "current_ethereum_usd",
        {
            "asset": "ETH",
            "coingecko_id": "ethereum",
            "name": "Ethereum",
            "vs_currency": "usd",
            "price": 2400.0,
            "change_24h_pct": 0.1,
            "market_cap": 2.9e11,
            "volume_24h": 1.0e10,
            "as_of": "2024-01-01T00:00:00+00:00",
            "fetched_at": "2024-01-01T00:00:00+00:00",
        },
    )

    async def boom(path: str, params: dict[str, Any]) -> Any:
        raise prices.PriceError("CoinGecko rate limit hit (HTTP 429)")

    monkeypatch.setattr(prices, "_get_json", boom)
    result = await prices.get_price("ETH")
    assert result["ok"] is True
    assert result["source"] == "cache"
    assert result["stale"] is True
    assert result["price"] == 2400.0
    assert "warning" in result
    assert "429" in result["warning"]


@pytest.mark.anyio
async def test_live_failure_connect_error_with_cache(monkeypatch):
    monkeypatch.setattr("mcp_server.tools.prices.config.DEMO_MODE", "live")
    prices._write_cache(
        "current_ethereum_usd",
        {
            "asset": "ETH",
            "coingecko_id": "ethereum",
            "name": "Ethereum",
            "vs_currency": "usd",
            "price": 2400.0,
            "change_24h_pct": None,
            "market_cap": None,
            "volume_24h": None,
            "as_of": None,
            "fetched_at": "2024-01-01T00:00:00+00:00",
        },
    )

    async def boom(path: str, params: dict[str, Any]) -> Any:
        raise httpx.ConnectError("connection refused")

    monkeypatch.setattr(prices, "_get_json", boom)
    result = await prices.get_price("ETH")
    assert result["ok"] is True
    assert result["source"] == "cache"
    assert result["stale"] is True
    assert "ConnectError" in result["warning"]


@pytest.mark.anyio
async def test_live_failure_without_cache(monkeypatch):
    monkeypatch.setattr("mcp_server.tools.prices.config.DEMO_MODE", "live")

    async def boom(path: str, params: dict[str, Any]) -> Any:
        raise prices.PriceError("down")

    monkeypatch.setattr(prices, "_get_json", boom)
    result = await prices.get_price("ETH")
    assert result["ok"] is False
    assert result["error"] == "down"
    assert "source" not in result


@pytest.mark.anyio
async def test_replay_mode_uses_cache_without_network(monkeypatch):
    monkeypatch.setattr("mcp_server.tools.prices.config.DEMO_MODE", "replay")
    prices._write_cache(
        "current_ethereum_usd",
        {
            "asset": "ETH",
            "coingecko_id": "ethereum",
            "name": "Ethereum",
            "vs_currency": "usd",
            "price": 2600.0,
            "change_24h_pct": 2.0,
            "market_cap": 3.1e11,
            "volume_24h": 1.1e10,
            "as_of": "2024-06-01T00:00:00+00:00",
            "fetched_at": "2024-06-01T00:00:00+00:00",
        },
    )
    spy = AsyncMock(side_effect=AssertionError("_get_json must not be called in replay"))
    monkeypatch.setattr(prices, "_get_json", spy)

    result = await prices.get_price("ETH")
    assert result["ok"] is True
    assert result["source"] == "cache"
    assert result["stale"] is False
    assert result["price"] == 2600.0
    spy.assert_not_awaited()


@pytest.mark.anyio
async def test_historical_date_format_and_path(monkeypatch):
    monkeypatch.setattr("mcp_server.tools.prices.config.DEMO_MODE", "live")
    calls: list = []
    monkeypatch.setattr(prices, "_get_json", _make_get_json(calls))

    result = await prices.get_price("ETH", date="2025-03-10")
    assert result["ok"] is True
    assert result["price"] == 2100.0
    assert result["as_of"] == "2025-03-10T00:00:00+00:00"
    assert result["source"] == "coingecko-live"
    assert any(
        path == "/coins/ethereum/history" and params.get("date") == "10-03-2025"
        for path, params in calls
    )


@pytest.mark.anyio
async def test_historical_bad_format(monkeypatch):
    monkeypatch.setattr(prices, "_get_json", _make_get_json())
    result = await prices.get_price("ETH", date="10/03/2025")
    assert result["ok"] is False
    assert "YYYY-MM-DD" in result["error"]


@pytest.mark.anyio
async def test_historical_future_date(monkeypatch):
    monkeypatch.setattr(prices, "_get_json", _make_get_json())
    result = await prices.get_price("ETH", date="2099-01-01")
    assert result["ok"] is False
    assert "future" in result["error"].lower()


@pytest.mark.anyio
async def test_contract_address_current(monkeypatch):
    monkeypatch.setattr("mcp_server.tools.prices.config.DEMO_MODE", "live")
    calls: list = []
    monkeypatch.setattr(prices, "_get_json", _make_get_json(calls))
    addr = "0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48"

    result = await prices.get_price(addr)
    assert result["ok"] is True
    assert result["price"] == 1.23
    assert result["source"] == "coingecko-live"
    assert result["asset"] == addr
    assert any(path == "/simple/token_price/ethereum" for path, _ in calls)


@pytest.mark.anyio
async def test_contract_address_with_date_rejected(monkeypatch):
    monkeypatch.setattr(prices, "_get_json", _make_get_json())
    addr = "0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48"
    result = await prices.get_price(addr, date="2025-03-10")
    assert result["ok"] is False
    assert "contract" in result["error"].lower()


@pytest.mark.anyio
async def test_price_override_and_clear(monkeypatch):
    monkeypatch.setattr("mcp_server.tools.prices.config.DEMO_MODE", "live")
    monkeypatch.setattr(prices, "_get_json", _make_get_json())

    await prices.set_price_override("USDC", 0.88, -12.0)
    overridden = await prices.get_price("usdc")
    assert overridden["ok"] is True
    assert overridden["source"] == "demo-simulation"
    assert overridden["price"] == 0.88
    assert overridden["change_24h_pct"] == -12.0

    await prices.clear_price_override("USDC")
    live = await prices.get_price("usdc")
    assert live["ok"] is True
    assert live["source"] == "coingecko-live"
    assert live["price"] == 2500.0  # fake /simple/price default
