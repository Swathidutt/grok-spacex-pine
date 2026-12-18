# Pine OpenScreen click-through (~3 min)

**Voices**
- **Pine on the call:** female (`PINE_VOICE=sophie`) — system audio
- **Demo dictation / explaining what happens:** male macOS voice **Daniel** — mixed at export from `demo/narration-male.txt`

Operator clicks; stay quiet on the mic. OpenScreen records system audio only.

Aligned to `plan/11-pitch-script.md`. Full stack: `scripts/demo-up.sh` then `scripts/record-pine-demo.sh`.

## Before record

1. Open **Openscreen.app** once from Applications (accept prompts). In **System Settings → Privacy & Security**, grant Openscreen: **Screen Recording**, **Accessibility**, and **System Audio**.
2. Confirm agent is sophie: `scripts/demo-up.sh` exports `PINE_VOICE=sophie`. If the agent was started with derek, restart it.
3. Open **http://127.0.0.1:8200/** in a window whose title contains **Pine**.
4. Second tab ready: **http://127.0.0.1:8300/** (FROSTY demo page — local only).
5. Leave LiveKit mic off.

## Timed beats

| Time | You (silent) | Expect |
|---|---|---|
| 0:00 | Focus the **Pine** window. Start recording if not already. | Clean dashboard |
| 0:05 | Select **USDC depeg**. | Portfolio + sources |
| 0:15 | Click **Run & call**. | Call connects; **sophie** opens with depeg facts, no buy/sell advice |
| ~1:00 | Open / focus **http://127.0.0.1:8300/**. | Large `0x1111…1111` visible |
| ~1:20 | Back on call UI → **Share screen**. | Scam Shield handoff |
| ~1:30–2:20 | Hold still. Do not click Connect/Claim. | **DANGER** — don't connect / don't sign |
| ~2:30 | **Reset** (and **End call** if still live). | Idle dashboard |
| ~2:45 | **Ctrl+C** in the record terminal. | Captions + export with male narration mix |

## After

- Output: `recordings/pine-demo.mp4`
- Narration audio: `recordings/narration-male.m4a` (rebuild with `FORCE_NARRATION=1`)
- Tear down when done: `scripts/demo-down.sh`

## Hard rules

- Never say buy / hold / sell as advice.
- Read-only addresses only. No keys or seed phrases.
- Demo airdrop page is fiction; never click Connect/Claim.
