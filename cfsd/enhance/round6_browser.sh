#!/usr/bin/env bash
# Run after round6_replay.sh. Use E's validated private Three/Spark node_modules and Playwright.
set -euo pipefail
w=$(realpath "${1:?work directory}")
deps=$(realpath "${2:?private E-compatible node_modules}")
s=${3:?kitti or outdoor}
case $s in kitti) anchor=vehicle;; outdoor) anchor=camera;; *) exit 2;; esac
port=${C6_PORT:-18646}
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 CUDA_VISIBLE_DEVICES= PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$w/E:$w/B:$w/D5"
session="$w/$s-e-e6/session"
cutoff=$(python -c 'import sys,json; print(json.load(open(sys.argv[1]))["snapshots"][-1]["observation_cutoff_ns"])' "$session/web/index.json")
python -m cfsd.viewer.serve --offline --port "$port" --deps "$deps" --live-export "$session" --b-capture "$w/$s/rig" --final-cutoff-ns "$cutoff" >"$w/$s-viewer-server.log" 2>&1 &
pid=$!
trap 'kill "$pid" 2>/dev/null || true' EXIT
for i in {1..60}; do
    if curl -fsS "http://127.0.0.1:$port/live.json" >/dev/null 2>&1; then break; fi
    sleep .15
done
DIY_ROAD_ANCHOR="$anchor" DIY_ROAD_CAPTURE="$w/$s" DIY_ROAD_URL="http://127.0.0.1:$port" DIY_ROAD_OUT="$w/$s-viewer.json" node "$w/E/cfsd/viewer/tests/road_replay.cjs"
