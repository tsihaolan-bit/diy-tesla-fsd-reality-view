#!/usr/bin/env bash
# Run from Agent C's repository root. The scratch directory must be new.
set -euo pipefail
w=$(realpath -m "${1:?usage: bash cfsd/enhance/round3_inputs.sh NEW_SCRATCH_DIRECTORY}")
mkdir "$w"
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1 CUDA_VISIBLE_DEVICES=
b=23bee7a80ff6e35a035eb8e0d43dc34d2b79660e
d=6b7d954234abb9f7271a5cf849aeb941e4451775
published=82a03ae22b8dcaff94b27e5fd80be695339f0a5c
e=c10743b4388245658ba8ce3064288d090a29bca8
extract() {
    local sha=$1 dest=$2
    shift 2
    mkdir "$dest"
    git cat-file -e "$sha^{commit}" 2>/dev/null || git fetch --no-tags origin "$sha"
    git archive "$sha" "$@" | tar -x -C "$dest"
}
extract "$b" "$w/B" cfsd/sensors rv
extract "$d" "$w/D" cfsd/geometry rv
extract "$published" "$w/published" reports/DIY-D/round2/common-full
extract "$e" "$w/E" cfsd/viewer
timed() {
    local stage=$1
    shift
    { time -p "$@"; } 2> "$w/$stage.log"
}
timed capture env PYTHONPATH="$w/B" python -m cfsd.sensors.capture_sequence --variant full --seed 42002 --output "$w/full"
(cd "$w/full" && sha256sum -c SHA256SUMS --status)
timed rig env PYTHONPATH="$w/B" python -m cfsd.sensors build --manifest "$w/full/capture.json" --calibration "$w/full/calibration.json" --output "$w/rig"
timed geometry env PYTHONPATH="$w/D" python -m cfsd.geometry build "$w/rig/observations.json" "$w/build" --front-camera front --require-sync --key-every 100 --voxel .12 --conservative
timed compare python -m cfsd.enhance.recording_check "$w/full" "$w/published/reports/DIY-D/round2/common-full/build" "$w/build" reports/DIY-C/round2/common-full "$w/rebuild.json"
# D needs a render request. Substitute the mapping front mount for every
# evaluation pose and use that camera's K. No held-out images/depth/labels exist in the rig.
python - "$w/rig" <<'PY'
import json
import sys
from pathlib import Path

root = Path(sys.argv[1])
observations = json.loads((root/"observations.json").read_text())
front = json.loads((root/"rig.json").read_text())["cams"]["front"]
for request in observations["views"]:
    request.update(T_world_camera=front["T_ego_cam"], K=front["K"])
(root/"mapping-views.json").write_text(json.dumps(observations))
PY
timed alternate env PYTHONPATH="$w/D" python -m cfsd.geometry build "$w/rig/mapping-views.json" "$w/alternate" --front-camera front --require-sync --key-every 100 --voxel .12 --conservative
python - "$w" <<'PY'
import hashlib
import json
import sys
from pathlib import Path

root = Path(sys.argv[1])
def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

rows = []
for original in sorted((root/"build").glob("s*/static.ply")):
    folder = original.parent
    other = root/"alternate"/folder.name
    first, second = digest(original), digest(other/"static.ply")
    changed = [name for name in ("follow","side","bev") if
               digest(folder/"views"/name/"depth.npy") != digest(other/"views"/name/"depth.npy")]
    if first != second or len(changed) != 3:
        raise ValueError(f"view isolation control failed at {folder.name}")
    rows.append(dict(snapshot=folder.name, original_ply=first, control_ply=second, changed_depth_views=changed))
(root/"isolation.json").write_text(json.dumps(rows, indent=2)+"\n")
PY
