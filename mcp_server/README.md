# Pine MCP server

FastMCP tool server over **streamable HTTP**. MCP clients (e.g. the Inspector, or any MCP-capable agent) call tools here; the monitor hits the demo crash hook. In a voice call, Pine's agent runs the same tools in-process.

Tool shapes: [`../shared/tool_contract.md`](../shared/tool_contract.md).

---

## Setup

- **Python 3.10+** required.
- Install deps (pin is intentional):

  ```bash
  pip install -r requirements.txt
  # or: uv pip install -r requirements.txt
  ```

  `requirements.txt` pins `mcp[cli]>=1.20,<2`. **Do not upgrade to mcp 2.x** — it renamed `FastMCP` → `MCPServer` and `from mcp.server.fastmcp import FastMCP` breaks.

- Copy env template (never commit `.env`):

  ```bash
  cp .env.example .env
  ```

  Fill `PINE_TOKEN`, optional `COINGECKO_API_KEY`, `DEMO_MODE`, etc. See `.env.example`.

---

## Run

```bash
python -m mcp_server.server
```

| Endpoint | Notes |
|---|---|
| `http://127.0.0.1:8000/mcp` | MCP (streamable HTTP, **stateless**, JSON responses) |
| `http://127.0.0.1:8000/health` | Open (no token). Lists tools + demo overrides |

Host/port: `PINE_HOST` / `PINE_PORT` (defaults `127.0.0.1` / `8000`).

---

## Auth

If `PINE_TOKEN` is set, every path except `/health` requires one of:

1. `Authorization: Bearer <token>`
2. `X-Pine-Token: <token>`
3. `?token=<token>` on the URL (for Mazed if it cannot set headers)

Never paste the token into git, PRs, or screenshots. Use `$PINE_TOKEN` from your local `.env`.

---

## Testing

```bash
# Server must already be running
python -m mcp_server.smoke_test                  # defaults: ETH, USDC
python -m mcp_server.smoke_test http://127.0.0.1:8000/mcp ETH USDC BTC
python -m pytest mcp_server/tests -q
```

**MCP Inspector (UI)**

```bash
npx @modelcontextprotocol/inspector
```

- Transport: **Streamable HTTP**
- URL: `http://127.0.0.1:8000/mcp`
- Authentication: Bearer → paste `$PINE_TOKEN`

**MCP Inspector (CLI)**

```bash
npx @modelcontextprotocol/inspector --cli http://127.0.0.1:8000/mcp \
  --transport http \
  --header "Authorization: Bearer $PINE_TOKEN" \
  --method tools/call \
  --tool-name get_price \
  --tool-arg asset=ETH
```

---

## Tunnel (Rohith → Mazed)

DNS-rebinding Host check is **disabled on purpose** so cloudflared works; **token is the access control**.

```bash
cloudflared tunnel --url http://127.0.0.1:8000
```

Give Mazed:

```text
https://<random>.trycloudflare.com/mcp?token=$PINE_TOKEN
```

(or the same URL without query param if Mazed can send `Authorization: Bearer`).

---

## Demo crash hook (Rohith / monitor)

Simulate a depeg so `get_price` returns `source: "demo-simulation"` until cleared.

```bash
# Set override
curl -s -X POST "http://127.0.0.1:8000/demo/price-override" \
  -H "Authorization: Bearer $PINE_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"asset":"USDC","price":0.88,"change_24h_pct":-12,"note":"Replay of March 2023 USDC depeg"}'

# List
curl -s "http://127.0.0.1:8000/demo/price-override" \
  -H "Authorization: Bearer $PINE_TOKEN"

# Clear one asset
curl -s -X DELETE "http://127.0.0.1:8000/demo/price-override" \
  -H "Authorization: Bearer $PINE_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"asset":"USDC"}'

# Clear all (empty body)
curl -s -X DELETE "http://127.0.0.1:8000/demo/price-override" \
  -H "Authorization: Bearer $PINE_TOKEN"
```

---

## `DEMO_MODE` and cache

| Mode | Behaviour |
|---|---|
| `live` (default) | Hit CoinGecko; on failure / 429 fall back to cache (`source: "cache"`, `stale: true`) |
| `replay` | Prefer cache first (offline-friendly demos) |

Cache files: `mcp_server/cache/prices/`.

CoinGecko **demo** key: historical prices only for the **past 365 days**.

---

## Langfuse tracing (task 22)

When `LANGFUSE_PUBLIC_KEY` + `LANGFUSE_SECRET_KEY` are set (and optional `LANGFUSE_HOST`), every MCP tool call is a live Langfuse **`tool`** observation. Traces flush immediately so the project UI updates during the demo. `risk_verdict` also scores the categorical `verdict`. Without keys, tools run unchanged.

The LiveKit agent (`app/agent.py`) uses the same helper, so voice-call tool use shows up too. Active monitor incidents set Langfuse `session_id` to the `incident_id`.

```bash
# .env
LANGFUSE_PUBLIC_KEY=pk-lf-...
LANGFUSE_SECRET_KEY=sk-lf-...
LANGFUSE_HOST=https://cloud.langfuse.com
```

Smoke one tool span:

```bash
python -c "import asyncio; from mcp_server.tracing import traced_tool; from mcp_server.tools import rules
@traced_tool
async def risk_verdict(facts):
    return rules.evaluate(facts)
print(asyncio.run(risk_verdict({'ok': True, 'url': 'x.com', 'domain': 'x.com', 'on_phishing_list': True, 'sources': ['rdap'], 'missing_sources': []})))"
```

Then open Langfuse → Traces and filter by tag `tool`.

---

## Scenario harness (task 18)

One command for **ten** golden paths:

1. crash (USDC DEPEG) · 2. honeypot DANGER · 3. fake domain DANGER · 4. USDT CAUTION · 5. USDC SAFE  
6. ETH CRASH · 7. official domain SAFE · 8. new domain CAUTION · 9. low liquidity DANGER · 10. crash-context skip

```bash
python -m mcp_server.scenarios.harness          # offline (mocked HTTP) — CI / demo laptop
python -m mcp_server.scenarios.harness --live   # live GoPlus/Etherscan/RDAP where applicable
python -m pytest mcp_server/tests/test_scenarios.py -q
```

Done when all ten print `PASS`.

---

## Crash context (Olostep)

When an asset/portfolio drop is ≥ `CRASH_CONTEXT_THRESHOLD_PCT` (default 5), call MCP tool `gather_crash_context`. It scrapes **X search + Google News + CoinDesk** via Olostep and returns snippets for Pine to quote.

```bash
# .env
OLOSTEP_API_KEY=...          # redeem promo GRKOLO50K at https://www.olostep.com/dashboard/plans
CRASH_CONTEXT_THRESHOLD_PCT=5
```

Below the threshold the tool returns `triggered: false` and spends no credits.

---

## Adding a tool (Swathi)

1. Write an `async` function with type hints + docstring in `mcp_server/tools/<file>.py`.
2. Return a `dict` with `ok: true|false` (see tool contract).
3. Register in `server.py`:

   ```python
   mcp.tool(annotations=READ_ONLY)(traced_tool(module.fn))
   ```

4. Keep tools read-only; never emit buy/hold/sell advice. Put SAFE/CAUTION/DANGER only in `risk_verdict` rules.
