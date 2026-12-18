# Pine demo dashboard

Scenario-driven demo page: persistent **Portfolio** card (Lena’s synthetic book, with optional read-only address link), pick one of **10** situations, load X/news justification, then **Run & call** to join a LiveKit room with a live transcript.

`web/server.py` (Starlette, `127.0.0.1:8200`) serves the page, mints LiveKit tokens, exposes the scenario catalog, and proxies monitor crash/status. Secrets stay server-side.

## Run

```bash
pip install -r requirements.txt
python -m mcp_server.server      # :8000
python -m monitor.app            # :8100
python -m app.agent dev          # Pine joins new rooms
python -m web.server             # open http://127.0.0.1:8200
```

1. Enter an optional notify number (stored in the browser only for the demo label).
2. Select a scenario → portfolio + sources appear.
3. **Run & call** fires the monitor hook when needed, writes `.pine_state/demo_brief.json`, and starts the call.
4. Watch the live transcript on the right.

Footer note: full Mazed voice/video (including outbound phone) is possible; this page is the staged demo surface.

**Backup video:** `scripts/demo-up.sh` (sets `PINE_VOICE=sophie` + `DEMO_MODE=replay`) then `scripts/record-pine-demo.sh` (male Daniel narration mixed at export).

## API

| Method | Path | Purpose |
|---|---|---|
| GET | `/scenarios` | Catalog of 10 scenarios |
| POST | `/run` | `{"scenario":"crash","phone":"+43…"}` → brief + optional monitor crash |
| GET | `/brief` | Current demo brief |
| GET | `/portfolio` | Synthetic (or linked) watched portfolio for the dashboard card |
| POST | `/portfolio/connect` | `{"address":"0x…"}` — store a read-only wallet link stub |
| POST | `/portfolio/disconnect` | Clear linked address; back to synthetic demo data |
| POST | `/token` | Fresh LiveKit join token |
| GET/POST | `/status` `/crash` `/reset` | Proxied to monitor |

## Tests

```bash
python -m pytest web/tests -q
```
