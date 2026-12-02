#!/usr/bin/env bash
# Run from the C checkout with the CPU environment described in RESULT.md.
set -euo pipefail
export RV_DEVICE=cpu RV_CPU_THREADS=${RV_CPU_THREADS:-3} OPENBLAS_NUM_THREADS=1
export OMP_NUM_THREADS="$RV_CPU_THREADS"
code=$(cd "$(dirname "$0")" && pwd)
repo=$(git -C "$code" rev-parse --show-toplevel)
work=$(mkdir -p "${1:?supply a private work directory}" && cd "$1" && pwd)
out=$(realpath -m "${2:?supply output mp4}")
py=$(command -v "${PYTHON:-python3}")
up=$work/up
capture=$(realpath -m "${KITTI_CACHE:-$work/input}")
up_sha=cc9fc1d8308c6a20b905f36d86b42f77a170573f
b_sha=03164241e4050752f6aeb2712d595f750f1a6a5f
if [[ ! -d "$up/.git" ]]; then
    git clone --quiet --no-checkout https://github.com/niconielsen32/open-reality-view "$up"
    git -C "$up" checkout --quiet --detach "$up_sha"
fi
if [[ ! -f "$capture/capture.json" ]]; then
    git -C "$repo" cat-file -e "$b_sha^{commit}" 2>/dev/null || git -C "$repo" fetch origin "$b_sha"
    mkdir -p "$work/B"
    git -C "$repo" archive "$b_sha" cfsd/sensors | tar -x -C "$work/B"
    reuse=()
    if [[ -n "${KITTI_LEFT:-}" ]]; then reuse+=(--reuse-left "$KITTI_LEFT"); fi
    if [[ -n "${KITTI_RIGHT:-}" ]]; then reuse+=(--reuse-right "$KITTI_RIGHT"); fi
    (cd "$work/B" && "$py" -B -m cfsd.sensors.kitti_multisensor --output "$capture" "${reuse[@]}")
fi
tracks=()
if [[ -n "${3:-}" ]]; then tracks+=(--tracks "$(realpath "$3")"); fi
cd "$work"
"$py" "$code/weights.py" "$work"
HF_HUB_OFFLINE=1 "$py" "$code/kitti0009.py" "$up" "$capture" "$out" "${tracks[@]}" "${@:4}"
