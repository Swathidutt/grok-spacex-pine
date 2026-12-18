#!/usr/bin/env bash
# Record → caption → export the Pine OpenScreen demo (~3 min).
# Pine agent = female (sophie) via system audio.
# Male narrator (macOS say -v Daniel) mixed in at export.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

# Prefer the .app binary: the Homebrew symlink breaks Electron helper lookup.
if [[ -z "${OPENSCREEN:-}" ]]; then
  if [[ -x /Applications/Openscreen.app/Contents/MacOS/Openscreen ]]; then
    OPENSCREEN=/Applications/Openscreen.app/Contents/MacOS/Openscreen
  else
    OPENSCREEN=/opt/homebrew/bin/openscreen
  fi
fi
REC_DIR="$ROOT/recordings"
PROJECT="$REC_DIR/pine-demo.openscreen"
OUT_MP4="$REC_DIR/pine-demo.mp4"
NARRATION_TXT="$ROOT/demo/narration-male.txt"
NARRATION_M4A="$REC_DIR/narration-male.m4a"
# Male English voice for dictation / explaining the demo
NARRATION_VOICE="${NARRATION_VOICE:-Daniel}"

if [[ ! -x "$OPENSCREEN" ]]; then
  echo "error: openscreen not found at $OPENSCREEN" >&2
  echo "  brew install --cask openscreen" >&2
  exit 1
fi

echo "== preflight =="
"$ROOT/scripts/demo-health.sh"

mkdir -p "$REC_DIR"

if [[ ! -f "$NARRATION_TXT" ]]; then
  echo "error: missing $NARRATION_TXT" >&2
  exit 1
fi

echo "== male narration ($NARRATION_VOICE) =="
# Render once; reuse if present unless FORCE_NARRATION=1
if [[ ! -f "$NARRATION_M4A" || "${FORCE_NARRATION:-}" == "1" ]]; then
  say -v "$NARRATION_VOICE" -f "$NARRATION_TXT" -o "$NARRATION_M4A" --file-format=m4af
  echo "wrote $NARRATION_M4A"
else
  echo "reusing $NARRATION_M4A (set FORCE_NARRATION=1 to rebuild)"
fi

cat <<'EOF'

== click-through (~3 min) ==
Pine = female (sophie) on the call. Male Daniel narration is mixed at export.
See also: demo/CLICKTHROUGH.md

  0:00  Focus the browser window titled "Pine" (http://127.0.0.1:8200/).
  0:05  Select scenario: USDC depeg (crash).
  0:15  Click Run & call — wait for sophie to open with the depeg brief.
  1:00  In a second tab, open http://127.0.0.1:8300/ (FROSTY demo page).
  1:20  Back on the call UI → Share screen (share that tab).
  1:30  Wait for Scam Shield → DANGER (don't connect / don't sign).
  2:30  Click Reset (optional: End call first).
  2:45  Stop recording (Ctrl+C in this terminal).

Press Enter when ready to start openscreen record…
EOF
read -r _

echo
echo "== recording =="
echo "Capturing window 'Pine' + system audio (Pine/sophie). No mic."
echo "Ctrl+C when the take is done."
echo

rm -f "$PROJECT"

set +e
"$OPENSCREEN" record \
  --window Pine \
  --system-audio \
  --cursor editable-overlay \
  --project "$PROJECT"
record_status=$?
set -e

if [[ ! -f "$PROJECT" ]]; then
  echo "error: project not written ($PROJECT). record exit=$record_status" >&2
  echo "Check macOS permissions: Screen Recording, Accessibility, System Audio." >&2
  exit 1
fi

echo
echo "== captions (from Pine / system audio track) =="
"$OPENSCREEN" captions "$PROJECT"

echo
echo "== export (auto-zoom + male narration mix) =="
"$OPENSCREEN" export "$PROJECT" \
  -o "$OUT_MP4" \
  --quality good \
  --fps 30 \
  --auto-zoom \
  --audio "$NARRATION_M4A" \
  --audio-mode mix

echo
echo "done: $OUT_MP4"
echo "  agent voice: sophie (female)"
echo "  narrator:    $NARRATION_VOICE (male) mixed under/over system audio"
