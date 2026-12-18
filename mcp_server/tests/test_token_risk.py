"""Offline unit tests for mcp_server.tools.token_risk (HTTP mocked)."""

from __future__ import annotations

import time
from typing import Any

import pytest

from mcp_server.tools import token_risk
from mcp_server.tools.token_risk import SourceError, check_token_risk

ADDR = "0x1111111111111111111111111111111111111111"
NOW_MS = time.time() * 1000


def _goplus_body(**row: Any) -> dict[str, Any]:
    base = {
        "token_name": "Frosty",
        "token_symbol": "FROST",
        "is_honeypot": "0",
        "is_mintable": "0",
        "owner_change_balance": "0",
        "buy_tax": "0.05",
        "sell_tax": "0.99",
        "holder_count": "42",
        "is_open_source": "1",
    }
    base.update(row)
    return {"code": 1, "message": "OK", "result": {ADDR.lower(): base}}


def _dex_body() -> list[dict[str, Any]]:
    return [
        {"dexId": "uniswap", "liquidity": {"usd": 900.0}, "pairCreatedAt": NOW_MS - 2 * 86_400_000},
        {"dexId": "sushiswap", "liquidity": {"usd": 4200.0}, "pairCreatedAt": NOW_MS - 3 * 86_400_000},
    ]


def _etherscan_body(verified: bool = False) -> dict[str, Any]:
    return {"status": "1", "message": "OK", "result": [{"SourceCode": "contract X {}" if verified else "", "ContractName": "X" if verified else ""}]}


def _make_get_json(calls: list[tuple[str, str, dict[str, Any]]], fail: set[str] = frozenset(), goplus: dict | None = None):
    """Route fake responses by source name; record (source, url, params)."""

    async def fake(source: str, url: str, params: dict[str, Any] | None = None) -> Any:
        calls.append((source, url, dict(params or {})))
        if source in fail:
            raise SourceError(f"{source} timed out after 8s")
        if source == "goplus":
            return goplus or _goplus_body()
        if source == "dexscreener":
            return _dex_body()
        if source == "etherscan":
            return _etherscan_body()
        raise AssertionError(source)

    return fake


@pytest.fixture(autouse=True)
def _etherscan_key(monkeypatch):
    monkeypatch.setattr("mcp_server.config.ETHERSCAN_API_KEY", "test-key")


@pytest.mark.anyio
async def test_facts_from_all_three_sources(monkeypatch):
    calls: list = []
    monkeypatch.setattr(token_risk, "_get_json", _make_get_json(calls))

    r = await check_token_risk(ADDR)

    assert r["ok"] is True
    assert r["address"] == ADDR and r["chain"] == "ethereum"
    assert r["honeypot"] is False and r["owner_can_mint"] is False
    assert r["buy_tax_pct"] == 5.0 and r["sell_tax_pct"] == 99.0
    assert r["liquidity_usd"] == 4200.0  # most liquid pool wins
    assert r["pair_age_days"] == pytest.approx(3.0, abs=0.1)
    assert r["contract_verified"] is False
    assert r["sources"] == ["goplus", "dexscreener", "etherscan"]
    assert r["missing_sources"] == [] and r["errors"] == {}
    assert "verdict" not in r  # facts only


@pytest.mark.anyio
async def test_uses_token_pairs_v1_not_tokens_v1(monkeypatch):
    calls: list = []
    monkeypatch.setattr(token_risk, "_get_json", _make_get_json(calls))
    await check_token_risk(ADDR, "base")
    dex_url = next(url for src, url, _ in calls if src == "dexscreener")
    assert "/token-pairs/v1/base/" in dex_url and "/tokens/v1/" not in dex_url


@pytest.mark.anyio
@pytest.mark.parametrize("chain, chain_id", [("ethereum", "1"), ("1", "1"), ("BSC", "56"), ("8453", "8453"), ("avax", "43114")])
async def test_chain_names_and_ids(monkeypatch, chain, chain_id):
    calls: list = []
    monkeypatch.setattr(token_risk, "_get_json", _make_get_json(calls))
    await check_token_risk(ADDR, chain)
    etherscan_params = next(p for src, _, p in calls if src == "etherscan")
    assert etherscan_params["chainid"] == chain_id


@pytest.mark.anyio
async def test_one_source_down_returns_others(monkeypatch):
    monkeypatch.setattr(token_risk, "_get_json", _make_get_json([], fail={"etherscan"}))
    r = await check_token_risk(ADDR)
    assert r["ok"] is True
    assert r["missing_sources"] == ["etherscan"]
    assert "timed out" in r["errors"]["etherscan"]
    assert "contract_verified" not in r and r["honeypot"] is False


@pytest.mark.anyio
async def test_all_sources_down_is_not_ok(monkeypatch):
    monkeypatch.setattr(token_risk, "_get_json", _make_get_json([], fail={"goplus", "dexscreener", "etherscan"}))
    r = await check_token_risk(ADDR)
    assert r["ok"] is False and r["missing_sources"] == ["goplus", "dexscreener", "etherscan"]


@pytest.mark.anyio
async def test_cache_reuses_answers_and_skips_failures(monkeypatch):
    calls: list = []
    monkeypatch.setattr(token_risk, "_get_json", _make_get_json(calls, fail={"dexscreener"}))
    await check_token_risk(ADDR)
    await check_token_risk(ADDR)
    by_source = [src for src, _, _ in calls]
    assert by_source.count("goplus") == 1 and by_source.count("etherscan") == 1
    assert by_source.count("dexscreener") == 2  # failures aren't cached


@pytest.mark.anyio
async def test_cache_expires(monkeypatch):
    calls: list = []
    monkeypatch.setattr(token_risk, "_get_json", _make_get_json(calls))
    await check_token_risk(ADDR)
    monkeypatch.setattr(token_risk, "CACHE_TTL_S", 0.0)
    await check_token_risk(ADDR)
    assert [src for src, _, _ in calls].count("goplus") == 2


@pytest.mark.anyio
async def test_raw_flags_and_owner_powers(monkeypatch):
    body = _goplus_body(is_honeypot="1", hidden_owner="1", can_take_back_ownership="1", is_in_dex="1")
    monkeypatch.setattr(token_risk, "_get_json", _make_get_json([], goplus=body))
    r = await check_token_risk(ADDR)
    assert r["honeypot"] is True and r["hidden_owner"] is True and r["owner_can_reclaim"] is True
    assert r["raw_flags"] == ["can_take_back_ownership", "hidden_owner", "is_honeypot"]


@pytest.mark.anyio
async def test_no_etherscan_key_marks_source_missing(monkeypatch):
    monkeypatch.setattr("mcp_server.config.ETHERSCAN_API_KEY", "")
    monkeypatch.setattr(token_risk, "_get_json", _make_get_json([]))
    r = await check_token_risk(ADDR)
    assert r["missing_sources"] == ["etherscan"]


@pytest.mark.anyio
@pytest.mark.parametrize("address, chain", [("0x123", "ethereum"), (ADDR, "solana")])
async def test_bad_input(address, chain):
    r = await check_token_risk(address, chain)
    assert r["ok"] is False and r["error"]


@pytest.mark.anyio
async def test_error_text_never_contains_key(monkeypatch):
    async def boom(*_: Any, **__: Any):
        raise SourceError("etherscan returned HTTP 500")

    monkeypatch.setattr(token_risk, "_get_json", boom)
    r = await check_token_risk(ADDR)
    assert "test-key" not in str(r)
