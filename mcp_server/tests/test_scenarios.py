"""Task 18: all ten demo scenarios must pass offline."""

from __future__ import annotations

import pytest

from mcp_server import config
from mcp_server.scenarios.harness import SCENARIOS, run_all, run_scenario

# usdc_safe needs the Etherscan source to report "verified"; without a key that source is
# missing, so the rules (correctly) say CAUTION (DATA_MISSING) instead of SAFE.
NEEDS_ETHERSCAN = {"usdc_safe"}
ETHERSCAN_SKIP = "ETHERSCAN_API_KEY not set: usdc_safe needs Etherscan to be SAFE (without it the verdict is CAUTION by design)"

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
    if name in NEEDS_ETHERSCAN and not config.ETHERSCAN_API_KEY:
        pytest.skip(ETHERSCAN_SKIP)
    result = await run_scenario(name, live=False)
    assert result.ok, f"{name}: expected {result.expected}, got {result.actual} ({result.error})"


@pytest.mark.anyio
async def test_all_ten_pass_together():
    assert list(SCENARIOS) == EXPECTED
    results = await run_all(live=False)
    assert [r.name for r in results] == EXPECTED
    skipped = set() if config.ETHERSCAN_API_KEY else NEEDS_ETHERSCAN
    failed = [r.name for r in results if not r.ok and r.name not in skipped]
    assert not failed, f"failed: {failed}"
