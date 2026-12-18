# 01 · Hackathon Checklist: Pine

Source: `01-getting-started/templates/hackathon-checklist.md`. Build 12:00–18:00 on Fri 18 Dec 2026, judging at 18:00.

## Phase 1: Before 12:00 (reading only, no code)
- [ ] Mazed docs: outbound calls? screen-share frames? tool calling? Grok as LLM?
- [ ] Grok vision and tool-calling support, model ID (TODO: confirm)
- [ ] Real GoPlus-flagged contract address for the scam demo
- [ ] CoinGecko historical range for the Mar 2023 USDC depeg
- [ ] Repo option A (new) vs B (`app/` here) decided
- [ ] Keys ready: xAI, Mazed, Etherscan, Langfuse (in `.env` only, never committed)

## Phase 2: Day of (12:00–14:00)
- [ ] Roles confirmed (see [12](12-team-roles.md))
- [ ] Repo skeleton and `.env.example` pushed
- [ ] MCP tool contract agreed (names and JSON shapes) by 12:15
- [ ] Mazed hello-world call with Grok running by 12:30

## Phase 3: Building (12:30–17:00)
- [ ] FastMCP server answers all 6 tools
- [ ] `risk_verdict` rules tested (honeypot, mint, liquidity, domain age, stablecoin)
- [ ] Replay trigger starts the call
- [ ] Golden path end to end: call → screen share → DANGER card
- [ ] Langfuse trace shows the tool chain
- [ ] Commit and push every 1–2 hours

## Phase 4: Final stretch (17:00–18:00)
- [ ] 17:00 tag `demo-ready`
- [ ] 17:15 backup video uploaded (YouTube link)
- [ ] 17:30 code freeze
- [ ] README names xAI Grok and Mazed, links the live demo and video, and states "not financial advice" and read-only
- [ ] Submit and screenshot the confirmation

## Decision gate
- **14:30 go/no-go:** does a call run a real tool? If no, switch to Scam Shield only.
