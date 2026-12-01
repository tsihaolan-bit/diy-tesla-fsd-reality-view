#!/usr/bin/env bash
# Run from Agent B's checkout with private, already installed E viewer JS packages.
set -eu
if [ "$#" -ne 2 ]; then
  echo "usage: bash reports/DIY-B/round4/repro_live.sh NEW_WORK_DIR NODE_MODULES" >&2
  exit 2
fi
work=$(realpath -m "$1")
deps=$(realpath "$2")
root=$PWD
mkdir "$work"
if [[ "$work" == "$root"/* ]]; then
  rmdir "$work"
  echo "Use a private work directory outside the checkout" >&2
  exit 2
fi
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 CUDA_VISIBLE_DEVICES=
repo=https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view.git
store="$work/peer.git"
d=685d9c4a5a62f5afe32a7f6100243125cf38eb51
e=1c03868fcab345db8121c1737a2211e72ec7505f
a=a76186ec7860c16de841eff51c913baefe1cc967
cutoff=1800000028907000123
port=${B004_PORT:-18875}
git init --bare --quiet "$store"
git --git-dir="$store" fetch --depth=1 --no-tags "$repo" "$d" "$e" "$a"
mkdir "$work/A" "$work/D" "$work/E"
git --git-dir="$store" archive "$d" cfsd/geometry tools/export_web3d.py rv | tar -x -C "$work/D"
git --git-dir="$store" archive "$e" cfsd/viewer viewer/viewer3d.html | tar -x -C "$work/E"
git --git-dir="$store" archive "$a" cfsd/repro | tar -x -C "$work/A"
python -B -m cfsd.sensors.round4_capture --output "$work/source" --evaluation "$work/holdout" \
  --resolution 64x40 --layout front-side --profile full > "$work/source.json"

PYTHONPATH="$work/E:$root" python -B -m cfsd.viewer.serve --offline --live-export "$work/d" \
  --b-capture "$work/rig" --deps "$deps" --port "$port" --final-cutoff-ns "$cutoff" > "$work/e.log" 2>&1 &
server=$!
cleanup() {
  kill "$server" ${browser:+"$browser"} ${consumer:+"$consumer"} 2>/dev/null || true
}
trap cleanup EXIT
for attempt in {1..25}; do
  if curl -fsS "http://127.0.0.1:$port/live.json" > "$work/waiting.json" 2>/dev/null; then break; fi
  kill -0 "$server"
  sleep .2
done
PYTHONPATH="$work/A:$root" python -B reports/DIY-B/round4/watch_a.py "http://127.0.0.1:$port" \
  "$work/feed" "$work/browser-ready" "$work/a.json" "$cutoff" > "$work/a.log" 2>&1 &
browser=$!
for attempt in {1..75}; do
  if [ -f "$work/browser-ready" ]; then break; fi
  kill -0 "$browser"
  sleep .2
done
test -f "$work/browser-ready"
PYTHONPATH="$work/D:$root" python -B reports/DIY-B/round4/watch_d.py "$work/feed" "$work/d" \
  --viewer-input "$work/rig" > "$work/d.log" 2>&1 &
consumer=$!
python -B -m cfsd.sensors.timed_replay --input "$work/source" --output "$work/feed" > "$work/b.json"
wait "$consumer"
curl -fsS "http://127.0.0.1:$port/live.json" > "$work/final.json"
wait "$browser"
