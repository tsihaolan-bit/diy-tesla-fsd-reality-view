#!/usr/bin/env bash
set -euo pipefail
w=$(realpath -m "${1:?pass a fresh private path}")
mkdir "$w"
d=2ad89090f37d74dcb78c8d156aba5e3011bd09dd
git cat-file -e "$d^{commit}" 2>/dev/null || git fetch --no-tags origin "$d"
git archive "$d" cfsd/geometry rv tools/export_web3d.py reports/DIY-D/round5/road | tar x -C "$w"
export PYTHONPATH="$w" PYTHONDONTWRITEBYTECODE=1 CUDA_VISIBLE_DEVICES= OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
raw=${2:-"$w/raw"}
python -m cfsd.geometry.road_clip "$raw" "$w/out"
for pair in raw-hashes:raw-hashes demo/frames:frames evaluation:evaluation; do
    cmp "$w/out/${pair%:*}.json" "$w/reports/DIY-D/round5/road/${pair#*:}.json"
done
python -m cfsd.enhance.kitti_holdout "$raw" "$w/out" "$w/quality.json"
