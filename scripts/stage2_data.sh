#!/usr/bin/env bash
# On the pod: stage-2 training pairs. Per scene: map without the held-out cameras (Depth Pro 2-L, depth <= 35 m),
# then render from the held-out cameras -> pairs (render, real photo, front photo).
cd /workspace/realityview
export RV_HOME=/workspace/rvhome HF_HOME=/workspace/hf TORCH_CUDA_ARCH_LIST=12.0
D=/workspace/rvhome/data
C="--model L --depth-w 1024 --max-depth 35 --fuse-device cuda --static gs --memory fuse --segment 1 --live objects --voxel 0.08 --views none"
AVH=ring_side_left,ring_rear_right
while [ -f /workspace/dl_av2.log ] && ! grep -q DL_DONE /workspace/dl_av2.log; do sleep 20; done   # only when a background download is running
for l in $(ls $D/av2); do
  n=av2-${l:0:8}
  python run.py av2 --log $D/av2/$l $C --exclude-cams $AVH --bundle /workspace/tb/$n --out /workspace/out/tb 2>&1 | grep -a -E "bundle:|Traceback|Error"
  python tools/make_pairs.py --kind av2 --src $D/av2/$l --bundle /workspace/tb/$n --holdout $AVH --out /workspace/pairs/$n 2>&1 | tail -1
done
echo PAIRS_DONE
