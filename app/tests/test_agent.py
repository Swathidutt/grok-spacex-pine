"""Offline tests for app.agent: tool wrapper limits and the speak-first incident watcher."""

from __future__ import annotations

import asyncio
import json
from typing import Any

import pytest

from app import agent


def run(coro):
    return asyncio.run(coro)


# --- Tool wrapper -------------------------------------------------------------

def test_tools_keep_names_params_and_docstrings():
    from livekit.agents.llm import utils

    schemas = {s["name"]: s for s in (utils.build_legacy_openai_schema(t, internally_tagged=True) for t in agent.TOOLS)}
    assert set(schemas) == {"get_price", "check_token_risk", "check_domain", "gather_crash_context", "risk_verdict"}
    assert list(schemas["check_token_risk"]["parameters"]["properties"]) == ["address", "chain"]
    assert schemas["check_token_risk"]["parameters"]["required"] == ["address"]
    assert schemas["check_domain"]["parameters"]["required"] == ["url"]
    assert "phishing" in schemas["check_domain"]["description"]


def test_tool_names_are_unique():
    from livekit.agents.llm import utils

    names = [utils.build_legacy_openai_schema(t, internally_tagged=True)["name"] for t in agent.TOOLS]
    assert len(names) == len(set(names)), names


def test_wrapper_reads_timeout_at_call_time(monkeypatch):
    async def slow() -> dict[str, Any]:
        """Doc."""
        await asyncio.sleep(1)
        return {"ok": True}

    tool = agent.pine_tool(slow)  # built before the change below
    monkeypatch.setattr(agent, "TOOL_TIMEOUT_S", 0.05)
    assert "longer than 0.05s" in run(tool())["error"]


def test_wrapper_custom_timeout_wins():
    async def slow() -> dict[str, Any]:
        """Doc."""
        await asyncio.sleep(1)
        return {"ok": True}

    assert "longer than 0.05s" in run(agent.pine_tool(slow, timeout_s=0.05)())["error"]


def test_crash_context_timeout_well_under_percept_limit():
    from mcp_server.tools import crash_context

    assert agent.CRASH_CONTEXT_TIMEOUT_S <= 20
    assert crash_context.SCRAPE_DEADLINE_S < agent.CRASH_CONTEXT_TIMEOUT_S


def test_tool_list_includes_gather_crash_context():
    from livekit.agents.llm import utils

    schemas = {s["name"]: s for s in (utils.build_legacy_openai_schema(t, internally_tagged=True) for t in agent.TOOLS)}
    crash = schemas["gather_crash_context"]
    assert crash["parameters"]["required"] == ["asset"]
    assert {"asset", "change_24h_pct", "portfolio_loss_pct", "threshold_pct", "force"} <= set(crash["parameters"]["properties"])


def test_crash_context_result_kept_under_10kb():
    snippet = "émoji 🚨 \"quoted\" line\n" * 200
    result = {"ok": True, "asset": "USDC", "triggered": True,
              "sources": [{"platform": "x", "label": "X", "url": "https://x.com/search?q=usdc", "snippet": snippet[:2500]}] * 3,
              "errors": [], "note": "Quote them; never say buy/hold/sell."}
    slim = agent._shrink(result)
    assert slim["ok"] is True and len(slim["sources"]) == 3
    assert len(json.dumps(slim)) <= agent.MAX_RESULT_BYTES


def test_wrapper_passes_result_through():
    async def ok(x: str) -> dict[str, Any]:
        """Doc."""
        return {"ok": True, "x": x}

    assert run(agent.pine_tool(ok)("hi")) == {"ok": True, "x": "hi"}


def test_wrapper_times_out(monkeypatch):
    monkeypatch.setattr(agent, "TOOL_TIMEOUT_S", 0.05)

    async def slow() -> dict[str, Any]:
        """Doc."""
        await asyncio.sleep(1)
        return {"ok": True}

    r = run(agent.pine_tool(slow)())
    assert r["ok"] is False and "longer than" in r["error"]


def test_wrapper_turns_exceptions_into_errors():
    async def boom() -> dict[str, Any]:
        """Doc."""
        raise RuntimeError("secret-ish detail")

    r = run(agent.pine_tool(boom)())
    assert r == {"ok": False, "error": "boom failed (RuntimeError)"}


def test_results_kept_under_10kb():
    big = {"ok": True, "verdict": "SAFE", "raw_flags": ["x" * 50] * 400}
    slim = agent._shrink(big)
    assert "raw_flags" not in slim and slim["verdict"] == "SAFE"
    huge = agent._shrink({"ok": True, "blob": "y" * 50_000})
    assert huge["ok"] is False and len(json.dumps(huge)) < agent.MAX_RESULT_BYTES


