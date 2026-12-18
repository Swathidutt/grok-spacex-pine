"""End-to-end HTTP tests for the Pine MCP server (offline)."""

from __future__ import annotations

import json
import socket
import threading
import time
from typing import Any

import httpx
import pytest
import uvicorn
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client

from mcp_server import config
from mcp_server import server as server_mod
from mcp_server.tools import prices

TEST_TOKEN = "test-pine-token-offline"


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


@pytest.fixture(scope="module")
def pine_server():
    """One uvicorn process for the module — FastMCP session manager can only .run() once."""
    old_token = config.PINE_TOKEN
    old_demo = config.DEMO_MODE
    config.PINE_TOKEN = TEST_TOKEN
    config.DEMO_MODE = "live"

    async def fake_get_json(path: str, params: dict[str, Any]) -> Any:
        if path == "/simple/price":
            cg_id = params["ids"]
            return {
                cg_id: {
                    "usd": 1.0,
                    "usd_24h_change": 0.0,
                    "usd_market_cap": 1.0,
                    "usd_24h_vol": 1.0,
                    "last_updated_at": 1_710_000_000,
                }
            }
        raise AssertionError(f"unexpected network call in server test: {path}")

    old_get_json = prices._get_json
    prices._get_json = fake_get_json  # type: ignore[assignment]

    # Fresh session manager so lifespan can start (module may have been imported elsewhere).
    server_mod.mcp._session_manager = None
    app = server_mod.build_app()
    port = _free_port()
    assert port != 8000

    uv_config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
    uv_server = uvicorn.Server(uv_config)
    thread = threading.Thread(target=uv_server.run, daemon=True)
    thread.start()

    deadline = time.time() + 10
    while not uv_server.started:
        if time.time() > deadline:
            uv_server.should_exit = True
            thread.join(timeout=2)
            config.PINE_TOKEN = old_token
            config.DEMO_MODE = old_demo
            prices._get_json = old_get_json
            raise RuntimeError("uvicorn failed to start")
        time.sleep(0.01)

    base = f"http://127.0.0.1:{port}"
    try:
        yield {"base": base, "token": TEST_TOKEN, "port": port}
    finally:
        uv_server.should_exit = True
        thread.join(timeout=5)
        config.PINE_TOKEN = old_token
        config.DEMO_MODE = old_demo
        prices._get_json = old_get_json
        server_mod.mcp._session_manager = None


@pytest.mark.anyio
async def test_health_open_lists_get_price(pine_server):
    async with httpx.AsyncClient() as client:
        resp = await client.get(f"{pine_server['base']}/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["ok"] is True
    assert "get_price" in body["tools"]


@pytest.mark.anyio
async def test_mcp_requires_token(pine_server):
    async with httpx.AsyncClient() as client:
        resp = await client.post(f"{pine_server['base']}/mcp")
    assert resp.status_code == 401


@pytest.mark.anyio
async def test_query_param_token_auth(pine_server):
    async with httpx.AsyncClient() as client:
        bad = await client.get(f"{pine_server['base']}/demo/price-override")
        assert bad.status_code == 401
        ok = await client.get(
            f"{pine_server['base']}/demo/price-override",
            params={"token": pine_server["token"]},
        )
    assert ok.status_code == 200
    assert "overrides" in ok.json()


@pytest.mark.anyio
async def test_mcp_client_tools_and_override(pine_server):
    base = pine_server["base"]
    token = pine_server["token"]
    headers = {"Authorization": f"Bearer {token}"}

    async with httpx.AsyncClient() as client:
        override_resp = await client.post(
            f"{base}/demo/price-override",
            headers=headers,
            json={"asset": "USDC", "price": 0.9, "change_24h_pct": -10},
        )
    assert override_resp.status_code == 200
    assert override_resp.json()["ok"] is True

    mcp_url = f"{base}/mcp"
    async with streamablehttp_client(mcp_url, headers=headers) as (read, write, _):
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools = await session.list_tools()
            names = [t.name for t in tools.tools]
            assert "get_price" in names

            result = await session.call_tool("get_price", {"asset": "USDC"})
            if result.structuredContent is not None:
                payload = result.structuredContent
            else:
                payload = json.loads(result.content[0].text)

            assert payload["ok"] is True
            assert payload["price"] == 0.9
            assert payload["source"] == "demo-simulation"
