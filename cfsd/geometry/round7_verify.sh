#!/usr/bin/env bash
# After preparation: NEW_QA_DIRECTORY B_KITTI_ROOT D_PREPARED_DIRECTORY
set -euo pipefail
w=$(realpath -m "${1:?private new QA directory}")
k=$(realpath "${2:?B KITTI root}")
d=$(realpath "${3:?prepared D packages}")
mkdir "$w"
b=51d306c9edbbcd811ca4d123d21ba2d20f81d299
c=3a19fa92acd12dbf584ec8e43d0ffe98d0d92e94
for s in "$b" "$c"; do git cat-file -e "$s^{commit}" 2>/dev/null || git fetch --no-tags origin "$s"; done
mkdir "$w/B" "$w/C"
git archive "$b" cfsd/sensors reports/DIY-B/round7/KITTI-HASHES.json | tar -xC "$w/B"
git archive "$c" cfsd/enhance reports/DIY-C/round6/evidence/cam03.json | tar -xC "$w/C"
export PYTHONPATH="$w/B:$w/C:$PWD" OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1 CUDA_VISIBLE_DEVICES=
python -m cfsd.sensors.kitti_training --observed "$k/observed" --output "$w/b-training"
python -m cfsd.sensors.kitti_stereo --observed "$k/observed" --output "$w/b-targets" > "$w/b-targets.json"
python -m cfsd.geometry.round7_probe "$w/b-training" "$d/offline-fixed" "$w/probe"
python -m cfsd.geometry.round7_evaluate "$k" "$d/offline-fixed" "$d/offline-high" "$w/C/reports/DIY-C/round6/evidence/cam03.json" "$w/eval"
python - "$w" <<'PY'
import json
import sys
from pathlib import Path
w = Path(sys.argv[1])
b = json.loads((w / "B/reports/DIY-B/round7/KITTI-HASHES.json").read_text())
targets = json.loads((w / "b-targets.json").read_text())
assert targets["index_sha256"] == b["targets"]["index_sha256"]
raw = b["evaluation"]["cam03_raw_png_sha256_by_source_index"]
truth = json.loads((w / "eval/measurements.json").read_text())["truth"]
right = [r for r in truth if r["id"].startswith("CAM03-")]
assert len(right) == 9 and all(r["rgb_sha256"] == raw[str(int(r["id"][-4:]))] for r in right)
print("9/9 external CAM03 RGB hashes match B and C")
PY
