#!/usr/bin/env bash
# Usage from D repository root: bash cfsd/geometry/round7_prepare.sh NEW_DIRECTORY [OBSERVED]
set -euo pipefail
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
w=$(realpath -m "${1:?new directory}")
mkdir "$w"
b=38f209164a8915bd48eae9975c00770b5e985218
if [[ $# -ge 2 ]]; then
    observed=$(realpath "$2")
else
    git cat-file -e "$b^{commit}" 2>/dev/null || git fetch --no-tags origin "$b"
    mkdir "$w/B"
    git archive "$b" cfsd/sensors | tar -xC "$w/B"
    PYTHONPATH="$w/B:$PWD" python -m cfsd.sensors.kitti_clip --output "$w/kitti"
    observed="$w/kitti/observed"
fi
bash cfsd/geometry/round6_replay.sh "$observed" "$w/cutoff-r6" 0 warm 20
python -m cfsd.geometry.round7_rig "$observed" "$w/cutoff-r6/live/versions/00040/build/s00040" "$w/offline-fixed"
python -m cfsd.geometry.session_follow "$w/cutoff-r6/feed" "$w/high" --packed --warm-export --source-ready --voxel .075 --samples 7000 --points 120000 --checkpoint-every 20
python -m cfsd.geometry.round7_rig "$observed" "$w/high/versions/00040/build/s00040" "$w/offline-high"
