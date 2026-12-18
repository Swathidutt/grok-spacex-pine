# 03 — Problem Scorecard: Pine

Source: [`03-problem-selection-engine/templates/problem-scorecard.md`](../../docs/hackathon-guide/03-problem-selection-engine/templates/problem-scorecard.md)
Event: Grok Build Hackathon Vienna — Fri 18 Dec 2026, WU Wien — build 12:00–18:00 (6 h), judging 18:00
Team: Swathi + Musthaq (2 people)

---

## The problem in one sentence

> When crypto crashes or a scam shows up, holders make expensive decisions alone, fast and scared. Pine calls them, checks the facts with tools, and gives a rules-based verdict before they act.

Two sub-problems:

| Mode | Pain | When it hits |
|---|---|---|
| **Steady Hands** | Panic selling at the bottom during a crash, depeg or exploit, often based on rumours on X/Telegram | Rare but extreme (a few times a month for an active holder; big events a few times a year) |
| **Scam Shield** | Signing a malicious approval, buying a honeypot token, connecting to a drainer airdrop site | Weekly for active on-chain users, and one mistake can empty a wallet |

Closest entry in [`problems.md`](../../docs/hackathon-guide/03-problem-selection-engine/problems.md): *"Fraudulent payment alerting — users — 9/10 pain — Very high judge appeal"*. Pine is the crypto-native, voice-first version of it.

---

## Scorecard

| Dimension | Raw (1–5) | Weight | Weighted | Why this score (honest) |
|---|---|---|---|---|
| Pain | 4 | 2x | 8.0 | Losing money is real pain: drainer and phishing losses run into the hundreds of millions of USD a year, and panic selling locks in losses. It's not a 5 because most of the time users feel no pain; it shows up in spikes. |
| Frequency | 3 | 1.5x | 4.5 | Scam encounters are roughly weekly for active users. Crash or depeg events are much rarer. Mode 2 holds this score up; Mode 1 alone would be a 2. |
| Urgency | 4 | 1.5x | 6.0 | In the moment it's an emergency (minutes matter). Outside those moments nobody urgently needs it, so 4, not 5. |
| Clarity | 3 | 1x | 3.0 | "An AI that calls you during a crypto crash and checks scams on your screen" works, but it's two ideas in one sentence and the "crypto winter / pine" metaphor needs explaining. |
| Buildability | 3 | 2x | 6.0 | **Our weakest point.** 6 hours, 2 people, and a stack we haven't integrated before: Mazed voice/video + screen-share vision, Grok tool calling, FastMCP, 4 data APIs, monitor loop, Langfuse. This only scores 3 if we cut scope hard (see below). At full scope it's a 2, which is a red flag. |
| Demo strength | 5 | 2x | 10.0 | The agent phoning you on stage, then a verdict card turning red while you share a scam page, is a memorable moment. The downside: it's a live voice demo in a noisy hall, so it's high-variance. |
| Sponsor fit | 5 | 1.5x | 7.5 | Grok is the brain, and Mazed is the product itself (call, video, screen vision). Pine can't work without them. It also fits the crypto challenge directly. |
| Judge appeal | 3 | 1x | 3.0 | Crypto splits audiences. Some judges will think "why help people stay in crypto?" Scam Shield appeals to everyone; Steady Hands needs careful framing (see risks). |
| **TOTAL** | | | **48.0** | |

### Reading the total (the template is inconsistent)

The template says "maximum possible score: 100", but with these weights the real maximum is **5 × 12.5 = 62.5**. Its own filled example also scores 48.0 and calls that "Mediocre".

- **Raw 48.0 / 62.5 = 76.8 / 100 normalised.** That falls in the "Strong idea" band (75–100), only just.
- Honest verdict: **a good idea whose risk is execution.** No dealbreaker is triggered if we cut scope (Buildability 3, Demo 5, Pain 4, Sponsor 5). At full scope, Buildability drops to 2 and that **is** a dealbreaker.

---

## Decision matrix: scope variants

The real choice isn't whether to build Pine, it's which Pine to build in 6 hours.

| Variant | Pain | Freq | Urgent | Clear | Build | Demo | Sponsor | Judge | **Total** | /100 |
|---|---|---|---|---|---|---|---|---|---|---|
| A. Full Pine (live monitor, both modes, real vision, all APIs) | 4 | 3 | 4 | 3 | **2** | 5 | 5 | 3 | **44.0** | 70.4 |
| B. **Pine-lite** (both modes, replayed crash event, scripted scam page, cached API fallbacks) | 4 | 3 | 4 | 3 | 4 | 5 | 5 | 3 | **50.0** | 80.0 |
| C. Scam Shield only | 4 | 3 | 4 | 4 | 4 | 4 | 5 | 4 | **50.0** | 80.0 |
| D. Steady Hands only | 4 | 2 | 5 | 4 | 4 | 5 | 4 | 3 | **49.5** | 79.2 |

