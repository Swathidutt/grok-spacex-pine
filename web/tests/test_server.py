"""Offline tests for web.server: LiveKit token minting and the monitor proxy."""

from __future__ import annotations

import httpx
import pytest
from livekit import api
from starlette.testclient import TestClient

from web import server

KEY = "APItestkey123"
SECRET = "test-secret-that-must-never-leave-the-server-0123456789"


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("LIVEKIT_URL", "wss://pine-test.livekit.cloud")
    monkeypatch.setenv("LIVEKIT_API_KEY", KEY)
    monkeypatch.setenv("LIVEKIT_API_SECRET", SECRET)
    monkeypatch.setenv("PINE_TOKEN", "pine-token-secret")
    return TestClient(server.app)


def test_index_served(client):
    r = client.get("/")
    assert r.status_code == 200
    assert "Pine" in r.text and "livekit-client" in r.text
    assert "Scenarios" in r.text and "transcript" in r.text.lower()
    assert "voice and video" in r.text.lower()
    assert "Portfolio" in r.text and "Connect portfolio" in r.text


def test_scenarios_catalog(client):
    r = client.get("/scenarios")
    assert r.status_code == 200
    data = r.json()
    assert data["ok"] and data["count"] == 10
    ids = {s["id"] for s in data["scenarios"]}
    assert {"crash", "honeypot", "fake_domain", "eth_crash", "crash_context_skip"} <= ids


def test_portfolio_synthetic_and_connect(client, monkeypatch, tmp_path):
    monkeypatch.setattr(server, "STATE_DIR", tmp_path)
    monkeypatch.setattr(server, "PORTFOLIO_LINK_PATH", tmp_path / "portfolio_link.json")

    r = client.get("/portfolio")
    assert r.status_code == 200
    data = r.json()
    assert data["ok"] and data["mode"] == "synthetic"
    assets = {h["asset"] for h in data["holdings"]}
    assert {"ETH", "USDC", "USDT"} <= assets
    assert data["total_usd"] > 0
    synthetic_holdings = data["holdings"]

    bad = client.post("/portfolio/connect", json={"address": "not-an-address"})
    assert bad.status_code == 400

    addr = "0x1111111111111111111111111111111111111111"
    ok = client.post("/portfolio/connect", json={"address": addr, "label": "Lena main"})
    assert ok.status_code == 200 and ok.json()["mode"] == "linked-stub"

    linked = client.get("/portfolio").json()
    assert linked["mode"] == "linked-stub" and linked["address"] == addr
    # Address stub only — holdings stay on the synthetic demo book.
    assert linked["holdings"] == synthetic_holdings
    assert linked["source"] == "read-only-address-stub"
    assert "synthetic" in linked["note"].lower()
    assert "not live" in linked["note"].lower()

    cleared = client.post("/portfolio/disconnect")
    assert cleared.status_code == 200 and cleared.json()["mode"] == "synthetic"
    assert client.get("/portfolio").json()["mode"] == "synthetic"


def test_run_writes_brief_without_monitor(client, monkeypatch, tmp_path):
    monkeypatch.setattr(server, "BRIEF_PATH", tmp_path / "demo_brief.json")
    monkeypatch.setattr(server, "STATE_DIR", tmp_path)

    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"ok": True, "scenario": "usdc_depeg"})

    _mock_monitor(monkeypatch, handler)
    r = client.post("/run", json={"scenario": "crash", "phone": "+431234"})
    assert r.status_code == 200
    data = r.json()
    assert data["ok"] and data["brief"]["scenario_id"] == "crash"
    assert data["brief"]["phone"] == "+431234"
    assert (tmp_path / "demo_brief.json").exists()


def test_run_unknown_scenario(client):
    r = client.post("/run", json={"scenario": "nope"})
    assert r.status_code == 400


def test_token_returns_url_and_valid_join_token(client):
    r = client.post("/token")
    assert r.status_code == 200
    data = r.json()
    assert data["url"] == "wss://pine-test.livekit.cloud"
    claims = api.TokenVerifier(KEY, SECRET).verify(data["token"])
    assert claims.identity == data["identity"] and claims.identity.startswith("guest-")
    v = claims.video
    assert v.room == data["room"] and v.room.startswith("pine-") and v.room_join
    assert v.can_publish and v.can_subscribe and v.can_publish_data
    assert not v.room_admin and not v.room_create
    assert claims.room_config is not None
    assert len(claims.room_config.agents) == 1
    assert claims.room_config.agents[0].agent_name == "pine"


def test_opening_returns_text(client, monkeypatch, tmp_path):
    monkeypatch.setattr(server, "BRIEF_PATH", tmp_path / "demo_brief.json")
    monkeypatch.setattr(server, "STATE_DIR", tmp_path)
    monkeypatch.setattr(server.incident_state, "get", lambda: None)
    r = client.get("/opening")
    assert r.status_code == 200
    data = r.json()
    assert data["ok"] and "Pine" in data["text"]


def test_token_ttl_is_30_minutes(client):
    import jwt as pyjwt  # installed with livekit-api

    claims = pyjwt.decode(client.post("/token").json()["token"], options={"verify_signature": False})
    assert claims["exp"] - claims["nbf"] == 30 * 60


def test_each_call_gets_a_new_identity_and_room(client):
    a, b = client.post("/token").json(), client.post("/token").json()
    assert a["identity"] != b["identity"]
    assert a["room"] != b["room"]
    assert api.TokenVerifier(KEY, SECRET).verify(b["token"]).video.room == b["room"]


def test_secret_never_in_response(client):
    r = client.post("/token")
    assert SECRET not in r.text
    assert SECRET not in str(r.headers)
    assert "LIVEKIT_API_SECRET" not in r.text
    assert r.headers["cache-control"] == "no-store"


def test_token_missing_config(client, monkeypatch):
    monkeypatch.delenv("LIVEKIT_API_SECRET")
    r = client.post("/token")
    assert r.status_code == 500
    assert "LIVEKIT_API_SECRET" in r.json()["error"]
    assert "token" not in r.json()


def test_get_token_not_allowed(client):
    assert client.get("/token").status_code == 405


def _mock_monitor(monkeypatch, handler):
    mock_client = httpx.AsyncClient(transport=httpx.MockTransport(handler), timeout=20.0)
    monkeypatch.setattr(server, "_http", mock_client)


def test_proxy_forwards_to_monitor_with_server_side_token(client, monkeypatch):
    seen = []

    def handler(req: httpx.Request) -> httpx.Response:
        seen.append((req.method, str(req.url), req.headers.get("authorization"), req.content))
        return httpx.Response(200, json={"ok": True, "state": "watching", "prices": {}})

    _mock_monitor(monkeypatch, handler)
    assert client.get("/status").json()["state"] == "watching"
    assert client.post("/crash", json={"scenario": "eth_crash"}).status_code == 200
    assert client.post("/reset").status_code == 200
    assert [s[:2] for s in seen] == [
        ("GET", "http://127.0.0.1:8100/status"),
        ("POST", "http://127.0.0.1:8100/crash"),
        ("POST", "http://127.0.0.1:8100/reset"),
    ]
    assert all(s[2] == "Bearer pine-token-secret" for s in seen)
    assert b"eth_crash" in seen[1][3]


def test_proxy_reports_monitor_down(client, monkeypatch):
    def handler(req: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=req)

    _mock_monitor(monkeypatch, handler)
    r = client.get("/status")
    assert r.status_code == 502 and "monitor unreachable" in r.json()["error"]
    assert "pine-token-secret" not in r.text
