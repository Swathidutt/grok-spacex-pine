"""Task 18: all five demo scenarios must pass offline."""

from __future__ import annotations

import pytest

from mcp_server.scenarios.harness import SCENARIOS, run_all, run_scenario


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.anyio
@pytest.mark.parametrize("name", list(SCENARIOS))
async def test_each_scenario_offline(name: str):
    result = await run_scenario(name, live=False)
    assert result.ok, f"{name}: expected {result.expected}, got {result.actual} ({result.error})"


@pytest.mark.anyio
async def test_all_five_pass_together():
    results = await run_all(live=False)
    assert [r.name for r in results] == ["crash", "honeypot", "fake_domain", "usdt_caution", "usdc_safe"]
    failed = [r.name for r in results if not r.ok]
    assert not failed, f"failed: {failed}"
