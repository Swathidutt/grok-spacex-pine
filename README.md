# 🌲 Pine: your steady guardian through crypto winter

**Pine is a voice and vision AI agent that calls you when the market crashes and checks tokens and links on your screen, so you don't get scammed or panic-sell.**

Built during the **Grok Build Hackathon Vienna** on 18 December 2026 (WU Wien Library & Learning Center). All Pine code was written during the event.

---

## The problem

Crypto users lose money in two predictable ways:

1. **Scams.** Honeypot tokens, fake airdrops, lookalike "connect wallet" sites.
2. **Panic selling.** Selling at the bottom of a crash or depeg, before understanding what happened.

Both happen fast and alone, often at 3 am, with nobody to ask.

## What Pine does

| Piece | What it does | Code |
|---|---|---|
| 📞 **Voice + vision call** | Pine talks with you live on a LiveKit call. **Mazed Percept-1** is the realtime model: it hears you, speaks, and sees your camera or screen share. Show it a token page or a website and ask "is this safe?". | `app/agent.py` |
| 🛠️ **Tools** | Pine calls real data sources instead of guessing (table below). | `mcp_server/tools/` |
| 🚨 **Monitor, speaks first** | A monitor watches USDC and ETH prices. When a deterministic rule fires (depeg or crash), it opens an incident, and Pine **speaks first**: within about 2 s it reads a short, fixed situation report (built in `app/opening.py`, no tool calls) so the opening is the same every time. | `monitor/` |
| 🌐 **Demo dashboard** | Pick one of 10 scenarios (USDC depeg, ETH crash, honeypot token, fake airdrop site, …). **Run & call** loads Lena's synthetic portfolio brief and X/news sources, fires the crash if needed, and starts the call; Pine opens with a report on that scenario (also shown at the top of the live transcript). **Share screen**, **End call**, **Reset**, a **call history** of past runs and a **dark mode** toggle. Each call gets a fresh LiveKit room, and its join token dispatches the `pine` agent to it. | `web/`, `app/opening.py` |
| 🔭 **Tracing** | Every tool call (in the voice agent and on the MCP server) is a **Langfuse** `tool` observation, and each monitor incident is a `monitor.detect` trace with the rule's decision as a score. A crash's incident id is the Langfuse session, so one session shows the whole story. | `mcp_server/tracing.py`, `monitor/loop.py` |
| 🔌 **MCP server** | The same tools exposed over MCP (FastMCP, streamable HTTP, optional bearer token), plus a demo price override that the crash button uses. | `mcp_server/server.py` |

### Tools

| Tool | Source | Returns |
|---|---|---|
| `get_price` | CoinGecko | Current or historical price and 24h change |
| `check_token_risk` | GoPlus, DexScreener, Etherscan | Honeypot, sell limits, owner powers, buy/sell tax, liquidity, pair age, verified source |
| `check_domain` | RDAP, GoPlus phishing list | Domain age, phishing-list hit, brand lookalike, punycode |
| `risk_verdict` | Fixed rules (no network, no LLM) | `SAFE` / `CAUTION` / `DANGER` with a reason per rule |
| `gather_crash_context` | Olostep (X search, Google News, CoinDesk) | What news and X are saying when a loss is ≥ 5%. Fetches in parallel with a 17 s deadline and returns partial results when sources are slow. |

In a voice call, each tool result is capped at 10 KB and 25 s (20 s for `gather_crash_context`), well under Percept-1's limits. A tool error never ends the call.

## 🛡️ Scam Shield

Share your screen and Pine checks it without being asked.

- When you start a screen share, Pine says *"I can see your screen, let me check it"* and hands off to a dedicated **Scam Shield** agent. The same Percept-1 session stays on the call.
- Pine reads every website address and `0x…` token address on screen, runs `check_domain` / `check_token_risk`, then `risk_verdict`, and speaks the verdict and the top two reasons.
- On **DANGER** it tells you not to connect your wallet or sign anything. If a seed phrase, private key or password is visible, it tells you to hide it and never reads it out.
- When it's done, it hands back to normal Pine. Each screen share triggers it once.

