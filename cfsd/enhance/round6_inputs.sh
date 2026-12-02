#!/usr/bin/env bash
# From the C checkout. Output and optional bag archive stay private.
set -euo pipefail
w=$(realpath -m "${1:?new private output directory}")
mkdir "$w"
b=38f209164a8915bd48eae9975c00770b5e985218
git cat-file -e "$b^{commit}" 2>/dev/null || git fetch --no-tags origin "$b"
mkdir "$w/B"
git archive "$b" cfsd/sensors rv reports/DIY-B/round6/logs/kitti.json reports/DIY-B/round6/logs/outdoorA.json | tar x -C "$w/B"
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 CUDA_VISIBLE_DEVICES=
deps=${C6_BAG_PATH:-"$w/deps"}
if [[ -z ${C6_BAG_PATH:-} ]]; then
    python -m pip install --disable-pip-version-check --no-cache-dir --target "$deps" rosbags==0.11.3 opencv-python-headless==5.1.0.95 numpy==2.5.5 Pillow==13.0.0
fi
export PYTHONPATH="$w/B:$deps"
python -m cfsd.sensors.kitti_clip --output "$w/kitti"
args=()
if [[ $# -gt 1 ]]; then args+=(--archive "$(realpath "$2")"); fi
python -m cfsd.sensors.outdoor_stereo --output "$w/outdoor" "${args[@]}"
for scene in kitti outdoor; do
    for partition in observed evaluation rig; do
        (cd "$w/$scene/$partition" && sha256sum -c SHA256SUMS --status)
    done
    report=kitti
    [[ $scene == kitti ]] || report=outdoorA
    python -m cfsd.enhance.round6_split "$w/$scene" "$w/$scene-split.json" "$w/B/reports/DIY-B/round6/logs/$report.json"
done
