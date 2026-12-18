# 06 · API Selector: Pine

Source: `06-free-apis-mega-list/templates/api-selector.md`. Free tiers: verify tonight, they change.

## Worksheet
- **Project:** Pine, a voice and video agent that calls crypto holders during crashes and checks their screen for scams.
- [x] AI (Grok) · [x] Realtime voice and video (Mazed) · [x] On-chain risk data
- No maps, payments, auth or database (file-based only).

## Selected APIs
| API | Job in Pine | Free tier (verify) | Auth |
|---|---|---|---|
| xAI Grok | Brain, tool calling, maybe vision | Hackathon credits | API key |
| Mazed | Outbound call, screen share, agent runtime | Challenge credits; TODO: confirm limits | API key |
| CoinGecko | Prices, Mar 2023 replay history | ~30 calls/min (demo plan) | Optional demo key |
| DexScreener | Pairs, liquidity, pair age | Public, rate-limited | None |
| GoPlus | Honeypot, mint, owner, phishing | Public, rate-limited | None or optional |
| Etherscan | Verified contract, creation date, holders | 5 calls/s, 100k/day | API key |
| Langfuse | Tracing of LLM and tool calls | Cloud hobby tier | Public and secret key |

## Red flags
- **Rate limits:** a 5-minute demo needs few calls, but 20 rehearsals do. Cache every response.
- **Mazed:** TODO: confirm quota and whether a card is needed.

## Fallbacks
- **Live API down or 429:** serve cached JSON from `DEMO_MODE=replay`.
- **Mazed call fails:** in-page "incoming call" UI, or a pasted URL instead of vision.
- **Grok down:** TODO: confirm a second model. Not in plan yet.
- **Langfuse down:** the demo still runs; the trace is the only loss.

## Rules
- Every live API call has a cached fixture.
- Keys stay server-side. Never in the demo page.
