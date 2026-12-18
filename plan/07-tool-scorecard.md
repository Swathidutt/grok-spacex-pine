# 07 · Tool Scorecard: Pine

Source: `07-vibe-coding-tools/templates/tool-scorecard.md`. The plan does not name an editor or coding agent, so these are choices for the team.

## Workflow choice (one of each)
- **Editor:** TODO: confirm (one editor for both of us).
- **Coding agent:** TODO: confirm (for multi-file Python work and tests).
- **Architecture, debugging, docs:** Claude or Grok, in a chat tab.
- **Deploy:** none. Local run plus tunnel.

## Best use per tool
| Tool | Best use for Pine | Risk |
|---|---|---|
| Editor with AI assist | Implementing the 6 tools, rules, monitor | Over-generation; invents tool names |
| Coding agent | One task at a time: "implement `check_domain` against a fixture" | Changes files outside its scope |
| Chat model | Explaining a GoPlus or Etherscan response; prompt drafts | Confident but wrong code |
| Grok (xAI) | Runtime brain, not a dev tool | Must cite tool output |

## Pine rules for agents
- One agent, one task, one diff. Commit between tasks.
- Every task ends with a run: `pytest` for rules, plus one replay run.
- Agent may touch `mcp_server/`, `rules/`, `monitor/`, `demo/`. Human reviews anything touching keys, `.env*`, or deploy config.
- No real keys in prompts. Paste error text, not secrets.
- Only read-only RPC and API calls. No `rm -rf`, no auto-deploy.

## Split for 2
- Swathi drives the agent on the MCP server and rules.
- Musthaq drives it on the demo page and the Mazed agent.
- Each person reviews the other's diff before merge.

## Golden rule
We can explain every line in Pine. If not, we rewrite it before the demo.
