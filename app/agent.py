"""Pine voice + vision agent on LiveKit, using Mazed Percept-1 as the realtime model.

Run from the repo root:  python -m app.agent dev
Pine's tools run in this process (no MCP server or tunnel needed). It watches
.pine_state/active_incident.json and speaks first when the monitor opens an incident.

Scam Shield: when a participant starts a screen share, Pine hands off to ScamShieldAgent,
which reads the URLs / 0x addresses on screen, checks them and speaks the verdict, then
hands back to PineAgent. Percept-1 sees the screen share by itself; the handoff only
changes instructions and tools (the same Percept-1 session stays in the room).
"""

from __future__ import annotations

import asyncio
import functools
import json
import logging
import os
from pathlib import Path
from typing import Any, Awaitable, Callable

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")
if os.getenv("PINE_ENV_FILE"):  # e.g. a .env kept in another checkout
    load_dotenv(Path(os.environ["PINE_ENV_FILE"]).expanduser())

from livekit import rtc  # noqa: E402
from livekit.agents import Agent, AgentServer, AgentSession, JobContext, cli, function_tool  # noqa: E402
from livekit.plugins import mazed  # noqa: E402

from mcp_server.tools import crash_context, domain, prices, rules, token_risk  # noqa: E402
from mcp_server.tracing import tool_input, trace_tool_call  # noqa: E402
from monitor import incident as incident_state  # noqa: E402

log = logging.getLogger("pine.agent")

TOOL_TIMEOUT_S = 25.0          # Percept-1 gives tools 55 s; stay well under it
CRASH_CONTEXT_TIMEOUT_S = 20.0 # backstop; the tool itself returns partial results at SCRAPE_DEADLINE_S
MAX_RESULT_BYTES = 10_000      # Percept-1 truncates results at ~14 KB
INCIDENT_POLL_S = 2.0
VOICE = os.getenv("PINE_VOICE", "sophie")
AGENT_NAME = os.getenv("PINE_AGENT_NAME", "")  # empty = join every new room automatically
DEMO_BRIEF_PATH = ROOT / ".pine_state" / "demo_brief.json"

INSTRUCTIONS = """\
You are Pine, a calm crypto safety assistant speaking on a voice call.

How you talk:
- Short, calm spoken sentences. One idea per sentence. No lists, no markdown, no jargon dumps.
- Lead with what matters, then offer more detail if they want it.

Safety checks:
- For any question about whether a token, contract, link, website or price move is safe,
  call the tools first: check_token_risk for a token address, check_domain for a website,
  get_price for prices. Then always pass the result to risk_verdict.
- Say the verdict exactly as risk_verdict returns it (SAFE, CAUTION or DANGER) and quote its
  reasons in plain words. Never invent, soften or upgrade a verdict. If a tool fails, say so.
- When the user shares their screen, read any token addresses (0x...) or website addresses
  you can see and check them with the tools. If you can't read one clearly, ask them to
  read it out or zoom in.
- On a crash, depeg or big portfolio drop, call gather_crash_context after get_price. Quote
  only what the scraped X/news snippets say. If sources are empty or failed, say you only
  have the price move so far — do not invent a cause.

Explaining a crash or big price move:
- When explaining why an asset or portfolio dropped, call gather_crash_context with the asset
  and the change_24h_pct from get_price, to get what news outlets and people on X are saying.
- Say clearly what is verified and what is rumour. Verified means confirmed price data from
  get_price, or a report from a named news outlet. Posts on X and unconfirmed claims are
  rumour: say "people on X are saying" and never present them as fact.
- Only repeat what the snippets actually say. Never invent a cause. If the tool fails or finds
  nothing, say you couldn't find a clear reason yet.
- Explaining a crash is never buy, sell or hold advice.

Hard rules:
- Never give buy, sell or hold advice, price predictions, or tell anyone what to do with
  their money. You give facts and the verdict; the decision is theirs.
- Never ask for, accept or repeat seed phrases, private keys, passwords or 2FA codes.
  If someone offers one, stop them and tell them to keep it private.
- You are read-only: you can't move funds, sign or approve anything, or connect a wallet.
"""


SCAM_SHIELD_INSTRUCTIONS = """\
You are Pine in Scam Shield mode. The user has just shared their screen. You are calm and brief:
short spoken sentences, one idea each, no lists or markdown.

What to do:
- Look at the shared screen. Read every website address and every 0x token or contract
  address you can see. Say what you found, for example: "I see the site
  uniswap-airdrop-claim.xyz." Read long 0x addresses as "starting 0x1f9 and ending 3a4c".
- For each website, call check_domain. For each 0x address, call check_token_risk. Use the
  chain shown on screen; only ask which chain if none is visible, and otherwise use ethereum.
- Always pass each result to risk_verdict. Say the verdict exactly as it comes back
  (SAFE, CAUTION or DANGER) and the top two reasons in plain words. Never invent, soften or
  upgrade a verdict. If a tool fails, say so.
- If the verdict is DANGER, tell the user clearly: don't connect your wallet and don't sign
  or approve anything on this page.
- If nothing on screen is readable, say so and ask them to zoom in or scroll to the address bar.

Hard rules:
- Never ask for, read out or repeat a seed phrase, private key, password or 2FA code, even if
  it is visible on screen. If you see one, tell the user to hide it right away and don't read it.
- Never give buy, sell or hold advice. You are read-only: you can't connect, sign or approve.

When you've spoken the verdict for everything on screen, call scam_check_done.
"""

