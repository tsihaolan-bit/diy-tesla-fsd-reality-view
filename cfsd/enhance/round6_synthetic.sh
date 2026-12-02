#!/usr/bin/env bash
# From C checkout, after round6_d_replay.sh. Use an unused output root.
set -euo pipefail
w=$(realpath "${1:?work directory with B and D6}")
out=$(realpath -m "${2:?new private synthetic output directory}")
mkdir "$out"
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 CUDA_VISIBLE_DEVICES=
PYTHONPATH="$w/B" python -m cfsd.sensors.round4_capture --resolution 64x40 --layout front-side --profile full --output "$out/sim" --evaluation "$out/sim-heldout" >"$out/sim-source.json"
git_dir=$(git rev-parse --absolute-git-dir)
for delay in 0 2000; do
    (cd "$w/D6" && GIT_DIR="$git_dir" PYTHONPATH="$PWD" bash cfsd/geometry/round6_replay.sh "$out/sim" "$out/sim-d6-$delay" "$delay" warm 0)
done
python -m cfsd.enhance.round6_synthetic "$out" "$out/synthetic.json"
