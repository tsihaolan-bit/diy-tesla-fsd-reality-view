#!/usr/bin/env bash
# Private CPU replay. Optional R5 root contains raw/ and out/; optional B root contains observed/ and rig/.
set -euo pipefail
w=$(realpath -m "${1:?fresh private work directory}")
deps=$(realpath "${2:?E-compatible private node_modules}")
root=$(pwd)
lock="$root/reports/DIY-C/round7"
mkdir "$w"
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1 CUDA_VISIBLE_DEVICES=
d5=6713726fbb082ab544e92b2d177e1016c53b369d
d7=9a07e49876101cbbf52f2f5ef5182085baa70940
d71=e42156fbdf9e6289bc2487bb76687cdf4531e3c4
e71=bbdc45e3f3aa69bb1c9b721215f4af021bae5dbd
b=38f209164a8915bd48eae9975c00770b5e985218
gdir=$(git rev-parse --absolute-git-dir)
extract() {
    local pin=$1 target=$2
    shift 2
    git cat-file -e "$pin^{commit}" 2>/dev/null || git fetch --no-tags origin "$pin"
    mkdir "$w/$target"
    git archive "$pin" "$@" | tar -xC "$w/$target"
}
extract "$d5" D5 cfsd/geometry rv tools/export_web3d.py
extract "$d7" D7 cfsd/geometry rv tools/export_web3d.py
extract "$d71" D71 cfsd/geometry rv tools/export_web3d.py reports/DIY-D/round7/side
extract "$e71" E cfsd/viewer viewer/viewer3d.html
extract "$b" B cfsd/sensors rv
r5=$(realpath -m "${3:-$w/r5}")
k=$(realpath -m "${4:-$w/kitti}")
if [[ ! -f "$r5/out/demo/frames.json" ]]; then
    mkdir -p "$r5"
    (cd "$w/D5"; python -m cfsd.geometry.road_clip "$r5/raw" "$r5/out")
fi
if [[ ! -f "$k/observed/capture.json" ]]; then (cd "$w/B"; python -m cfsd.sensors.kitti_clip --output "$k"); fi
(cd "$k/observed"; sha256sum --status -c SHA256SUMS)
(cd "$w/D7"; GIT_DIR="$gdir" bash cfsd/geometry/round7_prepare.sh "$w/d7" "$k/observed")
(cd "$w/D71"; python -m cfsd.geometry.road_clip "$r5/raw" "$w/d04" --split-lead-vehicle)
(cd "$w/D71"; python -m cfsd.geometry.round71_raw "$w/d7/cutoff-r6/feed" "$k/observed" "$w/d09")
python -m cfsd.enhance.round7_ghost "$r5/raw" "$r5/out" "$lock/ghost-lock.json" "$w/control"
python -m cfsd.enhance.round7_ghost_layers "$r5/raw" "$r5/out" "$w/d04" "$w/d09" "$w/D71/reports/DIY-D/round7/side" "$lock/ghost-lock.json" "$lock/ghost-0009-lock.json" "$w/layers"
port=${C7_GHOST_PORT:-18987}
audit() (
    local source=$1 cutoff=$2 config=$3 dest=$4 harness=$5
    shift 5
    PYTHONPATH="$w/E" python -m cfsd.viewer.serve --offline --port "$port" --deps "$deps" --live-export "$source" --final-cutoff-ns "$cutoff" "$@" >"$w/$dest-server.log" 2>&1 &
    local pid=$!
    trap 'kill "$pid" 2>/dev/null || true' EXIT
    local url="http://127.0.0.1:$port"
    for i in {1..60}; do if curl -fsS "$url/live.json" >/dev/null 2>&1; then break; fi; sleep .25; done
    local maps=()
    if [[ $harness == layers ]]; then
        local expected
        expected=$(python -c 'import json,sys;print(",".join(r["static_sha"] for r in json.load(open(sys.argv[1]))["layers"].values()))' "$config")
        maps=(--maps "$expected")
    fi
    node "$w/E/cfsd/viewer/tests/side_ghost.cjs" --url "$url" --lock "$config" "${maps[@]}" --out "$w/$dest"
)
audit "$r5/out/scene" 5207869000 "$lock/ghost-lock.json" before04 single
audit "$w/d04/scene" 5207869000 "$w/layers/layers-04.json" after04 layers
audit "$w/d7/cutoff-r6/live" 1317042510149705771 "$lock/ghost-0009-lock.json" before09 single --b-capture "$k/rig"
audit "$w/d09/fixed" 1317042510149705771 "$w/layers/layers-09.json" after09 layers --b-capture "$k/rig"
python -m cfsd.enhance.round7_ghost_pixels "$w/before04" "$w/after04" "$w/pixels04"
python -m cfsd.enhance.round7_ghost_pixels "$w/before09" "$w/after09" "$w/pixels09"
