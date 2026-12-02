#!/usr/bin/env bash
# Run from the D checkout. B_SOURCE is a capture's observed/ directory.
set -euo pipefail
source_dir=$(realpath "${1:?B_SOURCE required}")
out=$(realpath -m "${2:?new output directory required}")
delay=${3:-0}
mode=${4:-warm}
every=${5:-0}
mkdir "$out"
python -c 'import time; print(time.monotonic_ns())' > "$out/launch-monotonic-ns"
pin=38f209164a8915bd48eae9975c00770b5e985218
git cat-file -e "$pin^{commit}" 2>/dev/null || git fetch --no-tags origin "$pin"
mkdir "$out/B"
git archive "$pin" cfsd/sensors | tar -xC "$out/B"
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1
opts=()
case "$mode" in warm) opts+=(--warm-export);; cold) ;; *) exit 2;; esac
python -m cfsd.geometry.session_follow "$out/feed" "$out/live" --packed --voxel .075 --samples 7000 --points 48000 --source-ready --checkpoint-every "$every" "${opts[@]}" >"$out/d.log" 2>&1 &
consumer=$!
trap 'kill "$consumer" 2>/dev/null || true' EXIT
python -c 'import time; print(time.monotonic_ns())' > "$out/producer-launch-ns"
PYTHONPATH="$out/B:$PWD" python -m cfsd.sensors.timed_replay --input "$source_dir" --output "$out/feed" --one-way-delay-ms "$delay" > "$out/b.log"
wait "$consumer"
trap - EXIT
