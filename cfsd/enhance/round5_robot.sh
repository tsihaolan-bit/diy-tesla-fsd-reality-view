#!/usr/bin/env bash
set -euo pipefail
w=$(realpath -m "${1:?pass a new private directory}")
mkdir "$w"
export CUDA_VISIBLE_DEVICES= OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1
b=fc6f12640153fb78994b221aff4d00dba42a335d
d=89f1d817f6f9a35c2e5d02ea3de9cfb9abe6faf1
for sha in "$b" "$d"; do git cat-file -e "$sha^{commit}" 2>/dev/null || git fetch --no-tags origin "$sha"; done
mkdir "$w/B" "$w/D"
git archive "$b" cfsd/sensors rv | tar x -C "$w/B"
git archive "$d" cfsd/geometry rv tools/export_web3d.py reports/DIY-D/round5/robot-frames.json | tar x -C "$w/D"
deps=${C5_BAG_PATH:-"$w/deps"}
if [[ -z ${C5_BAG_PATH:-} ]]; then
    python -m pip install --disable-pip-version-check --no-cache-dir --target "$deps" rosbags==0.11.3
fi
args=()
if [[ $# -gt 1 ]]; then args+=(--archive "$(realpath "$2")"); fi
PYTHONPATH="$w/B:$deps" python -m cfsd.sensors.robot_capture --output "$w/robot" "${args[@]}"
export PYTHONPATH="$w/D"
python -m cfsd.enhance.clip_quality "$w/robot/observed/capture.json" "$w/robot/evaluation/reference.json" "$w/robot-quality" --camera-id front
python -m cfsd.geometry.real_clip "$w/robot/rig" "$w/mapped"
cmp "$w/mapped/demo/frames.json" "$w/D/reports/DIY-D/round5/robot-frames.json"
python -m cfsd.enhance.robot_maps "$w/robot" "$w/mapped" "$w/map-quality"
