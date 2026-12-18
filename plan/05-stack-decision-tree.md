# 05 · Stack Decision Tree: Pine

Source: `05-tech-stack-chooser/templates/stack-decision-tree.md`.

## Path taken
- **Step 1:** Backend service (agent tools + monitor) plus a small web page → Step 2C, then Step 2A.
- **Step 2C (Python):** FastMCP for tools. Database: **no**, file-based replay fixtures and cached API responses.
- **Step 2A (web page):** Static HTML/JS, no SSR, no backend of its own. Recommended; TODO: confirm with Musthaq.
- **Step 3B (budget $0):** Yes, free tiers and hackathon credits only.
- **24/7 backend?** No. Run locally, expose with cloudflared or ngrok only if Mazed needs to reach it.

## Stack chosen
| Part | Choice | Source |
|---|---|---|
| MCP server | FastMCP (Python), 6 tools | idea card |
| Rules | `risk_verdict`, pure Python, no LLM | idea card |
| Monitor | Python loop, replay mode | idea card |
| Brain | Grok (xAI API) | idea card |
| Voice, video, screen | Mazed agent | idea card |
| Tracing | Langfuse | idea card |
| Demo page | Static HTML/JS (recommended) | recommendation |
| Hosting | Local laptop + tunnel | idea card |

## Team-size path (2 people)
- Swathi: backend (MCP, rules, monitor).
- Musthaq: agent and demo page.
- Shared JSON tool contract agreed at 12:15, the Python equivalent of shared types on day 1.

## Avoid
- Docker, a database, or auth. Pine has no accounts (cut list in the idea card).
- A second LLM or extra APIs beyond the 7 in the idea card.
- Anything the team can't explain in one line.

## Rule of thumb
If the stack makes the demo harder to explain, cut it. Pine's one-liner: **"Grok talks; the rules decide."**
