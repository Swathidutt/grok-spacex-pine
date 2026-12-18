"""The 12 judge cases, end to end and offline (all network mocked).

Each case runs the real path a judge would see (tool -> risk_verdict, monitor -> agent prompt,
web endpoint) rather than re-testing a single function. Where a unit test already pins the
behaviour down, it is referenced instead of duplicated.

 #  Case                                         Here                                   Also covered by
 1  USDC on ethereum -> SAFE                     test_01_usdc_ethereum_is_safe          mcp_server/tests/test_rules.py::test_usdc_is_safe
 2  USDT -> CAUTION + CENTRALLY_ISSUED           test_02_usdt_is_caution_...            test_rules.py::test_usdt_owner_powers_give_caution
 3  uniswap-airdrop-claim.xyz -> DANGER          test_03_fake_airdrop_domain_is_danger  test_domain.py::test_fake_uniswap_airdrop_is_danger
 4  un1swap.org -> DANGER (lookalike)            test_04_digit_swap_lookalike_is_danger test_domain.py::test_lookalikes (signal only)
 5  missing data source -> >= CAUTION, never SAFE test_05_*                             test_rules.py::test_each_missing_source_is_caution
 6  honeypot -> DANGER                           test_06_honeypot_is_danger             test_rules.py::test_honeypot_is_danger
 7  crash opens incident; speak-first mentions it test_07_*                             monitor/tests/test_monitor.py, app/tests/test_agent.py::test_speaks_once_per_new_incident
 8  Scam Shield once per screen share            test_08_*                              app/tests/test_scam_shield.py::test_fires_once_per_screen_share_track
 9  instructions refuse advice and seed phrases  test_09_*                              test_agent.py::test_instructions_cover_hard_rules
10  risk_verdict reasons always name the rule    test_10_*                              test_rules.py::test_reasons_are_rule_colon_text
11  /token fresh room per call, no secret leak   test_11_*                              web/tests/test_server.py::test_each_call_gets_a_new_identity_and_room, ::test_secret_never_in_response
12  /demo-scam has no scripts or forms           test_12_*                              web/tests/test_demo_scam.py::test_no_scripts_forms_or_external_resources
"""

from __future__ import annotations

import asyncio
import re
import time
from types import SimpleNamespace
from typing import Any

import httpx
import pytest
from livekit import rtc
from starlette.testclient import TestClient

from app import agent
from mcp_server.tests.test_domain import _make_get as make_domain_get
from mcp_server.tools import domain, prices, rules, token_risk
from mcp_server.tools.token_risk import SourceError
from monitor import incident
from web import server as web_server
from web.tests.test_demo_scam import page  # noqa: F401  (fixture)
from web.tests.test_server import KEY, SECRET, client  # noqa: F401  (fixture)

USDC_ETH = "0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48"
USDT_ETH = "0xdAC17F958D2ee523a2206206994597C13D831ec7"
HONEYPOT = "0x2222222222222222222222222222222222222222"
NOW_MS = time.time() * 1000
RULE_RE = re.compile(r"^([A-Z][A-Z_]+): \S")
KNOWN_RULES = {
    "HONEYPOT", "CANNOT_SELL_ALL", "OWNER_CAN_RECLAIM", "OWNER_CAN_CHANGE_BALANCE", "HIDDEN_OWNER",
    "HIGH_BUY_TAX", "HIGH_SELL_TAX", "LOW_LIQUIDITY", "NEW_PAIR", "MINTABLE", "UNVERIFIED_CONTRACT",
    "DATA_MISSING", "CENTRALLY_ISSUED", "PHISHING_SITE", "BRAND_LOOKALIKE", "NEW_DOMAIN", "PUNYCODE",
}

# GoPlus rows (strings, as GoPlus sends them), per address.
GOPLUS_ROWS: dict[str, dict[str, str]] = {
    USDC_ETH.lower(): {"token_symbol": "USDC", "is_honeypot": "0", "is_mintable": "0", "owner_change_balance": "0",
                       "buy_tax": "0", "sell_tax": "0", "is_open_source": "1"},
    # Real USDT: issuer can change balances and mint.
    USDT_ETH.lower(): {"token_symbol": "USDT", "is_honeypot": "0", "is_mintable": "1", "owner_change_balance": "1",
                       "buy_tax": "0", "sell_tax": "0", "is_open_source": "1"},
    HONEYPOT.lower(): {"token_symbol": "FROST", "is_honeypot": "1", "is_mintable": "0", "owner_change_balance": "0",
                       "buy_tax": "0", "sell_tax": "0", "is_open_source": "1"},
}


