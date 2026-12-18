"""Task 18: all ten demo scenarios must pass offline."""

from __future__ import annotations

import pytest

from mcp_server.scenarios.harness import SCENARIOS, run_all, run_scenario

EXPECTED = [
    "crash",
    "honeypot",
    "fake_domain",
    "usdt_caution",
    "usdc_safe",
    "eth_crash",
    "official_domain_safe",
    "new_domain_caution",
    "low_liquidity_danger",
    "crash_context_skip",
]


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.anyio
@pytest.mark.parametrize("name", EXPECTED)
async def test_each_scenario_offline(name: str):
    result = await run_scenario(name, live=False)
    assert result.ok, f"{name}: expected {result.expected}, got {result.actual} ({result.error})"


@pytest.mark.anyio
async def test_all_ten_pass_together():
    assert list(SCENARIOS) == EXPECTED
    results = await run_all(live=False)
    assert [r.name for r in results] == EXPECTED
    failed = [r.name for r in results if not r.ok]
    assert not failed, f"failed: {failed}"
