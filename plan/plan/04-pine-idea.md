# 04 — Idea Card: Pine 🌲

Source: [`04-winning-project-ideas/templates/idea-template.md`](../../docs/hackathon-guide/04-winning-project-ideas/templates/idea-template.md)
Scope decision: **Pine-lite** (see [03-problem-scorecard.md](03-problem-scorecard.md))

> **Pine — the pine stays green through crypto winter.**
> A voice-and-video AI agent that **calls you** when your portfolio is hit by a crash, depeg or exploit, and that **sees your screen** to catch scams before you sign. Grok does the talking; deterministic rules give the verdict.

---

## Problem

Crypto holders make their worst decisions in their worst moments:
- **During crashes, depegs and exploits** they panic-sell at the bottom, usually reacting to a red push notification and rumours on X/Telegram rather than to verified facts.
- **During everyday use** they connect to fake airdrop sites, buy honeypot tokens and sign unlimited approvals. Wallet-drainer and phishing losses run into the hundreds of millions of USD a year, and one signature can empty a wallet.

Current tools are **passive and text-only**: a price alert says "-18%" but nothing about why or what it means for you, and token scanners exist but you have to know about them and know how to read them.

## User

**This is for a retail crypto holder with a self-custody wallet and some DeFi/stablecoin exposure who needs to make calm, informed decisions in a stressful moment, but currently has to piece together price apps, X threads and token scanners on their own, usually at 3 am.**

Pitch persona: **Lena, 27, Vienna.** Holds ETH, some USDC in a lending pool, and occasionally aped into memecoins. Lost €400 to a fake airdrop last year.

## MVP

**In 6 hours we will build an agent that (1) detects a portfolio-relevant event and calls the user to explain it calmly with verified facts, and (2) during that call looks at the user's shared screen and gives a SAFE / CAUTION / DANGER verdict with reasons.**

Must-have (the golden path):
1. FastMCP server with the 6 tools: `get_price`, `get_portfolio`, `check_token_risk`, `check_domain`, `explain_event`, `risk_verdict`
2. `risk_verdict` as **pure deterministic rules** (no LLM): e.g. honeypot → DANGER; owner can mint → DANGER; liquidity < $10k → CAUTION; domain < 30 days old → CAUTION; stablecoin < $0.97 → event
3. Monitor loop that reads a read-only portfolio plus price feed (**replay mode** for the demo) and triggers the call
4. A Mazed agent on Grok that uses the MCP tools, talks, and reads the shared screen
5. Demo page: portfolio card, incoming-call UI, and a big verdict card with reasons
6. Langfuse tracing so judges can see the tool calls

Cut / later: live mainnet monitoring 24/7, multi-chain, mobile app, accounts/auth, notifications other than the call, any write access to wallets.

**Hard safety lines:** read-only addresses only; no private keys or seed phrases; no trading; never says buy/hold/sell; always "not financial advice".

## Architecture

```
 [Price/event feed]──▶[Monitor loop]──trigger──▶[Mazed agent (voice+video+screen)]◀──▶ [User]
  (replay | live)        (Python)                    │  brain = Grok (xAI API)
                                                     │  tool calls
                                                     ▼
                                          [FastMCP server: 6 tools]
                                           │        │         │
                         CoinGecko/DexScreener  GoPlus   Etherscan   ──▶ risk_verdict (rules)
                                                     │
                                                  [Langfuse traces]  ──▶ [Demo page: verdict card]
```

Principle: **the agent proposes, the rules decide.** Grok picks which tools to call and explains things in plain language, but SAFE/CAUTION/DANGER comes only from `risk_verdict`, and Grok must quote its reasons.

## APIs

| API | What it does for Pine | Free tier (verify tonight) | Auth |
|---|---|---|---|
| **xAI Grok** | LLM brain, tool calling, maybe vision | Hackathon credits | API key |
| **Mazed** | Voice/video call, screen share, agent runtime | Hackathon challenge (+€500 credits for the winner) | API key, check docs |
| CoinGecko | Prices, historical prices for replay | Demo plan ~30 calls/min | Optional demo key |
| DexScreener | DEX pairs, liquidity, pair age | Public, rate-limited | None |
| GoPlus Security | Token risk (honeypot, mint, tax, owner), phishing sites, approval risk | Public endpoints, rate-limited | None / optional app key |
| Etherscan | Contract verified?, creation date, holders | 5 calls/s, 100k/day | API key |
| Langfuse | Tracing of LLM and tool calls | Cloud hobby tier | Public + secret key |