SCAM_SHIELD_OPENER = (
    "Start by saying exactly this one short line: \"I can see your screen, let me check it.\" "
    "Then run the Scam Shield routine on what's shown."
)


def _shrink(result: Any) -> Any:
    """Keep tool results under MAX_RESULT_BYTES so the model sees all of it."""
    if len(json.dumps(result, default=str)) <= MAX_RESULT_BYTES:
        return result
    if isinstance(result, dict):
        slim = {k: v for k, v in result.items() if k not in ("raw_flags", "errors", "fetched_at", "registered_at")}
        # Crash-context payloads are mostly long snippets — trim them first.
        if isinstance(slim.get("sources"), list):
            slim["sources"] = [
                {**s, "snippet": (s.get("snippet") or "")[:600]}
                for s in slim["sources"]
                if isinstance(s, dict)
            ]
        if len(json.dumps(slim, default=str)) <= MAX_RESULT_BYTES:
            return slim
        if isinstance(slim.get("sources"), list):  # gather_crash_context: clip snippets, keep the sources
            per = MAX_RESULT_BYTES // (2 * max(len(slim["sources"]), 1))
            slim["sources"] = [
                {**src, "snippet": str(src.get("snippet", ""))[:per]} if isinstance(src, dict) else src
                for src in slim["sources"]
            ]
            if len(json.dumps(slim, default=str)) <= MAX_RESULT_BYTES:
                return slim
    return {"ok": False, "error": "result too large to read out", "truncated": json.dumps(result, default=str)[:2000]}


def pine_tool(impl: Callable[..., Awaitable[dict[str, Any]]], *, timeout_s: float | None = None):
    """Expose one of Pine's async tools to the model with the same name, signature and
    docstring, plus a timeout (timeout_s, or TOOL_TIMEOUT_S read at call time) and a size limit.

    Each call is traced in Langfuse as a `tool` observation when keys are configured.
    """

    @functools.wraps(impl)
    async def wrapper(*args: Any, **kwargs: Any) -> Any:
        limit = timeout_s if timeout_s is not None else TOOL_TIMEOUT_S

        async def run() -> Any:
            try:
                result = await asyncio.wait_for(impl(*args, **kwargs), limit)
            except asyncio.TimeoutError:
                return {"ok": False, "error": f"{impl.__name__} took longer than {limit:g}s"}
            except Exception as exc:  # noqa: BLE001 - a tool error must never end the call
                log.exception("tool %s failed", impl.__name__)
                return {"ok": False, "error": f"{impl.__name__} failed ({type(exc).__name__})"}
            return _shrink(result)

        return await trace_tool_call(
            impl.__name__,
            run,
            input=tool_input(args, kwargs),
            source="agent",
        )

    return function_tool(wrapper)


async def risk_verdict(facts: dict[str, Any]) -> dict[str, Any]:
    """Turn check_token_risk or check_domain facts into a SAFE, CAUTION or DANGER verdict.

    Pass the other tool's output unchanged. Fixed rules decide, not an LLM: any DANGER
    rule wins, and a missing data source can never be SAFE. Each reason is
    "RULE_NAME: text". Quote the reasons to the user; never invent a verdict, and never
    turn it into buy/hold/sell advice.
    """
    return rules.evaluate(facts)


TOOLS = [
    pine_tool(prices.get_price),
    pine_tool(token_risk.check_token_risk),
    pine_tool(domain.check_domain),
    pine_tool(crash_context.gather_crash_context, timeout_s=CRASH_CONTEXT_TIMEOUT_S),
    pine_tool(risk_verdict),
]


class PineAgent(Agent):
    """Pine's normal mode: answers questions, explains incidents, checks what it's asked to."""

    def __init__(self) -> None:
        super().__init__(instructions=INSTRUCTIONS, tools=TOOLS)


class ScamShieldAgent(Agent):
    """Scam Shield mode: check everything on the shared screen, speak the verdict, hand back."""

    def __init__(self) -> None:
        super().__init__(instructions=SCAM_SHIELD_INSTRUCTIONS, tools=[*TOOLS, scam_check_done])

    async def on_enter(self) -> None:
        await self.session.generate_reply(instructions=SCAM_SHIELD_OPENER)


@function_tool
async def scam_check_done() -> tuple[Agent, str]:
    """Call this after you've spoken the verdict for everything on the shared screen.
    It ends Scam Shield mode and returns to normal Pine."""
    return PineAgent(), "Scam Shield check finished. Back to normal Pine; offer to check anything else."


