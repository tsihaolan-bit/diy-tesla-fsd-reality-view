#!/usr/bin/env bash
# End-to-end CPU rerun from the C branch. All generated files live in NEW_DIR.
set -euo pipefail
w=$(realpath -m "${1:?usage: bash cfsd/enhance/round3_replay.sh NEW_DIR}")
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1 CUDA_VISIBLE_DEVICES=
bash cfsd/enhance/round3_inputs.sh "$w"
d="$w/published/reports/DIY-D/round2/common-full"
c=reports/DIY-C/round2/common-full
b3=bc5b21b94b1dcf8b485353845413906d14172e02
d3=ebb94d5e79329c910cc65648a30dcd8efd1c0d37
extract() {
    local sha=$1 dest=$2
    shift 2
    mkdir "$dest"
    git cat-file -e "$sha^{commit}" 2>/dev/null || git fetch --no-tags origin "$sha"
    git archive "$sha" "$@" | tar -x -C "$dest"
}
extract "$b3" "$w/B3" cfsd/sensors rv
extract "$d3" "$w/D3" reports/DIY-D/round3/first
timed() {
    local name=$1
    shift
    { time -p "$@"; } 2>"$w/$name.log"
}
timed normalized env PYTHONPATH="$w/B3" python -m cfsd.sensors build-recording --manifest "$w/full/capture.json" --calibration "$w/full/calibration.json" --output "$w/admitted"
timed inventory python -m cfsd.enhance.visibility "$c" "$w/baseline.json"
timed reference env PYTHONPATH="$w/B" python -m cfsd.enhance.synthetic_reference "$w/full" "$d/build/index.json" "$w/eval-only"
timed evaluate python -m cfsd.enhance.heldout "$c" "$d/build" "$w/full" "$w/eval-only" "$w/comparison"
timed review env PYTHONPATH="$w/E" python -m cfsd.enhance.evaluation_review "$d" "$w/admitted" "$c" "$w/eval-only" "$w/comparison" "$w/review"
timed mock python -m cfsd.enhance.d_export "$d/build" "$w/mock" --mode mock
first="$w/D3/reports/DIY-D/round3/first/build"
timed first_export python -m cfsd.enhance.d_export "$first" "$w/first-c"
timed first_reference env PYTHONPATH="$w/B" python -m cfsd.enhance.synthetic_reference "$w/full" "$first/index.json" "$w/first-reference"
timed first_evaluate python -m cfsd.enhance.heldout "$w/first-c" "$first" "$w/full" "$w/first-reference" "$w/first-comparison"
timed summarize python -m cfsd.enhance.visibility_summary "$c" "$w/eval-only" "$w/comparison" "$w/mock" "$w/summary.json"
timed negative python -m cfsd.enhance.tests.heldout_negative "$c" "$d/build" "$w/full" "$w/eval-only" "$w/negative.json"
d_full=4ad0eb2d528f57125785a9fcdfec70d8d25d2090
extract "$d_full" "$w/D-full" reports/DIY-D/round3/full.zip reports/DIY-D/round3/full-files.sha256
archive="$w/D-full/reports/DIY-D/round3"
unzip -q "$archive/full.zip" -d "$w/single-front"
(cd "$w/single-front" && sha256sum -c "$archive/full-files.sha256" --status)
front="$w/single-front/build"
timed front_export python -m cfsd.enhance.d_export "$front" "$w/front-geometry"
timed front_reference env PYTHONPATH="$w/B" python -m cfsd.enhance.synthetic_reference "$w/full" "$front/index.json" "$w/front-reference"
timed front_evaluate python -m cfsd.enhance.heldout "$w/front-geometry" "$front" "$w/full" "$w/front-reference" "$w/front-comparison"
timed front_review env PYTHONPATH="$w/E" python -m cfsd.enhance.evaluation_review "$w/single-front" "$w/admitted" "$w/front-geometry" "$w/front-reference" "$w/front-comparison" "$w/front-review"
