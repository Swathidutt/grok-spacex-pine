# Recordings

OpenScreen capture pipeline for the Pine pitch backup video.

```bash
scripts/demo-up.sh
# open http://127.0.0.1:8200/ (window title: Pine)
scripts/record-pine-demo.sh   # record → captions → export
scripts/demo-down.sh
```

Produces `pine-demo.openscreen` then `pine-demo.mp4` (local; OpenScreen projects stay gitignored). Click path: `demo/CLICKTHROUGH.md`.

**Checked-in demo cut:** `Recording_12_18_2026_5_23_35_PM.mp4` (Git LFS).

OpenScreen needs Screen Recording + Accessibility + System Audio; run via the `.app` binary (scripts already prefer it over the brew symlink).
