#!/usr/bin/env bash
# From the B checkout, pass the prepared robot package and private E Node dependencies.
set -eu
if [ "$#" -ne 3 ]; then
  echo "usage: bash reports/DIY-B/round5/repro_pair.sh ROBOT_PACKAGE NEW_WORK_DIR NODE_MODULES" >&2
  exit 2
fi
root=$PWD
robot=$(realpath "$1")
work=$(realpath -m "$2")
deps=$(realpath "$3")
port=${B005_PORT:-18877}
mkdir "$work"
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 CUDA_VISIBLE_DEVICES=
a=cdb32203cdab54c393d72cce21461524f924fe1b
d=2efeabbad02b3212e1bec7cf2fb1a2e7a8d34ade
e=e311c46a6f046712be8c022b0aa36ee30c526c41
repo=https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view.git
store="$work/peer.git"
git init --bare --quiet "$store"
git --git-dir="$store" fetch --depth=1 --no-tags "$repo" "$a" "$d" "$e"
mkdir "$work/A" "$work/D" "$work/E"
git --git-dir="$store" archive "$a" cfsd/repro | tar -x -C "$work/A"
git --git-dir="$store" archive "$d" cfsd/geometry tools/export_web3d.py rv | tar -x -C "$work/D"
git --git-dir="$store" archive "$e" cfsd/viewer viewer/viewer3d.html | tar -x -C "$work/E"
cutoff=$(python - "$robot/observed/capture.json" <<'PY'
import json,sys
print(json.load(open(sys.argv[1]))["observation_cutoff_ns"])
PY
)
for delay in 0 2000; do
  (
    run="$work/$delay"
    mkdir "$run"
    PYTHONPATH="$work/E:$root" python -B -m cfsd.viewer.serve --offline --live-export "$run/d" \
      --deps "$deps" --port "$port" --final-cutoff-ns "$cutoff" > "$run/e.log" 2>&1 &
    server=$!
    cleanup() {
      kill "$server" ${browser:+"$browser"} ${consumer:+"$consumer"} 2>/dev/null || true
    }
    trap cleanup EXIT
    for attempt in {1..30}; do
      if curl -fsS "http://127.0.0.1:$port/live.json" > "$run/e-waiting.json" 2>/dev/null; then break; fi
      kill -0 "$server"
      sleep .2
    done
    PYTHONPATH="$work/A:$root" python -B reports/DIY-B/round5/watch_e.py "http://127.0.0.1:$port" \
      "$run/feed" "$run" "$cutoff" > "$run/browser.log" 2>&1 &
    browser=$!
    for attempt in {1..100}; do
      if [ -f "$run/browser-ready" ]; then break; fi
      kill -0 "$browser"
      sleep .2
    done
    test -f "$run/browser-ready"
    PYTHONPATH="$work/D:$root" python -B reports/DIY-B/round5/watch_d.py "$run/feed" "$run/d" \
      "$run/d-events.jsonl" > "$run/d.log" 2>&1 &
    consumer=$!
    python -B -m cfsd.sensors.timed_replay --input "$robot/observed" --output "$run/feed" \
      --rate 1 --case normal --one-way-delay-ms "$delay" > "$run/b.json"
    wait "$consumer"
    curl -fsS "http://127.0.0.1:$port/live.json" > "$run/e-final.json"
    wait "$browser"
  )
done