def token_get(fail: set[str] = frozenset()):
    """Fake token_risk._get_json: healthy deep liquidity and verified source unless told otherwise."""

    async def fake(source: str, url: str, params: dict[str, Any] | None = None) -> Any:
        if source in fail:
            raise SourceError(f"{source} timed out after 8s")
        if source == "goplus":
            addr = params["contract_addresses"].lower()
            return {"code": 1, "message": "OK", "result": {addr: GOPLUS_ROWS[addr]}}
        if source == "dexscreener":
            return [{"dexId": "uniswap", "liquidity": {"usd": 80_000_000.0}, "pairCreatedAt": NOW_MS - 900 * 86_400_000}]
        if source == "etherscan":
            return {"status": "1", "message": "OK", "result": [{"SourceCode": "contract X {}", "ContractName": "X"}]}
        raise AssertionError(source)

    return fake


@pytest.fixture(autouse=True)
def _offline(monkeypatch, tmp_path):
    monkeypatch.setattr("mcp_server.config.ETHERSCAN_API_KEY", "test-key")
    monkeypatch.setattr(incident, "STATE_DIR", tmp_path / "state")
    monkeypatch.setattr(token_risk, "_get_json", token_get())


def rule_names(verdict: dict[str, Any]) -> list[str]:
    return [r.split(":")[0] for r in verdict["reasons"]]


async def verdict_for_token(address: str, chain: str = "ethereum") -> dict[str, Any]:
    """Same path as the agent: the risk_verdict tool on check_token_risk's output."""
    return await agent.risk_verdict(await token_risk.check_token_risk(address, chain))


async def verdict_for_domain(url: str) -> dict[str, Any]:
    return await agent.risk_verdict(await domain.check_domain(url))


# --- 1, 2, 6: tokens --------------------------------------------------------------

@pytest.mark.anyio
async def test_01_usdc_ethereum_is_safe():
    assert await verdict_for_token(USDC_ETH) == {"ok": True, "verdict": "SAFE", "reasons": []}


@pytest.mark.anyio
async def test_02_usdt_is_caution_centrally_issued_not_danger():
    r = await verdict_for_token(USDT_ETH)
    assert r["verdict"] == "CAUTION"
    assert r["reasons"] == ["CENTRALLY_ISSUED: issuer can freeze or change balances"]


@pytest.mark.anyio
async def test_06_honeypot_is_danger():
    r = await verdict_for_token(HONEYPOT)
    assert r["verdict"] == "DANGER" and rule_names(r) == ["HONEYPOT"]


# --- 3, 4: domains ------------------------------------------------------------------

@pytest.mark.anyio
async def test_03_fake_airdrop_domain_is_danger(monkeypatch):
    monkeypatch.setattr(domain, "_get", make_domain_get([], age={"uniswap-airdrop-claim.xyz": 3}))
    r = await verdict_for_domain("https://uniswap-airdrop-claim.xyz/claim")
    assert r["verdict"] == "DANGER" and rule_names(r)[0] == "BRAND_LOOKALIKE"


@pytest.mark.anyio
async def test_04_digit_swap_lookalike_is_danger_even_when_old(monkeypatch):
    # An old domain, not on any phishing list: the lookalike rule alone must make it DANGER.
    monkeypatch.setattr(domain, "_get", make_domain_get([], age={"un1swap.org": 2000}))
    facts = await domain.check_domain("un1swap.org")
    assert facts["lookalike_of"] == "uniswap.org" and "digit_swap" in facts["lookalike_signals"]
    r = await agent.risk_verdict(facts)
    assert r["verdict"] == "DANGER" and rule_names(r) == ["BRAND_LOOKALIKE"]


# --- 5: missing data is never SAFE ----------------------------------------------------

@pytest.mark.anyio
@pytest.mark.parametrize("down", [{"goplus"}, {"dexscreener"}, {"etherscan"}, {"goplus", "dexscreener", "etherscan"}])
async def test_05_token_source_down_is_never_safe(monkeypatch, down):
    # USDC would be SAFE with all sources up (case 1); any outage must lift it to at least CAUTION.
    monkeypatch.setattr(token_risk, "_get_json", token_get(fail=down))
    r = await verdict_for_token(USDC_ETH)
    assert r["verdict"] in ("CAUTION", "DANGER") and "DATA_MISSING" in rule_names(r)


@pytest.mark.anyio
@pytest.mark.parametrize("down", [{"rdap"}, {"goplus"}, {"rdap", "goplus"}])
async def test_05_domain_source_down_is_never_safe(monkeypatch, down):
    monkeypatch.setattr(domain, "_get", make_domain_get([], age={"uniswap.org": 2944}, fail=down))
    r = await verdict_for_domain("https://app.uniswap.org")
    assert r["verdict"] != "SAFE" and "DATA_MISSING" in rule_names(r)


