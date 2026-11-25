#!/usr/bin/env bash
# On the pod: (re)start the live streaming server. Usage: scripts/pod_live.sh [extra server args]
cd /workspace/realityview
export HF_HOME=/workspace/hf
if [ -f /workspace/rt.pid ] && kill -0 "$(cat /workspace/rt.pid)" 2>/dev/null; then kill "$(cat /workspace/rt.pid)"; sleep 3; fi
nohup /workspace/difix-venv/bin/python rt/server.py --bundles /workspace/bundles --port 8800 "$@" > /workspace/rt.log 2>&1 &
echo $! > /workspace/rt.pid
for k in $(seq 1 120); do grep -q "^ready\|Traceback" /workspace/rt.log && break; sleep 3; done
grep -a -E "^scene|^ready|Error|Traceback" /workspace/rt.log
