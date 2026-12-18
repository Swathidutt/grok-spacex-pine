"""Talks to the running Pine MCP server: get_price over MCP, crash hook over HTTP."""

from __future__ import annotations

import json
import os
from typing import Any

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client

from mcp_server import config

BASE_URL = os.getenv("PINE_MCP_BASE_URL", f"http://127.0.0.1:{config.PORT}").rstrip("/")


def _headers() -> dict[str, str]:
    return {"Authorization": f"Bearer {config.PINE_TOKEN}"} if config.PINE_TOKEN else {}


async def get_prices(assets: list[str]) -> list[dict[str, Any]]:
    """Call the get_price tool once per asset through MCP (same path the agent uses)."""
    results = []
    async with streamablehttp_client(f"{BASE_URL}/mcp", headers=_headers()) as (read, write, _):
        async with ClientSession(read, write) as session:
            await session.initialize()
            for asset in assets:
                res = await session.call_tool("get_price", {"asset": asset})
                payload = res.structuredContent or json.loads(res.content[0].text)
                # FastMCP wraps non-object returns as {"result": ...}; get_price returns a dict.
                results.append(payload.get("result", payload) if isinstance(payload, dict) else payload)
    return results


async def set_override(asset: str, price: float, change_24h_pct: float | None, note: str) -> dict[str, Any]:
    async with httpx.AsyncClient(timeout=5) as client:
        r = await client.post(
            f"{BASE_URL}/demo/price-override",
            headers=_headers(),
            json={"asset": asset, "price": price, "change_24h_pct": change_24h_pct, "note": note},
        )
        return r.json()


async def clear_overrides() -> dict[str, Any]:
    async with httpx.AsyncClient(timeout=5) as client:
        r = await client.delete(f"{BASE_URL}/demo/price-override", headers=_headers())
        return r.json()


async def health() -> dict[str, Any]:
    async with httpx.AsyncClient(timeout=3) as client:
        r = await client.get(f"{BASE_URL}/health")
        return r.json()