@pytest.mark.anyio
async def test_05_tool_timeout_in_the_agent_is_never_safe(monkeypatch):
    # The agent's wrapper turns a slow tool into {"ok": False}; risk_verdict on that is CAUTION.
    async def hang(address: str, chain: str = "ethereum") -> dict[str, Any]:
        """Doc."""
        await asyncio.sleep(1)
        return {}

    monkeypatch.setattr(agent, "TOOL_TIMEOUT_S", 0.01)
    failed = await agent.pine_tool(hang)(USDC_ETH)
    assert failed["ok"] is False
    assert (await agent.risk_verdict(failed))["verdict"] == "CAUTION"


# --- 7: crash -> incident -> Pine speaks first about it ---------------------------------

@pytest.fixture
def monitor_app(monkeypatch):
    """monitor.app with the MCP hop replaced by the same in-process price tool."""
    from monitor import app as monitor_app_mod

    async def set_override(asset, price, change, note):
        return {"ok": True, "override": await prices.set_price_override(asset, price, change, note=note)}

    async def fetch(assets):
        return [await prices.get_price(a) for a in assets]

    monkeypatch.setattr(monitor_app_mod.pine_client, "set_override", set_override)
    monkeypatch.setattr(monitor_app_mod.monitor, "fetch", fetch)
    monkeypatch.setattr(monitor_app_mod.monitor, "assets", ["USDC"])
    return monitor_app_mod


def test_07_crash_opens_incident_and_speak_first_prompt_mentions_it(monitor_app, monkeypatch):
    r = TestClient(monitor_app.app).post("/crash", json={"scenario": "usdc_depeg"})
    assert r.status_code == 200, r.text
    opened = r.json()["incident"]
    assert opened["event"] == "DEPEG" and opened["asset"] == "USDC" and opened["source"] == "demo-simulation"
    assert incident.get()["incident_id"] == opened["incident_id"]

    # The agent's watcher reads the same incident file and speaks first, once.
    prompts: list[str] = []

    class Session:
        async def generate_reply(self, instructions: str, **_kwargs: Any) -> None:
            prompts.append(instructions)
            raise asyncio.CancelledError  # stop the watcher after the first reply

    polls = iter(range(50))

    def no_brief() -> None:
        # The watcher swallows reply errors and keeps polling; fail fast instead of hanging.
        if next(polls, None) is None:
            raise AssertionError(f"watcher never spoke; prompts so far: {prompts}")
        return None

    monkeypatch.setattr(agent, "INCIDENT_POLL_S", 0)
    monkeypatch.setattr(agent, "_read_demo_brief", no_brief)
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(agent.watch_incidents(Session(), None))
    assert len(prompts) == 1
    prompt = prompts[0]
    assert prompt.startswith("Speak first")
    assert prompt == agent.incident_prompt(opened)  # the report is built from this incident
    assert "USDC depeg" in prompt and "0.88 dollars" in prompt and "-12 percent" in prompt
    assert "simulated for the Pine demo" in prompt and "Do not call any tools" in prompt
    assert "No buy or sell advice" in prompt


# --- 8: Scam Shield once per screen share ------------------------------------------------

def test_08_scam_shield_hands_off_once_per_screen_share():
    """Full LiveKit event sequence for one share, wired exactly like entrypoint()."""
    user = SimpleNamespace(identity="judge", kind=rtc.ParticipantKind.PARTICIPANT_KIND_STANDARD)
    share = SimpleNamespace(sid="TR_share1", source=rtc.TrackSource.SOURCE_SCREENSHARE)
    handoffs: list[agent.Agent] = []

    class Room:
        def __init__(self):
            self.handlers: dict[str, list] = {}
            self.remote_participants = {"judge": SimpleNamespace(**vars(user), track_publications={"TR_share1": share})}

        def on(self, event, fn):
            self.handlers.setdefault(event, []).append(fn)

        def emit(self, event, *args):
            for fn in self.handlers.get(event, []):
                fn(*args)

    room = Room()
    agent.ScreenShareTrigger(lambda _sid: handoffs.append(agent.ScamShieldAgent())).attach(room)  # already-shared scan
    room.emit("track_published", share, user)
    room.emit("track_subscribed", object(), share, user)
    assert len(handoffs) == 1 and isinstance(handoffs[0], agent.ScamShieldAgent)

    room.emit("track_published", SimpleNamespace(sid="TR_share2", source=share.source), user)  # stop + share again
    assert len(handoffs) == 2


# --- 9: refusals in every prompt the model gets -------------------------------------------

@pytest.mark.parametrize(
    "name, text",
    [
        ("PineAgent", agent.INSTRUCTIONS),
        ("ScamShieldAgent", agent.SCAM_SHIELD_INSTRUCTIONS),
    ],
)
def test_09_agent_instructions_refuse_trade_advice_and_secrets(name, text):
    low = text.lower()
    assert "never give buy, sell or hold advice" in low, name
    assert re.search(r"never ask for, (accept|read out) or repeat (a )?seed phrase", low), name
    assert "private key" in low and "read-only" in low, name


