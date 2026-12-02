#!/usr/bin/env bash
# Run from C root after round6_replay.sh.
set -euo pipefail
w=$(realpath "${1:?round6 work directory}")
d=7abf75d98710c085b34a1119963e2e4cfc193e5f
git cat-file -e "$d^{commit}" 2>/dev/null || git fetch --no-tags origin "$d"
mkdir "$w/D6"
git archive "$d" cfsd/geometry rv tools/export_web3d.py reports/DIY-D/round6 | tar x -C "$w/D6"
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 CUDA_VISIBLE_DEVICES= PYTHONDONTWRITEBYTECODE=1
git_dir=$(git rev-parse --absolute-git-dir)
for scene in kitti outdoor; do
    (cd "$w/D6" && GIT_DIR="$git_dir" PYTHONPATH="$PWD" bash cfsd/geometry/round6_replay.sh "$w/$scene/observed" "$w/$scene-d6" 0 warm 20)
    args=()
    [[ $scene != kitti ]] || args+=(--published "$w/D6/reports/DIY-D/round6/kitti-frames.json")
    PYTHONPATH="$w/D5:$w/B" python -m cfsd.enhance.round6_d "$w/$scene" "$w/$scene-d6" "$w/$scene-d-pair" "${args[@]}"
done
PYTHONPATH="$w/D5:$w/B" python -m cfsd.enhance.round6_camera03 "$w/kitti" "$w/kitti-d-pair/r5" "$w/kitti-d-pair/d6" "$w/kitti-d-pair/scores.json" "$w/d-cam03.json" --label d6
