# 🌲 Pine (Matsu): your steady guardian through crypto winter

> The pine (*matsu*) stays green through winter. It stands for longevity and steadfastness.
> Matsu is an AI agent that keeps crypto users calm, safe and long-term focused when markets turn cold.

Built at the **Grok Build Hackathon Vienna**, 18 December 2026, WU Wien Library & Learning Center.

---

## The problem

Crypto users lose money in two predictable ways:
1. **Scams**: fake airdrops, honeypot tokens, malicious "connect wallet" pages.
2. **Panic**: selling at the bottom during a crash, depeg or exploit, often before understanding what happened.

Both happen fast and alone, with no one to ask in the moment.

## What Matsu does

Matsu is a **proactive voice and video agent** with two modes:

| Mode | What happens |
|---|---|
| 📞 **Steady Hands** | Matsu watches a (read-only) portfolio in the background. When something significant happens, like a sharp drop, a depeg or a protocol exploit, it investigates with its tools and **calls you**. It explains what happened in plain words and helps you avoid a panic decision. |
| 🖥️ **Scam Shield** | During the call, share your screen with a token page, an airdrop site or a wallet popup. Matsu **sees it**, checks the contract, domain and liquidity, and tells you what's wrong. |

**Design principle: the agent proposes, rules decide.**
Grok handles conversation and reasoning. The actual risk verdict comes from deterministic, hard-coded checks, so Matsu cannot hallucinate that something is "safe."

## Safety

- 🔒 **Read-only**: no trading, no transactions, no private keys or seed phrases, ever.
- ⚖️ **Not financial advice**: Matsu explains risk and context; decisions stay with the user.
- 🧾 **Transparent**: every verdict lists the checks behind it.

## Architecture

```
 ┌──────────────┐   trigger    ┌───────────────────┐
 │ Monitor loop │ ───────────▶ │  Mazed agent       │  ◀── voice / video call
 │ (prices, DEX │              │  (voice + vision,  │      + screen share
 │  pairs, news)│              │   Grok as LLM)     │
 └──────────────┘              └─────────┬─────────┘
                                         │ MCP tool calls
                               ┌─────────▼─────────┐
                               │  Matsu MCP server  │
                               │  (Python/FastMCP)  │
                               │  + risk rules      │
                               └─────────┬─────────┘
                                         │
              CoinGecko · DexScreener · GoPlus · Etherscan
                                         │
                               Langfuse (trace every step)
```

## MCP tools (planned)

| Tool | Purpose |
|---|---|
| `get_price(symbol)` | Current price and 24h change |
| `get_portfolio(address)` | Read-only token balances for a wallet |
| `check_token_risk(chain, contract)` | Honeypot, owner privileges, tax, liquidity lock, pair age |
| `check_domain(url)` | Domain age and known-phishing signals |
| `explain_event(asset)` | Gather context on a crash, depeg or exploit |
| `risk_verdict(findings)` | Deterministic rules → `SAFE` / `CAUTION` / `DANGER` with reasons |

## Tech stack

- **Grok** (xAI API): agent reasoning (hackathon credits)
- **Mazed**: voice and video call agent, screen-share vision
- **Python + FastMCP**: tool server and risk rules
- **Langfuse**: tracing, so you can see the agent think
- **Data**: CoinGecko, DexScreener, GoPlus Security, Etherscan (free tiers)
- **Built with**: Claude Code and Grok Build

## Getting started

```bash
git clone https://github.com/Swathidutt/grok-spacex-pine.git
cd grok-spacex-pine
cp .env.example .env        # add XAI_API_KEY and data API keys (never commit .env)
pip install -r requirements.txt
python -m matsu.server      # starts the MCP server
```

*(Commands will be finalized during the build.)*

## Hackathon tracks

- 🏆 Best overall AI agent (SpaceXSI)
- 🎙️ Mazed challenge: voice and video call agent
- 🪙 Crypto challenge (Crypto Club Vienna and Team1)

## Team

- **Swathi Dutt**: MCP server, risk rules, monitor loop
- **Musthaq**: Mazed agent, demo page, demo script

## Repo contents

`docs/hackathon-guide/` contains the *Hackathon Starter Pack: Complete Guide & Roadmap* we used for preparation. It's reference material, kept under its original license. All Matsu code was written during the build window (from 12:00 on 18 Dec).
