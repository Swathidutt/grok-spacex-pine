# Pine demo dashboard

Scenario-driven demo page: persistent **Portfolio** card (Lena’s synthetic book, with optional read-only address link), pick one of **10** situations, load X/news justification, then **Run & call** to join a LiveKit room with a live transcript. Pine opens the call with a report on the scenario. The page also keeps a call history and has a dark mode (both saved in the browser's localStorage).

`web/server.py` (Starlette, `127.0.0.1:8200`) serves the page, mints LiveKit tokens, exposes the scenario catalog, and proxies monitor crash/status. Secrets stay server-side.

## Run

```bash
pip install -r requirements.txt
python -m mcp_server.server      # :8000
python -m monitor.app            # :8100
python -m app.agent dev          # registers as agent "pine"; the join token dispatches it
python -m web.server             # open http://127.0.0.1:8200
```

1. Enter an optional notify number (stored in the browser only for the demo label).
2. Select a scenario → stage shows the title/blurb (portfolio card stays above; sources load on run).
3. **Run & call** loads the brief and sources, resets the monitor and fires its hook when needed, writes `.pine_state/demo_brief.json`, and starts the call.
4. The transcript opens with Pine's report (from `GET /opening`), then follows the call live.
5. Earlier calls appear under **Call history**; **Clear history** empties it. The header button switches dark mode.

Footer note: full Mazed voice/video (including outbound phone) is possible; this page is the staged demo surface.

**Backup video:** `scripts/demo-up.sh` (sets `PINE_VOICE=sophie` + `DEMO_MODE=replay`) then `scripts/record-pine-demo.sh` (male Daniel narration mixed at export).

## API

| Method | Path | Purpose |
|---|---|---|
| GET | `/scenarios` | Catalog of 10 scenarios |
| POST | `/run` | `{"scenario":"crash","phone":"+43…"}` → brief + optional monitor crash |
| GET | `/brief` | Current demo brief |
| GET | `/portfolio` | Synthetic demo book (`mode: synthetic`), or address-saved stub (`mode: linked-stub`) still using synthetic holdings |
| POST | `/portfolio/connect` | `{"address":"0x…"}` — save a read-only address stub (does not fetch live balances) |
| POST | `/portfolio/disconnect` | Clear linked address; back to synthetic demo data |
| POST | `/token` | Fresh LiveKit join token; dispatches the agent named by `PINE_AGENT_NAME` (default `pine`) |
| GET | `/opening` | Opening report text for the active brief or incident (`app/opening.py`) |
| GET/POST | `/status` `/crash` `/reset` | Proxied to monitor |

## Tests

```bash
python -m pytest web/tests -q
```
