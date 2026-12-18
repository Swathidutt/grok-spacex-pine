# Pine voice + vision agent (LiveKit + Mazed Percept-1)

`app/agent.py` puts Pine on a LiveKit call. Mazed **Percept-1** is the realtime model: it hears the user, speaks, and sees their camera or screen share. Pine's tools run **in this process** (no MCP server or tunnel needed):

| Tool | What it does |
|---|---|
| `get_price` | Current or historical price (CoinGecko) |
| `check_token_risk` | GoPlus + DexScreener + Etherscan facts for a token address |
| `check_domain` | RDAP age, GoPlus phishing list, lookalike checks for a website |
| `risk_verdict` | Deterministic SAFE / CAUTION / DANGER + reasons (`mcp_server/tools/rules.py`) |

Each tool result is kept under 10 KB and 25 s (Percept-1's limits are ~14 KB and 55 s).

**Speaks first:** when the call opens, Pine reads a fixed situation report for the active demo brief (`.pine_state/demo_brief.json`) or monitor incident, or a one-line greeting if there is neither. The text comes from `app/opening.py` and is spoken with tools turned off, so it is the same every time; the dashboard shows the same text via `GET /opening`. After that the agent polls both files every 2 s and reports each new brief or `incident_id` the same way (a market brief and its incident are announced once, not twice). Ask a follow-up to get live tool data.

## Setup

Python 3.10+. From the repo root:

```bash
pip install -r requirements.txt      # includes livekit-agents and livekit-plugins-mazed (wheel from percept.mazed.ai)
```

Add to the repo-root `.env` (never commit it):

```bash
MAZED_API_KEY=mzd_...                 # from Mazed
LIVEKIT_URL=wss://<project>.livekit.cloud   # must be reachable from the internet (LiveKit Cloud works; localhost doesn't)
LIVEKIT_API_KEY=...                   # LiveKit Cloud > your project > Settings > Keys
LIVEKIT_API_SECRET=...
```

Optional: `PINE_VOICE` (`sophie` default, or `derek`), `PINE_AGENT_NAME` (default `pine`; the agent only joins rooms it is explicitly dispatched to, and the dashboard's `/token` dispatches this name, so keep the two in sync), `PINE_ENV_FILE` (load an extra `.env` from another path).

## Run

```bash
python -m app.agent dev
```

Wait for `registered worker` in the log. (`console` mode is **not** supported by Percept-1.)

For the incident demo, run the monitor and MCP server **from the same checkout** (the agent reads `.pine_state/` at the repo root):

```bash
python -m mcp_server.server       # terminal 1, port 8000
python -m monitor.app             # terminal 2, port 8100
python -m app.agent dev           # terminal 3
curl -X POST localhost:8100/crash # trigger: Pine speaks first within ~2 s
curl -X POST localhost:8100/reset # clear before the next run
```

`get_price` inside the agent calls the same code as the MCP server but in a separate process, so a price override set on the MCP server isn't visible to the agent's `get_price`. The incident data itself (price, change, note) comes from the incident file, and Pine reads that out.

## Connect with the Agents Playground

1. Open https://agents-playground.livekit.io and sign in with LiveKit Cloud.
2. Pick the **same project** as `LIVEKIT_URL`, then **Connect**. A new room is created. Enter `pine` (or your `PINE_AGENT_NAME`) as the agent name in the playground's settings so the agent is dispatched to it.
3. Allow the microphone. Pine greets you (or reads the report for an active incident).
4. Turn on the camera or screen share and ask "is this safe?" about a token address or URL on screen. Percept-1 looks at the shared track when the question is about what's shown.

If your playground version has no screen-share button, use any LiveKit frontend that can publish a screen-share track with the same project (the token must allow video publishing).

## Langfuse (task 22)

With `LANGFUSE_*` keys in `.env`, every `pine_tool` call is flushed as a Langfuse **tool** span (same helper as the MCP server). Open the Langfuse project during a call to watch the tool chain live.

## Tests

```bash
python -m pytest app/tests -q        # offline: tool wrapper limits, incident watcher, instructions
```

## Limits (Percept-1 beta)

English only; voice fixed per session; no session resumption (a dropped connection ends the call); concurrent sessions per key are limited during the beta.

## Scam Shield (screen share)

When a participant starts a **screen share**, Pine says "I can see your screen, let me check it" and hands off to `ScamShieldAgent`. That agent reads every website address and 0x address on screen, runs `check_domain` / `check_token_risk` and `risk_verdict`, and speaks the verdict plus the top two reasons. On DANGER it tells the user not to connect a wallet or sign anything. Then it calls `scam_check_done` to hand back to normal Pine. It triggers once per screen-share track; a new share triggers again. Percept-1 keeps the same session across the handoff and picks up the new instructions and tools (see percept.mazed.ai, "Multi-agent handoffs").

Demo:

```bash
python -m web.server              # http://127.0.0.1:8200
```

1. Start a call from the dashboard.
2. Click **🛡️ Scam Shield demo** to open the fake airdrop page (`/demo-scam`) in a new tab.
3. Share that tab. Pine should flag `uniswap-airdrop-claim.xyz` as **DANGER** (brand lookalike).

The demo page has no scripts, no forms and no wallet code, and it's served with a CSP that blocks scripts and form posts.
