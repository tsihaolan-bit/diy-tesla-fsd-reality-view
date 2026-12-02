#!/usr/bin/env bash
# Run from C root with the private output of round6_inputs.sh and optional R5 AZIMUT-3 package.
set -euo pipefail
w=$(realpath "${1:?round6_inputs.sh output}")
d=6713726fbb082ab544e92b2d177e1016c53b369d
e=77ef8577551aafff98ece7505a8d54e1e36a2731
for pin in "$d" "$e"; do git cat-file -e "$pin^{commit}" 2>/dev/null || git fetch --no-tags origin "$pin"; done
mkdir "$w/D5" "$w/E"
git archive "$d" cfsd/geometry rv tools/export_web3d.py | tar x -C "$w/D5"
git archive "$e" cfsd/viewer viewer/viewer3d.html reports/DIY-E/round6 | tar x -C "$w/E"
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 CUDA_VISIBLE_DEVICES= PYTHONPATH="$w/B:$w/E:$w/D5"
scenes=(kitti outdoor)
if [[ $# -ge 2 ]]; then scenes+=(az3); fi
for scene in "${scenes[@]}"; do
    src="$w/$scene"
    [[ $scene != az3 ]] || src=$(realpath "$2")
    python -m cfsd.sensors.timed_replay --input "$src/observed" --output "$w/$scene-feed" --rate 50
    for profile in r5 b6; do
        python -m cfsd.enhance.round6_maps build "$src" "$w/$scene-feed" "$w/$scene-$profile" "$profile"
    done
    python -m cfsd.enhance.round6_maps score "$src" "$w/$scene-r5" "$w/$scene-b6" "$w/$scene-maps.json"
    if [[ $scene != az3 ]]; then
        python -m cfsd.enhance.clip_quality "$src/observed/capture.json" "$src/evaluation/reference.json" "$w/$scene-quality" --camera-id front
        for profile in e6 r5; do
            python -m cfsd.enhance.round6_viewer_maps "$src" "$w/$scene-e-$profile" "$profile"
        done
        python -m cfsd.enhance.round6_maps score "$src" "$w/$scene-e-r5" "$w/$scene-e-e6" "$w/$scene-e-maps.json" --label e6
        # Match the actual E artifact, including the SPZ bitstream.
        seq=s00040; [[ $scene == kitti ]] || seq=s00095
        expected=$(awk -v path="/$seq/static.spz" 'index($2,path) {print $1}' "$w/E/reports/DIY-E/round6/evidence/field-input-output.sha256")
        echo "$expected  $w/$scene-e-e6/session/web/$seq/static.spz" | sha256sum -c -
    fi
done
python -m cfsd.enhance.round6_camera03 "$w/kitti" "$w/kitti-r5" "$w/kitti-b6" "$w/kitti-maps.json" "$w/cam03.json"
b=38f209164a8915bd48eae9975c00770b5e985218
git archive "$b" reports/DIY-B/round6/logs | tar x -C "$w/B"
python -m cfsd.enhance.round6_transport "$w/B/reports/DIY-B/round6/logs" "$w/transport.json"
