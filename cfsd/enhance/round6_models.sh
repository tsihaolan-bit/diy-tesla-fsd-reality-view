#!/usr/bin/env bash
# Run after round6_replay.sh. Optional environment variables refer to pinned private CPU installs.
set -euo pipefail
w=$(realpath "${1:?round6_replay.sh work directory}")
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1 CUDA_VISIBLE_DEVICES=
cpu=${C6_CPU_PATH:-}
py=python
if [[ -z $cpu ]]; then
    python -m venv --system-site-packages "$w/model-venv"
    py="$w/model-venv/bin/python"
    "$py" -m pip install --index-url https://download.pytorch.org/whl/cpu torch==2.9.1
    "$py" -m pip install numpy==2.3.5 Pillow==13.0.0 av==16.1.0 imageio==2.37.2 imageio-ffmpeg==0.6.0 opencv-python-headless==4.13.0.92
fi
any=${C6_ANYVIEW:-"$w/AnyView-DVS"}
street=${C6_STREET:-"$w/StreetNVS"}
for method in any street; do
    if [[ $method == any ]]; then
        repo=$any; pin=11b7189e81087017265a72777a409896ea9f4098; url=https://github.com/TRI-ML/AnyView-DVS.git; paths=(anyview scripts)
    else
        repo=$street; pin=fd002eafa62589bd84d44f87e4fc8461fcec3354; url=https://github.com/tsihaolan-bit/StreetNVS.git; paths=(streetnvs scripts)
    fi
    if [[ ! -d $repo ]]; then
        git clone -q --no-checkout --filter=blob:none "$url" "$repo"
        git -C "$repo" sparse-checkout set "${paths[@]}"
        git -C "$repo" checkout -q --detach "$pin"
    fi
    [[ $(git -C "$repo" rev-parse HEAD) == "$pin" ]]
done
export PYTHONPATH="$w/D5:$any:$street${cpu:+:$cpu}"
for scene in kitti outdoor; do
    m="$w/$scene-models"
    mkdir "$m" "$m/poses"
    cap="$w/$scene/observed/capture.json"
    ref="$m/poses/reference.json"
    cp "$w/$scene/evaluation/reference.json" "$ref"
    scale=.125; [[ $scene != kitti ]] || scale=.0625
    "$py" -m cfsd.enhance.model_windows anyview "$cap" "$ref" "$m/anyview" --scale "$scale"
    "$py" -m cfsd.enhance.model_readback anyview "$any" "$m/anyview" "$cap" "$w/$scene-quality/diy.gif" "$m/anyview.json"
    if "$py" -m cfsd.enhance.model_windows street "$cap" "$ref" "$m/street-real" 2>"$m/short.log"; then exit 1; fi
    rg -q 'only (10|24) source/target pairs, need 49' "$m/short.log"
    "$py" -m cfsd.geometry.session_export "$w/$scene-b6/session" "$m/scene"
    seq=$("$py" -c 'import sys,json; print(json.load(open(sys.argv[1]))[-1]["sequence"])' "$w/$scene-b6/events.json")
    snap=$(printf 's%05d' "$seq")
    packet=$(printf 'chunk-%06d/packet.json' "$seq")
    "$py" -m cfsd.geometry.street_conditions "$m/scene" "$snap" "$w/$scene-feed/$packet" "$m/condition"
    "$py" -m cfsd.geometry.tests.street_readback "$m/scene" "$snap" "$m/condition" "$m/street.json"
    "$py" -m cfsd.enhance.street_mask "$m/condition" "$m/checked" "$m/mask.json"
done
