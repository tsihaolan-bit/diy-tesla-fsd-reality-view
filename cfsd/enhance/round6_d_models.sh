#!/usr/bin/env bash
# Official readback at D6's actual final snapshot, using round6_models.sh's pinned upstream and CPU installations.
set -euo pipefail
w=$(realpath "${1:?round6 work directory}")
street=${C6_STREET:-"$w/StreetNVS"}
any=${C6_ANYVIEW:-"$w/AnyView-DVS"}
[[ $(git -C "$street" rev-parse HEAD) == fd002eafa62589bd84d44f87e4fc8461fcec3354 ]]
[[ $(git -C "$any" rev-parse HEAD) == 11b7189e81087017265a72777a409896ea9f4098 ]]
py="$w/model-venv/bin/python"
[[ -z ${C6_CPU_PATH:-} ]] || py=python
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1 CUDA_VISIBLE_DEVICES=
export PYTHONPATH="$w/D6:$street:$any${C6_CPU_PATH:+:$C6_CPU_PATH}"
for s in kitti outdoor; do
    d="$w/$s-d6"
    m="$w/$s-d-models"
    mkdir "$m"
    "$py" -m cfsd.geometry.session_export "$d/live" "$m/scene"
    seq=$("$py" -c 'import json,sys; print(json.load(open(sys.argv[1]))["sequence"])' "$d/live/latest/batch.json")
    snap=$(printf 's%05d' "$seq")
    packet=$(printf 'chunk-%06d/packet.json' "$seq")
    "$py" -m cfsd.geometry.street_conditions "$m/scene" "$snap" "$d/feed/$packet" "$m/condition"
    "$py" -m cfsd.geometry.tests.street_readback "$m/scene" "$snap" "$m/condition" "$m/street.json"
    "$py" -m cfsd.enhance.street_mask "$m/condition" "$m/checked" "$m/mask.json"
    # Bind each AnyView source to its verified RGB in the D6 session's recorded history.
    "$py" - "$m/scene/build/$snap/source.json" "$w/$s-models/anyview/window.json" <<'PYCODE'
import sys, json
meta, window = [json.load(open(p)) for p in sys.argv[1:]]
sources = {r["frame_id"]: r for r in meta["source_frames"]}
assert meta["scene_id"] == window["scene"]
for row in window["frames"]:
    source = sources[row["source"]]
    assert row["source_rgb_sha"] == source["resources"]["rgb"]["sha256"]
    assert row["source_ns"] == source["rgb_ns"]
PYCODE
    "$py" -m cfsd.enhance.model_readback anyview "$any" "$w/$s-models/anyview" "$w/$s/observed/capture.json" "$w/$s-quality/diy.gif" "$m/anyview.json"
done
