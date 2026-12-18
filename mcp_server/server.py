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
from starlette.middleware.cors import CORSMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse

from mcp_server import config
from mcp_server.tools import crash_context, domain, prices, rules, token_risk
from mcp_server.tracing import traced_tool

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

mcp.tool(annotations=READ_ONLY)(traced_tool(prices.get_price))
mcp.tool(annotations=READ_ONLY)(traced_tool(token_risk.check_token_risk))
mcp.tool(annotations=READ_ONLY)(traced_tool(domain.check_domain))
mcp.tool(annotations=READ_ONLY)(traced_tool(crash_context.gather_crash_context))


@traced_tool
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


class AcceptFixMiddleware:
    """Make /mcp usable for browsers + Mazed without hanging.

    - GET without an explicit text/event-stream Accept is almost always a
      browser tab or a Mazed "open URL" probe. Streamable-HTTP would open an
      endless SSE stream (looks like infinite loading) — answer with JSON instead.
    - POST clients that omit Accept / Content-Type get the headers MCP requires.
    - Real MCP clients that GET with Accept: text/event-stream still get SSE.
    """

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or not scope.get("path", "").startswith("/mcp"):
            return await self.app(scope, receive, send)

        method = scope.get("method", "GET")
        accept = ""
        headers_out = []
        for key, value in scope.get("headers", []):
            if key == b"accept":
                accept = value.decode()
            else:
                headers_out.append((key, value))

        # Browser / Mazed probe: don't open a forever SSE stream.
        if method == "GET" and "text/event-stream" not in accept:
            tools = await mcp.list_tools()
            body = {
                "ok": True,
                "server": "pine",
                "transport": "streamable-http",
                "message": "MCP endpoint is up. Agents must POST JSON-RPC here; opening this URL in a browser is only a health check.",
                "tools": [t.name for t in tools],
                "auth": "Authorization: Bearer <PINE_TOKEN>  or  ?token=<PINE_TOKEN>",
                "inspector": 'npx @modelcontextprotocol/inspector --cli <url> --transport http --header "Authorization: Bearer <token>" --method tools/list',
            }
            response = JSONResponse(body)
            await response(scope, receive, send)
            return

        if method == "POST":
            for needed in ("application/json", "text/event-stream"):
                if needed not in accept:
                    accept = f"{accept}, {needed}" if accept else needed
            headers_out.append((b"accept", accept.encode()))
            if not any(k == b"content-type" for k, _ in headers_out):
                headers_out.append((b"content-type", b"application/json"))
            scope = {**scope, "headers": headers_out}
        elif method == "GET":
            # Real SSE client — keep Accept as provided.
            headers_out.append((b"accept", accept.encode()))
            scope = {**scope, "headers": headers_out}

        return await self.app(scope, receive, send)


class TokenAuthMiddleware:
    """Require PINE_TOKEN via `Authorization: Bearer`, `X-Pine-Token` or `?token=`."""

    def __init__(self, app, token: str, open_paths: tuple[str, ...] = ("/health",)):
        self.app = app
        self.token = token
        self.open_paths = open_paths

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        # Browser / Mazed CORS preflight must not require a token — pass through
        # so the inner CORSMiddleware can answer with the right headers.
        if scope.get("method") == "OPTIONS" or scope["path"] in self.open_paths:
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
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["mcp-session-id", "mcp-protocol-version"],
    )
    app = AcceptFixMiddleware(app)
    if config.PINE_TOKEN:
        # Outer wrap so CORS headers still apply on 401s from auth.
        app = TokenAuthMiddleware(app, config.PINE_TOKEN)
    return app


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    auth = "token required" if config.PINE_TOKEN else "NO AUTH (PINE_TOKEN empty)"
    # Bind all interfaces so cloudflared (and LAN peers) can always reach us.
    host = "0.0.0.0" if config.HOST in {"127.0.0.1", "localhost"} else config.HOST
    log.info("Pine MCP on http://%s:%s/mcp (%s, DEMO_MODE=%s)", host, config.PORT, auth, config.DEMO_MODE)
    uvicorn.run(build_app(), host=host, port=config.PORT, log_level="info")


if __name__ == "__main__":
    main()
