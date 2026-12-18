"""Smoke-test a running Pine MCP server: list tools and call get_price.

Usage:  python -m mcp_server.smoke_test [URL] [ASSET ...]
URL defaults to http://127.0.0.1:<PINE_PORT>/mcp; PINE_TOKEN from .env is sent as a Bearer header.
"""

from __future__ import annotations

import asyncio
import json
import sys

from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client

from mcp_server import config


async def run(url: str, assets: list[str]) -> None:
    headers = {"Authorization": f"Bearer {config.PINE_TOKEN}"} if config.PINE_TOKEN else {}
    async with streamablehttp_client(url, headers=headers) as (read, write, _):
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools = await session.list_tools()
            print("tools:", [t.name for t in tools.tools])
            for asset in assets:
                result = await session.call_tool("get_price", {"asset": asset})
                payload = result.structuredContent or json.loads(result.content[0].text)
                print(json.dumps(payload, indent=2))


def main() -> None:
    args = sys.argv[1:]
    url = args.pop(0) if args and args[0].startswith("http") else f"http://127.0.0.1:{config.PORT}/mcp"
    asyncio.run(run(url, args or ["ETH", "USDC"]))


if __name__ == "__main__":
    main()
