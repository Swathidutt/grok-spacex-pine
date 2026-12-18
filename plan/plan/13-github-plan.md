# 13 — GitHub Plan for Pine

Source: [`13-github-for-hackathons/`](../../docs/hackathon-guide/13-github-for-hackathons/README.md)
Rule for tonight: **no application code.** Everything below gets created at 12:00 on Fri 18 Dec.

---

## 0. Decision to make: which repo do judges see?

This repo's front page is the hackathon *guide* (30 folders of reference material). A judge doing the "10-second test" from the guide would land on that and not on Pine.

| Option | Pros | Cons |
|---|---|---|
| **A. New clean repo `pine` created at 12:00** *(recommended)* | Front page = Pine; commit history starts at the event, which proves the code was written during the hackathon; no noise | Plan docs live elsewhere (link them or copy `plan/` over) |
| B. `app/` inside this repo, with `PINE.md` linked at the top of `README.md` | No setup; plan docs sit next to the code | Judges see the guide first; history mixes prep and build |

The folder layout below works for both: in option A it's the repo root, in option B it lives under `app/`.

---

## 1. Folder structure (created at 12:00)

```
pine/                         # repo root (option A) or app/ (option B)
├── README.md                 # = PINE.md submission README (from plan/PINE-draft.md)
├── LICENSE                   # MIT
├── .gitignore                # Python, .env, caches, .DS_Store, recordings
├── .env.example              # all keys, no values
├── pyproject.toml            # or requirements.txt — Python deps
│
├── mcp_server/               # 🟢 SWATHI
│   ├── server.py             # FastMCP app, registers the 6 tools
│   ├── tools/
│   │   ├── prices.py         # get_price, get_portfolio
│   │   ├── token_risk.py     # check_token_risk (GoPlus, DexScreener, Etherscan)
│   │   ├── domain.py         # check_domain (GoPlus phishing, domain age)
│   │   └── events.py         # explain_event
│   ├── rules/
│   │   └── verdict.py        # risk_verdict — deterministic SAFE/CAUTION/DANGER + reasons
│   ├── cache/                # cached API responses for DEMO_MODE=replay
│   └── tests/                # tests for the rules (the part judges trust)
│
├── monitor/                  # 🟢 SWATHI
│   ├── loop.py               # polls feed → detects event → triggers call
│   └── replay/
│       └── usdc_depeg_2023.json   # historical price snapshot for the demo
│
├── agent/                    # 🔵 MUSTHAQ
│   ├── mazed_agent.py        # Mazed session config, Grok as LLM, MCP tool wiring
│   └── prompts/
│       └── pine_system.md    # voice persona + safety rules (no buy/sell advice)
│
├── demo/                     # 🔵 MUSTHAQ
│   ├── index.html            # portfolio card, incoming-call UI, verdict card
│   └── scam-page/            # our own fake "FROSTY airdrop" page (made-up brand)
│
├── docs/
│   ├── architecture.png      # exported diagram
│   ├── demo-script.md        # 🔵 MUSTHAQ — the 3-minute script
│   └── screenshots/
│
└── shared/
    └── tool_contract.md      # tool names + input/output JSON — agreed 12:15, changed only together
```

**Why this split:** each person owns whole folders, so merge conflicts are close to impossible. The one file both of us touch, `shared/tool_contract.md`, only changes after we've talked.

---

## 2. Branch + commit workflow (2 people, 6 hours)

Based on the guide's "simple branch strategy", tightened for a 6-hour event:

```
main                      ← always runs the demo; protected by habit (nobody pushes broken code)
├── swathi/mcp-tools      ← short-lived, merged every 60–90 min
├── swathi/monitor
├── musthaq/mazed-agent
└── musthaq/demo-page
```

**Rules**
1. **12:00:** Swathi creates the repo, skeleton, `.gitignore`, `.env.example`, `LICENSE`, and pushes to `main`. Musthaq clones.
2. **One branch per piece of work**, named `<name>/<thing>`. Live for at most 90 minutes.
3. **Merge by fast PR** (`gh pr create --fill`, then the other person glances at it for 2 minutes and merges). If the other person is mid-task: self-merge, but only if `python -m pytest mcp_server/tests` passes and the demo page still loads.
4. **Before starting a branch and before merging:** `git pull --rebase origin main`.
5. **Commit messages** use the guide's prefixes: `feat:`, `fix:`, `ui:`, `docs:`, `chore:`, `test:`. Commit at least every 30 minutes.
6. **Never** force-push to `main`. Never commit `.env`.
7. **Sync points** (5 min standup, both merged to main): **13:30**, **14:30 (go/no-go)**, **16:00**, **17:00**.
8. **17:00:** tag `demo-ready` (`git tag demo-ready && git push --tags`). If something breaks later: `git checkout demo-ready`.
9. **17:30: code freeze.** After that, only README/docs commits.

**GitHub Issues** (made at 12:05, labels from the guide: `urgent`, `backend`, `frontend`, `pitch`, `blocked`):
`MCP tools + rules` (Swathi) · `Monitor + replay` (Swathi) · `Mazed agent + Grok` (Musthaq) · `Screen share → verdict` (Musthaq) · `Demo page` (Musthaq) · `Backup video + README` (both).

---

## 3. `.env` and secrets

**`.gitignore` (first commit, before any key exists on disk):**
```
.env
.env.*
!.env.example
__pycache__/
.venv/
*.pyc
.DS_Store
*.mp4
*.mov
```

**`.env.example` (committed, no values):**
```
# LLM
XAI_API_KEY=
XAI_MODEL=                 # Grok model id from the hackathon brief
# Voice / video
MAZED_API_KEY=
MAZED_AGENT_ID=
# Data
ETHERSCAN_API_KEY=
COINGECKO_API_KEY=         # optional (demo key)
GOPLUS_APP_KEY=            # optional
# Tracing
LANGFUSE_PUBLIC_KEY=
LANGFUSE_SECRET_KEY=
LANGFUSE_HOST=https://cloud.langfuse.com
# Pine
DEMO_MODE=replay           # replay | live
WATCHED_ADDRESS=           # read-only public address for the demo portfolio
```

**Handling rules**
- Share keys **person to person** (password manager share or an end-to-end encrypted message), **never** in Git, issues, PR text, the Discord channel or screenshots.
- Each person keeps their own `.env` locally. Keys are read with `os.environ` / `python-dotenv` only, never hard-coded.
- **Pre-push check:** `git diff --cached | grep -iE "key|secret|sk-|xai-"` before every push. Better: install `gitleaks` tonight and run `gitleaks protect --staged`.
- **Demo-screen hygiene:** never open `.env` or the Langfuse settings page on the projector; hide key panels in dashboards.
- **If a key leaks:** rotate it right away (xAI console / Mazed dashboard). Removing it from history doesn't help once it's been pushed.
- **No wallet secrets anywhere.** Pine uses only public read-only addresses. There's no field for private keys or seed phrases, by design.
- **After the hackathon:** rotate or revoke all hackathon keys.

---

## 4. Submission README

Draft: [`PINE-draft.md`](PINE-draft.md). At 17:15–17:30:
- Copy it to the repo `README.md` (option A) or `PINE.md` (option B, and add a link at the very top of the guide's README).
- Replace every `TODO`, add 2–3 screenshots plus the backup video link, and check every link in an incognito window (the guide's 10-second test).
- Run the template's pre-submission checklist ([`readme-template.md`](../../docs/hackathon-guide/13-github-for-hackathons/templates/readme-template.md#readme-checklist-before-submission)).