**Try it:** on the demo page, click **🛡️ Scam Shield demo** to open a fake "UNISWAP AIRDROP" page at `uniswap-airdrop-claim.xyz`, then share that tab. Pine flags it as **DANGER** (brand lookalike). The demo page is inert: no scripts, no forms, no wallet code. Code: `app/agent.py` (`ScamShieldAgent`), `web/demo-scam.html`.

## The agent proposes, rules decide

The model handles conversation. **It never decides whether something is safe.** `risk_verdict` (`mcp_server/tools/rules.py`) is a pure function, so the same facts always give the same verdict. Pine must say the verdict exactly as returned and quote the reasons.

**Token rules** (any DANGER wins, otherwise any CAUTION, otherwise SAFE):

| Rule | Level |
|---|---|
| `HONEYPOT`: you can buy but not sell | DANGER |
| `CANNOT_SELL_ALL`: holders can't sell everything | DANGER |
| `OWNER_CAN_RECLAIM`, `OWNER_CAN_CHANGE_BALANCE`, `HIDDEN_OWNER` | DANGER |
| `HIGH_BUY_TAX` / `HIGH_SELL_TAX` ≥ 30% | DANGER |
| `LOW_LIQUIDITY`: no DEX pair, or under $10k | DANGER |
| `HIGH_BUY_TAX` / `HIGH_SELL_TAX` ≥ 10% | CAUTION |
| `LOW_LIQUIDITY`: under $50k | CAUTION |
| `NEW_PAIR`: trading pair under 7 days old | CAUTION |
| `MINTABLE`: new tokens can be minted | CAUTION |
| `UNVERIFIED_CONTRACT`: source code not published | CAUTION |
| `DATA_MISSING`: a source (GoPlus, DexScreener, Etherscan) failed | CAUTION |
| `CENTRALLY_ISSUED`: native USDT/USDC on major chains. Owner-power rules become one CAUTION ("issuer can freeze or change balances"). Honeypot, tax and liquidity rules still apply. | CAUTION |

**Domain rules:**

| Rule | Level |
|---|---|
| `PHISHING_SITE`: on GoPlus's phishing list | DANGER |
| `BRAND_LOOKALIKE`: looks like a known brand but isn't the official site | DANGER |
| `NEW_DOMAIN`: registered under 30 days ago | CAUTION |
| `PUNYCODE`: non-Latin characters that imitate other letters | CAUTION |
| `DATA_MISSING`: RDAP or GoPlus failed | CAUTION |

**Monitor rules** (`monitor/rules.py`): a stablecoin (USDC, USDT, DAI, USDe, FRAX) below **$0.97** is a `DEPEG`. A 24h change of **−15% or worse** is a `CRASH`. One incident at a time until reset.

## Architecture

```mermaid
flowchart LR
    browser["Browser<br/>mic and screen share"]
    web["Demo web page<br/>web/server.py, port 8200"]
    lk["LiveKit Cloud<br/>fresh room per call"]
    percept["Mazed Percept-1<br/>realtime voice and vision"]
    agent["Pine agent<br/>app/agent.py"]
    rules["risk_verdict<br/>deterministic rules"]
    tools["Tools<br/>get_price, check_token_risk<br/>check_domain, gather_crash_context"]
    apis[("CoinGecko, GoPlus, DexScreener<br/>Etherscan, RDAP, Olostep")]
    monitor["Monitor<br/>monitor/app.py, port 8100"]
    mcp["Pine MCP server<br/>mcp_server, port 8000"]

    browser -->|"join token"| web
    browser -->|"audio and video"| lk
    lk <--> percept
    percept <-->|"tool calls"| agent
    agent --> tools
    agent --> rules
    tools --> apis
    web -->|"crash, reset, status"| monitor
    monitor -->|"prices, crash override"| mcp
    mcp --> tools
    monitor -->|"incident, speak first"| agent
```

The agent runs the tools in its own process, so a voice call needs no tunnel. The monitor writes the active incident to `.pine_state/active_incident.json`, and the agent checks it every 2 s.

**Observability:** with `LANGFUSE_PUBLIC_KEY` / `LANGFUSE_SECRET_KEY` set, every tool call and every monitor decision is traced in Langfuse (session = incident id). Open Langfuse → **Sessions** after a crash to see the rule decision and each tool Pine called. Without keys everything runs the same, untraced.

