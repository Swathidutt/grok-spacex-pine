# 🌲 Pine — Hackathon Plan

Grok Build Hackathon Vienna · Fri 18 Dec 2026 · WU Wien · build 12:00–18:00, judging 18:00 · Swathi + Musthaq

## Summary

1. **What:** Pine is a proactive voice + video agent that **calls** crypto users during crashes, depegs and exploits, and **sees their screen** to catch scams. Grok talks; deterministic rules give the SAFE / CAUTION / DANGER verdict.
2. **Score:** 48.0 / 62.5 on the guide's weights (≈77/100). Strong demo and sponsor fit; **the risk is execution**, so we build **Pine-lite**: replayed real event, cached APIs, our own fake scam page.
3. **Wow moment:** a phone rings on stage ("Pine is calling"), then a shared scam page turns the verdict card red, with Langfuse showing the tool chain.
4. **Prizes:** best AI agent (proactive, multi-step, rules-based trust), Mazed (the call *is* the product), crypto (real on-chain risk data, read-only).
5. **Guardrails:** go/no-go at **14:30** (fallback: Scam Shield only), tag `demo-ready` at 17:00, code freeze 17:30, backup video by 17:15. No code before 12:00.

## Files

| File | What's in it |
|---|---|
| [01-hackathon-checklist.md](01-hackathon-checklist.md) | Pine checklist from before 12:00 through submission, plus the 14:30 go/no-go gate |
| [03-problem-scorecard.md](03-problem-scorecard.md) | Weighted scorecard, comparison of scope variants, weaknesses and risks, competitive check |
| [04-pine-idea.md](04-pine-idea.md) | Idea card: problem, user, MVP, architecture, APIs, demo flow + wow moment, prize strategy, 6-hour timeline |
| [05-stack-decision-tree.md](05-stack-decision-tree.md) | Stack path for Pine (Python FastMCP backend, static demo page), team-size fit, what to avoid |
| [06-api-selector.md](06-api-selector.md) | Pine's 7 APIs with jobs, free tiers and auth, rate-limit red flags, fallbacks |
| [07-tool-scorecard.md](07-tool-scorecard.md) | Editor and coding-agent choices (TODO: confirm), agent rules, 2-person split |
| [08-hourly-plan.md](08-hourly-plan.md) | Pine's 6-hour sprint hour by hour: deliverables, checkpoints, 14:30 gate, 17:00 freeze |
| [09-ui-checklist.md](09-ui-checklist.md) | Demo page checklist: palette, hero, portfolio, call, verdict card, mobile, screenshots |
| [10-deploy-checklist.md](10-deploy-checklist.md) | Local run plus tunnel, replay backup, env-var rules, pre-submit checks, failure fixes |
| [11-pitch-script.md](11-pitch-script.md) | 30-second pitch, 3-minute timed structure with the wow moment, likely judge questions |
| [12-team-roles.md](12-team-roles.md) | Swathi (builder + integrator) and Musthaq (designer + pitch lead), decision rules, sync points |
| [13-github-plan.md](13-github-plan.md) | Repo decision, folder structure, branch/commit workflow for 2 people, `.env` and secrets rules |
| [15-win-checklist.md](15-win-checklist.md) | Pre-demo, during-demo and post-demo checks, judge-lens must-haves for each prize |
| [16-boilerplate-checklist.md](16-boilerplate-checklist.md) | Pine folder structure, setup and readiness checks; no listed starter fits exactly |
| [PINE-draft.md](PINE-draft.md) | Draft submission README (TODOs to fill on the day) |

## Before 12:00 tomorrow (reading only, no code)

- [ ] Read the Mazed docs: outbound calls? screen-share frames to the agent? MCP/tool calling? Grok as the LLM?
- [ ] Check Grok vision and tool-calling support plus the model ID in the hackathon brief
- [ ] Pick a real GoPlus-flagged contract address for the scam demo
- [ ] Check the CoinGecko historical range for the USDC depeg replay (Mar 2023)
- [ ] Decide on repo option A (new clean repo) vs B (`app/` here)
- [ ] Re-read the official prize criteria for all 3 challenges
