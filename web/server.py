"""Pine landing page with a "Call Pine" button.

Run from the repo root:  python -m web.server   ->  http://127.0.0.1:8200
  GET  /        the page (web/index.html)
  POST /token   {"url", "token", "room"}: a LiveKit join token for a fresh room "pine-<id>"
  POST /crash, POST /reset, GET /status   proxied to the monitor on :8100

LIVEKIT_API_SECRET and PINE_TOKEN stay in this process; the browser only gets a
short-lived join token.
"""

from __future__ import annotations

import os
import secrets
from datetime import timedelta
from pathlib import Path

import httpx
import uvicorn
from dotenv import load_dotenv
from livekit import api
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse, Response
from starlette.routing import Route

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")
if os.getenv("PINE_ENV_FILE"):
    load_dotenv(Path(os.environ["PINE_ENV_FILE"]).expanduser())

HOST = "127.0.0.1"
PORT = int(os.getenv("PINE_WEB_PORT", "8200").split("#", 1)[0].strip())
MONITOR_URL = os.getenv("PINE_MONITOR_URL", "http://127.0.0.1:8100").rstrip("/")
ROOM_PREFIX = "pine-"
TOKEN_TTL = timedelta(minutes=30)
INDEX = Path(__file__).resolve().parent / "index.html"


def _env(name: str) -> str:
    return os.getenv(name, "").split("#", 1)[0].strip()


def new_room() -> str:
    """A fresh room per call, so the agent is always dispatched to an empty room."""
    return f"{ROOM_PREFIX}{secrets.token_hex(4)}"


def mint_token(identity: str | None = None, room: str | None = None) -> dict[str, str]:
    """Join token for one room: publish (mic + screen), subscribe and data. Raises KeyError if not configured."""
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
        .to_jwt()
    )
    return {"url": url, "token": jwt, "room": room, "identity": identity}


async def index(_: Request) -> Response:
    return FileResponse(INDEX, media_type="text/html")


async def token(_: Request) -> JSONResponse:
    try:
        return JSONResponse(mint_token(), headers={"Cache-Control": "no-store"})
    except KeyError as exc:
        return JSONResponse({"ok": False, "error": f"missing in .env: {exc.args[0]}"}, status_code=500)


async def _proxy(method: str, path: str, body: bytes = b"") -> JSONResponse:
    headers = {"Content-Type": "application/json"}
    if _env("PINE_TOKEN"):
        headers["Authorization"] = f"Bearer {_env('PINE_TOKEN')}"
    try:
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.request(method, f"{MONITOR_URL}{path}", content=body or None, headers=headers)
        try:
            data = resp.json()
        except ValueError:
            data = {"ok": False, "error": f"monitor returned HTTP {resp.status_code}"}
        return JSONResponse(data, status_code=resp.status_code)
    except httpx.HTTPError as exc:
        return JSONResponse(
            {"ok": False, "error": f"monitor unreachable at {MONITOR_URL} ({exc.__class__.__name__})"}, status_code=502
        )


async def crash(request: Request) -> JSONResponse:
    return await _proxy("POST", "/crash", await request.body())


async def reset(_: Request) -> JSONResponse:
    return await _proxy("POST", "/reset")


async def status(_: Request) -> JSONResponse:
    return await _proxy("GET", "/status")


app = Starlette(
    routes=[
        Route("/", index, methods=["GET"]),
        Route("/token", token, methods=["POST"]),
        Route("/crash", crash, methods=["POST"]),
        Route("/reset", reset, methods=["POST"]),
        Route("/status", status, methods=["GET"]),
    ]
)


if __name__ == "__main__":
    uvicorn.run(app, host=HOST, port=PORT)
