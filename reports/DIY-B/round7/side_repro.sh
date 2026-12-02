#!/usr/bin/env bash
# Run from B root: bash side_repro.sh E_ARCHIVE D_LIVE FINAL_CUTOFF NEW_OUTPUT NODE_MODULES PORT [SIDE_COMPARE_ARGS]
set -euo pipefail
e_archive=$(realpath "${1:?pinned E source archive}")
export_dir=$(realpath "${2:?D session with published web snapshots}")
cutoff=${3:?final capture cutoff}
out=$(realpath -m "${4:?new output directory}")
deps=$(realpath "${5:?pinned offline JS dependencies}")
port=${6:?unused loopback port}
shift 6
export CUDA_VISIBLE_DEVICES= OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
origin="http://127.0.0.1:$port"
PYTHONPATH="$e_archive:$PWD" python -B -m cfsd.viewer.serve --offline --port "$port" \
  --live-export "$export_dir" --deps "$deps" --final-cutoff-ns "$cutoff" >"$out.viewer.log" 2>&1 &
server=$!
trap 'kill "$server" 2>/dev/null || true' EXIT
for n in {1..60}; do
    if curl -fsS "$origin/live.json" >"$out.live.json" 2>/dev/null; then break; fi
    sleep .2
done
PYTHONPATH="$PWD" python -B reports/DIY-B/round7/side_compare.py "$origin" "$export_dir" "$out" "$@"
