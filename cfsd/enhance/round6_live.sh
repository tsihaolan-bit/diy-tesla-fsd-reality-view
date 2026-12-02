#!/usr/bin/env bash
# One independent AZIMUT-3 trial, after round6_replay.sh. Pass a fresh trial directory.
set -euo pipefail
w=$(realpath "${1:?work directory}")
robot=$(realpath "${2:?AZIMUT-3 package}")
deps=$(realpath "${3:?pinned private node_modules}")
trial=$(realpath -m "${4:?new trial directory}")
delay=${5:?one-way delay in ms}
port=${C6_PORT:-18647}
mkdir "$trial"
a=7a0fb763211df4ecdb57269798989a75377a6771
b=38f209164a8915bd48eae9975c00770b5e985218
git cat-file -e "$a^{commit}" 2>/dev/null || git fetch --no-tags origin "$a"
git archive "$a" cfsd/repro | tar x -C "$trial"
git archive "$b" reports/DIY-B/round6/consume_d.py reports/DIY-B/round6/watch_latest.py reports/DIY-B/round6/audit_replay.py | tar x -C "$trial"
export PYTHONPATH="$trial:$w/E:$w/D5:$w/B" PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 CUDA_VISIBLE_DEVICES=
cutoff=$(python -c 'import sys,json; print(json.load(open(sys.argv[1]))["observation_cutoff_ns"])' "$robot/observed/capture.json")
python -m cfsd.viewer.serve --offline --port "$port" --deps "$deps" --live-export "$trial/d" --final-cutoff-ns "$cutoff" >"$trial/server.log" 2>&1 &
server=$!
cleanup(){ kill "$server" ${watcher:+"$watcher"} ${consumer:+"$consumer"} 2>/dev/null || true; }
trap cleanup EXIT
for i in {1..60}; do if curl -fsS "http://127.0.0.1:$port/live.json" >/dev/null 2>&1; then break; fi; sleep .15; done
python "$trial/reports/DIY-B/round6/watch_latest.py" "http://127.0.0.1:$port" "$trial" "$cutoff" --quiet >"$trial/watch.log" 2>&1 &
watcher=$!
for i in {1..150}; do [[ ! -f $trial/browser-ready ]] || break; sleep .15; done
test -f "$trial/browser-ready"
if [[ ${C6_D6:-0} == 1 ]]; then
    PYTHONPATH="$w/D6:$PYTHONPATH" python -m cfsd.geometry.session_follow "$trial/feed" "$trial/d" --warm-export --packed --voxel .075 --samples 7000 --points 48000 --source-ready >"$trial/consume.log" 2>&1 &
else
    python "$trial/reports/DIY-B/round6/consume_d.py" "$trial/feed" "$trial/d" "$trial/d.jsonl" >"$trial/consume.log" 2>&1 &
fi
consumer=$!
python -m cfsd.sensors.timed_replay --input "$robot/observed" --output "$trial/feed" --rate 1 --one-way-delay-ms "$delay" >"$trial/feed.log"
wait "$consumer"
wait "$watcher"
PYTHONPATH="$trial/reports/DIY-B/round6:$PYTHONPATH" python - "$trial" <<'PYCODE'
import json
import sys
from pathlib import Path
from audit_replay import audit_browser

root = Path(sys.argv[1])
if (root / "d/ack.jsonl").exists() and not (root / "d.jsonl").exists():
    with (root / "d.jsonl").open("x") as target:
        for line in (root / "d/ack.jsonl").read_text().splitlines():
            r = json.loads(line)
            normalized = dict(started_ns=r["started_monotonic_ns"], completed_ns=r["completed_monotonic_ns"],
                              frame_ids=r["source_frame_ids"], cutoff_ns=r["cutoff_ns"], d=r)
            print(json.dumps(normalized), file=target)
report = audit_browser(root)
rows = [json.loads(line) for line in (root / "d.jsonl").read_text().splitlines()]
start = json.loads((root / "feed/feed.json").read_text())["replay_start_monotonic_ns"]
report["replay_start_to_final_geometry_ms"] = (int(rows[-1]["completed_ns"]) - int(start)) / 1e6
(root / "joined.json").write_text(json.dumps(report, indent=2) + "\n")
PYCODE
