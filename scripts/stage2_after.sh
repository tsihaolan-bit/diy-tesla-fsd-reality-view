#!/usr/bin/env bash
# On the pod, after training: comparison videos (base vs fine-tuned Difix) on the held-out WDC log and Pittsburgh,
# a share video with the fine-tuned model, then restart the live server on the Depth Pro 2-L bundles + fine-tuned model.
cd /workspace/realityview
export RV_HOME=/workspace/rvhome HF_HOME=/workspace/hf TORCH_CUDA_ARCH_LIST=12.0
D=/workspace/rvhome/data; W=/workspace/difix_ft/difix_ft.pt; O=/workspace/out/s2; PY=/workspace/difix-venv/bin/python
C="--model L --depth-w 1024 --max-depth 35 --fuse-device cuda --static gs --memory fuse --segment 1 --live objects --grade 1 --voxel 0.08 --views tesla --clean-views tesla --interp 3 --near-fade 3,7"
for p in 0b5142c1 04994d08; do l=$(ls $D/av2 | grep "^$p")
  python run.py av2 --log $D/av2/$l $C --out $O 2>&1 | grep -a -E "done:|Traceback|Error" | cut -c1-120
  base=$O/reality_av2-$p
  $PY fix.py --clean ${base}_tesla_clean.mp4 --ref ${base}_ref.mp4 --label 0 --cmp 0 --tag _base 2>&1 | grep -a '^{"frames"' | cut -c1-110
  $PY fix.py --clean ${base}_tesla_clean.mp4 --ref ${base}_ref.mp4 --label 0 --cmp 0 --tag _ft --weights $W 2>&1 | grep -a '^{"frames"' | cut -c1-110
  $PY tools/side_by_side.py ${base}_tesla_base_fix.mp4 ${base}_tesla_ft_fix.mp4 ${base}_ftcmp.mp4 --labels "original Difix" "fine-tuned on our renders"
  $PY fix.py --clean ${base}_tesla_clean.mp4 --ref ${base}_ref.mp4 --label 0 --cmp 0 --weights $W --overlay ${base}_tesla.mp4 --overlay-rect 10,10,880,100 --tag _share2 2>&1 | grep -a '^{"frames"' | cut -c1-110
done
rm -rf /workspace/bundles_old; mv /workspace/bundles /workspace/bundles_old; mv /workspace/bundles2 /workspace/bundles
bash scripts/pod_live.sh --difix-weights $W
echo AFTER_DONE
