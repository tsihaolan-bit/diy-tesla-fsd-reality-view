#!/usr/bin/env bash
# A fresh workspace for D's geometry and the two independent input trees.
set -euo pipefail
w=$(realpath -m "${1:?pass a new private path}")
mkdir "$w"
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 CUDA_VISIBLE_DEVICES=
get() {
    local sha=$1 dest=$2
    shift 2
    git cat-file -e "$sha^{commit}" 2>/dev/null || git fetch --no-tags origin "$sha"
    mkdir "$dest"
    git archive "$sha" "$@" | tar x -C "$dest"
}
get 2efeabbad02b3212e1bec7cf2fb1a2e7a8d34ade "$w/D" cfsd/geometry rv
get 3c2353bb67bbac948759522b62a7aa6044884ce1 "$w/B" cfsd/sensors rv
python -m cfsd.enhance.tum_clip "$w/tum"
PYTHONPATH="$w/D" python -m cfsd.enhance.clip_quality "$w/tum/mapping/capture.json" "$w/tum/evaluation/reference.json" "$w/tum-quality" --camera-id kinect
PYTHONPATH="$w/B" python -m cfsd.sensors.round4_capture --resolution 64x40 --layout front-side --profile full --output "$w/rig" --evaluation "$w/eval"
PYTHONPATH="$w/D" python -m cfsd.enhance.clip_quality "$w/rig/capture.json" "$w/eval/reference.json" "$w/rig-quality" --camera-id front --side left --count 300
