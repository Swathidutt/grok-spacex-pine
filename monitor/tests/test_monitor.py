"""Offline tests for the monitor: rules and the loop's incident logic (no network)."""

from __future__ import annotations

import asyncio

import pytest

from monitor import incident
from monitor.loop import Monitor
from monitor.rules import CRASH, DEPEG, NONE, classify_event


def reading(asset, price, change=0.0, ok=True, vs="usd"):
    return {"ok": ok, "asset": asset, "price": price, "change_24h_pct": change, "vs_currency": vs, "source": "demo-simulation"}


@pytest.fixture(autouse=True)
def _isolated_state(tmp_path, monkeypatch):
    monkeypatch.setattr(incident, "STATE_DIR", tmp_path)
    monkeypatch.delenv("LANGFUSE_PUBLIC_KEY", raising=False)  # no tracing in tests


@pytest.mark.parametrize(
    "r, expected",
    [
        (reading("USDC", 0.88, -12), DEPEG),
        (reading("USDC", 0.9995, -0.01), NONE),
        (reading("USDC", 0.97), NONE),  # exactly at threshold is not a depeg
        (reading("USDT", 0.95), DEPEG),
        (reading("ETH", 2400, -20), CRASH),
        (reading("ETH", 3000, -15), CRASH),  # threshold is inclusive
        (reading("ETH", 3000, -5), NONE),
        (reading("ETH", 0.5, 0), NONE),  # cheap non-stablecoin is not a depeg
        (reading("USDC", 0.88, vs="eur"), NONE),  # peg is checked in USD only
        (reading("USDC", None, ok=False), NONE),
    ],
)
def test_classify_event(r, expected):
    assert classify_event(r)["event"] == expected


def test_depeg_reason_is_explicit():
    out = classify_event(reading("USDC", 0.88, -12))
    assert out["reasons"][0] == "USDC at 0.8800 USD is below the 0.97 peg threshold"
    assert len(out["reasons"]) == 1  # -12% is not a crash, so no second reason


def test_classify_is_deterministic():
    r = reading("USDC", 0.9, -30)
    assert classify_event(r) == classify_event(r)


def make_monitor(readings):
    async def fetch(_assets):
        return readings["now"]

    return Monitor(assets=["USDC", "ETH"], interval_s=0, fetch=fetch)


def test_no_incident_when_prices_normal():
    m = make_monitor({"now": [reading("USDC", 1.0), reading("ETH", 3000, -1)]})
    assert asyncio.run(m.check_once()) is None
    assert incident.get() is None


def test_incident_opens_once_and_notifies():
    data = {"now": [reading("USDC", 0.88, -12), reading("ETH", 3000)]}
    m = make_monitor(data)
    seen = []
    m.on_incident(seen.append)

    first = asyncio.run(m.check_once())
    assert first["event"] == DEPEG and first["asset"] == "USDC"
    assert first["incident_id"].startswith("incident-usdc-depeg-")
    assert incident.get()["incident_id"] == first["incident_id"]

    assert asyncio.run(m.check_once()) is None  # still active: no second call
    assert len(seen) == 1

    incident.clear()
    assert asyncio.run(m.check_once())["event"] == DEPEG  # after reset it can fire again


def test_fetch_failure_is_reported_not_raised():
    async def broken(_assets):
        raise ConnectionError("server down")

    m = Monitor(assets=["USDC"], interval_s=0, fetch=broken)
    assert asyncio.run(m.check_once()) is None
    assert "server down" in m.last_error


def test_bad_handler_does_not_stop_others():
    m = make_monitor({"now": [reading("USDC", 0.88)]})
    seen = []

    def boom(_):
        raise RuntimeError("listener bug")

    m.on_incident(boom)
    m.on_incident(seen.append)
    asyncio.run(m.check_once())
    assert len(seen) == 1