**Sponsor check:** ✅ Grok is the LLM. ✅ Mazed is the call/vision layer. ✅ The crypto track gets real on-chain data plus GoPlus.

## Deployment

| | Choice |
|---|---|
| **Primary** | Run locally on Swathi's laptop (MCP server + monitor) and expose it with a tunnel (cloudflared/ngrok) if Mazed needs to reach it. Demo page served locally. |
| **Backup** | Pre-recorded demo video (made by 17:15) plus `DEMO_MODE=replay` with every API response cached, so it works offline except for Grok and Mazed. |

Judges don't need to install anything. The demo happens on our screen, and the repo README links the video.

---

## Demo Flow (2–3 min)

### ⭐ The wow moment

> Mid-pitch, **Musthaq's phone/laptop rings: "Pine is calling."** He answers on stage. A calm voice says:
> *"Hi Lena, it's Pine. USDC just dropped to 0.91. You have €3,200 in it on Aave. Here's what we actually know: Circle has reserves exposed to a failed bank, and on-chain the contract itself isn't compromised. This is a depeg, not a hack. You don't have to decide anything in the next five minutes."*
> Then he shares his screen: a "FROSTY airdrop, claim now" page. Pine interrupts: *"Stop, don't sign that."* The verdict card turns **red: DANGER** with three reasons (honeypot: can't sell · owner can mint · domain registered 4 days ago).

That's two "wow"s in 90 seconds: **an agent that calls you first**, and **an agent that sees your screen and stops you.**

**Minute 1 — Hook (Steady Hands)**
- Show the demo page: Lena's read-only portfolio, everything green. "This is Pine. It watches so you don't have to."
- Trigger the **replay of the USDC depeg of March 2023** (stated openly as a replay of a real event). The monitor detects it and the call rings.
- Pine explains: what happened, verified vs rumour, Lena's exposure. No buy/sell advice.

**Minute 2 — Scam Shield + sponsors**
- Lena: "While I have you, I'm about to claim this airdrop…" and shares her screen.
- Pine reads the page and calls `check_domain` + `check_token_risk`, then `risk_verdict` returns **DANGER**. The red card appears and Pine reads out the reasons.
- Switch to the **Langfuse trace**: "Grok proposed these tool calls; the rules decided the verdict."

**Minute 3 — Close**
- 10-second architecture slide: Grok + Mazed + MCP + rules.
- Impact: "One wrong signature can empty a wallet. One panicked sell locks in the loss. Pine is there for both moments."
- Next: "Live wallet-popup interception and multi-chain monitoring."

**30-second rule check:** someone who sees only the first 30 seconds sees an AI phone you about your money and calm you down. ✅

---

## How Pine targets each prize

| Prize | What judges look for (our assumption — re-read the official briefs at 12:00) | How Pine wins it | Must be **visible** in the demo |
|---|---|---|---|
| **🥇 1st place — best AI agent (€1,500)** | A real agent: autonomy, multi-step tool use, real-world outcome, trustworthiness | Proactive: it starts the interaction itself. Multi-step: detect → investigate (3–4 tools) → call → explain → verdict. Trust architecture: "agent proposes, rules decide", with a Langfuse trace as proof. | The call starting by itself; the Langfuse trace with the tool chain; the deterministic verdict with reasons |
| **📞 Mazed voice/video challenge (€1,000 + €500 credits)** | Creative, essential use of Mazed voice/video | The **call is the product**: an outbound voice call plus **screen-share vision** that changes the agent's behaviour live (it interrupts on DANGER). Without Mazed there's no Pine. | A live call on stage; screen share → spoken warning within seconds; mention Mazed by name in the pitch and README |
| **🪙 Crypto challenge (€500)** | Useful crypto app, real on-chain data, safety | Real data from GoPlus/Etherscan/DexScreener/CoinGecko; a replay of a real historical depeg; read-only by design; scam prevention is the most useful thing crypto users need | Real contract address checked live; read-only and no-keys statement on screen |

One project, three framings. Swap the 10-second "why it matters" line for each judging table if they judge separately.

---

## Judge Appeal

| Criterion | How Pine scores |
|---|---|
| Innovation | Proactive outbound agent combined with screen-aware scam detection; LLM explains while rules decide |
| Impact | Scam losses and panic losses are real money; the pattern carries over to bank fraud calls and scam protection for older people |
| Technical complexity | MCP tool server, real-time voice/video, vision, 4 data sources, deterministic risk engine, tracing |
| Design | One clean page: portfolio → call → verdict card. Calm palette (pine green); red only for DANGER |
| Presentation | Live phone call on stage, a story with one persona |
| Sponsor alignment | Grok and Mazed are both core and impossible to remove |

## Scaling Path

- **Phase 1 (Month 1–2):** Browser extension that intercepts wallet popups, plus watched-address monitoring on Ethereum and Base. 20 beta users from Vienna crypto meetups.
- **Phase 2 (Month 3–4):** Multi-chain, configurable "call me when" rules, family mode ("call me if my dad's wallet is about to sign something risky"). Freemium: free alerts, paid calls.
- **Phase 3 (Month 5–6):** B2B: wallets and exchanges embed Pine as a "calm call" safety layer; an API for risk verdicts.

## Risk Assessment

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Mazed can't place outbound calls / screen vision differs from what we assume | Medium | Critical | Read the docs tonight; fallback: in-page "incoming call" UI joins a Mazed session; pasted URL instead of vision |
| API rate limits during demo | Medium | High | `DEMO_MODE=replay` with cached responses |
| Live voice fails on stage (Wi-Fi/noise) | Medium | High | Hotspot, headset, backup video by 17:15 |
| LLM hallucination about facts | Medium | High | Verdict only from rules; Grok must cite tool output |
| Read as financial advice | Medium | Medium | Never buy/hold/sell; "not financial advice" on screen and in voice |
| Scope creep | High | High | MVP above is locked. Go/no-go at 14:30 → Scam Shield only |
| One teammate blocked on the other | Medium | High | MCP tool contract (names + JSON shapes) agreed at 12:15; Musthaq mocks tools until Swathi's are ready |

## Sponsor Alignment Check

- [x] At least one sponsor API integrated (Grok, Mazed)
- [x] The integration is visible in the demo (live call; Grok's reasoning in the trace)
- [x] One sentence: *"Grok is Pine's brain and Mazed is its voice and eyes."*
- [ ] Re-read the official Mazed / crypto challenge criteria at 12:00
- [ ] Submission README names xAI Grok and Mazed explicitly

## 6-hour plan (Fri 18 Dec)

| Time | Swathi (MCP, rules, monitor) | Musthaq (Mazed agent, demo page, script) |
|---|---|---|
| 12:00–12:30 | Repo skeleton, `.env.example`, agree tool contract | Mazed hello-world call with Grok |
| 12:30–14:00 | FastMCP server + `check_token_risk`, `check_domain`, `risk_verdict` rules + tests | Mazed agent calling mocked tools; demo page skeleton |
| 14:00–14:30 | `get_price`, `get_portfolio`, `explain_event`; replay snapshot | Wire agent → real MCP server |
| **14:30** | **Go/no-go: does a call run a real tool?** If not, switch to Scam Shield only | |
| 14:30–16:00 | Monitor loop + replay trigger; Langfuse | Screen share → vision → tools; verdict card |
| 16:00–17:00 | Cache all demo responses; fix bugs | Full demo run ×3; tune voice prompt |
| 17:00–17:15 | Record backup video | Fake scam page polish |
| 17:15–17:30 | README/PINE.md screenshots; final merge, **code freeze 17:30** | Pitch rehearsal ×2 |
| 17:30–18:00 | Submit; rehearse; charge devices | Submit; rehearse |
