"""Pine demo dashboard.

Run from the repo root:  python -m web.server   ->  http://127.0.0.1:8200
  GET  /              dashboard (web/index.html)
  GET  /demo-scam     fake airdrop page for the Scam Shield demo (web/demo-scam.html)
  GET  /scenarios     10 demo scenarios (catalog)
  GET  /portfolio     synthetic demo book, or linked-stub (address saved; holdings still synthetic)
  POST /portfolio/connect   {"address": "0x…"} save read-only address stub (no live balances)
  POST /portfolio/disconnect  clear linked address; back to synthetic demo data
  POST /run           {"scenario": "<id>"} → optional monitor crash + demo brief
  POST /token         LiveKit join token for a fresh room (dispatches named agent)
  GET  /opening       opening report text for the active brief/incident
  POST /crash, /reset, GET /status   proxied to the monitor on :8100
"""

from __future__ import annotations

import json
import os
import secrets
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from datetime import timedelta
from pathlib import Path

import httpx
import uvicorn
from dotenv import load_dotenv
from livekit import api
from livekit.api import RoomAgentDispatch, RoomConfiguration
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse, Response
from starlette.routing import Route

from app.opening import opening_speech
from mcp_server.scenarios.catalog import BASE_PORTFOLIO, CATALOG, get_scenario, list_scenarios
from monitor import incident as incident_state

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")
if os.getenv("PINE_ENV_FILE"):
    load_dotenv(Path(os.environ["PINE_ENV_FILE"]).expanduser())

HOST = "127.0.0.1"
PORT = int(os.getenv("PINE_WEB_PORT", "8200").split("#", 1)[0].strip())
MONITOR_URL = os.getenv("PINE_MONITOR_URL", "http://127.0.0.1:8100").rstrip("/")
AGENT = os.getenv("PINE_AGENT_NAME", "pine").split("#", 1)[0].strip() or "pine"
ROOM_PREFIX = "pine-"
TOKEN_TTL = timedelta(minutes=30)
INDEX = Path(__file__).resolve().parent / "index.html"
DEMO_SCAM = Path(__file__).resolve().parent / "demo-scam.html"
STATE_DIR = ROOT / ".pine_state"
BRIEF_PATH = STATE_DIR / "demo_brief.json"
PORTFOLIO_LINK_PATH = STATE_DIR / "portfolio_link.json"

# Demo USD marks for synthetic holdings when the monitor is down (Lena's pitch numbers).
_DEMO_MARK_USD = {"ETH": 2400.0, "USDC": 1.0, "USDT": 1.0}

# Shared HTTP client for monitor proxy (created in lifespan).
_http: httpx.AsyncClient | None = None


def _eth_address_ok(addr: str) -> bool:
    a = (addr or "").strip()
    if not a.startswith("0x") or len(a) != 42:
        return False
    try:
        int(a[2:], 16)
    except ValueError:
        return False
    return True


def _read_portfolio_link() -> dict | None:
    if not PORTFOLIO_LINK_PATH.exists():
        return None
    try:
        data = json.loads(PORTFOLIO_LINK_PATH.read_text())
    except (OSError, json.JSONDecodeError):
        return None
    addr = (data.get("address") or "").strip()
    return data if _eth_address_ok(addr) else None


def _synthetic_holdings() -> list[dict]:
    out = []
    for row in BASE_PORTFOLIO:
        asset = row["asset"]
        amount = float(row["amount"])
        mark = float(_DEMO_MARK_USD.get(asset, 0.0))
        out.append(
            {
                "asset": asset,
                "label": row.get("label") or asset,
                "amount": amount,
                "mark_usd": mark,
                "value_usd": round(amount * mark, 2),
            }
        )
    return out


def _env(name: str) -> str:
    return os.getenv(name, "").split("#", 1)[0].strip()


def new_room() -> str:
    return f"{ROOM_PREFIX}{secrets.token_hex(4)}"


def mint_token(identity: str | None = None, room: str | None = None) -> dict[str, str]:
    url, key, secret = _env("LIVEKIT_URL"), _env("LIVEKIT_API_KEY"), _env("LIVEKIT_API_SECRET")
    missing = [n for n, v in (("LIVEKIT_URL", url), ("LIVEKIT_API_KEY", key), ("LIVEKIT_API_SECRET", secret)) if not v]
    if missing:
        raise KeyError(", ".join(missing))
    identity = identity or f"guest-{secrets.token_hex(4)}"
    room = room or new_room()
    jwt = (
        api.AccessToken(key, secret)
        .with_identity(identity)
        .with_name("Guest")
        .with_ttl(TOKEN_TTL)
        .with_grants(
            api.VideoGrants(room_join=True, room=room, can_publish=True, can_subscribe=True, can_publish_data=True)
        )
        .with_room_config(RoomConfiguration(agents=[RoomAgentDispatch(agent_name=AGENT)]))
        .to_jwt()
    )
    return {"url": url, "token": jwt, "room": room, "identity": identity}