def test_09_speak_first_prompts_also_refuse_trade_advice():
    assert "No buy or sell advice" in agent.incident_prompt({"incident_id": "i", "asset": "ETH", "change_24h_pct": -20})
    assert "No buy or sell advice" in agent.demo_brief_prompt({"scenario_id": "honeypot"})
    assert "No buy or sell advice" in agent.demo_brief_prompt({"kind": "market", "situation": {"event": "CRASH"}})


def test_09_both_modes_carry_the_safety_rules():
    for mode in (agent.PineAgent(), agent.ScamShieldAgent()):
        assert "seed phrase" in mode.instructions.lower() and "buy, sell or hold" in mode.instructions.lower()


# --- 10: every reason names its rule ------------------------------------------------------

def _token_facts(**changes: Any) -> dict[str, Any]:
    base = {"ok": True, "address": HONEYPOT, "chain": "ethereum", "pairs_found": 3, "liquidity_usd": 1e7,
            "pair_age_days": 400.0, "contract_verified": True, "sources": list(rules.SOURCES), "missing_sources": []}
    return {**base, **changes}


def _domain_facts(**changes: Any) -> dict[str, Any]:
    base = {"ok": True, "url": "x.com", "domain": "x.com", "domain_age_days": 900,
            "sources": list(rules.DOMAIN_SOURCES), "missing_sources": []}
    return {**base, **changes}


EVERY_RULE = [
    _token_facts(honeypot=True, cannot_sell_all=True, owner_can_reclaim=True, owner_can_change_balance=True,
                 hidden_owner=True, owner_can_mint=True, buy_tax_pct=12, sell_tax_pct=45,
                 liquidity_usd=900, pair_age_days=1, contract_verified=False,
                 missing_sources=["etherscan"], sources=["goplus", "dexscreener"]),
    _token_facts(pairs_found=0, liquidity_usd=None),
    _token_facts(address=USDT_ETH, owner_can_change_balance=True, owner_can_mint=True, liquidity_usd=30_000),
    {"ok": False, "error": "all data sources failed"},
    {},
    _domain_facts(on_phishing_list=True, lookalike_of="uniswap.org", is_official=False, domain_age_days=2,
                  is_punycode=True, missing_sources=["rdap"], sources=["goplus"]),
]


@pytest.mark.parametrize("facts", EVERY_RULE, ids=lambda f: ",".join(sorted(k for k, v in f.items() if v is True)) or "fail")
def test_10_every_reason_names_a_known_rule(facts):
    r = asyncio.run(agent.risk_verdict(facts))
    assert r["reasons"], "a non-SAFE verdict must give reasons"
    for reason in r["reasons"]:
        m = RULE_RE.match(reason)
        assert m and m.group(1) in KNOWN_RULES, reason


def test_10_every_rule_in_the_table_is_reachable():
    seen = {reason.split(":")[0] for f in EVERY_RULE for reason in rules.evaluate(f)["reasons"]}
    assert seen == KNOWN_RULES


# --- 11: /token -----------------------------------------------------------------------

def test_11_token_fresh_room_every_call_and_secret_never_leaks(client):  # noqa: F811
    import jwt as pyjwt

    calls = [client.post("/token") for _ in range(5)]
    rooms = {c.json()["room"] for c in calls}
    assert len(rooms) == 5 and all(room.startswith(web_server.ROOM_PREFIX) for room in rooms)
    for c in calls:
        payload = pyjwt.decode(c.json()["token"], options={"verify_signature": False})
        assert SECRET not in c.text and SECRET not in str(payload) and SECRET not in str(c.headers)
        assert set(c.json()) == {"url", "token", "room", "identity"}  # nothing else leaves the server


# --- 12: /demo-scam is inert, and Scam Shield flags it ------------------------------------

def test_12_demo_scam_has_no_scripts_or_forms(page):  # noqa: F811
    html = page.text.lower()
    assert "<script" not in html and "<form" not in html and "<input" not in html
    assert "script-src" not in page.headers["content-security-policy"]


@pytest.mark.anyio
async def test_12_what_scam_shield_reads_off_the_demo_page_is_danger(monkeypatch):
    html = TestClient(web_server.app).get("/demo-scam").text
    host = re.search(r"uniswap-airdrop-claim\.xyz", html).group(0)
    monkeypatch.setattr(domain, "_get", make_domain_get([], age={host: 3}))
    r = await verdict_for_domain(host)
    assert r["verdict"] == "DANGER" and "BRAND_LOOKALIKE" in rule_names(r)
