"""Monitor service with the demo crash button.

Run (MCP server must be running):  python -m monitor.app
  POST /crash            body optional: {"scenario": "usdc_depeg" | "eth_crash"}
  POST /reset            clears price overrides and the active incident
  GET  /status           state for the demo page: watching | incident, latest prices, incident
  GET  /scenarios        available crash scenarios

PINE_TOKEN stays server-side: the browser only talks to this service, never to the MCP server.
"""

from __future__ import annotations

import asyncio
import logging
import os
from contextlib import asynccontextmanager
from typing import Any

import uvicorn
from starlette.applications import Starlette
from starlette.middleware import Middleware
from starlette.middleware.cors import CORSMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route

from monitor import incident, pine_client
from monitor.loop import Monitor

log = logging.getLogger("pine.monitor.app")

PORT = int(os.getenv("MONITOR_PORT", "8100").split("#", 1)[0].strip())

SCENARIOS: dict[str, dict[str, Any]] = {
    "usdc_depeg": {
        "asset": "USDC",
        "price": 0.88,
        "change_24h_pct": -12.0,
        "note": "Replay of the March 2023 USDC depeg (simulated for the Pine demo)",
    },
    "eth_crash": {
        "asset": "ETH",
        "drop_pct": -20.0,  # price = current price * 0.8
        "note": "Simulated 20% ETH crash for the Pine demo",
    },
    "eth_soft": {
        "asset": "ETH",
        "drop_pct": -2.0,
        "note": "Small −2% ETH move — under the Olostep scrape threshold (demo)",
    },
}
DEFAULT_SCENARIO = "usdc_depeg"

monitor = Monitor()


def _log_incident(new: dict[str, Any]) -> None:
    # Placeholder until task 17 wires the LiveKit agent: Pine should speak first here.
    log.warning("Pine should call the user now: %s %s at %s", new["asset"], new["event"], new["price"])


monitor.on_incident(_log_incident)


async def crash(request: Request) -> JSONResponse:
    body: dict[str, Any] = {}
    if await request.body():
        try:
            body = await request.json()
        except Exception:  # noqa: BLE001
            return JSONResponse({"ok": False, "error": "body must be JSON"}, status_code=400)
    name = body.get("scenario", DEFAULT_SCENARIO)
    scenario = SCENARIOS.get(name)
    if not scenario:
        return JSONResponse({"ok": False, "error": f"unknown scenario {name!r}", "scenarios": list(SCENARIOS)}, status_code=400)

    try:
        price = scenario.get("price")
        change = scenario.get("change_24h_pct", scenario.get("drop_pct"))
        if price is None:
            current = (await pine_client.get_prices([scenario["asset"]]))[0]
            if not current.get("ok"):
                return JSONResponse({"ok": False, "error": f"no current price: {current.get('error')}"}, status_code=502)
            price = round(current["price"] * (1 + scenario["drop_pct"] / 100), 2)
        override = await pine_client.set_override(scenario["asset"], price, change, scenario["note"])
    except Exception as exc:  # noqa: BLE001 - MCP server down
        return JSONResponse({"ok": False, "error": f"MCP server unreachable: {exc.__class__.__name__}"}, status_code=502)
    if not override.get("ok"):
        return JSONResponse({"ok": False, "error": override.get("error", "override failed")}, status_code=502)

    new = await monitor.check_once()  # detect right away instead of waiting for the next poll
    return JSONResponse({"ok": True, "scenario": name, "override": override.get("override"), "incident": new or incident.get()})


async def reset(_: Request) -> JSONResponse:
    try:
        cleared = await pine_client.clear_overrides()
    except Exception as exc:  # noqa: BLE001
        cleared = {"ok": False, "error": f"MCP server unreachable: {exc.__class__.__name__}"}
    incident.clear()
    monitor.last_readings.clear()  # don't show the crash price until the next poll
    monitor.wake()
    return JSONResponse({"ok": True, "overrides": cleared})


async def status(_: Request) -> JSONResponse:
    active = incident.get()
    return JSONResponse(
        {
            "ok": True,
            "state": "incident" if active else "watching",
            "incident": active,
            "watched_assets": monitor.assets,
            "prices": monitor.last_readings,
            "error": monitor.last_error,
        }
    )


async def scenarios(_: Request) -> JSONResponse:
    return JSONResponse({"default": DEFAULT_SCENARIO, "scenarios": SCENARIOS})


@asynccontextmanager
async def lifespan(_: Starlette):
    task = asyncio.create_task(monitor.run())
    try:
        yield
    finally:
        task.cancel()


app = Starlette(
    routes=[
        Route("/crash", crash, methods=["POST"]),
        Route("/reset", reset, methods=["POST"]),
        Route("/status", status, methods=["GET"]),
        Route("/scenarios", scenarios, methods=["GET"]),
    ],
    middleware=[Middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["GET", "POST"], allow_headers=["*"])],
    lifespan=lifespan,
)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    log.info("monitor on http://127.0.0.1:%s  (MCP server: %s)", PORT, pine_client.BASE_URL)
    uvicorn.run(app, host="127.0.0.1", port=PORT, log_level="info")


if __name__ == "__main__":
    main()