## Safety

- 🔒 **Read-only.** Pine can't move funds, sign or approve anything, or connect a wallet.
- 🔑 **No keys.** Pine never asks for, accepts or repeats seed phrases, private keys, passwords or 2FA codes, and stops you if you offer one. API secrets (`LIVEKIT_API_SECRET`, `PINE_TOKEN`) never reach the browser.
- ⚖️ **No advice.** No buy, sell or hold advice and no price predictions. Pine gives facts and the verdict; the decision is yours.
- 🧱 **Never SAFE on missing data.** If any data source fails, the verdict is at least CAUTION (`DATA_MISSING`).
- 📰 **Verified vs rumour.** When explaining a crash, Pine separates confirmed price data and named news outlets from posts on X, and never invents a cause.

## Run it

Python 3.10+. From the repo root:

```bash
pip install -r requirements.txt
cp .env.example .env   # add MAZED_API_KEY, LIVEKIT_URL/API_KEY/API_SECRET, OLOSTEP_API_KEY, ETHERSCAN_API_KEY; optional LANGFUSE_* (never commit .env)
```

Then run each in its own terminal:

```bash
python -m mcp_server.server     # 1. tools over MCP + demo price override (:8000)
python -m monitor.app           # 2. price monitor + crash button (:8100)
python -m app.agent dev         # 3. Pine voice agent; wait for "registered worker"
python -m web.server            # 4. demo page (:8200)
```

Open **http://127.0.0.1:8200**:

1. Pick a scenario, e.g. **USDC depeg**, then **Run & call**. Lena's brief and the X/news sources appear.
2. Click **Run & call** and allow the microphone. For crash scenarios it clears any old incident and fires the monitor. Pine opens the call with a short report on the scenario, and the same text appears at the top of the transcript.
3. For Scam Shield, open **🛡️ Scam Shield demo**, click **Share screen** and share that tab. Pine says DANGER (brand lookalike).
4. Click **End call**. Past calls stay in **Call history** (stored in your browser). **Reset** clears the monitor and the brief.

More detail: [`app/README.md`](app/README.md), [`web/README.md`](web/README.md), [`monitor/README.md`](monitor/README.md), [`mcp_server/README.md`](mcp_server/README.md), and the tool contract in [`shared/tool_contract.md`](shared/tool_contract.md).

## Tests

```bash
python -m pytest -q                       # 219 offline tests, no API keys needed
python -m mcp_server.scenarios.harness    # 10 demo golden paths (add --live for real APIs)
```

The tests cover the risk rules, every tool with mocked HTTP, the MCP server, the monitor, the agent's tool wrapper, its speak-first behaviour and instructions, and the web page's token and proxy endpoints. The golden paths are: USDC depeg, ETH crash, honeypot DANGER, fake domain DANGER, official domain SAFE, new domain CAUTION, USDT CAUTION, USDC SAFE, low liquidity DANGER, and crash context skipped below the threshold.

## Hackathon tracks

- 🏆 Best overall AI agent (SpaceXSI)
- 🎙️ Mazed challenge: voice and video call agent
- 🪙 Crypto challenge (Crypto Club Vienna and Team1)

## Team

- **Swathi Dutt**: token and domain risk tools, risk rules, voice + vision agent, Scam Shield, demo web page
- **Dhanish Gogri**: MCP server and `get_price`, Olostep crash context, scenario harness and dashboard, Langfuse tool tracing
- **Rohith**: monitor loop and event rules, crash button, Langfuse project setup and monitor traces
- **Musthaq**: demo script and pitch

## Repo layout

```
app/          Pine voice + vision agent (LiveKit + Mazed Percept-1), opening report
web/          demo page and token server
mcp_server/   tools, risk rules, MCP server, scenario harness
monitor/      price monitor, event rules, incidents
shared/       tool contract
plan/         our planning notes from the day
docs/hackathon-guide/   the Hackathon Starter Pack we used to prepare (kept under its own MIT license)
```

## License

Pine's code is MIT licensed; see [`LICENSE`](LICENSE). The guide in `docs/hackathon-guide/` keeps its original license ([`docs/hackathon-guide/LICENSE`](docs/hackathon-guide/LICENSE)).
