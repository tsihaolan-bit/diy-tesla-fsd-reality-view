#!/usr/bin/env bash
set -euo pipefail
w=$(realpath -m "${1:?pass a new private output path}")
mkdir "$w"
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 CUDA_VISIBLE_DEVICES=
d=2efeabbad02b3212e1bec7cf2fb1a2e7a8d34ade
git cat-file -e "$d^{commit}" 2>/dev/null || git fetch --no-tags origin "$d"
git archive "$d" cfsd/geometry rv | tar x -C "$w"
mkdir "$w/road"
a=b7321d1f71f6ce0ecdd151f4f2b648338c191edd
base="https://raw.githubusercontent.com/argoverse/av2-api/$a/tests/unit/test_data/sensor/test/7fab2350-7eaf-3b7e-a39d-6937a4c1bede"
for f in city_SE3_egovehicle.feather calibration/{intrinsics,egovehicle_SE3_sensor}.feather sensors/lidar/{315966265259836000,315966265360032000}.feather; do
    curl -fsSL --retry 2 "$base/$f" -o "$w/road/${f##*/}"
done
if [[ -z ${C5_ARROW:-} ]]; then
    python -m pip install --disable-pip-version-check --no-deps --target "$w/deps" pyarrow==20.0.0
fi
PYTHONPATH="$w:${C5_ARROW:-$w/deps}" python -m cfsd.enhance.road_sweeps "$w/road" "$w/scores"
python -m cfsd.enhance.road_preview "$w/scores" "$w/preview"
