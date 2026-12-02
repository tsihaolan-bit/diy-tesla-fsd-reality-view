#!/usr/bin/env bash
# Invoke from B root with the robot package, new private root, and viewer JS dependencies.
set -eu
if [ "$#" -ne 3 ]; then
  echo "usage: bash reports/DIY-B/round6/repro_latest.sh ROBOT NEW_WORK_DIR NODE_MODULES" >&2
  exit 2
fi
src=$(realpath "$1")
out=$(realpath -m "$2")
deps=$(realpath "$3")
repo=https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view.git
port=${B006_PORT:-18889}
root=$PWD
mkdir "$out"
export CUDA_VISIBLE_DEVICES= OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
a=7a0fb763211df4ecdb57269798989a75377a6771
d=6713726fbb082ab544e92b2d177e1016c53b369d
e=5a56f957273922d3e5ea8e4bce3e8a9b521df60e
quiet=()
if [ "${B006_QUIET:-0}" -eq 1 ]; then
  e=bcb89c596ef1cf9fbdae0219d796af94db71f8e4
  quiet+=(--quiet)
fi
store="$out/peer.git"
git init --bare -q "$store"
git --git-dir="$store" fetch --depth=1 --no-tags "$repo" "$a" "$d" "$e"
mkdir "$out/A" "$out/D" "$out/E"
git --git-dir="$store" archive "$a" cfsd/repro | tar -x -C "$out/A"
git --git-dir="$store" archive "$d" cfsd/geometry rv tools/export_web3d.py | tar -x -C "$out/D"
git --git-dir="$store" archive "$e" cfsd/viewer viewer/viewer3d.html | tar -x -C "$out/E"
cutoff=$(python - "$src/observed/capture.json" <<'PY'
import json,sys
print(json.load(open(sys.argv[1]))["observation_cutoff_ns"])
PY
)
fail=0
for trial in 0-1 0-2 0-3 2000-1; do
  if (
    set -e
    run="$out/$trial"
    delay=${trial%-*}
    mkdir "$run"
    PYTHONPATH="$out/E:$root" python -B -m cfsd.viewer.serve --offline --port "$port" --live-export "$run/d" \
      --deps "$deps" --final-cutoff-ns "$cutoff" >"$run/e.log" 2>&1 &
    server=$!
    cleanup() {
      kill "$server" ${browser:+"$browser"} ${consumer:+"$consumer"} 2>/dev/null || true
    }
    trap cleanup EXIT
    for n in {1..50}; do
      if curl -fsS "http://127.0.0.1:$port/live.json" >"$run/waiting.json" 2>/dev/null; then break; fi
      sleep .15
    done
    PYTHONPATH="$out/A:$root" python -B reports/DIY-B/round6/watch_latest.py "http://127.0.0.1:$port" \
      "$run" "$cutoff" "${quiet[@]}" >"$run/browser.log" 2>&1 &
    browser=$!
    for n in {1..100}; do
      if [ -f "$run/browser-ready" ]; then break; fi
      sleep .15
    done
    test -f "$run/browser-ready" || exit 1
    PYTHONPATH="$out/D:$root" python -B reports/DIY-B/round6/consume_d.py \
      "$run/feed" "$run/d" "$run/d.jsonl" >"$run/d.log" 2>&1 &
    consumer=$!
    python -B -m cfsd.sensors.timed_replay --input "$src/observed" --output "$run/feed" \
      --rate 1 --one-way-delay-ms "$delay" >"$run/b.json" || exit 1
    wait "$consumer" || exit 1
    curl -fsS "http://127.0.0.1:$port/live.json" >"$run/latest.json" || exit 1
    wait "$browser" || exit 1
  ); then
    printf '%s PASS\n' "$trial" | tee -a "$out/trials.txt"
  else
    printf '%s FAIL\n' "$trial" | tee -a "$out/trials.txt"
    fail=1
  fi
done
exit "$fail"
