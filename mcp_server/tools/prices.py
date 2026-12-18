"""get_price: current or historical price of a crypto asset, from CoinGecko.

Every successful live answer is written to mcp_server/cache/prices/ so that
DEMO_MODE=replay (and live mode when CoinGecko is down or rate-limited) can
still answer. Demo overrides let the monitor's "simulate crash" button change
what Pine sees, and are always labelled source="demo-simulation".
"""

from __future__ import annotations

import json
import re
import time
from datetime import date, datetime, timezone
from typing import Any

import httpx

from mcp_server import config

SYMBOL_TO_ID = {
    "btc": "bitcoin",
    "eth": "ethereum",
    "weth": "weth",
    "steth": "staked-ether",
    "wbtc": "wrapped-bitcoin",
    "usdc": "usd-coin",
    "usdt": "tether",
    "dai": "dai",
    "usde": "ethena-usde",
    "frax": "frax",
    "sol": "solana",
    "bnb": "binancecoin",
    "xrp": "ripple",
    "ada": "cardano",
    "doge": "dogecoin",
    "avax": "avalanche-2",
    "link": "chainlink",
    "dot": "polkadot",
    "pol": "polygon-ecosystem-token",
    "matic": "matic-network",
    "arb": "arbitrum",
    "op": "optimism",
    "uni": "uniswap",
    "aave": "aave",
    "ltc": "litecoin",
    "trx": "tron",
    "ton": "the-open-network",
    "shib": "shiba-inu",
    "pepe": "pepe",
}

NAME_TO_ID = {
    "bitcoin": "bitcoin",
    "ethereum": "ethereum",
    "ether": "ethereum",
    "usd coin": "usd-coin",
    "usdcoin": "usd-coin",
    "tether": "tether",
    "solana": "solana",
    "dogecoin": "dogecoin",
    "cardano": "cardano",
    "ripple": "ripple",
}

ID_TO_SYMBOL = {v: k.upper() for k, v in SYMBOL_TO_ID.items()}

ID_TO_NAME = {
    "bitcoin": "Bitcoin",
    "ethereum": "Ethereum",
    "weth": "Wrapped Ether",
    "staked-ether": "Lido Staked Ether",
    "wrapped-bitcoin": "Wrapped Bitcoin",
    "usd-coin": "USD Coin",
    "tether": "Tether",
    "dai": "Dai",
    "ethena-usde": "Ethena USDe",
    "solana": "Solana",
    "binancecoin": "BNB",
    "ripple": "XRP",
    "dogecoin": "Dogecoin",
    "cardano": "Cardano",
}

ADDRESS_RE = re.compile(r"^0x[a-fA-F0-9]{40}$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

_overrides: dict[str, dict[str, Any]] = {}
_search_cache: dict[str, tuple[str, str, str]] = {}


class PriceError(Exception):
    pass


def _base_url_and_headers() -> tuple[str, dict[str, str]]:
    key = config.COINGECKO_API_KEY
    if key and config.COINGECKO_API_PLAN == "pro":
        return "https://pro-api.coingecko.com/api/v3", {"x-cg-pro-api-key": key}
    headers = {"x-cg-demo-api-key": key} if key else {}
    return "https://api.coingecko.com/api/v3", headers


async def _get_json(path: str, params: dict[str, Any]) -> Any:
    base, headers = _base_url_and_headers()
    headers["accept"] = "application/json"
    async with httpx.AsyncClient(timeout=config.HTTP_TIMEOUT_S) as client:
        resp = await client.get(f"{base}{path}", params=params, headers=headers)
    if resp.status_code == 429:
        raise PriceError("CoinGecko rate limit hit (HTTP 429)")
    if resp.status_code == 401 and "10012" in resp.text:
        raise PriceError("CoinGecko's free plan only has historical prices for the past 365 days")
    if resp.status_code >= 400:
        raise PriceError(f"CoinGecko HTTP {resp.status_code}: {resp.text[:200]}")
    return resp.json()


def _cache_path(key: str):
    safe = re.sub(r"[^a-zA-Z0-9_.-]", "_", key)
    return config.CACHE_DIR / "prices" / f"{safe}.json"


def _read_cache(key: str) -> dict[str, Any] | None:
    path = _cache_path(key)
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text())
    except (OSError, json.JSONDecodeError):
        return None


def _write_cache(key: str, result: dict[str, Any]) -> None:
    path = _cache_path(key)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(result, indent=2))
    except OSError:
        pass


