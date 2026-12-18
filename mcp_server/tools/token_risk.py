"""check_token_risk: safety facts about a token contract. Facts only, no verdict.

GoPlus (token security), DexScreener (liquidity, pair age) and Etherscan V2
(source verified?) are called in parallel. Each source can fail on its own: the
result then lists it in `missing_sources`, and risk_verdict treats that as
CAUTION, never SAFE. Successful API answers are cached in memory for 60 s.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
import time
from datetime import datetime, timezone
from typing import Any

import httpx

from mcp_server import config

# httpx logs full request URLs at INFO, and the Etherscan URL carries the API key.
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)

CACHE_TTL_S = 60.0

GOPLUS_URL = "https://api.gopluslabs.io/api/v1/token_security/{chain_id}"
# token-pairs/v1 lists every pool the token is in; tokens/v1 can return just one small pool.
DEXSCREENER_URL = "https://api.dexscreener.com/token-pairs/v1/{slug}/{address}"
ETHERSCAN_URL = "https://api.etherscan.io/v2/api"

SOURCES = ("goplus", "dexscreener", "etherscan")

# chain name -> (EVM chain id used by GoPlus + Etherscan, DexScreener slug)
CHAINS: dict[str, tuple[str, str]] = {
    "ethereum": ("1", "ethereum"),
    "bsc": ("56", "bsc"),
    "polygon": ("137", "polygon"),
    "base": ("8453", "base"),
    "arbitrum": ("42161", "arbitrum"),
    "optimism": ("10", "optimism"),
    "avalanche": ("43114", "avalanche"),
}
_ALIASES = {
    "eth": "ethereum", "mainnet": "ethereum", "bnb": "bsc", "binance": "bsc", "matic": "polygon",
    "arb": "arbitrum", "op": "optimism", "avax": "avalanche",
    **{chain_id: name for name, (chain_id, _) in CHAINS.items()},
}

# GoPlus fields where "1" is good news; left out of raw_flags.
_POSITIVE_FLAGS = {"is_open_source", "is_in_dex", "is_in_cex", "trust_list"}

_ADDRESS = re.compile(r"^0x[0-9a-fA-F]{40}$")


class SourceError(Exception):
    """A data source failed; the message is safe to show (never contains a key or URL)."""


def resolve_chain(chain: str) -> str | None:
    key = str(chain).strip().lower()
    key = _ALIASES.get(key, key)
    return key if key in CHAINS else None


def _cache_path(key: str):
    safe = re.sub(r"[^a-zA-Z0-9_.-]", "_", key)
    return config.CACHE_DIR / "token_risk" / f"{safe}.json"


def _read_cache(key: str) -> dict[str, Any] | None:
    """Return cached facts if written less than CACHE_TTL_S ago."""
    path = _cache_path(key)
    if not path.exists():
        return None
    try:
        entry = json.loads(path.read_text())
    except (OSError, json.JSONDecodeError):
        return None
    if time.time() - entry.get("cached_at", 0) >= CACHE_TTL_S:
        return None
    return entry.get("facts")


def _write_cache(key: str, facts: dict[str, Any]) -> None:
    path = _cache_path(key)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"cached_at": time.time(), "facts": facts}, indent=2))
    except OSError:
        pass


async def _get_json(source: str, url: str, params: dict[str, Any] | None = None) -> Any:
    try:
        async with httpx.AsyncClient(timeout=config.HTTP_TIMEOUT_S) as client:
            resp = await client.get(url, params=params, headers={"accept": "application/json"})
    except httpx.TimeoutException:
        raise SourceError(f"{source} timed out after {config.HTTP_TIMEOUT_S:g}s") from None
    except httpx.HTTPError as exc:
        raise SourceError(f"{source} request failed ({type(exc).__name__})") from None
    if resp.status_code == 429:
        raise SourceError(f"{source} rate limit hit (HTTP 429)")
    if resp.status_code >= 400:
        raise SourceError(f"{source} returned HTTP {resp.status_code}")
    try:
        return resp.json()
    except ValueError:
        raise SourceError(f"{source} returned a response that isn't JSON") from None


def _flag(value: Any) -> bool | None:
    """GoPlus sends "1"/"0"; missing or empty means it didn't report the flag."""
    if value in ("1", 1, True):
        return True
    if value in ("0", 0, False):
        return False
    return None


