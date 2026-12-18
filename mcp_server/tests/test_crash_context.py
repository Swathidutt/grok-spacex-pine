"""Offline tests for gather_crash_context (Olostep mocked)."""

from __future__ import annotations

import pytest

from mcp_server.tools import crash_context


@pytest.fixture(autouse=True)
def _isolate(tmp_path, monkeypatch):
    monkeypatch.setattr(crash_context.config, "CACHE_DIR", tmp_path)
    monkeypatch.setattr(crash_context.config, "DEMO_MODE", "live")
    monkeypatch.setattr(crash_context.config, "OLOSTEP_API_KEY", "test-key")
    monkeypatch.setattr(crash_context.config, "HTTP_TIMEOUT_S", 2.0)


@pytest.mark.anyio
async def test_skips_when_below_threshold():
    out = await crash_context.gather_crash_context("ETH", change_24h_pct=-2.0, threshold_pct=5.0)
    assert out["ok"] is True
    assert out["triggered"] is False
    assert out["sources"] == []


@pytest.mark.anyio
async def test_scrapes_when_loss_exceeds_threshold(monkeypatch):
    calls: list[str] = []

    async def fake_scrape(url: str):
        calls.append(url)
        return {"scrape_id": "s1", "snippet": f"headline about move from {url[:40]}", "chars": 40}

    monkeypatch.setattr(crash_context, "_olostep_scrape", fake_scrape)
    out = await crash_context.gather_crash_context("USDC", change_24h_pct=-12.0, threshold_pct=5.0)
    assert out["ok"] is True
    assert out["triggered"] is True
    assert out["asset"] == "USDC"
    assert len(out["sources"]) >= 2
    assert any(s["platform"] == "x" for s in out["sources"])
    assert any(s["platform"] == "news" for s in out["sources"])
    assert calls  # Olostep was hit


@pytest.mark.anyio
async def test_portfolio_loss_also_triggers(monkeypatch):
    async def fake_scrape(url: str):
        return {"scrape_id": "s2", "snippet": "markets reacting", "chars": 16}

    monkeypatch.setattr(crash_context, "_olostep_scrape", fake_scrape)
    out = await crash_context.gather_crash_context(
        "ETH",
        change_24h_pct=-1.0,
        portfolio_loss_pct=-8.5,
        threshold_pct=5.0,
    )
    assert out["triggered"] is True
    assert out["observed_loss_pct"] == 8.5


@pytest.mark.anyio
async def test_missing_api_key(monkeypatch):
    monkeypatch.setattr(crash_context.config, "OLOSTEP_API_KEY", "")
    out = await crash_context.gather_crash_context("BTC", change_24h_pct=-20.0)
    assert out["ok"] is False
    assert "OLOSTEP_API_KEY" in out["error"]


@pytest.mark.anyio
async def test_force_below_threshold(monkeypatch):
    async def fake_scrape(url: str):
        return {"scrape_id": "s3", "snippet": "forced scrape", "chars": 13}

    monkeypatch.setattr(crash_context, "_olostep_scrape", fake_scrape)
    out = await crash_context.gather_crash_context("SOL", change_24h_pct=-1.0, threshold_pct=10.0, force=True)
    assert out["triggered"] is True
    assert out["sources"]



@pytest.mark.anyio
async def test_deadline_returns_what_was_fetched(monkeypatch):
    import asyncio

    cancelled: list[str] = []

    async def fake_scrape(url: str):
        if "x.com" in url:  # X hangs; the news sites answer quickly
            try:
                await asyncio.sleep(10)
            except asyncio.CancelledError:
                cancelled.append(url)
                raise
        return {"scrape_id": "s4", "snippet": f"news from {url[:30]}", "chars": 20}

    monkeypatch.setattr(crash_context, "_olostep_scrape", fake_scrape)
    monkeypatch.setattr(crash_context, "SCRAPE_DEADLINE_S", 0.1)
    out = await crash_context.gather_crash_context("ETH", change_24h_pct=-20.0)
    assert out["ok"] is True and out["partial"] is True
    assert out["sources"] and all(src["platform"] == "news" for src in out["sources"])
    assert any("X search" in e and "no answer within" in e for e in out["errors"])
    await asyncio.sleep(0)  # let the cancellation land
    assert cancelled  # the hung scrape was stopped, not left running


@pytest.mark.anyio
async def test_all_scrapes_time_out(monkeypatch):
    import asyncio

    async def fake_scrape(url: str):
        await asyncio.sleep(10)

    monkeypatch.setattr(crash_context, "_olostep_scrape", fake_scrape)
    monkeypatch.setattr(crash_context, "SCRAPE_DEADLINE_S", 0.05)
    out = await crash_context.gather_crash_context("ETH", change_24h_pct=-20.0)
    assert out["ok"] is False and "no answer within" in out["error"]

@pytest.fixture
def anyio_backend():
    return "asyncio"
