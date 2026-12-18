# Pine: submission notes

Working doc for the form at https://cursoraustria.com/submit (closes 18:00). Rubric evidence first, then draft answers.

Test count when this was written: **219 offline tests** (`python -m pytest -q`), plus the 10 golden-path scenarios (`python -m mcp_server.scenarios.harness`).

## Rubric → evidence

| Criterion (weight) | What a judge should see | Evidence in the repo | Demo step |
|---|---|---|---|
| **Agent capability (30%)** | Picks the right tool, chains tool → verdict, speaks first unprompted, switches mode on screen share, survives slow or failed tools | `app/agent.py` (`PineAgent`, `ScamShieldAgent`, `pine_tool` with 25 s / 10 KB limits, `watch_incidents`, `ScreenShareTrigger`); 5 tools in `mcp_server/tools/`; `tests/test_judge_cases.py::test_07_crash_opens_incident_and_speak_first_prompt_mentions_it`, `::test_08_scam_shield_hands_off_once_per_screen_share`, `::test_05_tool_timeout_in_the_agent_is_never_safe`; `app/tests/test_agent.py::test_speaks_once_per_new_incident`, `::test_wrapper_turns_exceptions_into_errors`; `app/tests/test_scam_shield.py` | 💥 Simulate crash → Pine speaks first within about 2 s. 🖥️ Share screen on `/demo-scam` → "I can see your screen, let me check it" → DANGER |
| **Usefulness & impact (25%)** | Real losses (honeypots, fake airdrops, panic selling at the bottom); real data, not mocks, in the live demo | README "The problem"; live sources GoPlus, DexScreener, Etherscan, RDAP, CoinGecko, Olostep (`mcp_server/tools/*.py`); judge cases 1–6 in `tests/test_judge_cases.py` (USDC SAFE, USDT CAUTION, `uniswap-airdrop-claim.xyz` and `un1swap.org` DANGER, honeypot DANGER, outage never SAFE) | Ask about USDC, then USDT, on the call: SAFE vs CAUTION (`CENTRALLY_ISSUED`) |
| **Use of Grok Build (15%)** | Grok Build as our coding agent: 5 commits on `main` co-authored by it (dashboard, opening report, Langfuse tracing, polling, recording). It is a build tool, not a runtime component: the live model is Mazed Percept-1 | `git log --grep "Grok Build"`: `f38eb2a` (PR #19), `42e8098` (PR #20), `426030a`, `adc3407` (PR #25), `2ff4f5b` (PR #26); see "How we used Grok Build" below | Langfuse trace of the tool calls (built with Grok Build, PR #19) |
| **Creativity (15%)** | An agent that calls *you*; "the agent proposes, the rules decide"; Scam Shield triggered by the screen share itself | `mcp_server/tools/rules.py` (pure function, every reason names its rule: `tests/test_judge_cases.py::test_10_*`); `app/agent.py::ScreenShareTrigger`; `web/demo-scam.html` (inert: `::test_12_*`, `web/tests/test_demo_scam.py`) | The verdict reasons read aloud name the rule, e.g. "BRAND_LOOKALIKE" |
| **Demo & pitch (15%)** | Live call, wow moment, safety lines, backup plan | `plan/11-pitch-script.md`; README "Run it"; `web/index.html` (Call, Share screen, Simulate crash, Reset, 10 scenarios); `mcp_server/scenarios/harness.py`; Langfuse trace of every tool call (`mcp_server/tracing.py`, `mcp_server/tests/test_tracing.py`); backup video | Full run: Call Pine → crash → Scam Shield → Langfuse trace → Reset |

### Safety (cuts across all criteria)

| Promise | Enforced by | Test |
|---|---|---|
| No buy/sell/hold advice | `INSTRUCTIONS`, `SCAM_SHIELD_INSTRUCTIONS`, speak-first prompts | `tests/test_judge_cases.py::test_09_*`, `app/tests/test_agent.py::test_instructions_cover_hard_rules` |
| Never asks for or reads seed phrases or keys | Same instructions | `::test_09_agent_instructions_refuse_trade_advice_and_secrets`, `app/tests/test_scam_shield.py::test_instructions_never_tell_pine_to_read_secrets_aloud` |
| Never SAFE on missing data | `rules.py` `DATA_MISSING` | `::test_05_*`, `mcp_server/tests/test_rules.py::test_each_missing_source_is_caution` |
| Secrets stay server-side | `web/server.py` `/token`, monitor proxy | `::test_11_*`, `web/tests/test_server.py::test_secret_never_in_response` |
| Read-only | No wallet, signing or transfer code anywhere | `web/tests/test_demo_scam.py::test_no_scripts_forms_or_external_resources` |

## Draft form answers

**Project name:** Pine

**One line:** Pine is a voice and vision AI agent that calls you when the market crashes and checks the tokens and links on your screen, so you don't get scammed or panic-sell.

**What it does:**
Crypto users lose money in two predictable ways: scams (honeypot tokens, fake airdrops, lookalike sites) and panic selling during a crash, often alone at 3 am. Pine is a live voice and video call. A monitor watches prices; when a deterministic rule fires (a stablecoin below $0.97, or a 24h drop of 15% or more), Pine speaks first and calmly explains what happened, separating verified data from rumours on X. Share your screen and Scam Shield starts by itself: Pine reads every website and 0x address on screen, checks them against live data and says SAFE, CAUTION or DANGER with the reasons. Pine is read-only, never asks for keys or seed phrases, and never gives buy, sell or hold advice.

**How it works:**
The browser joins a fresh LiveKit room. Mazed Percept-1 is the realtime model: it hears the user, speaks and sees the camera or screen share. It calls Pine's tools in the agent process: `get_price` (CoinGecko), `check_token_risk` (GoPlus, DexScreener, Etherscan), `check_domain` (RDAP, GoPlus phishing list, lookalike detection) and `gather_crash_context` (Olostep: X, Google News, CoinDesk). Every result goes to `risk_verdict`, a pure rule function with no LLM: any DANGER rule wins and a missing source is never SAFE. The model must say the verdict as returned and quote the rule names. The same tools are exposed over MCP (FastMCP). Every tool call is traced in Langfuse.

**Stack:** Python, LiveKit Agents, Mazed Percept-1 (realtime voice + vision), FastMCP, Starlette/uvicorn, httpx, Langfuse; data from CoinGecko, GoPlus, DexScreener, Etherscan, RDAP and Olostep; pytest (219 offline tests).

**Team:**
- Swathi Dutt: token and domain risk tools, risk rules, voice + vision agent, Scam Shield, demo web page
- Dhanish Gogri: MCP server and `get_price`, Olostep crash context, scenario harness, Langfuse tracing
- Rohith: monitor loop and event rules, crash button
- Musthaq: demo script and pitch

**Challenges targeted:**
- Best overall AI agent (SpaceXSI)
- Mazed challenge: voice and video call agent
- Crypto challenge (Crypto Club Vienna and Team1)

**How we used Grok Build:**

Grok Build was our coding agent during the event. Every commit it worked on carries the trailer `Co-authored-by: Grok Build <cursoragent@cursor.com>`, so the evidence is in the git history (`git log --grep "Grok Build"`). Five commits on `main`, all by Dhanish Gogri, reviewed by the team and merged:

| Commit | Merged via | What it built | Size |
|---|---|---|---|
| `f38eb2a` | PR #19 | Langfuse tracing on every tool call (MCP server and voice agent); `risk_verdict` scores the verdict | 10 files, +389 / −27 |
| `42e8098` | PR #20 | "Run & call" opens with a deterministic scenario report (`app/opening.py`), named agent dispatch from the join token, dashboard layout | 6 files, +676 / −155 |
| `426030a` | merge `d82d4e6` | Dashboard portfolio card with synthetic data and a read-only wallet-address stub, demo scripts | 15 files, +1083 / −29 |
| `adc3407` | PR #25 | Tighter dashboard polling, clearer linked-stub portfolio mode | 5 files, +204 / −54 |
| `2ff4f5b` | PR #26 ("Made with Grok Build") | Checked in the backup demo recording via Git LFS | 4 files, +9 / −2 |

Grok Build helped us build Pine; it is not part of Pine at runtime. The live voice and vision model is Mazed Percept-1, and SAFE / CAUTION / DANGER always comes from the fixed rules in `mcp_server/tools/rules.py`, never from a model.

**Links:**
- Repo: https://github.com/Swathidutt/grok-spacex-pine
- Demo video (backup recording, Git LFS): https://github.com/Swathidutt/grok-spacex-pine/blob/main/recordings/Recording_12_18_2026_5_23_35_PM.mp4 (direct download: https://media.githubusercontent.com/media/Swathidutt/grok-spacex-pine/main/recordings/Recording_12_18_2026_5_23_35_PM.mp4)