def _num(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _pct(value: Any) -> float | None:
    """GoPlus tax is a fraction as a string ('0.05' = 5%)."""
    n = _num(value)
    return round(n * 100, 2) if n is not None else None


async def _goplus(chain_id: str, address: str) -> dict[str, Any]:
    data = await _get_json("goplus", GOPLUS_URL.format(chain_id=chain_id), {"contract_addresses": address})
    if not isinstance(data, dict) or data.get("code") != 1:
        msg = data.get("message") if isinstance(data, dict) else None
        raise SourceError(f"goplus error: {msg or 'unexpected response'}")
    row = (data.get("result") or {}).get(address.lower())
    if not row:
        raise SourceError("goplus has no data for this contract on this chain")
    holders = _num(row.get("holder_count"))
    raw_flags = sorted(k for k, v in row.items() if v == "1" and k not in _POSITIVE_FLAGS)
    return {
        "token_name": row.get("token_name") or None,
        "token_symbol": row.get("token_symbol") or None,
        "honeypot": _flag(row.get("is_honeypot")),
        "cannot_sell_all": _flag(row.get("cannot_sell_all")),
        "owner_can_reclaim": _flag(row.get("can_take_back_ownership")),
        "owner_can_change_balance": _flag(row.get("owner_change_balance")),
        "hidden_owner": _flag(row.get("hidden_owner")),
        "owner_can_mint": _flag(row.get("is_mintable")),
        "transfers_pausable": _flag(row.get("transfer_pausable")),
        "tax_changeable": _flag(row.get("slippage_modifiable")),
        "buy_tax_pct": _pct(row.get("buy_tax")),
        "sell_tax_pct": _pct(row.get("sell_tax")),
        "is_proxy": _flag(row.get("is_proxy")),
        "goplus_open_source": _flag(row.get("is_open_source")),
        "goplus_trust_list": _flag(row.get("trust_list")),
        "holder_count": int(holders) if holders is not None else None,
        "raw_flags": raw_flags,
    }


async def _dexscreener(slug: str, address: str) -> dict[str, Any]:
    data = await _get_json("dexscreener", DEXSCREENER_URL.format(slug=slug, address=address))
    if not isinstance(data, list):
        raise SourceError("dexscreener returned an unexpected response")
    if not data:
        return {"pairs_found": 0, "liquidity_usd": None, "pair_age_days": None, "main_dex": None}
    # The most liquid pool is where a holder would actually sell.
    main = max(data, key=lambda p: (p.get("liquidity") or {}).get("usd") or 0)
    created_ms = main.get("pairCreatedAt")
    age_days = None
    if isinstance(created_ms, (int, float)):
        age_days = round((time.time() * 1000 - created_ms) / 86_400_000, 1)
    return {
        "pairs_found": len(data),
        "liquidity_usd": (main.get("liquidity") or {}).get("usd"),
        "pair_age_days": age_days,
        "main_dex": main.get("dexId"),
    }


async def _etherscan(chain_id: str, address: str) -> dict[str, Any]:
    key = config.ETHERSCAN_API_KEY
    if not key:
        raise SourceError("etherscan skipped: ETHERSCAN_API_KEY is not set")
    params = {"chainid": chain_id, "module": "contract", "action": "getsourcecode", "address": address, "apikey": key}
    data = await _get_json("etherscan", ETHERSCAN_URL, params)
    if not isinstance(data, dict) or data.get("status") != "1":
        detail = data.get("result") if isinstance(data, dict) else None
        raise SourceError(f"etherscan error: {detail if isinstance(detail, str) else 'unexpected response'}")
    row = (data.get("result") or [{}])[0]
    return {
        "contract_verified": bool(row.get("SourceCode")),
        "contract_name": row.get("ContractName") or None,
    }


async def _cached(source: str, chain: str, address: str, fetch) -> dict[str, Any]:
    """Successful answers are reused for CACHE_TTL_S; failures are never cached."""
    key = f"{source}_{chain}_{address.lower()}"
    cached = _read_cache(key)
    if cached is not None:
        return cached
    facts = await fetch()
    _write_cache(key, facts)
    return facts


async def check_token_risk(address: str, chain: str = "ethereum") -> dict[str, Any]:
    """Collect safety facts about a token contract (facts only, no verdict).

    Use when the user mentions or shows a token / contract address (airdrop, new coin,
    "is this legit?"). address: the 0x… token contract. chain: ethereum (default), bsc,
    polygon, base, arbitrum, optimism or avalanche, by name or chain id ("1", "8453").
    Returns honeypot / tax / owner-power flags (GoPlus), liquidity and pair age
    (DexScreener) and whether the source code is verified (Etherscan). If a source
    fails, the others are still returned and it is listed in missing_sources.
    Pass the whole result to risk_verdict for SAFE / CAUTION / DANGER.
    """
    name = resolve_chain(chain)
    address = str(address).strip()
    if name is None:
        return {"ok": False, "chain": chain, "address": address,
                "error": f"Unsupported chain '{chain}'. Supported: {', '.join(CHAINS)}"}
    if not _ADDRESS.match(address):
        return {"ok": False, "chain": name, "address": address,
                "error": "address must be a 0x contract address with 40 hex characters"}

    chain_id, slug = CHAINS[name]
    fetchers = {
        "goplus": lambda: _goplus(chain_id, address),
        "dexscreener": lambda: _dexscreener(slug, address),
        "etherscan": lambda: _etherscan(chain_id, address),
    }
    results = await asyncio.gather(
        *(_cached(src, name, address, fetchers[src]) for src in SOURCES), return_exceptions=True
    )

    facts: dict[str, Any] = {}
    sources: list[str] = []
    errors: dict[str, str] = {}
    for src, result in zip(SOURCES, results):
        if isinstance(result, SourceError):
            errors[src] = str(result)
        elif isinstance(result, Exception):
            errors[src] = f"{src} failed ({type(result).__name__})"
        else:
            facts.update(result)
            sources.append(src)

    if not sources:
        return {"ok": False, "chain": name, "address": address,
                "error": "all data sources failed", "errors": errors, "missing_sources": list(SOURCES)}
    return {
        "ok": True,
        "chain": name,
        "address": address,
        **facts,
        "sources": sources,
        "missing_sources": [s for s in SOURCES if s not in sources],
        "errors": errors,
        "source": "+".join(sources),
        "fetched_at": datetime.now(timezone.utc).isoformat(),
    }
