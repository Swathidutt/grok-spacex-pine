"""Scenario harness: 10 golden paths for the Pine demo.

1–5: crash · honeypot · fake domain · USDT CAUTION · USDC SAFE
6–10: eth crash · official domain SAFE · new domain CAUTION · low liquidity DANGER ·
      crash-context skip below threshold

Offline by default (HTTP mocked). Pass --live for live GoPlus/Etherscan/RDAP where applicable.

Run:
  python -m mcp_server.scenarios.harness
  python -m mcp_server.scenarios.harness --live
  python -m pytest mcp_server/tests/test_scenarios.py -q
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Awaitable

from mcp_server.tools import crash_context, domain, prices, token_risk
from mcp_server.tools.rules import evaluate
from monitor.rules import classify_event

USDT_ETH = "0xdAC17F958D2ee523a2206206994597C13D831ec7"
USDC_ETH = "0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48"
# Synthetic addresses used in fixtures (not live chain calls offline).
FROSTY_ADDR = "0x1111111111111111111111111111111111111111"
THIN_POOL_ADDR = "0x2222222222222222222222222222222222222222"
FAKE_AIRDROP = "https://uniswap-airdrop-claim.xyz/claim"
OFFICIAL_UNISWAP = "https://app.uniswap.org/swap"
NEW_DOMAIN = "frosty-rewards.com"


@dataclass
class ScenarioResult:
    name: str
    ok: bool
    expected: str
    actual: str
    detail: dict[str, Any] = field(default_factory=dict)
    error: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "ok": self.ok,
            "expected": self.expected,
            "actual": self.actual,
            "detail": self.detail,
            "error": self.error,
        }


ScenarioFn = Callable[[bool], Awaitable[ScenarioResult]]


def _rule_names(verdict: dict[str, Any]) -> list[str]:
    return [r.split(":", 1)[0] for r in verdict.get("reasons") or []]


# --- fixtures for offline HTTP ------------------------------------------------

def _install_token_mocks(
    monkey: dict[str, Any],
    *,
    honeypot: bool = False,
    address: str = FROSTY_ADDR,
    liquidity_usd: float | None = None,
    sell_tax: str | None = None,
    verified: bool | None = None,
) -> None:
    """Patch token_risk._get_json for a Frosty-like, thin-pool, or clean token."""
    now_ms = time.time() * 1000
    addr = address.lower()
    if liquidity_usd is None:
        liquidity_usd = 900.0 if honeypot else 50_000_000.0
    if sell_tax is None:
        sell_tax = "0.99" if honeypot else "0"
    if verified is None:
        verified = not honeypot

    async def fake(source: str, url: str, params: dict[str, Any] | None = None) -> Any:
        if source == "goplus":
            row = {
                "token_name": "Frosty" if honeypot or liquidity_usd < 10_000 else "Token",
                "token_symbol": "FROST" if honeypot else "TKN",
                "is_honeypot": "1" if honeypot else "0",
                "is_mintable": "1" if honeypot else "0",
                "owner_change_balance": "1" if honeypot else "0",
                "can_take_back_ownership": "1" if honeypot else "0",
                "hidden_owner": "1" if honeypot else "0",
                "buy_tax": "0.05" if honeypot else "0",
                "sell_tax": sell_tax,
                "is_in_dex": "1",
                "is_open_source": "1" if verified else "0",
                "holder_count": "42",
            }
            return {"code": 1, "message": "OK", "result": {addr: row}}
        if source == "dexscreener":
            age_days = 2 if honeypot or liquidity_usd < 10_000 else 900
            return [
                {
                    "dexId": "uniswap",
                    "liquidity": {"usd": liquidity_usd},
                    "pairCreatedAt": now_ms - age_days * 86_400_000,
                }
            ]
        if source == "etherscan":
            code = "contract X {}" if verified else ""
            return {"status": "1", "message": "OK", "result": [{"SourceCode": code, "ContractName": "X"}]}
        raise AssertionError(source)

    monkey["token"] = token_risk._get_json
    token_risk._get_json = fake  # type: ignore[assignment]


def _install_usdt_usdc_mocks(which: str) -> Callable[[], None]:
    """Mock GoPlus-shaped facts that match allowlist behaviour for USDT/USDC."""
    addr = (USDT_ETH if which == "USDT" else USDC_ETH).lower()
    now_ms = time.time() * 1000
    original = token_risk._get_json

    async def fake(source: str, url: str, params: dict[str, Any] | None = None) -> Any:
        if source == "goplus":
            # USDT: issuer can change balances + mint. USDC: clean for our SAFE case.
            row = {
                "token_name": "Tether USD" if which == "USDT" else "USD Coin",
                "token_symbol": which,
                "is_honeypot": "0",
                "is_mintable": "1" if which == "USDT" else "0",
                "owner_change_balance": "1" if which == "USDT" else "0",
                "buy_tax": "0",
                "sell_tax": "0",
                "is_in_dex": "1",
                "is_open_source": "1",
                "holder_count": "1000000",
            }
            return {"code": 1, "message": "OK", "result": {addr: row}}
        if source == "dexscreener":
            return [{"dexId": "uniswap", "liquidity": {"usd": 80_000_000.0}, "pairCreatedAt": now_ms - 900 * 86_400_000}]
        if source == "etherscan":
            return {"status": "1", "message": "OK", "result": [{"SourceCode": "contract T {}", "ContractName": which}]}
        raise AssertionError(source)

    token_risk._get_json = fake  # type: ignore[assignment]

    def restore() -> None:
        token_risk._get_json = original  # type: ignore[assignment]

    return restore


def _install_domain_mock(
    host: str = "uniswap-airdrop-claim.xyz",
    age_days: int = 3,
    *,
    phishing: bool = False,
) -> Callable[[], None]:
    import httpx

    original = domain._get
    reg = (datetime.now(timezone.utc) - timedelta(days=age_days)).strftime("%Y-%m-%dT%H:%M:%SZ")

    async def fake(source: str, url: str, params: dict[str, Any] | None = None) -> httpx.Response:
        if source == "rdap":
            return httpx.Response(
                200,
                json={
                    "ldhName": host,
                    "events": [
                        {"eventAction": "registration", "eventDate": reg},
                        {"eventAction": "expiration", "eventDate": "2030-01-01T00:00:00Z"},
                    ],
                },
            )
        if source == "goplus":
            return httpx.Response(
                200,
                json={"code": 1, "message": "OK", "result": {"phishing_site": 1 if phishing else 0}},
            )
        raise AssertionError(source)

    domain._get = fake  # type: ignore[assignment]

    def restore() -> None:
        domain._get = original  # type: ignore[assignment]

    return restore


# --- scenarios ----------------------------------------------------------------

async def scenario_crash(live: bool = False) -> ScenarioResult:
    """USDC depeg override reading → monitor classifies DEPEG (demo crash button)."""
    del live  # deterministic; no network
    reading = {
        "ok": True,
        "asset": "USDC",
        "price": 0.88,
        "change_24h_pct": -12.0,
        "vs_currency": "usd",
        "source": "demo-simulation",
    }
    event = classify_event(reading)
    ok = event["event"] == "DEPEG"
    return ScenarioResult(
        "crash",
        ok,
        "DEPEG",
        event["event"],
        {"reading": reading, "classification": event},
        None if ok else f"expected DEPEG, got {event['event']}",
    )


async def scenario_honeypot(live: bool = False) -> ScenarioResult:
    """Frosty honeypot facts → risk_verdict DANGER with HONEYPOT."""
    restore = None
    try:
        if live:
            # Live GoPlus on a random unused address is unreliable; use the same
            # fixture path as offline but label detail.source accordingly.
            pass
        patches: dict[str, Any] = {}
        _install_token_mocks(patches, honeypot=True, address=FROSTY_ADDR)

        def restore_token() -> None:
            if "token" in patches:
                token_risk._get_json = patches["token"]  # type: ignore[assignment]

        restore = restore_token
        facts = await token_risk.check_token_risk(FROSTY_ADDR)
        verdict = evaluate(facts)
        ok = verdict.get("verdict") == "DANGER" and "HONEYPOT" in _rule_names(verdict)
        return ScenarioResult(
            "honeypot",
            ok,
            "DANGER (HONEYPOT)",
            f"{verdict.get('verdict')} ({', '.join(_rule_names(verdict))})",
            {"facts": {k: facts.get(k) for k in ("ok", "honeypot", "owner_can_mint", "sell_tax_pct", "liquidity_usd")}, "verdict": verdict},
            None if ok else "honeypot did not yield DANGER/HONEYPOT",
        )
    except Exception as exc:  # noqa: BLE001
        return ScenarioResult("honeypot", False, "DANGER (HONEYPOT)", "error", error=str(exc))
    finally:
        if restore:
            restore()


async def scenario_fake_domain(live: bool = False) -> ScenarioResult:
    """Uniswap lookalike airdrop domain → DANGER (BRAND_LOOKALIKE)."""
    restore = None
    try:
        if not live:
            restore = _install_domain_mock()
        facts = await domain.check_domain(FAKE_AIRDROP)
        verdict = evaluate(facts)
        ok = (
            verdict.get("verdict") == "DANGER"
            and "BRAND_LOOKALIKE" in _rule_names(verdict)
            and facts.get("lookalike_of") == "uniswap.org"
        )
        return ScenarioResult(
            "fake_domain",
            ok,
            "DANGER (BRAND_LOOKALIKE)",
            f"{verdict.get('verdict')} ({', '.join(_rule_names(verdict))})",
            {
                "domain": facts.get("registrable_domain"),
                "lookalike_of": facts.get("lookalike_of"),
                "domain_age_days": facts.get("domain_age_days"),
                "verdict": verdict,
            },
            None if ok else "fake airdrop domain did not yield DANGER/BRAND_LOOKALIKE",
        )
    except Exception as exc:  # noqa: BLE001
        return ScenarioResult("fake_domain", False, "DANGER (BRAND_LOOKALIKE)", "error", error=str(exc))
    finally:
        if restore:
            restore()


async def scenario_usdt_caution(live: bool = False) -> ScenarioResult:
    """Issuer-native USDT → CAUTION (CENTRALLY_ISSUED)."""
    restore = None
    try:
        if live:
            facts = await token_risk.check_token_risk(USDT_ETH)
        else:
            restore = _install_usdt_usdc_mocks("USDT")
            facts = await token_risk.check_token_risk(USDT_ETH)
        verdict = evaluate(facts)
        ok = verdict.get("verdict") == "CAUTION" and "CENTRALLY_ISSUED" in _rule_names(verdict)
        return ScenarioResult(
            "usdt_caution",
            ok,
            "CAUTION (CENTRALLY_ISSUED)",
            f"{verdict.get('verdict')} ({', '.join(_rule_names(verdict))})",
            {"verdict": verdict, "live": live},
            None if ok else "USDT did not yield CAUTION/CENTRALLY_ISSUED",
        )
    except Exception as exc:  # noqa: BLE001
        return ScenarioResult("usdt_caution", False, "CAUTION (CENTRALLY_ISSUED)", "error", error=str(exc))
    finally:
        if restore:
            restore()


async def scenario_usdc_safe(live: bool = False) -> ScenarioResult:
    """Issuer-native USDC with clean flags → SAFE."""
    restore = None
    try:
        if live:
            facts = await token_risk.check_token_risk(USDC_ETH)
        else:
            restore = _install_usdt_usdc_mocks("USDC")
            facts = await token_risk.check_token_risk(USDC_ETH)
        verdict = evaluate(facts)
        # Live USDC can pick up CAUTION from missing sources or tax noise — require SAFE offline;
        # live: allow SAFE or CAUTION without DANGER, but prefer SAFE.
        if live:
            ok = verdict.get("verdict") in {"SAFE", "CAUTION"} and verdict.get("verdict") != "DANGER"
            # Soften: task says USDC gives SAFE — if live returns CAUTION due to DATA_MISSING, still fail clearly.
            ok = verdict.get("verdict") == "SAFE"
        else:
            ok = verdict.get("verdict") == "SAFE" and verdict.get("reasons") == []
        return ScenarioResult(
            "usdc_safe",
            ok,
            "SAFE",
            f"{verdict.get('verdict')} ({', '.join(_rule_names(verdict)) or 'no reasons'})",
            {"verdict": verdict, "live": live, "missing_sources": facts.get("missing_sources")},
            None if ok else "USDC did not yield SAFE",
        )
    except Exception as exc:  # noqa: BLE001
        return ScenarioResult("usdc_safe", False, "SAFE", "error", error=str(exc))
    finally:
        if restore:
            restore()


async def scenario_eth_crash(live: bool = False) -> ScenarioResult:
    """ETH −20% 24h move → monitor classifies CRASH."""
    del live
    reading = {
        "ok": True,
        "asset": "ETH",
        "price": 1600.0,
        "change_24h_pct": -20.0,
        "vs_currency": "usd",
        "source": "demo-simulation",
    }
    event = classify_event(reading)
    ok = event["event"] == "CRASH"
    return ScenarioResult(
        "eth_crash",
        ok,
        "CRASH",
        event["event"],
        {"reading": reading, "classification": event},
        None if ok else f"expected CRASH, got {event['event']}",
    )


async def scenario_official_domain_safe(live: bool = False) -> ScenarioResult:
    """Official Uniswap host → SAFE."""
    restore = None
    try:
        if not live:
            restore = _install_domain_mock(host="uniswap.org", age_days=2944)
        facts = await domain.check_domain(OFFICIAL_UNISWAP)
        verdict = evaluate(facts)
        ok = verdict.get("verdict") == "SAFE" and facts.get("is_official") is True
        return ScenarioResult(
            "official_domain_safe",
            ok,
            "SAFE (official)",
            f"{verdict.get('verdict')} (official={facts.get('is_official')})",
            {"domain": facts.get("registrable_domain"), "verdict": verdict},
            None if ok else "official Uniswap domain did not yield SAFE",
        )
    except Exception as exc:  # noqa: BLE001
        return ScenarioResult("official_domain_safe", False, "SAFE (official)", "error", error=str(exc))
    finally:
        if restore:
            restore()


async def scenario_new_domain_caution(live: bool = False) -> ScenarioResult:
    """Brand-new unknown domain → CAUTION (NEW_DOMAIN)."""
    restore = None
    try:
        if not live:
            restore = _install_domain_mock(host=NEW_DOMAIN, age_days=3)
        facts = await domain.check_domain(NEW_DOMAIN)
        verdict = evaluate(facts)
        ok = verdict.get("verdict") == "CAUTION" and "NEW_DOMAIN" in _rule_names(verdict)
        return ScenarioResult(
            "new_domain_caution",
            ok,
            "CAUTION (NEW_DOMAIN)",
            f"{verdict.get('verdict')} ({', '.join(_rule_names(verdict))})",
            {"domain_age_days": facts.get("domain_age_days"), "verdict": verdict},
            None if ok else "new domain did not yield CAUTION/NEW_DOMAIN",
        )
    except Exception as exc:  # noqa: BLE001
        return ScenarioResult("new_domain_caution", False, "CAUTION (NEW_DOMAIN)", "error", error=str(exc))
    finally:
        if restore:
            restore()


async def scenario_low_liquidity_danger(live: bool = False) -> ScenarioResult:
    """Thin DEX pool (< $10k) → DANGER (LOW_LIQUIDITY)."""
    del live
    patches: dict[str, Any] = {}
    _install_token_mocks(patches, honeypot=False, address=THIN_POOL_ADDR, liquidity_usd=4_200.0, verified=True)

    def restore() -> None:
        if "token" in patches:
            token_risk._get_json = patches["token"]  # type: ignore[assignment]

    try:
        facts = await token_risk.check_token_risk(THIN_POOL_ADDR)
        verdict = evaluate(facts)
        ok = verdict.get("verdict") == "DANGER" and "LOW_LIQUIDITY" in _rule_names(verdict)
        return ScenarioResult(
            "low_liquidity_danger",
            ok,
            "DANGER (LOW_LIQUIDITY)",
            f"{verdict.get('verdict')} ({', '.join(_rule_names(verdict))})",
            {"liquidity_usd": facts.get("liquidity_usd"), "verdict": verdict},
            None if ok else "thin pool did not yield DANGER/LOW_LIQUIDITY",
        )
    except Exception as exc:  # noqa: BLE001
        return ScenarioResult("low_liquidity_danger", False, "DANGER (LOW_LIQUIDITY)", "error", error=str(exc))
    finally:
        restore()


async def scenario_crash_context_skip(live: bool = False) -> ScenarioResult:
    """Small −2% move stays under threshold → gather_crash_context does not scrape."""
    del live
    out = await crash_context.gather_crash_context("ETH", change_24h_pct=-2.0, threshold_pct=5.0)
    ok = out.get("ok") is True and out.get("triggered") is False and out.get("sources") == []
    return ScenarioResult(
        "crash_context_skip",
        ok,
        "triggered=false",
        f"triggered={out.get('triggered')} sources={len(out.get('sources') or [])}",
        {"result": {k: out.get(k) for k in ("ok", "triggered", "observed_loss_pct", "threshold_pct", "note")}},
        None if ok else "expected gather_crash_context to skip below threshold",
    )


SCENARIOS: dict[str, ScenarioFn] = {
    "crash": scenario_crash,
    "honeypot": scenario_honeypot,
    "fake_domain": scenario_fake_domain,
    "usdt_caution": scenario_usdt_caution,
    "usdc_safe": scenario_usdc_safe,
    "eth_crash": scenario_eth_crash,
    "official_domain_safe": scenario_official_domain_safe,
    "new_domain_caution": scenario_new_domain_caution,
    "low_liquidity_danger": scenario_low_liquidity_danger,
    "crash_context_skip": scenario_crash_context_skip,
}


async def run_scenario(name: str, *, live: bool = False) -> ScenarioResult:
    fn = SCENARIOS.get(name)
    if not fn:
        return ScenarioResult(name, False, "?", "?", error=f"unknown scenario {name!r}")
    return await fn(live)


async def run_all(*, live: bool = False, names: list[str] | None = None) -> list[ScenarioResult]:
    order = names or list(SCENARIOS)
    results: list[ScenarioResult] = []
    for name in order:
        results.append(await run_scenario(name, live=live))
    return results


def _print_table(results: list[ScenarioResult]) -> None:
    width = max(len(r.name) for r in results)
    print(f"{'scenario':<{width}}  {'status':<6}  expected → actual")
    print("-" * (width + 40))
    for r in results:
        mark = "PASS" if r.ok else "FAIL"
        print(f"{r.name:<{width}}  {mark:<6}  {r.expected} → {r.actual}")
        if r.error:
            print(f"  error: {r.error}")
    passed = sum(1 for r in results if r.ok)
    print("-" * (width + 40))
    print(f"{passed}/{len(results)} passed")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Pine demo scenario harness (task 18)")
    parser.add_argument("--live", action="store_true", help="Hit live GoPlus/Etherscan/RDAP where applicable")
    parser.add_argument("--json", action="store_true", help="Print machine-readable JSON")
    parser.add_argument("scenarios", nargs="*", help="Subset of scenario names (default: all ten)")
    args = parser.parse_args(argv)

    # Ensure price overrides from a previous demo don't leak into classify tests.
    prices._overrides.clear()

    results = asyncio.run(run_all(live=args.live, names=args.scenarios or None))
    if args.json:
        print(json.dumps([r.as_dict() for r in results], indent=2, default=str))
    else:
        mode = "LIVE" if args.live else "OFFLINE"
        print(f"Pine scenario harness ({mode})\n")
        _print_table(results)
    return 0 if all(r.ok for r in results) else 1


if __name__ == "__main__":
    sys.exit(main())
