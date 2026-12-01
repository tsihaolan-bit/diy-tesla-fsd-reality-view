#!/usr/bin/env bash
# Run from the DIY checkout with pinned read-only source directories and a new output directory.
set -euo pipefail

if [ "$#" -ne 6 ]; then
    echo "usage: $0 OUTPUT OLD_B OLD_D DIY_D DIY_C_SAMPLE OLD_E" >&2
    exit 2
fi
out=$1
old_b=$2
old_d=$3
diy_d=$4
c_sample=$5
old_e=$6
mkdir "$out"
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1 CUDA_VISIBLE_DEVICES=

python --version
python -c 'import numpy; from PIL import Image; print("NumPy", numpy.__version__, "Pillow", Image.__version__)'
ffmpeg -version | sed -n '1p'
node --version
date -Iseconds

for mode in single multi; do
    python -m cfsd.sensors fixture --mode "$mode" --output "$out/$mode-input"
    python -m cfsd.sensors build --manifest "$out/$mode-input/capture.json" --calibration "$out/$mode-input/calibration.json" --output "$out/$mode-rig"
    python -m cfsd.sensors validate-capture --data "$out/$mode-rig" --load-rig
done
node - "$out/multi-rig/snapshot.json" <<'JS'
const assert = require("node:assert/strict");
const fs = require("node:fs");
const snap = JSON.parse(fs.readFileSync(process.argv[2], "utf8"));
const origin = BigInt(snap.time_origin_ns);
const last = BigInt(snap.observed_until_ns);
assert.equal(last - origin, 107000001n);
for (const frame of snap.frames) {
  assert.equal(BigInt(frame.timestamp_ns) - origin, BigInt(frame.relative_time_ns));
}
console.log(JSON.stringify({js_timestamp_round_trip: "PASS", origin: String(origin), last: String(last), delta_ns: String(last - origin)}));
JS

PYTHONPATH="$old_b" python -m nvs.sensors fixture --output "$out/legacy-b-input"
PYTHONPATH="$old_d" python -m nvs.geometry.fixture "$out/legacy-d-input"
for group in b d; do
    input="$out/legacy-$group-input"
    if [ "$group" = b ]; then
        input="$input/observed"
    fi
    python -m cfsd.sensors legacy-calibration --profile "legacy-$group" --output "$out/legacy-$group-calibration.json"
    python -m cfsd.sensors build --manifest "$input/scene_manifest.json" --calibration "$out/legacy-$group-calibration.json" --output "$out/legacy-$group-rig"
    python -m cfsd.sensors validate-capture --data "$out/legacy-$group-rig" --load-rig
    PYTHONPATH="$old_d" python -m nvs.geometry --manifest "$out/legacy-$group-rig/scene_manifest.json" --request-id side --output "$out/legacy-$group-d-render"
    python -m cfsd.sensors normalize-result --result "$out/legacy-$group-d-render/view_result.json" --snapshot "$out/legacy-$group-rig/snapshot.json" --output "$out/legacy-$group-result"
done

python -m cfsd.sensors.check_legacy --d "$old_d" --diy-d "$diy_d" --data "$out/multi-rig" --answer "$out/multi-input/known_point.json"
PYTHONPATH="$diy_d:$PWD" python -m cfsd.geometry build "$out/legacy-b-rig/observations.json" "$out/b-diy-d-build"
PYTHONPATH="$diy_d:$PWD" python -m cfsd.geometry export "$out/b-diy-d-build" "$out/b-diy-d-web"
python - "$out/b-diy-d-build" <<'PY'
import json
from pathlib import Path
import sys

root = Path(sys.argv[1])
index = json.loads((root / "index.json").read_text())
rows = [json.loads((root / entry["path"] / "source.json").read_text()) for entry in index["snapshots"]]
print(json.dumps([{**{key: row[key] for key in ("snapshot_id", "observed_until_ns", "static_points")},
                   "source_count": len(row["source_frames"])} for row in rows]))
PY
python -m cfsd.sensors validate-c-view --view "$c_sample/view.json"

PYTHONPATH="$old_e" python -m nvs.demo.fixture --output "$out/legacy-e-input"
e_input="$out/legacy-e-input/warehouse-01"
python - "$e_input" <<'PY'
from pathlib import Path
import sys

import numpy as np
from cfsd.sensors.common import read_json, write_json

folder = Path(sys.argv[1])
scene = read_json(folder / "scene_manifest.json")
frame = scene["frames"][0]
mount = np.linalg.inv(frame["T_world_base"]) @ frame["T_world_camera"]
scene.update(schema_version="1.0", pixel_center="half_integer")
write_json(folder / "capture.json", scene)
write_json(folder / "calibration.json", {
    "schema_version": "1.0", "input_profile": "diy", "provenance": "synthetic_fixture",
    "world_frame": scene["map_frame"], "world_axes": "flu", "camera_order": [frame["camera_id"]],
    "cameras": {frame["camera_id"]: {"T_ego_cam": mount.tolist(), "calibration_id": "legacy-e-generated-mount"}},
})
PY
python -m cfsd.sensors build --manifest "$e_input/capture.json" --calibration "$e_input/calibration.json" --output "$out/legacy-e-rig"
python -m cfsd.sensors normalize-result --result "$e_input/results/warehouse-01-side/geometry/view_result.json" --snapshot "$out/legacy-e-rig/snapshot.json" --output "$out/legacy-e-result"
python -m unittest discover -s cfsd/sensors/tests -v
