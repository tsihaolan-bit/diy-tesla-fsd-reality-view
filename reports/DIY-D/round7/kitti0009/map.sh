#!/usr/bin/env bash
# Run in F's private Linux/WSL2 GPU environment. All generated files go under WORK.
set -euo pipefail
: "${UP:?clean author checkout}" "${WORK:?absolute private work directory}"
report=$(dirname "$(realpath "$0")")
UP=$(realpath "$UP")
WORK=$(realpath -m "$WORK")
[[ "$WORK" != "$UP" && "$WORK" != "$UP/"* ]]
test "$(git -C "$UP" rev-parse HEAD)" = f85a15bfb09632c1699358f60fde584cc8795bbe
test -z "$(git -C "$UP" status --porcelain)"
mkdir -p "$WORK"
cd "$WORK"
export PYTHONDONTWRITEBYTECODE=1
export HF_HOME="${HF_HOME:-$WORK/hf}"
export TORCH_EXTENSIONS_DIR="${TORCH_EXTENSIONS_DIR:-$WORK/torch-extensions}"
PY=${PY:-python}
TPY=${TPY:-$PY}
web="$WORK/site"
first="$WORK/fused"
trained="$WORK/trained"
runrig="$WORK/integer"
trainrig="$WORK/half_integer"
verify_input() {
    (cd "$1" && echo "$2  SHA256SUMS" | sha256sum -c - && sha256sum -c --quiet SHA256SUMS)
}
case "${1:-}" in
  prepare)
    : "${B:?read-only B checkout}" "${OBS:?fixed CAM02 observed directory}"
    B=$(realpath "$B")
    test "$(git -C "$B" rev-parse HEAD)" = 68b23f033cb7a7f611b20634dc1c7fb1477e5c50
    test -z "$(git -C "$B" status --porcelain)"
    verify_input "$OBS" d6c0684354e2ee4b7bb3bb1a64e1a870dec5383997e394a2f90d52758d49cfba
    for c in integer half_integer; do
        if [[ ! -e "$WORK/$c" ]]; then
            PYTHONPATH="$B" "$PY" -m cfsd.sensors.kitti_training --observed "$OBS" --output "$WORK/$c" --pixel-center "$c"
        fi
    done
    verify_input "$runrig" 898c36484cf1f0b00500bd02d9fcb919619849a729afe97a86babdffed9eeb68
    verify_input "$trainrig" 23ce5b5a80ebb178a5078c5ac376001a4e35e104bfcde7d026b6d6a5eb1a42a3
    ;;
  fuse)
    verify_input "$runrig" 898c36484cf1f0b00500bd02d9fcb919619849a729afe97a86babdffed9eeb68
    # Unique per attempt. run.py trusts matching cache filenames, even for externally supplied depths.
    cache=$(mktemp -d "$WORK/depthpro2-L.XXXXXXXX")
    test ! -e "$first"
    "$PY" -u "$UP/run.py" rig --rig "$runrig" --cache "$cache" --out "$WORK/run" --bundle "$first" \
      --device cuda --fuse-device cuda --model L --depth-w 1024 --max-depth 35 --voxel 0.08 \
      --memory fuse --static gs --segment 1 --live objects --views none 2>&1 | tee "$WORK/fusion.log"
    "$PY" "$report/inspect_fusion.py" "$cache" "$first" > "$WORK/quality-evidence.json"
    "$PY" "$UP/tools/export_web3d.py" "$first" "$web/scenes/fused" | tee "$WORK/first-export.log"
    mkdir -p "$web"
    cp "$UP/viewer/viewer3d.html" "$web/"
    cp -R "$UP/assets" "$web/"
    echo "UNTRAINED: $web/scenes/fused/static.spz"
    sha256sum "$web/scenes/fused/"{static.spz,timeline.json}
    ;;
  train)
    : "${DIFIX:?absolute path to official difix_ft.pt}"
    test -s "$DIFIX"
    test -s "$first/static.npz"
    test ! -e "$trained"
    verify_input "$trainrig" 23ce5b5a80ebb178a5078c5ac376001a4e35e104bfcde7d026b6d6a5eb1a42a3
    sha256sum "$DIFIX" | tee "$WORK/difix-weight.sha256"
    "$TPY" -u "$UP/tools/train_gs.py" --kind rig --src "$trainrig" --bundle "$first" --out "$trained" \
      --steps 30000 --rounds 2 --difix-weights "$DIFIX" 2>&1 | tee "$WORK/train.log"
    ;;
  finish)
    test -s "$trained/train_gs.json"
    verify_input "$runrig" 898c36484cf1f0b00500bd02d9fcb919619849a729afe97a86babdffed9eeb68
    "$TPY" "$UP/tools/track_objects.py" "$trained" 2>&1 | tee "$WORK/track.log"
    "$TPY" "$UP/tools/verify_tracks.py" "$trained" --kind rig --src "$runrig" 2>&1 | tee "$WORK/verify.log"
    "$PY" "$UP/tools/clean_rest.py" "$trained" | tee "$WORK/clean.log"
    "$PY" "$UP/tools/export_web3d.py" "$trained" "$web/scenes/trained" | tee "$WORK/trained-export.log"
    (cd "$web/scenes/trained" && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 sha256sum) > "$WORK/trained-scene.sha256"
    sha256sum "$WORK/trained-scene.sha256"
    ;;
  serve)
    exec "$PY" -m http.server "${PORT:-8797}" --bind 127.0.0.1 --directory "$web"
    ;;
  *) echo "usage: bash map.sh {prepare|fuse|train|finish|serve}" >&2; exit 2 ;;
esac
