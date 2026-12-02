#!/usr/bin/env bash
# Transfer only the model folder and its pinned CPU readback. Fresh directory for each run.
set -euo pipefail
w=$(realpath -m "${1:?new private work directory}"); src=$(realpath "${2:?existing B observed/ directory}"); method=${3:?anyview or street}; upstream=$(realpath "${4:?pinned model checkout}")
mkdir "$w" "$w/B" "$w/D" "$w/root"
b=51d306c9edbbcd811ca4d123d21ba2d20f81d299; d=97ef3c48cb1cc4dd1a5719993f14bba46d936777
peer=c1278eaba2a9e7d1c60f098c93e53b5ca495fa88
for pin in "$b" "$d" "$peer"; do git cat-file -e "$pin^{commit}" 2>/dev/null || git fetch --no-tags origin "$pin"; done
git archive "$b" cfsd/sensors rv | tar x -C "$w/B"
git archive "$d" cfsd/geometry rv | tar x -C "$w/D"
ln -s "$src" "$w/root/observed"
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 CUDA_VISIBLE_DEVICES= PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$w/B:$w/D${PYTHONPATH:+:$PYTHONPATH}"
(cd "$src" && sha256sum --status -c SHA256SUMS)
python -m cfsd.sensors.kitti_stereo --observed "$src" --output "$w/targets"
(cd "$w/targets" && sha256sum --status -c SHA256SUMS)
args=()
case ${5:-d-paired} in
    d-paired) git show "$peer:reports/DIY-D/round7/target-poses.json" >"$w/d-poses.json"; args+=(--d-queries "$w/d-poses.json");;
    b-only) ;;
    *) exit 2;;
esac
python -m cfsd.enhance.round7_inputs "$w/root" "$w/$method" "$method" --targets "$w/targets" "${args[@]}"
python -m cfsd.enhance.round7_check "$w/root" "$w/$method" "$upstream" "$w/$method-read.json"
