#!/usr/bin/env bash
# Run after round5_robot.sh; put test outputs in a new private directory.
set -euo pipefail
r=$(realpath "${1:?round5_robot.sh output directory}")
w=$(realpath -m "${2:?new directory for peer evidence}")
mkdir "$w"
mkdir "$w/C" "$w/E"
for entry in 'C 06d3603b913e3945e58b4c173f49eea7cd27f676 cfsd/enhance' 'E be6949d7fda82ce8318fed614706c7bbbc5c51af cfsd/viewer'; do
    read -r letter sha path <<< "$entry"
    git cat-file -e "$sha^{commit}" 2>/dev/null || git fetch --no-tags origin "$sha"
    git archive "$sha" "$path" | tar -xC "$w/$letter"
done
git clone -q --no-checkout https://github.com/tsihaolan-bit/StreetNVS "$w/street"
git -C "$w/street" checkout -q fd002eafa62589bd84d44f87e4fc8461fcec3354
git clone -q --no-checkout https://github.com/TRI-ML/AnyView-DVS "$w/any"
git -C "$w/any" checkout -q 11b7189e81087017265a72777a409896ea9f4098
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 CUDA_VISIBLE_DEVICES=
export PYTHONPATH="$w/C:$w/E:$w/street:$w/any:$PWD"
# Use the caller's private CPU Python, including the packages listed in RESULT.md.
python -m cfsd.geometry.real_clip "$r/robot/rig" "$w/changed" --mutate-after 98
python -m cfsd.geometry.tests.real_peers "$r/robot" "$r/mapped" "$w/changed" "$w/peers.json"
python -m cfsd.viewer.tests.same_camera "$r/mapped/live" "$r/robot/rig" "$w/pairs"
for method in street anyview; do
    repo="$w/street"; if [[ "$method" = anyview ]]; then repo="$w/any"; fi
    python -m cfsd.enhance.model_windows "$method" "$r/robot/observed/capture.json" "$r/robot/evaluation/reference.json" "$w/$method-inputs"
    python -m cfsd.enhance.model_readback "$method" "$repo" "$w/$method-inputs" "$r/robot/observed/capture.json" "$r/mapped/demo/preview.gif" "$w/$method.json"
done
for clip in "$r/mapped" "$w/changed"; do
    dest="$w/cond-$(basename "$clip")"
    python -m cfsd.geometry.street_conditions "$clip/scene" s00098 "$clip/bindings/s00098.json" "$dest"
done
diff -qr "$w/cond-mapped" "$w/cond-changed"
python -m cfsd.geometry.tests.street_readback "$r/mapped/scene" s00098 "$w/cond-mapped" "$w/d-street.json"
python -m cfsd.enhance.street_mask "$w/cond-mapped" "$w/checked" "$w/mask.json"