**Recommendation: build B (Pine-lite), with C as the fallback.** B and C tie. B tells the bigger story (a proactive agent that also sees) and hits all three prizes. C is the bail-out if the outbound call through Mazed isn't working by about **14:30**. Following the template's tie rule (prefer the higher Buildability), keep C ready as the safe core: the risk rules and `check_token_risk` / `check_domain` are needed in every variant anyway.

What "lite" means in practice:
- The crash is a **replay of a real historical event** (e.g. the USDC depeg, March 2023) from a saved JSON snapshot, triggered by a button or a script. We don't wait for a live crash. We tell judges it's a replay.
- The monitor loop is real code, but in the demo it reads from the replay feed.
- The scam page is **our own fake page** for a made-up token, pointing at a real contract address that GoPlus already flags, so the verdict comes from a live API call.
- Every external API call has a cached response we can fall back to.

---

## Validation checklist (from the README)

- [x] **Is the pain real?** Yes: drainer and phishing losses, plus panic selling during depegs and exchange collapses.
- [x] **Is the user obvious?** Mostly: retail holders with a self-custody wallet and some DeFi exposure. We should pick one persona for the pitch.
- [~] **Does it happen repeatedly?** Scams yes, crashes no. Lead with that honestly.
- [x] **Can a demo show the fix instantly?** Yes: the call plus the red verdict card.
- [~] **Can the project stay small?** Only with discipline. This is where the risk is.
- [x] **Clear before and after?** Before: panic-selling alone at 3 am or signing a drainer. After: a calm call with facts and a DANGER verdict with reasons.
- [x] **Could a sponsor support it?** Yes: xAI, Mazed, and the crypto track.
- [x] **Would a judge remember it?** "The agent that phoned me" — yes.

---

## Weaknesses & risks (honest)

| # | Risk | Severity | Note / mitigation |
|---|---|---|---|
| 1 | **We haven't verified that Mazed supports outbound calls, screen-share frames, and tool calling as we assume** | Critical | Read the Mazed docs tonight (reading, not coding). If outbound calls aren't supported, Pine "rings" through an in-browser incoming-call UI that joins a Mazed session. |
| 2 | **Vision path is unclear:** does Mazed do the screen vision, or do we send frames to Grok vision? | High | Decide by 12:30. Fallback: the user pastes the URL or contract address and Pine runs the same tools. Less magic, same verdict. |
| 3 | **"Prevent panic selling" can sound like financial advice or like keeping people in risky assets** | High (judges, ethics) | Pine never says buy, hold or sell. It explains what happened, what's verified vs rumour, and what the user's own exposure is, then says "the decision is yours, and it doesn't have to be made in the next 5 minutes." Pitch it as **slowing down decisions**, not stopping sales. |
| 4 | Live voice in a noisy hall (latency, mic, Wi-Fi) | High | Headset mic, hotspot backup, **pre-recorded backup video** of the full demo made by 17:15. |
| 5 | Free-tier API rate limits / outages (CoinGecko, GoPlus, Etherscan, DexScreener) | Medium | Cache everything used in the demo; `DEMO_MODE=replay` serves cached responses. |
| 6 | LLM says something wrong with confidence | Medium | "The agent proposes, rules decide": the verdict comes only from deterministic `risk_verdict`. Grok must quote the reasons the rules return. Visible in Langfuse traces. |
| 7 | Two modes make the story harder to follow | Medium | One persona, one storyline: the crash call turns into "while I have you, I'm about to claim this airdrop…", which leads into Scam Shield. |
| 8 | Crypto scepticism from judges | Medium | Lead with user protection (scams, panic), not with crypto upside. |
| 9 | Only 2 people, so no dedicated pitch or design person | Medium | Musthaq owns the demo script from the start; Swathi records the backup video. Pitch rehearsal is booked in the timeline (17:30). |
| 10 | Rule: code must be written during the event | Low | Tonight is planning docs only. Create the `app/` code at 12:00 tomorrow. |

---

## Competitive check (20-minute version — to verify tonight)

| Existing | What they do well | What they don't do | Our angle |
|---|---|---|---|
| Wallet transaction simulators / security extensions (e.g. Pocket Universe, Wallet Guard, Blockaid in wallets) | Block known-bad signatures in the wallet popup | Passive and text-only; no explanation; nothing proactive during a crash | Voice, proactive, explains *why* and *what it means for your portfolio* |
| Portfolio trackers with price alerts (CoinGecko, CoinStats, Delta) | Push notifications | A notification just says "-20%", which feeds the panic | Pine investigates first, then calls with context |
| Token scanners (GoPlus, Token Sniffer, DexScreener) | Raw risk data | You need to know they exist and know how to read them | Pine uses them as tools and turns the data into a spoken verdict |

**Positioning:** the tools exist but are scattered, passive and text-based. Nobody combines a proactive call with screen awareness and a deterministic verdict. *(Check this claim on Product Hunt / GitHub tonight before we say it on stage.)*

---

## Verdict

**Build it, as Pine-lite (variant B).** Strong demo and sponsor fit, real pain. The main risk is execution, and the scope cuts above are what keep it safe. Go/no-go checkpoint at **14:30**: if Pine can't yet place or receive a call that runs one tool, drop to Scam Shield only (variant C).
