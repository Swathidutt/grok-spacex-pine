# 16 · Boilerplate Checklist: Pine

Source: `16-boilerplates/templates/boilerplate-checklist.md`.

## Starter choice
- No listed starter fits. Pine is Python (FastMCP) plus a static demo page. No Next.js, Flutter or Expo.
- Reference only: `fastapi-supabase/` for the fixture-mode idea. Drop Supabase.

## Universal setup
- [ ] Git repo with `.gitignore` for Python and `.env*`
- [ ] `README.md` with the one-liner
- [ ] `.env.example` with key names only (xAI, Mazed, Etherscan, Langfuse public and secret, optional CoinGecko, `DEMO_MODE`)
- [ ] Linter: Ruff (recommended)
- [ ] License: MIT (template default). TODO: confirm
- [ ] Branch rules: TODO: align with `plan/13-github-plan.md`

## Folder structure (proposed)
```
pine/
├── mcp_server/    # FastMCP, 6 tools
├── rules/         # risk_verdict, pure rules
├── monitor/       # event loop, replay trigger
├── agent/         # Mazed agent config, Grok prompts
├── demo/          # demo page, fake scam page
├── cache/         # replay fixtures
├── tests/
├── .env.example
├── requirements.txt
└── README.md
```
TODO: match folder names to `plan/13-github-plan.md`.

## Checklist
- [ ] `requirements.txt` with pinned versions
- [ ] All 6 tools return the agreed JSON (by 12:15)
- [ ] `risk_verdict` unit tests: honeypot → DANGER, liquidity under $10k → CAUTION
- [ ] One cached fixture per live API call
- [ ] Startup check: required keys present
- [ ] Health route returns 200
- [ ] No keys in `demo/`
- [ ] No `print` of keys or addresses in logs