def _iso(ts: float | int | None) -> str | None:
    if not ts:
        return None
    return datetime.fromtimestamp(ts, tz=timezone.utc).isoformat()


async def _resolve(asset: str) -> tuple[str, str, str]:
    """Return (coingecko_id, symbol, name) for a symbol, name or CoinGecko id."""
    q = asset.strip().lower()
    if not q:
        raise PriceError("asset is empty")
    cg_id = SYMBOL_TO_ID.get(q) or NAME_TO_ID.get(q) or (q if q in ID_TO_SYMBOL else None)
    if cg_id:
        symbol = q.upper() if q in SYMBOL_TO_ID else ID_TO_SYMBOL.get(cg_id, cg_id.upper())
        return cg_id, symbol, ID_TO_NAME.get(cg_id, cg_id.replace("-", " ").title())
    if q in _search_cache:
        return _search_cache[q]

    cached = _read_cache(f"search_{q}")
    try:
        data = await _get_json("/search", {"query": q})
        coins = data.get("coins") or []
        exact = [c for c in coins if c.get("symbol", "").lower() == q or c.get("id") == q]
        pick = (exact or coins or [None])[0]
        if not pick:
            raise PriceError(f"No CoinGecko asset found for '{asset}'")
        resolved = (pick["id"], pick.get("symbol", "").upper(), pick.get("name", pick["id"]))
        _write_cache(f"search_{q}", {"resolved": list(resolved)})
    except (PriceError, httpx.HTTPError):
        if not cached:
            raise
        resolved = tuple(cached["resolved"])
    _search_cache[q] = resolved
    return resolved


async def _live_current(cg_id: str, symbol: str, name: str, vs: str) -> dict[str, Any]:
    data = await _get_json(
        "/simple/price",
        {
            "ids": cg_id,
            "vs_currencies": vs,
            "include_market_cap": "true",
            "include_24hr_vol": "true",
            "include_24hr_change": "true",
            "include_last_updated_at": "true",
        },
    )
    row = data.get(cg_id)
    if not row or vs not in row:
        raise PriceError(f"CoinGecko has no {vs.upper()} price for '{cg_id}'")
    return {
        "asset": symbol,
        "coingecko_id": cg_id,
        "name": name,
        "vs_currency": vs,
        "price": row[vs],
        "change_24h_pct": row.get(f"{vs}_24h_change"),
        "market_cap": row.get(f"{vs}_market_cap"),
        "volume_24h": row.get(f"{vs}_24h_vol"),
        "as_of": _iso(row.get("last_updated_at")),
    }


async def _live_contract(address: str, chain: str, vs: str) -> dict[str, Any]:
    addr = address.lower()
    data = await _get_json(
        f"/simple/token_price/{chain}",
        {
            "contract_addresses": addr,
            "vs_currencies": vs,
            "include_market_cap": "true",
            "include_24hr_vol": "true",
            "include_24hr_change": "true",
            "include_last_updated_at": "true",
        },
    )
    row = data.get(addr)
    if not row or vs not in row:
        raise PriceError(f"CoinGecko has no price for contract {address} on {chain}")
    return {
        "asset": address,
        "coingecko_id": None,
        "name": None,
        "chain": chain,
        "vs_currency": vs,
        "price": row[vs],
        "change_24h_pct": row.get(f"{vs}_24h_change"),
        "market_cap": row.get(f"{vs}_market_cap"),
        "volume_24h": row.get(f"{vs}_24h_vol"),
        "as_of": _iso(row.get("last_updated_at")),
    }


async def _live_history(cg_id: str, symbol: str, name: str, vs: str, day: date) -> dict[str, Any]:
    data = await _get_json(
        f"/coins/{cg_id}/history",
        {"date": day.strftime("%d-%m-%Y"), "localization": "false"},
    )
    market = data.get("market_data") or {}
    price = (market.get("current_price") or {}).get(vs)
    if price is None:
        raise PriceError(f"CoinGecko has no {vs.upper()} price for '{cg_id}' on {day.isoformat()}")
    return {
        "asset": symbol,
        "coingecko_id": cg_id,
        "name": data.get("name", name),
        "vs_currency": vs,
        "price": price,
        "change_24h_pct": None,
        "market_cap": (market.get("market_cap") or {}).get(vs),
        "volume_24h": (market.get("total_volume") or {}).get(vs),
        "as_of": f"{day.isoformat()}T00:00:00+00:00",
    }