def _write_brief(scenario: dict, phone: str | None = None) -> dict:
    brief = {
        "scenario_id": scenario["id"],
        "title": scenario["title"],
        "kind": scenario["kind"],
        "portfolio": scenario["portfolio"],
        "situation": scenario["situation"],
        "sources": scenario["sources"],
        "ask_pine": scenario["ask_pine"],
        "phone": phone or None,
        "started_at": datetime.now(timezone.utc).isoformat(),
    }
    STATE_DIR.mkdir(exist_ok=True)
    BRIEF_PATH.write_text(json.dumps(brief, indent=2))
    return brief


async def index(_: Request) -> Response:
    return FileResponse(INDEX, media_type="text/html")


async def demo_scam(_: Request) -> Response:
    """Static fake airdrop page for the Scam Shield demo. No scripts; nothing connects or sends data."""
    return FileResponse(
        DEMO_SCAM,
        media_type="text/html",
        headers={
            # Belt and braces: even if someone edits the page, the browser won't run scripts,
            # submit forms or load anything from elsewhere.
            "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; img-src 'self' data:; form-action 'none'; base-uri 'none'",
            "X-Robots-Tag": "noindex, nofollow",
            "Cache-Control": "no-store",
        },
    )


async def token(_: Request) -> JSONResponse:
    try:
        return JSONResponse(mint_token(), headers={"Cache-Control": "no-store"})
    except KeyError as exc:
        return JSONResponse({"ok": False, "error": f"missing in .env: {exc.args[0]}"}, status_code=500)


async def scenarios(_: Request) -> JSONResponse:
    return JSONResponse({"ok": True, "count": len(CATALOG), "scenarios": list_scenarios()})


async def portfolio_get(_: Request) -> JSONResponse:
    """Dashboard portfolio card: synthetic Lena holdings by default; optional read-only address link."""
    link = _read_portfolio_link()
    holdings = _synthetic_holdings()
    total = round(sum(h["value_usd"] for h in holdings), 2)
    if link:
        return JSONResponse(
            {
                "ok": True,
                "mode": "linked-stub",
                "source": "read-only-address-stub",
                "address": link["address"],
                "label": link.get("label") or "Linked wallet",
                "holdings": holdings,
                "total_usd": total,
                "note": (
                    "Address saved for the demo UI only. Holdings remain Lena’s synthetic book — "
                    "not live on-chain balances."
                ),
                "connect_ready": True,
            }
        )
    return JSONResponse(
        {
            "ok": True,
            "mode": "synthetic",
            "source": "demo",
            "address": None,
            "label": "Lena · demo portfolio",
            "holdings": holdings,
            "total_usd": total,
            "note": "Synthetic pitch data. Save a read-only address to label the demo book — balances stay synthetic.",
            "connect_ready": True,
        }
    )


async def portfolio_connect(request: Request) -> JSONResponse:
    try:
        body = await request.json()
    except Exception:  # noqa: BLE001
        return JSONResponse({"ok": False, "error": "body must be JSON"}, status_code=400)
    address = (body.get("address") or "").strip()
    if not _eth_address_ok(address):
        return JSONResponse(
            {"ok": False, "error": "address must be a 0x-prefixed 40-hex Ethereum address"},
            status_code=400,
        )
    label = (body.get("label") or "Linked wallet").strip() or "Linked wallet"
    STATE_DIR.mkdir(exist_ok=True)
    payload = {
        "address": address,
        "label": label,
        "linked_at": datetime.now(timezone.utc).isoformat(),
        "read_only": True,
    }
    PORTFOLIO_LINK_PATH.write_text(json.dumps(payload, indent=2))
    return JSONResponse({"ok": True, "mode": "linked-stub", "address": address, "label": label, "read_only": True})


async def portfolio_disconnect(_: Request) -> JSONResponse:
    PORTFOLIO_LINK_PATH.unlink(missing_ok=True)
    return JSONResponse({"ok": True, "mode": "synthetic"})


