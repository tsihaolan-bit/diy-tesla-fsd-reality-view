#!/usr/bin/env bash
# Run at the root of Agent C's checkout with a new, private scratch path.
set -euo pipefail
w=$(realpath -m "${1:?usage: bash cfsd/enhance/round4_replay.sh NEW_DIRECTORY [REDWOOD_ZIP]}")
mkdir "$w"
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 CUDA_VISIBLE_DEVICES=
extract() {
    local sha=$1 dest=$2
    shift 2
    mkdir "$dest"
    git cat-file -e "$sha^{commit}" 2>/dev/null || git fetch --no-tags origin "$sha"
    git archive "$sha" "$@" | tar -x -C "$dest"
}
measure() {
    local stage=$1
    shift
    python - "$w/timings.jsonl" "$stage" "$@" <<'PY'
import json, os, sys, time
path,stage,*command=sys.argv[1:]
start=time.perf_counter()
pid=os.posix_spawnp(command[0], command, os.environ)
_,status,usage=os.wait4(pid,0)
code=os.waitstatus_to_exitcode(status)
with open(path,"a") as log:
    log.write(json.dumps(dict(stage=stage,wall_s=time.perf_counter()-start,peak_rss_kib=usage.ru_maxrss,
                              user_s=usage.ru_utime,sys_s=usage.ru_stime,exit_code=code))+"\n")
sys.exit(code)
PY
}
extract 23bee7a80ff6e35a035eb8e0d43dc34d2b79660e "$w/B2" cfsd/sensors rv
extract bc5b21b94b1dcf8b485353845413906d14172e02 "$w/B3" cfsd/sensors rv
extract 3c2353bb67bbac948759522b62a7aa6044884ce1 "$w/B4" cfsd/sensors rv
extract da100b3c4061b4b0243e6bc591fb2bfeae9fbf01 "$w/B-native" cfsd/sensors rv
extract 5fa74a304acedd5af5ceb2c9d0309c741d079e75 "$w/D4" cfsd/geometry rv tools/export_web3d.py
extract 685d9c4a5a62f5afe32a7f6100243125cf38eb51 "$w/D-published" cfsd/geometry rv tools/export_web3d.py reports/DIY-D/round4/dual-30.zip
extract 1c03868fcab345db8121c1737a2211e72ec7505f "$w/E4" cfsd/viewer viewer
extract 49e3e865990d17ca057ccd5c7923146bf4f9a1a3 "$w/D-end" cfsd/geometry rv tools/export_web3d.py reports/DIY-D/round4/live-dual-30.zip
extract 9def0aef4e82a1ec6a926d1908b94a0f238b7208 "$w/E-end" cfsd/viewer viewer
unzip -q "$w/D-end/reports/DIY-D/round4/live-dual-30.zip" -d "$w/official-native"
unzip -q "$w/D-published/reports/DIY-D/round4/dual-30.zip" -d "$w/published"
if [[ $# -gt 1 ]]; then cp "$2" "$w/redwood.zip"; else
    curl -fLsS --retry 2 https://github.com/isl-org/open3d_downloads/releases/download/20220301-data/SampleRedwoodRGBDImages.zip -o "$w/redwood.zip"
fi
measure indoor_early env PYTHONPATH="$w/D4" python -m cfsd.enhance.redwood_four "$w/redwood.zip" "$w/early"
measure indoor_B env PYTHONPATH="$w/B4" python -m cfsd.sensors.public_capture redwood --output "$w/b-redwood" --archive "$w/redwood.zip"
measure indoor_D env PYTHONPATH="$w/D-end" python -m cfsd.geometry.session_replay "$w/b-redwood/rig" "$w/redwood-live" --voxel .025 --every 1
measure indoor_C env PYTHONPATH="$w/D-end" python -m cfsd.enhance.score_snapshot "$w/redwood-live/build/s00003" "$w/b-redwood/evaluation/reference.json" "$w/indoor-final"

# Get only the five public data blobs used below, with a private optional Arrow dependency.
road_sha=b7321d1f71f6ce0ecdd151f4f2b648338c191edd
road_src=tests/unit/test_data/sensor/test/7fab2350-7eaf-3b7e-a39d-6937a4c1bede
git init -q "$w/road-git"
git -C "$w/road-git" remote add origin https://github.com/argoverse/av2-api.git
git -C "$w/road-git" fetch --no-tags --depth=1 --filter=blob:none origin "$road_sha"
mkdir "$w/road"
for name in city_SE3_egovehicle.feather calibration/{egovehicle_SE3_sensor,intrinsics}.feather sensors/lidar/{315966265259836000,315966265360032000}.feather; do
    git -C "$w/road-git" show "$road_sha:$road_src/$name" > "$w/road/${name##*/}"
done
arrow=${C4_ARROW:-"$w/road-deps"}
if [[ -z ${C4_ARROW:-} ]]; then
    python -m pip install --disable-pip-version-check --no-cache-dir --no-deps --target "$arrow" pyarrow==20.0.0
fi
measure road env PYTHONPATH="$w/D4:$arrow" python -m cfsd.enhance.road_sweeps "$w/road" "$w/road-score"

measure route env PYTHONPATH="$w/B2" python -m cfsd.sensors.capture_sequence --variant full --seed 42002 --output "$w/full"
(cd "$w/full" && sha256sum -c SHA256SUMS --status)
measure admission env PYTHONPATH="$w/B3" python -m cfsd.sensors build-recording --manifest "$w/full/capture.json" --calibration "$w/full/calibration.json" --output "$w/admitted"
for voxel in 0.12 0.20; do
    for mode in front dual; do
        cams=(front)
        if [[ "$mode" == dual ]]; then cams+=(left); fi
        measure "$mode-$voxel" env PYTHONPATH="$w/D4" python -m cfsd.enhance.paired_session "$w/admitted" "$w/$mode-$voxel" --voxel "$voxel" --cameras "${cams[@]}"
    done
done
measure paired env PYTHONPATH="$w/B4" python -m cfsd.enhance.paired_views "$w" "$w/full" "$w/paired"
for layout in front front-side; do
    measure "new-$layout" env PYTHONPATH="$w/B-native" python -m cfsd.sensors.round4_capture --resolution 64x40 --layout "$layout" --profile full --output "$w/native-$layout" --evaluation "$w/truth-$layout"
    measure "stream-$layout" env PYTHONPATH="$w/B-native" python -m cfsd.sensors.timed_replay --input "$w/native-$layout" --output "$w/feed-$layout" --rate 50
done
measure native_comparison env PYTHONPATH="$w/D-published" python -m cfsd.enhance.native_pair "$w"
for mode in front dual; do
    cp -rL "$w/$mode-0.12/session/build" "$w/$mode-build"
    measure "mock-$mode" python -m cfsd.enhance.d_export "$w/$mode-build" "$w/$mode-mock" --mode mock --views side
done
measure audit env PYTHONPATH="$w/B4" python -m cfsd.enhance.audit_exchange "$w/dual-build" "$w/audit.json" --views side
measure pages python -m cfsd.enhance.comparison_page "$w" "$w/viewer"
measure optional_layers python -m cfsd.enhance.d_export "$w/published/build" "$w/official-mock" --mode mock
deps=${C4_NODE_MODULES:-"$w/node/node_modules"}
if [[ -z ${C4_NODE_MODULES:-} ]]; then
    npm install --prefix "$w/node" --cache "$w/npm-cache" --ignore-scripts --no-audit --no-fund three@0.180.0 @sparkjsdev/spark@2.4.0
fi
port=${C4_PORT:-27850}
PYTHONPATH="$w/E4" python -m cfsd.viewer.serve --offline --d-export "$w/published" --c-results "$w/official-mock" --b-capture "$w/admitted" --deps "$deps" --port "$port" >"$w/server.log" 2>&1 &
server=$!
trap 'kill "$server" 2>/dev/null || true' EXIT
for try in {1..100}; do
    kill -0 "$server" || { cat "$w/server.log"; exit 1; }
    if curl -fsS "http://127.0.0.1:$port/library.json" -o /dev/null 2>/dev/null; then break; fi
    sleep .1
done
measure browser python -m cfsd.enhance.round4_browser "http://127.0.0.1:$port" "$w/official-mock" "$w/viewer" "$w/browser"
measure crosscheck python -m cfsd.enhance.round4_checks "$w"
measure tests python -m unittest discover -s cfsd/enhance/tests -v

measure kitti env PYTHONPATH="$w/D-end:$w/B4" python -m cfsd.geometry.tests.kitti_probe "$w/kitti"
measure formal_products python -m cfsd.enhance.round4_public "$w"
kill "$server"
wait "$server" || true
trap - EXIT
node_tools=${C4_PLAYWRIGHT_NODE:-"$w/playwright/node_modules"}
if [[ -z ${C4_PLAYWRIGHT_NODE:-} ]]; then
    npm install --prefix "$w/playwright" --cache "$w/npm-cache" --ignore-scripts --no-audit --no-fund playwright@1.59.1
fi
PYTHONPATH="$w/E-end" python -m cfsd.viewer.serve --offline --live-export "$w/dual-0.12/session" --c-review "$w/viewer" --b-capture "$w/admitted" --deps "$deps" --port "$port" >"$w/live-server.log" 2>&1 &
server=$!
trap 'kill "$server" 2>/dev/null || true' EXIT
for try in {1..100}; do
    kill -0 "$server" || { cat "$w/live-server.log"; exit 1; }
    if curl -fsS "http://127.0.0.1:$port/live.json" -o /dev/null 2>/dev/null; then break; fi
    sleep .1
done
measure e_live_review env NODE_PATH="$node_tools" DIY_R4_CASE=review DIY_R4_URL="http://127.0.0.1:$port" DIY_R4_OUT="$w/e-direct" node "$w/E-end/cfsd/viewer/tests/round4.cjs"