async def get_price(
    asset: str,
    vs_currency: str = "usd",
    date: str | None = None,
    chain: str = "ethereum",
) -> dict[str, Any]:
    """Get the current (or historical) market price of a crypto asset from CoinGecko.

    Args:
        asset: Ticker symbol ("ETH", "USDC"), coin name ("bitcoin") or CoinGecko id
            ("usd-coin"). A 0x contract address also works for current prices.
        vs_currency: Quote currency, e.g. "usd" or "eur". Defaults to "usd".
        date: Optional day in YYYY-MM-DD format for a historical price (00:00 UTC).
            Leave empty for the latest price.
        chain: CoinGecko platform id, only used with a contract address. Defaults to "ethereum".

    Returns a JSON object with price, change_24h_pct, market_cap, volume_24h, as_of
    and source ("coingecko-live", "cache" or "demo-simulation"). On failure it
    returns {"ok": false, "error": ...}. This is market data only, never advice.
    """
    vs = (vs_currency or "usd").strip().lower()
    try:
        day = None
        if date:
            if not DATE_RE.match(date.strip()):
                raise PriceError("date must be in YYYY-MM-DD format")
            day = datetime.strptime(date.strip(), "%Y-%m-%d").date()
            if day > datetime.now(timezone.utc).date():
                raise PriceError("date is in the future")

        is_contract = bool(ADDRESS_RE.match(asset.strip()))
        if is_contract:
            if day:
                raise PriceError("historical prices by contract address are not supported; use a symbol or CoinGecko id")
            cg_id, symbol, name = None, asset.strip(), None
            cache_key = f"contract_{chain}_{asset.strip().lower()}_{vs}"
        else:
            cg_id, symbol, name = await _resolve(asset)
            cache_key = f"history_{cg_id}_{day.isoformat()}_{vs}" if day else f"current_{cg_id}_{vs}"

            override = _overrides.get(cg_id)
            if override and not day and override["vs_currency"] == vs:
                return {"ok": True, **override, "source": "demo-simulation", "stale": False}
    except PriceError as exc:
        return {"ok": False, "asset": asset, "error": str(exc)}
    except httpx.HTTPError as exc:
        return {"ok": False, "asset": asset, "error": f"Could not reach CoinGecko: {exc.__class__.__name__}"}

    cached = _read_cache(cache_key)
    if config.DEMO_MODE == "replay" and cached:
        return {"ok": True, **cached, "source": "cache", "stale": False}

    try:
        if is_contract:
            result = await _live_contract(asset.strip(), chain, vs)
        elif day:
            result = await _live_history(cg_id, symbol, name, vs, day)
        else:
            result = await _live_current(cg_id, symbol, name, vs)
    except (PriceError, httpx.HTTPError) as exc:
        reason = str(exc) if isinstance(exc, PriceError) else f"Could not reach CoinGecko: {exc.__class__.__name__}"
        if cached:
            return {"ok": True, **cached, "source": "cache", "stale": True, "warning": reason}
        return {"ok": False, "asset": asset, "error": reason}

    result["fetched_at"] = datetime.now(timezone.utc).isoformat()
    _write_cache(cache_key, result)
    return {"ok": True, **result, "source": "coingecko-live", "stale": False}


async def set_price_override(
    asset: str,
    price: float,
    change_24h_pct: float | None = None,
    vs_currency: str = "usd",
    note: str | None = None,
) -> dict[str, Any]:
    """Make get_price report a simulated price for `asset` until cleared (demo only)."""
    cg_id, symbol, name = await _resolve(asset)
    entry = {
        "asset": symbol,
        "coingecko_id": cg_id,
        "name": name,
        "vs_currency": vs_currency.lower(),
        "price": float(price),
        "change_24h_pct": change_24h_pct,
        "market_cap": None,
        "volume_24h": None,
        "as_of": datetime.now(timezone.utc).isoformat(),
        "note": note or "Simulated price for the Pine demo, not live market data.",
        "set_at": time.time(),
    }
    _overrides[cg_id] = entry
    return entry


async def clear_price_override(asset: str | None = None) -> list[str]:
    """Remove one override (or all when asset is None). Returns the cleared CoinGecko ids."""
    if asset is None:
        cleared = list(_overrides)
        _overrides.clear()
        return cleared
    cg_id, _, _ = await _resolve(asset)
    return [cg_id] if _overrides.pop(cg_id, None) else []


def list_price_overrides() -> dict[str, dict[str, Any]]:
    return dict(_overrides)
