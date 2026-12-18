# 08 · Hourly Build Plan: Pine (6-hour sprint)

Source: `08-build-fast-framework/templates/hourly-plan.md`. Two people, 12:00–18:00. Times match the idea card.

## 12:00–13:00 · Scope and scaffold
**Deliverable:** Repo skeleton, `.env.example`, tool contract (12:15), Mazed hello-world call with Grok (12:30).
**Checkpoint:** Does a call start and reach Grok? Yes = green.
**If behind:** Musthaq mocks the tools; Swathi pushes the skeleton only.

## 13:00–14:00 · Core tools
**Deliverable:** FastMCP server with `check_token_risk`, `check_domain`, `risk_verdict` and tests (Swathi). Mazed agent calling mocked tools, demo page skeleton (Musthaq).
**Checkpoint:** Does `risk_verdict` return SAFE, CAUTION or DANGER from fixtures?

## 14:00–14:30 · Real data
**Deliverable:** `get_price`, `get_portfolio`, `explain_event`, replay snapshot. Agent wired to the real MCP server.
**Checkpoint:** Does a real tool run during a call?

## 14:30 · Go / no-go
**Yes:** continue. **No:** Scam Shield only. Drop the monitor and replay.

## 14:30–16:00 · Monitor and vision
**Deliverable:** Monitor loop with replay trigger, Langfuse traces, screen share → vision → tools, verdict card.
**Checkpoint:** Does the USDC replay start a call on its own?

## 16:00–17:00 · Lock the demo
**Deliverable:** All demo responses cached, bugs fixed, full demo run three times, voice prompt tuned.
**Checkpoint:** Three clean runs in a row in `DEMO_MODE=replay`.
**17:00:** tag `demo-ready`.

## 17:00–17:30 · Record and polish
**Deliverable:** Backup video by 17:15, scam page polish, README and screenshots, final merge.
**Checkpoint:** Video plays from YouTube.
**17:30:** code freeze.

## 17:30–18:00 · Submit and rehearse
**Deliverable:** Submission sent, two rehearsals, devices charged.
**Checkpoint:** Confirmation screenshot saved.
