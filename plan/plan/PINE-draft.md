<!-- DRAFT — submission README for Pine. Replace every TODO on Fri 18 Dec, 17:15–17:30. -->

<div align="center">

# 🌲 Pine

### The AI that calls you before you panic, and stops you before you sign.

*The pine stays green through winter. Pine keeps crypto users safe and steady through crypto winter.*

![Built at](https://img.shields.io/badge/Built%20at-Grok%20Build%20Hackathon%20Vienna%202026-blueviolet)
![License](https://img.shields.io/badge/License-MIT-green)
![Grok](https://img.shields.io/badge/LLM-xAI%20Grok-black)
![Mazed](https://img.shields.io/badge/Voice%20%26%20Video-Mazed-0A66C2)
![Python](https://img.shields.io/badge/Python-FastMCP-3776AB?logo=python)

🎥 **[Demo video](TODO)** · 🧭 **[Architecture](#architecture)** · 🛡️ **[Safety](#safety)**

![Pine verdict card — DANGER](docs/screenshots/verdict-danger.png) <!-- TODO -->

</div>

---

## The Problem

Crypto holders make their worst decisions in their worst moments.

- **In a crash, depeg or exploit**, a red push notification says "-18%" and nothing else. People panic-sell at the bottom, reacting to rumours rather than facts.
- **Every day**, fake airdrop sites, honeypot tokens and drainer approvals empty wallets with a single signature. Losses to wallet drainers and phishing run into the hundreds of millions of dollars a year.

The safety tools exist (token scanners, price trackers), but they're **passive, scattered and text-only**. Nobody is with you at 3 am.

## The Solution

**Pine is a proactive voice + video agent.** It has two modes:

### 📞 Steady Hands
Pine watches a **read-only** portfolio. When a crash, depeg or exploit hits something you hold, it **investigates first** and then **calls you**. It explains what happened, what's verified vs rumour, and what your exposure is, calmly. It never tells you to buy, hold or sell; it gives you facts and time.

### 🛡️ Scam Shield
During the call, **share your screen**: a token page, an airdrop site, a wallet popup. Pine sees it, checks the contract, the domain and the liquidity, and warns you **before** you sign.

### The agent proposes, rules decide
Grok decides which tools to call and explains things in plain language. The **verdict (SAFE / CAUTION / DANGER) comes only from deterministic risk rules**, always with reasons. Every step is traced in Langfuse.

### How it works

1. **Detect:** the monitor sees an event on a watched asset (in the demo: a replay of the real USDC depeg of March 2023).
2. **Investigate:** Grok calls Pine's MCP tools: `get_portfolio`, `get_price`, `explain_event`.
3. **Call:** Pine phones the user through Mazed and explains, calmly.
4. **See:** the user shares their screen; Pine reads the URL/contract and calls `check_domain` + `check_token_risk`.
5. **Decide:** `risk_verdict` applies deterministic rules, giving e.g. **DANGER: honeypot · owner can mint · domain 4 days old**.

## Demo

🎥 **[Watch the 3-minute demo](TODO)**

| Portfolio | Pine is calling | Scam Shield verdict |
|---|---|---|
| ![](docs/screenshots/portfolio.png) | ![](docs/screenshots/call.png) | ![](docs/screenshots/verdict-danger.png) |

> The crash in the demo is a **replay of a real historical event** (we can't schedule a market crash for judging time 🙂). The scam page is our own fake site for a made-up token; the contract risk checks run live against real security APIs.

## Features

- ✅ **Proactive outbound call** when a watched asset hits a crash/depeg/exploit event
- ✅ **Screen-aware scam detection** during the call (token pages, airdrop sites, wallet popups)
- ✅ **Deterministic verdicts**: SAFE / CAUTION / DANGER with human-readable reasons
- ✅ **6 MCP tools** that any MCP-capable agent can reuse
- ✅ **Full tracing** of every LLM and tool step in Langfuse
- ✅ **Replay mode** for reliable demos with cached API responses
- 🔜 Browser extension that intercepts wallet popups before signing
- 🔜 Multi-chain monitoring and "call my family member" mode

## Tech Stack

| Layer | Technology | Why |
|---|---|---|
| LLM | **xAI Grok** | Fast reasoning + tool calling; Pine's brain |
| Voice / video / screen | **Mazed** | Real-time calls and screen-share vision; Pine's voice and eyes |
| Tools | Python + **FastMCP** | Clean, reusable tool server over the Model Context Protocol |
| Risk engine | Plain Python rules | Deterministic, testable, explainable verdicts |
| Data | CoinGecko · DexScreener · GoPlus Security · Etherscan | Prices, liquidity, token/phishing risk, contract facts |
| Tracing | Langfuse | Show judges (and users) exactly what the agent did |

## Architecture

```
 [Price/event feed]──▶[Monitor loop]──trigger──▶[Mazed agent: voice + video + screen]◀──▶ User
   (replay | live)                                  │  LLM = xAI Grok
                                                    ▼  MCP tool calls
                                         [FastMCP server — 6 tools]
                       get_price · get_portfolio · check_token_risk
                       check_domain · explain_event · risk_verdict (rules)
                                │
            CoinGecko · DexScreener · GoPlus · Etherscan        Langfuse (traces)
```

<!-- TODO: replace with docs/architecture.png -->

### MCP tools

| Tool | Does |
|---|---|
| `get_price` | Current/historical price of an asset |
| `get_portfolio` | Holdings of a **read-only** public address |
| `check_token_risk` | Honeypot, mint/owner privileges, taxes, liquidity, contract verification |
| `check_domain` | Phishing lists, domain age, lookalike detection |
| `explain_event` | Gathers facts on a price event (move size, affected assets, user exposure) |
| `risk_verdict` | **Deterministic rules** → SAFE / CAUTION / DANGER + reasons |

## Safety

- 🔒 **Read-only.** Pine only ever sees public addresses.
- 🚫 **No private keys, no seed phrases, no trading.** There is no code path for any of them.
- 🧭 **Not financial advice.** Pine explains facts and risks; it never says buy, hold or sell.
- ⚖️ **Rules decide, not the LLM.** Verdicts are deterministic and tested.

## Setup

```bash
git clone TODO && cd pine
cp .env.example .env          # add your keys (see table below)
pip install -r requirements.txt   # TODO: confirm (pyproject vs requirements)
python -m mcp_server.server   # TODO: confirm start commands
```

| Variable | Description | Required |
|---|---|---|
| `XAI_API_KEY` | xAI Grok API key | Yes |
| `MAZED_API_KEY` / `MAZED_AGENT_ID` | Mazed voice/video agent | Yes |
| `ETHERSCAN_API_KEY` | Contract facts | Yes |
| `LANGFUSE_PUBLIC_KEY` / `LANGFUSE_SECRET_KEY` / `LANGFUSE_HOST` | Tracing | Recommended |
| `COINGECKO_API_KEY`, `GOPLUS_APP_KEY` | Higher rate limits | Optional |
| `DEMO_MODE` | `replay` (cached, reliable) or `live` | Yes |
| `WATCHED_ADDRESS` | Public, read-only wallet address to monitor | Yes |

## What We Built in 6 Hours

| Time | What | Who |
|---|---|---|
| 12:00–14:30 | Repo, MCP server, risk rules + tests · Mazed + Grok call with tools | Swathi · Musthaq |
| 14:30–16:00 | Monitor loop + replay, Langfuse · screen share → verdict, demo page | Swathi · Musthaq |
| 16:00–17:30 | Caching, bug fixes, backup video · demo runs, pitch | Both |

## Challenges & Learnings

- TODO, e.g. latency between screen frames and voice interruption
- TODO, e.g. keeping the LLM from "deciding" the verdict itself
- TODO

## What's Next

1. Browser extension that intercepts wallet signature popups
2. Live multi-chain monitoring with user-set "call me when" rules
3. Family mode: Pine calls you when a parent's wallet is about to sign something risky

## Team

| Name | Role | GitHub |
|---|---|---|
| Swathi Dutt | MCP server, risk rules, monitor loop | TODO |
| Musthaq | Mazed agent, demo page, demo script | TODO |

## License

MIT, see [LICENSE](LICENSE).

---

<div align="center">

Built with 🌲 at **Grok Build Hackathon Vienna**, WU Wien, 18 Dec 2026
Powered by **xAI Grok** and **Mazed**

</div>
