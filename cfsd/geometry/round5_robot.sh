#!/usr/bin/env bash
# Run from the checked-out D repository. Pass an optional existing official archive.
set -euo pipefail
w=$(realpath -m "${1:?new private output directory required}")
mkdir "$w"
mkdir "$w/b"
b=fc6f12640153fb78994b221aff4d00dba42a335d
git cat-file -e "$b^{commit}" 2>/dev/null || git fetch --no-tags origin "$b"
git archive "$b" cfsd/sensors | tar -xC "$w/b"
python -m venv --system-site-packages "$w/venv"
py="$w/venv/bin/python"
"$py" -m pip install -r "$w/b/cfsd/sensors/requirements-bag.txt"
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
args=()
if [[ $# -ge 2 ]]; then args+=(--archive "$(realpath "$2")"); fi
PYTHONPATH="$w/b:$PWD" "$py" -m cfsd.sensors.robot_capture --output "$w/robot" "${args[@]}"
"$py" -m cfsd.geometry.real_clip "$w/robot/rig" "$w/mapped"
cmp "$w/mapped/demo/frames.json" reports/DIY-D/round5/robot-frames.json
