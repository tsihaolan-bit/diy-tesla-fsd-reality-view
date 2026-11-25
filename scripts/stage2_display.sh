#!/usr/bin/env bash
# On the pod: display bundles (all cameras, Depth Pro 2-L, depth <= 35 m) for the live server and the browser viewer.
cd /workspace/realityview
export RV_HOME=/workspace/rvhome HF_HOME=/workspace/hf TORCH_CUDA_ARCH_LIST=12.0
D=/workspace/rvhome/data
C="--model L --depth-w 1024 --max-depth 35 --fuse-device cuda --static gs --memory fuse --segment 1 --live objects --voxel 0.08 --views none"
mkdir -p /workspace/bundles2
for p in 04994d08 182ba3f7; do l=$(ls $D/av2 | grep "^$p"); n=av2-$p
  python run.py av2 --log $D/av2/$l $C --bundle /workspace/bundles2/$n --out /workspace/out/b2 2>&1 | grep -a -E "bundle:|Traceback|Error"; done
for b in $(ls /workspace/bundles2); do
  python tools/export_web3d.py /workspace/bundles2/$b /workspace/web3d2/$b --max-static 4000000 --obj-fps 10 --obj-max 60000 --max-mb 120 2>&1 | tail -1; done
echo DISPLAY_DONE
