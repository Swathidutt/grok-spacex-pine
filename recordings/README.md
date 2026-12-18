# Recordings

OpenScreen capture pipeline for the Pine pitch backup video.

```bash
scripts/demo-up.sh
# open http://127.0.0.1:8200/ (window title: Pine)
scripts/record-pine-demo.sh   # record → captions → export
scripts/demo-down.sh
```

Produces `pine-demo.openscreen` then `pine-demo.mp4` (gitignored). Click path: `demo/CLICKTHROUGH.md`.

OpenScreen needs Screen Recording + Accessibility + System Audio; run via the `.app` binary (scripts already prefer it over the brew symlink).
