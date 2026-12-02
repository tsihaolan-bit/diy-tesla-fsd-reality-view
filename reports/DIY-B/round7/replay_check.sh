#!/usr/bin/env bash
# Run from B's root: bash reports/DIY-B/round7/replay_check.sh OBSERVED NEW_TRIAL NODE_MODULES
set -euo pipefail
observed=$(realpath "${1:?R6 AZIMUT-3 observed directory}")
out=$(realpath -m "${2:?new private trial directory}")
deps=$(realpath "${3:?E offline node_modules directory}")
port=${B007_PORT:-18897}
repo=${B007_REMOTE:-https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view.git}
root=$PWD
mkdir "$out"
export CUDA_VISIBLE_DEVICES= OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
a=676a9931a360d4a5451c441d6aac95606b6ccfe6
d=9a07e49876101cbbf52f2f5ef5182085baa70940
e=06f8f31fb73c824fda8b5c2ec05ac6bbbf784895
store="$out/peer.git"
git init --bare -q "$store"
git --git-dir="$store" fetch --depth=1 --no-tags "$repo" "$a" "$d" "$e"
mkdir "$out/A" "$out/D" "$out/E"
git --git-dir="$store" archive "$a" cfsd/repro | tar -xC "$out/A"
git --git-dir="$store" archive "$d" cfsd/geometry rv tools/export_web3d.py | tar -xC "$out/D"
git --git-dir="$store" archive "$e" cfsd/viewer viewer/viewer3d.html | tar -xC "$out/E"

cutoff=$(python -B -c 'import json,sys; print(json.load(open(sys.argv[1]))["observation_cutoff_ns"])' "$observed/capture.json")
origin="http://127.0.0.1:$port"
PYTHONPATH="$out/E:$root" python -B -m cfsd.viewer.serve --offline --port "$port" --live-export "$out/d" \
  --deps "$deps" --final-cutoff-ns "$cutoff" >"$out/e.log" 2>&1 &
server=$!
trap 'kill "$server" ${browser:+"$browser"} ${consumer:+"$consumer"} 2>/dev/null || true' EXIT
for n in {1..60}; do
    if curl -fsS "$origin/live.json" >"$out/waiting.json" 2>/dev/null; then break; fi
    sleep .2
done
PYTHONPATH="$out/A:$root" python -B reports/DIY-B/round6/watch_latest.py "$origin" "$out" "$cutoff" >"$out/browser.log" 2>&1 &
browser=$!
for n in {1..100}; do
    if test -f "$out/browser-ready"; then break; fi
    sleep .15
done
test -f "$out/browser-ready"
PYTHONPATH="$out/D:$root" python -B reports/DIY-B/round6/consume_d.py \
   "$out/feed" "$out/d" "$out/d.jsonl" >"$out/d.log" 2>&1 &
consumer=$!
python -B -m cfsd.sensors.timed_replay --input "$observed" --output "$out/feed" --rate 1 --one-way-delay-ms 2000 >"$out/b.json"
wait "$consumer"
wait "$browser"
curl -fsS "$origin/live.json" >"$out/latest.json"
python -B reports/DIY-B/round7/check_history.py "$origin" "$out" >"$out/history.json"
PYTHONPATH="$root/reports/DIY-B/round6" python -B -c \
   'import json,sys; from pathlib import Path; from audit_replay import audit_browser; print(json.dumps(audit_browser(Path(sys.argv[1])), indent=2))' \
   "$out" >"$out/audit.json"
