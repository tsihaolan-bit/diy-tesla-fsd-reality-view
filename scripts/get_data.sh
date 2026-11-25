#!/usr/bin/env bash
# Download the public drives this project was built from into DATA (default $RV_HOME/data or ./data).
#   bash scripts/get_data.sh [DATA] [all|display]
#     display: the 2 Argoverse 2 logs on the website (Pittsburgh, Miami)
#     all:     + the 7 other Argoverse 2 logs of the fine-tuning recipe (one held out)
# Argoverse 2 is public on S3 (no account); only cameras, calibration and poses are fetched (under 1 GB per log).
# Needs the AWS CLI (pip install awscli) and curl.
set -euo pipefail
DATA=${1:-${RV_HOME:-.}/data}; WHAT=${2:-all}
B=s3://argoverse/datasets/av2/sensor/val
DISPLAY="04994d08-156c-3018-9717-ba0e29be8153 182ba3f7-b89a-36cc-ae40-32a341b0d3e9"
TRAIN="0b86f508-5df9-4a46-bc59-5b9536dbde9f 0bae3b5e-417d-3b03-abaa-806b433233b8 0c3bad78-9f1e-395d-a376-2eb7499229fd
02a00399-3857-444e-8db3-a8f58489c394 05fa5048-f355-3274-b565-c0ddc547b315 0b5142c1-420b-3fea-9e98-b87327ae22c6
19350c96-623d-4d77-af96-f8c23f00c358"
LOGS=$DISPLAY; [ "$WHAT" = all ] && LOGS="$DISPLAY $TRAIN"
mkdir -p "$DATA/av2"
for l in $LOGS; do
  aws s3 cp --no-sign-request --quiet --recursive "$B/$l/" "$DATA/av2/$l/" --exclude "*" \
    --include "sensors/cameras/ring_*" --include "calibration/*" --include "city_SE3_egovehicle.feather"
  echo "av2 $l: $(ls "$DATA/av2/$l/sensors/cameras/ring_front_center" | wc -l) front frames"
done
echo DL_DONE