async def _proxy(method: str, path: str, body: bytes = b"") -> JSONResponse:
    headers = {"Content-Type": "application/json"}
    if _env("PINE_TOKEN"):
        headers["Authorization"] = f"Bearer {_env('PINE_TOKEN')}"
    client = _http
    own = False
    if client is None:
        client = httpx.AsyncClient(timeout=20.0)
        own = True
    try:
        try:
            resp = await client.request(method, f"{MONITOR_URL}{path}", content=body or None, headers=headers)
        except httpx.HTTPError as exc:
            return JSONResponse(
                {"ok": False, "error": f"monitor unreachable at {MONITOR_URL} ({exc.__class__.__name__})"},
                status_code=502,
            )
        try:
            data = resp.json()
        except ValueError:
            data = {"ok": False, "error": f"monitor returned HTTP {resp.status_code}"}
        return JSONResponse(data, status_code=resp.status_code)
    finally:
        if own:
            await client.aclose()


async def crash(request: Request) -> JSONResponse:
    return await _proxy("POST", "/crash", await request.body())


async def reset(_: Request) -> JSONResponse:
    BRIEF_PATH.unlink(missing_ok=True)
    return await _proxy("POST", "/reset")


async def status(_: Request) -> JSONResponse:
    return await _proxy("GET", "/status")


async def run_scenario(request: Request) -> JSONResponse:
    """Load a catalog scenario, optionally fire the monitor, write a demo brief for the UI/agent."""
    try:
        body = await request.json()
    except Exception:  # noqa: BLE001
        return JSONResponse({"ok": False, "error": "body must be JSON"}, status_code=400)

    scenario_id = (body.get("scenario") or "").strip()
    phone = (body.get("phone") or "").strip() or None
    scenario = get_scenario(scenario_id)
    if not scenario:
        return JSONResponse(
            {"ok": False, "error": f"unknown scenario {scenario_id!r}", "scenarios": list(CATALOG)},
            status_code=400,
        )

    monitor_result = None
    hook = scenario.get("monitor_scenario")
    if hook:
        # Clear any prior incident so /crash opens a fresh one the agent will announce.
        await _proxy("POST", "/reset")
        payload = json.dumps({"scenario": hook}).encode()
        proxied = await _proxy("POST", "/crash", payload)
        monitor_result = json.loads(proxied.body.decode())
        if proxied.status_code >= 400 or monitor_result.get("ok") is False:
            # Still return the brief so the UI can demo without a live monitor.
            brief = _write_brief(scenario, phone)
            return JSONResponse(
                {
                    "ok": True,
                    "scenario": scenario,
                    "brief": brief,
                    "monitor": monitor_result,
                    "warning": "monitor crash hook failed; showing synthetic brief only",
                }
            )

    brief = _write_brief(scenario, phone)
    return JSONResponse({"ok": True, "scenario": scenario, "brief": brief, "monitor": monitor_result})


async def brief(_: Request) -> JSONResponse:
    if not BRIEF_PATH.exists():
        return JSONResponse({"ok": True, "brief": None})
    try:
        return JSONResponse({"ok": True, "brief": json.loads(BRIEF_PATH.read_text())})
    except json.JSONDecodeError:
        return JSONResponse({"ok": False, "error": "corrupt demo brief"}, status_code=500)


async def opening(_: Request) -> JSONResponse:
    brief_data = None
    if BRIEF_PATH.exists():
        try:
            brief_data = json.loads(BRIEF_PATH.read_text())
        except json.JSONDecodeError:
            brief_data = None
    text = opening_speech(brief_data, incident_state.get())
    return JSONResponse({"ok": True, "text": text})


@asynccontextmanager
async def lifespan(_: Starlette):
    global _http
    _http = httpx.AsyncClient(timeout=20.0)
    try:
        yield
    finally:
        await _http.aclose()
        _http = None


app = Starlette(
    routes=[
        Route("/", index, methods=["GET"]),
        Route("/demo-scam", demo_scam, methods=["GET"]),
        Route("/token", token, methods=["POST"]),
        Route("/scenarios", scenarios, methods=["GET"]),
        Route("/portfolio", portfolio_get, methods=["GET"]),
        Route("/portfolio/connect", portfolio_connect, methods=["POST"]),
        Route("/portfolio/disconnect", portfolio_disconnect, methods=["POST"]),
        Route("/run", run_scenario, methods=["POST"]),
        Route("/brief", brief, methods=["GET"]),
        Route("/opening", opening, methods=["GET"]),
        Route("/crash", crash, methods=["POST"]),
        Route("/reset", reset, methods=["POST"]),
        Route("/status", status, methods=["GET"]),
    ],
    lifespan=lifespan,
)


if __name__ == "__main__":
    uvicorn.run(app, host=HOST, port=PORT)
