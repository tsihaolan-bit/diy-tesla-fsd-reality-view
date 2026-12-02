#!/usr/bin/env bash
# Real-time software WebGL end-to-end test, run from the D checkout.
set -euo pipefail
source_dir=$(realpath "${1:?observed directory}")
t=$(realpath -m "${2:?new output directory}")
deps=$(realpath "${3:?private node_modules}")
delay=${4:-0}
port=${D6_PORT:-18763}
mkdir "$t"
python -c 'import time; print(time.monotonic_ns())' > "$t/launch-monotonic-ns"
w="$t/peers"
mkdir -p "$w"/{A,B,E}
for line in 'A 7a0fb763211df4ecdb57269798989a75377a6771 cfsd/repro' 'B 38f209164a8915bd48eae9975c00770b5e985218 cfsd/sensors reports/DIY-B/round6' 'E 77ef8577551aafff98ece7505a8d54e1e36a2731 cfsd/viewer viewer/viewer3d.html'; do
    read -ra fields <<< "$line"
    git cat-file -e "${fields[1]}^{commit}" 2>/dev/null || git fetch --no-tags origin "${fields[1]}"
    git archive "${fields[1]}" "${fields[@]:2}" | tar -xC "$w/${fields[0]}"
done
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1
cutoff=$(python -c 'import sys,json; print(json.load(open(sys.argv[1]))["observation_cutoff_ns"])' "$source_dir/capture.json")
PYTHONPATH="$w"/E:$PWD python -m cfsd.viewer.serve --offline --port $port --live-export "$t/live" --deps "$deps" --final-cutoff-ns "$cutoff" >"$t/e.log" 2>&1 &
server=$!
cleanup() {
    kill "$server" ${probe:+"$probe"} ${consumer:+"$consumer"} 2>/dev/null || true
}
trap cleanup EXIT
for n in {1..50}; do if curl -fsS http://127.0.0.1:$port/live.json > /dev/null 2>/dev/null; then break; fi; sleep .15; done
PYTHONPATH="$w"/A:$PWD python "$w"/B/reports/DIY-B/round6/watch_latest.py http://127.0.0.1:$port "$t" "$cutoff" >"$t/browser.log" 2>&1 &
probe=$!
for n in {1..100}; do if [ -f "$t/browser-ready" ]; then break; fi; sleep .15; done
test -f "$t/browser-ready"
python -m cfsd.geometry.session_follow "$t/feed" "$t/live" --packed --warm-export --source-ready --voxel .075 --points 48000 --samples 7000 >"$t/d.log" 2>&1 &
consumer=$!
python -c 'import time; print(time.monotonic_ns())' > "$t/producer-launch-ns"
PYTHONPATH="$w"/B:$PWD python -m cfsd.sensors.timed_replay --input "$source_dir" --output "$t/feed" --one-way-delay-ms "$delay" >"$t/b.log"
wait "$consumer"
wait "$probe"
