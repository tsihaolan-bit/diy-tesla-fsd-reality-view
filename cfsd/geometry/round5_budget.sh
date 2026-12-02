#!/usr/bin/env bash
set -euo pipefail
w=$(realpath -m "${1:?new private output directory required}")
mkdir -p "$w/B"
pin=3c2353bb67bbac948759522b62a7aa6044884ce1
git cat-file -e "$pin^{commit}" 2>/dev/null || git fetch --no-tags origin "$pin"
git archive "$pin" cfsd/sensors | tar -xC "$w/B"
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
for size in 320x240 640x480; do
    PYTHONPATH="$w/B:$PWD" python -m cfsd.sensors.round4_capture --resolution "$size" --layout front-side --profile full --output "$w/src-$size" --evaluation "$w/eval-$size" > "$w/$size.json"
    PYTHONPATH="$w/B:$PWD" python -m cfsd.sensors.timed_replay --rate 1000 --input "$w/src-$size" --output "$w/feed-$size" > "$w/feed-$size.log"
done
for size in 320x240 640x480; do
    for n in 50 300; do
        for mode in baseline packed; do
            args=(); if [[ $mode = packed ]]; then args+=(--packed); fi
            python -m cfsd.geometry.tests.round5_budget "$w/feed-$size" "$w/bench-$size-$n-$mode" "$n" --evaluation "$w/eval-$size" "${args[@]}"
        done
    done
done
for mode in baseline packed; do
    args=(); if [[ $mode = packed ]]; then args+=(--packed); fi
    python -m cfsd.geometry.tests.round5_budget "$w/feed-640x480" "$w/dense-$mode" 50 --evaluation "$w/eval-640x480" --samples 400000 --points 150000 "${args[@]}"
done
python -m cfsd.geometry.tests.budget_summary "$w" "$w/budget.json"
