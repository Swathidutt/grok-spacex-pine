"""Pine MCP server (FastMCP over streamable HTTP).

Run:  python -m mcp_server.server
MCP endpoint:  http://127.0.0.1:8000/mcp   (add ?token=<PINE_TOKEN> or a Bearer header if PINE_TOKEN is set)
"""

from __future__ import annotations

import hmac
import json
import logging
from typing import Any
from urllib.parse import parse_qs

import uvicorn
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from mcp.types import ToolAnnotations
from starlette.requests import Request
from starlette.responses import JSONResponse

from mcp_server import config
from mcp_server.tools import domain, prices, rules, token_risk

log = logging.getLogger("pine")

READ_ONLY = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=True)

mcp = FastMCP(
    "pine",
    instructions=(
        "Pine's crypto safety tools. All tools are read-only and return facts, never "
        "buy/hold/sell advice. Quote tool output instead of guessing numbers."
    ),
    host=config.HOST,
    port=config.PORT,
    stateless_http=True,
    json_response=True,
    # Host-header checks would reject requests arriving through the cloudflared tunnel;
    # access control is the PINE_TOKEN check below instead.
    transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
)

mcp.tool(annotations=READ_ONLY)(prices.get_price)
mcp.tool(annotations=READ_ONLY)(token_risk.check_token_risk)
mcp.tool(annotations=READ_ONLY)(domain.check_domain)


async def risk_verdict(facts: dict[str, Any]) -> dict[str, Any]:
    """Turn check_token_risk or check_domain facts into a SAFE, CAUTION or DANGER verdict.

    Pass the other tool's output unchanged. Fixed rules decide, not an LLM: any DANGER
    rule wins, and a missing data source can never be SAFE. Each reason is
    "RULE_NAME: text". Quote the reasons to the user; never invent a verdict, and never
    turn it into buy/hold/sell advice.
    """
    return rules.evaluate(facts)


mcp.tool(annotations=READ_ONLY)(risk_verdict)


@mcp.custom_route("/health", methods=["GET"])
async def health(_: Request) -> JSONResponse:
    tools = await mcp.list_tools()
    return JSONResponse(
        {
            "ok": True,
            "server": "pine",
            "demo_mode": config.DEMO_MODE,
            "auth": bool(config.PINE_TOKEN),
            "tools": [t.name for t in tools],
            "price_overrides": list(prices.list_price_overrides()),
        }
    )


@mcp.custom_route("/demo/price-override", methods=["GET", "POST", "DELETE"])
async def price_override(request: Request) -> JSONResponse:
    """Demo hook for the monitor's crash button.

    POST {"asset": "USDC", "price": 0.88, "change_24h_pct": -12.0, "note": "..."}
    DELETE {"asset": "USDC"} (or no body to clear all)
    """
    if request.method == "GET":
        return JSONResponse({"overrides": prices.list_price_overrides()})
    body: dict[str, Any] = {}
    raw = await request.body()
    if raw:
        try:
            body = json.loads(raw)
        except json.JSONDecodeError:
            return JSONResponse({"ok": False, "error": "body must be JSON"}, status_code=400)
    try:
        if request.method == "DELETE":
            cleared = await prices.clear_price_override(body.get("asset"))
            return JSONResponse({"ok": True, "cleared": cleared})
        if "asset" not in body or "price" not in body:
            return JSONResponse({"ok": False, "error": "asset and price are required"}, status_code=400)
        entry = await prices.set_price_override(
            body["asset"],
            float(body["price"]),
            body.get("change_24h_pct"),
            body.get("vs_currency", "usd"),
            body.get("note"),
        )
        return JSONResponse({"ok": True, "override": entry})
    except Exception as exc:  # noqa: BLE001 - demo hook should never crash the server
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)


class TokenAuthMiddleware:
    """Require PINE_TOKEN via `Authorization: Bearer`, `X-Pine-Token` or `?token=`."""

    def __init__(self, app, token: str, open_paths: tuple[str, ...] = ("/health",)):
        self.app = app
        self.token = token
        self.open_paths = open_paths

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["path"] in self.open_paths:
            return await self.app(scope, receive, send)
        headers = {k.decode().lower(): v.decode() for k, v in scope.get("headers", [])}
        auth = headers.get("authorization", "")
        supplied = auth[7:].strip() if auth.lower().startswith("bearer ") else ""
        supplied = supplied or headers.get("x-pine-token", "")
        if not supplied:
            query = parse_qs(scope.get("query_string", b"").decode())
            supplied = (query.get("token") or [""])[0]
        if hmac.compare_digest(supplied.encode(), self.token.encode()):
            return await self.app(scope, receive, send)
        response = JSONResponse({"error": "unauthorized: missing or wrong PINE_TOKEN"}, status_code=401)
        await response(scope, receive, send)


def build_app():
    app = mcp.streamable_http_app()
    if config.PINE_TOKEN:
        app = TokenAuthMiddleware(app, config.PINE_TOKEN)
    return app


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    auth = "token required" if config.PINE_TOKEN else "NO AUTH (PINE_TOKEN empty)"
    log.info("Pine MCP on http://%s:%s/mcp (%s, DEMO_MODE=%s)", config.HOST, config.PORT, auth, config.DEMO_MODE)
    uvicorn.run(build_app(), host=config.HOST, port=config.PORT, log_level="info")


if __name__ == "__main__":
    main()
