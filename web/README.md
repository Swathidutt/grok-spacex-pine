# Pine web call page

One page with a **📞 Call Pine** button: each call joins a fresh LiveKit room (`pine-<id>`) with your mic, so Pine is always dispatched to a new room, plays Pine's voice, can share your screen, and shows live prices and the active incident from the monitor.

`web/server.py` (Starlette, `127.0.0.1:8200`) mints the join token with `livekit-api`. `LIVEKIT_API_SECRET` and `PINE_TOKEN` stay on the server, and the browser only gets a 30-minute join token. `/crash`, `/reset` and `/status` are proxied to the monitor on `:8100`, so there are no CORS issues.

## Run

Uses the same repo-root `.env` as the agent (`LIVEKIT_URL`, `LIVEKIT_API_KEY`, `LIVEKIT_API_SECRET`). From the repo root:

```bash
pip install -r requirements.txt
python -m mcp_server.server      # terminal 1, port 8000
python -m monitor.app            # terminal 2, port 8100
python -m app.agent dev          # terminal 3 (Pine joins new rooms automatically)
python -m web.server             # terminal 4, then open http://127.0.0.1:8200
```

Click **Call Pine** and allow the microphone. **💥 Simulate crash** makes Pine speak first within about 2 s. Click **↺ Reset** before the next run.

Optional env: `PINE_WEB_PORT` (default 8200), `PINE_MONITOR_URL` (default `http://127.0.0.1:8100`).

Live transcripts show up when the agent publishes `lk.transcription` text streams. If it doesn't, the call still works without them.

## Tests

```bash
python -m pytest web/tests -q     # offline: token grants/TTL, secret never returned, monitor proxy
```
