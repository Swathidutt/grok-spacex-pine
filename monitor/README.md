# Pine monitor

Watches prices through the Pine MCP server, applies **deterministic rules** (`rules.py`), and opens an incident when something happens. The demo page's crash button goes here; `PINE_TOKEN` never reaches the browser.

## Run

```bash
conda activate pine
python -m mcp_server.server      # terminal 1 (port 8000)
python -m monitor.app            # terminal 2 (port 8100)
```

## Endpoints (for the demo page)

| Method | Path | What it does |
|---|---|---|
| `POST` | `/crash` | Sets a crash price on the MCP server and detects it immediately. Body optional: `{"scenario": "usdc_depeg"}` (default) or `{"scenario": "eth_crash"}` (current ETH price −20%) |
| `POST` | `/reset` | Clears price overrides and the active incident |
| `GET` | `/status` | `{"state": "watching" | "incident", "incident": {...}, "prices": {...}, "error": ...}`. Poll it every 1–2 s |
| `GET` | `/scenarios` | The crash scenarios |

```bash
curl -X POST localhost:8100/crash
curl localhost:8100/status
curl -X POST localhost:8100/reset
```

## Rules

| Rule | Event |
|---|---|
| Stablecoin (USDC, USDT, DAI, USDe, FRAX) below **0.97 USD** | `DEPEG` |
| 24h change **≤ −15%** | `CRASH` |
| Otherwise | `NONE` |

One incident at a time until `/reset`. The active incident is written to `.pine_state/active_incident.json` (gitignored), so the agent and tracing can read it; its `incident_id` is the Langfuse session id.

## Hook for task 17 (Pine speaks first)

```python
from monitor.app import monitor
monitor.on_incident(my_handler)   # called once per new incident with the incident dict
```

## Env (all optional)

| Var | Default |
|---|---|
| `WATCHED_ASSETS` | `USDC,ETH` |
| `MONITOR_INTERVAL_S` | `15` (CoinGecko free-tier friendly; `/crash` checks instantly) |
| `MONITOR_PORT` | `8100` |
| `PINE_MCP_BASE_URL` | `http://127.0.0.1:$PINE_PORT` |

If `LANGFUSE_PUBLIC_KEY` / `LANGFUSE_SECRET_KEY` are set, each incident is traced as `monitor.detect` → `rules.classify_event` with an `event_class` score. Tool calls (MCP + LiveKit agent) use the same keys via `mcp_server/tracing.py` (task 22).

## Tests

```bash
python -m pytest monitor/tests -q
```