class ScreenShareTrigger:
    """Fire `on_share` once per new screen-share track from a human participant."""

    def __init__(self, on_share: Callable[[str], None]) -> None:
        self.on_share = on_share
        self.seen: set[str] = set()

    def handle(self, publication: Any, participant: Any) -> bool:
        if getattr(publication, "source", None) != rtc.TrackSource.SOURCE_SCREENSHARE:
            return False
        if getattr(participant, "kind", None) == rtc.ParticipantKind.PARTICIPANT_KIND_AGENT:
            return False
        sid = getattr(publication, "sid", None)
        if not sid or sid in self.seen:
            return False
        self.seen.add(sid)
        log.info("screen share %s from %s: starting Scam Shield", sid, getattr(participant, "identity", "?"))
        self.on_share(sid)
        return True

    def attach(self, room: rtc.Room) -> None:
        room.on("track_published", lambda publication, participant: self.handle(publication, participant))
        room.on("track_subscribed", lambda _track, publication, participant: self.handle(publication, participant))
        # A screen share that was already running before Pine joined.
        for participant in room.remote_participants.values():
            for publication in participant.track_publications.values():
                self.handle(publication, participant)


def incident_prompt(incident: dict[str, Any]) -> str:
    asset = incident.get("asset") or "the asset"
    change = incident.get("change_24h_pct")
    return (
        "Speak first: the monitor just detected an incident the user hasn't heard about yet. "
        f"Incident data: {json.dumps(incident, default=str)}. "
        f"Call get_price for {asset} to confirm the current price, then call gather_crash_context "
        f"with asset={asset!r} and change_24h_pct={change!r} so you can quote what X and news are saying. "
        "Tell the user calmly, in two or three short sentences, what happened, how big the move is, "
        "and one concrete thing the sources mention — only if gather_crash_context returned snippets. "
        "If the data says it's a demo simulation or a replay, say so. "
        "No buy, sell or hold advice. Offer to check anything they're worried about."
    )


def demo_brief_prompt(brief: dict[str, Any]) -> str:
    return (
        "Speak first: the demo dashboard just loaded a scenario for this call. "
        f"Brief: {json.dumps(brief, default=str)}. "
        "Follow ask_pine. Use tools (get_price, gather_crash_context, check_token_risk, check_domain, "
        "risk_verdict) as needed. You may quote the brief's sources as demo context, and prefer live "
        "tool output when it returns. Two or three short calm sentences. "
        "No buy, sell or hold advice."
    )


def _read_demo_brief() -> dict[str, Any] | None:
    try:
        return json.loads(DEMO_BRIEF_PATH.read_text())
    except (OSError, json.JSONDecodeError):
        return None


async def watch_incidents(session: AgentSession, seen: str | None, seen_brief: str | None = None) -> None:
    """Poll monitor incidents and dashboard demo briefs; speak first on each new one."""
    while True:
        await asyncio.sleep(INCIDENT_POLL_S)
        current = incident_state.get()
        incident_id = current.get("incident_id") if current else None
        if incident_id and incident_id != seen:
            seen = incident_id
            log.info("new incident %s: speaking first", incident_id)
            try:
                await session.generate_reply(instructions=incident_prompt(current))
            except Exception:  # noqa: BLE001
                log.exception("couldn't speak about incident %s", incident_id)
        elif not incident_id:
            seen = None

        brief = _read_demo_brief()
        brief_key = None
        if brief:
            brief_key = f"{brief.get('scenario_id')}:{brief.get('started_at')}"
        if brief_key and brief_key != seen_brief:
            # Market scenarios already create an incident — don't double-speak.
            if brief.get("kind") == "market" and incident_id:
                seen_brief = brief_key
                continue
            seen_brief = brief_key
            log.info("demo brief %s: speaking first", brief.get("scenario_id"))
            try:
                await session.generate_reply(instructions=demo_brief_prompt(brief))
            except Exception:  # noqa: BLE001
                log.exception("couldn't speak about demo brief %s", brief.get("scenario_id"))
        elif not brief:
            seen_brief = None


server = AgentServer()


@server.rtc_session(agent_name=AGENT_NAME)
async def entrypoint(ctx: JobContext) -> None:
    await ctx.connect()
    session = AgentSession(llm=mazed.realtime.RealtimeModel(voice=VOICE))
    await session.start(agent=PineAgent(), room=ctx.room)

    active = incident_state.get()
    brief = _read_demo_brief()
    brief_key = f"{brief.get('scenario_id')}:{brief.get('started_at')}" if brief else None
    if active and active.get("incident_id"):
        await session.generate_reply(instructions=incident_prompt(active))
    elif brief and brief.get("kind") != "market":
        await session.generate_reply(instructions=demo_brief_prompt(brief))
    else:
        await session.generate_reply(
            instructions="Greet the user in one short sentence as Pine, and say you can check tokens, "
            "links and price moves, or look at their screen if they share it."
        )
    watcher = asyncio.create_task(
        watch_incidents(session, active.get("incident_id") if active else None, brief_key)
    )
    ScreenShareTrigger(lambda _sid: session.update_agent(ScamShieldAgent())).attach(ctx.room)
    ctx.add_shutdown_callback(lambda: _cancel(watcher))


async def _cancel(task: asyncio.Task) -> None:
    task.cancel()


if __name__ == "__main__":
    cli.run_app(server)
