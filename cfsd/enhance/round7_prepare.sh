#!/usr/bin/env bash
# Run from the C checkout, inside the private CPU env. Optional third argument reuses B's R6 package.
set -euo pipefail
w=$(realpath -m "${1:?private output directory}"); method=${2:?anyview or street}
case $method in anyview|street) ;; *) exit 2;; esac
mkdir -p "$w"
b=38f209164a8915bd48eae9975c00770b5e985218
d=97ef3c48cb1cc4dd1a5719993f14bba46d936777
for pin in "$b" "$d"; do git cat-file -e "$pin^{commit}" 2>/dev/null || git fetch -q --no-tags origin "$pin"; done
if [[ ! -d $w/B ]]; then mkdir "$w/B"; git archive "$b" cfsd/sensors rv | tar x -C "$w/B"; fi
if [[ ! -d $w/D ]]; then mkdir "$w/D"; git archive "$d" cfsd/geometry rv | tar x -C "$w/D"; fi
export PYTHONPATH="$w/B:$w/D${PYTHONPATH:+:$PYTHONPATH}" PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 CUDA_VISIBLE_DEVICES=
root=${3:-"$w/kitti"}
if [[ ! -d $root ]]; then python -m cfsd.sensors.kitti_clip --output "$root"; fi
for part in observed evaluation; do (cd "$root/$part" && sha256sum --status -c SHA256SUMS); done
python -m cfsd.enhance.round7_inputs "$root" "$w/$method" "$method"
