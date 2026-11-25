#!/usr/bin/env bash
# On the pod: Difix-ref on every *_chase_clean.mp4 in OUTDIR (with its _ref.mp4). Usage: scripts/pod_fix_all.sh OUTDIR
export HF_HOME=/workspace/hf
for c in "$1"/*_tesla_clean.mp4; do
  r="${c%_tesla_clean.mp4}_ref.mp4"
  /workspace/difix-venv/bin/python fix.py --clean "$c" --ref "$r" 2>&1 | grep '^{"frames"'
done
