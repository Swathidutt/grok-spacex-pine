# 10 · Deploy Checklist: Pine

Source: `10-deployment-mastery/templates/deploy-checklist.md`.

## Deployment path (from the idea card)
- **Primary:** Swathi's laptop runs the MCP server and monitor. Demo page is served locally.
- **Public URL:** cloudflared or ngrok tunnel, only if Mazed must reach the server. TODO: confirm.
- **Backup:** pre-recorded video (by 17:15) plus `DEMO_MODE=replay` with every response cached.
- **Judges install nothing.** The README links the video.

## Universal
- [ ] Keys in `.env` only. `.env.example` lists names, no values.
- [ ] `.gitignore` covers `.env*`.
- [ ] Startup check fails loudly if a required key is missing.
- [ ] Keys are server-side: xAI, Mazed, Etherscan, Langfuse public and secret, optional CoinGecko key.

## Tunnel
- [ ] Tunnel up 30 minutes before the demo.
- [ ] URL opened from a phone on hotspot.
- [ ] Health route returns OK.

## Pre-submit (about 17:30)
- [ ] Full demo runs in `DEMO_MODE=replay` from a fresh start.
- [ ] Live link works in incognito, no console errors on the golden path.
- [ ] Langfuse trace visible.
- [ ] README: video link, Grok and Mazed named, screenshots, setup steps.
- [ ] Submission points at the live page, not localhost.

## If it breaks
| Symptom | Fix |
|---|---|
| Mazed can't reach the laptop | Restart tunnel; else in-page incoming-call UI |
| 429 from CoinGecko or Etherscan | Replay mode with cached fixtures |
| Key missing on laptop | Startup check; fix `.env` |
| Wi-Fi dies on stage | Hotspot; then backup video |
