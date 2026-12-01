#!/usr/bin/env bash
# Run from the D checkout. Optional second argument is the verified official ZIP.
set -eu
work=$(realpath -m "${1:?provide a new private output directory}")
mkdir "$work"
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
b_sha=da100b3c4061b4b0243e6bc591fb2bfeae9fbf01
if ! git cat-file -e "$b_sha^{commit}" 2>/dev/null; then
    git fetch --no-tags origin refs/heads/exec/diy-b-sensors
fi
mkdir "$work/B"
git archive "$b_sha" cfsd/sensors | tar -x -C "$work/B"
export PYTHONPATH="$PWD:$work/B"
archive=()
if [ "$#" -ge 2 ]; then archive=(--archive "$2"); fi
python -m cfsd.sensors.public_capture redwood "${archive[@]}" --output "$work/input"
python -m cfsd.geometry.session_replay "$work/input/rig" "$work/live" --voxel .025 --every 1
python -m cfsd.geometry.session_export "$work/live" "$work/scene"
python -m cfsd.geometry.tests.redwood_check "$work/input/observed" "$work/scene" "$work/known-pixels.json"
sha256sum "$work/scene/web/index.json" "$work/scene/web/s00003/static.spz"