def test_risk_verdict_tool_uses_rules():
    r = run(agent.risk_verdict({"ok": True, "url": "uniswap.org", "domain": "uniswap.org", "on_phishing_list": True,
                                "sources": ["rdap", "goplus"], "missing_sources": []}))
    assert r["verdict"] == "DANGER"


# --- Speak first on incidents ----------------------------------------------------

class FakeSession:
    def __init__(self) -> None:
        self.prompts: list[str] = []

    async def generate_reply(self, instructions: str = "", **_: object) -> None:
        self.prompts.append(instructions)


def _watch(monkeypatch, states: list[dict[str, Any] | None], seen: str | None = None) -> FakeSession:
    """Run the watcher over a sequence of incident-file states, one per poll."""
    monkeypatch.setattr(agent, "INCIDENT_POLL_S", 0)
    monkeypatch.setattr(agent, "_read_demo_brief", lambda: None)  # ignore leftover .pine_state
    feed = iter(states)

    def fake_get():
        try:
            return next(feed)
        except StopIteration:
            raise asyncio.CancelledError from None

    monkeypatch.setattr(agent.incident_state, "get", fake_get)
    session = FakeSession()
    with pytest.raises(asyncio.CancelledError):
        run(agent.watch_incidents(session, seen))
    return session


INC1 = {"incident_id": "incident-usdc-depeg-120000", "event": "DEPEG", "asset": "USDC", "price": 0.88, "change_24h_pct": -12}
INC2 = {**INC1, "incident_id": "incident-eth-crash-120500", "event": "CRASH", "asset": "ETH"}


def test_speaks_once_per_new_incident(monkeypatch):
    s = _watch(monkeypatch, [None, INC1, INC1, INC1, INC2, INC2])
    assert len(s.prompts) == 2
    assert "USDC" in s.prompts[0] and "Say EXACTLY this report" in s.prompts[0]
    assert "Pine here" in s.prompts[0]
    assert "ETH" in s.prompts[1] or "incident-eth-crash-120500" in s.prompts[1]


def test_does_not_repeat_incident_already_announced_at_start(monkeypatch):
    assert _watch(monkeypatch, [INC1, INC1], seen=INC1["incident_id"]).prompts == []


def test_same_incident_after_reset_is_announced_again(monkeypatch):
    assert len(_watch(monkeypatch, [INC1, None, INC1]).prompts) == 2


def test_failed_reply_keeps_watching(monkeypatch):
    class Flaky(FakeSession):
        async def generate_reply(self, instructions: str = "", **_: object) -> None:
            if not self.prompts:
                self.prompts.append("failed")
                raise RuntimeError("generate_reply timed out")
            self.prompts.append(instructions)

    monkeypatch.setattr(agent, "INCIDENT_POLL_S", 0)
    monkeypatch.setattr(agent, "_read_demo_brief", lambda: None)
    feed = iter([INC1, INC2])
    monkeypatch.setattr(agent.incident_state, "get", lambda: next(feed))
    session = Flaky()
    with pytest.raises((StopIteration, RuntimeError)):
        run(agent.watch_incidents(session, None))
    assert len(session.prompts) == 2


def test_opening_prefers_demo_brief_over_incident():
    brief = {
        "scenario_id": "crash",
        "kind": "market",
        "title": "USDC depeg",
        "situation": {"asset": "USDC", "event": "DEPEG", "price": 0.88, "change_24h_pct": -12},
        "portfolio": [{"asset": "USDC", "amount": 3200}],
        "sources": [{"handle": "@alerts", "snippet": "USDC at 0.88 on CEXes."}],
        "ask_pine": "Explain the depeg.",
    }
    text = agent.opening_instructions(brief, INC1)
    assert "Say EXACTLY this report" in text
    assert "USDC" in text and "depeg" in text.lower()
    speech = agent.opening_speech(brief, INC1)
    assert "Pine here" in speech and "3200" in speech


def test_opening_uses_incident_when_no_brief():
    text = agent.opening_instructions(None, INC1)
    assert "Say EXACTLY this report" in text
    assert "USDC" in text
    assert "Pine here" in agent.opening_speech(None, INC1)


def test_opening_greets_when_idle():
    text = agent.opening_instructions(None, None)
    assert "Hi, I'm Pine" in text


def test_instructions_cover_hard_rules():
    text = agent.INSTRUCTIONS.lower()
    for phrase in ("risk_verdict", "gather_crash_context", "verified", "rumour", "never invent", "buy, sell or hold", "seed phrases", "private keys", "read-only", "shares their screen"):
        assert phrase in text, phrase
