"""Offline unit tests for mcp_server.tools.rules (hand-made facts, no network)."""

from __future__ import annotations

from typing import Any

import pytest

from mcp_server.tools.rules import evaluate

USDT_ETH = "0xdAC17F958D2ee523a2206206994597C13D831ec7"
USDC_ETH = "0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48"
RANDOM = "0x1111111111111111111111111111111111111111"


def _facts(address: str = RANDOM, chain: str = "ethereum", **changes: Any) -> dict[str, Any]:
    """Facts shaped like check_token_risk output for a token that passes every rule."""
    base: dict[str, Any] = {
        "ok": True,
        "address": address,
        "chain": chain,
        "honeypot": False,
        "cannot_sell_all": False,
        "owner_can_reclaim": False,
        "owner_can_change_balance": False,
        "hidden_owner": False,
        "owner_can_mint": False,
        "buy_tax_pct": 0.0,
        "sell_tax_pct": 0.0,
        "pairs_found": 12,
        "liquidity_usd": 50_000_000.0,
        "pair_age_days": 900.0,
        "contract_verified": True,
        "sources": ["goplus", "dexscreener", "etherscan"],
        "missing_sources": [],
    }
    base.update(changes)
    return base


def _rules(result: dict[str, Any]) -> list[str]:
    return [r.split(":")[0] for r in result["reasons"]]


# --- The four required cases -------------------------------------------------

def test_usdt_owner_powers_give_caution():
    # Real USDT facts: owner can change balances and mint.
    r = evaluate(_facts(USDT_ETH, owner_can_change_balance=True, owner_can_mint=True))
    assert r == {"ok": True, "verdict": "CAUTION", "reasons": ["CENTRALLY_ISSUED: issuer can freeze or change balances"]}


def test_usdc_is_safe():
    r = evaluate(_facts(USDC_ETH))
    assert r == {"ok": True, "verdict": "SAFE", "reasons": []}


def test_honeypot_is_danger():
    r = evaluate(_facts(honeypot=True))
    assert r["verdict"] == "DANGER" and _rules(r) == ["HONEYPOT"]


def test_missing_data_is_caution():
    r = evaluate(_facts(missing_sources=["etherscan"], sources=["goplus", "dexscreener"]))
    assert r["verdict"] == "CAUTION" and _rules(r) == ["DATA_MISSING"]


# --- Every rule --------------------------------------------------------------

@pytest.mark.parametrize(
    "change, rule",
    [
        ({"honeypot": True}, "HONEYPOT"),
        ({"cannot_sell_all": True}, "CANNOT_SELL_ALL"),
        ({"owner_can_reclaim": True}, "OWNER_CAN_RECLAIM"),
        ({"owner_can_change_balance": True}, "OWNER_CAN_CHANGE_BALANCE"),
        ({"hidden_owner": True}, "HIDDEN_OWNER"),
        ({"buy_tax_pct": 30.0}, "HIGH_BUY_TAX"),
        ({"sell_tax_pct": 99.0}, "HIGH_SELL_TAX"),
        ({"liquidity_usd": 9_999.0}, "LOW_LIQUIDITY"),
        ({"pairs_found": 0, "liquidity_usd": None}, "LOW_LIQUIDITY"),
    ],
)
def test_danger_rules(change, rule):
    r = evaluate(_facts(**change))
    assert r["verdict"] == "DANGER" and _rules(r) == [rule]


@pytest.mark.parametrize(
    "change, rule",
    [
        ({"owner_can_mint": True}, "MINTABLE"),
        ({"contract_verified": False}, "UNVERIFIED_CONTRACT"),
        ({"pair_age_days": 6.9}, "NEW_PAIR"),
        ({"liquidity_usd": 49_999.0}, "LOW_LIQUIDITY"),
        ({"buy_tax_pct": 10.0}, "HIGH_BUY_TAX"),
        ({"sell_tax_pct": 29.9}, "HIGH_SELL_TAX"),
    ],
)
def test_caution_rules(change, rule):
    r = evaluate(_facts(**change))
    assert r["verdict"] == "CAUTION" and _rules(r) == [rule]


def test_boundaries_are_safe():
    for change in ({"liquidity_usd": 50_000.0}, {"pair_age_days": 7.0}, {"sell_tax_pct": 9.99}):
        assert evaluate(_facts(**change))["verdict"] == "SAFE", change


def test_danger_wins_and_comes_first():
    r = evaluate(_facts(honeypot=True, owner_can_mint=True, pair_age_days=1.0))
    assert r["verdict"] == "DANGER"
    assert _rules(r) == ["HONEYPOT", "MINTABLE", "NEW_PAIR"]


def test_reasons_are_rule_colon_text():
    r = evaluate(_facts(honeypot=True, sell_tax_pct=50.0, contract_verified=False))
    for reason in r["reasons"]:
        rule, sep, text = reason.partition(": ")
        assert sep and rule.isupper() and text


# --- Outages are never SAFE --------------------------------------------------

@pytest.mark.parametrize("src", ["goplus", "dexscreener", "etherscan"])
def test_each_missing_source_is_caution(src):
    sources = [s for s in ("goplus", "dexscreener", "etherscan") if s != src]
    r = evaluate(_facts(missing_sources=[src], sources=sources))
    assert r["verdict"] == "CAUTION" and "DATA_MISSING" in _rules(r)


def test_failed_lookup_or_empty_input_is_caution():
    assert evaluate({"ok": False, "error": "all data sources failed"})["verdict"] == "CAUTION"
    assert evaluate({})["verdict"] == "CAUTION"
    assert evaluate("not a dict")["verdict"] == "CAUTION"  # type: ignore[arg-type]


def test_missing_dexscreener_skips_liquidity_rules():
    facts = _facts(missing_sources=["dexscreener"], sources=["goplus", "etherscan"])
    del facts["liquidity_usd"], facts["pair_age_days"], facts["pairs_found"]
    assert _rules(evaluate(facts)) == ["DATA_MISSING"]


def test_goplus_open_source_used_when_etherscan_missing():
    facts = _facts(missing_sources=["etherscan"], sources=["goplus", "dexscreener"], goplus_open_source=False)
    del facts["contract_verified"]
    assert set(_rules(evaluate(facts))) == {"UNVERIFIED_CONTRACT", "DATA_MISSING"}


# --- Centrally issued allowlist ----------------------------------------------

def test_allowlist_is_per_chain():
    # USDT's Ethereum address on Base is not allowlisted.
    r = evaluate(_facts(USDT_ETH, chain="base", owner_can_change_balance=True))
    assert r["verdict"] == "DANGER"


def test_unlisted_token_with_owner_powers_is_danger():
    assert evaluate(_facts(owner_can_change_balance=True, owner_can_mint=True))["verdict"] == "DANGER"


@pytest.mark.parametrize(
    "change, rule",
    [
        ({"honeypot": True}, "HONEYPOT"),
        ({"sell_tax_pct": 40.0}, "HIGH_SELL_TAX"),
        ({"liquidity_usd": 500.0}, "LOW_LIQUIDITY"),
    ],
)
def test_allowlisted_still_gets_honeypot_tax_liquidity(change, rule):
    r = evaluate(_facts(USDT_ETH, owner_can_change_balance=True, **change))
    assert r["verdict"] == "DANGER"
    assert _rules(r) == [rule, "CENTRALLY_ISSUED"]


def test_deterministic():
    facts = _facts(honeypot=True, owner_can_mint=True, missing_sources=["etherscan"], sources=["goplus", "dexscreener"])
    assert evaluate(facts) == evaluate(dict(facts))
