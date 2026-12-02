#!/usr/bin/env bash
# Compare both independent writers against the same downloaded scene and camera lock.
set -euo pipefail
w=$(realpath -m "${1:?new output path}")
robot=$(realpath "${2:?robot package}")
quality=$(realpath "${3:?robot-quality/quality.json}")
street=$(realpath "${4:?round5_models street output}")
any=$(realpath "${5:?round5_models anyview output}")
mkdir "$w"
b=dcca8e231afd43c8f2036850275a4421e59e7412
git cat-file -e "$b^{commit}" 2>/dev/null || git fetch --no-tags origin "$b"
git archive "$b" cfsd/sensors rv reports/DIY-B/round5/check_model_loaders.py | tar x -C "$w"
py="${C5_PYTHON:-$street/venv/bin/python}"
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 CUDA_VISIBLE_DEVICES= PYTHONPATH="$w${C5_CPU_PATH:+:$C5_CPU_PATH}"
"$py" -m cfsd.sensors.model_inputs --observed "$robot/observed" --evaluation "$robot/evaluation" --output "$w/b-models"
"$py" "$w/reports/DIY-B/round5/check_model_loaders.py" --streetnvs "${C5_STREET:-$street/upstream}" --anyview "${C5_ANY:-$any/upstream}" --models "$w/b-models" --out "$w/b-readback.json"
"$py" -m cfsd.enhance.comparison_lock "$quality" "$street/inputs/window.json" "$any/inputs/window.json" "$w/comparison.json" --b-scene "$w/b-models/scene.json"
# Verify the repaired producer directly, including the robot's mid-run frozen map.
d=8a720be23684997f6cf087aa1aaebbc764b67f99
git cat-file -e "$d^{commit}" 2>/dev/null || git fetch --no-tags origin "$d"
mkdir "$w/D"
git archive "$d" cfsd/geometry rv reports/DIY-D/round5/{street-conditions.zip,street-synthetic.json,street-real.json} | tar x -C "$w/D"
export PYTHONPATH="$w/D:${C5_STREET:-$street/upstream}${C5_CPU_PATH:+:$C5_CPU_PATH}"
unzip -q "$w/D/reports/DIY-D/round5/street-conditions.zip" -d "$w/d-synthetic"
"$py" -m cfsd.geometry.tests.street_readback "$street/scene" s00049 "$w/d-synthetic" "$w/d-synthetic.json"
cmp "$w/d-synthetic.json" "$w/D/reports/DIY-D/round5/street-synthetic.json"
"$py" -m cfsd.enhance.street_mask "$w/d-synthetic" "$w/checked-synthetic" "$w/gate-synthetic.json"
mapped=${6:-"$(dirname "$robot")/mapped"}
"$py" -m cfsd.geometry.street_conditions "$mapped/scene" s00098 "$mapped/bindings/s00098.json" "$w/d-real"
"$py" -m cfsd.geometry.tests.street_readback "$mapped/scene" s00098 "$w/d-real" "$w/d-real.json"
cmp "$w/d-real.json" "$w/D/reports/DIY-D/round5/street-real.json"
"$py" -m cfsd.enhance.street_mask "$w/d-real" "$w/checked-real" "$w/gate-real.json"
